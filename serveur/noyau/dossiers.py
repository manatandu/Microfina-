"""S86 à S88 : Crédit > Dossier de crédit : demande (analyse), contrôle, approbation (manuel Microfina++, p. 113 et 114).
Mêmes règles que web/src/donnees/api.ts (dossiers). Registre S86-1 à S86-6, S87-1 à S87-3, S88-1 à S88-6, CR-2, CR-3, CR-8, CR-14, CR-25.

- Demande : produit, client, cycle, effectifs et montants hommes et femmes, groupes solidaires ; Suivant, détail : province et ville (région et
  préfecture du manuel), effectifs et montants ressaisis, Enregistrer (texte p. 113, 2.1 à 2.8).
- Contrôle : effectif, nombre de groupes et montant ressaisis par un autre utilisateur, Terminer (2.9 à 2.12).
- Approbation : montant approuvé ressaisi, Approuver (2.13 à 2.15) ; Centrale des risques (Instr. BCC 05), plafonds (Instr. BCC 002 ; loi 002/2002),
  personnes apparentées (Instr. BCC 51), gel des avoirs (loi 22/068)."""
from datetime import date

from psycopg.types.json import Jsonb

from .bd import ErreurMetier, executer, lignes, une, valeur, verrou_numero
from .services import cours, est_coopec, exiger, journee_courante, json_lu, titulaire
from .fuseau import jour_agence

APPARENTES = ("actionnaire", "administrateur", "dirigeant", "personnel", "famille", "societe_liee", "contrat", "filiale_ec")
EN_COURS = ("mis_en_place", "vise", "debloque")                           # crédits qui comptent dans l'encours


def entier(d, k, nom, mini=0) -> int:
    v = (d or {}).get(k)
    if v in (None, ""):
        v = 0
    if not isinstance(v, int) or isinstance(v, bool) or v < mini:
        raise ErreurMetier(f"{nom} : un nombre entier, {mini} ou plus.")
    return v


def jour(u) -> date:
    j = journee_courante(u)
    return date.fromisoformat(j["date"]) if j else jour_agence(u)


def produit(u, pid) -> dict:
    p = une("select * from produit_credit where id = %s and institution_id = %s", (pid, u["institution_id"])) if isinstance(pid, int) and not isinstance(pid, bool) else None
    if not p:
        raise ErreurMetier("À remplir : Produit.")
    return p


def contexte(u) -> dict:
    exiger(u)
    i = u["institution_id"]
    return {"produits": [{"id": p["id"], "nom": p["nom"], "devise": p["devise"].strip(), "physique": p["client_physique"], "groupe": p["client_groupe"],
                          "entreprise": p["client_entreprise"], "montantMin": int(p["montant_min"] * 100), "montantMax": int(p["montant_max"] * 100),
                          "dureeMin": p["duree_min"], "dureeMax": p["duree_max"], "typeAssuranceId": p["type_assurance_id"],
                          "fondsCommun": p["solidarite_destination"] == "commun"}   # registre T143
                         for p in lignes("select * from produit_credit where institution_id = %s and actif order by numero", (i,))],
            "cycles": lignes("select id, code, libelle from credit_cycle where institution_id = %s and actif order by code", (i,)),
            "provinces": lignes("select id, nom from localite where niveau = 'province' and actif order by nom"),
            "villes": lignes("select id, parent_id as \"provinceId\", nom, nature from localite where niveau = 'ville' and actif order by nom"),   # nature : registre S20-8
            # lieu de l'activité jusqu'à la commune, au secteur ou à la chefferie (registre T41)
            "communes": lignes("select id, parent_id as \"villeId\", nom, nature from localite where niveau = 'commune' and actif order by nom"),
            "fondsPropres": fonds_propres(u), "coopec": est_coopec(u),
            "faitiere": (valeur("select faitiere_affiliation from institution where id = %s", (i,)) or "") if est_coopec(u) else "",   # Instr. BCC 0011, art. 8 (T273)
            # Plan d'allègement, point 6.1 : ce que la mise en place demandait se saisit à la demande
            "objets": lignes("select id, libelle from credit_objet where institution_id = %s and actif order by libelle", (i,)),
            "assureurs": lignes("select id, nom, type_assurance_id as \"typeAssuranceId\" from credit_assureur where institution_id = %s order by nom", (i,)),
            "lignesBudget": lignes("select id, numero, libelle from budget_ligne where institution_id = %s and actif order by numero", (i,))}


def fonds_propres(u) -> dict | None:
    f = une("select * from fonds_propres where institution_id = %s order by date_arrete desc limit 1", (u["institution_id"],))
    return {"dateArrete": f["date_arrete"].isoformat(), "montant": f["montant"]} if f else None


def enregistrer_fonds_propres(u, d) -> dict:
    """Registre CR-2 : arrêtés chaque mois par la direction. Le montant n'est pas saisi : il se calcule sur la balance à la date de l'arrêté,
    comme dans SN01 (Instr. BCC 002, art. 7 à 11), pour que les données des ratios prudentiels respectent la piste d'audit (Instr. BCC 008, art. 12 ;
    registre T272)"""
    from .normes import prudentiels
    exiger(u)
    try:
        da = date.fromisoformat((d or {}).get("dateArrete") or "")
    except ValueError:
        raise ErreurMetier("À remplir : Date de l'arrêté.")
    if da > jour(u):
        raise ErreurMetier("Date de l'arrêté : pas après la journée.")
    m = prudentiels(u, da)
    if m <= 0:
        raise ErreurMetier("Fonds propres prudentiels nuls ou négatifs à cette date : aucun crédit ne peut être accordé (Instr. BCC 002, art. 7 à 11).")
    executer("""insert into fonds_propres (institution_id, date_arrete, montant, saisi_par) values (%s, %s, %s, %s)
                on conflict (institution_id, date_arrete) do update set montant = excluded.montant, saisi_par = excluded.saisi_par, saisi_le = now()""",
             (u["institution_id"], da, m, u["id"]))
    return fonds_propres(u)


