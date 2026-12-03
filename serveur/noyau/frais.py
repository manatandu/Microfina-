"""S16 : frais et leur paramétrage (manuel Microfina++, p. 25 à 27). Mêmes règles que web/src/donnees/api.ts (parametrage)."""
from .bd import ErreurMetier, executer, lignes, une, valeur
from .services import compte_institution, est_coopec, exiger
from .listes import valeurs as valeurs_liste

# Registre S16-1 : les opérations des menus Caisse et Banque déjà construites (ADHESION et DEPOT sont montrés p. 25 et 26)
TYPES_OPERATION = ["ADHESION", "DEPOT", "RETRAIT", "PART_SOCIALE", "TENUE_COMPTE"]   # TENUE_COMPTE : frais de tenue de compte, prélevé par Autres > Calculs (S128 ; écart E21)
# Services gratuits « sans aucune condition » : Instr. BCC 37, art. 2 et 3, annexe (ouverture et clôture de compte, dépôt et retrait d'espèces,
# virement de compte à compte dans la même institution, deux premiers relevés mensuels…)
GRATUITS = {"DEPOT": "dépôt d'espèces", "RETRAIT": "retrait d'espèces", "OUVERTURE": "ouverture de compte", "CLOTURE": "clôture de compte",
            "VIREMENT": "virement de compte à compte"}
# Écart E14 : fondement de chaque frais (Instr. BCC 40, art. 8 et 12 ; loi 002/2002, art. 22). Les frais de crédit de l'Instr. 40, art. 8, se paramètrent
# avec le produit de crédit (produits_credit.py) ; ici, hors part et droit d'adhésion, un frais exige l'autorisation préalable de la BCC.
FONDEMENTS = {"part_sociale": "Part sociale (loi 002/2002, art. 22, 2°)", "droit_adhesion": "Droit d'adhésion fixé par l'Assemblée générale (loi 002/2002, art. 22, 5°)",
              "autorisation_bcc": "Autre frais, autorisé par la BCC (Instr. BCC 40, art. 12)"}
MSG_OUVERTURE_GRATUITE = ("Aucun frais à l'ouverture de compte : service gratuit sans condition (Instr. BCC 37, art. 3 ; annexe, point 1). "
                          "À l'adhésion, seuls la part sociale et le droit d'adhésion d'une coopérative se perçoivent (loi 002/2002, art. 22, 2° et 5°).")
NATURES = {"Montant": "montant", "Taux": "taux"}   # registre S16-2 : Taux = pourcentage du montant de l'opération
TYPES_MEMBRE = {"Physique": "physique", "Personne morale": "morale", "Groupe": "groupe"}   # les trois types de client (p. 47)


def droit(u):
    return exiger(u, "chef_agence")          # profil habilité : registre T07, en attendant S03 à S06


def texte(d, k):
    v = d.get(k)
    return v.strip() if isinstance(v, str) else ""


def lire(u) -> dict:
    exiger(u)
    i = u["institution_id"]
    return {
        # Dépôt et retrait ne sont pas proposés : ils sont gratuits (Instr. BCC 37, art. 2, 3 et annexe ; plan d'allègement, point 0.15)
        "typesOperation": [t for t in TYPES_OPERATION if t not in ("DEPOT", "RETRAIT")], "natures": list(NATURES), "typesMembre": list(TYPES_MEMBRE),
        "fondements": {k: v for k, v in FONDEMENTS.items() if k != "part_sociale"},      # la part se règle dans la fiche Société (T134)
        "sousTypes": [r["libelle"] for r in valeurs_liste(u, "sous_type_client")],   # registre S16-8 : Général > Sous type de client
        "compteAdhesion": "72700000",                                                       # registre S16-4 : proposé, modifiable
        "frais": lignes("""select id, libelle, type_operation as "typeOperation", coalesce(fondement, '') as fondement, coalesce(autorisation_bcc, '') as "autorisationBcc"
                           from frais where institution_id = %s and supprime_le is null and coalesce(fondement, '') <> 'part_sociale' order by id""", (i,)),
        "operations": lignes("""select p.id, p.frais_id as "fraisId", s.libelle as "sousType", p.valeur, p.compte, initcap(p.nature) as nature
                                 from parametrage_frais p join liste_reference s on s.id = p.sous_type_id join frais f on f.id = p.frais_id
                                 where f.institution_id = %s and p.supprime_le is null and f.supprime_le is null order by p.id""", (i,)),
        "adhesion": [{**r, "typeMembre": next(k for k, v in TYPES_MEMBRE.items() if v == r["typeMembre"])} for r in
                     lignes("""select p.id, p.frais_id as "fraisId", p.type_membre as "typeMembre", p.valeur, p.compte, initcap(p.nature) as nature
                               from parametrage_frais_adhesion p join frais f on f.id = p.frais_id where f.institution_id = %s and p.supprime_le is null and f.supprime_le is null
                               and p.compte not like '103%%' order by p.id""", (i,))],
    }


