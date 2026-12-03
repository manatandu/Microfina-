"""Écart E07 (docs/reglementaire/ECARTS-2026-11-15.md) : gestion des plaintes, Instr. BCC 39 ; loi 11/020, art. 61.
Art. 3 et 4 : reçues dans tous les points d'exploitation ; art. 7 : numéro de référence unique remis au client ; art. 10 : canaux ; art. 5 : suite
dans 45 jours calendaires au plus ; art. 15 : plainte fondée, réparation immédiate, ou dans les 45 jours ouvrables pour une opération avec l'extérieur ;
art. 17 : dossier gardé dix ans ; art. 19 : rapport trimestriel.
Instr. BCC 65, art. 21 et 22 : réclamation sur des informations transmises à un bureau d'information sur le crédit, accusé de réception, transmission au
bureau concerné dans les cinq jours ouvrables de sa réception, par tout moyen laissant trace écrite (registre T388).
Mêmes règles que web/src/donnees/api.ts (plaintes)."""
import re
import uuid
from datetime import date, timedelta

from .bd import ErreurMetier, executer, lignes, une, valeur, verrou_numero
from .services import exiger, journee_courante, nom_utilisateur, titulaire
from .fuseau import jour_agence
from .cip import echeance as jours_ouvrables, jours_feries

CANAUX = {"personne": "En personne", "lettre": "Lettre", "fax": "Fax", "courriel": "Courrier électronique", "formulaire": "Formulaire en ligne",
          "telephone": "Téléphone", "autre": "Autre canal"}
PROVENANCES = {"siege": "Siège", "agence": "Agence", "guichet": "Guichet", "autre": "Autre"}
NATURES = {"depot": "Dépôt", "retrait": "Retrait", "credit": "Crédit", "gestion_compte": "Gestion de compte", "frais": "Frais et commissions",
           "accueil": "Accueil et service", "paiement": "Opération de paiement non autorisée ou mal exécutée",
           "bic": "Rapport d'un bureau d'information sur le crédit", "autre": "Autre"}
DELAI_JOURS = 45                     # art. 5 : jours calendaires
DELAI_PAIEMENT = 30                  # loi 18/019, art. 45, al. 2 et art. 46 : trente jours calendaires à compter de la réception de la réclamation
DELAI_BIC = 5                        # Instr. BCC 65, art. 22 : jours ouvrables, de la réception à la transmission au bureau
DELAI_REPARATION = 45                # art. 15, al. 2 : jours ouvrables, opérations avec l'extérieur, comptés de la réponse qui juge la plainte fondée (point de départ déduit, registre T365)


def vue(x: dict, jour: str, feries: frozenset = frozenset()) -> dict:
    ech = (jours_ouvrables(x["recue_le"], feries, DELAI_BIC) if x["nature"] == "bic"
           else x["recue_le"] + timedelta(days=DELAI_PAIEMENT if x["nature"] == "paiement" else DELAI_JOURS)).isoformat()
    # Art. 15, al. 2 : réparation d'une plainte fondée portant sur une opération avec l'extérieur, dans les 45 jours ouvrables (registre T365)
    rep = jours_ouvrables(x["repondue_le"], feries, DELAI_REPARATION).isoformat() if x["fondee"] and x["operation_exterieur"] else ""
    return {"id": x["id"], "reference": x["reference"], "recueLe": x["recue_le"].isoformat(), "echeance": ech,
            "enRetard": x["statut"] == "recue" and jour > ech, "tiersId": x["tiers_id"],
            "membre": valeur("select numero from tiers where id = %s", (x["tiers_id"],)) if x["tiers_id"] else "",
            "plaignant": x["plaignant"], "contact": x["contact"] or "", "canal": x["canal"], "canalLibelle": CANAUX[x["canal"]],
            "provenance": x["provenance"], "provenanceLibelle": PROVENANCES[x["provenance"]], "nature": x["nature"], "natureLibelle": NATURES[x["nature"]],
            "objet": x["objet"], "bureau": x["bureau"] or "", "agence": valeur("select nom from agence where id = %s", (x["agence_id"],)),
            "enregistreePar": nom_utilisateur(x["enregistree_par"]), "statut": x["statut"], "fondee": x["fondee"], "reponse": x["reponse"] or "",
            "reparation": x["reparation"] or "", "repondueLe": x["repondue_le"].isoformat() if x["repondue_le"] else "",
            "repondueePar": nom_utilisateur(x["repondue_par"]) if x["repondue_par"] else "", "operationExterieur": x["operation_exterieur"],
            "repareeLe": x["reparee_le"].isoformat() if x["reparee_le"] else "", "echeanceReparation": rep,
            "reparationEnRetard": bool(rep) and not x["reparee_le"] and jour > rep}


