"""S04 : Administration > Profil > Assigner droit ; Modifier droit d'un profil (manuel Microfina++, p. 15 et 16).
Un droit = une tâche = une entrée de menu (registre T07) : le catalogue est celui des écrans du registre (web/src/ecrans/registre.json).
Chaque route d'écriture est rattachée aux écrans qui l'appellent ; l'utilisateur doit tenir le droit de l'un d'eux (registre S04-3).
Mêmes règles que web/src/donnees/api.ts (droits)."""
import json
import re
from pathlib import Path

from .bd import ErreurMetier, executer, lignes, une, valeur
from .services import exiger

REGISTRE = Path(__file__).resolve().parents[2] / "web" / "src" / "ecrans" / "registre.json"
HORS_DROITS = {"S01", "S02"}          # connexion et page des modules : ouvertes à tout utilisateur


def ecrans() -> list[dict]:
    r = json.loads(REGISTRE.read_text(encoding="utf-8"))
    liste = r if isinstance(r, list) else r.get("ecrans", r)
    return [e for e in liste if e["id"] not in HORS_DROITS]


def codes() -> set[str]:
    return {e["id"] for e in ecrans()}


# Droits des quatre profils de départ (registre S04-2) : les écrans que chaque rôle tenait déjà
DROITS_DEPART = {"chef_agence": ["S08", "S09", "S10", "S11", "S11b", "S11c", "S12", "S121", "S13", "S14", "S15", "S16", "S19", "S20", "S21", "S22", "S23", "S26", "S27", "S30", "S31", "S32", "S33", "S34", "S35", "S36", "S40", "S43", "S44", "S47", "S48", "S49", "S51", "S57", "S58", "S59", "S66", "S67", "S68", "S69", "S70", "S71", "S72", "S80", "S88", "S91", "S92", "S93", "S95", "SC02", "SC03", "SE01", "SC04", "SC06", "SL01", "SP01", "S83", "S111", "S113", "S142", "S143", "S135", "SA02"], "caissier": ["SC03", "S09", "S43", "S64", "S73", "S74", "S75", "S76", "S77", "S78", "S79", "S81", "S82", "S83"], "agent_credit": ["SC02", "SC03", "SC04", "SL01", "S100", "S101", "S37", "S43", "S44", "S46", "S47", "S49", "S51", "S63", "S64", "S65", "S68", "S69", "S72", "S84", "S85", "S86", "S89", "S91", "S92", "S93", "S94", "S95", "S96", "S97", "S98", "S99"], "comptable": ["SF01", "S68", "SE02", "SE03", "S91", "S92", "S93", "S95", "S99", "S102", "S103", "S104", "S105", "S106", "S142", "S107", "S108", "S109", "S110", "S111", "S112", "S115", "S116", "S117", "S118", "S119", "S120", "S121", "S122", "S123", "S124", "S125", "S126", "S127", "S143", "S128", "SN01", "S52", "S53", "S54", "S55", "S56", "S58", "S59", "S60", "S61", "S62", "S131", "S132", "S133", "S134", "S135", "S136", "S137", "S138", "S139", "S140"], "administrateur": ["S03", "S04", "S05", "S06", "S07", "SA01", "SA02"], "chef_comptable": ["S114", "S57", "S90", "S91", "S92", "S93"], "raf": ["S114", "S90", "S93", "S121", "S122", "S123", "S124", "S125", "S126", "S127", "SA02"], "responsable_operations": ["S43", "S51", "SC04", "S64", "S72", "S87", "S91", "S92", "S93", "S95", "S96", "S101"], "agent_recouvrement": ["SL01", "S93", "S95"], "auditeur": ["S13", "SP01", "S43", "S51", "SC04", "S68", "S72", "S83", "S91", "S92", "S93", "S101", "S112", "S115", "S118", "S120", "S121", "S122", "S123", "S126", "S140", "SA02", "S143", "SA01", "S86", "S87", "S88", "S89", "SC06", "SN01", "SC03", "S99", "S100", "SL01", "S64", "SC01", "S09", "S105", "S106", "S107", "S108", "S109", "S110", "S111", "S113", "S114", "S116", "S117", "S119", "S12", "S124", "S125", "S127", "S128", "S132", "S133", "S134", "S135", "S137", "S138", "S139", "S142", "S21", "S30", "S32", "S33", "S37", "S40", "S44", "S46", "S47", "S48", "S49", "S52", "S53", "S54", "S55", "S56", "S57", "S59", "S60", "S61", "S62", "S63", "S65", "S66", "S67", "S69", "S70", "S71", "S73", "S74", "S75", "S76", "S77", "S78", "S79", "S80", "S81", "S82", "S84", "S85", "S90", "S94", "S95", "S96", "S97", "S98", "SC02", "SE01", "SE02", "SE03", "SF01"], "controle_permanent": ["S13", "SP01", "S43", "S51", "SC04", "S68", "S72", "S83", "S91", "S92", "S93", "S101", "S112", "S115", "S118", "S120", "S121", "S122", "S123", "S126", "S140", "SA02", "S143", "SA01"], "conformite": ["SC01", "S13", "SP01", "S43", "S51", "SC04", "S68", "S72", "S83", "S91", "S92", "S93", "S101", "S112", "S115", "S118", "S120", "S121", "S122", "S123", "S126", "S140", "SA02", "S143", "SA01"], "gestion_risques": ["SC06", "S13", "SP01", "S43", "S51", "SC04", "S68", "S72", "S83", "S91", "S92", "S93", "S101", "S112", "S115", "S118", "S120", "S121", "S122", "S123", "S126", "S140", "SA02", "S143", "SA01"]}
# auditeur : lecture seule (demande du porteur du 25/11/2026 ; capture p. 15 ; registre T209) ; il lit aussi tous les dossiers et données de LECTURES_AUDIT,
# dont les écrans ont des routes d'écriture, sans pouvoir les modifier (Instr. BCC 008, art. 56 ; registre T372)
# raf, responsable_operations, agent_recouvrement : plan d'allègement, point 8.9 (décision du porteur du 25/11/2026), profils tirés de l'organigramme courant
# d'une COOPEC ; aucun ne saisit ce qu'il valide (Instr. BCC 008, art. 66)
# Instr. BCC 008, art. 66 (demande du porteur du 28/11/2026, registre T271) : enregistrement, autorisation, vérification et manipulation des valeurs sur
# des profils distincts. Le comptable saisit ; le chef d'agence vise (S113, S57) et décide du crédit (S88) ; le chef comptable valide (S114, S57) et vise
# le crédit pour le service financier (S90) ; l'agent de crédit monte le dossier ; le responsable des opérations le vérifie (S87) ; le caissier paie.
# controle_permanent, conformite, gestion_risques : les trois fonctions du contrôle de deuxième niveau (art. 17 et 22), et l'auditeur, troisième niveau :
# tous les écrans de lecture (art. 26 outils de surveillance, art. 33 accès à toute information, art. 56 accès aux données), sans fonction opérationnelle
# (art. 17, art. 18 al. 4) ; la conformité tient en plus la lutte anti-blanchiment (art. 28, 34), la gestion des risques les incidents et dépassements,
# dont elle reçoit l'alerte (art. 43, 49). Registre T272.
# Instr. BCC 008, art. 16 : la gestion des accès revient au responsable de la sécurité informatique, fonction indépendante de l'exploitation.
# Un profil qui gère les accès (profils, droits, utilisateurs, connexions) ne porte aucun droit d'opération, et inversement. Registre T29.
GESTION_ACCES = {"S03", "S04", "S05", "S06", "S07"}
CONFORMITE = {"SC01"}   # lutte anti-blanchiment, fonction de conformité (Instr. BCC 008, art. 22)
SECURITE = GESTION_ACCES | {"SA01", "SA02"}   # SA02, journal des activités : lu aussi par le chef d'agence et le gérant (registre T269)




