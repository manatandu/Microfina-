"""Écart E26 (docs/reglementaire/ECARTS-2026-11-15.md) : Client > Conformité > Centrale des risques. Écran imposé par les textes, absent de Microfina++.
Instr. BCC 05, annexe I (règlement de la Centrale des risques) : art. 1 et 5, tout concours par décaissement ou par signature ; art. 4, 2°, l'octroi et tout
remboursement enregistrés sans délai ; art. 6, un client à encours nul reste déclaré trois ans, puis peut être radié ; art. 7, toute modification et tout
événement significatif (dirigeants, adresse…) pendant le remboursement ; art. 10, déclaration en temps réel. Art. 1er, 3e et 4e tirets : les sûretés et
les informations négatives, dont les échéances impayées (art. 3, 8° ; Instr. BCC 003, art. 6). Art. 4, 2° et art. 3, 6° : le crédit autorisé, dès
l'accord ferme et définitif (visa du service financier). Art. 7, al. 1 : l'annulation d'un remboursement déjà déclaré se déclare comme modification.
Instr. BCC 13, art. 2 a et Instr. BCC 003, art. 7 : le crédit douteux, dès le 31e jour de retard. Instr. BCC 13, art. 8 : un crédit reçu en faveur d'une
personne mise à l'index à la demande d'un autre organisme, à porter concomitamment à la connaissance de la personne et du requérant.
Registre CR-10, E26-1 à E26-3, T274, T276 à T278, T281, T283.
Mêmes règles que web/src/donnees/api.ts (centraleRisques)."""
import re
from datetime import date, timedelta

from .cloison import visibles
from .bd import ErreurMetier, executer, lignes, une, valeur
from .services import exiger, journee_courante, json_lu, titulaire
from .fuseau import jour_agence

TYPES = {"octroi": "Octroi de crédit", "remboursement": "Remboursement", "engagement": "Engagement par signature", "modification": "Client modifié",
         "passage_en_perte": "Passage en perte", "radiation": "Radiation (encours nul depuis trois ans)", "prorogation": "Crédit prorogé",
         "contentieux": "Crédit contentieux", "fin_engagement": "Fin d'engagement par signature", "impaye": "Échéance impayée",
         "garantie": "Garantie constituée", "liberation_garantie": "Garantie libérée", "nantissement": "Nantissement de matériel",
         "liberation_nantissement": "Nantissement libéré", "blocage_garantie": "Épargne bloquée en garantie", "autorisation": "Crédit autorisé",
         "annulation_remboursement": "Remboursement annulé", "douteux": "Crédit douteux", "credit_recu_index": "Crédit reçu, personne mise à l'index"}


def plus_trois_ans(d: date) -> date:
    try:
        return d.replace(year=d.year + 3)
    except ValueError:
        return d.replace(year=d.year + 3, day=28)


def radiations(i: int, au: date) -> list[dict]:
    """Art. 6 et art. 3, 9° : clients à encours nul depuis au moins trois ans, sans nouvel engagement. Tous leurs crédits sont soldés (un crédit passé en
    perte garde son encours) et tous leurs engagements par signature ont pris fin ; le délai court du dernier remboursement ou de la dernière fin
    d'engagement (registre T277). Un crédit autorisé (visa du service financier) et pas encore débloqué est un nouvel engagement : pas de radiation
    (art. 3, 6° ; registre T391)"""
    out = []
    for r in lignes("""select c.tiers_id, greatest(max(rb.fin), (select max(coalesce(e.cloture_le, e.date_fin)) from engagement_signature e where e.tiers_id = c.tiers_id)) as fin
                       from credit c left join lateral (select max(r.date_reglement) as fin from remboursement r where r.credit_id = c.id) rb on true
                       where c.institution_id = %s and c.debloque_le is not null group by c.tiers_id
                       having bool_and(c.statut = 'solde') and max(rb.fin) is not null
                       and not exists (select 1 from engagement_signature e where e.tiers_id = c.tiers_id and e.cloture_le is null)
                       and not exists (select 1 from credit x join visa_credit v on v.credit_id = x.id and v.niveau = 'service_financier' and v.avis = 'accepte'
                                       where x.tiers_id = c.tiers_id and x.debloque_le is null)""", (i,)):
        d = plus_trois_ans(r["fin"])
        if d <= au:
            out.append({"type": "radiation", "objet": r["tiers_id"], "d": d, "tiers": r["tiers_id"], "ref": "", "montant": None, "devise": ""})
    return out