def _jour(u) -> str:
    j = journee_courante(u)
    return j["date"] if j else jour_agence(u).isoformat()


def enregistrer(u: dict, d: dict) -> dict:
    exiger(u)
    d = d if isinstance(d, dict) else {}
    try:
        cle = str(uuid.UUID(str(d.get("cle"))))
    except ValueError:
        raise ErreurMetier("Clé d'opération invalide.")
    prec = une("select * from plainte where cle_idempotence = %s", (cle,))
    if prec:
        return vue(prec, _jour(u), jours_feries(u["institution_id"]))
    t = lambda k: str(d.get(k) or "").strip()
    jour = _jour(u)
    recue = t("recueLe") or jour
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", recue) or recue > jour:
        raise ErreurMetier("Date de réception invalide : au plus la journée en cours.")
    tid = d.get("tiersId")
    if tid is not None and not (isinstance(tid, int) and une("select 1 from tiers where id = %s and institution_id = %s", (tid, u["institution_id"]))):
        raise ErreurMetier("Client introuvable.")
    plaignant = titulaire(tid) if tid else t("plaignant")
    manque = [n for v, n in ((plaignant, "Plaignant"), (t("objet"), "Objet de la plainte")) if not v]
    if manque:
        raise ErreurMetier("À remplir : " + ", ".join(manque) + ".")
    if t("canal") not in CANAUX or t("provenance") not in PROVENANCES or t("nature") not in NATURES:
        raise ErreurMetier("Choisir le canal, la provenance et la nature de l'opération (Instr. BCC 39, art. 10 et 19).")
    if t("nature") == "bic" and not t("bureau"):
        raise ErreurMetier("À remplir : bureau d'information sur le crédit concerné (Instr. BCC 65, art. 22).")
    # Art. 4 : le client peut s'adresser directement à l'Unité Centrale ; reçue par un utilisateur de « Toutes les agences », la plainte se rattache
    # à l'agence cochée Siège (registre T364)
    agence = u["agence_id"] or valeur("select id from agence where institution_id = %s and siege and not supprime", (u["institution_id"],))
    if not agence:
        raise ErreurMetier("Cocher l'agence Siège (Paramétrage > Info société > Agence) : la plainte reçue par l'Unité Centrale s'y rattache (Instr. BCC 39, art. 4).")
    verrou_numero("plainte", u["institution_id"])
    n = int(valeur("select count(*) + 1 from plainte where institution_id = %s and extract(year from recue_le) = %s", (u["institution_id"], int(recue[:4]))))
    ref = f"PL-{recue[:4]}-{n:06d}"                          # art. 7 : référence unique, transmise au client
    pid = valeur("""insert into plainte (institution_id, agence_id, reference, cle_idempotence, recue_le, tiers_id, plaignant, contact, canal, provenance, nature,
                    objet, enregistree_par, bureau) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id""",
                 (u["institution_id"], agence, ref, cle, recue, tid, plaignant, t("contact") or None, t("canal"), t("provenance"), t("nature"),
                  t("objet"), u["id"], t("bureau") if t("nature") == "bic" else None))
    return vue(une("select * from plainte where id = %s", (pid,)), jour, jours_feries(u["institution_id"]))


def lister(u: dict, statut: str = "", du: str = "", au: str = "") -> list[dict]:
    exiger(u)
    if statut not in ("", "recue", "repondue"):
        raise ErreurMetier("Statut inconnu.")
    jour, feries = _jour(u), jours_feries(u["institution_id"])
    return [vue(x, jour, feries) for x in lignes("""select * from plainte where institution_id = %(i)s and (%(s)s = '' or statut = %(s)s)
                                            and recue_le >= coalesce(nullif(%(du)s, '')::date, recue_le) and recue_le <= coalesce(nullif(%(au)s, '')::date, recue_le) order by recue_le desc, id desc""",
                                         {"i": u["institution_id"], "s": statut, "du": du, "au": au})]