def apparentes(u) -> list[dict]:
    exiger(u)
    i = u["institution_id"]
    return [{"tiersId": t["id"], "numero": t["numero"], "client": titulaire(t["id"]), "lien": t["apparente"]}
            for t in lignes("select id, numero, apparente from tiers where institution_id = %s and apparente is not null order by numero", (i,))] + \
        [{"tiersId": t["id"], "numero": t["numero"], "client": titulaire(t["id"]), "lien": "commissaire",          # Instr. BCC 19, art. 23 (registre T366)
          "signature": t["commissaire_signature"].isoformat() if t["commissaire_signature"] else "", "effet": t["commissaire_effet"].isoformat()}
         for t in lignes("select id, numero, commissaire_signature, commissaire_effet from tiers where institution_id = %s and commissaire_effet is not null order by numero", (i,))]


def marquer_apparente(u, tid: int, d) -> list[dict]:
    """Registre CR-3 : case « Personne apparentée » et lien, tenus par le chef d'agence ou la conformité (Instr. BCC 002, art. 27)"""
    exiger(u)
    lien = (d or {}).get("lien")
    if lien is not None and lien not in APPARENTES:
        raise ErreurMetier("Lien : actionnaire ou fondateur, administrateur, dirigeant, personnel, famille, société liée, contrat, ou filiale ou participation "
                           "établissement de crédit.")
    if not une("select 1 from tiers where id = %s and institution_id = %s", (tid, u["institution_id"])):
        raise ErreurMetier("Client introuvable.")
    executer("update tiers set apparente = %s, apparente_par = %s, apparente_le = now() where id = %s", (lien, u["id"], tid))
    return apparentes(u)


def marquer_commissaire(u, tid: int, d) -> list[dict]:
    """Instr. BCC 19, art. 23 : le commissaire aux comptes client (son employeur, ses associés, les membres de l'équipe de mission compris), avec la date
    de signature du mandat et la prise d'effet prévue du contrat. Sans prise d'effet, le marquage est retiré (registre T366)."""
    exiger(u)
    d = d if isinstance(d, dict) else {}
    if not une("select 1 from tiers where id = %s and institution_id = %s", (tid, u["institution_id"])):
        raise ErreurMetier("Client introuvable.")
    effet = signature = None
    if d.get("effet") not in (None, ""):
        try:
            effet = date.fromisoformat(d["effet"])
        except (TypeError, ValueError):
            raise ErreurMetier("À remplir : Prise d'effet du contrat.")
        if d.get("signature") not in (None, ""):
            try:
                signature = date.fromisoformat(d["signature"])
            except (TypeError, ValueError):
                raise ErreurMetier("Date de signature du mandat : une date.")
    elif d.get("signature") not in (None, ""):
        raise ErreurMetier("À remplir : Prise d'effet du contrat.")
    executer("update tiers set commissaire_signature = %s, commissaire_effet = %s, commissaire_par = %s, commissaire_le = now() where id = %s",
             (signature, effet, u["id"], tid))
    return apparentes(u)


def controler_commissaire(u, tid: int, j: date) -> None:
    """Instr. BCC 19, art. 23 : ni nouveau crédit ni renouvellement au commissaire aux comptes client à partir de la signature du mandat, ni crédit
    dans les douze mois qui précèdent la prise d'effet prévue du contrat ; les dépôts restent libres (registre T366)"""
    t = une("select commissaire_signature, commissaire_effet from tiers where id = %s", (tid,))
    if not t or not t["commissaire_effet"]:
        return
    from .engagements import plus_mois
    debut = plus_mois(t["commissaire_effet"], -12)
    if t["commissaire_signature"] and t["commissaire_signature"] < debut:
        debut = t["commissaire_signature"]
    if j >= debut:
        raise ErreurMetier("Commissaire aux comptes de l'institution (ou son employeur, un associé, un membre de l'équipe de mission) : aucun nouveau crédit ni "
                           "renouvellement à partir de la signature du mandat ou de douze mois avant la prise d'effet du contrat (Instr. BCC 19, art. 23).")


def vue(x: dict) -> dict:
    p = une("select nom, devise from produit_credit where id = %s", (x["produit_id"],))
    nom = lambda uid: valeur("select nom from utilisateur where id = %s", (uid,)) or ""
    return {"id": x["id"], "numero": x["numero"], "tiersId": x["tiers_id"], "membre": valeur("select numero from tiers where id = %s", (x["tiers_id"],)),
            "client": titulaire(x["tiers_id"]), "produitId": x["produit_id"], "produit": p["nom"], "devise": (x["devise"] or p["devise"]).strip(),
            "cycle": valeur("select libelle from credit_cycle where id = %s", (x["cycle_id"],)) or "", "analyse": valeur("select numero from analyse_financiere where id = %s", (x["analyse_id"],)) or "",
            "nbHommes": x["nb_hommes"], "nbFemmes": x["nb_femmes"], "montantHommes": x["montant_hommes"], "montantFemmes": x["montant_femmes"],
            "nbGroupes": x["nb_groupes"], "montant": x["montant_demande"], "duree": x["duree_mois"], "montantApprouve": x["montant_approuve"],
            "province": valeur("select nom from localite where id = %s", (x["province_id"],)) or "", "ville": valeur("select nom from localite where id = %s", (x["ville_id"],)) or "", "commune": valeur("select nom from localite where id = %s", (x["commune_id"],)) or "" if x.get("commune_id") else "",
            "parts": json_lu(x["parts"]) or [], "statut": x["statut"], "date": x["cree_le"].date().isoformat(), "saisiPar": nom(x["saisi_par"]),
            "controlePar": nom(x["controle_par"]), "approuvePar": nom(x["approuve_par"]), "consultationCrLe": x["consultation_cr_le"].isoformat() if x["consultation_cr_le"] else "",
            "consultationCrRef": x["consultation_cr_ref"] or "", "accordConseilRef": x["accord_conseil_ref"] or "", "accordBccRef": x["accord_bcc_ref"] or "", "accordFaitiereRef": x["accord_faitiere_ref"] or "",
            "differe": x["differe_mois"], "objetId": x["objet_id"], "objet": valeur("select libelle from credit_objet where id = %s", (x["objet_id"],)) or "",
            "usagePrecis": x["usage_precis"] or "", "compteEpargneId": x["compte_epargne_id"], "compteSolidariteId": x["compte_solidarite_id"],
            "assureurId": x["assureur_id"], "ligneBudgetId": x["ligne_budget_id"], "refusNiveau": x["refus_niveau"] or "",
            "motif": x["decision_motif"] or x["verification_motif"] or "", "appel": x["appel_decision"] or "",
            "creditId": valeur("select id from credit where demande_id = %s", (x["id"],)), **consentement_de(x["id"])}


