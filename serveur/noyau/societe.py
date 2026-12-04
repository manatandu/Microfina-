"""S32 : Paramétrage > Info société (manuel Microfina++, p. 42). « renseigner successivement sans omettre les champs obligatoires avec la
possibilité d'intégrer le logo de l'institution ». Pages Information Societe, Agence, Zone (la zone est celle de S21). Mêmes règles que
web/src/donnees/api.ts (societe)."""
import re

from .bd import ErreurMetier, executer, lignes, une, valeur
from .services import compte_institution, est_coopec, exiger, localites
from .fuseau import FUSEAUX

PROFILS = {"coopec": "COOPEC", "societe_microfinance": "Société de microfinance", "entreprise_microcredit": "Entreprise de micro-crédit",
           "faitiere": "Structure faîtière"}       # loi 002/2002 (COOPEC, faîtières) ; loi 11/020, art. 11 (IMF)
CHAMPS = {"code": "sigle", "denomination": "nom", "typeBase": "profil", "description": "description", "directeur": "directeur",
          "agrement": "numero_agrement", "codeEtablissement": "code_etablissement", "plaintesContact": "plaintes_contact", "journeeMax": "journee_max", "compteHorsBilan1": "compte_hors_bilan_1", "compteHorsBilan2": "compte_hors_bilan_2",
          "ifu": "ifu", "nrc": "nrc", "pays": "pays", "province": "province", "ville": "ville", "commune": "commune", "quartier": "quartier", "rue": "rue",
          "numeroRue": "numero_rue", "email": "email", "bp": "bp",
          "telephoneFixe": "telephone_fixe", "adresse": "adresse", "logo": "logo",
          "faitiereAffiliation": "faitiere_affiliation",      # B30 : faîtière d'affiliation d'une COOPEC (Instr. BCC 0011, art. 29)
          "delegationAdmission": "delegation_admission",     # écart E05 : référence de la décision du Conseil qui délègue l'admission (loi 002/2002, art. 22)
          "membresAuxiliaires": "membres_auxiliaires",
          # Police d'assurance de la trésorerie (Instr. BCC 002 : caisse pondérée à 0 %), lue par les normes prudentielles (registre SN01-4)
          "assuranceAssureur": "assurance_tresorerie_assureur", "assurancePolice": "assurance_tresorerie_police", "assuranceEcheance": "assurance_tresorerie_echeance"}       # écart E20 : article des statuts qui prévoit des membres auxiliaires (loi 002/2002, art. 23)     # écart E05 : référence de la décision du Conseil qui délègue l'admission (loi 002/2002, art. 22)
ADRESSE = {"pays": "pays", "province": "province", "ville": "ville", "commune": "commune", "quartier": "quartier", "rue": "rue", "numeroRue": "numero_rue"}
LOGO_MAX = 300_000      # caractères de l'image encodée (registre S32-4)


def regles_securite() -> dict:
    """Cadre « Info sécurité » (capture p. 42, titre seul) : les règles en vigueur, en lecture (registre S32-6 ; Instr. BCC 008, art. 16)"""
    from .securite import ESSAIS_PAR_LOGIN, FENETRE_MINUTES
    return {"motDePasseMin": 8, "essais": ESSAIS_PAR_LOGIN, "fenetreMinutes": FENETRE_MINUTES,
            "inactiviteMinutes": valeur("select inactivite_minutes from institution order by id limit 1") or 15}   # registre T211