def repondre(u: dict, pid: int, d: dict) -> dict:
    """Art. 5 et 15 : la suite, et la réparation quand la plainte est fondée. Réponse réservée au chef d'agence : le droit de l'écran ne suffit pas"""
    exiger(u)
    if "chef_agence" not in u["roles"]:
        raise ErreurMetier("Réservé au profil « chef d'agence » : la réponse engage l'institution.", 403)
    d = d if isinstance(d, dict) else {}
    x = une("select * from plainte where id = %s and institution_id = %s for update", (pid, u["institution_id"]))
    if not x or x["statut"] != "recue":
        raise ErreurMetier("Cette plainte n'attend plus de réponse.")
    t = lambda k: str(d.get(k) or "").strip()
    jour = _jour(u)
    if x["nature"] == "bic":
        # Instr. BCC 65, art. 22 : la suite est la transmission au bureau, sa date et la référence de sa trace écrite ; ni « fondée » ni réparation
        le = t("repondueLe")
        try:
            date.fromisoformat(le) if re.match(r"^\d{4}-\d{2}-\d{2}$", le) else None   # date bien formée mais qui n'existe pas (2026-11-31)
        except ValueError:
            le = ""
        if not le or not t("reponse"):
            raise ErreurMetier("À remplir : date de transmission au bureau et référence de la trace écrite (Instr. BCC 65, art. 22).")
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", le) or le > jour or le < x["recue_le"].isoformat():
            raise ErreurMetier("La date de transmission ne peut pas précéder la réception ni dépasser la journée ouverte.")
        executer("update plainte set statut = 'repondue', reponse = %s, repondue_le = %s, repondue_par = %s where id = %s", (t("reponse"), le, u["id"], pid))
        return vue(une("select * from plainte where id = %s", (pid,)), jour, jours_feries(u["institution_id"]))
    fondee = d.get("fondee")
    if not isinstance(fondee, bool):
        raise ErreurMetier("Dire si la plainte est fondée.")
    if not t("reponse"):
        raise ErreurMetier("À remplir : réponse au plaignant.")
    if fondee and not t("reparation"):
        raise ErreurMetier("Plainte fondée : décrire la réparation (Instr. BCC 39, art. 15).")
    exterieur = d.get("operationExterieur")
    if fondee and not isinstance(exterieur, bool):
        raise ErreurMetier("Plainte fondée : dire si elle porte sur une opération avec l'extérieur (Instr. BCC 39, art. 15).")
    le = t("repondueLe") or jour
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", le) or le > jour or le < x["recue_le"].isoformat():
        raise ErreurMetier("Date de réponse invalide.")
    # Art. 15, al. 1 : réparée immédiatement, à la date de la réponse ; al. 2 : opération avec l'extérieur, la réparation se note ensuite (reparer)
    executer("""update plainte set statut = 'repondue', fondee = %s, reponse = %s, reparation = %s, repondue_le = %s, repondue_par = %s,
                operation_exterieur = %s, reparee_le = %s where id = %s""",
             (fondee, t("reponse"), t("reparation") or None, le, u["id"], exterieur if fondee else None, le if fondee and not exterieur else None, pid))
    return vue(une("select * from plainte where id = %s", (pid,)), jour, jours_feries(u["institution_id"]))


def reparer(u: dict, pid: int, d: dict) -> dict:
    """Art. 15, al. 2 : date de la réparation d'une plainte fondée portant sur une opération avec l'extérieur, due dans les 45 jours ouvrables (registre T365)"""
    exiger(u)
    if "chef_agence" not in u["roles"]:
        raise ErreurMetier("Réservé au profil « chef d'agence » : la réponse engage l'institution.", 403)
    d = d if isinstance(d, dict) else {}
    x = une("select * from plainte where id = %s and institution_id = %s for update", (pid, u["institution_id"]))
    if not x or not x["fondee"] or not x["operation_exterieur"] or x["reparee_le"]:
        raise ErreurMetier("Cette plainte n'attend pas de réparation.")
    jour = _jour(u)
    le = str(d.get("repareeLe") or "").strip() or jour
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", le) or le > jour or le < x["repondue_le"].isoformat():
        raise ErreurMetier("Date de réparation invalide.")
    executer("update plainte set reparee_le = %s where id = %s", (le, pid))
    return vue(une("select * from plainte where id = %s", (pid,)), jour, jours_feries(u["institution_id"]))


def rapport(u: dict, du: str, au: str) -> dict:
    """Art. 19 : rapport trimestriel à la BCC (nombre et dates, provenance, canaux, nature des transactions, suites)"""
    exiger(u)
    for v, nom in ((du, "Du"), (au, "Au")):
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", v or ""):
            raise ErreurMetier(f"À remplir : {nom}.")
    l = lister(u, "", du, au)
    compte = lambda k, libelles: [{"cle": c, "libelle": n, "nombre": sum(1 for x in l if x[k] == c)} for c, n in libelles.items()]
    suites = {"fondee": sum(1 for x in l if x["fondee"] is True), "nonFondee": sum(1 for x in l if x["fondee"] is False),
              "enCours": sum(1 for x in l if x["statut"] == "recue"), "horsDelai": sum(1 for x in l if x["statut"] == "repondue" and x["repondueLe"] > x["echeance"])}
    return {"du": du, "au": au, "total": len(l), "provenances": compte("provenance", PROVENANCES), "canaux": compte("canal", CANAUX),
            "natures": compte("nature", NATURES), "suites": suites, "plaintes": l}
