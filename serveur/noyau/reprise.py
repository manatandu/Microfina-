"""Reprise des données de Microfina++ à la mise en service (audit du 21/11/2026, point bloquant B4 ; registre T437).

Un dossier de fichiers CSV séparés par « ; », en UTF-8, exportés de Microfina++ à la date de la reprise :
    membres.csv   numero;type;nom;postnom;prenom;sexe;piece_type;piece_numero;piece_validite;adresse;date_adhesion
    comptes.csv   numero;membre;produit;devise;ouvert_le;solde
    parts.csv     membre;nombre
    credits.csv   numero;membre;produit;capital_restant;date_deblocage;duree_mois;degre;provision;interets_hors_bilan
    echeances.csv credit;rang;date_due;capital;interet
    balance.csv   compte;devise;debit;credit
Montants en unités de la devise (virgule ou point décimal). Les fiches et les contrats sont créés, puis une seule écriture d'à-nouveaux au journal AN :
les lignes détaillées (dépôts, parts, capital des crédits, provisions, intérêts hors bilan) remplacent les lignes de la balance des mêmes comptes, qu'elles
doivent égaler ; les autres comptes reprennent leur solde de balance (PCCI § 3.3 et 3.4 ; contre-valeur au cours du jour, PCCI § 7.1)."""
import csv
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .bd import ErreurMetier, executer, lignes, une, valeur
from .deblocage import DEFAUT_CAPITAL, comptes_credit
from .mise_en_place import penalites
from .modeles_credit import RETARD
from .provisions import compte_provision
from .services import (compte_du_produit, compte_ecriture, compte_parts, controler_piece, controler_univocite, cours_ligne, nouvelle_piece, poster,
                       valeur_part)

COLONNES = {"membres": ["numero", "type", "nom"], "comptes": ["numero", "membre", "produit", "devise", "solde"], "parts": ["membre", "nombre"],
            "credits": ["numero", "membre", "produit", "capital_restant", "date_deblocage", "duree_mois"],
            "echeances": ["credit", "rang", "date_due", "capital", "interet"], "balance": ["compte", "devise", "debit", "credit"]}
# Comptes tenus par contrat : ils ne reprennent jamais un solde global de balance
DETAILLES = ("33", "103", "38", "0630", "096", *DEFAUT_CAPITAL.values(), *{c for c, _ in RETARD.values()})


def lire(dossier: Path, nom: str) -> list[dict]:
    f = dossier / f"{nom}.csv"
    if not f.exists():
        if nom in ("membres", "balance"):
            raise ErreurMetier(f"{f.name} manque.")
        return []
    with f.open(encoding="utf-8-sig", newline="") as h:
        r = csv.DictReader(h, delimiter=";")
        manque = [c for c in COLONNES[nom] if c not in (r.fieldnames or [])]
        if manque:
            raise ErreurMetier(f"{f.name} : colonnes manquantes : {', '.join(manque)}.")
        return [{k: (v or "").strip() for k, v in l.items() if k} | {"_ligne": n} for n, l in enumerate(r, start=2)]


def centimes(v: str, ou: str) -> int:
    try:
        d = Decimal((v or "0").replace(" ", "").replace(" ", "").replace(",", ".")) * 100
    except InvalidOperation:
        raise ErreurMetier(f"{ou} : montant illisible « {v} ».")
    if d != d.to_integral_value():
        raise ErreurMetier(f"{ou} : plus de deux décimales.")
    return int(d)


def entier(v: str, ou: str) -> int:
    if not v.isdigit():
        raise ErreurMetier(f"{ou} : nombre entier attendu, « {v} ».")
    return int(v)


def utilisateur(login: str, quoi: str) -> dict:
    u = une("select id, institution_id, agence_id, login from utilisateur where login = %s and actif and not est_admin_systeme", (login,))
    if not u:
        raise ErreurMetier(f"{quoi} : utilisateur {login} inconnu ou inactif.")
    return u


