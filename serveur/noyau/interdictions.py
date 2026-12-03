"""Interdiction judiciaire d'émettre ou de se faire délivrer un instrument de paiement (loi 18/019, art. 89 à 92 ; Instr. BCC 52, art. 10).
Art. 91 : elle entraîne l'incapacité d'établir ou de se faire délivrer un instrument de paiement (ordre de virement, avis de prélèvement : art. 3, 19°) ;
prononcée pour deux à cinq ans ; sans mainlevée, la faculté ne revient qu'à l'issue de cinq ans comptés du prononcé de la décision coulée en force de
chose jugée. La durée prononcée est notée ; la fin retenue est celle de l'al. 2. Mêmes règles que web/src/donnees/api.ts (interdictions)."""
import re
from datetime import date

from .bd import ErreurMetier, executer, lignes, une, valeur
from .fuseau import jour_agence
from .services import exiger, journee_courante


def jour(u: dict) -> date:
    j = journee_courante(u)
    return date.fromisoformat(j["date"]) if j else jour_agence(u)


def fin(prononcee: date) -> date:
    """Cinq ans après le prononcé (art. 91, al. 2) ; un 29 février finit le 28"""
    try:
        return prononcee.replace(year=prononcee.year + 5)
    except ValueError:
        return prononcee.replace(year=prononcee.year + 5, day=28)


def toutes(institution_id: int, tiers_id: int) -> list[dict]:
    """Les interdictions du client, la dernière notée en tête"""
    return lignes("select * from interdiction_judiciaire where institution_id = %s and tiers_id = %s order by id desc", (institution_id, tiers_id))


def court(x: dict | None, j: date) -> bool:
    return bool(x) and x["prononcee_le"] <= j < fin(x["prononcee_le"]) and not (x["mainlevee_le"] and x["mainlevee_le"] <= j)


def courante(institution_id: int, tiers_id: int, j: date) -> dict | None:
    """Chaque interdiction se juge seule : celle qui court, quel que soit l'ordre des prononcés"""
    return next((x for x in toutes(institution_id, tiers_id) if court(x, j)), None)


def derniere(institution_id: int, tiers_id: int, j: date) -> dict | None:
    """Pour la fiche : celle qui court, sinon la dernière notée"""
    l = toutes(institution_id, tiers_id)
    return next((x for x in l if court(x, j)), l[0] if l else None)


def vue(x: dict | None, j: date) -> dict | None:
    if not x:
        return None
    return {"id": x["id"], "prononceeLe": x["prononcee_le"].isoformat(), "dureeAns": x["duree_ans"], "reference": x["reference"],
            "mainleveeLe": x["mainlevee_le"].isoformat() if x["mainlevee_le"] else "", "mainleveeReference": x["mainlevee_reference"] or "", "enCours": court(x, j)}


def de_tiers(u: dict, tiers_id: int) -> dict | None:
    """Pour la fiche du membre (lire_tiers)"""
    j = jour(u)
    return vue(derniere(u["institution_id"], tiers_id, j), j)


def en_cours(institution_id: int, tiers_id: int, j: date) -> bool:
    return courante(institution_id, tiers_id, j) is not None


def refuser(u: dict, tiers_id: int) -> None:
    """Aucun ordre de virement ni autorisation de prélèvement d'un client frappé d'interdiction judiciaire (art. 91)"""
    if en_cours(u["institution_id"], tiers_id, jour(u)):
        numero = valeur("select numero from tiers where id = %s", (tiers_id,))
        raise ErreurMetier(f"Client {numero} : interdiction judiciaire en cours, il ne peut établir ni ordre de virement ni autorisation de prélèvement (loi 18/019, art. 91).")


def _date(d: dict, k: str) -> str:
    v = d.get(k)
    return v if isinstance(v, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", v) else ""


def noter(u: dict, tid: int, d: dict) -> dict:
    exiger(u)
    d = d if isinstance(d, dict) else {}
    if not une("select 1 from tiers where id = %s and institution_id = %s for update", (tid, u["institution_id"])):
        raise ErreurMetier("Client introuvable.")
    le, ref, duree = _date(d, "prononceeLe"), d.get("reference").strip() if isinstance(d.get("reference"), str) else "", d.get("dureeAns")
    duree = duree if isinstance(duree, int) and not isinstance(duree, bool) else None
    manque = [nom for nom, ok in (("Interdiction judiciaire prononcée le", le), ("Durée (ans)", duree is not None), ("Référence", ref)) if not ok]
    if manque:
        raise ErreurMetier(f"À remplir : {', '.join(manque)}.")
    if not 2 <= duree <= 5:
        raise ErreurMetier("Durée (ans) : de deux à cinq ans (loi 18/019, art. 91).")
    j = jour(u)
    if le > j.isoformat():
        raise ErreurMetier("La date du prononcé ne peut pas dépasser la journée ouverte.")
    if en_cours(u["institution_id"], tid, j):
        raise ErreurMetier("Une interdiction judiciaire est déjà en cours pour ce client.")
    executer("""insert into interdiction_judiciaire (institution_id, tiers_id, prononcee_le, duree_ans, reference, notee_par) values (%s, %s, %s, %s, %s, %s)""",
             (u["institution_id"], tid, le, duree, ref, u["id"]))
    return de_tiers(u, tid)


def mainlevee(u: dict, tid: int, d: dict) -> dict:
    exiger(u)
    d = d if isinstance(d, dict) else {}
    x = next((y for y in toutes(u["institution_id"], tid) if not y["mainlevee_le"]), None) if isinstance(tid, int) else None   # la dernière notée non levée
    if not x:
        raise ErreurMetier("Aucune interdiction judiciaire à lever pour ce client.")
    le, ref = _date(d, "mainleveeLe"), d.get("reference").strip() if isinstance(d.get("reference"), str) else ""
    manque = [nom for nom, ok in (("Mainlevée le", le), ("Référence", ref)) if not ok]
    if manque:
        raise ErreurMetier(f"À remplir : {', '.join(manque)}.")
    if le > jour(u).isoformat():
        raise ErreurMetier("La date de la mainlevée ne peut pas dépasser la journée ouverte.")
    if le < x["prononcee_le"].isoformat():
        raise ErreurMetier("La mainlevée précède le prononcé de l'interdiction.")
    executer("update interdiction_judiciaire set mainlevee_le = %s, mainlevee_reference = %s, mainlevee_par = %s, mainlevee_notee_le = now() where id = %s",
             (le, ref, u["id"], x["id"]))
    return de_tiers(u, tid)
