"""S97 : Crédit > Liste rouge (manuel Microfina++, p. 119 et 120, captures « Gestion de la liste rouge »). Mêmes règles que web/src/donnees/api.ts
(listeRouge). Registre S97-1 à S97-4, CR-9.

« Rechercher le numéro du client, renseigner le motif ensuite cliquer sur [Ajouter] » ; « … sur [Retirer] pour confirmer l'opération ».
Effet (CR-9) : un client inscrit ne peut ni déposer une demande, ni être approuvé, ni recevoir une mise en place ni un déblocage. Une mise à l'index de la BCC s'inscrit
avec la référence de la décision ; pour une personne morale, ses dirigeants sont touchés aussi (Instr. BCC 13, art. 7 a et b). Elle ne se retire que sur la
décision de levée de la BCC (art. 11, al. 1 ; T284) ; un plan de remboursement ou un arrangement conclu entre parties en gèle l'exécution trois mois
(art. 11, al. 3 ; T285, T389). La BCC peut mettre à l'index d'office, sans requérant (art. 1er, a ; T390)."""
from datetime import date, timedelta

from .bd import ErreurMetier, executer, lignes, une, valeur
from psycopg.types.json import Jsonb

from .services import exiger, journee_courante, json_lu, titulaire
from .fuseau import jour_agence


def jour(u) -> date:
    j = journee_courante(u)
    return (date.fromisoformat(j["date"]) if isinstance(j["date"], str) else j["date"]) if j else jour_agence(u)


def inscription(tid: int) -> dict | None:
    return une("select * from liste_rouge where tiers_id = %s and retire_le is null", (tid,))


def plans(x: dict) -> list[date]:
    """Tous les plans de remboursement ou arrangements notés pour l'inscription, chacun gèle trois mois (registre T389)"""
    return [r["conclu_le"] for r in lignes("select conclu_le from liste_rouge_plan where liste_rouge_id = %s order by conclu_le, id", (x["id"],))] if x else []


def gel_jusquau(x: dict) -> date | None:
    """Dernier jour du gel de trois mois qu'ouvre le dernier plan de remboursement ou arrangement conclu entre parties : la veille du même jour trois mois
    plus tard (Instr. BCC 13, art. 11, al. 3 ; registres T285 et T389)"""
    from .engagements import plus_mois
    ps = plans(x) if x and x["reference_bcc"] else []
    return plus_mois(max(ps), 3) - timedelta(days=1) if ps else None


def gelee(x: dict, j: date) -> bool:
    """Le jour j tombe dans le gel d'un des plans notés : du jour du plan à la veille du même jour trois mois plus tard"""
    from .engagements import plus_mois
    return bool(x and x["reference_bcc"]) and any(p <= j < plus_mois(p, 3) for p in plans(x))


def bloquant(tid: int, j: date) -> dict | None:
    """L'inscription du client, ou celle de la personne morale indexée par la BCC dont il est dirigeant (fiche de l'entreprise) ou dont la décision le vise
    comme dirigeant ou associé (pièces notées à l'inscription, registre S97-4) : même pièce d'identité (Instr. BCC 13, art. 7 b). Une mise à l'index gelée
    ce jour-là par un plan de remboursement ne bloque pas (art. 11, al. 3)"""
    i = inscription(tid)
    if i and not gelee(i, j):
        return i
    return next((x for x in lignes("""select lr.* from liste_rouge lr join tiers_personne p on p.tiers_id = %s and p.piece_numero is not null and p.piece_numero <> ''
                  where lr.retire_le is null and lr.reference_bcc is not null
                  and (exists (select 1 from representant r where r.tiers_id = lr.tiers_id and r.role = 'dirigeant' and r.retire_le is null
                               and upper(trim(r.piece_numero)) = upper(trim(p.piece_numero)))
                       or exists (select 1 from jsonb_array_elements(lr.personnes_visees) x where upper(trim(x->>'piece')) = upper(trim(p.piece_numero))))
                  order by lr.id""", (tid,)) if not gelee(x, j)), None)


def index_bcc(tid: int, j: date) -> dict | None:
    """Mise à l'index de la BCC seulement (décision avec sa référence), du client ou de la personne morale dont il est dirigeant ou associé"""
    i = une("select * from liste_rouge where tiers_id = %s and retire_le is null and reference_bcc is not null", (tid,))
    if i and not gelee(i, j):
        return i
    b = bloquant(tid, j)
    return b if b and b["reference_bcc"] else None