def consentement_de(did: int) -> dict:
    """Consentement lié à la demande (Instr. BCC 65, art. 18) : date, référence, et s'il vise aussi les bureaux d'information sur le crédit"""
    c = une("select date_debut, code, bic from consentement where demande_credit_id = %s order by bic desc, id desc limit 1", (did,))
    return {"consentementLe": c["date_debut"].isoformat() if c else "", "consentementRef": c["code"] if c else "", "consentementBic": bool(c and c["bic"])}


def lister(u, statut: str) -> list[dict]:
    exiger(u)
    if statut not in ("saisie", "controlee", "approuvee", "rejetee", "mise_en_place"):
        raise ErreurMetier("Statut inconnu.")
    from .cloison import clause
    ag, pa = clause(u, "(select t.agence_id from tiers t where t.id = demande_credit.tiers_id)")     # les demandes de ses membres (registre T213, T230)
    return [vue(x) for x in lignes(f"select * from demande_credit where institution_id = %s and statut = %s{ag} order by id", (u["institution_id"], statut, *pa))]


def effectifs(d) -> dict:
    return {"nbHommes": entier(d, "nbHommes", "Effectif hommes"), "nbFemmes": entier(d, "nbFemmes", "Effectif femmes"),
            "montantHommes": entier(d, "montantHommes", "Montant hommes"), "montantFemmes": entier(d, "montantFemmes", "Montant femmes"),
            "nbGroupes": entier(d, "nbGroupes", "Nombre de groupes solidaires")}


def consentement_lu(d, j: date) -> tuple[date, str, bool]:
    """Clause signée par le client : Centrale des risques (Instr. BCC 05, annexe I, art. 13), avec la date de signature et la référence de la pièce ;
    le consentement aux bureaux d'information sur le crédit, case à part (Instr. BCC 65, art. 16 et 17 : « consentement préalable et libre » ; choix
    du porteur q32) : le client qui le refuse peut avoir un crédit, qui n'est pas transmis aux bureaux. Demande de crédit, décision et engagement par signature."""
    try:
        le = date.fromisoformat((d or {}).get("consentementLe") or "")
    except (TypeError, ValueError):
        raise ErreurMetier("À remplir : Consentement à la Centrale des risques, signé le (Instr. BCC 05, art. 13).")
    ref = texte(d, "consentementRef")
    if not ref:
        raise ErreurMetier("À remplir : Consentement à la Centrale des risques, référence de la pièce signée (Instr. BCC 05, art. 13).")
    if le > j:
        raise ErreurMetier("Consentement à la Centrale des risques : la date de signature ne peut pas être après la journée.")
    return le, ref, (d or {}).get("consentementBic") is True


