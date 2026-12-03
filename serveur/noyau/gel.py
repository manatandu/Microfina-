"""Écart E10 (docs/reglementaire/ECARTS-2026-11-15.md) : gel des avoirs. Loi 22/068 modifiée par la loi 25/048, art. 121, 158, 158 bis, 162 ;
loi 22/069, art. 71 à 77 ; Instr. BCC 15, art. 42. Mêmes règles que web/src/donnees/api.ts (gels)."""
import re

from .bd import ErreurMetier, executer, lignes, une, valeur

SOURCES = {"onu": "Conseil de sécurité des Nations Unies", "conasafic": "Liste nationale (CONASAFIC)", "bcc": "Banque Centrale du Congo",
           "judiciaire": "Ministère public ou CENAREF"}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def gel_actif(tid: int) -> dict | None:
    return une("select * from gel_avoirs where tiers_id = %s and leve_le is null", (tid,))


def _jour_de(u: dict | None) -> str:
    if u:
        from .conformite import _jour
        return str(_jour(u))
    return valeur("select jour_agence()::text")


# Loi 22/068, art. 169 (réécrit par la loi 25/048) et art. 170 : paiements autorisés pendant le gel, qui reste en vigueur (art. 160 ; registre T308)
FONDEMENTS = {"art169_al1": "Art. 169, al. 1 : paiement ou restitution à un tiers", "art169_al2": "Art. 169, al. 2 : paiement dû par un contrat antérieur",
              "art170": "Art. 170 : somme mensuelle"}


def reste_autorisation(a: dict, jour) -> int:
    """Art. 169 : le montant autorisé moins ce qui en a été payé ; art. 170 : la somme du mois civil de la journée moins ce qui en a été pris"""
    if a["fondement"] == "art170":
        pris = valeur("""select coalesce(sum(montant), 0) from autorisation_gel_usage where autorisation_id = %s
                         and date_trunc('month', jour) = date_trunc('month', %s::date)""", (a["id"], jour))
    else:
        pris = valeur("select coalesce(sum(montant), 0) from autorisation_gel_usage where autorisation_id = %s", (a["id"],))
    return a["montant"] - int(pris)


def autorisations_en_cours(gid: int, devise: str, jour) -> list[dict]:
    return lignes("""select * from autorisation_gel where gel_id = %s and devise = %s and decide_le <= %s and (fin_le is null or fin_le >= %s)
                     order by id for update""", (gid, devise, jour, jour))


def couvre(a: dict, tid: int, montant: int, credits: dict[int, int] | None) -> bool:
    """Art. 170 : la somme mensuelle est mise à la disposition du client gelé lui-même (retrait au guichet compris). Art. 169, al. 1 et al. 2 : le paiement
    va à une personne non visée par une mesure de gel (al. 1) et n'est pas reçu par une personne gelée (al. 2, 2°) ; il ne couvre que la somme portée,
    dans la même écriture, au crédit des comptes du bénéficiaire que l'autorisation nomme, lui-même non gelé (registre T308)."""
    if a["fondement"] == "art170":
        return True
    if not credits:
        return False
    from .services import titulaire
    recu = sum(m for t2, m in credits.items() if t2 != tid and not gel_actif(t2) and meme_nom(titulaire(t2), a["beneficiaire"] or ""))
    return recu >= montant


def controler_gel(tid: int, u: dict | None = None, montant: int | None = None, devise: str | None = None, jour=None,
                  credits: dict[int, int] | None = None) -> dict | None:
    """Aucune somme ne sort des comptes d'un client gelé (loi 22/068, art. 158 bis ; loi 22/069, art. 73), sauf dans le reste d'une autorisation
    en cours dans la devise qui couvre la sortie (art. 169 et 170 ; couvre) : elle est rendue, pour noter l'usage avec l'écriture. credits : les sommes
    portées, dans la même écriture et la même devise, au crédit des comptes de dépôt de chaque client ; aucun (retrait, remise au client) : seule
    l'art. 170 sert. A14 : la tentative refusée est gardée au journal de sécurité, hors de la transaction refusée (art. 162, al. 2)."""
    g = gel_actif(tid)
    if not g:
        return None
    depasse = None
    if montant and montant > 0 and devise:
        jour = jour or _jour_de(u)
        restes = [(reste_autorisation(a, jour), a) for a in autorisations_en_cours(g["id"], devise, jour) if couvre(a, tid, montant, credits)]
        a = next((a for r, a in restes if r >= montant), None)
        if a:
            return a
        depasse = max(restes, key=lambda x: x[0]) if restes else None
    from .securite import noter
    numero = une("select numero from tiers where id = %s", (tid,))["numero"]
    noter("fonds_geles", login=(u or {}).get("login", ""), utilisateur_id=(u or {}).get("id"),
          detail=f"Client {numero} ; décision {g['decision_reference']} du {g['decision_le'].strftime('%d/%m/%Y')}")
    if depasse:
        from .services import montant_lisible
        r, a = depasse
        raise ErreurMetier(f"Avoirs gelés : le montant dépasse le reste autorisé ({montant_lisible(max(r, 0), devise.strip())}), décision {a['reference']} du "
                           f"{a['decide_le'].strftime('%d/%m/%Y')} (loi 22/068, art. {'170' if a['fondement'] == 'art170' else '169'}).")
    raise ErreurMetier(f"Avoirs gelés : aucune somme ne sort des comptes de ce client (décision {g['decision_reference']} du "
                       f"{g['decision_le'].strftime('%d/%m/%Y')}). Loi 22/068, art. 158 bis ; loi 22/069, art. 73.")


