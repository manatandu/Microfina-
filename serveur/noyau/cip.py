"""Écart E06 (docs/reglementaire/ECARTS-2026-11-15.md) : Centrale des incidents de paiement, Instr. BCC 52.
Art. 10 et 15 : ouvertures et clôtures de comptes, création et modification des clients, déclarées dans les deux jours ouvrables (48 heures) ;
art. 13 : la BCC attribue l'identifiant client unique (ICU) ; art. 14 : contenu de la déclaration d'un compte. Mêmes règles que web/src/donnees/api.ts (cip)."""
import re
from datetime import date, timedelta

from .cloison import visibles
from .bd import ErreurMetier, executer, lignes, une, valeur
from .services import exiger, journee_courante
from .fuseau import jour_agence
from .conformite import EXPOSE

TYPES = {"ouverture_compte": "Ouverture de compte", "cloture_compte": "Clôture de compte", "nouveau_client": "Nouveau client", "modification_client": "Client modifié",
         "saisie_blocage": "Saisie, blocage ou avis à tiers détenteur", "incident_paiement": "Incident de paiement",
         "regularisation_incident": "Régularisation d'un incident de paiement", "interdiction_judiciaire": "Interdiction judiciaire",
         "levee_interdiction_judiciaire": "Levée d'une interdiction judiciaire", "nouveau_mandataire": "Nouveau mandataire", "fin_mandat": "Fin de mandat",
         "deces_client": "Décès d'un client", "cessation_personne_morale": "Cessation d'activité ou liquidation",
         "personne_exposee": "Personne politiquement exposée", "infraction_blanchiment": "Infraction de blanchiment ou de financement du terrorisme"}
# Loi 18/019, art. 78, al. 3, 2° et 3° : saisies, blocages et avis à tiers détenteur déclarés immédiatement ; les blocages en garantie d'un crédit
# ou d'un engagement par signature sont des sûretés, pas des mesures conservatoires : ils n'entrent pas
HORS_GARANTIE = """b.garantie_de is null and not exists (select 1 from engagement_signature e where e.blocage_id = b.id
                   or e.compte_garanti_id = b.compte_id and b.motif = 'Garantie de l''engagement par signature ' || e.reference)"""
COMPTES = ("ouverture_compte", "cloture_compte", "saisie_blocage", "incident_paiement", "regularisation_incident")
# Instr. BCC 52, art. 10, 11 et 17 : l'incident de paiement, daté de sa constatation, et sa régularisation
INCIDENT = """from incident i join compte_depot c on c.id = i.compte_id join produit_epargne pe on pe.id = c.produit_id
              where i.institution_id = %(i)s and i.type = 'incident_paiement'"""
# Art. 15 : création d'un mandataire et fin de son mandat (procurations S47, hors ayants droit d'un titulaire décédé). La ligne porte son nom et son identité :
# fiche du client s'il en est un, sinon celle de la procuration. Sans fin notée, le mandat finit le lendemain de sa date de fin.
_m = lambda c: f"case when mp.tiers_id is null then p.{c} else mp.{c} end"
MANDATAIRE = (f"""concat_ws(', ', nullif(concat_ws(' ', nullif({_m('nom')}, ''), nullif({_m('postnom')}, ''), nullif({_m('prenom')}, '')), ''),
                  to_char({_m('date_naissance')}, 'dd/mm/yyyy'), nullif({_m('lieu_naissance')}, ''), nullif({_m('adresse')}, ''))""")
PROCURATION = """from procuration p join tiers m on m.id = p.mandant_id left join tiers_personne mp on mp.tiers_id = p.mandataire_id
                 where m.institution_id = %(i)s and not p.ayant_droit"""
