"""S58 : banques et comptes bancaires de l'institution (manuel Microfina++, p. 67). Mêmes règles que web/src/donnees/api.ts (banques)."""
import re

from .bd import ErreurMetier, executer, lignes, une, valeur
from .services import compte_institution, exiger

# PCCI, compte 560 « Comptes NOSTRI disponible » : le compte d'une banque de l'institution en est un sous-compte
NOSTRI = {"5600": "Organe faîtier", "5601": "Banque et autres intermédiaires financiers", "5602": "Coopérative d'Epargne et de Crédit",
          "5603": "Institution de Micro Finance"}


def droit(u):
    return exiger(u, "chef_agence")          # profil habilité : à confirmer


def texte(d, k):
    v = d.get(k) if isinstance(d, dict) else None
    return v.strip() if isinstance(v, str) else ""


def intitule_pcci(compte: str) -> str:
    return NOSTRI.get(compte[:4], "")


def compte_du_plan(u, numero: str, quoi: str):
    """T16 : un compte saisi existe dans le plan de comptes (S102), saisissable et ouvert ; lot 10 : un compte de l'institution (registre T172)"""
    compte_institution(u, numero, quoi)
    c = une("select saisissable, ouvert from compte where numero = %s and institution_id = %s", (numero, u["institution_id"]))
    if not (c["saisissable"] and c["ouvert"]):
        raise ErreurMetier(f"{quoi} : {numero} est fermé ou non saisissable.")


def lire(u) -> dict:
    exiger(u)
    i = u["institution_id"]
    return {
        "devises": [r["code"] for r in lignes("select code from devise order by code")],   # S35 : toutes les devises créées
        "banques": lignes("""select id, code, nom as libelle, compte_liaison as "compteLiaison", coalesce(adresse, '') as adresse, congolaise
                             from banque where institution_id = %s and supprime_le is null order by code""", (i,)),
        "comptes": [{**r, "intitule": intitule_pcci(r["compte"])} for r in
                    lignes("""select cb.id, cb.banque_id as "banqueId", c.numero as compte, c.libelle, cb.numero as "numeroBancaire", trim(cb.devise) as devise,
                                     cb.journal_id as "journalId", coalesce(cb.contact_nom, '') as "contactNom",
                                     coalesce(cb.contact_nom_complet, '') as "contactNomComplet", coalesce(cb.contact_telephone, '') as "contactTelephone",
                                     coalesce(cb.compte_penalite, '') as "comptePenalite", coalesce(cb.contact_adresse, '') as "contactAdresse"
                              from compte_bancaire cb join compte c on c.id = cb.compte_id where cb.institution_id = %s and cb.supprime_le is null order by c.numero""", (i,))],
        "journaux": lignes("select id, code, libelle from journal where institution_id = %s and type = 'banque' and actif and not supprime order by code", (i,)),
    }


def controler_banque(u, d, bid=None):
    code, libelle, liaison = texte(d, "code"), texte(d, "libelle"), texte(d, "compteLiaison")
    manque = [n for n, v in (("code banque", code), ("libellé", libelle), ("compte liaison", liaison)) if not v]
    if manque:
        raise ErreurMetier("À remplir : " + ", ".join(manque) + ".")
    if not liaison.isdigit():
        raise ErreurMetier("Compte liaison : chiffres seulement.")
    compte_du_plan(u, liaison, "Compte liaison")              # registre S58-1 (T16) ; le PCCI ne nomme pas de compte pour cela
    if valeur("select 1 from banque where institution_id = %s and code = %s and id is distinct from %s and supprime_le is null", (u["institution_id"], code, bid)):
        raise ErreurMetier("Ce code banque existe déjà.")
    # Instr. BCC 002, art. 15 : « banques, institutions financières congolaises : 25 % » ; une banque étrangère pèse 100 % (registre T318)
    return code, libelle, liaison, texte(d, "adresse") or None, d.get("congolaise") is not False


def enregistrer_banque(u, d, bid: int | None = None) -> dict:
    """« Banque Client » (p. 67) : Code Banque*, Libellé*, Compte Liaison*, Adresse ; banque ou institution financière congolaise (T318)"""
    droit(u)
    if bid is not None and not une("select 1 from banque where id = %s and institution_id = %s and supprime_le is null for update", (bid, u["institution_id"])):
        raise ErreurMetier("Banque introuvable.")
    code, libelle, liaison, adresse, congolaise = controler_banque(u, d, bid)
    if bid is None:
        bid = valeur("insert into banque (institution_id, code, nom, compte_liaison, adresse, congolaise) values (%s, %s, %s, %s, %s, %s) returning id",
                     (u["institution_id"], code, libelle, liaison, adresse, congolaise))
    else:
        executer("update banque set code = %s, nom = %s, compte_liaison = %s, adresse = %s, congolaise = %s where id = %s", (code, libelle, liaison, adresse, congolaise, bid))
    return lire(u)


def supprimer_banque(u, bid: int) -> dict:
    droit(u)
    if not une("select 1 from banque where id = %s and institution_id = %s and supprime_le is null for update", (bid, u["institution_id"])):
        raise ErreurMetier("Banque introuvable.")
    if valeur("select 1 from compte_bancaire where banque_id = %s and supprime_le is null", (bid,)):
        raise ErreurMetier("Cette banque a des comptes de l'institution : les supprimer d'abord.")
    executer("update banque set supprime_le = now(), supprime_par = %s where id = %s", (u["id"], bid))   # registre T02 : suppression logique
    return lire(u)


