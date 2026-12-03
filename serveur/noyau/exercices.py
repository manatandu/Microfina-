"""S11 : Administration > Exercices (manuel Microfina++, p. 20 et 21). Mêmes règles que web/src/donnees/api.ts (exercices)."""
from datetime import date

from .bd import ErreurMetier, executer, lignes, une
from .services import exiger


def droit(u):
    return exiger(u, "chef_agence")          # profil habilité : registre T07, en attendant S03 à S06


def lire(u) -> dict:
    exiger(u)
    i = u["institution_id"]
    ex = [{**e, "clotureLe": e["cloture_le"].date().isoformat() if e["cloture_le"] else ""} for e in
          lignes("select annee, actif, ouvert, valide, cloture_le from exercice where institution_id = %s order by annee", (i,))]
    for e in ex:
        del e["cloture_le"]
    en_cours = next((e["annee"] for e in ex if e["actif"]), None)   # registre S11-1 : l'exercice actif est l'exercice en cours
    c = une("select cessation_le, fin_liquidation_le from institution where id = %s", (i,))
    return {
        "exercices": ex,
        "enCours": en_cours,
        # V045-2 : cessation d'activité ; la liquidation est un seul exercice jusqu'à sa fin (PCCI § 2.2, al. 1 ; § 4.3.1, al. 2)
        "cessationLe": c["cessation_le"].isoformat() if c and c["cessation_le"] else "",
        "finLiquidationLe": c["fin_liquidation_le"].isoformat() if c and c["fin_liquidation_le"] else "",
        "journaux": lignes("select id, code, libelle, type from journal where institution_id = %s and not supprime order by code", (i,)),
        "details": lignes("""select d.id, d.annee, d.journal_id as "journalId", j.libelle, j.code, j.type, d.actif, d.ouvert, d.compteur
                             from journal_detail d join journal j on j.id = d.journal_id where d.institution_id = %s order by d.annee, j.code""", (i,)),
    }


def annee_de(v) -> int:
    try:
        a = int(str(v).strip())
    except (TypeError, ValueError):
        raise ErreurMetier("Année invalide.")
    if not 1900 <= a <= 2999:
        raise ErreurMetier("Année invalide.")
    return a


def enregistrer(u, d) -> dict:
    """« Nouvel Exercice » (p. 20) : Année*, puis les cases Actif ?, Ouvert ?, Validé ? cochées dans la liste, Enregistrer."""
    droit(u)
    i = u["institution_id"]
    texte = str(d.get("annee") or "").strip()
    lignes_ = d.get("lignes") or []
    if not texte and not lignes_ and "cessationLe" not in d:
        raise ErreurMetier("À remplir : année.")
    if texte:
        annee_de(texte)
    # Tout est contrôlé avant d'écrire : une erreur ne laisse rien à moitié enregistré
    voulu = {e["annee"]: e for e in lignes("select * from exercice where institution_id = %s for update", (i,))}
    maj = []
    for l in lignes_:
        a = annee_de(l.get("annee"))
        e = voulu.get(a)
        if not e:
            raise ErreurMetier("Exercice introuvable.")
        valide = bool(l.get("valide"))
        if e["valide"] and not valide:
            # Registre S11-3 : PCCI § 3.4 (irréversibilité) et § 4.3.6 (intangibilité du bilan d'ouverture)
            raise ErreurMetier(f"L'exercice {a} est validé : il ne se rouvre pas.")
        if valide and not e["valide"] and une("""select 1 from journee_comptable j join agence g on g.id = j.agence_id
                                                  where g.institution_id = %s and extract(year from j.date_comptable) = %s and j.statut <> 'fermee'""", (i, a)):
            raise ErreurMetier(f"L'exercice {a} a encore une journée ouverte : la comptabiliser avant de le valider.")
        if valide and not e["valide"] and not e["cloture_le"]:          # la clôture annuelle (S127) vient avant la validation (S11)
            raise ErreurMetier(f"Clôturer d'abord l'exercice {a} (Comptabilité > Clôture > Clôture) : ses écritures de clôture et son résultat passent avant sa validation.")
        voulu[a] = {**e, "actif": bool(l.get("actif")), "ouvert": bool(l.get("ouvert")), "valide": valide}
        maj.append(a)
    if sum(1 for e in voulu.values() if e["actif"]) > 1:
        raise ErreurMetier("Un seul exercice actif à la fois.")   # registre S11-1
    cessation = cessation_voulue(u, d, voulu) if "cessationLe" in d else False
    if texte:
        a = annee_de(texte)
        if a in voulu:
            raise ErreurMetier("Cet exercice existe déjà.")
        executer("insert into exercice (institution_id, annee) values (%s, %s)", (i, a))
        from .jours import poser_feries_legaux
        poser_feries_legaux(i, a)   # jours fériés légaux repris chaque année (plan d'allègement, point 2.22)
    for a in maj:
        e = voulu[a]
        executer("update exercice set actif = %s, ouvert = %s, valide = %s where institution_id = %s and annee = %s", (e["actif"], e["ouvert"], e["valide"], i, a))
    if cessation is not False:
        executer("update institution set cessation_le = %s where id = %s", (cessation, i))
    suite(i)
    return lire(u)