# Loi 22/068, art. 164 : à l'échéance d'un DAT et à la fin d'un plan d'épargne (contrats nés avant le gel), les sommes dues sont versées sur les comptes
# gelés et deviennent elles-mêmes gelées (registre T307)
VERSEMENTS_ART164 = ("dat_echeance", "plan_fin")


def controler_lignes(lignes_ecr: list[dict], u: dict | None = None, evenement: str | None = None, jour=None) -> list[tuple[int, int]]:
    """Appelé par poster : un débit sur un compte de dépôt ou sur les parts d'un client gelé est refusé, d'où qu'il vienne.
    Exceptions : (1) loi 22/068, art. 164 : l'échéance d'un DAT et la fin d'un plan d'épargne, quand la même écriture crédite au moins autant
    les comptes de dépôt du même client, dans la même devise : les sommes restent sur ses comptes gelés ; (2) art. 169 et 170 : la somme qui sort
    des comptes et des parts du client, dans une devise, tient dans le reste d'une autorisation en cours. Tout autre débit reste refusé, virement
    entre ses propres comptes compris ; une autorisation de l'art. 169 ne couvre que ce qui est porté au compte du bénéficiaire qu'elle nomme. Rend les usages d'autorisation à noter avec l'écriture : [(autorisation, montant)]."""
    tiers_du = lambda c: (une("select tiers_id from compte_depot where id = %s", (int(c[6:]),)) or {}).get("tiers_id")
    sortie: dict[tuple[int, str], int] = {}
    credits: dict[tuple[int, str], int] = {}       # art. 169 : ce que chaque client reçoit sur ses comptes de dépôt
    debites: list[tuple[int, str]] = []
    for l in lignes_ecr:
        c = str(l.get("contrat") or "")
        t = tiers_du(c) if c.startswith("depot:") else int(c[6:]) if c.startswith("parts:") else None
        if not t:
            continue
        k = (t, l["devise"])
        sortie[k] = sortie.get(k, 0) + (l["montant"] if l["sens"] == "D" else -l["montant"])
        if l["sens"] == "C" and c.startswith("depot:"):
            credits[k] = credits.get(k, 0) + l["montant"]
        if l["sens"] == "D" and k not in debites:
            debites.append(k)
    from .soupcons import controler_attente     # P9 : opération soupçonnée, en attente de la déclaration (Instr. BCC 15, art. 36, 4e tiret)
    usages = []
    for t, devise in debites:
        s = sortie[(t, devise)]
        if not (evenement in VERSEMENTS_ART164 and s <= 0):
            a = controler_gel(t, u, s if s > 0 else None, devise, jour, {t2: m for (t2, d2), m in credits.items() if d2 == devise})
            if a:
                usages.append((a["id"], s))
        controler_attente(t)
    return usages


def vue_autorisation(a: dict, jour) -> dict:
    from .services import nom_utilisateur
    return {"id": a["id"], "fondement": a["fondement"], "fondementLibelle": FONDEMENTS[a["fondement"]], "reference": a["reference"], "decideLe": a["decide_le"].isoformat(),
            "montant": a["montant"], "devise": a["devise"].strip(), "beneficiaire": a["beneficiaire"] or "", "finLe": a["fin_le"].isoformat() if a["fin_le"] else "",
            "reste": max(reste_autorisation(a, jour), 0), "saisiPar": nom_utilisateur(a["saisi_par"])}