FIN_MANDAT = "coalesce(p.fin_le, p.date_fin + 1)"
# Art. 26 : la liste des clients personnes politiquement exposées (même critère que conformite.ppe_lister), déclarée au sous-registre LBC/FT ; un client
# y entre à l'autorisation de son dossier PPE ; l'article ne fixe pas de délai : ni échéance ni retard. L'information de la CENAREF reste à part (E02-2).
PPE = """from dossier_ppe d join tiers t on t.id = d.tiers_id where t.institution_id = %(i)s and d.autorise_le is not null and """ + EXPOSE
# Art. 24 et 25 : le client concerné par une infraction de blanchiment, sur une décision judiciaire notifiée (choix du porteur q04) ; l'art. 25 ne fixe pas de délai
INFRACTION = """from infraction_blanchiment x join tiers t on t.id = x.tiers_id where x.institution_id = %(i)s"""
SANS_DELAI = ("personne_exposee", "infraction_blanchiment")
FIN_ECHUE = "(p.fin_le is not null or p.date_fin < jour_agence())"
# Art. 14 : identité du titulaire, type, nature, RIB, devise et statut du compte. Les produits d'épargne (épargne, dépôt bloqué, tontine) sont des
# comptes d'épargne ; la nature suit la catégorie du titulaire (registre de l'unité A2 « contenu de la déclaration au SRCC »).
TYPE_COMPTE = {"EPARGNE": "Compte d'épargne", "BLOQUE": "Compte d'épargne", "TONTINE": "Compte d'épargne"}
NATURE_COMPTE = {"physique": "Compte individuel", "groupe": "Compte joint ou indivis", "morale": "Compte professionnel d'entreprise"}
STATUT_COMPTE = {"a_viser": "À viser", "ouvert": "Ouvert", "clos": "Clos"}
GENRE = {"M": "Masculin", "F": "Féminin"}


def rib(code_etablissement: str | None, code_agence: str | None, numero_rib: str | None) -> str:
    """Instr. BCC 28, annexe : 23 chiffres, code établissement (5, attribué par la BCC, complété de 0 à gauche), code agence (5, page Agence),
    numéro de compte (11, attribué à l'ouverture), clé RIB (2) ; « Clé RIB = 97 - (reste de la division 100xN/97) » (§ 2). Vide tant que le code
    établissement ou le code agence manque (registres T292 et T363). Même calcul que web/src/donnees/api.ts (rib)."""
    e, a, n = (code_etablissement or "").strip(), (code_agence or "").strip(), (numero_rib or "").strip()
    if not (re.fullmatch(r"[0-9]{1,5}", e) and re.fullmatch(r"[0-9]{5}", a) and re.fullmatch(r"[0-9]{11}", n)):
        return ""
    base = e.zfill(5) + a + n
    return f"{base}{97 - int(base) * 100 % 97:02d}"


def controler_rib(numero: str, quoi: str) -> None:
    """Choix du porteur q21 : le RIB d'une autre banque en RDC saisi dans le logiciel est vérifié. Instr. BCC 28, annexe, § 1 : 23 chiffres ;
    § 4 : « Le reste de la division de N par 97 est égal à 0 ». Un numéro d'un autre format n'est pas un RIB en RDC et reste libre."""
    n = re.sub(r"\s", "", numero or "")
    if re.fullmatch(r"[0-9]{23}", n) and int(n) % 97:
        raise ErreurMetier(f"{quoi} : clé RIB fausse (Instr. BCC 28, annexe, § 4).")


def echeance(d: date, feries: frozenset = frozenset(), jours: int = 2) -> date:
    """Deux jours ouvrables après l'événement : du lundi au vendredi, hors jours fériés de l'institution (art. 10 ; « 48 heures » à l'art. 15 ; registre E06-2).
    Le même compte sert aux 45 jours ouvrables de la réparation d'une plainte (Instr. BCC 39, art. 15, al. 2 ; registre T365)."""
    n = 0
    while n < jours:
        d += timedelta(days=1)
        if d.weekday() < 5 and d not in feries:
            n += 1
    return d


def jours_feries(institution_id: int) -> frozenset:
    """Jours fériés de l'institution (Paramétrage > Jours fériés, S34)"""
    return frozenset(r["date_ferie"] for r in lignes("select date_ferie from jour_ferie where institution_id = %s", (institution_id,)))