# Fonctions de contrôle de deuxième niveau qu'une autorisation de la BCC permet de fusionner (Instr. BCC 008, art. 22, al. 2 ; Instr. BCC 41, art. 38) :
# conformité (SC01) et gestion des risques (SC06) ; le contrôle permanent n'a pas de droit d'écriture propre, il se reconnaît au code du profil (choix q24)
FUSIONNABLES = {"SC01", "SC06"}


def fusion(v: set, code: str | None) -> bool:
    """Le profil réunit des fonctions de contrôle de deuxième niveau, et rien d'autre en écriture"""
    ecrits = {c for _, e in ROUTES for c in e}
    if code in CONTROLE and code != "auditeur":
        hors = (v & ecrits) - CONTROLE[code] - GESTION_ACCES
    else:
        hors = (v & ecrits) - CONFORMITE if v & CONFORMITE else set()
    return bool(hors) and hors <= FUSIONNABLES


def fusion_autorisee(institution_id: int | None) -> bool:
    return bool(institution_id and valeur("select fusion_controle_reference from institution where id = %s and fusion_controle_le is not null", (institution_id,)))


def profils_fusionnes(institution_id: int) -> list[str]:
    out = []
    for p in lignes("select id, code, nom from profil where institution_id = %s and not supprime order by nom", (institution_id,)):
        v = {r["droit_code"] for r in lignes("select droit_code from profil_droit where profil_id = %s", (p["id"],))}
        if fusion(v, p["code"]):
            out.append(p["nom"])
    return out


def controler_separation(voulus, code: str | None = None, institution_id: int | None = None) -> None:
    v = set(voulus)
    ecrits = {c for _, e in ROUTES for c in e}
    if fusion(v, code):
        if not fusion_autorisee(institution_id):
            raise ErreurMetier("Fusion de fonctions de contrôle : autorisation préalable de la BCC, référence et date, sur la fiche Société "
                               "(Instr. BCC 008, art. 22 ; Instr. BCC 41, art. 38).")
        v = v - FUSIONNABLES                                           # fusion autorisée : le reste du profil suit les règles ci-dessous
    # Art. 16 : la gestion des accès reste hors de l'exploitation ; quand la taille de l'établissement ne justifie pas un responsable attitré, la fonction
    # de gestion des risques l'assume : elle garde alors ses lectures et ses incidents (registre T272)
    if v & GESTION_ACCES and (v - SECURITE) & ecrits - {"SC06"}:
        raise ErreurMetier("Un profil qui gère les accès (profils, droits, utilisateurs) ne porte aucun droit d'opération : la sécurité informatique est "
                           "indépendante de l'exploitation (Instr. BCC 008, art. 16).")
    if code in CONTROLE and (v & ecrits) - CONTROLE[code] - GESTION_ACCES:
        raise ErreurMetier("Un profil de contrôle (contrôle permanent, conformité, gestion des risques, audit interne) ne porte aucun droit d'opération : "
                           "le contrôle de premier niveau ne se fusionne avec aucun autre niveau (Instr. BCC 008, art. 17 et 18).")
    v = v - LECTURES_AUDIT if code == "auditeur" else v                # l'auditeur lit la conformité sans la tenir (art. 56)
    if v & CONFORMITE and v & ecrits - CONFORMITE:
        raise ErreurMetier("Un profil qui tient la conformité ne porte aucun droit d'opération : le contrôle de deuxième niveau n'exerce pas de "
                           "fonctions opérationnelles (Instr. BCC 008, art. 17 et 18).")