def impayes(i: int, du: date, au: date, credit_id: int | None = None) -> list[dict]:
    """Instr. BCC 05, annexe I, art. 3, 3° et 8° ; Instr. BCC 003, art. 6 : une échéance que les paiements réguliers faits au plus tard à sa date (capital
    hors anticipation, intérêts) ne couvrent pas est impayée dès le lendemain. Crédit prorogé : la date de l'échéancier initial quand elle précède la
    prorogation. Rien après le passage en perte. L'échéance se repère par crédit × 10000 + rang"""
    from .remboursements import charger_etats
    cs = lignes("select * from credit where institution_id = %s and debloque_le is not null and debloque_le <= %s" + (" and id = %s" if credit_id else ""),
                (i, au, credit_id) if credit_id else (i, au))
    if not cs:
        return []
    ch = charger_etats([c["id"] for c in cs])
    prs = {}
    for x in lignes("select credit_id, date_prorogation, echeancier_initial from credit_prorogation where credit_id = any(%s) order by date_prorogation, id", ([c["id"] for c in cs],)):
        prs.setdefault(x["credit_id"], x)                                # la première prorogation : l'échéancier d'avant toute prorogation
    out = []
    for c in cs:
        rb = [json_lu(r["repartition"]) | {"_d": r["date_reglement"]} for r in ch["remboursements"].get(c["id"], [])]
        pr = prs.get(c["id"])
        initial = {e["rang"]: date.fromisoformat(e["date"]) for e in json_lu(pr["echeancier_initial"])} if pr else {}
        cumul = 0
        for e in ch["echeances"].get(c["id"], []):
            cumul += e["capital"] + e["interet"]
            due = initial[e["rang"]] if e["rang"] in initial and initial[e["rang"]] < pr["date_prorogation"] else e["date_due"]
            d = due + timedelta(days=1)
            if not du <= d <= au or (c["radie_le"] and c["radie_le"] < d):
                continue
            reg = sum(int(r.get("capital") or 0) - int(r.get("capitalAnticipe") or 0) + int(r.get("interet") or 0) for r in rb if r["_d"] <= due)
            if reg < cumul:
                out.append({"type": "impaye", "objet": c["id"] * 10000 + e["rang"], "d": d, "tiers": c["tiers_id"], "ref": c["numero"],
                            "montant": min(e["capital"] + e["interet"], cumul - reg), "devise": c["devise"].strip()})
    return out


DECLARE = """exists (select 1 from declaration_risque d where d.institution_id = c.institution_id and d.type_evenement = 'remboursement'
                                    and d.objet_id = ra.id)"""   # seul un remboursement déjà déclaré laisse une erreur à la Centrale (art. 7, al. 1 ; T278)
def douteux(i: int, du: date, au: date, credit_id: int | None = None) -> list[dict]:
    """Instr. BCC 13, art. 2 a ; Instr. BCC 003, art. 7 : le crédit en souffrance dont le recouvrement est incertain, douteux dès le 31e jour de retard,
    se déclare à la BCC. Retard compté comme la balance âgée (remboursements.etat : la plus ancienne échéance que les paiements réguliers ne couvrent
    pas) ; crédit prorogé : aussi sur l'échéancier initial (art. 12). Une déclaration par crédit, au premier jour où il l'est ; rien s'il est soldé ou
    passé en perte avant. Les jours candidats sont les dates d'échéance plus 31 jours (registre T281)"""
    from .remboursements import charger_etats
    cs = lignes("select * from credit where institution_id = %s and debloque_le is not null and debloque_le <= %s" + (" and id = %s" if credit_id else ""),
                (i, au, credit_id) if credit_id else (i, au))
    if not cs:
        return []
    ch = charger_etats([c["id"] for c in cs])
    prs = {}
    for x in lignes("select credit_id, echeancier_initial from credit_prorogation where credit_id = any(%s) order by date_prorogation, id", ([c["id"] for c in cs],)):
        prs.setdefault(x["credit_id"], x)                                # la première prorogation : l'échéancier d'avant toute prorogation
    out = []
    for c in cs:
        rb = [(r["date_reglement"], json_lu(r["repartition"])) for r in ch["remboursements"].get(c["id"], [])]
        courant = [(e["date_due"], e["capital"] + e["interet"]) for e in ch["echeances"].get(c["id"], [])]
        initial = [(date.fromisoformat(e["date"]), e["capital"] + e["interet"]) for e in sorted(json_lu(prs[c["id"]]["echeancier_initial"]), key=lambda e: e["rang"])] \
            if c["id"] in prs else []

        def retard(d: date, plan: list) -> int:
            reg, cumul = sum(int(x.get("capital") or 0) - int(x.get("capitalAnticipe") or 0) + int(x.get("interet") or 0) for dr, x in rb if dr <= d), 0
            for due, m in plan:
                cumul += m
                if cumul > reg:
                    return (d - due).days if due < d else 0
            return 0
        for d in sorted({due + timedelta(days=31) for due, _ in courant + initial}):
            restant = c["montant"] - sum(int(x.get("capital") or 0) for dr, x in rb if dr <= d)
            if d > au or (c["radie_le"] and c["radie_le"] < d) or restant <= 0:
                break
            if max(retard(d, courant), retard(d, initial)) >= 31:
                if d >= du:
                    out.append({"type": "douteux", "objet": c["id"], "d": d, "tiers": c["tiers_id"], "ref": c["numero"], "montant": restant, "devise": c["devise"].strip()})
                break
    return out