def evenements(u: dict, du: str, au: str, statut: str = "") -> list[dict]:
    exiger(u)
    for v, nom in ((du, "Du"), (au, "Au")):
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", v or ""):
            raise ErreurMetier(f"À remplir : {nom}.")
    if statut not in ("", "a_declarer", "declare"):
        raise ErreurMetier("Statut inconnu.")
    p = {"i": u["institution_id"], "du": du, "au": au}
    rows = lignes("""
      select 'ouverture_compte' as type, c.id as objet, c.ouvert_le as d, c.tiers_id as tiers, c.numero, pe.libelle as produit, pe.famille, trim(c.devise) as devise,
             null::text as mesure, null::text as mandataire, c.id as compte_id
        from compte_depot c join produit_epargne pe on pe.id = c.produit_id where c.institution_id = %(i)s and c.ouvert_le between %(du)s and %(au)s
      union all
      select 'cloture_compte', c.id, c.clos_le, c.tiers_id, c.numero, pe.libelle, pe.famille, trim(c.devise), null, null, c.id
        from compte_depot c join produit_epargne pe on pe.id = c.produit_id where c.institution_id = %(i)s and c.clos_le between %(du)s and %(au)s
      union all
      select 'nouveau_client', t.id, t.date_visa, t.id, t.numero, null, null, null, null, null, null from tiers t where t.institution_id = %(i)s and t.date_visa between %(du)s and %(au)s
      union all
      select 'modification_client', m.id, jour_agence(m.valide_le), t.id, t.numero, null, null, null, null, null, null from tiers_modification m join tiers t on t.id = m.tiers_id
        where t.institution_id = %(i)s and jour_agence(m.valide_le) between %(du)s and %(au)s
      union all
      select 'saisie_blocage', b.id, jour_agence(b.debut), c.tiers_id, c.numero, pe.libelle, pe.famille, trim(c.devise),
             case when b.saisie_reference is null then b.motif else b.saisie_reference || ' : ' || b.motif end, null, c.id
        from blocage b join compte_depot c on c.id = b.compte_id join produit_epargne pe on pe.id = c.produit_id
        where c.institution_id = %(i)s and jour_agence(b.debut) between %(du)s and %(au)s and """ + HORS_GARANTIE + """
      union all
      select 'incident_paiement', i.id, i.constate_le, i.tiers_id, c.numero, pe.libelle, pe.famille, trim(c.devise), null, null, c.id """ + INCIDENT + """
        and i.constate_le between %(du)s and %(au)s
      union all
      select 'regularisation_incident', i.id, i.regularise_le, i.tiers_id, c.numero, pe.libelle, pe.famille, trim(c.devise), null, null, c.id """ + INCIDENT + """
        and i.regularise_le between %(du)s and %(au)s
      union all
      select 'interdiction_judiciaire', x.id, jour_agence(x.notee_le), x.tiers_id, t.numero, null, null, null, null, null, null from interdiction_judiciaire x join tiers t on t.id = x.tiers_id
        where x.institution_id = %(i)s and jour_agence(x.notee_le) between %(du)s and %(au)s
      union all
      select 'levee_interdiction_judiciaire', x.id, jour_agence(x.mainlevee_notee_le), x.tiers_id, t.numero, null, null, null, null, null, null
        from interdiction_judiciaire x join tiers t on t.id = x.tiers_id
        where x.institution_id = %(i)s and x.mainlevee_notee_le is not null and jour_agence(x.mainlevee_notee_le) between %(du)s and %(au)s
      union all
      select 'nouveau_mandataire', p.id, jour_agence(p.cree_le), p.mandant_id, m.numero, null, null, null, null, """ + MANDATAIRE + ", null " + PROCURATION + """
        and jour_agence(p.cree_le) between %(du)s and %(au)s
      union all
      select 'fin_mandat', p.id, """ + FIN_MANDAT + """, p.mandant_id, m.numero, null, null, null, null, """ + MANDATAIRE + ", null " + PROCURATION + """
        and """ + FIN_ECHUE + " and " + FIN_MANDAT + """ between %(du)s and %(au)s
      union all
      select 'deces_client', t.id, coalesce(jour_agence(t.deces_saisi_le), t.deces_le), t.id, t.numero, null, null, null, null, null, null from tiers t
        where t.institution_id = %(i)s and t.deces_le is not null and coalesce(jour_agence(t.deces_saisi_le), t.deces_le) between %(du)s and %(au)s
      union all
      select 'cessation_personne_morale', t.id, jour_agence(t.cessation_saisie_le), t.id, t.numero, null, null, null, null, null, null from tiers t
        where t.institution_id = %(i)s and t.cessation_saisie_le is not null and jour_agence(t.cessation_saisie_le) between %(du)s and %(au)s
      union all
      select 'personne_exposee', t.id, jour_agence(d.autorise_le), t.id, t.numero, null, null, null, null, null, null """ + PPE + """
        and jour_agence(d.autorise_le) between %(du)s and %(au)s
      union all
      select 'infraction_blanchiment', x.id, jour_agence(x.notee_le), x.tiers_id, t.numero, null, null, null,
             initcap(x.nature) || ' : ' || x.reference || ' du ' || to_char(x.decision_le, 'dd/mm/yyyy'), null, null """ + INFRACTION + """
        and jour_agence(x.notee_le) between %(du)s and %(au)s
      order by 3, 1, 2""", p)
    rows = visibles(u, rows, "tiers")                              # ses membres (registre T213)
    j = journee_courante(u)
    jour = date.fromisoformat(j["date"]) if j else jour_agence(u)
    sortie = []
    feries = jours_feries(u["institution_id"])
    # Art. 13 : consultation préalable du SRCC à l'ouverture d'un compte, avec la trace de la réponse (registre E06-2)
    consultations = {r["objet_id"]: r for r in lignes("select objet_id, declare_le, reference from declaration_cip where institution_id = %s and type_evenement = 'consultation_srcc'",
                                                    (u["institution_id"],))}
    # Audit du 21/11/2026, point bloquant B13 (registre T226) : déclarations et membres lus en deux requêtes, quel que soit le nombre d'événements
    declarations = {(d["type_evenement"], d["objet_id"]): d for d in lignes(
        "select type_evenement, objet_id, declare_le, reference from declaration_cip where institution_id = %s and type_evenement <> 'consultation_srcc'", (u["institution_id"],))}
    membres = {t["id"]: t for t in lignes("""select t.id, t.type, t.icu, t.numero, coalesce(p.nom, m.raison_sociale) as nom, p.postnom, p.prenom,
                                                     p.sexe, p.date_naissance, p.lieu_naissance, p.adresse, m.forme, m.rccm, m.id_nat, m.adresse_siege
                                              from tiers t left join tiers_personne p on p.tiers_id = t.id left join tiers_morale m on m.tiers_id = t.id
                                              where t.id = any(%s)""", (list({r["tiers"] for r in rows}),))} if rows else {}
    comptes = {c["id"]: c for c in lignes("select c.id, c.numero, c.numero_rib, c.statut, a.code_rib from compte_depot c join agence a on a.id = c.agence_id where c.id = any(%s)",
                                          (list({r["compte_id"] for r in rows if r["compte_id"]}),))} if rows else {}
    etablissement = valeur("select code_etablissement from institution where id = %s", (u["institution_id"],))
    for r in rows:
        dc = declarations.get((r["type"], r["objet"]))
        if statut == "declare" and not dc or statut == "a_declarer" and dc:
            continue
        t = membres[r["tiers"]]
        e = r["d"] if r["type"] == "saisie_blocage" else None if r["type"] in SANS_DELAI else echeance(r["d"], feries)       # « immédiatement » (loi 18/019, art. 78, al. 3)
        cs = consultations.get(r["objet"]) if r["type"] == "ouverture_compte" else None
        ph, mo, k = t["type"] == "physique", t["type"] == "morale", comptes.get(r["compte_id"]) if r["type"] in COMPTES else None
        sortie.append({"type": r["type"], "typeLibelle": TYPES[r["type"]], "objetId": r["objet"], "date": r["d"].isoformat(), "echeance": e.isoformat() if e else "",
                       "enRetard": bool(e) and not dc and jour > e, "tiersId": r["tiers"], "membre": t["numero"], "client": " ".join(x for x in (t["nom"], t["postnom"], t["prenom"]) if x),
                       "categorie": {"physique": "Personne physique", "morale": "Personne morale", "groupe": "Groupe"}[t["type"]],
                       "compte": r["numero"] if r["type"] in COMPTES else "", "produit": r["produit"] or "", "devise": r["devise"] or "", "mesure": r["mesure"] or "", "mandataire": r["mandataire"] or "",
                       "icu": t["icu"] or "", "declareLe": dc["declare_le"].isoformat() if dc else "", "reference": dc["reference"] if dc else "",
                       "consulteLe": cs["declare_le"].isoformat() if cs else "", "reponseSrcc": cs["reference"] if cs else "",
                       # art. 14 : identité du titulaire (personne physique ; personne morale) et données du compte
                       "genre": GENRE.get(t["sexe"] or "", "") if ph else "", "dateNaissance": t["date_naissance"].isoformat() if ph and t["date_naissance"] else "",
                       "lieuNaissance": (t["lieu_naissance"] or "") if ph else "", "adresse": (t["adresse"] or "") if ph else "",
                       "formeJuridique": (t["forme"] or "") if mo else "", "rccm": (t["rccm"] or "") if mo else "", "idNat": (t["id_nat"] or "") if mo else "",
                       "siege": (t["adresse_siege"] or "") if mo else "", "typeCompte": TYPE_COMPTE.get(r["famille"], "") if k else "",
                       "natureCompte": NATURE_COMPTE[t["type"]] if k else "", "statutCompte": STATUT_COMPTE[k["statut"]] if k else "",
                       "rib": rib(etablissement, k["code_rib"], k["numero_rib"]) if k else ""})
    return sortie