def lire(u) -> dict:
    exiger(u)
    i = u["institution_id"]
    r = une(f"select {', '.join(f'{c} as \"{k}\"' for k, c in CHAMPS.items())} from institution where id = %s", (i,))
    r["code"] = r["code"] or ""
    r["codeEtablissement"] = r["codeEtablissement"] or ""
    from .services import valeur_part_ou_rien                       # part sociale : valeur des statuts et date d'effet (plan 2.18 ; registre T134)
    r["valeurPart"] = valeur_part_ou_rien(i)
    r["partEffet"] = valeur("select coalesce(part_effet::text, '') from institution where id = %s", (i,))
    r["autorisationModifReference"], r["autorisationModifLe"] = (lambda x: (x["autorisation_modif_reference"] or "", x["autorisation_modif_le"].isoformat() if x["autorisation_modif_le"] else ""))(
        une("select autorisation_modif_reference, autorisation_modif_le from institution where id = %s", (i,)))
    r["enDissolution"] = bool(valeur("select en_dissolution from institution where id = %s", (i,)))    # Instr. BCC 41, art. 61, al. 2 (registre T376)
    x = une("select seuil_immo_conseil, fusion_controle_reference, fusion_controle_le from institution where id = %s", (i,))
    r["seuilImmoConseil"] = x["seuil_immo_conseil"]                     # Instr. BCC 007, art. 17 (choix q23)
    r["fusionControleReference"] = x["fusion_controle_reference"] or ""   # Instr. BCC 008, art. 22 ; Instr. BCC 41, art. 38 (choix q24)
    r["fusionControleLe"] = x["fusion_controle_le"].isoformat() if x["fusion_controle_le"] else ""
    from .adresse import arbre
    return {"institution": r, "types": [{"code": k, "libelle": v} for k, v in PROFILS.items()], "localites": localites(), "arbreLieux": arbre(),
            "agences": lignes(f"""select id, code, code_rib as "codeRib", nom, coalesce(autorisation_bcc_reference, '') as "autorisationReference",
                                     coalesce(autorisation_bcc_le::text, '') as "autorisationLe", fuseau, siege, {', '.join(f'{c} as "{k}"' for k, c in ADRESSE.items())}
                                  from agence where institution_id = %s and not supprime order by code""", (i,)),
            "securite": regles_securite(), "fuseaux": [{"code": k, "libelle": v} for k, v in FUSEAUX.items()]}


