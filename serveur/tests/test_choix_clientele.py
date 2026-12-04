"""Choix du porteur q04, q20, q21, q30, q32, q33 et q34 (04/12/2026), par HTTP. Mêmes aides que test_tranche."""
from datetime import date

import pytest

from tests.test_tranche import (C, DECISION, H, PNG, REP, T, billets, clients, cle, credit_vise, graine, ident, journee, lignes_bd,  # noqa: F401
                                PRODUIT)

pytestmark = pytest.mark.django_db(transaction=False)


def refus(c, route, corps=None):
    r = c.post(route, corps or {}, **H)
    assert r.status_code in (403, 422), r.content
    return r.json()["message"]


def test_q04_infraction_blanchiment(clients, journee):
    """Instr. BCC 52, art. 24 et 25 : le client concerné par une infraction de blanchiment, sur une décision judiciaire (poursuite ou condamnation),
    se déclare à la CIP/SRLBC-FTP ; l'art. 25 ne fixe pas de délai"""
    agent, chef = clients["agent"], clients["chef"]
    k = T("0412-000318")
    I = f"/api/conformite/cip/infractions/{k}"
    assert refus(agent, I) == "À remplir : Décision judiciaire du, Nature, Référence."
    b = {"decisionLe": "2026-10-20", "nature": "poursuite", "reference": "RMP 12/2026"}
    assert refus(agent, I, {**b, "decisionLe": "2026-11-06"}) == "La date de la décision ne peut pas dépasser la journée ouverte."
    assert clients["caisse"].post(I, b, **H).status_code == 403
    x = agent.post(I, b, **H).json()
    assert (x["decisionLe"], x["nature"], x["reference"]) == ("2026-10-20", "poursuite", "RMP 12/2026")
    assert refus(agent, I, b) == "Cette décision est déjà notée pour ce client."
    assert agent.get(f"/api/tiers/{k}", **H).json()["infraction"]["reference"] == "RMP 12/2026"
    from noyau.bd import executer
    executer("update infraction_blanchiment set notee_le = '2026-11-05 10:00+01'")       # datée du jour où elle est notée
    ev = [e for e in chef.get("/api/conformite/cip?du=2026-11-01&au=2026-11-30", **H).json() if e["type"] == "infraction_blanchiment"]
    assert len(ev) == 1 and (ev[0]["typeLibelle"], ev[0]["echeance"], ev[0]["enRetard"], ev[0]["mesure"]) == \
        ("Infraction de blanchiment ou de financement du terrorisme", "", False, "Poursuite : RMP 12/2026 du 20/10/2026")
    assert chef.post("/api/conformite/cip/declarations", {"evenements": [{"type": "infraction_blanchiment", "objetId": ev[0]["objetId"]}], "date": "2026-11-05",
                                                         "reference": "CIP-LBC-1"}, **H).status_code == 200
    # une condamnation peut suivre la poursuite
    assert agent.post(I, {**b, "nature": "condamnation", "reference": "RP 40/2026"}, **H).json()["nature"] == "condamnation"


