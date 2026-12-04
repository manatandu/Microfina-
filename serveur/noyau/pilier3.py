"""Rapport Pilier III : tableaux VI à VIII de l'annexe de l'Instr. BCC 55, que publient les COOPEC, les sociétés de microfinance et les entreprises
de microcrédit (art. 11), arrêtés au premier semestre et en fin d'exercice (art. 15 et 21). Mêmes règles que web/src/donnees/api.ts (pilier3).
- Toute l'institution, quelle que soit l'agence choisie ou celle de l'utilisateur (art. 3, al. 2).
- Colonnes : la période concernée, puis les trois fins de trimestre précédentes (N-1 à N-3). Flux de la période concernée : du 1er janvier à l'arrêté ;
  flux d'une colonne N-k : son trimestre.
- Écritures définitives (journées fermées), comme les états financiers et les normes (Instr. BCC 55, art. 8, al. 2 ; registre T336).
- Montants en millions de CDF ; ratios en %. Mention de l'unité propre à chaque tableau, recopiée de l'annexe. Ce que les textes ne définissent pas sort vide.
- Choix du porteur (04/12/2026, q13 à q17) : la ligne (8) « Crédits litigieux nets », qui recopie la formule de (7), vaut les bruts (7) moins les
  provisions, au sens du PCCI ; (9), (14) et (15) en découlent, la ligne des provisions, numérotée (5) dans l'annexe, tenant lieu de (6) ; PAR30 : les
  crédits en retard de plus de 30 jours (lignes (2) à (5) du tableau VII) sur le total des crédits bruts (11) ; coefficient d'exploitation et taux de
  capitalisation, sans formule dans les textes, restent vides avec leur norme ; la seconde colonne « VALEUR DE LA PERIODE CONCERNEE » reste vide.
Le modèle (titres, libellés, normes, recopiés de l'annexe) est dans replica/etats-pcci.json, clé « pilier3 », lu aussi par le navigateur. Registre T337."""
import calendar
import math
from datetime import date

from .bd import ErreurMetier, lignes
from .etats_financiers import MODELE, soldes
from .services import cours

P3 = MODELE["pilier3"]
RATTACHEES = ("308", "318", "328", "398")                  # créances rattachées des comptes de crédits (PCCI, liste des comptes)
LITIGIEUX = ("3900", "3901", "3902", "3903", "3904")       # tableau VII, lignes (1) à (5)
PROVISIONS = ("3800", "3801", "3802", "3803", "3804")      # tableau VII, provisions pour crédits litigieux


def fins(au: date) -> list[date]:
    """L'arrêté, puis les trois fins de trimestre qui le précèdent"""
    out = [au]
    for _ in range(3):
        a, m = (out[-1].year, out[-1].month - 3) if out[-1].month > 3 else (out[-1].year - 1, out[-1].month + 9)
        out.append(date(a, m, calendar.monthrange(a, m)[1]))
    return out


def millions(v):
    """Centimes de CDF en millions de CDF, arrondis au centième (comme Math.round dans le navigateur)"""
    return None if v is None else math.floor(v / 1_000_000 + 0.5) / 100


def pct(a, b):
    return round(a * 10000 / b) / 100 if b else None


