"""SC06 : Client > Conformité > Incidents et dépassements (confrontation du 21/11/2026, B17). Écran imposé par les textes, absent de Microfina++.
- Instr. BCC 008, art. 43 : les incidents (incidents opérationnels, dépassements de limites, déficits de trésorerie) sont conservés dans une base de données.
- Instr. BCC 008, art. 49 : les limites sont surveillées de manière automatisée ; un dépassement donne une alerte aux responsables ; son traitement est tracé.
- Instr. BCC 007, art. 39 : l'organe exécutif informe l'organe délibérant des dépassements de limites et des incidents opérationnels significatifs.
Le logiciel note lui-même les dépassements qu'il constate (plafond par emprunteur, apparentés, maximum autorisé en caisse) ; les autres incidents se déclarent.
- Loi 18/019, art. 79, 1° et 2° ; Instr. BCC 52, art. 11, 18 et 20 : l'incident de paiement s'enregistre avec le client, le compte, l'instrument et le motif ;
  le donneur d'ordre en est informé dans les deux jours ouvrables, par lettre ou tout moyen laissant trace.
Mêmes règles que web/src/donnees/api.ts (incidents)."""
import re
from datetime import date

import psycopg

from .bd import ErreurMetier, executer, lignes, une
from .fuseau import jour_agence
from .services import exiger, journee_courante, nom_utilisateur, titulaire

TYPES = {"depassement_limite": "Dépassement de limite", "incident_operationnel": "Incident opérationnel", "deficit_tresorerie": "Déficit de trésorerie",
         "incident_paiement": "Incident de paiement"}
# Loi 18/019, art. 3, 19° : instruments de paiement ; l'institution n'exécute que les ordres de virement et les avis de prélèvement
INSTRUMENTS = {"ordre_virement": "Ordre de virement", "avis_prelevement": "Avis de prélèvement"}
# Instr. BCC 52, art. 18 ; l'absence ou insuffisance de provision ne vise que le chèque et l'effet de commerce (registre E13-1)
MOTIFS = {"violation_interdiction": "Violation d'une interdiction bancaire ou judiciaire",
          "utilisation_frauduleuse": "Utilisation frauduleuse ou abusive d'un instrument de paiement",
          "instrument_irregulier": "Utilisation d'un instrument de paiement irrégulier"}


def jour(u: dict) -> date:
    j = journee_courante(u)
    return date.fromisoformat(j["date"]) if j else jour_agence(u)


def noter(u: dict, description: str, montant: int | None = None, devise: str | None = None) -> None:
    """Dépassement de limite constaté par le logiciel. Connexion à part : la ligne reste quand l'opération est refusée. Un même dépassement encore
    ouvert ne se note pas deux fois."""
    from .securite import _connexion
    try:
        with _connexion() as c:
            if c.execute("select 1 from incident where institution_id = %s and type = 'depassement_limite' and description = %s and regularise_le is null",
                         (u["institution_id"], description)).fetchone():
                return
            c.execute("""insert into incident (institution_id, type, origine, description, montant, devise, utilisateur_id)
                         values (%s, 'depassement_limite', 'automatique', %s, %s, %s, %s)""", (u["institution_id"], description, montant, devise, u.get("id")))
    except psycopg.Error:
        pass


def vue(x: dict, jour_: date | None = None, feries: frozenset = frozenset()) -> dict:
    from .cip import echeance
    ech = echeance(x["constate_le"], feries) if x["constate_le"] else None       # deux jours ouvrables (Instr. BCC 52, art. 11)
    return {"id": x["id"], "type": x["type"], "typeLibelle": TYPES[x["type"]], "origine": x["origine"], "le": x["le"].date().isoformat(), "description": x["description"],
            "montant": x["montant"], "devise": (x["devise"] or "").strip(), "traitement": x["traitement"] or "",
            "regulariseLe": x["regularise_le"].isoformat() if x["regularise_le"] else "", "traitePar": nom_utilisateur(x["traite_par"]) if x["traite_par"] else "",
            "tiersId": x["tiers_id"], "compteId": x["compte_id"], "membre": x["membre"] or "", "client": titulaire(x["tiers_id"]) if x["tiers_id"] else "",
            "compte": x["compte"] or "", "instrument": INSTRUMENTS.get(x["instrument"], ""), "instrumentReference": x["instrument_reference"] or "",
            "motif": MOTIFS.get(x["motif"], ""), "constateLe": x["constate_le"].isoformat() if x["constate_le"] else "", "echeance": ech.isoformat() if ech else "",
            "donneurInformeLe": x["donneur_informe_le"].isoformat() if x["donneur_informe_le"] else "", "donneurInformeMoyen": x["donneur_informe_moyen"] or "",
            "enRetard": bool(ech and not x["donneur_informe_le"] and jour_ and jour_ > ech)}


def lister(u) -> dict:
    from .cip import jours_feries
    exiger(u)
    j, feries = jour(u), jours_feries(u["institution_id"])
    return {"types": [{"code": k, "libelle": v} for k, v in TYPES.items()],
            "instruments": [{"code": k, "libelle": v} for k, v in INSTRUMENTS.items()], "motifs": [{"code": k, "libelle": v} for k, v in MOTIFS.items()],
            "incidents": [vue(x, j, feries) for x in lignes("""select i.*, c.numero as compte, t.numero as membre from incident i left join compte_depot c on c.id = i.compte_id
                                                              left join tiers t on t.id = i.tiers_id where i.institution_id = %s
                                                              order by (i.regularise_le is not null), i.le desc, i.id desc""", (u["institution_id"],))]}


