"""S61 : Banque > Emprunts bancaires (manuel Microfina++, p. 70, captures « Mise en place d'emprunt » et « Remboursement emprunt », sans texte).
Mêmes règles que web/src/donnees/api.ts (emprunts). Comptes : PCCI, 533 (capital), 6020 ou 6021 (intérêts), 60701 ou 60702 (commissions) ; emprunt subordonné 1622 : 6306 et 6316 ;
écritures passées à la comptabilisation (S111), numéro de pièce donné à ce moment (registre S61-1 à S61-7)."""
import re
import uuid
from decimal import Decimal

from .bd import ErreurMetier, lignes, une, valeur, verrou_numero
from .depots_terme import ajouter_mois
from .services import compte_institution, exiger, journee_courante


def texte(d, k):
    v = d.get(k) if isinstance(d, dict) else None
    return v.strip() if isinstance(v, str) else ""


def entier(d, k, defaut=None):
    v = d.get(k, defaut) if isinstance(d, dict) else defaut
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def compte_interet(duree_mois: int, compte_emprunt: str = "") -> str:
    """PCCI, compte 602 : 6020 intérêts sur emprunts à plus d'un an, 6021 à moins d'un an. Un emprunt inscrit en classe 1 (1622, subordonné) est une
    ressource permanente : ses intérêts vont au compte 63 « Autres charges financières », 6306 « Intérêts sur autres emprunts à moyen et long terme »
    (PCCI, fiche du compte 63 ; relecture du 27/11/2026, registre T250)"""
    if compte_emprunt.startswith("1"):
        return "6306"
    return "6020" if duree_mois > 12 else "6021"


def compte_commission(compte_emprunt: str, compte_banque: str) -> str:
    """PCCI : 6316 « Commissions sur autres emprunts à moyen et longs termes » pour un emprunt de la classe 1 ; sinon compte 6070 : 60701 « commissions
    dues à l'organe faîtier » quand le compte bancaire est un NOSTRI de l'organe faîtier (5600), 60702 « commissions dues autres intermédiaires
    financiers » (relecture du 27/11/2026, registre T250)"""
    if compte_emprunt.startswith("1"):
        return "6316"
    return "60701" if compte_banque.startswith("5600") else "60702"


def cle_de(d):
    try:
        return str(uuid.UUID(texte(d, "cle")))
    except ValueError:
        raise ErreurMetier("Clé d'opération invalide.")


def journee(u):
    j = journee_courante(u)
    if not j or j["statut"] != "ouverte":
        raise ErreurMetier("Aucune journée ouverte (Administration > Journée).")
    return j["date"]