def reprendre(dossier: str, saisi_par: str, valide_par: str) -> dict:
    """Crée fiches, comptes, parts, crédits et échéances, puis passe l'écriture d'à-nouveaux. À lancer dans une transaction : l'appelant l'annule pour
    un essai à blanc. Deux personnes : celle qui saisit et celle qui valide, tâches incompatibles (Instr. BCC 008, art. 66 ; registre T437)."""
    u, v = utilisateur(saisi_par, "Saisi par"), utilisateur(valide_par, "Validé par")
    if u["id"] == v["id"]:
        raise ErreurMetier("La reprise est saisie par une personne et validée par une autre.")
    if u["institution_id"] != v["institution_id"]:
        raise ErreurMetier("Les deux utilisateurs n'appartiennent pas à la même institution.")
    ins = u["institution_id"]
    if valeur("select 1 from ecriture e join journal j on j.id = e.journal_id where e.institution_id = %s and j.code = 'AN' limit 1", (ins,)):
        raise ErreurMetier("Des à-nouveaux sont déjà passés : la reprise ne se fait qu'une fois.")
    j = une("select id, date_comptable from journee_comptable where agence_id = %s and statut = 'ouverte'", (u["agence_id"],))
    if not j:
        raise ErreurMetier("Aucune journée ouverte dans l'agence (Administration > Journée).")
    jour = j["date_comptable"]
    d = Path(dossier)
    f = {n: lire(d, n) for n in COLONNES}
    lg: list[dict] = []
    ou = lambda fic, l: f"{fic}.csv, ligne {l['_ligne']}"

    # Membres (identification : Instr. BCC 15, art. 14 et 23)
    tiers: dict[str, dict] = {}
    for l in f["membres"]:
        w = ou("membres", l)
        if l["type"] not in ("physique", "morale", "groupe"):
            raise ErreurMetier(f"{w} : type « {l['type']} » ; physique, morale ou groupe.")
        if not l["numero"] or not l["nom"]:
            raise ErreurMetier(f"{w} : numéro et nom obligatoires.")
        if l["numero"] in tiers:
            raise ErreurMetier(f"{w} : membre {l['numero']} en double.")
        adh = l.get("date_adhesion") or None
        t = valeur("""insert into tiers (institution_id, agence_id, numero, type, statut, vise_par, vise_le, cree_par, date_demande, type_client, date_visa,
                                         admission_le) values (%s, %s, %s, %s, 'actif', %s, now(), %s, %s, %s, %s, %s) returning id""",
                   (ins, u["agence_id"], l["numero"], l["type"], v["id"], u["id"], adh, l.get("type_client") or "Client", adh, adh))
        if l["type"] == "physique":
            try:
                controler_piece(l.get("piece_type", ""), "", None)
                if not l.get("piece_numero"):
                    raise ErreurMetier("numéro de pièce obligatoire (Instr. BCC 15, art. 14).")
                controler_univocite(u, l["piece_type"], l["piece_numero"], t)
            except ErreurMetier as e:
                raise ErreurMetier(f"{w} : {e}")
            if l.get("sexe") and l["sexe"] not in ("F", "M"):
                raise ErreurMetier(f"{w} : sexe F ou M.")
            executer("""insert into tiers_personne (tiers_id, nom, postnom, prenom, sexe, piece_type, piece_numero, piece_validite, adresse)
                        values (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                     (t, l["nom"], l.get("postnom") or None, l.get("prenom") or None, l.get("sexe") or None, l["piece_type"], l["piece_numero"],
                      l.get("piece_validite") or None, l.get("adresse") or None))
        elif l["type"] == "morale":
            executer("insert into tiers_morale (tiers_id, raison_sociale) values (%s, %s)", (t, l["nom"]))
        else:
            executer("insert into tiers_groupe (tiers_id, nom, type_groupe) values (%s, %s, %s)", (t, l["nom"], l.get("type_client") or None))
        tiers[l["numero"]] = {"id": t, "type": l["type"], "type_client": l.get("type_client") or "Client"}

    def membre(l, w):
        if l["membre"] not in tiers:
            raise ErreurMetier(f"{w} : membre {l['membre']} absent de membres.csv.")
        return tiers[l["membre"]]

    # Comptes de dépôt et leur solde (PCCI, compte 33)
    for l in f["comptes"]:
        w = ou("comptes", l)
        t = membre(l, w)
        p = une("select * from produit_epargne where institution_id = %s and code = %s", (ins, l["produit"]))
        if not p:
            raise ErreurMetier(f"{w} : produit d'épargne {l['produit']} absent (Paramétrage > Épargne > Produit).")
        if p["devise"].strip() != l["devise"]:
            raise ErreurMetier(f"{w} : le produit {l['produit']} est en {p['devise'].strip()}, pas en {l['devise']}.")
        s = centimes(l["solde"], w)
        if s < 0 and not p["solde_negatif"]:
            raise ErreurMetier(f"{w} : solde négatif sur un produit qui ne l'admet pas (PCCI, compte 33).")
        k = valeur("""insert into compte_depot (institution_id, agence_id, tiers_id, produit_id, numero, devise, statut, ouvert_le)
                      values (%s, %s, %s, %s, %s, %s, 'ouvert', %s) returning id""", (ins, u["agence_id"], t["id"], p["id"], l["numero"], l["devise"], l.get("ouvert_le") or jour))
        if s:
            lg.append({"compte": compte_du_produit(p), "contrat": f"depot:{k}", "sens": "C" if s > 0 else "D", "devise": l["devise"], "montant": abs(s)})

    # Parts sociales (loi 002/2002, art. 20 ; PCCI, compte 103)
    parts = []
    for l in f["parts"]:
        w = ou("parts", l)
        t = membre(l, w)
        n = entier(l["nombre"], w)
        if n:
            vp = valeur_part(ins)
            parts.append((t["id"], n, vp))
            lg.append({"compte": compte_parts(t), "contrat": f"parts:{t['id']}", "sens": "C", "devise": "CDF", "montant": n * vp})

    # Crédits en cours pour leur capital restant dû, avec leur degré, leur provision et leurs intérêts hors bilan (Instr. BCC 003, art. 12 et 13)
    ech: dict[str, list[dict]] = {}
    for l in f["echeances"]:
        ech.setdefault(l["credit"], []).append(l)
    credits = set()
    for l in f["credits"]:
        w = ou("credits", l)
        t = membre(l, w)
        if l["numero"] in credits:
            raise ErreurMetier(f"{w} : crédit {l['numero']} en double.")
        credits.add(l["numero"])
        p = une("select * from produit_credit where institution_id = %s and numero = %s", (ins, l["produit"]))
        if not p:
            raise ErreurMetier(f"{w} : produit de crédit {l['produit']} absent (Paramétrage > Crédit > Produit).")
        dv = p["devise"].strip()
        cap = centimes(l["capital_restant"], w)
        degre = entier(l.get("degre") or "1", w)
        prov = centimes(l.get("provision") or "0", w)
        hb = centimes(l.get("interets_hors_bilan") or "0", w)
        if cap <= 0 or not 1 <= degre <= 7 or prov < 0 or hb < 0 or prov > cap:
            raise ErreurMetier(f"{w} : capital positif, degré de 1 à 7, provision entre 0 et le capital, intérêts hors bilan positifs.")
        e = sorted(ech.pop(l["numero"], []), key=lambda x: entier(x["rang"], ou("echeances", x)))
        if not e:
            raise ErreurMetier(f"{w} : aucune échéance restante dans echeances.csv.")
        if sum(centimes(x["capital"], ou("echeances", x)) for x in e) != cap:
            raise ErreurMetier(f"{w} : la somme du capital des échéances n'égale pas le capital restant dû.")
        duree = entier(l["duree_mois"], w)
        did = valeur("""insert into demande_credit (institution_id, agence_id, tiers_id, produit_id, montant_demande, montant_approuve, duree_mois, statut, devise, saisi_par)
                        values (%s, %s, %s, %s, %s, %s, %s, 'mise_en_place', %s, %s) returning id""", (ins, u["agence_id"], t["id"], p["id"], cap, cap, duree, dv, u["id"]))
        cid = valeur("""insert into credit (institution_id, demande_id, numero, tiers_id, produit_id, montant, devise, duree_mois, date_effet, date_debut, nb_echeances,
                        statut, debloque_le, periodicite, taux_interet, degre_comptable, provision, degre_provision, provisionne_le, interets_hors_bilan,
                        penalite_retard, penalite_anticipation, interet_anticipation)
                        values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'debloque', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id""",
                     (ins, did, l["numero"], t["id"], p["id"], cap, dv, duree, l["date_deblocage"], e[0]["date_due"], len(e), l["date_deblocage"], p["periodicite"],
                      p["taux_interet"], degre, prov, degre if prov else None, jour if prov else None, hb, *penalites(p)))
        for x in e:
            executer("insert into echeance (credit_id, rang, date_due, capital, interet) values (%s, %s, %s, %s, %s)",
                     (cid, entier(x["rang"], ou("echeances", x)), x["date_due"], centimes(x["capital"], ou("echeances", x)), centimes(x["interet"], ou("echeances", x))))
        c = {"produit_id": p["id"], "duree_mois": duree}
        k = f"credit:{cid}"
        lg.append({"compte": comptes_credit(c, degre)["capital"], "contrat": k, "sens": "D", "devise": dv, "montant": cap})
        if prov:
            lg.append({"compte": compte_provision(degre if degre > 1 else None), "contrat": k, "sens": "C", "devise": dv, "montant": prov})
        if hb:
            lg += [{"compte": "0630", "contrat": k, "sens": "D", "devise": dv, "montant": hb}, {"compte": "096", "contrat": k, "sens": "C", "devise": dv, "montant": hb}]
    if ech:
        raise ErreurMetier(f"echeances.csv : crédits absents de credits.csv : {', '.join(sorted(ech))}.")

    # Balance : équilibre par devise ; puis, compte du PCCI par compte du PCCI, le détail égal aux comptes de la balance qui commencent par son numéro
    # (Exofina ouvre un compte par produit sous le compte du PCCI ; registre T167 à T170). Les lignes détaillées remplacent ces comptes.
    net = lambda sens, m: m if sens == "D" else -m
    detail: dict[tuple[str, str], int] = {}
    for x in lg:
        detail[(x["compte"], x["devise"])] = detail.get((x["compte"], x["devise"]), 0) + net(x["sens"], x["montant"])
    racines = sorted({r for r, _ in detail}, key=len, reverse=True)
    bal: dict[tuple[str, str], int] = {}
    equilibre: dict[str, int] = {}
    autres: list[dict] = []
    for l in f["balance"]:
        w = ou("balance", l)
        if l["devise"] != "CDF" and not cours_ligne(l["devise"], jour):
            raise ErreurMetier(f"{w} : pas de cours {l['devise']} au {jour:%d/%m/%Y} (Administration > Cours).")
        m = centimes(l["debit"], w) - centimes(l["credit"], w)
        equilibre[l["devise"]] = equilibre.get(l["devise"], 0) + m
        r = next((r for r in racines if l["compte"].startswith(r)), None)
        if r:
            bal[(r, l["devise"])] = bal.get((r, l["devise"]), 0) + m
        elif m and l["compte"].startswith(DETAILLES):
            raise ErreurMetier(f"{w} : compte {l['compte']} soldé en balance sans détail par membre ou par crédit.")
        elif m:
            try:
                compte_ecriture(l["compte"], ins, None, l["devise"])
            except ErreurMetier as e:
                raise ErreurMetier(f"{w} : {e}")
            autres.append({"compte": l["compte"], "sens": "D" if m > 0 else "C", "devise": l["devise"], "montant": abs(m)})
    for dv, e in equilibre.items():
        if e:
            raise ErreurMetier(f"balance.csv : débits et crédits ne s'équilibrent pas en {dv} (écart {e / 100:.2f}).")
    for (r, dv), m in detail.items():
        if bal.get((r, dv), 0) != m:
            raise ErreurMetier(f"Compte {r} en {dv} : balance {bal.get((r, dv), 0) / 100:.2f}, détail {m / 100:.2f}.")
    lg += autres
    if not lg:
        raise ErreurMetier("Rien à reprendre : la balance est vide.")

    eid = poster(u, journal="AN", journee_id=j["id"], libelle=f"Reprise des soldes de Microfina++ au {jour:%d/%m/%Y}", piece=nouvelle_piece(u, "AN", jour),
                 evenement="a_nouveaux", cle=str(uuid.uuid4()), valide_par=v["id"], lignes_ecr=lg)
    for tid, n, vp in parts:
        executer("insert into mouvement_parts (tiers_id, sens, nombre, valeur_unitaire, devise, ecriture_id) values (%s, 'achat', %s, %s, 'CDF', %s)", (tid, n, vp, eid))
    totaux = lignes("select devise, sum(montant_devise) filter (where sens = 'D') d from ligne_ecriture where ecriture_id = %s group by devise order by devise", (eid,))
    return {"ecriture": valeur("select numero from ecriture where id = %s", (eid,)), "membres": len(tiers), "comptes": len(f["comptes"]), "parts": len(parts),
            "credits": len(credits), "echeances": len(f["echeances"]), "lignes": valeur("select count(*) from ligne_ecriture where ecriture_id = %s", (eid,)),
            "totaux": {r["devise"].strip(): r["d"] or 0 for r in totaux}}