def vue(g: dict, u: dict | None = None) -> dict:
    from .services import nom_utilisateur, titulaire
    t = une("select numero from tiers where id = %s", (g["tiers_id"],))
    jour = _jour_de(u)
    return {"id": g["id"], "tiersId": g["tiers_id"], "membre": t["numero"], "client": titulaire(g["tiers_id"]), "source": g["source"], "sourceLibelle": SOURCES[g["source"]],
            "decisionReference": g["decision_reference"], "decisionLe": g["decision_le"].isoformat(), "motif": g["motif"], "gelePar": nom_utilisateur(g["gele_par"]),
            "geleLe": g["gele_le"].isoformat(), "informeLe": g["informe_le"].isoformat() if g["informe_le"] else "", "referenceInformation": g["reference_information"] or "",
            "leveLe": g["leve_le"].isoformat() if g["leve_le"] else "", "referenceLevee": g["reference_levee"] or "",
            "levePar": nom_utilisateur(g["leve_par"]) if g["leve_par"] else "",
            "autorisations": [vue_autorisation(a, jour) for a in lignes("select * from autorisation_gel where gel_id = %s order by id", (g["id"],))]}


def lister(u: dict, statut: str = "actifs") -> list[dict]:
    from .services import exiger
    exiger(u)
    cond = {"actifs": "and leve_le is null", "leves": "and leve_le is not null"}.get(statut, "")
    return [vue(g, u) for g in lignes(f"select * from gel_avoirs where institution_id = %s {cond} order by gele_le desc, id desc", (u["institution_id"],))]


def geler(u: dict, d: dict) -> dict:
    """Sans délai ni notification préalable au client (art. 158 bis)"""
    from .services import exiger
    exiger(u)
    d = d if isinstance(d, dict) else {}
    numero = str(d.get("membre") or "").strip()
    source, ref, date_, motif = str(d.get("source") or ""), str(d.get("decisionReference") or "").strip(), str(d.get("decisionLe") or "").strip(), str(d.get("motif") or "").strip()
    manque = [n for v, n in ((numero, "N° client"), (source in SOURCES, "Autorité"), (ref, "Référence de la décision"), (DATE.match(date_), "Date de la décision"), (motif, "Motif")) if not v]
    if manque:
        raise ErreurMetier("À remplir : " + ", ".join(manque) + ".")
    t = une("select id from tiers where numero = %s and institution_id = %s for update", (numero, u["institution_id"]))
    if not t:
        raise ErreurMetier("Client introuvable.")
    if gel_actif(t["id"]):
        raise ErreurMetier("Les avoirs de ce client sont déjà gelés.")
    from .conformite import _jour
    gid = une("""insert into gel_avoirs (institution_id, tiers_id, source, decision_reference, decision_le, motif, gele_par, gele_le)
                 values (%s, %s, %s, %s, %s, %s, %s, %s) returning id""", (u["institution_id"], t["id"], source, ref, date_, motif, u["id"], _jour(u)))["id"]
    return vue(une("select * from gel_avoirs where id = %s", (gid,)), u)


def _gel(u: dict, gid: int) -> dict:
    g = une("select * from gel_avoirs where id = %s and institution_id = %s for update", (gid, u["institution_id"]))
    if not g:
        raise ErreurMetier("Gel introuvable.")
    return g


def informer(u: dict, gid: int, d: dict) -> dict:
    """Art. 162 : information sans délai du CONASAFIC et de la CENAREF ; loi 22/069, art. 76 : information de la BCC"""
    from .services import exiger
    exiger(u)
    d = d if isinstance(d, dict) else {}
    g = _gel(u, gid)
    if g["informe_le"]:
        raise ErreurMetier("Information déjà notée.")
    date_, ref = str(d.get("date") or "").strip(), str(d.get("reference") or "").strip()
    if not DATE.match(date_) or not ref:
        raise ErreurMetier("À remplir : date et référence de l'information.")
    executer("update gel_avoirs set informe_le = %s, reference_information = %s where id = %s", (date_, ref, gid))
    return vue(_gel(u, gid), u)


def lever(u: dict, gid: int, d: dict) -> dict:
    """La levée suit une décision de l'autorité (radiation, mainlevée : art. 121, 158 bis). L'art. 169 fonde un paiement pendant le gel, pas une levée : autoriser()"""
    from .services import exiger
    exiger(u)
    d = d if isinstance(d, dict) else {}
    g = _gel(u, gid)
    if g["leve_le"]:
        raise ErreurMetier("Gel déjà levé.")
    date_, ref = str(d.get("date") or "").strip(), str(d.get("reference") or "").strip()
    if not DATE.match(date_) or not ref:
        raise ErreurMetier("À remplir : date et référence de la décision de levée.")
    executer("update gel_avoirs set leve_le = %s, reference_levee = %s, leve_par = %s where id = %s", (date_, ref, u["id"], gid))
    return vue(_gel(u, gid), u)