VISE = "join visa_credit v on v.credit_id = c.id and v.niveau = 'service_financier' and v.avis = 'accepte'"   # sûreté d'un crédit autorisé (T274)
EPARGNE = """b.motif in ('Épargne obligatoire du crédit ' || c.numero, 'Fonds de solidarité du crédit ' || c.numero)
             and b.id = (select min(x.id) from blocage x where x.garantie_de = c.id and x.motif = b.motif)"""
# Instr. BCC 13, art. 8 (registre T283) : la personne du compte est, le jour de l'écriture (jour du retrait compris), mise à l'index par la BCC à la demande d'un autre organisme,
# elle-même ou comme dirigeant ou associé reconnu par sa pièce (comme liste_rouge.bloquant). La ligne au crédit se repère par écriture × 100000 + rang
INDEX = """exists (select 1 from liste_rouge lr where lr.institution_id = cd.institution_id and lr.reference_bcc is not null and not lr.requerant_institution
                   and lr.ajoute_le <= e.date_valeur and (lr.retire_le is null or lr.retire_le >= e.date_valeur)
                   and not exists (select 1 from liste_rouge_plan pl where pl.liste_rouge_id = lr.id           -- hors gel de chaque plan noté (art. 11, al. 3 ; T285, T389)
                                   and e.date_valeur >= pl.conclu_le and e.date_valeur < (pl.conclu_le + interval '3 months')::date)
                   and (lr.tiers_id = cd.tiers_id
                        or exists (select 1 from tiers_personne p where p.tiers_id = cd.tiers_id and p.piece_numero is not null and p.piece_numero <> ''
                                   and (exists (select 1 from representant r where r.tiers_id = lr.tiers_id and r.role = 'dirigeant' and r.retire_le is null
                                                and upper(trim(r.piece_numero)) = upper(trim(p.piece_numero)))
                                        or exists (select 1 from jsonb_array_elements(lr.personnes_visees) x where upper(trim(x->>'piece')) = upper(trim(p.piece_numero)))))))"""
RECU = "ligne_ecriture l join ecriture e on e.id = l.ecriture_id join compte_depot cd on l.contrat_ref = 'depot:' || cd.id"
ENGAGEMENT = """b.compte_id = e.compte_garanti_id and b.motif = 'Garantie de l''engagement par signature ' || e.reference
                and b.id = (select min(x.id) from blocage x where x.compte_id = e.compte_garanti_id and x.motif = b.motif)"""