def cessation_voulue(u, d, voulu: dict):
    """V045-2 : Cessation d'activité le : une date au plus tard à la journée ouverte, dans un exercice pas encore clôturé ; figée dès que l'exercice
    de la cessation est clôturé, car sa clôture solde les comptes de gestion jusqu'à cette date (PCCI § 2.2, al. 1 ; § 4.3.1, al. 2)"""
    from .services import journee_courante
    texte = str(d.get("cessationLe") or "").strip()
    try:
        nouvelle = date.fromisoformat(texte) if texte else None
    except ValueError:
        raise ErreurMetier("Cessation d'activité le : date invalide.")
    avant = une("select cessation_le from institution where id = %s", (u["institution_id"],))["cessation_le"]
    if nouvelle == avant:
        return avant
    for x in (avant, nouvelle):
        if x and (voulu.get(x.year) or {}).get("cloture_le"):
            raise ErreurMetier(f"L'exercice {x.year} est clôturé : la date de cessation d'activité n'y change plus.")
    j = journee_courante(u)
    if nouvelle and (not j or nouvelle > date.fromisoformat(j["date"])):
        raise ErreurMetier(f"Cessation d'activité le : au plus tard le {date.fromisoformat(j['date']):%d/%m/%Y}, journée ouverte." if j
                           else "Cessation d'activité le : aucune journée ouverte.")
    return nouvelle


def suite(i: int) -> None:
    """Plan d'allègement, point 8.6 : l'exercice clôturé n'est plus en cours ; le plus ancien exercice ouvert et non clôturé prend la suite"""
    if une("select 1 from exercice where institution_id = %s and actif and not valide", (i,)):
        return
    executer("update exercice set actif = false where institution_id = %s and actif", (i,))
    executer("""update exercice set actif = true where institution_id = %s and annee = (select min(annee) from exercice
                where institution_id = %s and ouvert and not valide)""", (i, i))


def ouvrir(u, annee) -> dict:
    """« Ouverture d'un Exercice » (p. 21) : Exercice à ouvrir, Ouvrir ; la Liste Détails Journal reçoit les journaux de l'institution."""
    droit(u)
    i = u["institution_id"]
    a = annee_de(annee)
    if not une("select 1 from exercice where institution_id = %s and annee = %s for update", (i, a)):
        raise ErreurMetier("Exercice introuvable.")
    if une("select 1 from journal_detail where institution_id = %s and annee = %s", (i, a)):
        raise ErreurMetier("Cet exercice est déjà ouvert.")
    executer("""insert into journal_detail (institution_id, annee, journal_id) select %s, %s, id from journal where institution_id = %s""", (i, a, i))
    executer("update exercice set ouvert = true where institution_id = %s and annee = %s", (i, a))
    suite(i)   # point 8.6 : sans autre exercice en cours, celui-ci le devient
    return lire(u)


def completer(u, d) -> dict:
    """« Completer journal detail de l'exercice encours » (p. 21) : les journaux cochés reçoivent leur ligne dans l'exercice en cours.
    Le bas de l'écran est coupé sur la capture ; bouton Enregistrer et confirmation (registre S11-8, manuel p. 11)."""
    droit(u)
    i = u["institution_id"]
    a = lire(u)["enCours"]
    if a is None:
        raise ErreurMetier("Aucun exercice en cours.")
    ids = d.get("journalIds") if isinstance(d, dict) and isinstance(d.get("journalIds"), list) else []
    if not ids:
        raise ErreurMetier("À remplir : journaux à ajouter.")
    for jid in ids:
        if not une("select 1 from journal where id = %s and institution_id = %s and not supprime", (jid, i)):
            raise ErreurMetier("Journal inconnu.")
    for jid in ids:
        if not une("select 1 from journal_detail where institution_id = %s and annee = %s and journal_id = %s", (i, a, jid)):
            executer("insert into journal_detail (institution_id, annee, journal_id) values (%s, %s, %s)", (i, a, jid))
    return lire(u)