def autoriser(u: dict, gid: int, d: dict) -> dict:
    """Art. 169 (Ministre ayant les finances dans ses attributions) et art. 170 (Comité national de mise en œuvre des sanctions financières ciblées) :
    le gel reste en vigueur (art. 160) ; un débit passe dans le reste de l'autorisation. Le bénéficiaire est exigé pour l'art. 169 (tiers payé)."""
    from .services import exiger
    exiger(u)
    d = d if isinstance(d, dict) else {}
    g = _gel(u, gid)
    if g["leve_le"]:
        raise ErreurMetier("Gel levé : aucune autorisation à noter.")
    fondement, ref, date_ = str(d.get("fondement") or ""), str(d.get("reference") or "").strip(), str(d.get("decideLe") or "").strip()
    devise, benef, fin, m = str(d.get("devise") or "").strip(), str(d.get("beneficiaire") or "").strip(), str(d.get("finLe") or "").strip(), d.get("montant")
    montant_ok = isinstance(m, int) and not isinstance(m, bool) and m > 0
    manque = [n for v, n in ((fondement in FONDEMENTS, "Fondement"), (ref, "Référence de la décision"), (DATE.match(date_), "Date de la décision"), (montant_ok, "Montant"),
                             (devise and valeur("select 1 from devise where code = %s", (devise,)), "Devise"), (benef or fondement == "art170", "Bénéficiaire")) if not v]
    if manque:
        raise ErreurMetier("À remplir : " + ", ".join(manque) + ".")
    if fin and (not DATE.match(fin) or fin < date_):
        raise ErreurMetier("Date de fin : le jour de la décision ou après.")
    executer("""insert into autorisation_gel (gel_id, fondement, reference, decide_le, montant, devise, beneficiaire, saisi_par, fin_le)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s)""", (gid, fondement, ref, date_, m, devise, benef or None, u["id"], fin or None))
    return vue(_gel(u, gid), u)


# ---------- A13 : listes de désignation et rapprochement (confrontation du 21/11/2026) ----------
# Loi 22/068 modifiée, art. 158 et 158 bis : gel sans délai dès la publication de la liste ; art. 161 bis : listes communiquées au secteur financier ;
# art. 168 bis : un nom identique ou similaire peut toucher une autre personne, d'où l'examen avant de geler. Format du fichier : registre T44 (à confirmer).
SOURCES_LISTE = {"onu": "Conseil de sécurité des Nations Unies", "conasafic": "Liste nationale (CONASAFIC)"}
COLONNES_LISTE = ["Nom", "Autres noms", "Date de naissance", "N° de pièce", "Référence de désignation", "Date de désignation"]


def normaliser(texte: str) -> list[str]:
    """Mots d'un nom, sans accents ni ponctuation, en capitales"""
    import unicodedata
    t = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode().upper()
    return [m for m in re.split(r"[^A-Z0-9]+", t) if m]


def _date_fr(v: str) -> str | None:
    v = (v or "").strip()
    m = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", v)
    if m:
        return f"{m[3]}-{m[2]}-{m[1]}"
    return v if DATE.match(v) else None


def importer_liste(u: dict, d: dict) -> dict:
    """Une nouvelle publication remplace la précédente de la même source : les personnes radiées sortent de la liste en vigueur"""
    from .services import exiger
    exiger(u)
    d = d if isinstance(d, dict) else {}
    source, ref, le, contenu = str(d.get("source") or ""), str(d.get("reference") or "").strip(), str(d.get("publieLe") or "").strip(), str(d.get("contenu") or "")
    manque = [n for v, n in ((source in SOURCES_LISTE, "Source"), (ref, "Référence de la publication"), (DATE.match(le), "Date de publication"), (contenu.strip(), "Fichier")) if not v]
    if manque:
        raise ErreurMetier("À remplir : " + ", ".join(manque) + ".")
    lignes_csv = [l for l in contenu.replace("\r\n", "\n").split("\n") if l.strip()]
    sep = ";" if ";" in lignes_csv[0] else ","
    entete = [c.strip().strip('"') for c in lignes_csv[0].split(sep)]
    if [normaliser(c) for c in entete[:len(COLONNES_LISTE)]] != [normaliser(c) for c in COLONNES_LISTE]:
        raise ErreurMetier("Colonnes attendues, dans cet ordre : " + " ; ".join(COLONNES_LISTE) + ".")
    entrees = []
    for n, l in enumerate(lignes_csv[1:], start=2):
        v = [c.strip().strip('"') for c in l.split(sep)] + [""] * len(COLONNES_LISTE)
        if not v[0]:
            raise ErreurMetier(f"Ligne {n} : nom manquant.")
        nais, designe = _date_fr(v[2]) if v[2] else None, _date_fr(v[5]) if v[5] else None
        if (v[2] and not nais) or (v[5] and not designe):
            raise ErreurMetier(f"Ligne {n} : date invalide (JJ/MM/AAAA).")
        entrees.append((v[0], v[1] or None, nais, v[3] or None, v[4] or None, designe))
    if not entrees:
        raise ErreurMetier("Le fichier ne contient aucune personne.")
    iid = une("""insert into liste_gel_import (institution_id, source, reference, publie_le, lignes, importe_par) values (%s, %s, %s, %s, %s, %s) returning id""",
              (u["institution_id"], source, ref, le, len(entrees), u["id"]))["id"]
    executer("update liste_gel set actif = false where institution_id = %s and source = %s and actif", (u["institution_id"], source))
    for e in entrees:
        executer("""insert into liste_gel (import_id, institution_id, source, nom, autres_noms, naissance, piece, reference, designe_le)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s)""", (iid, u["institution_id"], source, *e))
    nouvelles = rapprocher(u)
    return {"importId": iid, "lignes": len(entrees), "correspondances": nouvelles}