def test_q20_lecture_du_contrat(clients, journee):
    """Instr. BCC 40, art. 14, al. 1 : au moins quatre jours calendaires pour lire le contrat avant le déblocage, sauf renouvellement du crédit consenti au
    même client dans des conditions similaires"""
    from noyau.bd import executer
    from noyau.deblocage import controler_lecture, renouvellement
    caisse, s = clients["caisse"], journee[1]
    cid = credit_vise(clients)
    executer("update credit set contrat_remis_le = null where id = %s", (cid,))
    d = caisse.get(f"/api/credit/deblocage/{cid}", **H).json()
    assert (d["contratRemisLe"], d["renouvellement"]) == ("", False)
    net = d["retenues"]["net"]
    cp, _ = billets(caisse.get(f"/api/caisses/{s['id']}/theorique?devise=CDF", **H).json(), net)
    G = f"/api/guichet/deblocage/{cid}"
    assert refus(caisse, G, {"cle": cle(), "coupures": cp}) == "À remplir : Contrat remis le (Instr. BCC 40, art. 14)."
    R = f"/api/credit/deblocage/{cid}/contrat-remis"
    assert refus(caisse, R) == "À remplir : Contrat remis le."
    assert refus(caisse, R, {"remisLe": "2026-11-06"}) == "La date de remise ne peut pas dépasser la journée ouverte."
    assert refus(caisse, R, {"remisLe": "2026-11-04"}) == "Le contrat ne peut pas être remis avant la décision du crédit."
    assert clients["agent"].post(R, {"remisLe": "2026-11-05"}, **H).status_code == 403
    assert caisse.post(R, {"remisLe": "2026-11-05"}, **H).json()["contratRemisLe"] == "2026-11-05"
    assert refus(caisse, G, {"cle": cle(), "coupures": cp}) == \
        "Quatre jours calendaires pour lire le contrat : déblocage à partir du 09/11/2026 (Instr. BCC 40, art. 14)."
    executer("update credit set contrat_remis_le = '2026-11-01' where id = %s", (cid,))       # remis quatre jours avant
    assert caisse.post(G, {"cle": cle(), "coupures": cp}, **H).status_code == 200
    # renouvellement : un autre crédit du même produit, déjà débloqué à ce client, n'attend pas
    c = lignes_bd("select tiers_id, produit_id from credit where id = %s", (cid,))[0]
    autre = {"id": -1, "tiers_id": c[0], "produit_id": c[1], "contrat_remis_le": None}
    assert renouvellement(autre) and not renouvellement({**autre, "id": cid})
    controler_lecture(autre, date(2026, 11, 5))