# Route d'écriture -> écrans qui l'appellent (registre S04-3)
ROUTES = [(re.compile(m), e) for m, e in [
    (r"/journees(/\d+/fermeture)?", ["S12"]),
    (r"/banque/operations", ["S52"]),
    (r"/banque/virements", ["S53"]),
    (r"/banque/adhesions", ["S56"]),
    (r"/banque/visas.*", ["S57"]),
    (r"/banque/cheques.*", ["S59"]),
    (r"/banque/chequiers.*", ["S60"]),
    (r"/banque/emprunts.*", ["S61"]),
    (r"/banque/rapport.*", ["S62"]),
    (r"/epargne/comptes.*", ["S63"]),
    (r"/epargne/(releve|situation).*", ["S64"]),
    (r"/epargne/dat/\d+/validation", ["S66"]),
    (r"/epargne/blocages/\d+/deblocage", ["S71"]),
    (r"/epargne/blocages", ["S71"]),
    (r"/epargne/clotures/versement-bcc", ["SE01"]),   # plan d'allègement, point 5.7
    (r"/epargne/clotures/inactifs", ["SE01"]),
    (r"/epargne/clotures", ["S70"]),
    (r"/epargne/plans/simulation", ["S69"]),
    (r"/epargne/plans/\d+/cotisations", ["S69"]),
    (r"/epargne/plans/\d+/rupture", ["S69"]),
    (r"/epargne/plans", ["S69"]),
    (r"/conformite/examens", ["S73", "S74", "S77"]),
    (r"/conformite/examens/\d+/(examen|declaration)", ["SC01"]),
    (r"/conformite/ppe/\d+(/information)?", ["SC01"]),
    (r"/conformite/profils/\d+(/approbation)?", ["SC01"]),
    (r"/conformite/atypiques/(criteres|analyses|declarations)", ["SC01"]),
    (r"/conformite/gels(/\d+/(information|levee|autorisations))?", ["SC01"]),
    (r"/conformite/virements-suspendus/\w+/\d+/(information|execution)", ["SC01"]),   # loi 22/068, art. 163 (registre T309)
    (r"/conformite/(listes-gel(/rapprochement)?|correspondances-gel/\d+)", ["SC01"]),
    (r"/conformite/reporting-mensuel", ["SC01"]),
    (r"/conformite/systematiques/declarations", ["SC01"]),
    (r"/conformite/soupcons(/\d+/suivi)?", ["SC01"]),
    (r"/conformite/attentes(/\d+/levee)?", ["SC01"]),
    (r"/epargne/inactifs/\d+/lettre", ["SE01"]),
    (r"/comptabilite/retenues/reversements", ["SF01"]),
    (r"/comptabilite/declaration-taxes/reversements", ["S108"]),   # plan d'allègement 7.10
    (r"/attente/refus", ["S57", "S113", "S114"]),   # plan d'allègement 7.1 : le droit de l'étape est vérifié dans attente.refuser
    (r"/attente/differees/\d+/\w+", ["S113", "S114"]),   # plan d'allègement, point 7.2
    (r"/conformite/cip/declarations", ["SC02"]),
    (r"/conformite/cip/consultations", ["SC02"]),      # registre E06-2 : consultation préalable du SRCC (Instr. BCC 52, art. 13)
    (r"/conformite/cip/icu/\d+", ["S46"]),   # l'ICU se note dans la fiche du membre (plan 3.16)
    (r"/conformite/cip/interdictions/\d+(/mainlevee)?", ["S46"]),   # interdiction judiciaire, dans la fiche du membre (loi 18/019, art. 91)
    (r"/conformite/cip/infractions/\d+", ["S46"]),   # infraction de blanchiment, décision judiciaire notée dans la fiche (Instr. BCC 52, art. 24 et 25 ; q04)
    (r"/conformite/centrale-risques/declarations", ["SC02"]),
    (r"/conformite/bureaux-credit/transmissions", ["SC02"]),   # Instr. BCC 65, art. 8 (registre T387)
    (r"/conformite/bureaux-credit/consentements", ["SC02"]),   # Instr. BCC 65, art. 16 : nouveau consentement d'un concours en cours (q33)
    (r"/plaintes(/\d+/(reponse|reparation))?", ["SC03"]),
    (r"/epargne/dat/\d+/annulation", ["S65"]),
    (r"/epargne/dat/\d+/rupture", ["S67"]),
    (r"/epargne/dat", ["S65"]),
    (r"/caisses", ["S09"]),
    (r"/caisses/\d+/billetages", ["S79"]),
    (r"/billetages/\d+/validation", ["S80"]),
    (r"/prospects(/\d+)?", ["S37"]),
    (r"/tiers/\d+/activation", ["S40"]),
    (r"/tiers/entreprises", ["S37"]),
    (r"/tiers/groupes", ["S37"]),
    (r"/tiers", ["S37"]),
    (r"/tiers/\d+/(visa|refus)", ["S40"]),
    (r"/tiers/\d+/modification", ["S46"]),
    (r"/tiers/\d+/(resiliation|deces|cessation)", ["S48"]),
    (r"/tiers/\d+/specimen", ["S49"]),
    (r"/tiers/\d+/consentements", ["S86", "S88"]),
    (r"/tiers/\d+/frais", ["S40"]),
    (r"/guichet/(depots|retraits)", ["S74"]),
    # Consolidation du réseau : importer ou retirer une balance revient à qui clôture les comptes ; l'auditeur, en lecture seule, lit la consolidation
    # avec le droit des États financiers sans pouvoir la changer (registres T209 et T235)
    (r"/comptabilite/consolidation/(import|\d+/retrait)", ["S127"]),
    (r"/guichet/parts", ["S77"]),
    (r"/guichet/ed-divers", ["S78"]),
    (r"/caisse/transferts/(caisse|banque|agence|envois/\d+/reprise)", ["S81"]),      # agence : fonds vers une autre agence (registre T233)
    (r"/caisse/fonds-a-recevoir", ["S81", "S09"]),   # plan d'allègement, point 7.5 : celui qui tient la caisse qui reçoit
    (r"/credit/simulation", ["S84"]),
    (r"/credit/analyses", ["S85"]),
    (r"/credit/dossiers", ["S86"]),
    (r"/credit/dossiers/\d+/controle", ["S87"]),
    (r"/credit/dossiers/\d+/approbation", ["S88"]),
    (r"/credit/dossiers/\d+/appel", ["S88"]),   # appel devant le Conseil d'un refus de la décision (plan d'allègement, point 6.1)
    (r"/credit/fonds-propres", ["SN01", "S32"]),   # saisis avec les normes prudentielles (plan d'allègement, point 2.21)
    (r"/credit/mise-en-place/\d+(/apercu)?", ["S89"]),
    (r"/credit/visas/\d+/\w+", ["S90"]),
    (r"/credit/visas-appel/\d+", ["S90"]),
    (r"/credit/deblocage/\d+/frais", ["S75", "S54", "S105"]),
    (r"/credit/deblocage/\d+/contrat-remis", ["S75", "S54", "S105"]),   # Instr. BCC 40, art. 14 (q20)
    (r"/comptabilite/deblocage/\d+", ["S105"]),
    (r"/comptabilite/remboursement/\d+", ["S106"]),
    (r"/guichet/deblocage/\d+", ["S75"]),
    (r"/banque/deblocage/\d+", ["S54"]),
    (r"/credit/remboursement/\d+/repartition", ["S76", "S55", "S106"]),
    (r"/guichet/remboursement/\d+", ["S76"]),
    (r"/banque/remboursement/\d+", ["S55"]),
    (r"/credit/credits/\d+/memos", ["S76", "S55", "S95", "S106"]),
    (r"/credit/garanties/\d+/(ajout|hypotheque)", ["S94"]),
    (r"/credit/garanties/liberation/\d+", ["S94"]),
    (r"/credit/garanties-materiel/\d+/ajout", ["S94"]),
    (r"/credit/garanties-materiel/(renouvellement|liberation)/\d+", ["S94"]),
    (r"/credit/affectation", ["S96"]),
    (r"/credit/liste-rouge/(ajout|retrait|plan)", ["S97"]),
    (r"/referentiels/taxes/.*", ["S104"]),
    (r"/comptabilite/comptabilisation/\d+", ["S111"]),
    (r"/comptabilite/factures/(commandes|apercu|enregistrement|reglements)", ["S107"]),
    (r"/comptabilite/factures/commandes/\d+/validation", ["S114"]),
    (r"/comptabilite/factures/\w+/\d+/visa", ["S113"]),
    (r"/comptabilite/factures/\w+/\d+/validation", ["S114"]),
    (r"/caisse/reglements-factures/\d+/paiement", ["S82"]),
    (r"/comptabilite/rapprochement(/etat|/operation)?", ["S110"]),
    (r"/comptabilite/lettrage", ["S119"]),
    (r"/comptabilite/annulation-reglement/\d+", ["S142"]),
    (r"/comptabilite/ecritures/.*", ["S109"]),
    (r"/comptabilite/operations/compte-a-compte", ["SE03"]),   # plan d'allègement, point 5.12 : Épargne > Virement entre comptes
    (r"/comptabilite/operations/(virement|diverse|deplacee)", ["S116"]),
    (r"/comptabilite/operations/mensuel", ["S117"]),
    (r"/comptabilite/operations/\d+/visa", ["S113"]),
    (r"/comptabilite/operations/\d+/validation", ["S114"]),
    (r"/caisse/operations-compta/\d+/validation", ["S82"]),
    (r"/referentiels/tiers/.*", ["S103"]),
    (r"/referentiels/financement/.*", ["S19"]),   # le bailleur rejoint les paramètres du budget (plan d'allègement, point 9.4)
    (r"/referentiels/paie/.*", ["S131"]),
    (r"/referentiels/paie_structure/.*", ["S132"]),
    (r"/referentiels/paie_rubriques/.*", ["S134"]),
    (r"/referentiels/immobilisations/.*", ["S136"]),
    (r"/immobilisations/biens(/\d+(/suppression)?)?", ["S137"]),
    (r"/immobilisations/(affectation|transfert-bien|transfert-employe|liberation)", ["S138"]),
    (r"/immobilisations/(amortissement|inventaire|sortie)", ["S139"]),
    (r"/paie/employes(/\d+)?", ["S133"]),
    (r"/paie/maquette(/\d+/suppression)?", ["S134"]),
    (r"/paie/retenues", ["S135"]),
    (r"/paie/retenues/\d+/visa", ["S135"]),
    (r"/paie/calcul", ["S134"]),
    (r"/paie/calcul/\d{4}-\d{2}/suppression", ["S134"]),
    (r"/credit/balance-agee", ["S98", "S99"]),   # plan d'allègement, point 6.13 : la balance se calcule dans S99
    (r"/credit/provisions/(provisionner|tout|radiation|decision-bcc)", ["S99"]),
    (r"/credit/provisions/decouverts/(classement|\d+/recouvrement)", ["S99"]),
    (r"/credit/provisions/radies/\d+/rentree", ["S99"]),
    (r"/conformite/incidents(/\d+/traitement)?", ["SC06"]),
    (r"/credit/engagements(/\d+/(fin|creance))?", ["S100"]),
    (r"/credit/litigieux/\d+/(prorogation|contentieux|cloture|demarche|crise-est)", ["SL01"]),
    (r"/conformite/apparentes/\d+", ["SC01", "S37", "S46"]),   # marqué dans la fiche (plan 3.3)
    (r"/conformite/commissaires/\d+", ["SC01"]),   # commissaire aux comptes client (Instr. BCC 19, art. 23 ; registre T366)
    (r"/guichet/adhesions", ["S73"]),
    (r"/operations/\d+/(visa|refus)", ["S82", "S74", "S73", "S77", "S113"]),
    (r"/parametrage/frais.*", ["S16"]),
    (r"/groupes-solidaires.*", ["S44"]),
    (r"/types-procuration.*", ["S47"]),
    (r"/procurations(/\d+/fin)?", ["S47"]),
    (r"/guichet/procurations/\d+", ["S74"]),
    (r"/banques.*", ["S58"]),
    (r"/guichets(/\d+|/types)?", ["S08"]),      # types : un type de guichet de plus (registre T234)
    (r"/guichets/\d+/(ouverture|fermeture)", ["S09"]),
    (r"/affectations-guichets.*", ["S10"]),
    (r"/exercices", ["S11"]),
    (r"/exercices/completer", ["S11c"]),
    (r"/exercices/\d+/ouverture", ["S11b"]),
    (r"/listes/motif_depart.*", ["S14"]),
    (r"/listes/.*", ["S14"]),
    (r"/budget/valeurs", ["S124", "S125"]),
    (r"/budget/valeurs/\d+", ["S124", "S125"]),
    (r"/budget/suppression", ["S124", "S125"]),
    (r"/budget/reconduction", ["S124"]),
    (r"/budget/plans", ["S19", "S124"]),   # point 9.4 : un budget se crée dans l'écran Budgets
    (r"/budget-referentiels.*", ["S19"]),
    (r"/autres/calculs/(tenue|interets-dav|interets-et-frais)", ["SE02"]),   # plan d'allègement, point 5.6 : Épargne > Fin de mois
    (r"/autres/calculs/.*", ["S128"]),
    (r"/autres/cloture/.*", ["S127"]),
    (r"/localisation.*", ["S20"]),
    (r"/adresse/quartiers", ["S20", "S37", "S46", "S32", "S08"]),   # quartier ajouté depuis une fiche (registre T41)
    (r"/credit-referentiels.*", ["S21"]),
    (r"/credit-degres/ordres", ["S21", "S22"]),
    (r"/produits-credit/activation", ["S23"]),
    (r"/produits-credit(/\d+)?", ["S23"]),
    (r"/produits-epargne.*", ["S27"]),
    (r"/agents(/.*)?", ["S33"]),
    (r"/jours/.*", ["S34"]),
    (r"/(devises|cours|types-monnaie|monnaies).*", ["S35"]),
    (r"/profils(/\d+(/suppression)?)?", ["S03"]),
    (r"/gestion-utilisateurs.*", ["S05"]),
    (r"/securite/inactivite", ["S05"]),                # registre T211 : durée d'inactivité, fixée par la gestion des accès
    (r"/securite/mots-de-passe", ["S05"]),             # registre T218 : expiration, historique, profils au second facteur
    (r"/profils-utilisateurs", ["S06"]),
    (r"/connexions/\d+/deconnexion", ["S07"]),
    (r"/droits/.*", ["S04"]),
    (r"/facture/.*", ["S36"]),
    (r"/societe.*", ["S32"]),
    (r"/operations-diverses.*", ["S31"]),
    (r"/journaux.*", ["S30"]),
    (r"/parametrage-epargne", ["S27"]),
    (r"/modeles-credit.*", ["S26"]),
    (r"/ordres-remboursement.*", ["S22"]),
    (r"/numerotation-clients", ["S15"]),
    (r"/numerotation-pieces", ["S15"]),
    (r"/numerotation-comptes", ["S15"]),
    (r"/plan-comptes.*", ["S102"]),
]]


