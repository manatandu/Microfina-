"""SN01 : Comptabilité > Normes prudentielles (confrontation du 21/11/2026, A2, B5 et B6). Les normes se calculent sur la balance définitive à la date,
en CDF, avec les comptes que nomme l'Instruction BCC 002 relative aux normes prudentielles des COOPEC et des IMF :
- fonds propres de base, complémentaires et prudentiels (art. 7 à 11) ;
- capital minimum (art. 3, 4 et 6 ; Instr. BCC 0010, art. 2 et 4 : 250 000 USD pour une entreprise de microcrédit, 700 000 USD pour une société de microfinance) :
  le capital social libéré (compte 100, PCCI 1000 : capital souscrit et libéré) et les fonds propres de base au moins égaux au minimum ;
- solvabilité, 10 % au moins, sauf entreprise de microcrédit (art. 12 à 15) : crédits après déduction des dépôts de garantie sous convention de fusion de compte,
  banques et institutions financières congolaises à 25 %, les autres à 100 % (registre T318) ;
- liquidité immédiate, 20 % au moins, sauf entreprise de microcrédit (art. 16 à 18) ;
- risques d'une COOPEC, au plus le double des dépôts (art. 22 à 24 ; loi 002/2002, art. 59, 5°) ; apparentés (art. 25 et 26 ; loi 002/2002, art. 59, 4°) ;
  un seul client (art. 28 et 29 ; loi 002/2002, art. 59, 6°) ; participations (art. 30) ; les crédits sur ressources affectées (ligne de financement,
  registre S89-3) sortent des risques du 5° et du plus gros risque du 6°, pas de l'art. 29 (loi 002/2002, art. 60, al. 2) ;
- ressources stables (art. 31 à 33 ; loi 002/2002, art. 59, 2°) ; immobilisations (art. 34 à 36) ; produits connexes (art. 39) ; positions de change (art. 40 à 43).
La loi 002/2002, art. 59, 3° (liquidité de 80 %) : l'Instr. BCC 0011, art. 14, liste les actifs liquides, mais aucun texte lu ne définit le passif exigible : il n'est pas calculé.
Mêmes règles que web/src/donnees/api.ts (normes)."""
from collections import defaultdict
from datetime import date

from .bd import ErreurMetier, lignes, une, valeur
from .etats_financiers import mouvements_gestion, soldes
from .services import cours, est_coopec, exiger

CAPITAL_MINIMUM_USD = {"entreprise_microcredit": 250000, "societe_microfinance": 700000}      # Instr. BCC 0010, art. 4
DEDUCTION_APPARENTES = ("societe_microfinance", "entreprise_microcredit")                     # Instr. BCC 51, art. 2 et 13
CONNEXES = ("721", "722", "723", "727", "7289", "741", "748")                                 # Instr. BCC 002, art. 39
CREDITS = ("30", "31", "32", "39")                                                            # crédits distribués (art. 23)


def d(s: dict, *pref, sauf=()) -> int:
    """Solde débiteur (débit moins crédit) des comptes qui commencent par l'un des préfixes"""
    return sum(v for k, v in s.items() if k.startswith(pref) and not (sauf and k.startswith(sauf)))


def c(s: dict, *pref, sauf=()) -> int:
    """Solde créditeur"""
    return -d(s, *pref, sauf=sauf)


def debiteurs(s: dict, *pref) -> int:
    """Soldes débiteurs seuls, compte par compte : un solde créditeur est une dette (PCCI § 4.3.8 ; Instr. BCC 002, art. 17 et 23 ; registre T319)"""
    return sum(v for k, v in s.items() if k.startswith(pref) and v > 0)