def declarer(u, d) -> dict:
    """Déclarer un incident constaté hors du logiciel"""
    exiger(u)
    d = d if isinstance(d, dict) else {}
    description = d.get("description").strip() if isinstance(d.get("description"), str) else ""
    if d.get("type") not in TYPES:
        raise ErreurMetier("À remplir : Type.")
    if not description:
        raise ErreurMetier("À remplir : Description.")
    m = d.get("montant")
    if m is not None and (not isinstance(m, int) or isinstance(m, bool) or m < 0):
        raise ErreurMetier("Montant : un montant positif.")
    if d["type"] == "incident_paiement":
        return declarer_paiement(u, d, description, m)
    executer("insert into incident (institution_id, type, origine, description, montant, devise, utilisateur_id) values (%s, %s, 'manuelle', %s, %s, %s, %s)",
             (u["institution_id"], d["type"], description, m, "CDF" if m is not None else None, u["id"]))
    return lister(u)


def declarer_paiement(u, d: dict, description: str, m: int | None) -> dict:
    """Incident de paiement (loi 18/019, art. 79, 1° ; Instr. BCC 52, art. 11 et 18) : client et compte, instrument, sa référence, motif et date de constatation"""
    cid = d.get("compteId")
    c = une("select id, tiers_id, trim(devise) as devise from compte_depot where id = %s and institution_id = %s",
            (cid, u["institution_id"])) if isinstance(cid, int) and not isinstance(cid, bool) else None
    ref = d.get("instrumentReference").strip() if isinstance(d.get("instrumentReference"), str) else ""
    constate = d.get("constateLe") if isinstance(d.get("constateLe"), str) and re.match(r"^\d{4}-\d{2}-\d{2}$", d.get("constateLe")) else ""
    manque = [nom for nom, ok in (("Compte", c), ("Instrument", d.get("instrument") in INSTRUMENTS), ("Référence de l'instrument", ref),
                                  ("Motif", d.get("motif") in MOTIFS), ("Constaté le", constate)) if not ok]
    if manque:
        raise ErreurMetier(f"À remplir : {', '.join(manque)}.")
    if constate > jour(u).isoformat():
        raise ErreurMetier("La date de constatation ne peut pas dépasser la journée ouverte.")
    executer("""insert into incident (institution_id, type, origine, description, montant, devise, utilisateur_id, tiers_id, compte_id, instrument, instrument_reference,
                                      motif, constate_le) values (%s, 'incident_paiement', 'manuelle', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
             (u["institution_id"], description, m, c["devise"] if m is not None else None, u["id"], c["tiers_id"], c["id"], d["instrument"], ref, d["motif"], constate))
    return lister(u)


def traiter(u, iid: int, d) -> dict:
    """Traitement d'un incident, tracé : mesure de régularisation, et date quand il est régularisé (Instr. BCC 008, art. 49, al. 3)"""
    exiger(u)
    d = d if isinstance(d, dict) else {}
    x = une("select * from incident where id = %s and institution_id = %s for update", (iid, u["institution_id"])) if isinstance(iid, int) else None
    if not x:
        raise ErreurMetier("Choisir l'incident dans la liste.")
    if x["regularise_le"]:
        raise ErreurMetier("Incident déjà régularisé.")
    traitement = d.get("traitement").strip() if isinstance(d.get("traitement"), str) else ""
    if not traitement:
        raise ErreurMetier("À remplir : Traitement.")
    informe, moyen = noter_information(u, x, d)
    j = journee_courante(u)
    executer("update incident set traitement = %s, traite_par = %s, regularise_le = %s, donneur_informe_le = %s, donneur_informe_moyen = %s where id = %s",
             (traitement, u["id"], (j["date"] if j else None) if d.get("regularise") is True else None, informe, moyen, iid))
    return lister(u)


def noter_information(u, x: dict, d: dict) -> tuple:
    """Instr. BCC 52, art. 11 : le donneur d'ordre informé de l'incident, par lettre ou tout moyen laissant trace ; la date et le moyen vont ensemble"""
    le = d.get("donneurInformeLe").strip() if isinstance(d.get("donneurInformeLe"), str) else ""
    moyen = d.get("donneurInformeMoyen").strip() if isinstance(d.get("donneurInformeMoyen"), str) else ""
    if x["type"] != "incident_paiement" or not le and not moyen:
        return x["donneur_informe_le"], x["donneur_informe_moyen"]
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", le) or not moyen:
        raise ErreurMetier("À remplir : Donneur d'ordre informé le, Moyen.")
    if le > jour(u).isoformat():
        raise ErreurMetier("La date de l'information ne peut pas dépasser la journée ouverte.")
    if le < x["constate_le"].isoformat():
        raise ErreurMetier("L'information du donneur d'ordre précède la constatation de l'incident.")
    return le, moyen


def ouverts(institution_id: int) -> int:
    from .bd import valeur
    return int(valeur("select count(*) from incident where institution_id = %s and regularise_le is null", (institution_id,)))