def _personnes(tid: int) -> list[tuple[str, str, str]]:
    """Le client, et ceux qui agissent pour lui (art. 158 bis, 4°) : dirigeant, signataires, membres du groupe, représentant légal d'un mineur
    (registre T295), mandataires en cours.
    Rend (qui, nom complet, numéro de pièce)."""
    from .services import titulaire
    p = une("select piece_numero from tiers_personne where tiers_id = %s", (tid,))
    gens = [("Client", titulaire(tid), (p or {}).get("piece_numero") or "")]
    roles = {"dirigeant": "Dirigeant", "signataire": "Signataire", "membre": "Membre du groupe", "representant_legal": "Représentant légal"}
    for r in lignes("select role, nom, postnom, prenom, piece_numero from representant where tiers_id = %s and retire_le is null", (tid,)):
        gens.append((roles.get(r["role"], r["role"]), " ".join(x for x in (r["nom"], r["postnom"], r["prenom"]) if x), r["piece_numero"] or ""))
    for r in lignes("""select nom, postnom, prenom, piece_numero from procuration where mandant_id = %s and fin_le is null and date_debut <= jour_agence()
                       and (date_fin is null or date_fin >= jour_agence())""", (tid,)):
        gens.append(("Mandataire", " ".join(x for x in (r["nom"], r["postnom"], r["prenom"]) if x), r["piece_numero"] or ""))
    return gens


def meme_nom(a: str, b: str) -> bool:
    """Tous les mots d'un nom dans l'autre, au moins deux mots ou les mêmes"""
    d, mots = set(normaliser(a)), set(normaliser(b))
    return bool(d and mots and (d <= mots or mots <= d) and (min(len(d), len(mots)) >= 2 or d == mots))


def _correspond(nom: str, piece: str, entree: dict) -> str | None:
    """Même numéro de pièce, ou tous les mots du nom désigné (ou d'un de ses autres noms) dans le nom de la personne, ou l'inverse"""
    if piece and entree["piece"] and normaliser(piece) == normaliser(entree["piece"]):
        return "Même numéro de pièce"
    for designe in [entree["nom"]] + [x for x in re.split(r"[|/]", entree["autres_noms"] or "") if x.strip()]:
        if meme_nom(designe, nom):
            return f"Nom : {designe.strip()}"
    return None


def rapprocher(u: dict, tiers_ids: list[int] | None = None) -> int:
    """Rapproche les clients (tous, ou ceux donnés) de la liste en vigueur ; rend le nombre de correspondances nouvelles, à examiner"""
    entrees = lignes("select * from liste_gel where institution_id = %s and actif", (u["institution_id"],))
    if not entrees:
        return 0
    ids = tiers_ids if tiers_ids is not None else [r["id"] for r in lignes(
        "select id from tiers where institution_id = %s and statut not in ('resilie')", (u["institution_id"],))]
    n = 0
    for tid in ids:
        for qui, nom, piece in _personnes(tid):
            for e in entrees:
                raison = _correspond(nom, piece, e)
                if raison and une("""insert into correspondance_gel (institution_id, tiers_id, liste_id, personne, raison) values (%s, %s, %s, %s, %s)
                                     on conflict do nothing returning id""", (u["institution_id"], tid, e["id"], f"{qui} : {nom}", raison)):
                    n += 1
    return n


def vue_correspondance(c: dict) -> dict:
    from .services import nom_utilisateur, titulaire
    e = une("select * from liste_gel where id = %s", (c["liste_id"],))
    return {"id": c["id"], "tiersId": c["tiers_id"], "membre": une("select numero from tiers where id = %s", (c["tiers_id"],))["numero"], "client": titulaire(c["tiers_id"]),
            "personne": c["personne"], "raison": c["raison"], "source": SOURCES_LISTE.get(e["source"], e["source"]), "designe": e["nom"], "autresNoms": e["autres_noms"] or "",
            "naissance": e["naissance"].isoformat() if e["naissance"] else "", "piece": e["piece"] or "", "referenceDesignation": e["reference"] or "",
            "statut": c["statut"], "observation": c["observation"] or "", "traitePar": nom_utilisateur(c["traite_par"]) if c["traite_par"] else "",
            "traiteLe": c["traite_le"].date().isoformat() if c["traite_le"] else ""}