def ecrans_de_route(chemin: str) -> list[str] | None:
    for motif, e in ROUTES:
        if motif.fullmatch(chemin):
            return e
    return None


def droits_utilisateur(uid: int) -> set[str]:
    return {r["droit_code"] for r in lignes("""select pd.droit_code from utilisateur_profil up join profil p on p.id = up.profil_id
                                                join profil_droit pd on pd.profil_id = p.id where up.utilisateur_id = %s and not p.supprime""", (uid,))}


def droits_ecriture(uid: int) -> set[str]:
    """Droits qui ouvrent une écriture : ceux des profils de l'utilisateur, sans les lectures de l'audit interne tenues par le profil auditeur
    (Instr. BCC 008, art. 56 ; registre T372). Un second profil de l'utilisateur garde les siens."""
    return {r["droit_code"] for r in lignes("""select pd.droit_code, p.code from utilisateur_profil up join profil p on p.id = up.profil_id
                                                join profil_droit pd on pd.profil_id = p.id where up.utilisateur_id = %s and not p.supprime""", (uid,))
            if not (r["code"] == "auditeur" and r["droit_code"] in LECTURES_AUDIT)}


# Lectures des routes d'administration (registre T27) : comptes utilisateurs, profils, droits, connexions ne se lisent qu'avec le droit de l'écran.
# Les autres lectures restent ouvertes à tout utilisateur connecté (listes partagées par plusieurs écrans).
LECTURES_ADMIN = [(re.compile(m), e) for m, e in [
    (r"/profils", ["S03", "S04", "S06"]),
    (r"/gestion-utilisateurs", ["S05"]),
    (r"/securite/regles", ["S05"]),
    (r"/profils-utilisateurs", ["S06"]),
    (r"/connexions", ["S07"]),
    (r"/droits", ["S04"]),
    (r"/paie/.*", ["S132", "S133", "S134", "S135"]),
    (r"/immobilisations/.*", ["S137", "S138", "S139", "S140"]),         # données personnelles des employés : lecture avec le droit de l'écran (registre T27)
    (r"/conformite/(examens|ppe|profils|atypiques|gels|systematiques|soupcons|attentes|listes-gel|correspondances-gel|reporting-mensuel|virements-suspendus).*", ["SC01"]),    # confidentiel : Instr. BCC 15, art. 62
    (r"/conformite/cip.*", ["SC02"]),
    (r"/conformite/centrale-risques.*", ["SC02"]),
    (r"/conformite/bureaux-credit.*", ["SC02"]),
    (r"/epargne/inactifs.*", ["SE01"]),
    (r"/epargne/clotures/avoirs", ["SE01"]),
    (r"/epargne/rapports/garanties", ["S101"]),   # plan d'allègement, point 5.8 : le rapport des garanties est au Crédit
    (r"/epargne/rapports/.*", ["S72"]),
    (r"/caisse/journal.*", ["S83"]),
    (r"/credit/analyses.*", ["S85", "S86"]),
    (r"/credit/dossiers/contexte", ["S86", "S87", "S88", "S89", "S93"]),   # le portefeuille (S93) filtre par agent de crédit
    (r"/credit/dossiers.*", ["S86", "S87", "S88", "S89"]),
    (r"/credit/mise-en-place/contexte", ["S89"]),
    (r"/credit/visas(/contexte)?", ["S90", "S91", "S92"]),
    (r"/credit/visas-historique", ["S91"]),
    (r"/credit/valides-non-debloques", ["S92"]),
    (r"/credit/deblocage(/\d+)?", ["S75", "S54", "S105"]),
    (r"/credit/remboursement/comptes/\d+", ["S106"]),
    (r"/credit/remboursement/(clients/)?\d+", ["S76", "S55", "S106"]),
    (r"/credit/etat", ["S93"]),
    (r"/credit/portefeuille", ["S93"]),
    (r"/credit/credits/\d+/historique", ["S93", "S95"]),
    (r"/credit/consultation(/clients)?/\d+", ["S95"]),
    (r"/credit/garanties/\d+/ensemble", ["S94", "S95"]),
    (r"/credit/garanties(/clients)?/\d+", ["S94"]),
    (r"/credit/garanties-rapport", ["S94"]),
    (r"/credit/garanties-materiel/\d+", ["S94"]),
    (r"/credit/affectation/(contexte|\d+)", ["S96"]),
    (r"/credit/liste-rouge", ["S97"]),
    (r"/credit/provisions", ["S99"]),
    (r"/credit/provisions/decouverts", ["S99"]),
    (r"/credit/provisions/radies", ["S99"]),
    (r"/conformite/incidents", ["SC06"]),
    (r"/comptabilite/operations/contexte", ["S109", "S116", "S117"]),
    (r"/comptabilite/operations/comptes/\d+", ["S53", "S116", "S117"]),   # S53 : Virement et prélèvement (plan d'allègement, point 7.3)
    (r"/comptabilite/operations/compte", ["S117"]),
    (r"/comptabilite/operations/saisies/\w+", ["S116", "S117"]),
    (r"/comptabilite/operations/visas/\w+/\w+", ["S113", "S114"]),
    (r"/caisse/operations-compta/\w+", ["S82"]),
    (r"/comptabilite/journaux-comptables(/contexte)?", ["S115", "S107"]),
    (r"/comptabilite/journaux-comptables/schemas", ["S30"]),   # plan d'allègement, point 7.18 : au paramétrage des journaux
    (r"/budget/(contexte|comptes|valeurs)", ["S124", "S125"]),
    (r"/budget/(suivi|consommation)", ["S125"]),
    (r"/autres/calculs/interets-dat", ["S68", "S128"]),   # plan d'allègement, point 5.3 : calculés et imprimés dans Dépôts à terme
    (r"/autres/calculs/provisions", ["S99", "S127", "S128"]),   # plan d'allègement, point 6.13 : l'état des provisions est dans S99
    (r"/autres/calculs/(tenue|interets-dav)", ["SE02"]),
    (r"/autres/calculs/.*", ["S128"]),
    (r"/autres/cloture/.*", ["S127"]),
    (r"/comptabilite/etats-financiers/contexte", ["S122", "S123"]),
    (r"/comptabilite/etats-financiers/[\w-]+", ["S122"]),
    (r"/comptabilite/consolidation(/export)?", ["S122"]),      # onglet « Réseau » des États financiers (registre T235)
    (r"/comptabilite/indicateurs-financiers", ["S123"]),
    (r"/comptabilite/normes-prudentielles", ["SN01"]),
    (r"/comptabilite/factures/contexte", ["S107", "S108", "S113", "S114"]),
    (r"/comptabilite/factures/commandes(/\d+/bon)?", ["S107", "S114"]),
    (r"/comptabilite/factures/fournisseurs/\d+/(commandes|factures)", ["S107"]),
    (r"/comptabilite/factures/\d+/reglement-apercu", ["S107"]),
    (r"/comptabilite/factures/reglements/\d+/fiche", ["S114"]),
    (r"/comptabilite/factures/visas/\w+/\w+", ["S113", "S114"]),
    (r"/comptabilite/factures/rapport", ["S107"]),
    (r"/comptabilite/declaration-taxes", ["S108"]),
    (r"/caisse/reglements-factures", ["S82"]),
    (r"/comptabilite/rapprochement/(contexte|journal)", ["S110", "S112"]),
    (r"/comptabilite/rapprochement/historique", ["S110", "S112"]),   # plan d'allègement 7.13 : l'historique s'affiche sous le compte choisi (S110)
    (r"/comptabilite/lettrage(/comptes)?", ["S119"]),
    (r"/comptabilite/controle/tresorerie", ["S143"]),
    (r"/comptabilite/controle/annulations(/contexte)?", ["S118"]),
    (r"/comptabilite/annulation-reglement", ["S142"]),
    (r"/comptabilite/grand-livre", ["S120"]),
    (r"/comptabilite/balance", ["S121"]),
    (r"/credit/engagements(/.*)?", ["S100"]),
    (r"/credit/litigieux/.*", ["SL01"]),
    (r"/credit/rapports/\w+", ["S101"]),
    (r"/conformite/apparentes", ["SC01"]),
    (r"/clients/registre-membres", ["SC04"]),
    (r"/comptabilite/retenues.*", ["SF01"]),
    (r"/securite/journal", ["SA01"]),
    (r"/securite/activites", ["SA02"]),                # journal des activités (registre T269)
    (r"/securite/sauvegardes", ["SA01"]),             # registre des sauvegardes et des essais de restauration (registre T220)
    (r"/securite/audit", ["SA01"]),                    # piste d'audit des paramètres et des droits (registre T208)                  # Instr. BCC 008, art. 16 : responsable de la sécurité informatique          # données personnelles : loi 11/020, art. 60
    (r"/plaintes.*", ["SC03"]),                    # données personnelles : loi 11/020, art. 60
    # Audit du 21/11/2026, point B8 (registre T212) : les lectures des données des membres, de la caisse, de la banque et de la comptabilité
    # se lisent avec le droit d'un des écrans qui les appellent (loi 002/2002, art. 79 ; loi 11/020, art. 60, 4° ; Instr. BCC 008, art. 16)
    (r"/tiers", ["SL01", "SC03", "SE03", "S37", "S40", "S43", "S44", "S46", "S47", "S48", "S49", "S53", "S55", "S56", "S59", "S63", "S64", "S65", "S66", "S67", "S68", "S69", "S70", "S71", "S73", "S74", "S76", "S77", "S84", "S85", "S86", "S94", "S95", "S97", "S100", "S106", "S116", "S117"]),
    (r"/prospects", ["S37", "S46"]),
    (r"/rapports/clients", ["S51", "S72"]),
    (r"/rapports/modifications", ["S51"]),
    (r"/tiers/a-revalider", ["S40", "S43", "S48", "S49"]),
    (r"/tiers/a-viser", ["S12", "S40", "S43", "S48", "S49"]),
    (r"/tiers/\d+", ["S37", "S40", "S43", "S46", "S47", "S48", "S49", "S64", "S65", "S66", "S67", "S68", "S73", "S74", "S86"]),
    (r"/tiers/\d+/comptes", ["S40", "S43", "S48", "S49", "S59", "S63", "S64", "S65", "S66", "S67", "S68", "S69", "S70", "S71", "S74", "S86", "S94", "S95", "S98", "S99"]),
    (r"/tiers/\d+/consentements", ["S86", "S88", "S43"]),   # appelée par aucun écran (T130) : les droits de la saisie, et la fiche du membre
    (r"/tiers/\d+/images", ["S40", "S43", "S48", "S49", "S74"]),
    (r"/tiers/\d+/modifications", ["S40", "S43", "S48", "S49"]),
    (r"/tiers/\d+/frais", ["S40", "S43", "S48", "S49", "S73"]),
    (r"/tiers/\d+/adhesion", ["S40", "S43", "S48", "S49"]),
    (r"/tiers/\d+/credits", ["S40", "S43", "S48", "S49"]),
    (r"/tiers/\d+/compte-adhesion", ["S73"]),
    (r"/tiers/\d+/parts", ["S40", "S43", "S48", "S49", "S77"]),
    (r"/credit/credits/\d+/contrat", ["S54", "S75", "S87", "S88", "S90", "S92", "S93", "S105"]),
    (r"/credit/credits/\d+/situation", ["S55", "S76", "S87", "S88", "S90", "S92", "S93", "S95", "S106"]),
    (r"/credit/credits/\d+/memos", ["S55", "S76", "S87", "S88", "S90", "S92", "S93", "S95", "S106"]),
    (r"/credit/credits/\d+", ["S93", "S95"]),   # appelée par aucun écran (T130) : le droit des données qu'elle rend
    (r"/groupes-solidaires", ["S44"]),
    (r"/tiers/\d+/membres-solidaires", ["S37", "S40", "S43", "S46", "S48", "S49"]),
    (r"/procurations", ["S40", "S43", "S47", "S48", "S49"]),
    (r"/guichet/procurations/\d+", ["S74"]),
    (r"/epargne/comptes/\d+/convention", ["S63"]),
    (r"/epargne/comptes/apercu", ["S63", "S65", "S66", "S67", "S68"]),
    (r"/epargne/releve", ["S64", "S74"]),
    (r"/epargne/situation", ["S64"]),
    (r"/epargne/dat", ["S65", "S66", "S67", "S68"]),
    (r"/epargne/dat/recherche", ["S72"]),
    (r"/epargne/dat/\d+/contrat", ["S65", "S66", "S67", "S68"]),
    (r"/epargne/dat/\d+/rupture", ["S65", "S66", "S67", "S68"]),
    (r"/epargne/plans", ["S69"]),
    (r"/epargne/plans/\d+/tableau", ["S69"]),
    (r"/epargne/plans/\d+/rupture", ["S69"]),
    (r"/epargne/blocages", ["S71"]),
    (r"/banque/adhesions/apercu", ["S56"]),
    (r"/gestionnaires/\d+/portefeuille", ["S21", "S33"]),
    (r"/journees/\d+/controles", ["S12", "S111"]),
    (r"/journees/\d+/caisses", ["S79", "S80"]),
    (r"/journees/\d+/operations", ["S12", "S13"]),   # appelée par aucun écran (T130) : le droit des données qu'elle rend
    (r"/caisses/\d+/theorique", ["S52", "S54", "S55", "S73", "S74", "S75", "S76", "S77", "S78", "S79", "S80", "S81", "S82", "S95", "S105", "S106"]),
    (r"/caisses/\d+/solde-comptable", ["S79", "S80"]),
    (r"/caisses/\d+/billetages", ["S79", "S80"]),
    (r"/billetages/a-valider", ["S12"]),
    (r"/rapports/transactions", ["S13"]),
    (r"/credit/fonds-propres", ["SN01", "S32", "S123"]),
    (r"/caisse/transferts", ["S52", "S54", "S55", "S75", "S76", "S81", "S95", "S105", "S106"]),
    (r"/caisse/transferts/envois", ["S81"]),   # fonds envoyés aux autres agences : la caisse qui envoie (registre T233)
    (r"/caisse/fonds-a-recevoir", ["S52", "S81", "S09"]),   # S09 : celui qui tient la caisse qui reçoit, comme la réception (point 7.5, registre T193)
    (r"/operations/en-attente", ["S12"]),
    (r"/operations/\d+", ["S12", "S13"]),   # appelée par aucun écran (T130) : le droit des données qu'elle rend
    (r"/operations/\d+/recu", ["S52", "S54", "S55", "S73", "S74", "S75", "S76", "S77", "S78", "S81", "S95", "S105", "S106"]),
    (r"/visas/retraits-plafond", ["S57", "S113", "S114"]),
    (r"/attente/suspendues", ["S57", "S113", "S114"]),   # loi 22/068, art. 163 : les ordres suspendus, sans leur raison (registre T309)
    (r"/comptabilite/comptabilisation/\d+", ["S111"]),
    (r"/etats/balance", ["S121"]),   # appelée par aucun écran (T130) : le droit des données qu'elle rend
    (r"/etats/journal", ["S115"]),   # appelée par aucun écran (T130) : le droit des données qu'elle rend
    (r"/banque/operations", ["SE03", "S52", "S53", "S56", "S59", "S60", "S61", "S62", "S81", "S116"]),
    (r"/banque/visas", ["S57", "S113", "S114"]),
    (r"/banque/cheques", ["S59"]),
    (r"/banque/emprunts/en-cours", ["S61"]),
    (r"/banque/emprunts", ["S61"]),
    (r"/banque/releve", ["S62"]),
    (r"/banque/rapport", ["S62"]),   # appelée par aucun écran (T130) : le droit des données qu'elle rend
]]