def demander(u, d) -> dict:
    """2.1 à 2.8 (p. 113) ; registre S86-1 à S86-6"""
    exiger(u)
    d = d or {}
    p = produit(u, d.get("produitId"))
    if not p["actif"]:
        raise ErreurMetier("Ce produit est désactivé (Produits > Crédits > Activation) : il n'est plus proposé aux nouvelles demandes.")
    tid = d.get("tiersId")
    t = une("select * from tiers where id = %s and institution_id = %s", (tid, u["institution_id"])) if isinstance(tid, int) and not isinstance(tid, bool) else None
    if not t:
        raise ErreurMetier("À remplir : Numéro client.")
    from .liste_rouge import controler as liste_rouge
    liste_rouge(u, t["id"])                                            # registre CR-9
    controler_commissaire(u, t["id"], jour(u))                         # Instr. BCC 19, art. 23 (registre T366)
    controler_retard(u, t["id"])                                       # registre CR-15
    if t["statut"] != "actif":
        raise ErreurMetier("Le client n'est pas actif (adhésion visée et payée).")
    if not {"physique": p["client_physique"], "groupe": p["client_groupe"], "morale": p["client_entreprise"]}.get(t["type"]):
        raise ErreurMetier("Ce produit n'est pas ouvert à ce type de client (Produits > Crédits, Type de client).")
    controler_assujetti(u, t["id"])                                    # registre T273
    # Plan d'allègement, point 6.3 : un « Montant demandé » ; une personne physique compte pour une, de son sexe (fiche client) ; pour un groupe ou une
    # personne morale, les effectifs et les montants des hommes et des femmes se saisissent et font le montant demandé ; plus de ressaisie en page 2
    md = d.get("montant")
    if md is not None and (not isinstance(md, int) or isinstance(md, bool) or md <= 0):
        raise ErreurMetier("À remplir : Montant demandé.")
    sexe = valeur("select sexe from tiers_personne where tiers_id = %s", (t["id"],)) if t["type"] == "physique" else None
    if md is not None and t["type"] == "physique":
        e = {"nbHommes": 1 if sexe == "M" else 0, "nbFemmes": 0 if sexe == "M" else 1, "montantHommes": md if sexe == "M" else 0,
             "montantFemmes": 0 if sexe == "M" else md, "nbGroupes": 0}
    else:
        e = effectifs(d)
        if md is not None and e["montantHommes"] + e["montantFemmes"] != md:
            raise ErreurMetier("Montants des hommes et des femmes : ils font le montant demandé.")
    if e["nbHommes"] + e["nbFemmes"] < 1:
        raise ErreurMetier("Effectif : au moins une personne.")
    if t["type"] == "physique" and (e["nbHommes"], e["nbFemmes"]) != ((1, 0) if sexe == "M" else (0, 1)):
        raise ErreurMetier("Personne physique : effectif d'une personne, de son sexe (fiche client).")
    montant = e["montantHommes"] + e["montantFemmes"]
    if (e["montantHommes"] and not e["nbHommes"]) or (e["montantFemmes"] and not e["nbFemmes"]):
        raise ErreurMetier("Un montant sans effectif.")
    duree = entier(d, "duree", "Durée (mois)", 1)
    if montant < p["montant_min"] * 100 or montant > p["montant_max"] * 100:
        raise ErreurMetier(f"Montant demandé : entre {int(p['montant_min']):,} et {int(p['montant_max']):,} {p['devise'].strip()} pour ce produit.".replace(",", " "))
    if duree < p["duree_min"] or duree > p["duree_max"]:
        raise ErreurMetier(f"Durée : entre {p['duree_min']} et {p['duree_max']} mois pour ce produit.")
    # Cycle calculé : le n-ième crédit du membre prend le n-ième cycle, le dernier au-delà (plan d'allègement, point 2.13)
    n = 1 + (valeur("select count(*) from credit where tiers_id = %s and statut in ('debloque', 'solde', 'passe_en_perte')", (t["id"],)) or 0)
    cycles = lignes("select id, libelle, montant_max from credit_cycle where institution_id = %s and actif order by code", (u["institution_id"],))
    cy = cycles[min(n, len(cycles)) - 1] if cycles else None
    cid = cy["id"] if cy else None
    if cy and cy["montant_max"] and round(montant * cours(p["devise"].strip())) > cy["montant_max"] * 100:
        raise ErreurMetier(f"Montant demandé : au plus {int(cy['montant_max']):,} CDF pour le cycle « {cy['libelle']} ».".replace(",", " "))   # T141
    pr = une("select id from localite where id = %s and niveau = 'province' and actif", (d.get("provinceId"),)) if isinstance(d.get("provinceId"), int) else None
    vi = une("select id from localite where id = %s and niveau = 'ville' and parent_id = %s and actif", (d.get("villeId"), pr["id"] if pr else None)) \
        if pr and isinstance(d.get("villeId"), int) else None
    if not pr or not vi:
        raise ErreurMetier("À remplir : Province (région), Ville ou territoire (préfecture).")
    co = None
    if d.get("communeId") not in (None, "", 0):
        co = une("select id from localite where id = %s and niveau = 'commune' and parent_id = %s and actif", (d.get("communeId"), vi["id"])) \
            if isinstance(d.get("communeId"), int) else None
        if not co:
            raise ErreurMetier("Commune, secteur ou chefferie : il n'est pas dans la ville ou le territoire choisi.")
    aid = d.get("analyseId")
    if aid is not None and not une("select 1 from analyse_financiere where id = %s and tiers_id = %s and produit_id = %s", (aid, t["id"], p["id"])):
        raise ErreurMetier("Cette analyse financière n'est pas celle de ce client et de ce produit.")
    parts = []
    if t["type"] == "groupe":                                         # registre CR-8 : un crédit au nom du groupe, la part de chaque membre notée
        rs = lignes("select id, nom, prenom from representant where tiers_id = %s and role = 'membre' and retire_le is null order by id", (t["id"],))
        membres = [r["nom"] + (" " + r["prenom"] if r["prenom"] else "") for r in rs]
        brut = d.get("parts") or []
        if not isinstance(brut, list) or len(brut) != len(membres):
            raise ErreurMetier("Groupe : la part de chaque membre de la fiche du groupe.")
        # le membre garde son id : client bénéficiaire du crédit, déclaré au bureau d'information sur le crédit (Instr. BCC 65, art. 3 et 5 ; registre T387)
        parts = [{"membre": m, "montant": entier(x, "montant", f"Part de {m}", 0), "representantId": r["id"]} for m, x, r in zip(membres, brut, rs)]
        if sum(x["montant"] for x in parts) != montant:
            raise ErreurMetier("Groupe : la somme des parts des membres doit égaler le montant demandé.")
    # Consentement écrit de l'emprunteur, recueilli par une clause de la demande de crédit (Instr. BCC 05, art. 13 ; plan d'allègement, point 3.14) ;
    # aux bureaux d'information sur le crédit s'il le donne, pour chaque demande (Instr. BCC 65, art. 16 à 18 ; q32)
    cons_le, cons_ref, cons_bic = consentement_lu(d, jour(u))
    ic = infos_credit(u, d, t, p, montant, duree)
    verrou_numero("demande_credit", u["institution_id"])
    n = int(valeur("select count(*) from demande_credit where institution_id = %s", (u["institution_id"],))) + 1
    did = valeur("""insert into demande_credit (institution_id, agence_id, tiers_id, produit_id, montant_demande, duree_mois, nb_hommes, nb_femmes, montant_hommes,
                    montant_femmes, nb_groupes, statut, numero, analyse_id, cycle_id, province_id, ville_id, devise, parts, saisi_par, commune_id, agent_id,
                    differe_mois, objet_id, usage_precis, compte_epargne_id, compte_solidarite_id, assureur_id, ligne_budget_id)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'saisie', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id""",
                 (u["institution_id"], u["agence_id"], t["id"], p["id"], montant, duree, e["nbHommes"], e["nbFemmes"], e["montantHommes"], e["montantFemmes"],
                  e["nbGroupes"], f"DC{n:06d}", aid, cid, pr["id"], vi["id"], p["devise"], Jsonb(parts), u["id"], co["id"] if co else None, u["id"],
                  ic["differe"], ic["objet"], ic["usage"], ic["epargne"], ic["solidarite"], ic["assureur"], ic["ligne"]))
    executer("""insert into consentement (tiers_id, code, date_debut, date_fin, commentaire, saisi_par, bic, demande_credit_id)
                values (%s, %s, %s, null, %s, %s, %s, %s)""", (t["id"], cons_ref, cons_le.isoformat(), f"Demande de crédit DC{n:06d}", u["id"], cons_bic, did))
    return vue(une("select * from demande_credit where id = %s", (did,)))


def demande(u, did, statut: str) -> dict:
    x = une("select * from demande_credit where id = %s and institution_id = %s for update", (did, u["institution_id"])) if isinstance(did, int) else None
    if not x:
        raise ErreurMetier("Demande introuvable.")
    if x["statut"] != statut:
        raise ErreurMetier({"saisie": "Cette demande n'est plus à vérifier.", "controlee": "Cette demande n'est plus à décider."}[statut])
    return x


def avis_de(d) -> tuple[str, str]:
    avis = (d or {}).get("avis")
    if avis not in ("accepte", "refuse"):
        raise ErreurMetier("À remplir : Avis.")
    motif = texte(d, "motif")
    if avis == "refuse" and not motif:
        raise ErreurMetier("À remplir : motif du refus.")
    return avis, motif