def controler_ouverture(u, tid: int) -> None:
    """P4 (confrontation du 21/11/2026) : la mise à l'index suspend les services et facilités auprès de tous les organismes de crédit (Instr. BCC 13,
    art. 7 a ; loi 22/069, titre III, chap. IV) : pas d'ouverture de compte pour la personne frappée, ni pour le dirigeant ou l'associé d'une personne
    morale frappée (art. 7 b)"""
    i = index_bcc(tid, jour(u))
    if i:
        cible = "" if i["tiers_id"] == tid else f", comme dirigeant ou associé de {titulaire(i['tiers_id'])}"
        raise ErreurMetier(f"Mise à l'index de la BCC (décision {i['reference_bcc']}{cible}) : pas d'ouverture de compte (Instr. BCC 13, art. 7).")


def controler_service(u, tid: int, quoi: str) -> None:
    """Choix du porteur (04/12/2026, registre T396) : sur ses comptes déjà ouverts, la personne mise à l'index (ou le dirigeant ou l'associé d'une personne
    morale indexée) ne peut plus ordonner de virement ni placer un nouveau dépôt à terme ; dépôts et retraits de son épargne restent permis (Instr. BCC 13,
    art. 7 a et b ; loi 22/069, art. 70 ; Code civil, livre III, art. 508 : le dépôt est rendu dès que le déposant le réclame)"""
    i = index_bcc(tid, jour(u))
    if i:
        cible = "" if i["tiers_id"] == tid else f", comme dirigeant ou associé de {titulaire(i['tiers_id'])}"
        raise ErreurMetier(f"Mise à l'index de la BCC (décision {i['reference_bcc']}{cible}) : {quoi} refusé (Instr. BCC 13, art. 7).")


def controler(u, tid: int) -> None:
    """CR-9 : refus de la demande, de l'approbation, de la mise en place et du déblocage (T282), sauf pendant le gel (T285)"""
    i = bloquant(tid, jour(u))
    if i:
        quoi = f"mise à l'index, décision BCC {i['reference_bcc']} (Instr. BCC 13, art. 7)" if i["reference_bcc"] else f"motif : {i['motif']}"
        cible = "" if i["tiers_id"] == tid else f" ; dirigeant ou associé de {titulaire(i['tiers_id'])}"
        raise ErreurMetier(f"Client sur la liste rouge ({quoi}{cible}) : aucun crédit.")


def vue(x: dict) -> dict:
    g = gel_jusquau(x)
    return {"id": x["id"], "tiersId": x["tiers_id"], "membre": valeur("select numero from tiers where id = %s", (x["tiers_id"],)), "client": titulaire(x["tiers_id"]),
            "date": x["ajoute_le"].isoformat(), "motif": x["motif"], "referenceBcc": x["reference_bcc"] or "",
            "personnesVisees": json_lu(x["personnes_visees"]) or [], "bccOffice": x["bcc_office"], "requerantInstitution": x["requerant_institution"], "requerant": x["requerant"] or "",
            "leveeReference": x["levee_reference"] or "", "leveeLe": x["levee_le"].isoformat() if x["levee_le"] else "",
            "planConcluLe": x["plan_conclu_le"].isoformat() if x["plan_conclu_le"] else "", "gelJusquau": g.isoformat() if g else ""}


def lister(u) -> list[dict]:
    exiger(u)
    return [vue(x) for x in lignes("select * from liste_rouge where institution_id = %s and retire_le is null order by ajoute_le desc, id desc", (u["institution_id"],))]


def texte(p, k) -> str:
    v = (p or {}).get(k)
    return v.strip() if isinstance(v, str) else ""


def tiers_de(u, p) -> int:
    tid = (p or {}).get("tiersId")
    if not isinstance(tid, int) or isinstance(tid, bool) or not valeur("select 1 from tiers where id = %s and institution_id = %s", (tid, u["institution_id"])):
        raise ErreurMetier("À remplir : N° Client.")
    return tid