def enregistrer(u, d) -> dict:
    """Enregistrer la page Information Société (registre S32-1 à S32-4)"""
    exiger(u, "chef_agence")                  # profil habilité : registre T07, en attendant S03 à S06
    d = d if isinstance(d, dict) else {}
    i = u["institution_id"]
    t = lambda k: d.get(k).strip() if isinstance(d.get(k), str) else ""
    v = {k: t(k) for k in CHAMPS if k not in ("journeeMax", "logo")}
    jm = d.get("journeeMax")
    champs = [("Code Institution", "code"), ("Dénomination", "denomination"), ("Type base", "typeBase")]
    if v["typeBase"] in ("coopec", "faitiere"):
        champs.append(("Province", "province"))   # Instr. BCC 41, art. 66 : la province du siège borne la zone d'intervention d'une COOPEC (registre T375)
    manque = [n for n, k in (*champs, ("Quartier", "quartier")) if not v[k]]
    if jm in (None, ""):
        manque.append("Journée Maxi ouvert")
    if manque:
        raise ErreurMetier("À remplir : " + ", ".join(manque) + ".")
    if v["typeBase"] not in PROFILS:
        raise ErreurMetier("Type base inconnu.")
    if not isinstance(jm, int) or isinstance(jm, bool) or jm < 1:
        raise ErreurMetier("Journée Maxi ouvert : nombre entier, 1 au moins.")
    # Instr. BCC 28, annexe, § 1 et 5 : code attribué par la Banque Centrale, cinq chiffres au plus (le RIB le complète de 0 à gauche)
    if v["codeEtablissement"] and not re.fullmatch(r"[0-9]{1,5}", v["codeEtablissement"]):
        raise ErreurMetier("Code établissement (BCC) : cinq chiffres au plus (Instr. BCC 28, annexe).")
    # Instr. BCC 52, art. 14 et 16 : le RIB déclaré au SRCC porte ce code ; déclaré, il ne change plus sans autorisation de la BCC (registre T292)
    avant = valeur("select coalesce(code_etablissement, '') from institution where id = %s", (i,))
    if avant and v["codeEtablissement"] != avant and valeur(
            "select 1 from declaration_cip where institution_id = %s and type_evenement = 'ouverture_compte' limit 1", (i,)):
        raise ErreurMetier("Des comptes sont déclarés au SRCC : leur RIB porte ce code établissement, il ne change plus (Instr. BCC 52, art. 16).")
    if v["assurancePolice"] or v["assuranceEcheance"] or v["assuranceAssureur"]:
        if not (v["assurancePolice"] and v["assuranceAssureur"] and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v["assuranceEcheance"])):
            raise ErreurMetier("Assurance de la trésorerie : assureur, numéro de police et date d'échéance.")
    from .adresse import controler
    controler(lambda k: v.get(k, ""), quoi="Pays, ville, commune ou quartier")      # registre S32-7 ; adresse unique (registre T41)
    for k, nom in (("compteHorsBilan1", "Compte Hors Bilan 1"), ("compteHorsBilan2", "Hors Bilan 2")):
        if v[k] and not v[k].startswith("0"):
            raise ErreurMetier(f"{nom} : {v[k]} n'est pas un compte de hors bilan du plan (classe 0).")       # PCCI § 9, T16
        if v[k]:
            compte_institution(u, v[k], nom)   # lot 10 : un compte de l'institution (registre T172)
    if v["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v["email"]):
        raise ErreurMetier("email invalide.")
    logo = d.get("logo")
    if logo is not None and logo != "":
        if not isinstance(logo, str) or not re.match(r"^data:image/(png|jpeg);base64,[A-Za-z0-9+/=]+$", logo):
            raise ErreurMetier("Logo : une image PNG ou JPEG.")
        if len(logo) > LOGO_MAX:
            raise ErreurMetier("Logo : image trop lourde (200 Ko au plus).")
    vp, pe = d.get("valeurPart"), t("partEffet")
    from .services import valeur_part_ou_rien
    part_change = vp not in (None, "") and (vp != valeur_part_ou_rien(i) or pe != valeur("select coalesce(part_effet::text, '') from institution where id = %s", (i,)))
    if part_change:
        if v["typeBase"] not in ("coopec", "faitiere"):
            raise ErreurMetier("Parts sociales : propres aux coopératives (loi 002/2002, art. 20).")
        if not isinstance(vp, int) or isinstance(vp, bool) or vp <= 0:
            raise ErreurMetier("Valeur nominale de la part : un montant supérieur à zéro.")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", pe):
            raise ErreurMetier("À remplir : date d'effet de la valeur de la part (statuts).")
    # Registre T273 : autorisation préalable de la BCC pour changer de catégorie (Instr. BCC 41, art. 4), modifier les statuts : dénomination, siège,
    # valeur de la part (art. 5 et 31), ou s'affilier à une faîtière (art. 5). Rien n'est demandé quand la valeur se remplit pour la première fois.
    # Registre T376 : la dissolution volontaire aussi (art. 5 et 60) ; pendant la liquidation, la mention « en phase de dissolution » suit l'agrément (art. 61)
    av = une("select * from institution where id = %s", (i,))
    dissolution = d["enDissolution"] if isinstance(d.get("enDissolution"), bool) else av["en_dissolution"]
    change = lambda col, nouveau: bool(av[col]) and (av[col] or "") != nouveau
    motifs = []
    if change("profil", v["typeBase"]):
        motifs.append("changement de catégorie")
    if change("nom", v["denomination"]) or any(change(c, v[k]) for k, c in ADRESSE.items()) \
            or (vp not in (None, "") and valeur_part_ou_rien(i) not in (None, vp)):
        motifs.append("modification des statuts")
    if v["faitiereAffiliation"] and (av["faitiere_affiliation"] or "") != v["faitiereAffiliation"]:
        motifs.append("affiliation à une faîtière")
    if dissolution and not av["en_dissolution"]:
        motifs.append("dissolution volontaire")
    aref, ale = t("autorisationModifReference"), t("autorisationModifLe")
    if motifs:
        if not aref or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", ale) or (aref == (av["autorisation_modif_reference"] or "")
                                                                    and ale == (av["autorisation_modif_le"].isoformat() if av["autorisation_modif_le"] else "")):
            motif = ", ".join(motifs).capitalize()
            if "dissolution volontaire" in motifs:
                raise ErreurMetier(f"{motif} : autorisation préalable de la BCC, référence et date (Instr. BCC 41, art. 4, 5, 31 et 61).")
            raise ErreurMetier(f"{motif} : autorisation préalable de la BCC, référence et date (Instr. BCC 41, art. 4, 5 et 31).")
        executer("update institution set autorisation_modif_reference = %s, autorisation_modif_le = %s where id = %s", (aref, ale, i))
    # Instr. BCC 007, art. 17 : seuil du manuel des procédures relatif aux immobilisations, en francs ; au-delà, le Conseil décide (choix q23)
    seuil = d.get("seuilImmoConseil")
    if seuil in (None, ""):
        seuil = None
    elif not isinstance(seuil, int) or isinstance(seuil, bool) or seuil < 0:
        raise ErreurMetier("Seuil des immobilisations (décision du Conseil) : un montant positif ou nul.")
    # Instr. BCC 008, art. 22, al. 2 ; Instr. BCC 41, art. 38 : fusion de fonctions de contrôle de deuxième niveau, autorisation de la BCC (choix q24)
    fref, fle = t("fusionControleReference"), t("fusionControleLe")
    if (fref or fle) and not (fref and re.fullmatch(r"\d{4}-\d{2}-\d{2}", fle)):
        raise ErreurMetier("Fusion des fonctions de contrôle : autorisation de la BCC, référence et date (Instr. BCC 008, art. 22 ; Instr. BCC 41, art. 38).")
    if not fref and valeur("select fusion_controle_reference from institution where id = %s", (i,)):
        from .droits import profils_fusionnes
        if (f := profils_fusionnes(i)):
            raise ErreurMetier(f"Profils qui fusionnent des fonctions de contrôle : {', '.join(f)}. Les séparer d'abord (Instr. BCC 008, art. 22).")
    executer("update institution set seuil_immo_conseil = %s, fusion_controle_reference = %s, fusion_controle_le = %s where id = %s",
             (seuil, fref or None, fle or None, i))
    if part_change:
        from .frais import fixer_valeur_part
        fixer_valeur_part(u, vp)
        executer("update institution set part_effet = %s where id = %s", (pe, i))
    v["journeeMax"], v["logo"] = jm, logo or None
    v["compteHorsBilan1"], v["compteHorsBilan2"] = v["compteHorsBilan1"] or None, v["compteHorsBilan2"] or None
    v["codeEtablissement"] = v["codeEtablissement"] or None
    executer(f"update institution set {', '.join(f'{c} = %s' for c in CHAMPS.values())}, en_dissolution = %s where id = %s", (*[v[k] for k in CHAMPS], dissolution, i))
    return lire(u)