def controler(u, did: int, d) -> dict:
    """Vérification (plan d'allègement, point 6.1) : le contrôle (2.9 à 2.12) et le visa du responsable crédit réunis. Le responsable relit le dossier,
    ressaisit le seul montant sans le voir, note la consultation de la Centrale des risques (Instr. BCC 05, annexe I, art. 4 et 13) et donne son avis.
    Un autre utilisateur que celui qui a saisi (Instr. BCC 008, art. 66 ; registre S87-1 à S87-3, S90-2)."""
    exiger(u)
    x = demande(u, did, "saisie")
    if x["saisi_par"] == u["id"]:
        raise ErreurMetier("Quatre yeux : la vérification est faite par un autre utilisateur que celui qui a saisi la demande.")
    from .separation_credit import separer
    separer(u, "verification", x["id"])
    avis, motif = avis_de(d)
    if avis == "accepte":
        if entier(d, "montant", "Montant") != x["montant_demande"]:
            raise ErreurMetier("Le montant ressaisi ne correspond pas à la demande.")
        try:
            cr = date.fromisoformat((d or {}).get("consultationCrLe") or "")
        except ValueError:
            raise ErreurMetier("À remplir : Date de consultation de la Centrale des risques (Instr. BCC 05, annexe I, art. 4).")
        ref = texte(d, "consultationCrRef")
        if cr > jour(u) or not ref:
            raise ErreurMetier("Consultation de la Centrale des risques : date (pas après la journée) et référence du rapport (Instr. BCC 05, annexe I, art. 4 et 13).")
        executer("""update demande_credit set statut = 'controlee', controle_par = %s, controle_le = now(), consultation_cr_le = %s, consultation_cr_ref = %s
                    where id = %s""", (u["id"], cr, ref, x["id"]))
    else:
        executer("""update demande_credit set statut = 'rejetee', controle_par = %s, controle_le = now(), verification_motif = %s, refus_niveau = 'responsable_credit'
                    where id = %s""", (u["id"], motif, x["id"]))
    return vue(une("select * from demande_credit where id = %s", (x["id"],)))


def encours(u, tiers_ids: list[int] | None = None, hors_affectees: bool = False) -> int:
    """En CDF, au cours du jour (PCCI § 7.1) : crédits en cours (capital prêté moins capital remboursé), demandes approuvées pas encore mises en place
    et engagements par signature en cours (S100) ; tous les clients si None (registre S88-4).
    hors_affectees : pour une COOPEC, sans les crédits sur ressources affectées des bailleurs, qui ne sortent que du 5° et du 6° de l'art. 59
    (loi 002/2002, art. 60, al. 2 ; registre T377)"""
    filtre = "" if tiers_ids is None else " and c.tiers_id = any(%s)"
    args = (u["institution_id"],) + (() if tiers_ids is None else (tiers_ids,))
    j = jour(u)
    total = 0
    for r in lignes(f"""select c.devise, sum(c.montant) - coalesce(sum((select sum((r.repartition->>'capital')::bigint) from remboursement r where r.credit_id = c.id)), 0) as m
                        from credit c where c.institution_id = %s and c.statut in ('mis_en_place', 'vise', 'debloque'){filtre}
                        and not (%s and c.ligne_budget_id is not null) group by c.devise""", args + (hors_affectees and est_coopec(u),)):
        total += round(int(r["m"]) * cours(r["devise"], j))
    for r in lignes(f"""select c.devise, sum(c.montant_approuve) as m from demande_credit c where c.institution_id = %s and c.statut = 'approuvee'{filtre}
                        group by c.devise""", args):
        total += round(int(r["m"]) * cours(r["devise"], j))
    for r in lignes(f"""select c.devise, sum(c.montant - c.utilise) as m from engagement_signature c where c.institution_id = %s and c.date_fin >= %s
                        and c.cloture_le is null{filtre}
                        group by c.devise""", (u["institution_id"], j) + args[1:]):   # engagements par signature en cours (Instr. BCC 002, art. 23 ; CR-22)
        total += round(int(r["m"]) * cours(r["devise"], j))
    return total



def controler_retard(u, tid: int):
    """CR-15 : pas de nouveau crédit à un client qui a un crédit en retard, pour qu'aucun crédit ne serve à rembourser un crédit en retard
    (Instr. BCC 003, art. 5, al. 3). Le retard se lit au jour de la journée, comme au remboursement (S76). Son compte courant douteux compte comme un
    crédit en retard (art. 7, al. 2)."""
    from .remboursements import etat
    j = jour(u)
    for c in lignes("select * from credit where tiers_id = %s and statut = 'debloque' and debloque_le <= %s", (tid, j)):
        n = etat(c, j)["joursRetard"]
        if n > 0:
            raise ErreurMetier(f"Le crédit {c['numero']} de ce client est en retard de {n} jour{'s' if n > 1 else ''} : aucun nouveau crédit ne peut servir "
                               "à rembourser un crédit en retard (Instr. BCC 003, art. 5, al. 3).")
    from .decouverts import tiers_douteux                             # le compte courant douteux est un crédit douteux (art. 7, al. 2)
    numero, vire = tiers_douteux(u, j, tid).get(tid, ("", False))
    if numero and vire:
        raise ErreurMetier(f"La créance du compte courant {numero} de ce client, virée en créances douteuses (Instr. BCC 003, art. 7, al. 2), n'est pas "
                           "recouvrée : aucun nouveau crédit ne peut servir à rembourser un crédit en retard (Instr. BCC 003, art. 5, al. 3).")
    if numero:
        raise ErreurMetier(f"Le compte courant {numero} de ce client est un crédit douteux (débiteur sans versement depuis plus de 30 jours, Instr. BCC 003, "
                           "art. 7, al. 2) : aucun nouveau crédit ne peut servir à rembourser un crédit en retard (Instr. BCC 003, art. 5, al. 3).")


def groupe_signature(u, tid: int) -> list[int]:
    """B16 : « une seule signature » : la personne et les structures sur lesquelles elle détient un pouvoir de contrôle (Instr. BCC 002, art. 28, al. 3).
    Le lien lu est celui du bénéficiaire effectif (loi 22/068, art. 34 bis), dans les deux sens, de proche en proche."""
    liens = lignes("""select l.tiers_id, l.autre_id from lien_tiers l join tiers t on t.id = l.tiers_id
                      where t.institution_id = %s and l.role = 'beneficiaire_effectif'""", (u["institution_id"],))
    groupe, file = {tid}, [tid]
    while file:
        x = file.pop()
        for l in liens:
            for a, b in ((l["tiers_id"], l["autre_id"]), (l["autre_id"], l["tiers_id"])):
                if a == x and b not in groupe:
                    groupe.add(b)
                    file.append(b)
    return sorted(groupe)


