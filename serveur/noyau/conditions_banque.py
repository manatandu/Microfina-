"""Écart E15 (docs/reglementaire/ECARTS-2026-11-15.md) : état des conditions de banque, à afficher et à transmettre à la BCC.
Instr. BCC 40, art. 2 (taux, prélèvements au profit de l'État, commissions, frais), art. 3 (publication trimestrielle et à chaque changement,
transmission à la BCC), art. 4 (support papier, libellés précis, tarifs, dates de valeur), art. 5 (police d'au moins 12), art. 6 (informations à jour).
L'état reprend ce qui est paramétré, avec les libellés des écrans de paramétrage. Mêmes règles que web/src/donnees/api.ts (conditionsBanque)."""
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from .bd import ErreurMetier, lignes
from .depots_terme import TAUX_IRC_PHYSIQUE
from .frais import FONDEMENTS
from .produits_credit import CATEGORIES, DESTINATIONS, PERIODICITES
from .releves import entete
from .services import est_coopec, exiger, journee_courante


def _n(v) -> float | None:
    return None if v is None else float(v)


def etat(u: dict) -> dict:
    exiger(u)
    i = u["institution_id"]
    j = journee_courante(u)
    per = dict(PERIODICITES)
    epargne = [{"code": r["code"], "libelle": r["libelle"], "devise": r["devise"].strip(), "categorie": r["categorie_compte"] or "", "soldeMinimum": r["solde_minimum"],
                "retraitMaxJour": r["retrait_max_jour"], "calculInteret": bool(r["calcul_interet"]), "tenueCompte": r["tenue_compte"], "tauxInteret": _n(r["taux_interet"]),
                "tauxNegociable": bool(r["taux_negociable"])}   # V021-1 : taux du DAT, du produit, négociable ou non (registres T142, T358)
               for r in lignes("select * from produit_epargne where institution_id = %s and actif and not supprime order by code", (i,))]
    credit = []
    for r in lignes("select * from produit_credit where institution_id = %s and actif order by numero", (i,)):
        credit.append({"numero": r["numero"], "nom": r["nom"], "devise": r["devise"].strip(), "tauxInteret": _n(r["taux_interet"]), "typeInteret": r["type_interet"] or "",
                       "modeCalcul": r["mode_calcul"] or "", "periodicite": per.get(r["periodicite"], r["periodicite"] or ""), "tauxDiffere": _n(r["taux_differe"]),
                       "penaliteRetard": _n(r["penalite_retard"]), "penaliteAnticipation": _n(r["penalite_anticipation"]),
                       "epargne": {"nature": r["epargne_nature"] or "", "valeur": _n(r["epargne_valeur"])}, "assurance": {"nature": r["assurance_nature"] or "", "valeur": _n(r["assurance_valeur"])},
                       "solidarite": {"nature": r["solidarite_nature"] or "", "valeur": _n(r["solidarite_valeur"]),
                                      "destination": DESTINATIONS.get(r["solidarite_destination"] or "", "")},   # V021-4 (registre T358)
                       "frais": [{"type": f["type_frais"], "nature": f["nature"], "valeur": float(f["valeur"])}
                                 for f in lignes("select * from produit_credit_frais where produit_id = %s order by id", (r["id"],))]})
    frais, coopec = [], est_coopec(u)
    for f in lignes("select * from frais where institution_id = %s and supprime_le is null order by id", (i,)):
        # Lignes d'adhésion : seules la part sociale et, dans une coopérative, le droit d'adhésion se perçoivent ; un frais ancien qui ne s'encaisse
        # plus ne se publie pas (Instr. BCC 37, art. 3 ; Instr. BCC 40, art. 6 ; registre T350), même filtre que frais.frais_lies
        for p in lignes("""select initcap(p.nature) as nature, p.valeur, s.libelle as pour from parametrage_frais p join liste_reference s on s.id = p.sous_type_id
                           where p.frais_id = %s and p.supprime_le is null union all
                           select initcap(nature), valeur, case type_membre when 'physique' then 'Physique' when 'morale' then 'Personne morale' else 'Groupe' end
                           from parametrage_frais_adhesion where frais_id = %s and supprime_le is null
                             and (compte like '103%%' or %s)""", (f["id"], f["id"], coopec and f["fondement"] == "droit_adhesion")):
            frais.append({"libelle": f["libelle"], "operation": f["type_operation"], "pour": p["pour"], "nature": p["nature"], "valeur": p["valeur"],
                          "fondement": FONDEMENTS.get(f["fondement"] or "", "À renseigner"), "autorisationBcc": f["autorisation_bcc"] or "",
                          "part": f["fondement"] == "part_sociale"})   # publiée à part : une part du capital, pas une commission (registre SP01-4)
    return {"entete": entete(i), "date": j["date"] if j else "", "epargne": epargne, "credit": credit, "frais": frais,
            "retenueInterets": float(TAUX_IRC_PHYSIQUE)}