def controler_frais(u, d) -> tuple[str, str, str, str | None]:
    t, l, fo, au = texte(d, "typeOperation"), texte(d, "libelle"), texte(d, "fondement"), texte(d, "autorisationBcc")
    manque = [n for n, v in (("type opération", t), ("libellé du frais", l)) if not v]
    if manque:
        raise ErreurMetier("À remplir : " + ", ".join(manque) + ".")
    if t not in TYPES_OPERATION:
        raise ErreurMetier("Type d'opération inconnu.")
    if t in GRATUITS:
        raise ErreurMetier(f"Aucun frais sur le {GRATUITS[t]} : service gratuit sans condition (Instr. BCC 37, art. 2 et 3, annexe).")
    if not fo:
        raise ErreurMetier("À remplir : fondement.")
    if fo not in FONDEMENTS:
        raise ErreurMetier("Fondement inconnu.")
    if fo == "part_sociale":
        raise ErreurMetier(MSG_SOCIETE)
    if fo in ("part_sociale", "droit_adhesion") and not est_coopec(u):
        raise ErreurMetier("Part sociale et droit d'adhésion : propres aux coopératives (loi 002/2002, art. 22). Sinon, autorisation de la BCC (Instr. BCC 40, art. 12).")
    if fo == "droit_adhesion" and t != "ADHESION":
        raise ErreurMetier("Le droit d'adhésion se perçoit à l'adhésion (loi 002/2002, art. 22, 5°).")
    if t == "ADHESION" and fo == "autorisation_bcc":                  # registre T350 : l'ouverture de compte est gratuite sans condition
        raise ErreurMetier(MSG_OUVERTURE_GRATUITE)
    if fo == "autorisation_bcc" and not au:
        raise ErreurMetier("Frais hors de la liste de l'Instr. BCC 40 : la référence de l'autorisation préalable de la BCC est obligatoire (art. 12).")
    return t, l, fo, au if fo == "autorisation_bcc" else None


def creer_frais(u, d) -> dict:
    droit(u)
    t, l, fo, au = controler_frais(u, d)
    if valeur("select 1 from frais where institution_id = %s and type_operation = %s and libelle = %s and supprime_le is null", (u["institution_id"], t, l)):
        raise ErreurMetier("Ce frais existe déjà.")
    fid = valeur("insert into frais (institution_id, type_operation, libelle, fondement, autorisation_bcc) values (%s, %s, %s, %s, %s) returning id",
                 (u["institution_id"], t, l, fo, au))
    return {"id": fid, "libelle": l, "typeOperation": t, "fondement": fo, "autorisationBcc": au or ""}


def frais_de(u, fid) -> dict:
    f = une("select * from frais where id = %s and institution_id = %s and supprime_le is null for update", (fid, u["institution_id"]))
    if not f:
        raise ErreurMetier("Frais introuvable.")
    return f


