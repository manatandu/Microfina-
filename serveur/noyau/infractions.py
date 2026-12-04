"""Choix du porteur, q04 (04/12/2026) : client concerné par une infraction de blanchiment de capitaux et de financement du terrorisme et de la prolifération,
déclaré à la CIP/SRLBC-FTP (Instr. BCC 52, art. 24 et 25) sur une décision judiciaire notifiée : poursuite ou condamnation, datée et référencée.
La déclaration de soupçon à la CENAREF ne s'y déclare pas : elle est confidentielle (loi 22/068, art. 93). Mêmes règles que web/src/donnees/api.ts (infractions)."""
import re
from datetime import date

from .bd import ErreurMetier, executer, une
from .fuseau import jour_agence
from .services import exiger, journee_courante

NATURES = {"poursuite": "Poursuite", "condamnation": "Condamnation"}


def jour(u: dict) -> date:
    j = journee_courante(u)
    return date.fromisoformat(j["date"]) if j else jour_agence(u)


def de_tiers(u: dict, tid: int) -> dict | None:
    """Pour la fiche du membre : la dernière décision notée"""
    x = une("select * from infraction_blanchiment where institution_id = %s and tiers_id = %s order by id desc limit 1", (u["institution_id"], tid))
    return {"id": x["id"], "decisionLe": x["decision_le"].isoformat(), "nature": x["nature"], "reference": x["reference"]} if x else None


def noter(u: dict, tid: int, d: dict) -> dict | None:
    exiger(u)
    d = d if isinstance(d, dict) else {}
    if not une("select 1 from tiers where id = %s and institution_id = %s for update", (tid, u["institution_id"])):
        raise ErreurMetier("Client introuvable.")
    le = d.get("decisionLe") if isinstance(d.get("decisionLe"), str) and re.match(r"^\d{4}-\d{2}-\d{2}$", d.get("decisionLe")) else ""
    nature = d.get("nature") if d.get("nature") in NATURES else ""
    ref = d.get("reference").strip() if isinstance(d.get("reference"), str) else ""
    manque = [nom for nom, ok in (("Décision judiciaire du", le), ("Nature", nature), ("Référence", ref)) if not ok]
    if manque:
        raise ErreurMetier(f"À remplir : {', '.join(manque)}.")
    if le > jour(u).isoformat():
        raise ErreurMetier("La date de la décision ne peut pas dépasser la journée ouverte.")
    if une("select 1 from infraction_blanchiment where institution_id = %s and tiers_id = %s and nature = %s and reference = %s",
           (u["institution_id"], tid, nature, ref)):
        raise ErreurMetier("Cette décision est déjà notée pour ce client.")
    executer("insert into infraction_blanchiment (institution_id, tiers_id, decision_le, nature, reference, notee_par) values (%s, %s, %s, %s, %s, %s)",
             (u["institution_id"], tid, le, nature, ref, u["id"]))
    return de_tiers(u, tid)
