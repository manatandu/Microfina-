"""Instr. BCC 65 du 23/11/2026 : informations sur le crédit transmises aux bureaux d'information sur le crédit (BIC). Registre T387.
Art. 5 : au minimum les données signalétiques des clients, tout crédit par mise à disposition des fonds et par signature, le respect des échéances, les
incidents de paiement et les difficultés constatées. Art. 3 : données signalétiques ; le client est la personne physique ou morale bénéficiaire du crédit
(le membre d'un groupe sans personnalité juridique, pour sa part). Art. 8, al. 1 : au moins une fois par mois, dans les quinze jours après la fin du mois.
Art. 10 : la correction d'une anomalie se transmet à nouveau. Art. 4, 7 et 9 : le format suit le contrat avec chaque BIC ; aucun n'est fourni, l'extraction
donne les données et l'export. Art. 37 : aucun BIC n'est privilégié.
Art. 16 : consentement préalable et libre (choix du porteur q32 et q33) : seul le concours dont le client a consenti au partage avec les bureaux est
transmis ; un concours accordé avant ce consentement ne l'est que si le client en signe un nouveau, noté ici.
Mêmes règles que web/src/donnees/api.ts (bureauxCredit)."""
import re
from datetime import date, timedelta

from .bd import ErreurMetier, executer, lignes, une, valeur
from .centrale_risques import douteux, impayes
from .cloison import visibles
from .decouverts import comptes_courants
from .fuseau import jour_agence
from .groupes import du_tiers
from .remboursements import charger_etats, etat
from .services import exiger, journee_courante, json_lu, personnalite_juridique, titulaire

PHYSIQUE = (("nom", "Nom"), ("postnom", "Post-nom"), ("prenom", "Prénom"), ("naissance", "Date de naissance"), ("lieuNaissance", "Lieu de naissance"),
            ("pieceType", "Type de pièce"), ("pieceNumero", "Numéro de pièce"))
MORALE = (("denomination", "Dénomination"), ("rccm", "RCCM"), ("idNat", "Numéro d'identification nationale"), ("numeroImpot", "Numéro d'impôt"))
VIDE = {k: "" for k in ("nom", "postnom", "prenom", "naissance", "lieuNaissance", "pieceType", "pieceNumero", "identificationNational",
                        "denomination", "rccm", "idNat", "numeroImpot")}