def modifier_frais(u, fid: int, d) -> dict:
    droit(u)
    frais_de(u, fid)
    t, l, fo, au = controler_frais(u, d)
    if valeur("select 1 from frais where institution_id = %s and type_operation = %s and libelle = %s and id <> %s and supprime_le is null", (u["institution_id"], t, l, fid)):
        raise ErreurMetier("Ce frais existe déjà.")
    executer("update frais set type_operation = %s, libelle = %s, fondement = %s, autorisation_bcc = %s where id = %s", (t, l, fo, au, fid))
    return {"id": fid, "libelle": l, "typeOperation": t, "fondement": fo, "autorisationBcc": au or ""}


def supprimer_frais(u, fid: int):
    droit(u)
    frais_de(u, fid)
    if valeur("select 1 from parametrage_frais where frais_id = %s and supprime_le is null union select 1 from parametrage_frais_adhesion where frais_id = %s and supprime_le is null", (fid, fid)):
        raise ErreurMetier("Ce frais est paramétré : supprimer d'abord son paramétrage.")
    executer("update frais set supprime_le = now(), supprime_par = %s where id = %s", (u["id"], fid))   # registre T02 : suppression logique


def controler_valeurs(u, d, adhesion: bool = False) -> tuple[str, int | None, str | None]:
    n = texte(d, "nature")
    if n not in NATURES:
        raise ErreurMetier("À remplir : nature du frais.")
    if adhesion and n != "Montant":
        raise ErreurMetier("Un frais d'adhésion est un Montant : il n'a pas de montant d'opération sur lequel calculer un taux.")
    v, c = d.get("valeur"), texte(d, "compte")
    if v is not None and (not isinstance(v, int) or isinstance(v, bool) or v < 0):
        raise ErreurMetier("Valeur invalide.")
    if n == "Taux" and v is not None and v > 10000:
        raise ErreurMetier("Taux invalide : 100 % au plus.")
    if c and not c.isdigit():
        raise ErreurMetier("Compte : chiffres seulement.")
    if c:
        compte_institution(u, c, "Compte")   # règle T16 ; lot 10 : un compte de l'institution (registre T172)
    return NATURES[n], v, c or None


# Registre S16-11 : la part sociale est la ligne des frais d'adhésion portée par un compte 103 (PCCI : 1030 personnes physiques,
# 1031 groupements solidaires, 1032 personnes morales) ; une seule valeur nominale, celle des statuts (loi 002/2002, art. 20)
COMPTES_PART = {"physique": ("1030",), "morale": ("1032",), "groupe": ("1031", "1032")}
NOMS_MEMBRE = {v: k for k, v in TYPES_MEMBRE.items()}


MSG_SOCIETE = "La valeur de la part sociale, celle des statuts, se règle dans Paramétrage > Info société (loi 002/2002, art. 20 ; registre T134)."


def fixer_valeur_part(u, v: int):
    """Fiche Société (registre T134) : la valeur nominale de la part tient la ligne de part des frais d'adhésion, un compte 103 par nature de membre"""
    i = u["institution_id"]
    fid = valeur("select id from frais where institution_id = %s and fondement = 'part_sociale' and supprime_le is null order by id limit 1", (i,)) or \
        valeur("insert into frais (institution_id, type_operation, libelle, fondement) values (%s, 'ADHESION', 'Part sociale standard', 'part_sociale') returning id", (i,))
    for tm, cp in (("physique", "1030"), ("morale", "1032"), ("groupe", "1031")):
        pid = valeur("""select p.id from parametrage_frais_adhesion p join frais f on f.id = p.frais_id where f.institution_id = %s and p.type_membre = %s
                        and p.compte like '103%%' and p.supprime_le is null""", (i, tm))
        if pid:
            executer("update parametrage_frais_adhesion set valeur = %s where id = %s", (v, pid))
        else:
            executer("insert into parametrage_frais_adhesion (frais_id, type_membre, nature, valeur, compte) values (%s, %s, 'montant', %s, %s)", (fid, tm, v, cp))