def listes(u: dict) -> dict:
    """Publications importées et correspondances, à examiner d'abord"""
    from .services import exiger, nom_utilisateur
    exiger(u)
    imports = [{"id": r["id"], "source": SOURCES_LISTE[r["source"]], "reference": r["reference"], "publieLe": r["publie_le"].isoformat(), "lignes": r["lignes"],
                "importePar": nom_utilisateur(r["importe_par"]), "importeLe": r["importe_le"].date().isoformat(),
                "enVigueur": bool(valeur("select 1 from liste_gel where import_id = %s and actif limit 1", (r["id"],)))}
               for r in lignes("select * from liste_gel_import where institution_id = %s order by importe_le desc, id desc", (u["institution_id"],))]
    corr = [vue_correspondance(c) for c in lignes("""select * from correspondance_gel where institution_id = %s
                                                      order by statut <> 'a_examiner', cree_le desc, id desc""", (u["institution_id"],))]
    return {"imports": imports, "correspondances": corr, "colonnes": COLONNES_LISTE}


def examiner(u: dict, cid: int, d: dict) -> dict:
    """Confirmer : la personne est bien la personne désignée, les avoirs du client sont gelés sans délai (art. 158 bis). Écarter : homonyme, avec
    l'observation qui le montre (art. 168 bis : date de naissance, pièce)."""
    from .services import exiger
    from .conformite import _jour
    exiger(u)
    d = d if isinstance(d, dict) else {}
    c = une("select * from correspondance_gel where id = %s and institution_id = %s for update", (cid, u["institution_id"]))
    if not c:
        raise ErreurMetier("Correspondance introuvable.")
    if c["statut"] != "a_examiner":
        raise ErreurMetier("Correspondance déjà examinée.")
    decision, obs = str(d.get("decision") or ""), str(d.get("observation") or "").strip()
    if decision not in ("confirmee", "ecartee"):
        raise ErreurMetier("Décision : confirmer ou écarter.")
    if decision == "ecartee" and not obs:
        raise ErreurMetier("Observation : ce qui montre que ce n'est pas la personne désignée (loi 22/068, art. 168 bis).")
    executer("update correspondance_gel set statut = %s, observation = %s, traite_par = %s, traite_le = now() where id = %s", (decision, obs or None, u["id"], cid))
    if decision == "confirmee" and not gel_actif(c["tiers_id"]):
        e = une("select * from liste_gel where id = %s", (c["liste_id"],))
        imp = une("select * from liste_gel_import where id = %s", (e["import_id"],))
        executer("""insert into gel_avoirs (institution_id, tiers_id, source, decision_reference, decision_le, motif, gele_par, gele_le)
                    values (%s, %s, %s, %s, %s, %s, %s, %s)""",
                 (u["institution_id"], c["tiers_id"], e["source"], e["reference"] or imp["reference"], e["designe_le"] or imp["publie_le"],
                  f"Personne désignée ({c['personne']}) : liste {SOURCES_LISTE[e['source']]}, publication {imp['reference']}", u["id"], _jour(u)))
    return vue_correspondance(une("select * from correspondance_gel where id = %s", (cid,)))


def exiger_correspondances_examinees(tid: int) -> None:
    """Pas de visa tant qu'une correspondance avec une liste de gel attend l'examen de la conformité (art. 158 bis : sans délai)"""
    if valeur("select 1 from correspondance_gel where tiers_id = %s and statut = 'a_examiner' limit 1", (tid,)):
        raise ErreurMetier("Correspondance avec une liste de gel à examiner d'abord (Conformité > Lutte anti-blanchiment, onglet Gel des avoirs ; "
                           "loi 22/068, art. 158 bis).")


# ---------- Loi 22/068, art. 163 (non modifié par la loi 25/048) : virement au profit d'une personne gelée, ou reçu d'elle (registre T309) ----------
TABLES_163 = {"compta": "operation_comptable", "banque": "operation_banque"}
RECUS_163 = ("virement", "virement_client")         # al. 3 : l'ordre reçu d'une personne gelée au profit d'un client


def _designe(institution_id: int, nom: str) -> str | None:
    """Nom rapproché de la liste de gel en vigueur, comme les clients (art. 158 bis ; art. 168 bis pour l'homonyme)"""
    if not (nom or "").strip():
        return None
    return next((e["nom"] for e in lignes("select * from liste_gel where institution_id = %s and actif", (institution_id,)) if _correspond(nom, "", e)), None)