def bornes(mois: str) -> tuple[date, date]:
    if not re.match(r"^\d{4}-(0[1-9]|1[0-2])$", mois or ""):
        raise ErreurMetier("Mois invalide (AAAA-MM).")
    debut = date.fromisoformat(mois + "-01")
    return debut, (debut.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def jour_de(u: dict) -> date:
    j = journee_courante(u)
    return date.fromisoformat(j["date"]) if j else jour_agence(u)


def texte(v) -> str:
    return v.isoformat() if isinstance(v, date) else (v or "").strip()


def personne(r: dict) -> dict:
    """Données signalétiques d'une personne physique (art. 3) : fiche du membre ou membre d'un groupe"""
    s = {**VIDE, "personne": "Personne physique", "nom": texte(r["nom"]), "postnom": texte(r["postnom"]), "prenom": texte(r["prenom"]),
         "naissance": texte(r["date_naissance"]), "lieuNaissance": texte(r["lieu_naissance"]), "pieceType": texte(r["piece_type"]),
         "pieceNumero": texte(r["piece_numero"]), "identificationNational": texte(r["numero_identification_national"])}   # « lorsqu'il existe »
    return s | {"aCompleter": ", ".join(lib for k, lib in PHYSIQUE if not s[k])}


def morale(r: dict) -> dict:
    s = {**VIDE, "personne": "Personne morale", "denomination": texte(r["raison_sociale"]), "rccm": texte(r["rccm"]), "idNat": texte(r["id_nat"]),
         "numeroImpot": texte(r["numero_impot"])}
    return s | {"aCompleter": ", ".join(lib for k, lib in MORALE if not s[k])}


COLONNES_PERSONNE = "nom, postnom, prenom, date_naissance, lieu_naissance, piece_type, piece_numero, numero_identification_national"


def clients_de(tid: int, cache: dict, vus: tuple = ()) -> tuple[str, list[dict]]:
    """Le type du client et ses bénéficiaires : la personne elle-même, ou les membres d'un groupe sans personnalité juridique (art. 3, « client ») :
    ses membres notés sur la fiche, sinon ses membres solidaires (plan 3.12), sinon une ligne à compléter (art. 9 : informations exhaustives)"""
    if tid not in cache:
        t = une("select t.type, m.forme from tiers t left join tiers_morale m on m.tiers_id = t.id where t.id = %s", (tid,))
        if t["type"] == "physique":
            cache[tid] = ("physique", [personne(une(f"select {COLONNES_PERSONNE} from tiers_personne where tiers_id = %s", (tid,)))])
        elif t["type"] == "morale" or personnalite_juridique(t["forme"]):
            cache[tid] = ("morale", [morale(une("select raison_sociale, rccm, id_nat, numero_impot from tiers_morale where tiers_id = %s", (tid,)))])
        else:
            benef = [{**personne(r), "_id": r["id"]} for r in
                     lignes(f"select id, {COLONNES_PERSONNE} from representant where tiers_id = %s and role = 'membre' and retire_le is null order by id", (tid,))]
            if not benef:
                benef = [b for m in du_tiers(tid) if m != tid and m not in vus for b in clients_de(m, cache, (*vus, tid))[1]]
            cache[tid] = ("groupe", benef or [{**VIDE, "personne": "Personne physique", "aCompleter": ", ".join(lib for _, lib in PHYSIQUE)}])
    return cache[tid]


def membre_de_part(tid: int, p: dict) -> dict:
    """Le membre d'une part : par son id, ou par son nom pour une part notée avant que l'id ne s'y garde"""
    r = une(f"select {COLONNES_PERSONNE} from representant where id = %s and tiers_id = %s", (p["representantId"], tid)) if isinstance(p.get("representantId"), int) else None
    r = r or une(f"""select {COLONNES_PERSONNE} from representant where tiers_id = %s and role = 'membre'
                    and trim(nom || coalesce(' ' || nullif(prenom, ''), '')) = %s order by retire_le nulls first, id limit 1""", (tid, (p.get("membre") or "").strip()))
    return personne(r) if r else {**VIDE, "personne": "Personne physique", "nom": p.get("membre") or "", "aCompleter": ", ".join(lib for _, lib in PHYSIQUE[1:])}


def extraction(u: dict, mois: str) -> dict:
    exiger(u)
    debut, fin = bornes(mois)
    i, jour, cache = u["institution_id"], jour_de(u), {}
    out = []

    def ajouter(tid: int, base: dict, parts: list | None = None):
        genre, benef = clients_de(tid, cache)
        commun = {"tiersId": tid, "membre": valeur("select numero from tiers where id = %s", (tid,)), "client": titulaire(tid), **base}
        if genre == "groupe" and parts:
            for p in parts:
                out.append({**commun, **membre_de_part(tid, p), "part": int(p.get("montant") or 0)})
        else:
            for b in benef:
                out.append({**commun, **{k: v for k, v in b.items() if k != "_id"}, "part": None})

    # Crédits par mise à disposition des fonds : débloqués au plus tard le dernier jour du mois, ni soldés ni passés en perte avant le premier
    cs = [c for c in lignes("""select c.*, (select max(r.date_reglement) from remboursement r where r.credit_id = c.id) as dernier_reglement,
                                      (select max(e.date_due) from echeance e where e.credit_id = c.id) as derniere_echeance
                               from credit c where c.institution_id = %s and c.debloque_le is not null and c.debloque_le <= %s order by c.numero""", (i, fin))
          if not (c["statut"] == "solde" and c["dernier_reglement"] and c["dernier_reglement"] < debut) and not (c["radie_le"] and c["radie_le"] < debut)]
    ids = [c["id"] for c in cs]
    charge = charger_etats(ids)
    imp = {}
    for x in impayes(i, debut + timedelta(days=1), min(fin + timedelta(days=1), jour)):   # échéances du mois, impayées le lendemain de leur date
        imp[x["objet"] // 10000] = imp.get(x["objet"] // 10000, 0) + x["montant"]
    dt = {x["objet"]: x["d"] for x in douteux(i, date.min, min(fin, jour))}
    pro = {r["credit_id"]: r["d"] for r in lignes("select credit_id, max(date_prorogation) as d from credit_prorogation where credit_id = any(%s) and date_prorogation <= %s group by credit_id", (ids, fin))}
    ctx = {r["credit_id"]: r["d"] for r in lignes("select credit_id, min(ouvert_le) as d from credit_contentieux where credit_id = any(%s) and ouvert_le <= %s group by credit_id", (ids, fin))}
    cons = {r["demande_credit_id"] for r in lignes("select demande_credit_id from consentement where bic and demande_credit_id = any(%s)", ([c["demande_id"] for c in cs],))}
    cons_k = {r["compte_id"] for r in lignes("select compte_id from consentement where bic and compte_id is not null and tiers_id in (select id from tiers where institution_id = %s)", (i,))}
    for c in cs:
        s = etat(c, fin, charge)
        ajouter(c["tiers_id"], {"nature": "Mise à disposition des fonds", "reference": c["numero"], "misEnPlaceLe": c["debloque_le"].isoformat(), "montant": c["montant"],
                                "devise": c["devise"].strip(), "finLe": texte(c["derniere_echeance"]), "encours": s["capitalRestant"], "impayesMois": imp.get(c["id"], 0),
                                "joursRetard": s["joursRetard"], "douteuxLe": texte(dt.get(c["id"])), "prorogeLe": texte(pro.get(c["id"])),
                                "contentieuxLe": texte(ctx.get(c["id"])), "perteLe": texte(c["radie_le"] if c["radie_le"] and c["radie_le"] <= fin else None),
                                "consentement": "Oui" if c["demande_id"] in cons else "Non"}, json_lu(c["parts"]) or [])
    # Crédits par signature en cours à la fin du mois
    for e in lignes("""select e.*, exists (select 1 from consentement k where k.bic and k.engagement_id = e.id) as consenti from engagement_signature e
                       where e.institution_id = %s and e.date_debut <= %s and e.date_fin >= %s and (e.cloture_le is null or e.cloture_le > %s) order by e.reference""", (i, fin, fin, fin)):
        ajouter(e["tiers_id"], {"nature": "Signature", "reference": e["reference"], "misEnPlaceLe": e["date_debut"].isoformat(), "montant": e["montant"],
                                "devise": e["devise"].strip(), "finLe": e["date_fin"].isoformat(), "encours": e["montant"], "impayesMois": 0, "joursRetard": 0,
                                "douteuxLe": "", "prorogeLe": "", "contentieuxLe": "", "perteLe": "", "consentement": "Oui" if e["consenti"] else "Non"})
    # Comptes ordinaires débiteurs à la fin du mois (concours par mise à disposition des fonds)
    for k in comptes_courants(u, fin):
        if int(k["solde"]) > 0:
            ajouter(k["tiers_id"], {"nature": "Compte ordinaire débiteur", "reference": k["numero"], "misEnPlaceLe": "", "montant": int(k["solde"]),
                                    "devise": k["devise"].strip(), "finLe": "", "encours": int(k["solde"]), "impayesMois": 0,
                                    "joursRetard": (fin - (k["dernier_credit"] or k["premier"])).days, "douteuxLe": "", "prorogeLe": "", "contentieuxLe": "",
                                    "perteLe": "", "consentement": "Oui" if k["id"] in cons_k else "Non"})
    echeance = fin + timedelta(days=15)                                   # art. 8, al. 1 ; une faîtière aussi (choix du porteur q34)
    tr = [{"id": r["id"], "bureau": r["bureau"], "transmisLe": r["transmis_le"].isoformat(), "reference": r["reference"], "saisiPar": r["saisi_par"] or "",
           "enRetard": r["transmis_le"] > echeance}
          for r in lignes("""select x.id, x.bureau, x.transmis_le, x.reference, s.nom as saisi_par from transmission_bic x left join utilisateur s on s.id = x.saisi_par
                             where x.institution_id = %s and x.mois = %s order by x.transmis_le, x.id""", (i, debut))]
    return {"mois": mois, "echeance": echeance.isoformat(), "transmissions": tr, "enRetard": not tr and jour > echeance,
            "lignes": visibles(u, out, "tiersId")}                       # ses membres (registre T213)


NATURES = {"Mise à disposition des fonds": ("select demande_id from credit where institution_id = %s and numero = %s", "demande_credit_id"),
           "Signature": ("select id from engagement_signature where institution_id = %s and reference = %s", "engagement_id"),
           "Compte ordinaire débiteur": ("select id from compte_depot where institution_id = %s and numero = %s", "compte_id")}


def consentir(u: dict, d: dict) -> dict:
    """Nouveau consentement aux BIC d'un concours déjà en cours (Instr. BCC 65, art. 16 et 17 ; choix du porteur q33) : date de signature et référence de
    la pièce, liée au concours (art. 18)"""
    exiger(u)
    d = d if isinstance(d, dict) else {}
    mois = str(d.get("mois") or "")
    bornes(mois)
    q = NATURES.get(d.get("nature"))
    ref = str(d.get("reference") or "").strip()
    oid = valeur(q[0], (u["institution_id"], ref)) if q and ref else None
    if not oid:
        raise ErreurMetier("À remplir : Concours.")
    piece = str(d.get("consentementRef") or "").strip()
    try:
        le = date.fromisoformat(str(d.get("consentementLe") or ""))
    except ValueError:
        le = None
    if le is None or not piece:
        raise ErreurMetier("À remplir : Signé le et Référence de la pièce signée (Instr. BCC 65, art. 17).")
    if le > jour_de(u):
        raise ErreurMetier("La date de signature ne peut pas être après la journée.")
    if valeur(f"select 1 from consentement where bic and {q[1]} = %s", (oid,)):
        raise ErreurMetier("Ce concours a déjà le consentement aux bureaux d'information sur le crédit.")
    tid = valeur({"demande_credit_id": "select tiers_id from demande_credit where id = %s", "engagement_id": "select tiers_id from engagement_signature where id = %s",
                  "compte_id": "select tiers_id from compte_depot where id = %s"}[q[1]], (oid,))
    executer(f"""insert into consentement (tiers_id, code, date_debut, date_fin, commentaire, saisi_par, bic, {q[1]})
                 values (%s, %s, %s, null, %s, %s, true, %s)""", (tid, piece, le.isoformat(), f"Bureaux d'information sur le crédit : {d['nature']} {ref}", u["id"], oid))
    return extraction(u, mois)


def transmettre(u: dict, d: dict) -> dict:
    """Note une transmission faite à un BIC : mois, bureau, date et référence (art. 8, al. 1 ; art. 10 pour une transmission corrigée)"""
    exiger(u)
    d = d if isinstance(d, dict) else {}
    mois = str(d.get("mois") or "")
    debut, fin = bornes(mois)
    jour = jour_de(u)
    if jour <= fin:
        raise ErreurMetier("Le mois n'est pas fini : sa transmission suit la fin du mois (Instr. BCC 65, art. 8).")
    bureau, le, ref = (str(d.get(k) or "").strip() for k in ("bureau", "transmisLe", "reference"))
    try:
        le = date.fromisoformat(le) if bureau and ref and re.match(r"^\d{4}-\d{2}-\d{2}$", le) else None
    except ValueError:                                                    # date bien formée mais qui n'existe pas (2026-11-31)
        le = None
    if le is None:
        raise ErreurMetier("À remplir : bureau, date et référence de la transmission (Instr. BCC 65, art. 8).")
    if le > jour:
        raise ErreurMetier("La date de la transmission ne peut pas dépasser la journée ouverte.")
    if le <= fin:
        raise ErreurMetier("La date de la transmission suit la fin du mois transmis (Instr. BCC 65, art. 8).")
    executer("insert into transmission_bic (institution_id, mois, bureau, transmis_le, reference, saisi_par) values (%s, %s, %s, %s, %s, %s)",
             (u["institution_id"], debut, bureau, le, ref, u["id"]))
    return extraction(u, mois)