def controler_part(u, types: list[str], v, c, sauf: int | None = None):
    """La ligne de part ne se saisit plus dans les frais : elle suit la fiche Société (plan d'allègement, point 2.18 ; registre T134)"""
    if not c or not c.startswith("103"):
        return
    raise ErreurMetier(MSG_SOCIETE)
    if not v:
        raise ErreurMetier("Part sociale : la valeur de la part, celle des statuts, est obligatoire (loi 002/2002, art. 20).")
    for t in types:
        if c not in COMPTES_PART[t]:
            raise ErreurMetier(f"Part sociale « {NOMS_MEMBRE[t]} » : compte {' ou '.join(COMPTES_PART[t])} (PCCI, compte 103), pas {c}.")
        if valeur("""select 1 from parametrage_frais_adhesion p join frais f on f.id = p.frais_id where f.institution_id = %s and p.type_membre = %s and p.supprime_le is null
                     and p.compte like '103%%' and p.id <> coalesce(%s, 0)""", (u["institution_id"], t, sauf)):
            raise ErreurMetier(f"Une part sociale est déjà paramétrée pour « {NOMS_MEMBRE[t]} ».")
    autre = valeur("""select p.valeur from parametrage_frais_adhesion p join frais f on f.id = p.frais_id where f.institution_id = %s and p.supprime_le is null
                      and p.compte like '103%%' and p.id <> coalesce(%s, 0) limit 1""", (u["institution_id"], sauf))
    if autre is not None and autre != v:
        raise ErreurMetier("La part sociale a une seule valeur nominale, celle des statuts (loi 002/2002, art. 20) : "
                           "la même pour tous les types de membre.")


def controler_tenue(type_operation: str, nature: str):
    """Le frais de tenue de compte se prélève chaque mois, hors de toute opération (S128) : c'est un Montant. Registre S128-2."""
    if type_operation == "TENUE_COMPTE" and nature != "montant":
        raise ErreurMetier("Un frais de tenue de compte est un Montant : il n'a pas de montant d'opération sur lequel calculer un taux.")


def parametrer_operation(u, d) -> list[dict]:
    """« Paramétrage frais » : Opération*, Frais*, Nature du frais*, Valeur, Compte, Sous type client cochés (p. 26)."""
    droit(u)
    f = frais_de(u, d.get("fraisId"))
    if f["type_operation"] == "ADHESION":
        raise ErreurMetier("Un frais d'adhésion se paramètre dans l'onglet Paramétrage frais Adhésion.")
    nat, v, c = controler_valeurs(u, d)
    controler_tenue(f["type_operation"], nat)
    sous = d.get("sousTypes") or []
    if not sous:
        raise ErreurMetier("Cocher au moins un sous type client.")
    ids = []
    for s in sous:
        sid = valeur("select id from liste_reference where institution_id = %s and liste = 'sous_type_client' and libelle = %s and actif", (u["institution_id"], s))
        if not sid:
            raise ErreurMetier("Sous type client inconnu.")
        if valeur("select 1 from parametrage_frais where frais_id = %s and sous_type_id = %s and supprime_le is null", (f["id"], sid)):
            raise ErreurMetier(f"Déjà paramétré pour « {s} » : passer par Modif Paramétrage frais.")
        ids.append(valeur("insert into parametrage_frais (frais_id, sous_type_id, nature, valeur, compte) values (%s, %s, %s, %s, %s) returning id",
                          (f["id"], sid, nat, v, c)))
    return ids