def declarer(u: dict, d: dict) -> list[dict]:
    """Note la déclaration faite à la CIP (support papier ou électronique) : date et référence, pour les événements choisis"""
    exiger(u)
    d = d if isinstance(d, dict) else {}
    ev = d.get("evenements")
    if not isinstance(ev, list) or not ev:
        raise ErreurMetier("Choisir au moins un événement à déclarer.")
    date_, ref = str(d.get("date") or "").strip(), str(d.get("reference") or "").strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_) or not ref:
        raise ErreurMetier("À remplir : date et référence de la déclaration.")
    j = journee_courante(u)
    if j and date_ > j["date"]:
        raise ErreurMetier("La date de la déclaration ne peut pas dépasser la journée ouverte.")
    for x in ev:
        type_, oid = (x or {}).get("type"), (x or {}).get("objetId")
        if type_ not in TYPES or not isinstance(oid, int):
            raise ErreurMetier("Événement inconnu.")
        sql = {"ouverture_compte": "select ouvert_le from compte_depot where id = %s and institution_id = %s",
               "cloture_compte": "select clos_le from compte_depot where id = %s and institution_id = %s",
               "nouveau_client": "select date_visa from tiers where id = %s and institution_id = %s",
               "modification_client": "select jour_agence(m.valide_le) from tiers_modification m join tiers t on t.id = m.tiers_id where m.id = %s and t.institution_id = %s",
               "saisie_blocage": "select jour_agence(b.debut) from blocage b join compte_depot c on c.id = b.compte_id where b.id = %s and c.institution_id = %s and "
                                 + HORS_GARANTIE,
               "incident_paiement": "select constate_le from incident where id = %s and institution_id = %s and type = 'incident_paiement'",
               "regularisation_incident": "select regularise_le from incident where id = %s and institution_id = %s and type = 'incident_paiement'",
               "interdiction_judiciaire": "select jour_agence(notee_le) from interdiction_judiciaire where id = %s and institution_id = %s",
               "levee_interdiction_judiciaire": "select jour_agence(mainlevee_notee_le) from interdiction_judiciaire where id = %s and institution_id = %s",
               "nouveau_mandataire": "select jour_agence(p.cree_le) from procuration p join tiers m on m.id = p.mandant_id where p.id = %s and m.institution_id = %s and not p.ayant_droit",
               "fin_mandat": f"select {FIN_MANDAT} from procuration p join tiers m on m.id = p.mandant_id where p.id = %s and m.institution_id = %s and not p.ayant_droit and {FIN_ECHUE}",
               "deces_client": "select coalesce(jour_agence(deces_saisi_le), deces_le) from tiers where id = %s and institution_id = %s",
               "cessation_personne_morale": "select jour_agence(cessation_saisie_le) from tiers where id = %s and institution_id = %s",
               "personne_exposee": """select jour_agence(d.autorise_le) from dossier_ppe d join tiers t on t.id = d.tiers_id
                                      where t.id = %s and t.institution_id = %s and d.autorise_le is not null and """ + EXPOSE,
               "infraction_blanchiment": "select jour_agence(notee_le) from infraction_blanchiment where id = %s and institution_id = %s"}[type_]
        de = valeur(sql, (oid, u["institution_id"]))
        if not de:
            raise ErreurMetier("Événement inconnu.")
        if type_ in ("incident_paiement", "regularisation_incident"):
            # Instr. BCC 52, art. 20 : le compte de l'incident est d'abord enregistré au sous-registre clients-comptes (SRCC)
            c = une("""select c.numero, exists (select 1 from declaration_cip x where x.institution_id = %s and x.type_evenement = 'ouverture_compte' and x.objet_id = c.id) as srcc
                       from incident i join compte_depot c on c.id = i.compte_id where i.id = %s""", (u["institution_id"], oid))
            if not c["srcc"]:
                raise ErreurMetier(f"Compte {c['numero']} : déclarer d'abord son ouverture au SRCC (Instr. BCC 52, art. 20).")
        if type_ == "ouverture_compte":
            # Instr. BCC 52, art. 14 : la déclaration d'ouverture contient le RIB du compte (Instr. BCC 28, annexe ; registre T363)
            c = une("select c.numero, c.numero_rib, a.code_rib from compte_depot c join agence a on a.id = c.agence_id where c.id = %s", (oid,))
            if not rib(valeur("select code_etablissement from institution where id = %s", (u["institution_id"],)), c["code_rib"], c["numero_rib"]):
                raise ErreurMetier(f"Compte {c['numero']} : RIB incomplet, remplir le Code établissement (BCC) dans Info société et le Code agence (RIB) de l'agence (Instr. BCC 52, art. 14 ; Instr. BCC 28, annexe).")
        if date_ < de.isoformat():
            raise ErreurMetier("La déclaration précède l'événement.")
        if valeur("select 1 from declaration_cip where institution_id = %s and type_evenement = %s and objet_id = %s", (u["institution_id"], type_, oid)):
            raise ErreurMetier("Événement déjà déclaré.")
        executer("""insert into declaration_cip (institution_id, type_evenement, objet_id, date_evenement, declare_le, reference, declare_par)
                    values (%s, %s, %s, %s, %s, %s, %s)""", (u["institution_id"], type_, oid, de, date_, ref, u["id"]))
    return [{"type": x["type"], "objetId": x["objetId"]} for x in ev]