def controler_assujetti(u, tid: int):
    """Une faîtière ne consent du crédit qu'à ses assujettis, une COOPEC ou une COOCEC affiliée (Instr. BCC 0011, art. 1er, 1° et art. 18) : la forme
    juridique de la fiche de la personne morale le dit (registres T273, T368). Commun à la demande (S86) et à l'engagement par signature (S100)."""
    from .management.commands.graine import FORMES_ASSUJETTIES
    from .services import profil_institution
    if profil_institution(u) != "faitiere":
        return
    forme = valeur("select m.forme from tiers t join tiers_morale m on m.tiers_id = t.id where t.id = %s and t.type = 'morale'", (tid,))
    if (forme or "").strip() not in FORMES_ASSUJETTIES:
        raise ErreurMetier("Une faîtière ne consent du crédit qu'à ses assujettis, une COOPEC ou une COOCEC affiliée (Instr. BCC 0011, art. 1er, 1° et art. 18).")


def controler_plafonds(u, tid: int, m_cdf: int, apparente, bcc: str | None, faitiere_ref: str | None = None):
    """Plafonds par client et des apparentés, crédits et engagements par signature confondus (CR-14 ; Instr. BCC 002, art. 23, 25 à 29 ;
    loi 002/2002, art. 59 et 60 ; loi 22/069, art. 48, al. 2). Commun à l'approbation (S88) et à l'engagement par signature (S100)."""
    fp = fonds_propres(u)
    if not fp:
        raise ErreurMetier("Fonds propres prudentiels non arrêtés : la direction les arrête d'abord dans Normes prudentielles (registre CR-2 ; Instr. BCC 002).")
    groupe = groupe_signature(u, tid)                              # B16 : le client et les structures qu'il contrôle, ou qui le contrôlent
    risque = encours(u, groupe) + m_cdf
    coopec = est_coopec(u)
    depasse = []
    if coopec:
        if risque * 10 > fp["montant"]:                            # les ressources affectées comptent (loi 002/2002, art. 60, al. 2 : seulement le 5° et le 6°)
            depasse.append("10 % des fonds propres prudentiels (Instr. BCC 002, art. 29)")
        if (encours(u, groupe, hors_affectees=True) + m_cdf) * 10 > depots_membres(u):
            depasse.append("10 % des dépôts des membres (loi 002/2002, art. 59, 6°)")
    elif risque * 20 > fp["montant"]:
        depasse.append("5 % des fonds propres prudentiels (Instr. BCC 002, art. 28)")
    if depasse:                                                    # B17 : dépassement noté, qu'il soit refusé ou couvert par la BCC (Instr. BCC 008, art. 43 et 49)
        from .incidents import noter
        numero = valeur("select numero from tiers where id = %s", (tid,))
        noter(u, f"Plafond par emprunteur dépassé, client {numero} : " + " ; ".join(depasse) + (f". Référence BCC : {bcc}" if bcc else ""), risque, "CDF")
    if depasse and not bcc:
        raise ErreurMetier("Plafond par emprunteur dépassé : " + " ; ".join(depasse) + ". Il faut l'accord préalable ou la dérogation de la BCC, référence à noter.")
    # Registre T273 : la faîtière autorise les crédits au-delà du plafond et aux personnes apparentées de ses assujettis (Instr. BCC 0011, art. 8)
    faitiere = valeur("select faitiere_affiliation from institution where id = %s", (u["institution_id"],)) if coopec else None
    if faitiere_ref is not None and faitiere and (depasse or apparente) and not faitiere_ref:
        raise ErreurMetier(f"{'Personne apparentée' if apparente else 'Plafond par emprunteur dépassé'} : référence de l'autorisation de la faîtière ({faitiere}) "
                           "(Instr. BCC 0011, art. 8).")
    # Société de microfinance, entreprise de microcrédit : le plafond de 20 % ne vise pas les filiales et participations qui sont des établissements
    # de crédit (Instr. BCC 51, art. 2 et 13, al. 2) ; elles ne comptent pas dans le total des apparentés
    hors = [] if coopec else ["filiale_ec"]
    if apparente and apparente not in hors:
        ids = [r["id"] for r in lignes("select id from tiers where institution_id = %s and apparente is not null and apparente <> all(%s::text[])", (u["institution_id"], hors))]
        tot = encours(u, ids) + m_cdf                              # ressources affectées comprises (Instr. BCC 002, art. 25 ; loi 002/2002, art. 59, 4°, et art. 60, al. 2)
        fonds, depots = tot * 5 > fp["montant"], coopec and tot * 5 > depots_membres(u)
        if fonds or depots:                                        # dépassement noté, qu'il soit refusé ou couvert par la BCC (Instr. BCC 008, art. 43 et 49)
            from .incidents import noter
            regles = ["20 % des fonds propres prudentiels (Instr. BCC 002, art. 25)"] if fonds else []
            regles += ["20 % des dépôts des membres (loi 002/2002, art. 59, 4°)"] if depots else []
            noter(u, f"Plafond des personnes apparentées dépassé, client {valeur('select numero from tiers where id = %s', (tid,))} : " + " ; ".join(regles)
                  + (f". Référence BCC : {bcc}" if bcc else ""), tot, "CDF")
        if fonds:                                                  # sans dérogation (Instr. BCC 002, art. 25 ; loi 22/069, art. 48, al. 2 ; T320)
            raise ErreurMetier("Crédits aux personnes apparentées au-delà de 20 % des fonds propres prudentiels (Instr. BCC 002, art. 25 ; Instr. BCC 51).")
        if depots and not bcc:
            raise ErreurMetier("Crédits aux dirigeants au-delà de 20 % des dépôts des membres (loi 002/2002, art. 59, 4°) : dérogation de la BCC à noter.")

def depots_membres(u) -> int:
    """Ensemble des dépôts des membres (comptes 33 à 36 et 373 : loi 002/2002, art. 59 ; Instr. BCC 002, art. 24) : soldes créditeurs des comptes de dépôt, en CDF"""
    return int(valeur("""select coalesce(sum(case l.sens when 'C' then l.montant_cdf else -l.montant_cdf end), 0) from ligne_ecriture l join ecriture e on e.id = l.ecriture_id
                         where e.institution_id = %s and l.contrat_ref like 'depot:%%'""", (u["institution_id"],)))


def texte(d, k) -> str:
    v = (d or {}).get(k)
    return v.strip() if isinstance(v, str) else ""