def parametrer_adhesion(u, d) -> list[int]:
    """« Paramétrage frais Adhésion » : Frais*, Nature du frais*, Type client cochés (p. 26)."""
    droit(u)
    f = frais_de(u, d.get("fraisId"))
    if f["type_operation"] != "ADHESION":
        raise ErreurMetier("Ce frais n'est pas un frais d'adhésion.")
    nat, v, c = controler_valeurs(u, d, adhesion=True)
    types = d.get("typesMembre") or []
    if not types:
        raise ErreurMetier("Cocher au moins un type client.")
    if any(t not in TYPES_MEMBRE for t in types):
        raise ErreurMetier("Type client inconnu.")
    controler_part(u, [TYPES_MEMBRE[t] for t in types], v, c)
    ids = []
    for t in types:
        if t not in TYPES_MEMBRE:
            raise ErreurMetier("Type client inconnu.")
        if valeur("select 1 from parametrage_frais_adhesion where frais_id = %s and type_membre = %s and supprime_le is null", (f["id"], TYPES_MEMBRE[t])):
            raise ErreurMetier(f"Déjà paramétré pour « {t} » : passer par Modif Paramétrage frais Adhésion.")
        ids.append(valeur("""insert into parametrage_frais_adhesion (frais_id, type_membre, nature, valeur, compte) values (%s, %s, %s, %s, %s) returning id""",
                          (f["id"], TYPES_MEMBRE[t], nat, v, c)))
    return ids


def ligne_de(u, table: str, pid: int):
    r = une(f"select p.* from {table} p join frais f on f.id = p.frais_id where p.id = %s and f.institution_id = %s and p.supprime_le is null for update", (pid, u["institution_id"]))
    if not r:
        raise ErreurMetier("Paramétrage introuvable.")
    return r


def modifier_parametrage(u, table: str, pid: int, d):
    """« Modif Paramétrage frais » et « … Adhésion » : Action > Modifier infos (p. 26 et 27)."""
    droit(u)
    r = ligne_de(u, table, pid)
    if (r.get("compte") or "").startswith("103"):
        raise ErreurMetier(MSG_SOCIETE)
    nat, v, c = controler_valeurs(u, d, adhesion=table == "parametrage_frais_adhesion")
    if table == "parametrage_frais_adhesion":
        controler_part(u, [r["type_membre"]], v, c, sauf=pid)
    else:
        controler_tenue(valeur("select type_operation from frais where id = %s", (r["frais_id"],)), nat)
    executer(f"update {table} set nature = %s, valeur = %s, compte = %s where id = %s", (nat, v, c, pid))


def modifier_categorie(u, pid: int, d):
    """« Modif Paramétrage frais Adhésion », Action > Modifier Catégorie (capture p. 26) : change le Type membre de la ligne (registre S16-6)"""
    droit(u)
    r = ligne_de(u, "parametrage_frais_adhesion", pid)
    t = texte(d, "typeMembre")
    if t not in TYPES_MEMBRE:
        raise ErreurMetier("À remplir : type membre.")
    if valeur("select 1 from parametrage_frais_adhesion where frais_id = %s and type_membre = %s and id <> %s and supprime_le is null", (r["frais_id"], TYPES_MEMBRE[t], pid)):
        raise ErreurMetier(f"Ce frais est déjà paramétré pour « {t} ».")
    controler_part(u, [TYPES_MEMBRE[t]], r["valeur"], r["compte"], sauf=pid)
    executer("update parametrage_frais_adhesion set type_membre = %s where id = %s", (TYPES_MEMBRE[t], pid))


def supprimer_parametrage(u, table: str, pid: int):
    droit(u)
    if (ligne_de(u, table, pid).get("compte") or "").startswith("103"):
        raise ErreurMetier(MSG_SOCIETE)
    ligne_de(u, table, pid)
    executer(f"update {table} set supprime_le = now(), supprime_par = %s where id = %s", (u["id"], pid))   # registre T02 : suppression logique