def personnes_visees(p) -> list[dict]:
    """Dirigeants et associés que la décision de mise à l'index d'une personne morale vise (Instr. BCC 13, art. 7 b) : nom et numéro de pièce"""
    out = []
    for x in (p or {}).get("personnesVisees") or []:
        nom, piece = str((x or {}).get("nom") or "").strip(), str((x or {}).get("piece") or "").strip()
        if not nom and not piece:
            continue
        if not nom or not piece:
            raise ErreurMetier("Dirigeants et associés visés : un nom et un numéro de pièce par ligne.")
        out.append({"nom": nom, "piece": piece})
    return out


def ajouter(u, p) -> list[dict]:
    exiger(u)
    tid, motif = tiers_de(u, p), texte(p, "motif")
    if not motif:
        raise ErreurMetier("À remplir : Motif.")
    if inscription(tid):
        raise ErreurMetier("Ce client est déjà sur la liste rouge.")
    ref = texte(p, "referenceBcc") or None
    visees = personnes_visees(p)
    if visees and not ref:
        raise ErreurMetier("Dirigeants et associés visés : seulement pour une mise à l'index de la BCC (Réf. décision BCC).")
    # Organisme requérant de la mise à l'index : à informer d'un crédit reçu en faveur de la personne (Instr. BCC 13, art. 8 ; registre T283). La BCC
    # peut aussi mettre à l'index d'office, sans requérant (art. 1er, a ; registre T390)
    office = bool(ref) and (p or {}).get("bccOffice") is True
    req_inst = bool(ref) and not office and (p or {}).get("requerantInstitution") is True
    requerant = texte(p, "requerant") if ref and not office and not req_inst else ""
    if ref and not office and not req_inst and not requerant:
        raise ErreurMetier("À remplir : Organisme requérant (Instr. BCC 13, art. 8).")
    executer("""insert into liste_rouge (institution_id, tiers_id, motif, reference_bcc, ajoute_le, ajoute_par, personnes_visees, requerant_institution, requerant, bcc_office)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""", (u["institution_id"], tid, motif, ref, jour(u), u["id"], Jsonb(visees), req_inst, requerant or None, office))
    return lister(u)


def retirer(u, p) -> list[dict]:
    exiger(u)
    tid, motif = tiers_de(u, p), texte(p, "motif")
    if not motif:
        raise ErreurMetier("À remplir : Motif.")
    i = inscription(tid)
    if not i:
        raise ErreurMetier("Ce client n'est pas sur la liste rouge.")
    ref, le = None, None
    if i["reference_bcc"]:                          # la BCC lève la mesure, d'office ou à la demande du requérant (Instr. BCC 13, art. 11, al. 1 ; T284)
        ref, le = texte(p, "leveeReference"), date_lue(p, "leveeLe")
        if not ref or not le or le > jour(u) or le < i["ajoute_le"]:
            raise ErreurMetier("À remplir : référence et date de la décision de levée de la BCC (Instr. BCC 13, art. 11).")
    executer("update liste_rouge set retire_le = %s, retire_par = %s, motif_retrait = %s, levee_reference = %s, levee_le = %s where id = %s",
             (jour(u), u["id"], motif, ref, le, i["id"]))
    return lister(u)


def date_lue(p, k) -> date | None:
    try:
        return date.fromisoformat(texte(p, k))
    except ValueError:
        return None


def noter_plan(u, p) -> list[dict]:
    """Plan de remboursement ou arrangement particulier conclu entre parties : l'exécution de la mise à l'index est gelée trois mois (Instr. BCC 13,
    art. 11, al. 3 ; registre T285). Chaque plan se garde et ouvre ses trois mois ; un nouveau plan n'efface pas le gel du précédent (registre T389)"""
    exiger(u)
    tid = tiers_de(u, p)
    i = inscription(tid)
    if not i or not i["reference_bcc"]:
        raise ErreurMetier("Plan de remboursement : seulement pour une mise à l'index de la BCC.")
    le = date_lue(p, "planConcluLe")
    if not le or le > jour(u) or le < i["ajoute_le"]:
        raise ErreurMetier("À remplir : Plan ou arrangement conclu le (Instr. BCC 13, art. 11).")
    executer("insert into liste_rouge_plan (liste_rouge_id, conclu_le, note_le, note_par) values (%s, %s, %s, %s)", (i["id"], le, jour(u), u["id"]))
    executer("update liste_rouge set plan_conclu_le = greatest(plan_conclu_le, %s) where id = %s", (le, i["id"]))
    return lister(u)