def colonne(u, d: date, du: date) -> dict:
    """Les valeurs d'une colonne : arrêté d, flux du jour du à d"""
    from . import normes
    from .rapports_credit import en_cours_definitifs, indicateurs
    s = soldes(u, d, d.year, vidage=True)[0]
    try:
        n = normes.etat(u, {"date": d.isoformat()})
    except ErreurMetier:                                   # sans cours du dollar à cette date, les normes restent vides
        n = None
    try:
        ind = {x["v"][1]: x["v"][4] for x in indicateurs(u, {"du": du.isoformat(), "au": d.isoformat()})["lignes"]}
    except ErreurMetier:
        ind = {}
    # Volume des crédits prorogés : capital restant dû, au cours du jour, des crédits en cours prorogés à la date (Instr. BCC 003, art. 5 et 12) ;
    # écritures définitives seulement, comme le reste de la colonne (T336)
    proroges = {r["credit_id"] for r in lignes("""select p.credit_id from credit_prorogation p join credit c on c.id = p.credit_id
                                                  where c.institution_id = %s and p.date_prorogation <= %s""", (u["institution_id"], d))}
    try:
        vol = sum(round(x["capitalRestant"] * cours(c["devise"].strip(), d)) for c, x in en_cours_definitifs({**u, "agence_id": None}, d) if c["id"] in proroges)
    except ErreurMetier:
        vol = None
    # PCCI, terminologie : « Encours brut de crédit », le principal (« Encours des crédits : Solde du principal non encore remboursé ») ; les intérêts
    # courus portés aux créances rattachées (308, 318, 328, 398 ; PCCI, classe 3) n'en sont pas. « Encours net de crédit » : le brut moins les
    # provisions sur ce principal, sans les provisions sur créances rattachées (388)
    bruts = normes.d(s, *normes.CREDITS, sauf=RATTACHEES)
    litigieux, provisions = normes.d(s, *LITIGIEUX), normes.c(s, *PROVISIONS)
    return {"s": s, "fp": n["fondsPropres"] if n else None, "normes": {x["code"]: x for x in n["normes"]} if n else {}, "ind": ind,
            "bruts": bruts, "nets": bruts - normes.c(s, "38", sauf=("388",)), "proroges": vol,
            "litigieux": litigieux, "provisions": provisions, "litigieuxNets": litigieux - provisions, "plus30": normes.d(s, *LITIGIEUX[1:])}


def valeur(l: dict, k: dict):
    """La valeur d'une ligne du modèle dans une colonne ; None quand les textes ne la définissent pas"""
    from .normes import c, d
    if "fondsPropres" in l:
        return millions(k["fp"][l["fondsPropres"]]) if k["fp"] else None
    if "debiteur" in l:
        return millions(d(k["s"], *l["debiteur"]))
    if "crediteur" in l:
        return millions(c(k["s"], *l["crediteur"]))
    if l.get("calcul") in ("bruts", "nets", "proroges", "litigieuxNets"):
        return millions(k[l["calcul"]])
    if l.get("calcul") == "part":                          # (13) = (7) / (11)
        return pct(k["litigieux"], k["bruts"])
    if l.get("calcul") == "provisionnement":               # (9) = (6) / (7)
        return pct(k["provisions"], k["litigieux"])
    if l.get("calcul") == "partNets":                      # (14) = (8) / (10)
        return pct(k["litigieuxNets"], k["nets"])
    if l.get("calcul") == "partFondsPropres":              # (15) = (8) / (12)
        return pct(k["litigieuxNets"], k["fp"]["base"]) if k["fp"] else None
    if l.get("calcul") == "par30":                         # (2) à (5) / (11)
        return pct(k["plus30"], k["bruts"])
    if "code" in l:
        x = k["normes"].get(l["code"])
        return x["ratio"] if x else None
    if "ratio" in l:
        return k["ind"].get(l["ratio"])
    return None


def rapport(u, au: date) -> dict:
    if (au.month, au.day) not in ((6, 30), (12, 31)):
        raise ErreurMetier("Rapport Pilier III : arrêté au 30 juin (premier semestre) ou au 31 décembre (fin d'exercice) (Instr. BCC 55, art. 15 et 21).")
    dates = fins(au)
    cols = [colonne(u, d, date(d.year, 1, 1) if k == 0 else date(d.year, d.month - 2, 1)) for k, d in enumerate(dates)]
    sections = []
    for t in P3["tableaux"]:
        ratios = "norme" in t["lignes"][0]
        colonnes = [{"titre": t["note"], "type": "texte"}] if t.get("note") else []
        colonnes += [{"titre": x, "type": "taux" if ratios else "millions"} for x in t["colonnes"]]
        if ratios:
            colonnes.append({"titre": "Normes", "type": "texte"})
        out = []
        for l in t["lignes"]:
            v = [valeur(l, k) for k in cols]
            if "vide" in t:                                # tableau VII : la seconde colonne « VALEUR DE LA PERIODE CONCERNEE » reste vide
                v.insert(t["vide"], None)
            out.append({"libelle": l["libelle"], "valeurs": ([None] if t.get("note") else []) + v + ([l["norme"]] if ratios else []),
                        **({"type": "taux"} if l.get("taux") else {}), **({"gras": True} if l.get("gras") else {})})
        sections.append({"titre": t["titre"], **({"unite": t["unite"]} if t.get("unite") else {}), "entete": t["entete"], "colonnes": colonnes, "lignes": out})
    return {"sections": sections}                          # l'unité de chaque tableau, telle que l'annexe la donne