def noter_consultation(u: dict, d: dict) -> dict:
    """Art. 13 : la consultation du SRCC faite avant l'ouverture d'un compte, et la trace de la réponse (registre E06-2)"""
    exiger(u)
    d = d if isinstance(d, dict) else {}
    cid, date_, ref = d.get("compteId"), str(d.get("date") or "").strip(), str(d.get("reference") or "").strip()
    c = une("select ouvert_le from compte_depot where id = %s and institution_id = %s", (cid, u["institution_id"])) if isinstance(cid, int) and not isinstance(cid, bool) else None
    if not c or not c["ouvert_le"]:
        raise ErreurMetier("Compte inconnu.")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_) or not ref:
        raise ErreurMetier("À remplir : date de la consultation et référence de la réponse.")
    if date_ > c["ouvert_le"].isoformat():
        raise ErreurMetier("La consultation précède l'ouverture du compte : au plus tard le jour de l'ouverture.")
    if valeur("select 1 from declaration_cip where institution_id = %s and type_evenement = 'consultation_srcc' and objet_id = %s", (u["institution_id"], cid)):
        raise ErreurMetier("Consultation déjà notée pour ce compte.")
    executer("""insert into declaration_cip (institution_id, type_evenement, objet_id, date_evenement, declare_le, reference, declare_par)
                values (%s, 'consultation_srcc', %s, %s, %s, %s, %s)""", (u["institution_id"], cid, c["ouvert_le"], date_, ref, u["id"]))
    return {"compteId": cid, "consulteLe": date_, "reponseSrcc": ref}


def noter_icu(u: dict, tid: int, d: dict) -> dict:
    """Art. 13 : identifiant client unique attribué ou confirmé par la BCC"""
    exiger(u)
    icu = str((d or {}).get("icu") or "").strip()
    if not icu:
        raise ErreurMetier("À remplir : ICU.")
    if not une("select 1 from tiers where id = %s and institution_id = %s", (tid, u["institution_id"])):
        raise ErreurMetier("Client introuvable.")
    if valeur("select 1 from tiers where icu = %s and id <> %s and institution_id = %s", (icu, tid, u["institution_id"])):
        raise ErreurMetier("Cet ICU est déjà noté pour un autre client.")
    executer("update tiers set icu = %s where id = %s", (icu, tid))
    return {"tiersId": tid, "icu": icu}