def controler_province_coopec(u, province: str, quoi: str):
    """Instr. BCC 41, art. 66 : une COOPEC n'ouvre ni agence, ni guichet, ni bureau hors de la province de son siège"""
    from .services import est_coopec
    siege = valeur("select province from institution where id = %s", (u["institution_id"],)) or ""
    if est_coopec(u) and province and siege and province != siege:
        raise ErreurMetier(f"{quoi} hors de la province du siège ({siege}) : interdit à une COOPEC (Instr. BCC 41, art. 66).")


def enregistrer_agence(u, d, aid: int | None = None) -> dict:
    """Page Agence : Code et Nom (registre S32-5) ; le code d'une agence qui a des clients ne change plus (il entre dans leurs numéros, S15)"""
    exiger(u, "chef_agence")
    d = d if isinstance(d, dict) else {}
    i = u["institution_id"]
    code = d.get("code").strip() if isinstance(d.get("code"), str) else ""
    nom = d.get("nom").strip() if isinstance(d.get("nom"), str) else ""
    manque = [n for n, x in (("Code", code), ("Nom", nom)) if not x]
    if manque:
        raise ErreurMetier("À remplir : " + ", ".join(manque) + ".")
    actuel = None
    if aid is not None:
        actuel = une("select * from agence where id = %s and institution_id = %s and not supprime for update", (aid, i))
        if not actuel:
            raise ErreurMetier("Agence introuvable.")
        if code != actuel["code"] and valeur("select 1 from tiers where agence_id = %s limit 1", (aid,)):
            raise ErreurMetier("Des clients sont rattachés à cette agence : son code entre dans leurs numéros et ne change plus.")
    if une("select 1 from agence where institution_id = %s and code = %s and id is distinct from %s", (i, code, aid)):
        raise ErreurMetier("Ce Code existe déjà.")
    # Instr. BCC 28, annexe, § 1 (ordre 2) et § 6 : code agence du RIB, cinq chiffres attribués par l'institution (registre T362) ; vide : pas encore attribué
    code_rib = d.get("codeRib").strip() if isinstance(d.get("codeRib"), str) else ""
    if code_rib and not re.fullmatch(r"[0-9]{5}", code_rib):
        raise ErreurMetier("Code agence (RIB) : cinq chiffres (Instr. BCC 28, annexe).")
    if code_rib and une("select 1 from agence where institution_id = %s and code_rib = %s and not supprime and id is distinct from %s", (i, code_rib, aid)):
        raise ErreurMetier("Ce Code agence (RIB) existe déjà.")
    # Instr. BCC 52, art. 14 et 16 : le RIB des comptes déclarés au SRCC porte ce code ; il ne change plus sans autorisation de la BCC (registre T362)
    if actuel and actuel["code_rib"] and code_rib != actuel["code_rib"] and valeur(
            """select 1 from declaration_cip x join compte_depot c on c.id = x.objet_id
               where x.institution_id = %s and x.type_evenement = 'ouverture_compte' and c.agence_id = %s limit 1""", (i, aid)):
        raise ErreurMetier("Des comptes de cette agence sont déclarés au SRCC : leur RIB porte ce code agence, il ne change plus (Instr. BCC 52, art. 16).")
    # Adresse de l'agence, la même que partout (décision du porteur du 21/11/2026, registre T41)
    from .adresse import controler
    adr = {k: (d.get(k).strip() if isinstance(d.get(k), str) else "") for k in ADRESSE}
    controler(lambda k: adr.get(k, ""), requis=est_coopec(u), quoi="Adresse de l'agence")      # COOPEC : province jusqu'au quartier (Instr. BCC 41, art. 66 ; registre T375)
    # A3 et B19 : autorisation préalable de la BCC pour une nouvelle agence (Instr. BCC 41, art. 35) ; COOPEC : dans la province du siège (art. 66)
    ref = d.get("autorisationReference").strip() if isinstance(d.get("autorisationReference"), str) else ""
    le = d.get("autorisationLe").strip() if isinstance(d.get("autorisationLe"), str) else ""
    if aid is None and (not ref or not re.match(r"^\d{4}-\d{2}-\d{2}$", le)):
        raise ErreurMetier("Autorisation préalable de la BCC : référence et date (Instr. BCC 41, art. 35).")
    # Art. 35 : le transfert d'une agence (son adresse change) demande aussi l'autorisation préalable de la BCC, une nouvelle (registre T273)
    if actuel and any((actuel[c] or "") != adr.get(k, "") for k, c in ADRESSE.items()):
        if not ref or not re.match(r"^\d{4}-\d{2}-\d{2}$", le) or (ref == (actuel["autorisation_bcc_reference"] or "")
                                                                   and le == (actuel["autorisation_bcc_le"].isoformat() if actuel["autorisation_bcc_le"] else "")):
            raise ErreurMetier("Transfert de l'agence : nouvelle autorisation préalable de la BCC, référence et date (Instr. BCC 41, art. 35).")
    controler_province_coopec(u, adr.get("province", ""), "Agence")
    # Fuseau horaire de l'agence : le jour et l'heure s'y calculent (plan d'allègement, point 11.4 ; registre T153)
    fuseau = d.get("fuseau") if isinstance(d.get("fuseau"), str) else ""
    if fuseau not in FUSEAUX:
        raise ErreurMetier("À remplir : fuseau horaire.")
    if aid is None:
        aid = valeur("insert into agence (institution_id, code, code_rib, nom, autorisation_bcc_reference, autorisation_bcc_le, fuseau) values (%s, %s, %s, %s, %s, %s, %s) returning id",
                     (i, code, code_rib, nom, ref, le, fuseau))
    else:
        executer("update agence set code = %s, code_rib = %s, nom = %s, autorisation_bcc_reference = coalesce(%s, autorisation_bcc_reference), autorisation_bcc_le = coalesce(%s, autorisation_bcc_le), fuseau = %s where id = %s",
                 (code, code_rib, nom, ref or None, le or None, fuseau, aid))
    executer(f"update agence set {', '.join(f'{c} = %s' for c in ADRESSE.values())} where id = %s", (*adr.values(), aid))
    # Siège : une seule agence le porte ; il choisit le compte de liaison des fonds entre agences (PCCI, compte 45 : 450 avec le siège, 451 entre agences ;
    # registre T233). Le cocher sur une agence le retire à l'autre.
    if isinstance(d.get("siege"), bool) and d["siege"] != bool(actuel and actuel["siege"]):
        if d["siege"]:
            executer("update agence set siege = false where institution_id = %s and siege", (i,))
        executer("update agence set siege = %s where id = %s", (d["siege"], aid))
    return lire(u)