def personne_gelee_du_virement(table: str, o: dict) -> str | None:
    """La raison de suspendre l'ordre, ou None. Compte à compte et tontine vers DAV : récepteur gelé ; domiciliation : un compte de la liste dont le
    titulaire est gelé ; prélèvement vers une banque : bénéficiaire sur la liste de gel ; virement reçu par la banque : donneur d'ordre sur la liste.
    Une décision de l'autorité judiciaire déjà notée fait exécuter l'ordre reçu (al. 4)."""
    from .services import json_lu, titulaire
    if o.get("gel_decision_judiciaire"):
        return None
    t = o["type"]
    depot = lambda cid: une("select c.numero, c.tiers_id, t.numero as client from compte_depot c join tiers t on t.id = c.tiers_id where c.id = %s", (cid,)) if cid else None
    if table == "operation_comptable" and t in ("compte_a_compte", "tontine_dav"):
        e, r = depot(o["compte_depot_id"]), depot(o["compte_depot_dest_id"])
        if r and r["tiers_id"] != (e or {}).get("tiers_id") and gel_actif(r["tiers_id"]):
            return f"récepteur {r['client']} {titulaire(r['tiers_id'])}, avoirs gelés"
        return None
    if table == "operation_comptable" and t == "domiciliation":
        for x in json_lu(o["lignes"]) or []:
            c = depot(x.get("compteDepotId"))
            if c and gel_actif(c["tiers_id"]):
                return f"compte {c['numero']} de {c['client']} {titulaire(c['tiers_id'])}, avoirs gelés"
        return None
    bancaire = table == "operation_banque" or any(str(x.get("compte", "")).startswith("56") for x in json_lu(o.get("lignes")) or [])
    if not bancaire:
        return None
    if t in ("prelevement", "prelevement_client"):
        nom = (json_lu(o.get("beneficiaire")) or {}).get("nom", "")
        d = _designe(o["institution_id"], nom)
        return f"bénéficiaire {nom}, personne désignée {d}" if d else None
    if t in RECUS_163:
        nom = (json_lu(o.get("donneur_ordre")) or {}).get("nom", "")
        d = _designe(o["institution_id"], nom)
        return f"donneur d'ordre {nom}, personne désignée {d}" if d else None
    return None


def message_suspension(o: dict) -> str:
    if o["type"] in RECUS_163:
        return f"Virement suspendu : {o['gel_motif']} (loi 22/068, art. 163). Informer sans délai le requérant et la CENAREF."
    return f"Virement suspendu : {o['gel_motif']} (loi 22/068, art. 163). Informer sans délai le CONASAFIC."


def controler_virement(u: dict, table: str, oid: int) -> str | None:
    """À la saisie, au visa et à la validation : l'ordre qui correspond est gardé au statut « suspendue » (ni visé, ni validé, ni comptabilisé), sans erreur.
    L'ordre d'un client (al. 1 et 2) : le montant est bloqué sur le compte émetteur, les fonds sont gelés. Rend l'avertissement, ou None."""
    o = une(f"select * from {table} where id = %s", (oid,))
    raison = personne_gelee_du_virement(table, o) if o and o["statut"] in ("saisie", "visee") else None
    if not raison:
        return None
    bid = None
    if o["type"] not in RECUS_163 and o["compte_depot_id"]:
        bid = valeur("insert into blocage (compte_id, montant, motif, pose_par) values (%s, %s, %s, %s) returning id",
                     (o["compte_depot_id"], o["montant"], f"Loi 22/068, art. 163, al. 2 : virement n° {o['id']:06d} suspendu", u["id"]))
    executer(f"update {table} set statut = 'suspendue', gel_motif = %s, gel_blocage_id = %s where id = %s", (raison, bid, oid))
    return message_suspension({**o, "gel_motif": raison})


def vue_suspension(table: str, o: dict) -> dict:
    from .services import nom_utilisateur, titulaire
    from .operations_compta import TYPES as TYPES_OC
    from .banque_operations import TYPES as TYPES_BQ
    c = une("select c.numero, c.tiers_id, t.numero as client from compte_depot c join tiers t on t.id = c.tiers_id where c.id = %s", (o["compte_depot_id"],)) \
        if o["compte_depot_id"] else None
    source = next(k for k, v in TABLES_163.items() if v == table)
    return {"source": source, "id": o["id"], "transaction": f"{o['id']:06d}", "operation": (TYPES_OC if source == "compta" else TYPES_BQ)[o["type"]],
            "recu": o["type"] in RECUS_163, "date": o["date_operation"].isoformat(), "libelle": o["libelle"] or "", "montant": o["montant"], "devise": o["devise"].strip(),
            "compte": c["numero"] if c else "", "client": f"{c['client']} {titulaire(c['tiers_id'])}" if c else "", "raison": o["gel_motif"] or "",
            "statut": o["statut"], "informer": "le requérant et la CENAREF" if o["type"] in RECUS_163 else "le CONASAFIC",
            "informeLe": o["gel_informe_le"].isoformat() if o["gel_informe_le"] else "", "referenceInformation": o["gel_reference_information"] or "",
            "decisionJudiciaire": o["gel_decision_judiciaire"] or "", "executeLe": o["gel_execute_le"].isoformat() if o["gel_execute_le"] else "",
            "executePar": nom_utilisateur(o["gel_execute_par"]) if o["gel_execute_par"] else ""}