def membres_commission(u, d) -> tuple[list[dict], str | None]:
    """Comité d'une COOPEC : la commission de crédit, trois membres, unanimité (loi 002/2002, art. 41 à 43 ; Instr. BCC 007, art. 32 ; registre CR-4)"""
    if not est_coopec(u):
        return [], None
    brut = (d or {}).get("membres")
    if not isinstance(brut, list) or len(brut) != 3:
        raise ErreurMetier("Commission de crédit : les trois membres et l'avis de chacun (loi 002/2002, art. 41).")
    membres = []
    for m in brut:
        nom = m.get("nom", "").strip() if isinstance(m, dict) and isinstance(m.get("nom"), str) else ""
        if not nom or (m or {}).get("avis") not in ("accepte", "refuse"):
            raise ErreurMetier("Commission de crédit : le nom et l'avis de chacun des trois membres.")
        membres.append({"nom": nom, "avis": m["avis"]})
    return membres, "accepte" if all(m["avis"] == "accepte" for m in membres) else "refuse"


def approuver(u, did: int, d) -> dict:
    """Décision (plan d'allègement, point 6.1) : l'approbation (2.13 à 2.15) et le visa du comité réunis ; le crédit naît à la décision.
    Registre S88-1 à S88-6, S90-2 à S90-5, CR-3, CR-4, CR-14, CR-25."""
    exiger(u)
    x = demande(u, did, "controlee")
    if u["id"] == x["saisi_par"]:
        raise ErreurMetier("Quatre yeux : la décision est prise par un autre utilisateur que celui qui a saisi la demande.")
    from .separation_credit import separer
    separer(u, "autorisation", x["id"])
    membres, unanimite = membres_commission(u, d)
    if unanimite:
        d = {**(d or {}), "avis": unanimite, "motif": texte(d, "motif") or ("Commission de crédit : refus d'un membre" if unanimite == "refuse" else "")}
    avis, motif = avis_de(d)
    pv = texte(d, "referencePv") or None
    if avis == "refuse":
        executer("""update demande_credit set statut = 'rejetee', approuve_par = %s, approuve_le = %s, decision_membres = %s, decision_pv = %s, decision_motif = %s,
                    refus_niveau = 'comite' where id = %s""", (u["id"], jour(u), Jsonb(membres), pv, motif, x["id"]))
        return vue(une("select * from demande_credit where id = %s", (x["id"],)))
    m = entier(d, "montantApprouve", "Montant approuvé", 1)
    p = produit(u, x["produit_id"])
    if m > x["montant_demande"]:
        raise ErreurMetier("Montant approuvé : pas plus que le montant demandé.")
    if m < p["montant_min"] * 100:
        raise ErreurMetier("Montant approuvé : pas moins que le minimum du produit.")
    j = jour(u)
    from .gel import gel_actif
    if gel_actif(x["tiers_id"]):                                       # registre CR-25
        raise ErreurMetier("Avoirs gelés : aucun crédit à ce client (loi 22/068, art. 158 bis ; E10).")
    from .liste_rouge import controler as liste_rouge
    liste_rouge(u, x["tiers_id"])                                      # registre CR-9
    controler_retard(u, x["tiers_id"])                                 # registre CR-15
    # Le consentement de cette demande à la Centrale des risques (Instr. BCC 05, art. 13 ; Instr. BCC 65, art. 18) ; celui aux bureaux d'information sur le
    # crédit reste libre (q32) ; une demande saisie sans clause la reçoit ici
    if not une("select 1 from consentement where demande_credit_id = %s", (x["id"],)):
        if not (d or {}).get("consentementLe") and not texte(d, "consentementRef"):
            raise ErreurMetier("Pas de consentement écrit à la Centrale des risques pour cette demande (Instr. BCC 05, art. 13 ; Instr. BCC 65, art. 18).")
        cons_le, cons_ref, cons_bic = consentement_lu(d, j)
        executer("""insert into consentement (tiers_id, code, date_debut, date_fin, commentaire, saisi_par, bic, demande_credit_id)
                    values (%s, %s, %s, null, %s, %s, %s, %s)""", (x["tiers_id"], cons_ref, cons_le.isoformat(), f"Demande de crédit {x['numero']}", u["id"], cons_bic, x["id"]))
    t = une("select type, apparente from tiers where id = %s", (x["tiers_id"],))
    conseil, bcc, fref = texte(d, "accordConseilRef"), texte(d, "accordBccRef"), texte(d, "accordFaitiereRef")
    if t["apparente"] and not conseil:
        raise ErreurMetier("Personne apparentée : référence de l'accord préalable du Conseil d'administration (Instr. BCC 51 ; registre CR-3).")
    controler_commissaire(u, x["tiers_id"], j)                         # Instr. BCC 19, art. 23 (registre T366)
    controler_plafonds(u, x["tiers_id"], round(m * cours(x["devise"], j)), t["apparente"], bcc, fref)
    executer("""update demande_credit set statut = 'approuvee', montant_approuve = %s, approuve_par = %s, approuve_le = %s, accord_conseil_ref = %s,
                accord_bcc_ref = %s, accord_faitiere_ref = %s, decision_membres = %s, decision_pv = %s where id = %s""",
             (m, u["id"], jour(u), conseil or None, bcc or None, fref or None, Jsonb(membres), pv, x["id"]))
    return vue(une("select * from demande_credit where id = %s", (creer_credit(u, x["id"]),)))


def creer_credit(u, did: int) -> int:
    """Le crédit naît à la décision ; les deux premiers visas sont ceux de la vérification et de la décision (plan d'allègement, point 6.1)"""
    from .mise_en_place import creer_depuis_demande
    x = une("select * from demande_credit where id = %s", (did,))
    cid = creer_depuis_demande(u, x)
    executer("insert into visa_credit (credit_id, niveau, avis, par, le) values (%s, 'responsable_credit', 'accepte', %s, %s)", (cid, x["controle_par"], x["controle_le"]))
    executer("insert into visa_credit (credit_id, niveau, avis, par, reference_pv, membres) values (%s, 'comite', 'accepte', %s, %s, %s)",
             (cid, x["approuve_par"], x["decision_pv"], Jsonb(json_lu(x["decision_membres"]) or [])))
    return did


def appel_possible(x: dict) -> bool:
    """Une décision de la Commission de crédit pas encore portée en appel : un refus, ou un montant approuvé inférieur au montant demandé dont le crédit
    attend encore ses visas (loi 002/2002, art. 43 ; Instr. BCC 007, art. 18 ; registres T107, T370)"""
    if x["appel_decision"]:
        return False
    if x["statut"] == "rejetee":
        return x["refus_niveau"] == "comite"
    return x["statut"] == "mise_en_place" and x["montant_approuve"] is not None and x["montant_approuve"] < x["montant_demande"] \
        and valeur("select statut from credit where demande_id = %s", (x["id"],)) == "mis_en_place"