def teg_du_mois(u: dict, mois) -> dict:
    """V019-6 : Instr. BCC 38, art. 16, al. 1 (barème des taux créditeurs par maturité et par devise, TEG moyen par catégorie de crédit, chaque mois)
    et al. 2 (TEG individuels affichés). TEG moyen : moyenne simple des TEG (taux proportionnel, art. 2) des crédits mis en place dans le mois,
    sauf ceux refusés au visa. TEG individuels sans nom ni compte du client (loi 002/2002, art. 79). Registre T357."""
    exiger(u)
    m = str(mois or "")
    if not m:
        raise ErreurMetier("À remplir : mois et année.")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", m) or not 2000 <= int(m[:4]) <= 2100:
        raise ErreurMetier("Mois ou année invalide.")
    a, n = int(m[:4]), int(m[5:])
    du, au = date(a, n, 1), date(a + (n == 12), n % 12 + 1, 1)
    i = u["institution_id"]
    bareme = [{"code": r["code"], "libelle": r["libelle"], "devise": r["devise"].strip(), "aTerme": r["categorie_compte"] == "DAT", "durees": list(r["durees"]),
               "taux": _n(r["taux_interet"]) if r["categorie_compte"] == "DAT" or r["calcul_interet"] else None,
               "negociable": r["categorie_compte"] == "DAT" and bool(r["taux_negociable"])}
              for r in lignes("""select p.*, coalesce((select array_agg(distinct d.duree_mois order by d.duree_mois) from depot_terme d where d.produit_id = p.id
                                   and d.date_depot >= %s and d.date_depot < %s and d.statut not in ('saisie', 'annule')), '{}') as durees
                                 from produit_epargne p where p.institution_id = %s and p.actif and not p.supprime order by p.code""", (du, au, i))]
    credits = lignes("""select p.nom as produit, p.categorie, trim(c.devise) as devise, c.montant, c.duree_mois as duree, c.mis_en_place_le as date, c.teg_r
                        from credit c join produit_credit p on p.id = c.produit_id
                        where c.institution_id = %s and c.mis_en_place_le >= %s and c.mis_en_place_le < %s and c.statut <> 'refuse' and c.teg_r is not null
                        order by c.mis_en_place_le, c.id""", (i, du, au))
    categories = []
    for k in CATEGORIES:
        t = [c["teg_r"] for c in credits if c["categorie"] == k]
        categories.append({"categorie": k, "nombre": len(t), "tegMoyen": float((sum(t) / len(t)).quantize(Decimal("0.01"), ROUND_HALF_UP)) if t else None})
    individuels = [{"produit": c["produit"], "categorie": c["categorie"], "devise": c["devise"], "montant": c["montant"], "duree": c["duree"],
                    "date": c["date"].isoformat(), "teg": float(c["teg_r"])} for c in credits]
    return {"entete": entete(i), "mois": m, "bareme": bareme, "tegCategories": categories, "tegIndividuels": individuels}