def evenements(u: dict, du: str, au: str, statut: str = "") -> list[dict]:
    exiger(u)
    for v, nom in ((du, "Du"), (au, "Au")):
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", v or ""):
            raise ErreurMetier(f"À remplir : {nom}.")
    if statut not in ("", "a_declarer", "declare"):
        raise ErreurMetier("Statut inconnu.")
    i = u["institution_id"]
    p = {"i": i, "du": du, "au": au}
    j = journee_courante(u)
    jour = date.fromisoformat(j["date"]) if j else jour_agence(u)
    rows = lignes(f"""
      select 'octroi' as type, c.id as objet, c.debloque_le as d, c.tiers_id as tiers, c.numero as ref, c.montant, trim(c.devise) as devise
        from credit c where c.institution_id = %(i)s and c.debloque_le between %(du)s and %(au)s
      union all
      select 'autorisation', c.id, jour_agence(v.le), c.tiers_id, c.numero, c.montant, trim(c.devise)
        from credit c {VISE} where c.institution_id = %(i)s and jour_agence(v.le) between %(du)s and %(au)s
      union all
      select 'remboursement', r.id, r.date_reglement, c.tiers_id, c.numero, r.montant, trim(c.devise)
        from remboursement r join credit c on c.id = r.credit_id where c.institution_id = %(i)s and r.date_reglement between %(du)s and %(au)s
      union all
      select 'engagement', e.id, e.date_debut, e.tiers_id, e.reference, e.montant, trim(e.devise)
        from engagement_signature e where e.institution_id = %(i)s and e.date_debut between %(du)s and %(au)s
      union all
      select 'annulation_remboursement', ra.id, ra.annule_le, c.tiers_id, c.numero, ra.montant, trim(c.devise)
        from remboursement_annule ra join credit c on c.id = ra.credit_id where c.institution_id = %(i)s and ra.annule_le between %(du)s and %(au)s and {DECLARE}
      union all
      select 'modification', m.id, jour_agence(m.valide_le), t.id, '', null, null from tiers_modification m join tiers t on t.id = m.tiers_id
        where t.institution_id = %(i)s and jour_agence(m.valide_le) between %(du)s and %(au)s
        and (exists (select 1 from credit c where c.tiers_id = t.id and c.debloque_le <= jour_agence(m.valide_le)          -- en cours à la date de la modification (art. 7 ; T279)
                     and (c.statut = 'debloque'
                          or c.statut = 'solde' and (select max(r.date_reglement) from remboursement r where r.credit_id = c.id) >= jour_agence(m.valide_le)
                          or c.statut = 'passe_en_perte' and c.radie_le >= jour_agence(m.valide_le)))
             or exists (select 1 from engagement_signature e where e.tiers_id = t.id and jour_agence(m.valide_le) between e.date_debut and e.date_fin))
      union all
      select 'passage_en_perte', pc.id, pc.date_operation, c.tiers_id, c.numero, pc.capital_restant, trim(c.devise)
        from provision_credit pc join credit c on c.id = pc.credit_id where pc.institution_id = %(i)s and pc.nature = 'radiation'
        and pc.date_operation between %(du)s and %(au)s
      union all
      select 'prorogation', pr.id, pr.date_prorogation, c.tiers_id, c.numero, null, trim(c.devise)
        from credit_prorogation pr join credit c on c.id = pr.credit_id where c.institution_id = %(i)s and pr.date_prorogation between %(du)s and %(au)s
      union all
      select 'contentieux', ct.id, ct.ouvert_le, c.tiers_id, c.numero, null, trim(c.devise)
        from credit_contentieux ct join credit c on c.id = ct.credit_id where c.institution_id = %(i)s and ct.ouvert_le between %(du)s and %(au)s
      union all
      select 'fin_engagement', e.id, e.cloture_le, e.tiers_id, e.reference, e.montant, trim(e.devise)
        from engagement_signature e where e.institution_id = %(i)s and e.cloture_le between %(du)s and %(au)s
      union all
      select 'garantie', g.id, greatest(g.ajoute_le, jour_agence(v.le)), c.tiers_id, c.numero, g.montant, trim(c.devise)
        from garantie g join credit c on c.id = g.credit_id {VISE} where c.institution_id = %(i)s and greatest(g.ajoute_le, jour_agence(v.le)) between %(du)s and %(au)s
      union all
      select 'liberation_garantie', gl.id, gl.date_op, c.tiers_id, c.numero, gl.montant, trim(c.devise)
        from garantie_liberation gl join garantie g on g.id = gl.garantie_id join credit c on c.id = g.credit_id
        where c.institution_id = %(i)s and gl.date_op between %(du)s and %(au)s
      union all
      select 'nantissement', n.id, greatest(n.ajoute_le, jour_agence(v.le)), c.tiers_id, c.numero, n.montant, trim(c.devise)
        from nantissement_materiel n join credit c on c.id = n.credit_id {VISE} where c.institution_id = %(i)s and greatest(n.ajoute_le, jour_agence(v.le)) between %(du)s and %(au)s
      union all
      select 'liberation_nantissement', n.id, n.libere_le, c.tiers_id, c.numero, n.montant, trim(c.devise)
        from nantissement_materiel n join credit c on c.id = n.credit_id where c.institution_id = %(i)s and n.libere_le between %(du)s and %(au)s
      union all
      select 'blocage_garantie', b.id, c.debloque_le, c.tiers_id, c.numero, b.montant, trim(c.devise)
        from blocage b join credit c on c.id = b.garantie_de where c.institution_id = %(i)s and c.debloque_le between %(du)s and %(au)s and {EPARGNE}
      union all
      select 'blocage_garantie', b.id, e.date_debut, e.tiers_id, e.reference, b.montant, trim(e.devise)
        from engagement_signature e join blocage b on {ENGAGEMENT} where e.institution_id = %(i)s and e.date_debut between %(du)s and %(au)s
      union all
      select 'credit_recu_index', l.ecriture_id * 100000 + l.rang, e.date_valeur, cd.tiers_id, cd.numero, l.montant_devise, trim(l.devise)
        from {RECU} where cd.institution_id = %(i)s and l.sens = 'C' and e.date_valeur between %(du)s and %(au)s and {INDEX}
      order by 3, 1, 2""", p)
    rows += impayes(i, date.fromisoformat(du), min(date.fromisoformat(au), jour))   # échéance impayée : le lendemain de sa date, jusqu'à la journée
    rows += douteux(i, date.fromisoformat(du), min(date.fromisoformat(au), jour))   # crédit douteux : au 31e jour de retard, jusqu'à la journée
    rows += [x for x in radiations(i, date.fromisoformat(au)) if x["d"] >= date.fromisoformat(du)]
    rows = visibles(u, rows, "tiers")                              # ses membres (registre T213)
    sortie = []
    for r in sorted(rows, key=lambda x: (x["d"], x["type"], x["objet"])):
        dc = une("select declare_le, reference from declaration_risque where institution_id = %s and type_evenement = %s and objet_id = %s", (i, r["type"], r["objet"]))
        if statut == "declare" and not dc or statut == "a_declarer" and dc:
            continue
        libelle = TYPES[r["type"]]
        if r["type"] == "remboursement" and valeur("""select c.statut = 'solde' and not exists (select 1 from remboursement x where x.credit_id = r.credit_id and (x.date_reglement, x.id) > (r.date_reglement, r.id))
                                                     from remboursement r join credit c on c.id = r.credit_id where r.id = %s""", (r["objet"],)):
            libelle = "Remboursement total"
        sortie.append({"type": r["type"], "typeLibelle": libelle, "objetId": r["objet"], "date": r["d"].isoformat(),
                       # radiation facultative (« peuvent les radier », art. 6 ; T277) ; crédit douteux : aucun délai fixé (Instr. BCC 13, art. 2 a ; T281)
                       "enRetard": not dc and jour > r["d"] and r["type"] not in ("radiation", "douteux"),
                       "tiersId": r["tiers"], "membre": valeur("select numero from tiers where id = %s", (r["tiers"],)), "client": titulaire(r["tiers"]),
                       "reference": r["ref"] or "", "montant": r["montant"], "devise": r["devise"] or "",
                       "declareLe": dc["declare_le"].isoformat() if dc else "", "referenceDeclaration": dc["reference"] if dc else ""})
    return sortie