def mettre_en_place(u, d) -> dict:
    """Bouton Enregistrer de « Mise en place d'emprunt »"""
    exiger(u)
    d = d if isinstance(d, dict) else {}
    cle = cle_de(d)
    prec = une("select * from emprunt where cle_idempotence = %s", (cle,))
    if prec:
        return vue(prec)
    jour = journee(u)
    i = u["institution_id"]
    bid = entier(d, "compteBancaireId")
    b = une("select id, trim(devise) as devise from compte_bancaire where id = %s and institution_id = %s and supprime_le is null", (bid, i)) if bid else None
    if not b:
        raise ErreurMetier("À remplir : banque.")
    ref = texte(d, "reference")
    if not ref:
        raise ErreurMetier("À remplir : Réf.Emprunt.")
    montant = entier(d, "montant")
    if not montant or montant <= 0:
        raise ErreurMetier("Montant : un montant supérieur à zéro.")
    duree = entier(d, "duree")
    if not duree or duree <= 0:
        raise ErreurMetier("Durée : un nombre de mois supérieur à zéro.")
    date_e = texte(d, "dateEmprunt")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_e):
        raise ErreurMetier("À remplir : Date Emprunt.")
    if date_e > jour:
        raise ErreurMetier("La date de l'emprunt ne peut pas dépasser la journée ouverte.")
    t = texte(d, "taux").replace(",", ".")
    if not re.match(r"^\d+(\.\d{1,4})?$", t):
        raise ErreurMetier("Taux annuel : un pourcentage, par exemple 12,5.")
    taux = Decimal(t)
    if taux >= 1000:
        raise ErreurMetier("Taux annuel : un pourcentage, par exemple 12,5.")
    totaux = {}
    for k, nom in (("totalInteret", "Total Intérêt"), ("totalCommission", "Total Commis."), ("totalFrais", "Total Frais")):
        v = entier(d, k, 0)
        if v is None or v < 0:
            raise ErreurMetier(f"{nom} : un montant positif ou nul.")
        totaux[k] = v
    compte = texte(d, "compteEmprunt") or "53300000"           # lot 10 : le compte proposé sous 533 (registre T167, T172)
    if compte.startswith(("533", "1622")):
        compte_institution(u, compte, "Compte Emprunt")
    c = une("select saisissable, ouvert from compte where numero = %s and institution_id = %s", (compte, i))
    subordonne = compte.startswith("1622")                    # B21 : emprunts et dettes subordonnés (PCCI, 1622 ; Instr. BCC 002, art. 9 et 10)
    if not (compte.startswith("533") or subordonne) or not c:  # PCCI : emprunts auprès des intermédiaires financiers au compte 53 (registre S61-1)
        raise ErreurMetier("Compte Emprunt : un compte 533 « Emprunts à terme » du plan (PCCI, compte 53), ou 1622 pour un emprunt subordonné.")
    decision, autorisation = texte(d, "decisionConseil"), texte(d, "autorisationBcc")
    if not decision:                                           # B29 : le Conseil d'administration autorise les emprunts (Instr. BCC 007, art. 17)
        raise ErreurMetier("À remplir : Décision du Conseil d'administration (Instr. BCC 007, art. 17 : le Conseil autorise les emprunts).")
    if subordonne and duree < 60:
        raise ErreurMetier("Emprunt subordonné : durée initiale d'au moins cinq ans (Instr. BCC 002, art. 10).")
    if subordonne and not autorisation:
        raise ErreurMetier("Emprunt subordonné : à remplir, Autorisation BCC (Instr. BCC 002, art. 10 : autorisation préalable).")
    if not (c["saisissable"] and c["ouvert"]):
        raise ErreurMetier(f"Compte Emprunt : {compte} est fermé ou non saisissable.")
    verrou_numero("emprunt", i)
    numero = int(valeur("select coalesce(max(numero), 0) + 1 from emprunt where institution_id = %s", (i,)))
    eid = valeur("""insert into emprunt (institution_id, agence_id, numero, compte_bancaire_id, reference, montant, devise, duree_mois, date_emprunt, taux_annuel,
                                         total_interet, total_commission, total_frais, commentaire, compte_emprunt, date_saisie, cle_idempotence, saisi_par,
                                         decision_conseil, autorisation_bcc)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id""",
                 (i, u["agence_id"], numero, b["id"], ref, montant, b["devise"], duree, date_e, taux, totaux["totalInteret"], totaux["totalCommission"],
                  totaux["totalFrais"], texte(d, "commentaire") or None, compte, jour, cle, u["id"], decision, autorisation or None))
    return vue(une("select * from emprunt where id = %s", (eid,)))


def capital_restant(e: dict) -> int:
    return e["montant"] - int(valeur("select coalesce(sum(amortissement), 0) from remboursement_emprunt where emprunt_id = %s", (e["id"],)))