def appel(u, did: int, d) -> dict:
    """B29 : appel d'une décision de la Commission de crédit devant le Conseil d'administration, dans une COOPEC (Instr. BCC 007, art. 18 ; loi 002/2002,
    art. 43 : « contre une décision de la Commission de Crédit »). Refus accordé : la décision devient favorable et le crédit naît ; confirmé : le refus
    reste (registre T107). Montant inférieur au montant demandé, crédit pas encore visé : accordé, le montant monte et le crédit se recalcule ; confirmé,
    rien ne change (registre T370)."""
    exiger(u)
    d = d if isinstance(d, dict) else {}
    if not est_coopec(u):
        raise ErreurMetier("L'appel devant le Conseil d'administration est propre aux coopératives (Instr. BCC 007, art. 18).")
    x = une("select * from demande_credit where id = %s and institution_id = %s for update", (did, u["institution_id"]))
    if not x or not appel_possible(x):
        raise ErreurMetier("Seule une décision de la Commission de crédit (refus, ou montant inférieur au montant demandé), pas encore portée en appel, "
                           "se porte devant le Conseil d'administration.")
    if d.get("decision") not in ("accorde", "confirme"):
        raise ErreurMetier("À remplir : Décision du Conseil d'administration.")
    ref = texte(d, "reference")
    if not ref:
        raise ErreurMetier("À remplir : Référence de la décision du Conseil d'administration.")
    executer("update demande_credit set appel_decision = %s, appel_reference = %s, appel_le = %s, appel_par = %s where id = %s",
             (d["decision"], ref, jour(u), u["id"], did))
    if d["decision"] == "accorde" and x["statut"] == "mise_en_place":     # montant réduit par la Commission (registre T370)
        m = entier(d, "montantApprouve", "Montant approuvé", 1)
        if m <= x["montant_approuve"] or m > x["montant_demande"]:
            raise ErreurMetier("Montant approuvé : plus que le montant approuvé par la Commission de crédit, au plus le montant demandé.")
        j = jour(u)
        controler_commissaire(u, x["tiers_id"], j)                     # Instr. BCC 19, art. 23 (registre T366)
        # le crédit déjà né compte dans l'encours : seule la hausse s'ajoute, avec les références gardées sur la demande (Instr. BCC 002 ; Instr. BCC 0011, art. 8)
        controler_plafonds(u, x["tiers_id"], round((m - x["montant_approuve"]) * cours(x["devise"], j)), valeur("select apparente from tiers where id = %s", (x["tiers_id"],)),
                           x["accord_bcc_ref"], x["accord_faitiere_ref"] or "")
        executer("update demande_credit set montant_approuve = %s where id = %s", (m, did))
        from .mise_en_place import recalculer
        recalculer(u, did)
    elif d["decision"] == "accorde":
        m = entier(d, "montantApprouve", "Montant approuvé", 1) if d.get("montantApprouve") not in (None, "") else x["montant_demande"]
        if m > x["montant_demande"]:
            raise ErreurMetier("Montant approuvé : pas plus que le montant demandé.")
        controler_commissaire(u, x["tiers_id"], jour(u))               # Instr. BCC 19, art. 23 (registre T366)
        executer("update demande_credit set statut = 'approuvee', montant_approuve = %s where id = %s", (m, did))
        creer_credit(u, did)
    return vue(une("select * from demande_credit where id = %s", (did,)))


def infos_credit(u, d, t, p, montant: int, duree: int) -> dict:
    """Ce que la mise en place demandait (2.16 à 2.23) se saisit à la demande (plan d'allègement, point 6.1) : différé, objet et son usage, comptes de
    l'épargne obligatoire et du fonds de solidarité, assureur, ligne de financement ; mêmes contrôles que S89 (registre S89-1 à S89-9, CR-6)."""
    from .simulation_credit import charge, simuler
    from .mise_en_place import comptes_client, entier_ou_rien
    differe = (d or {}).get("differe") or 0
    s = simuler(u, {"produitId": p["id"], "montant": montant, "duree": duree, "differe": differe, "dateDeblocage": jour(u).isoformat()})
    ids = {c["id"] for c in comptes_client(u, t["id"], p["devise"].strip())}
    ce, cs = entier_ou_rien(d, "compteEpargneId"), entier_ou_rien(d, "compteSolidariteId")
    if s["epargneObligatoire"] and ce not in ids:
        raise ErreurMetier("À remplir : compte d'épargne obligatoire du client, dans la devise du crédit.")
    fonds = charge(p["solidarite_nature"], p["solidarite_valeur"], montant)
    if fonds and p["solidarite_destination"] == "membre" and cs not in ids:     # registre T143 : mis en commun, pas de compte du membre
        raise ErreurMetier("À remplir : compte du fonds de solidarité du client, dans la devise du crédit.")
    assureur = entier_ou_rien(d, "assureurId")
    if p["type_assurance_id"]:
        if not une("select 1 from credit_assureur where id = %s and institution_id = %s and type_assurance_id = %s", (assureur, u["institution_id"], p["type_assurance_id"])):
            raise ErreurMetier("À remplir : Assureur (de l'assurance du produit).")
    else:
        assureur = None
    objet = entier_ou_rien(d, "objetId")
    o = une("select souscription_parts from credit_objet where id = %s and institution_id = %s and actif", (objet, u["institution_id"]))
    if not o:
        raise ErreurMetier("À remplir : Objet de crédit.")
    if o["souscription_parts"]:   # A6
        raise ErreurMetier("Objet interdit : pas de crédit pour souscrire ou acquérir des parts ou des actions de l'institution (loi 22/069, titre II, chap. II, section 4).")
    ligne = entier_ou_rien(d, "ligneBudgetId")
    if ligne and not une("select 1 from budget_ligne where id = %s and institution_id = %s and actif", (ligne, u["institution_id"])):
        raise ErreurMetier("Ligne de financement inconnue.")
    return {"differe": s["differe"], "objet": objet, "usage": str((d or {}).get("usagePrecis") or "").strip()[:200] or None,
            "epargne": ce if s["epargneObligatoire"] else None, "solidarite": cs if fonds else None, "assureur": assureur, "ligne": ligne}