# Profils de contrôle (reconnus par leur code) et le seul droit d'écriture que chacun tient (Instr. BCC 008, art. 17, 18, 28, 49 ; registre T272)
# L'audit interne « accède, pour les besoins de sa mission, aux archives, dossiers et données » (Instr. BCC 008, art. 56 ; Instr. BCC 15, art. 81 ; loi 22/068,
# art. 44, 4°) : le profil auditeur lit les écrans de toutes les lectures de LECTURES_ADMIN, hors gestion des accès (art. 16), et n'en écrit aucune
# (verifier_route ; registres T209, T272, T372). Les autres lectures sont ouvertes à tout utilisateur connecté.
LECTURES_AUDIT = {c for _, e in LECTURES_ADMIN for c in e} - GESTION_ACCES
CONTROLE = {"auditeur": LECTURES_AUDIT, "controle_permanent": set(), "conformite": {"SC01"}, "gestion_risques": {"SC06"}}


def verifier_route(u: dict, methode: str, chemin: str) -> None:
    """Écriture : l'utilisateur tient le droit d'un des écrans de la route (registre S04-3). Les blocages de ARCHITECTURE P7 et P8
    (celui qui saisit ne valide pas) restent dans le moteur : aucun droit ne les lève. Lecture : seulement les routes d'administration (T27)."""
    if methode in ("GET", "HEAD", "OPTIONS"):
        c = chemin.removeprefix("/api")
        e = next((x for m, x in LECTURES_ADMIN if m.fullmatch(c)), None)
        if e and not droits_utilisateur(u["id"]) & set(e):
            noms = {x["id"]: x["nom"] for x in ecrans()}
            raise ErreurMetier(f"Droit manquant : {noms.get(e[0], e[0])} (Administration > Sécurité > Profils et droits).", 403)
        return
    e = ecrans_de_route(chemin.removeprefix("/api"))
    if e is None:
        return
    if not droits_ecriture(u["id"]) & set(e):
        if droits_utilisateur(u["id"]) & set(e):
            raise ErreurMetier("Lecture seule : l'audit interne accède aux dossiers et données sans les modifier (Instr. BCC 008, art. 56).", 403)
        noms = {x["id"]: x["nom"] for x in ecrans()}
        raise ErreurMetier(f"Droit manquant : {noms.get(e[0], e[0])} (Administration > Sécurité > Profils et droits).", 403)
    u["droit_route"] = True