def suspendus(u: dict, en_cours: bool = False) -> list[dict]:
    """Les ordres suspendus (art. 163), en cours d'abord ; en_cours : seulement ceux qui attendent encore (file des opérations en attente). Dans la file,
    les opérations de la comptabilité sont celles de son agence, comme le reste de la file (attente.SOURCES ; registre T213) ; l'utilisateur sans agence
    les voit toutes."""
    from .cloison import clause
    from .services import exiger
    exiger(u)
    res = []
    for table in TABLES_163.values():
        cond = "statut = 'suspendue'" if en_cours else "gel_motif is not null"
        ag, pa = clause(u, "agence_id") if en_cours and table == "operation_comptable" else ("", ())
        res += [vue_suspension(table, o) for o in lignes(f"select * from {table} where institution_id = %s and {cond}{ag}", (u["institution_id"], *pa))]
    if en_cours:                                    # la file des opérations en attente ne montre pas la raison (Instr. BCC 15, art. 62)
        res = [{**x, "raison": ""} for x in res]
    return sorted(res, key=lambda x: (x["statut"] != "suspendue", x["date"], x["source"], x["id"]))


def _suspendu(u: dict, source: str, oid: int) -> tuple[str, dict]:
    table = TABLES_163.get(source)
    o = une(f"select * from {table} where id = %s and institution_id = %s for update", (oid, u["institution_id"])) if table else None
    if not o or o["statut"] != "suspendue":
        raise ErreurMetier("Virement suspendu introuvable.")
    return table, o


def informer_suspension(u: dict, source: str, oid: int, d: dict) -> dict:
    """Al. 1 : information sans délai du CONASAFIC ; al. 3 : du requérant et de la CENAREF"""
    from .services import exiger
    exiger(u)
    d = d if isinstance(d, dict) else {}
    table, o = _suspendu(u, source, oid)
    if o["gel_informe_le"]:
        raise ErreurMetier("Information déjà notée.")
    date_, ref = str(d.get("date") or "").strip(), str(d.get("reference") or "").strip()
    if not DATE.match(date_) or not ref:
        raise ErreurMetier("À remplir : date et référence de l'information.")
    executer(f"update {table} set gel_informe_le = %s, gel_reference_information = %s where id = %s", (date_, ref, oid))
    return vue_suspension(table, une(f"select * from {table} where id = %s", (oid,)))


def executer_suspension(u: dict, source: str, oid: int, d: dict) -> dict:
    """L'ordre reprend la chaîne habituelle (saisie, visa, validation) quand plus rien ne correspond (gel levé, personne radiée de la liste). L'ordre reçu
    d'une personne gelée (al. 3) reprend aussi sur la décision de l'autorité judiciaire compétente (al. 4) ; l'ordre d'un client au profit d'une personne
    gelée (al. 1), non : ses fonds sont gelés (al. 2), sans exception. Le blocage prend fin."""
    from .services import exiger
    from .conformite import _jour
    exiger(u)
    d = d if isinstance(d, dict) else {}
    table, o = _suspendu(u, source, oid)
    decision = str(d.get("decisionJudiciaire") or "").strip()
    recu = o["type"] in RECUS_163
    if decision and not recu:
        raise ErreurMetier("Décision de l'autorité judiciaire : elle ne fait exécuter que l'ordre reçu d'une personne gelée (loi 22/068, art. 163, al. 4).")
    if not decision and personne_gelee_du_virement(table, o):
        raise ErreurMetier("Exécution : la référence de la décision de l'autorité judiciaire compétente (loi 22/068, art. 163, al. 4), tant que la personne reste gelée."
                           if recu else "Exécution : la personne reste gelée ; les fonds du virement suspendu sont gelés (loi 22/068, art. 163, al. 2).")
    executer(f"""update {table} set statut = 'saisie', vise_par = null, vise_le = null, gel_decision_judiciaire = %s, gel_execute_le = %s, gel_execute_par = %s
                 where id = %s""", (decision or None, _jour(u), u["id"], oid))
    if o["gel_blocage_id"]:
        executer("update blocage set fin = now(), leve_par = %s, motif_levee = 'Virement exécuté (loi 22/068, art. 163)' where id = %s", (u["id"], o["gel_blocage_id"]))
    return vue_suspension(table, une(f"select * from {table} where id = %s", (oid,)))