def fonds_propres(s: dict, resultat: int, decote: int = 0, profil: str = "", apparentes: int = 0) -> dict:
    """Art. 8 : base ; art. 9 : complémentaires ; art. 11 : complémentaires dans la limite de la base, dettes subordonnées dans la limite de 50 % de la base.
    Le résultat de l'exercice pas encore affecté se lit comme les excédents non affectés ou la perte (sous-comptes 130 et 131).
    Société de microfinance, entreprise de microcrédit : la part des crédits et engagements aux apparentés qui excède 20 % des fonds propres réglementaires
    se déduit des fonds propres de base (Instr. BCC 51, art. 13, al. 1) ; les 20 % se lisent sur les fonds propres d'avant la déduction, sans second tour."""
    def calcul(base: int) -> dict:
        subordonnes = c(s, "1622") - decote        # art. 10 : 20 % de moins par an quand il reste moins de cinq ans à courir
        complementaires = c(s, "14") - c(s, "144") + c(s, "15") + min(subordonnes, max(base, 0) // 2) + c(s, "172") + c(s, "18") - d(s, "255")
        retenus = min(complementaires, max(base, 0))
        return {"base": base, "complementaires": complementaires, "retenus": retenus, "prudentiels": base + retenus}
    avant = calcul(c(s, "10", "110", "111", "12", "13", "144", "170", "171") + resultat - d(s, "20", "252", "2510"))
    excedent = max(0, apparentes - max(avant["prudentiels"], 0) * 20 // 100) if profil in DEDUCTION_APPARENTES else 0
    fp = calcul(avant["base"] - excedent) if excedent else avant
    return {**fp, "deductionApparentes": excedent, "prudentielsAvantDeduction": avant["prudentiels"]}


def ligne(code, libelle, reference, num, den, norme, sens, applicable=True) -> dict:
    """sens : « min » (ratio au moins égal à la norme), « max » (au plus), « bande » (entre -norme et +norme)"""
    ratio = round(num / den * 100, 2) if den else None
    respect = None if not applicable or ratio is None else (ratio >= norme if sens == "min" else abs(ratio) <= norme if sens == "bande" else ratio <= norme)
    return {"code": code, "libelle": libelle, "reference": reference, "numerateur": num, "denominateur": den, "ratio": ratio, "norme": norme, "sens": sens,
            "applicable": applicable, "respect": respect}


def sur_les_montants(l: dict) -> dict:
    """Plafond sur les fonds propres prudentiels, jugé sur les montants : numérateur × 100 au plus égal à la norme × fonds propres prudentiels (en valeur
    absolue pour une position de change). Des fonds propres nuls ou négatifs ne couvrent rien (Instr. BCC 002, art. 25, 28 à 30, 35 et 40 ; registres T323 et T394)"""
    if l["applicable"]:
        l["respect"] = (abs(l["numerateur"]) if l["sens"] == "bande" else l["numerateur"]) * 100 <= l["norme"] * l["denominateur"]
    return l


def calculer(profil: str, s: dict, resultat: int, connexes_n: int, produits_n1: int, positions: dict, encours: dict, apparentes: int,
             usd: float, tresorerie_assuree: bool, decote: int = 0, correspondant: int = 0, caisse_couverte: int = 0, fusion: int = 0, etrangers: int = 0,
             affectees: int = 0, encours_hors: dict | None = None) -> dict:
    """Le calcul, sans base de données : les deux côtés (serveur et navigateur) le font de la même façon. caisse_couverte : sur une base consolidée,
    l'encaisse des institutions qui déclarent une police en cours (art. 15 : 0 % au lieu de 20 %). fusion : dépôts de garantie sous convention de fusion
    de compte, déduits des crédits ; etrangers : avoirs (comptes 53 et 56) chez des banques ou institutions financières qui ne sont pas congolaises,
    pondérés à 100 % au lieu de 25 % (art. 15 ; registre T318). affectees : encours des crédits sur ressources affectées, retiré des risques du 5° ;
    encours_hors : risques par membre sans ces crédits, pour le 6° (loi 002/2002, art. 60, al. 2)."""
    coopec = profil in ("coopec", "faitiere")
    emc = profil == "entreprise_microcredit"
    fp = fonds_propres(s, resultat, decote, profil, apparentes)
    fpp = fp["prudentiels"]
    depots = c(s, "33", "34", "35", "36", "373")
    out = []
    if not coopec:
        mini = CAPITAL_MINIMUM_USD.get(profil, 0) * usd
        out.append(ligne("capital_libere", "Capital social libéré / capital minimum", "Instr. BCC 0010, art. 2 et 4 ; Instr. BCC 002, art. 3", c(s, "100"), round(mini * 100), 100, "min"))
        out.append(ligne("capital", "Fonds propres de base / capital minimum", "Instr. BCC 002, art. 6 ; Instr. BCC 0010, art. 4", fp["base"], round(mini * 100), 100, "min"))
    # Solvabilité : actifs pondérés (art. 14 et 15), hors éléments déduits des fonds propres (art. 8 et 9). Les provisions des prêts à terme et des comptes
    # NOSTRI (PCCI, comptes 581 et 582) suivent la pondération des avoirs qu'elles corrigent.
    deduits = ("20", "252", "2510", "255")
    actif = {k: v for k, v in s.items() if k[0] in "2345" and not k.startswith(deduits) and (v > 0 or k.startswith(("28", "29", "38", "48", "58")))}
    pondere = round(sum(v * (0 if k.startswith("57") and tresorerie_assuree else 20 if k.startswith("57") else 25 if k.startswith(("53", "56", "581", "582")) else 100) / 100
                        for k, v in actif.items())) + d(s, "00") - (0 if tresorerie_assuree else caisse_couverte * 20 // 100) - fusion + (etrangers * 75 + 50) // 100
    out.append(ligne("solvabilite", "Solvabilité : fonds propres prudentiels / actifs pondérés", "Instr. BCC 002, art. 12 à 15", fpp, pondere, 10, "min", not emc))
    out.append(ligne("liquidite", "Liquidité immédiate : disponibilités / dépôts à vue", "Instr. BCC 002, art. 16 à 18", debiteurs(s, "56", "57"), c(s, "330", "331", "332"), 20, "min", not emc))
    if coopec:
        risques = d(s, *CREDITS) + d(s, "25") + debiteurs(s, "53", "56") + d(s, "00") - affectees
        out.append(ligne("risques", "Risques / dépôts des membres", "Instr. BCC 002, art. 22 à 24 ; loi 002/2002, art. 59, 5°, et art. 60", risques, depots, 200, "max"))
    # Le plafond se mesure sur les fonds propres d'avant la déduction de l'excédent (Instr. BCC 51, art. 13)
    out.append(sur_les_montants(ligne("apparentes", "Crédits et engagements aux apparentés / fonds propres prudentiels",
                     "Instr. BCC 002, art. 25 et 27" if coopec else "Instr. BCC 002, art. 25 et 27 ; Instr. BCC 51, art. 13", apparentes, fp["prudentielsAvantDeduction"], 20, "max")))
    if coopec:
        out.append(ligne("apparentes_depots", "Crédits et engagements aux apparentés / dépôts des membres", "Instr. BCC 002, art. 26 ; loi 002/2002, art. 59, 4°", apparentes, depots, 20, "max"))
    plus_gros = max(encours.values(), default=0)
    out.append(sur_les_montants(ligne("division", "Plus gros risque sur un seul " + ("membre" if coopec else "client") + " / fonds propres prudentiels",
                     "Instr. BCC 002, art. 29" if coopec else "Instr. BCC 002, art. 28", plus_gros, fpp, 10 if coopec else 5, "max")))
    if coopec:
        hors = max((encours if encours_hors is None else encours_hors).values(), default=0)
        out.append(ligne("division_depots", "Plus gros risque sur un seul membre / dépôts des membres", "Loi 002/2002, art. 59, 6°, et art. 60", hors, depots, 10, "max"))
    out.append(sur_les_montants(ligne("correspondants", "Plus gros avoir chez un correspondant / fonds propres prudentiels",
                     "Instr. BCC 002, art. 29, al. 2" if coopec else "Instr. BCC 002, art. 28, al. 4", correspondant, fpp, 10 if coopec else 5, "max")))
    out.append(sur_les_montants(ligne("participations", "Participations / fonds propres prudentiels", "Instr. BCC 002, art. 30",
                     d(s, "25") - (d(s, "252") if coopec else 0), fpp, 25, "max")))
    stables = fpp + c(s, "34") + c(s, "35") + c(s, "16") - c(s, "1622")
    emplois = d(s, "2") + d(s, "30", "31") + d(s, "39", "38")
    out.append(ligne("ressources", "Ressources stables / emplois stables", "Instr. BCC 002, art. 31 à 33" + (" ; loi 002/2002, art. 59, 2°" if coopec else ""), stables, emplois, 100, "min"))
    # Choix du porteur (04/12/2026, q10) : seul le sous-compte 2510, réservé aux participations dans des établissements de crédit ou institutions
    # financières, est retranché, ici comme des fonds propres (art. 8, B) et des actifs pondérés ; l'art. 34 et l'Instr. BCC 005, art. 2, écrivent 251
    immobilisations = d(s, "2") - d(s, "2510") - d(s, "255") - d(s, "20")
    # jugé sur les montants : des fonds propres nuls ou négatifs ne couvrent rien (Instr. BCC 005, art. 3 et 4 ; T323)
    out.append(sur_les_montants(ligne("immobilisations", "Immobilisations retenues / fonds propres prudentiels", "Instr. BCC 002, art. 34 à 36", immobilisations, fpp, 50, "max")))
    out.append(ligne("connexes", "Produits des opérations connexes / produits de l'année précédente", "Instr. BCC 002, art. 39", connexes_n, produits_n1, 20, "max"))
    plus_utilisee = max(positions, key=lambda k: positions[k]["volume"], default=None)
    for dv in sorted(positions):
        out.append(sur_les_montants(ligne(f"change_{dv}", f"Position de change en {dv} / fonds propres prudentiels", "Instr. BCC 002, art. 40 à 43", positions[dv]["position"], fpp,
                         15 if dv == plus_utilisee else 5, "bande")))
    if positions:
        out.append(sur_les_montants(ligne("change", "Position de change, toutes devises / fonds propres prudentiels", "Instr. BCC 002, art. 40 à 43",
                         sum(x["position"] for x in positions.values()), fpp, 15, "bande")))
    return {"fondsPropres": fp, "depots": depots, "normes": out}


def assurance(u, au: date) -> tuple[bool, dict]:
    """La police d'assurance de la trésorerie déclarée dans la fiche de l'institution, et si elle court à la date (registre SN01-4)"""
    pol = une("select assurance_tresorerie_assureur as assureur, assurance_tresorerie_police as police, assurance_tresorerie_echeance as echeance from institution where id = %s",
              (u["institution_id"],))
    return bool(pol and pol["police"] and pol["echeance"] >= au.isoformat()), pol or {}


def elements(u, au: date, s: dict) -> dict:
    """Ce que les normes demandent en plus de la balance : positions de change, risques par signature, apparentés, décote des dettes subordonnées,
    plus gros avoir chez un correspondant, dépôts de garantie sous convention de fusion de compte, avoirs chez des correspondants non congolais.
    L'écran SN01 et la balance remise à la faîtière (consolidation) les lisent ici."""
    i = u["institution_id"]
    # Positions de change (art. 42) : avoirs moins engagements en devises, hors immobilisations et comptes de gestion, au cours du jour de l'arrêté
    positions = {}
    for r in lignes("""select l.devise, sum(case l.sens when 'D' then l.montant_devise else -l.montant_devise end) as net, sum(l.montant_devise) as volume
                       from ligne_ecriture l join ecriture e on e.id = l.ecriture_id join journee_comptable jc on jc.id = e.journee_id join compte k on k.id = l.compte_id
                       where e.institution_id = %s and jc.statut = 'fermee' and e.date_valeur <= %s and l.devise <> 'CDF' and left(k.numero, 1) in ('1', '3', '4', '5')
                         and left(k.numero, 3) not in ('472', '473', '474')
                       group by 1""", (i, au)):
        t = cours(r["devise"], au)
        positions[r["devise"].strip()] = {"position": round(int(r["net"]) * t), "volume": round(int(r["volume"]) * t)}
    # Risques par client (loi 002/2002, art. 60 : prêts et engagements par signature) ; apparentés (Instr. BCC 002, art. 27 ; fiche, registre CR-3).
    # Art. 60, al. 2 : les crédits sur ressources affectées (ligne de financement, registre S89-3) sortent du 5° et du 6°, pas de l'art. 29 ;
    # un engagement par signature n'a pas de ligne de financement.
    par_part: dict = defaultdict(int)
    for r in lignes("""select coalesce(cr.tiers_id, es.tiers_id) as tiers_id, coalesce(cr.ligne_budget_id is not null, false) as affecte,
                              sum(case l.sens when 'D' then l.montant_cdf else -l.montant_cdf end) as s
                       from ligne_ecriture l join ecriture e on e.id = l.ecriture_id join journee_comptable jc on jc.id = e.journee_id join compte k on k.id = l.compte_id
                       left join credit cr on l.contrat_ref = 'credit:' || cr.id and cr.institution_id = e.institution_id
                       left join engagement_signature es on l.contrat_ref = 'engagement:' || es.reference and es.institution_id = e.institution_id
                       where e.institution_id = %s and jc.statut = 'fermee' and e.date_valeur <= %s
                         and (left(k.numero, 2) in ('30', '31', '32', '39') or left(k.numero, 2) = '00') and coalesce(cr.tiers_id, es.tiers_id) is not null
                       group by 1, 2""", (i, au)):
        par_part[(r["tiers_id"], bool(r["affecte"]))] += int(r["s"])
    encours: dict = defaultdict(int)
    for tid in {t for t, _ in par_part}:
        v = par_part.get((tid, False), 0) + par_part.get((tid, True), 0)
        if v > 0:
            encours[tid] = v
    encours_hors = {t: v for (t, a), v in par_part.items() if not a and v > 0}
    affectees = sum(v for (t, a), v in par_part.items() if a and v > 0)
    # Société de microfinance, entreprise de microcrédit : les filiales et participations qui sont des établissements de crédit sont hors du plafond
    # des apparentés (Instr. BCC 51, art. 2 et 13, al. 2)
    hors = [] if est_coopec(u) else ["filiale_ec"]
    apparentes = {r["id"] for r in lignes("select id from tiers where institution_id = %s and apparente is not null and apparente <> all(%s::text[])", (i, hors))}
    # B16 : « une seule signature » : les risques des clients liés par le contrôle s'additionnent (art. 28, al. 3)
    from .dossiers import groupe_signature
    groupes: dict = defaultdict(int)
    groupes_hors: dict = defaultdict(int)
    for tid, v in encours.items():
        groupes[groupe_signature(u, tid)[0]] += v
    for tid, v in encours_hors.items():
        groupes_hors[groupe_signature(u, tid)[0]] += v
    # B21 : dettes subordonnées à moins de cinq ans de leur échéance : 20 % de moins par an (art. 10) ; l'échéance se lit sur l'emprunt (S61)
    from .depots_terme import ajouter_mois
    decote = 0
    for e in lignes("""select e.montant, e.devise, e.date_emprunt, e.duree_mois,
                              coalesce((select sum(r.amortissement) from remboursement_emprunt r where r.emprunt_id = e.id and r.date_operation <= %s), 0) as amorti
                       from emprunt e where e.institution_id = %s and e.compte_emprunt like '1622%%' and e.date_emprunt <= %s""", (au, i, au)):
        annees = max((ajouter_mois(e["date_emprunt"], e["duree_mois"]) - au).days, 0) // 365
        if annees < 5:
            decote += round((int(e["montant"]) - int(e["amorti"])) * cours(e["devise"].strip(), au) * (5 - annees) * 20 / 100)
    # B15 : le plafond par signature vaut aussi pour les avoirs chez un correspondant (art. 28, al. 4 ; art. 29, al. 2) : comptes 53 et 56, additionnés
    # par banque quand le compte est celui d'un compte bancaire de l'institution (Banque Institution : 560, 530 ou 538, registre T393) ; un compte sans banque reste seul (registre T97).
    # Pour la faîtière, le même plus gros avoir sans les comptes marqués « Réseau » (registre T237). Art. 15 : une banque qui n'est pas congolaise pèse 100 %.
    banque_de = {r["numero"]: (r["banque_id"], r["congolaise"]) for r in
                 lignes("""select c.numero, cb.banque_id, b.congolaise from compte_bancaire cb join compte c on c.id = cb.compte_id join banque b on b.id = cb.banque_id
                           where cb.institution_id = %s and cb.supprime_le is null""", (i,))}
    reseau = {r["numero"] for r in lignes("select numero from compte where institution_id = %s and reseau", (i,))}
    par_banque: dict = defaultdict(int)
    hors_reseau: dict = defaultdict(int)
    etrangers = 0
    for k, v in s.items():
        if k.startswith(("53", "56")) and v > 0:
            b = banque_de.get(k)
            cle = b[0] if b else k
            par_banque[cle] += v
            if k not in reseau:
                hors_reseau[cle] += v
            if b and not b[1]:
                etrangers += v
    # Art. 15 : crédits à la clientèle après déduction des dépôts de garantie assortis d'une convention de fusion de compte en cas d'impayés (registre T318) :
    # ce qui reste engagé à la date, au cours du jour, au plus l'encours du crédit
    engage: dict = defaultdict(int)
    for g in lignes("""select g.credit_id, cr.devise,
                              g.montant - coalesce((select sum(x.montant) from garantie_liberation x where x.garantie_id = g.id and x.date_op <= %s), 0) as reste
                       from garantie g join credit cr on cr.id = g.credit_id
                       where cr.institution_id = %s and g.type = 'depot_garantie' and g.fusion_compte and g.ajoute_le <= %s""", (au, i, au)):
        if int(g["reste"]) > 0:
            engage[g["credit_id"]] += round(int(g["reste"]) * cours(g["devise"].strip(), au))
    fusion = 0
    if engage:
        du_credit = {r["contrat_ref"]: int(r["s"]) for r in
                     lignes("""select l.contrat_ref, sum(case l.sens when 'D' then l.montant_cdf else -l.montant_cdf end) as s
                               from ligne_ecriture l join ecriture e on e.id = l.ecriture_id join journee_comptable jc on jc.id = e.journee_id join compte k on k.id = l.compte_id
                               where e.institution_id = %s and jc.statut = 'fermee' and e.date_valeur <= %s and left(k.numero, 2) in ('30', '31', '32', '39')
                                 and l.contrat_ref = any(%s)
                               group by 1""", (i, au, [f"credit:{c}" for c in engage]))}
        fusion = sum(min(v, max(du_credit.get(f"credit:{c}", 0), 0)) for c, v in engage.items())
    return {"positions": positions, "groupes": dict(groupes), "groupesHors": dict(groupes_hors), "affectees": affectees,
            "apparentes": sum(v for k, v in encours.items() if k in apparentes), "decote": decote,
            "correspondant": max(par_banque.values(), default=0), "correspondantHorsReseau": max(hors_reseau.values(), default=0), "fusion": fusion, "etrangers": etrangers}


def de_l_institution(u, au: date, s: dict, resultat: int) -> dict:
    """Fonds propres de l'institution à la date, comme dans SN01 : décote des dettes subordonnées (art. 10) et, pour une société de microfinance ou
    une entreprise de microcrédit, déduction de la part des apparentés au-delà de 20 % (Instr. BCC 51, art. 13)"""
    e = elements(u, au, s)
    return fonds_propres(s, resultat, e["decote"], valeur("select profil from institution where id = %s", (u["institution_id"],)) or "", e["apparentes"])


def prudentiels(u, au: date) -> int:
    """Fonds propres prudentiels à la date, calculés sur la balance comme dans SN01 (art. 7 à 11) : les plafonds de crédit les lisent, pour que
    les données des ratios prudentiels respectent la piste d'audit (Instr. BCC 008, art. 12 ; registre T272)"""
    s, resultat, anterieurs = soldes(u, au, au.year, vidage=True)
    return de_l_institution(u, au, s, resultat + anterieurs)["prudentiels"]


def etat(u, p) -> dict:
    """Critère : Date de l'arrêté. La trésorerie est couverte (art. 15 : 0 % au lieu de 20 %) quand la fiche de l'institution déclare une police en cours
    à la date de l'arrêté (plan d'allègement, point 0.18 ; registre SN01-4)"""
    exiger(u)
    p = p if isinstance(p, dict) else {}
    try:
        au = date.fromisoformat(str(p.get("date") or ""))
    except ValueError:
        raise ErreurMetier("À remplir : Date de l'arrêté.")
    i = u["institution_id"]
    profil = valeur("select profil from institution where id = %s", (i,)) or ""
    assuree, pol = assurance(u, au)
    s, resultat, anterieurs = soldes(u, au, au.year, vidage=True)
    mv = mouvements_gestion(u, date(au.year, 1, 1), au, vidage=False)
    mv1 = mouvements_gestion(u, date(au.year - 1, 1, 1), date(au.year - 1, 12, 31), vidage=False)
    connexes = -sum(v for k, v in mv.items() if k.startswith(CONNEXES))
    produits_n1 = -sum(v for k, v in mv1.items() if k.startswith("7"))
    e = elements(u, au, s)
    x = calculer(profil, s, resultat + anterieurs, connexes, produits_n1, e["positions"], e["groupes"], e["apparentes"], cours("USD", au), assuree, e["decote"], e["correspondant"],
                 fusion=e["fusion"], etrangers=e["etrangers"], affectees=e["affectees"], encours_hors=e["groupesHors"])
    return {"date": au.isoformat(), "profil": profil, **x, "assuranceTresorerie": {"couverte": assuree, "assureur": (pol or {}).get("assureur") or "",
                                                                                "police": (pol or {}).get("police") or "", "echeance": (pol or {}).get("echeance") or ""}}


def surveiller(u, au: date) -> None:
    """Les limites d'exposition se surveillent de manière automatisée ; un dépassement donne une alerte, son traitement est tracé (Instr. BCC 008, art. 43
    et 49 ; registre T272) : à la fermeture de chaque journée, chaque norme applicable qui n'est pas respectée à cette date se note dans « Incidents et
    dépassements » ; une norme encore ouverte ne se note pas deux fois"""
    from .incidents import noter
    for n in etat(u, {"date": au.isoformat()})["normes"]:
        if n["applicable"] and n["respect"] is False:
            noter(u, f"Norme prudentielle non respectée : {n['libelle']} ({n['reference']})")