def vue(e: dict) -> dict:
    b = une("select b.nom, cb.numero from compte_bancaire cb join banque b on b.id = cb.banque_id where cb.id = %s", (e["compte_bancaire_id"],))
    return {"id": e["id"], "numero": e["numero"], "compteBancaireId": e["compte_bancaire_id"], "banque": f"{b['nom']} {b['numero']}", "reference": e["reference"],
            "montant": e["montant"], "devise": e["devise"].strip(), "duree": e["duree_mois"], "dateEmprunt": e["date_emprunt"].isoformat(),
            "taux": str(e["taux_annuel"].normalize()).replace(".", ","), "totalInteret": e["total_interet"], "totalCommission": e["total_commission"],
            "totalFrais": e["total_frais"], "commentaire": e["commentaire"] or "", "compteEmprunt": e["compte_emprunt"], "compteInteret": compte_interet(e["duree_mois"], e["compte_emprunt"]),
            "dateSaisie": e["date_saisie"].isoformat(), "piece": e["piece"] or "", "capitalRestant": capital_restant(e),
            "decisionConseil": e.get("decision_conseil") or "", "autorisationBcc": e.get("autorisation_bcc") or ""}


def lire(u, numero: int) -> dict:
    """Remboursement : l'emprunt par son numéro (champ N°Compte), avec sa banque et son capital restant"""
    exiger(u)
    e = une("select * from emprunt where institution_id = %s and numero = %s", (u["institution_id"], numero))
    if not e:
        raise ErreurMetier("Emprunt introuvable.")
    return vue(e)


def en_cours(u) -> list[dict]:
    """Plan d'allègement 7.16 : le remboursement choisit l'emprunt dans la liste des emprunts en cours (capital restant à rembourser), au lieu d'un numéro tapé"""
    exiger(u)
    return [x for x in (vue(e) for e in lignes("select * from emprunt where institution_id = %s order by numero", (u["institution_id"],))) if x["capitalRestant"] > 0]


def rembourser(u, eid: int, d) -> dict:
    """Bouton Enregistrer de « Remboursement emprunt »"""
    exiger(u)
    d = d if isinstance(d, dict) else {}
    cle = cle_de(d)
    prec = une("select emprunt_id from remboursement_emprunt where cle_idempotence = %s", (cle,))
    if prec:
        return vue(une("select * from emprunt where id = %s", (prec["emprunt_id"],)))
    jour = journee(u)
    e = une("select * from emprunt where id = %s and institution_id = %s for update", (eid, u["institution_id"]))
    if not e:
        raise ErreurMetier("Emprunt introuvable.")
    date_r = texte(d, "date") or jour
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_r):
        raise ErreurMetier("À remplir : date.")
    if date_r < e["date_emprunt"].isoformat():
        raise ErreurMetier("La date du remboursement précède la date de l'emprunt.")
    if date_r > jour:
        raise ErreurMetier("La date du remboursement ne peut pas dépasser la journée ouverte.")
    m = {}
    for k, nom in (("amortissement", "Amortissement"), ("interet", "Intérêt"), ("commission", "Commission")):
        v = entier(d, k, 0)
        if v is None or v < 0:
            raise ErreurMetier(f"{nom} : un montant positif ou nul.")
        m[k] = v
    if not any(m.values()):
        raise ErreurMetier("Rien à rembourser : amortissement, intérêt ou commission.")
    if m["amortissement"] > capital_restant(e):                # registre S61-5
        raise ErreurMetier("Amortissement : plus que le capital restant.")
    accord = texte(d, "accordBcc")
    # Emprunt subordonné : rembourser du capital avant l'échéance convenue (date de l'emprunt plus sa durée) demande l'accord préalable de la BCC
    # (Instr. BCC 002, art. 10, al. 1, 2e et 3e tirets)
    if e["compte_emprunt"].startswith("1622") and m["amortissement"] and date_r < ajouter_mois(e["date_emprunt"], e["duree_mois"]).isoformat() and not accord:
        raise ErreurMetier("Emprunt subordonné : remboursement avant l'échéance, à remplir, Accord BCC (Instr. BCC 002, art. 10 : accord préalable de la BCC).")
    valeur("""insert into remboursement_emprunt (emprunt_id, date_operation, amortissement, interet, commission, cle_idempotence, saisi_par, accord_bcc)
              values (%s, %s, %s, %s, %s, %s, %s, %s) returning id""", (e["id"], date_r, m["amortissement"], m["interet"], m["commission"], cle, u["id"], accord or None))
    return vue(e)