DATES = {"octroi": "select c.debloque_le from credit c where c.id = %(o)s and c.institution_id = %(i)s",
         "autorisation": f"select jour_agence(v.le) from credit c {VISE} where c.id = %(o)s and c.institution_id = %(i)s",
         "annulation_remboursement": f"""select ra.annule_le from remboursement_annule ra join credit c on c.id = ra.credit_id
                                        where ra.id = %(o)s and c.institution_id = %(i)s and {DECLARE}""",
         "remboursement": "select r.date_reglement from remboursement r join credit c on c.id = r.credit_id where r.id = %(o)s and c.institution_id = %(i)s",
         "engagement": "select date_debut from engagement_signature where id = %(o)s and institution_id = %(i)s",
         "modification": "select jour_agence(m.valide_le) from tiers_modification m join tiers t on t.id = m.tiers_id where m.id = %(o)s and t.institution_id = %(i)s",
         "passage_en_perte": "select date_operation from provision_credit where id = %(o)s and institution_id = %(i)s and nature = 'radiation'",
         "prorogation": "select pr.date_prorogation from credit_prorogation pr join credit c on c.id = pr.credit_id where pr.id = %(o)s and c.institution_id = %(i)s",
         "contentieux": "select ct.ouvert_le from credit_contentieux ct join credit c on c.id = ct.credit_id where ct.id = %(o)s and c.institution_id = %(i)s",
         "fin_engagement": "select cloture_le from engagement_signature where id = %(o)s and institution_id = %(i)s",
         "garantie": f"select greatest(g.ajoute_le, jour_agence(v.le)) from garantie g join credit c on c.id = g.credit_id {VISE} where g.id = %(o)s and c.institution_id = %(i)s",
         "liberation_garantie": """select gl.date_op from garantie_liberation gl join garantie g on g.id = gl.garantie_id join credit c on c.id = g.credit_id
                                   where gl.id = %(o)s and c.institution_id = %(i)s""",
         "nantissement": f"""select greatest(n.ajoute_le, jour_agence(v.le)) from nantissement_materiel n join credit c on c.id = n.credit_id {VISE}
                            where n.id = %(o)s and c.institution_id = %(i)s""",
         "liberation_nantissement": "select n.libere_le from nantissement_materiel n join credit c on c.id = n.credit_id where n.id = %(o)s and c.institution_id = %(i)s",
         "credit_recu_index": f"""select e.date_valeur from {RECU} where l.ecriture_id = %(o)s::bigint / 100000 and l.rang = mod(%(o)s::bigint, 100000)
                                 and cd.institution_id = %(i)s and l.sens = 'C' and {INDEX}""",
         "blocage_garantie": f"""select coalesce((select c.debloque_le from blocage b join credit c on c.id = b.garantie_de where b.id = %(o)s and c.institution_id = %(i)s and {EPARGNE}),
                                                 (select e.date_debut from blocage b join engagement_signature e on {ENGAGEMENT} where b.id = %(o)s and e.institution_id = %(i)s))"""}


