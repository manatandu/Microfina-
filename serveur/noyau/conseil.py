"""Décisions réservées au Conseil d'administration (Instr. BCC 007, modification n°1, art. 17 : « autoriser les placements et les emprunts » ;
« décider de l'acquisition, de la construction et de la vente des actifs immobilisés au-delà de seuils fixés par le manuel des procédures relatif
aux immobilisations »). Choix du porteur du 04/12/2026 (q22 et q23). Mêmes règles que web/src/donnees/api.ts (decisionPlacement)."""
from .bd import ErreurMetier, valeur

# PCCI, compte 52 « Titres à court terme » (520 et 521 ; 528, créances rattachées, n'est pas un placement) et compte 53 : le prêt à terme (530)
# reçoit « les placements en compte à terme effectués auprès de l'organe faîtier ou intermédiaires financiers »
PLACEMENTS = ("520", "521", "530")


def est_placement(compte: str) -> bool:
    return compte.startswith(PLACEMENTS)


def decision_placement(comptes_debites, d) -> str | None:
    """Un débit d'un compte de placement : la référence de la décision du Conseil est exigée et rendue ; sinon None"""
    if not any(est_placement(c or "") for c in comptes_debites):
        return None
    ref = d.get("decisionConseil").strip() if isinstance(d, dict) and isinstance(d.get("decisionConseil"), str) else ""
    if not ref:
        raise ErreurMetier("Placement : à remplir, Décision du Conseil d'administration (Instr. BCC 007, art. 17 : le Conseil autorise les placements).")
    return ref


def seuil_immobilisation(u) -> int | None:
    """Seuil du manuel des procédures relatif aux immobilisations, en francs, porté sur la fiche Société ; None : pas encore saisi"""
    return valeur("select seuil_immo_conseil from institution where id = %s", (u["institution_id"],))


def decision_immobilisation(u, montant: int, d, quoi: str) -> str:
    """Acquisition ou cession au-delà du seuil : la référence de la décision du Conseil est exigée"""
    ref = d.get("decisionConseil").strip() if isinstance(d, dict) and isinstance(d.get("decisionConseil"), str) else ""
    s = seuil_immobilisation(u)
    if not ref and s is not None and montant > s:
        raise ErreurMetier(f"{quoi} au-delà du seuil du manuel des procédures : à remplir, Décision du Conseil d'administration (Instr. BCC 007, art. 17).")
    return ref