def frais_lies(u, tid: int) -> list[dict]:
    """« Liste des Frais liés » (p. 52 et 53) : frais d'adhésion paramétrés pour le type du client, ou le montant modifié pour ce client (S41)."""
    exiger(u)
    from .services import compte_parts
    t = une("select * from tiers where id = %s", (tid,))
    l = lignes("""select f.id as "fraisId", f.libelle, p.compte, case when p.compte like '103%%' then p.valeur else coalesce(fc.montant, p.valeur) end as montant,
                            coalesce(p.compte like '103%%', false) as part
                     from parametrage_frais_adhesion p join frais f on f.id = p.frais_id
                     join tiers t on t.type = p.type_membre and t.institution_id = f.institution_id
                     left join frais_client fc on fc.tiers_id = t.id and fc.frais_id = f.id
                     where t.id = %s and p.supprime_le is null and f.supprime_le is null
                       and (p.compte like '103%%' or (f.fondement = 'droit_adhesion' and %s)) order by p.id""", (tid, est_coopec(u)))
    # Registre T350 : hors la part, seul le droit d'adhésion d'une coopérative se perçoit à l'adhésion (Instr. BCC 37, art. 3 ; loi 002/2002, art. 22, 5°)
    # La ligne de part prend le compte 103 de la nature juridique du membre (registre S16-13)
    return [{**r, "compte": compte_parts(t)} if r["part"] else r for r in l] if t else l


MSG_FRAIS_ENCAISSES = "Adhésion déjà encaissée : les frais ne se modifient plus (PCCI, § 3.4, irréversibilité)."


def modifier_frais_client(u, tid: int, d) -> list[dict]:
    """S41 : Client > Visa > Modifier frais (p. 53). Modifier le montant des frais dans la Liste des frais liés."""
    exiger(u, "chef_agence")                 # profil habilité : à confirmer
    t = une("select id, statut from tiers where id = %s and institution_id = %s for update", (tid, u["institution_id"]))
    if not t:
        raise ErreurMetier("Client introuvable.")
    if t["statut"] != "actif":
        raise ErreurMetier("Client non visé : viser d'abord le client.")
    if une("select 1 from operation where tiers_id = %s and type = 'adhesion' and statut = 'validee'", (tid,)):   # registre S41-1
        raise ErreurMetier(MSG_FRAIS_ENCAISSES)
    lies = {r["fraisId"] for r in frais_lies(u, tid) if not r["part"]}
    if any((l or {}).get("fraisId") in {r["fraisId"] for r in frais_lies(u, tid) if r["part"]} for l in (d.get("frais") or [] if isinstance(d, dict) else [])):
        raise ErreurMetier("La part sociale garde la valeur des statuts : elle ne se modifie pas pour un client (loi 002/2002, art. 20).")
    lignes_ = d.get("frais") if isinstance(d, dict) else None
    if not isinstance(lignes_, list) or not lignes_:
        raise ErreurMetier("Aucun frais à modifier.")
    # P2 : un dirigeant, un salarié ou une personne liée à un dirigeant n'obtient pas de conditions plus avantageuses que les autres membres
    # (loi 002/2002, art. 52) : pas de frais réduit pour un apparenté (registre CR-3)
    apparente = valeur("select apparente from tiers where id = %s", (tid,))
    base = {r["frais_id"]: r["valeur"] for r in lignes("""select p.frais_id, p.valeur from parametrage_frais_adhesion p join tiers t on t.type = p.type_membre
                                                           where t.id = %s and p.supprime_le is null""", (tid,))}
    for l in lignes_:
        fid, m = (l or {}).get("fraisId"), (l or {}).get("montant")
        if fid not in lies:
            raise ErreurMetier("Ce frais n'est pas lié à ce client.")
        if not isinstance(m, int) or isinstance(m, bool) or m < 0:
            raise ErreurMetier("Montant invalide.")
        if apparente and base.get(fid) is not None and m < base[fid]:
            raise ErreurMetier("Personne apparentée (dirigeant, salarié ou personne liée) : pas de frais plus avantageux que pour les autres membres (loi 002/2002, art. 52).")
    for l in lignes_:
        executer("""insert into frais_client (tiers_id, frais_id, montant, modifie_par) values (%s, %s, %s, %s)
                    on conflict (tiers_id, frais_id) do update set montant = excluded.montant, modifie_par = excluded.modifie_par, modifie_le = now()""",
                 (tid, l["fraisId"], l["montant"], u["id"]))
    return frais_lies(u, tid)