def declarer(u: dict, d: dict) -> list[dict]:
    """Note la déclaration faite par le préposé à la Centrale des risques : date et référence, pour les événements choisis (art. 10 et 11)"""
    exiger(u)
    d = d if isinstance(d, dict) else {}
    ev = d.get("evenements")
    if not isinstance(ev, list) or not ev:
        raise ErreurMetier("Choisir au moins un événement à déclarer.")
    date_, ref = str(d.get("date") or "").strip(), str(d.get("reference") or "").strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_) or not ref:
        raise ErreurMetier("À remplir : date et référence de la déclaration.")
    j = journee_courante(u)
    if j and date_ > str(j["date"]):
        raise ErreurMetier("La date de la déclaration ne peut pas dépasser la journée ouverte.")
    for x in ev:
        type_, oid = (x or {}).get("type"), (x or {}).get("objetId")
        if type_ not in TYPES or not isinstance(oid, int):
            raise ErreurMetier("Événement inconnu.")
        if type_ in ("radiation", "impaye", "douteux"):
            r = next((y for y in (radiations(u["institution_id"], date.fromisoformat(date_)) if type_ == "radiation" else
                                  impayes(u["institution_id"], date.min, date.fromisoformat(date_), oid // 10000) if type_ == "impaye" else
                                  douteux(u["institution_id"], date.min, date.fromisoformat(date_), oid)) if y["objet"] == oid), None)
            de = r["d"] if r else None
        else:
            de = valeur(DATES[type_], {"o": oid, "i": u["institution_id"]})
        if not de:
            raise ErreurMetier("Événement inconnu.")
        if date_ < de.isoformat():
            raise ErreurMetier("La déclaration précède l'événement.")
        if valeur("select 1 from declaration_risque where institution_id = %s and type_evenement = %s and objet_id = %s", (u["institution_id"], type_, oid)):
            raise ErreurMetier("Événement déjà déclaré.")
        executer("""insert into declaration_risque (institution_id, type_evenement, objet_id, date_evenement, declare_le, reference, declare_par)
                    values (%s, %s, %s, %s, %s, %s, %s)""", (u["institution_id"], type_, oid, de, date_, ref, u["id"]))
    return [{"type": x["type"], "objetId": x["objetId"]} for x in ev]