def supprimer_agence(u, aid: int, d=None) -> dict:
    """Supprimer (p. 12) : logique (T02) ; une agence qui a des clients, des guichets, des utilisateurs ou des zones ne se supprime pas.
    La fermeture demande l'autorisation préalable de la BCC, une autre que celle de l'ouverture (Instr. BCC 41, art. 35 ; registre T273)"""
    exiger(u, "chef_agence")
    a = une("select * from agence where id = %s and institution_id = %s and not supprime for update", (aid, u["institution_id"]))
    if not a:
        raise ErreurMetier("Agence introuvable.")
    for table, quoi in (("tiers", "des clients"), ("guichet", "des guichets"), ("utilisateur", "des utilisateurs")):
        if valeur(f"select 1 from {table} where agence_id = %s limit 1", (aid,)):
            raise ErreurMetier(f"Cette agence a {quoi} : elle ne se supprime pas.")
    # Registre T233 : des fonds partis vers cette agence, ou partis d'elle, sont encore en route (compte 45 non soldé) : les recevoir ou les reprendre d'abord
    if valeur("select 1 from transfert_agence where statut = 'envoye' and %s in (agence_origine_id, agence_destination_id) limit 1", (aid,)):
        raise ErreurMetier("Cette agence a des fonds en route (Caisse > Virements internes de trésorerie) : les recevoir ou les reprendre d'abord.")
    if valeur("select 1 from zone where agence_id = %s and actif limit 1", (aid,)):
        raise ErreurMetier("Cette agence a des zones (page Zone) : les retirer d'abord.")
    d = d if isinstance(d, dict) else {}
    ref = d.get("autorisationReference").strip() if isinstance(d.get("autorisationReference"), str) else ""
    le = d.get("autorisationLe").strip() if isinstance(d.get("autorisationLe"), str) else ""
    if not ref or not re.match(r"^\d{4}-\d{2}-\d{2}$", le) or (ref == (a["autorisation_bcc_reference"] or "")
                                                               and le == (a["autorisation_bcc_le"].isoformat() if a["autorisation_bcc_le"] else "")):
        raise ErreurMetier("Fermeture de l'agence : autorisation préalable de la BCC, référence et date (Instr. BCC 41, art. 35).")
    executer("update agence set supprime = true, fermeture_bcc_reference = %s, fermeture_bcc_le = %s where id = %s", (ref, le, aid))
    return lire(u)