def test_q21_cle_rib(clients, journee):
    """Instr. BCC 28, annexe, § 1 et § 4 : un RIB de 23 chiffres d'une banque en RDC se vérifie par sa clé (N mod 97 = 0) ; un autre numéro reste libre"""
    from noyau.cip import rib
    chef, compta = clients["chef"], clients["compta"]
    bon = rib("00012", "00001", "12345678901")
    faux = bon[:-1] + str((int(bon[-1]) + 1) % 10)
    assert len(bon) == 23 and int(bon) % 97 == 0 and int(faux) % 97
    bid = chef.post("/api/banques", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": ""}, **H).json()["banques"][0]["id"]
    j = chef.get("/api/banques").json()["journaux"][0]["id"]
    cb = {"banqueId": bid, "compte": "56010001", "devise": "USD", "journalId": j, "contactNom": "Mutombo"}
    assert refus(chef, "/api/banques/comptes", {**cb, "numeroBancaire": faux}) == "N° compte bancaire : clé RIB fausse (Instr. BCC 28, annexe, § 4)."
    comptes = chef.post("/api/banques/comptes", {**cb, "numeroBancaire": bon}, **H).json()["comptes"]
    usd = next(c["id"] for c in comptes)
    base = {"date": "2026-11-05", "compteBancaireId": usd, "compteDepotId": C("0412-000318-01"), "libelle": "Salaire", "montant": 30000, "type": "virement_client",
            "donneurOrdre": {"nom": "Entreprise Lukaku SARL", "compte": "RAW-0001-USD", "identification": "Gombe, avenue du Port 4", "institution": "Rawbank"},
            "beneficiaire": {"nom": "Kalala Mbuyi Josée", "compte": "TMB-778-USD"}}
    V = "/api/banque/virements"
    assert refus(compta, V, {"cle": cle(), **base, "type": "prelevement_client", "ordreClient": "Ordre écrit du 05/11/2026",
                             "beneficiaire": {**base["beneficiaire"], "compte": faux}}) == \
        "Bénéficiaire, numéro de compte : clé RIB fausse (Instr. BCC 28, annexe, § 4)."
    assert refus(compta, V, {"cle": cle(), **base, "donneurOrdre": {**base["donneurOrdre"], "compte": faux}}) == \
        "Donneur d'ordre, numéro de compte : clé RIB fausse (Instr. BCC 28, annexe, § 4)."
    r = compta.post(V, {"cle": cle(), **base, "donneurOrdre": {**base["donneurOrdre"], "compte": bon}}, **H)
    assert r.status_code == 200, r.content


def test_q30_procuration_tout_type(clients, journee):
    """Code civil, livre III, art. 529 à 531 : le mandat conçu en termes généraux embrasse les actes d'administration ; au guichet, toute procuration en
    cours, quel que soit son type, sert au retrait"""
    agent, caisse = clients["agent"], clients["caisse"]
    tid = agent.post("/api/types-procuration", {"libelle": "Mandat général"}, **H).json()["id"]
    m = T("0412-000318")
    pr = agent.post("/api/procurations", {**REP, "mandantId": m, "typeId": tid, "nom": "Kasongo", "prenom": "Albert", "pieceType": "Passeport", "pieceNumero": "OB78",
                                          "dateDebut": "2026-11-01", "copieActe": PNG, "copiePiece": PNG}, **H).json()
    r = caisse.post("/api/guichet/retraits", {"cle": cle(), "compteId": C("0412-000318-01"), "montant": 45000, "coupures": {"100": 4, "50": 1}, "mandataire": "",
                                              "procurationId": pr["id"]}, **H)
    assert r.status_code == 200 and r.json()["remisPar"] == "Kasongo Albert (mandataire)", r.content


def test_q32_q33_consentement_bureaux(clients, journee):
    """Instr. BCC 65, art. 16 : consentement préalable et libre. q32 : le client qui refuse les bureaux a son crédit, qui ne leur est pas transmis ;
    q33 : un concours accordé sans ce consentement l'est s'il en signe un nouveau, lié au concours (art. 17 et 18)"""
    caisse, chef, s = clients["caisse"], clients["chef"], journee[1]
    cid = credit_vise(clients, None, {"consentementBic": False})
    did = ident("select demande_id from credit where id = %s", (cid,))
    assert lignes_bd("select bic, code from consentement where demande_credit_id = %s", (did,)) == [(False, "CR-1")]
    net = caisse.get(f"/api/credit/deblocage/{cid}", **H).json()["retenues"]["net"]
    cp, _ = billets(caisse.get(f"/api/caisses/{s['id']}/theorique?devise=CDF", **H).json(), net)
    assert caisse.post(f"/api/guichet/deblocage/{cid}", {"cle": cle(), "coupures": cp}, **H).status_code == 200
    num = ident("select numero from credit where id = %s", (cid,))
    ligne = lambda o: next(y for y in o["lignes"] if y["reference"] == num)
    assert ligne(chef.get("/api/conformite/bureaux-credit?mois=2026-11", **H).json())["consentement"] == "Non"
    N = "/api/conformite/bureaux-credit/consentements"
    b = {"mois": "2026-11", "nature": "Mise à disposition des fonds", "reference": num, "consentementLe": "2026-11-05", "consentementRef": "CB-9"}
    assert refus(chef, N, {**b, "reference": "X"}) == "À remplir : Concours."
    assert refus(chef, N, {**b, "consentementRef": ""}) == "À remplir : Signé le et Référence de la pièce signée (Instr. BCC 65, art. 17)."
    assert refus(chef, N, {**b, "consentementLe": "2026-11-06"}) == "La date de signature ne peut pas être après la journée."
    assert clients["caisse"].post(N, b, **H).status_code == 403
    assert ligne(chef.post(N, b, **H).json())["consentement"] == "Oui"
    assert refus(chef, N, b) == "Ce concours a déjà le consentement aux bureaux d'information sur le crédit."
    assert lignes_bd("select bic, code from consentement where demande_credit_id = %s order by id", (did,)) == [(False, "CR-1"), (True, "CB-9")]


def test_q34_echeance_faitiere(clients, journee):
    """Instr. BCC 65, art. 8, al. 1 : transmission dans les quinze jours après la fin du mois ; une faîtière aussi"""
    from noyau.bd import executer
    chef = clients["chef"]
    executer("update institution set profil = 'faitiere' where id = (select institution_id from utilisateur where login = 'jpmukendi')")
    assert chef.get("/api/conformite/bureaux-credit?mois=2026-10", **H).json()["echeance"] == "2026-11-15"