def profils(u) -> list[dict]:
    return lignes("select id, nom from profil where institution_id = %s and not supprime order by nom", (u["institution_id"],))


def lire(u, pid: int | None = None) -> dict:
    exiger(u)
    octroyes = []
    if pid is not None:
        if not une("select 1 from profil where id = %s and institution_id = %s and not supprime", (pid, u["institution_id"])):
            raise ErreurMetier("Profil introuvable.")
        octroyes = sorted(r["droit_code"] for r in lignes("select droit_code from profil_droit where profil_id = %s", (pid,)))
    return {"profils": profils(u), "octroyes": octroyes}


def enregistrer(u, pid, d) -> dict:
    """Enregistrer : la liste des droits octroyés remplace celle du profil (registre S04-1)"""
    exiger(u, "chef_agence")
    d = d if isinstance(d, dict) else {}
    if not isinstance(pid, int) or not une("select 1 from profil where id = %s and institution_id = %s and not supprime for update", (pid, u["institution_id"])):
        raise ErreurMetier("À remplir : Libellé du Profil.")
    voulus = d.get("droits")
    if not isinstance(voulus, list) or not all(isinstance(x, str) for x in voulus):
        raise ErreurMetier("Droits invalides.")
    inconnus = set(voulus) - codes()
    if inconnus:
        raise ErreurMetier("Droit inconnu : " + ", ".join(sorted(inconnus)) + ".")
    controler_separation(voulus, valeur("select code from profil where id = %s", (pid,)), u["institution_id"])
    for c in voulus:
        if not une("select 1 from droit where code = %s", (c,)):
            nom = next(e["nom"] for e in ecrans() if e["id"] == c)
            executer("insert into droit (code, libelle) values (%s, %s)", (c, nom))
    executer("delete from profil_droit where profil_id = %s", (pid,))
    for c in sorted(set(voulus)):
        executer("insert into profil_droit (profil_id, droit_code) values (%s, %s)", (pid, c))
    return lire(u, pid)