def enregistrer_compte(u, d, cid: int | None = None) -> dict:
    """« Banque Institution » (p. 67) : Banque*, Compte*, N° Compte Bancaire*, journal*, Nom* ; devise (PCCI § 10 : monnaie utilisée)"""
    droit(u)
    i = u["institution_id"]
    actuel = None
    if cid is not None:
        actuel = une("select cb.*, c.numero as compte from compte_bancaire cb join compte c on c.id = cb.compte_id where cb.id = %s and cb.institution_id = %s and cb.supprime_le is null for update", (cid, i))
        if not actuel:
            raise ErreurMetier("Compte bancaire introuvable.")
    compte, numero, devise, nom = texte(d, "compte"), texte(d, "numeroBancaire"), texte(d, "devise"), texte(d, "contactNom")
    banque = une("select * from banque where id = %s and institution_id = %s and supprime_le is null", (d.get("banqueId"), i)) if isinstance(d.get("banqueId"), int) else None
    journal = d.get("journalId")
    manque = [n for n, v in (("banque", banque), ("compte", compte), ("n° compte bancaire", numero), ("devise", devise), ("journal", journal), ("nom", nom)) if not v]
    if manque:
        raise ErreurMetier("À remplir : " + ", ".join(manque) + ".")
    from .cip import controler_rib
    controler_rib(numero, "N° compte bancaire")                          # choix du porteur q21 (Instr. BCC 28, annexe, § 4)
    # Instr. BCC 002, art. 15 et 28, al. 4 : les prêts à terme (530) et leurs créances rattachées (538) chez une banque s'additionnent avec ses comptes NOSTRI (T393)
    if not re.match(r"^(560[0-3]|53[08])[0-9]*$", compte):
        raise ErreurMetier("Compte : sous-compte de 560 « Comptes NOSTRI disponible » (PCCI, compte 56), de 530 « Prêts à terme » ou de 538 « Créances et dettes rattachées » (PCCI, compte 53), par exemple 5601….")
    if not une("select 1 from devise where code = %s", (devise,)):
        raise ErreurMetier("Devise inconnue.")
    penalite = texte(d, "comptePenalite") or None              # registre S58-3 : texte p. 67 « Saisir le compte de pénalité »
    if penalite:
        if not penalite.startswith("60"):                    # registre S58-6 : une charge sur opérations avec les intermédiaires financiers (PCCI, compte 60)
            raise ErreurMetier("Compte de pénalité : un compte de charges du compte 60 (PCCI), par exemple 607 « Autres charges financières ».")
        compte_du_plan(u, penalite, "Compte de pénalité")
    if not valeur("select 1 from journal where id = %s and institution_id = %s and type = 'banque' and actif and not supprime", (journal, i)):
        raise ErreurMetier("Journal de banque inconnu.")
    if valeur("select 1 from compte_bancaire where banque_id = %s and numero = %s and id is distinct from %s and supprime_le is null", (banque["id"], numero, cid)):
        raise ErreurMetier("Ce numéro de compte existe déjà dans cette banque.")
    if valeur("""select 1 from compte_bancaire cb join compte c on c.id = cb.compte_id where c.numero = %s and cb.id is distinct from %s and cb.supprime_le is null""", (compte, cid)):
        raise ErreurMetier("Ce compte comptable est déjà attribué à un compte bancaire.")
    if actuel and actuel["compte"] != compte and valeur("select 1 from ligne_ecriture where compte_id = %s", (actuel["compte_id"],)):
        raise ErreurMetier("Ce compte a des écritures : son numéro comptable ne change plus.")
    libelle = f"{banque['nom']} {devise}"
    if valeur("select 1 from compte where numero = %s and institution_id is null", (compte,)):     # lot 10 : un compte de l'institution (registre T172)
        raise ErreurMetier(f"Compte : {compte} est un compte du PCCI ; ouvrir le compte de la banque sous lui, par exemple {compte.ljust(8, '0')}.")
    # Lot 10 : le compte de la banque est un compte de l'institution, bloqué (registre T171, S109-4)
    compte_id = valeur("select id from compte where numero = %s and institution_id = %s", (compte, i)) or \
        valeur("insert into compte (institution_id, numero, libelle, classe, nature, bloque) values (%s, %s, %s, 5, 'actif', true) returning id", (i, compte, libelle))
    contact = (nom, texte(d, "contactNomComplet") or None, texte(d, "contactTelephone") or None, texte(d, "contactAdresse") or None, penalite)
    if cid is None:
        executer("""insert into compte_bancaire (institution_id, banque_id, numero, devise, compte_id, journal_id, contact_nom, contact_nom_complet, contact_telephone,
                                                 contact_adresse, compte_penalite)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""", (i, banque["id"], numero, devise, compte_id, journal, *contact))
    else:
        executer("""update compte_bancaire set banque_id = %s, numero = %s, devise = %s, compte_id = %s, journal_id = %s, contact_nom = %s,
                    contact_nom_complet = %s, contact_telephone = %s, contact_adresse = %s, compte_penalite = %s where id = %s""",
                 (banque["id"], numero, devise, compte_id, journal, *contact, cid))
    return lire(u)


def supprimer_compte(u, cid: int) -> dict:
    droit(u)
    cb = une("select * from compte_bancaire where id = %s and institution_id = %s and supprime_le is null for update", (cid, u["institution_id"]))
    if not cb:
        raise ErreurMetier("Compte bancaire introuvable.")
    if valeur("select 1 from ligne_ecriture where compte_id = %s", (cb["compte_id"],)):
        raise ErreurMetier("Ce compte a des écritures : il ne se supprime pas.")
    executer("update compte_bancaire set supprime_le = now(), supprime_par = %s where id = %s", (u["id"], cid))   # registre T02 : suppression logique
    return lire(u)
