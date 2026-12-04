"""Choix du porteur du 04/12/2026 : décisions du Conseil d'administration (Instr. BCC 007, art. 17), fusion des fonctions de contrôle
(Instr. BCC 008, art. 22 ; Instr. BCC 41, art. 38), épargne des membres des organes d'une COOPEC (Instr. BCC 41, art. 21)."""
import pytest

from .test_tranche import H, OC, banque_usd, cle, clients, graine, ident, journee, sans_donnees_demo  # noqa: F401  (fixtures)

pytestmark = pytest.mark.django_db(transaction=False)


PLACEMENT = "52000000"     # PCCI 520, titres à court terme en monnaie nationale (compte de l'institution de la graine)


def test_placement_decision_conseil(clients, journee):
    """q22 : un débit d'un compte de placement (PCCI 520, 521, 530) demande la référence de la décision du Conseil, comme un emprunt"""
    compta = clients["compta"]
    ids = banque_usd(clients["chef"])
    p = PLACEMENT
    dec = {"type": "decaissement", "date": "2026-11-05", "compteBancaireId": ids["R-USD-1"], "compte": p, "libelle": "DAT à la faîtière", "montant": 1000}
    r = compta.post("/api/banque/operations", {"cle": cle(), **dec}, **H)
    assert r.status_code == 422 and "Décision du Conseil" in r.json()["message"], r.content
    o = compta.post("/api/banque/operations", {"cle": cle(), **dec, "decisionConseil": "CA du 30/10/2026, résolution 5"}, **H)
    assert o.status_code == 200 and o.json()["decisionConseil"] == "CA du 30/10/2026, résolution 5", o.content
    # Un encaissement au même compte (le placement revient) ne demande rien
    assert compta.post("/api/banque/operations", {"cle": cle(), **dec, "type": "encaissement"}, **H).status_code == 200
    # Saisie d'écriture (S109) : la ligne au débit du placement
    ctx = compta.get(f"{OC}/contexte", **H).json()
    od = next(j["id"] for j in ctx["journaux"] if j["code"] == "OD")
    l1 = {"journalId": od, "periode": "11/2026", "jour": 5, "reference": "PL-1", "libelle": "Bons du Trésor", "compte": PLACEMENT, "debit": 50000}
    r = compta.post("/api/comptabilite/ecritures/lignes", l1, **H)
    assert r.status_code == 422 and "Décision du Conseil" in r.json()["message"], r.content
    e = compta.post("/api/comptabilite/ecritures/lignes", {**l1, "decisionConseil": "CA du 30/10/2026, résolution 6"}, **H).json()
    assert e["lignes"][0].get("decisionConseil") == "CA du 30/10/2026, résolution 6"
    # Opération diverse payée en caisse (S116)
    d = {"cle": cle(), "sens": "DECAISSEMENT", "date": "2026-11-05", "lignes": [{"compte": p, "libelle": "Placement", "montant": 5000}]}
    r = compta.post(f"{OC}/diverse", d, **H)
    assert r.status_code == 422 and "Décision du Conseil" in r.json()["message"], r.content
    assert compta.post(f"{OC}/diverse", {**d, "decisionConseil": "CA du 30/10/2026, résolution 7"}, **H).status_code == 200


def test_immobilisation_decision_conseil(clients, journee):
    """q23 : au-delà du seuil du manuel des procédures porté sur la fiche Société, la décision du Conseil est exigée à l'acquisition et à la cession"""
    chef, compta = clients["chef"], clients["compta"]
    sans_donnees_demo()
    s_ = chef.get("/api/societe").json()["institution"]
    assert s_["seuilImmoConseil"] is None
    assert "Seuil des immobilisations" in chef.post("/api/societe", {**s_, "seuilImmoConseil": -1}, **H).json()["message"]
    r = chef.post("/api/societe", {**s_, "seuilImmoConseil": 500000}, **H)
    assert r.status_code == 200 and r.json()["institution"]["seuilImmoConseil"] == 500000, r.content
    R = "/api/referentiels/immobilisations"
    def ok(url, corps):
        x = compta.post(url, corps, **H); assert x.status_code == 200, x.content; return x.json()
    ident_ = lambda r, k, v: next(x["id"] for x in r["lignes"] if x[k] == v)
    ty = ident_(ok(f"{R}/types", {"code": "CORP", "libelle": "Immobilisation corporelle"}), "code", "CORP")
    ut = ident_(ok(f"{R}/utilisations", {"code": "ENT", "libelle": "ENTREPRISE", "tvaApplicable": False}), "code", "ENT")
    cat = ident_(ok(f"{R}/categories", {"code": "MAB", "libelle": "MATERIEL DE BUREAU"}), "code", "MAB")
    fam = ident_(ok(f"{R}/familles", {"code": "FAM1", "typeId": ty, "categorieId": cat, "libelle": "Matériel de bureau", "systeme": "Linéaire", "dureeMin": "1",
                                      "dureeMax": "10", "periodicite": "Annuelle", "compteAcquisition": "22000000", "compteDotation": "68100000",
                                      "compteAmortissement": "28100000", "compteChargeVcn": "67300000"}), "code", "FAM1")
    loc = ident_(ok(f"{R}/localisations", {"code": "10.DG.01", "libelle": "Bureau"}), "code", "10.DG.01")
    B = {"codification": "MAB-001", "categorieId": cat, "familleId": fam, "libelle": "Ordinateur", "dateAcquisition": "2026-07-01", "dureeVie": 3, "utilisationId": ut,
         "localisationId": loc, "dateMiseService": "2026-07-15", "montantTtc": 600000, "amortissable": True, "subventionne": False, "autorisationBcc": "BCC/DSIF/2026/044"}
    assert "Décision du Conseil" in compta.post("/api/immobilisations/biens", B, **H).json()["message"]
    b = ok("/api/immobilisations/biens", {**B, "decisionConseil": "CA du 30/10/2026, résolution 8"})
    assert b["decisionConseil"] == "CA du 30/10/2026, résolution 8"
    assert ok("/api/immobilisations/biens", {**B, "codification": "MAB-002", "montantTtc": 400000})["decisionConseil"] == ""   # sous le seuil : rien
    S = {"type": "Cession", "bienId": b["id"], "date": "2026-11-05", "autorisationBcc": "BCC/DSIF/2026/051", "prixCession": 0}
    assert "Cession au-delà du seuil" in compta.post("/api/immobilisations/sortie", S, **H).json()["message"]
    assert ok("/api/immobilisations/sortie", {**S, "decisionConseil": "CA du 30/11/2026, résolution 2"})["statut"] == "SORTI"
    assert ident("select decision_conseil from immo_sortie where bien_id = %s", (b["id"],)) == "CA du 30/11/2026, résolution 2"


def test_fusion_fonctions_controle(clients, journee):
    """q24 : la conformité et la gestion des risques se réunissent dans un profil quand la fiche Société porte l'autorisation de la BCC"""
    from noyau.bd import lignes
    from noyau.droits import ROUTES
    from .test_tranche import connecter
    chef = clients["chef"]
    connecter(chef, "gmbuyi")
    pid = lambda code: ident("select id from profil where code = %s", (code,))
    d = {r["code"]: set(r["d"].split(",")) for r in lignes("""select p.code, string_agg(x.droit_code, ',') as d from profil p
              join profil_droit x on x.profil_id = p.id group by p.code""")}
    fusion = sorted(d["conformite"] | {"SC06"})
    r = chef.post(f"/api/droits/{pid('conformite')}", {"droits": fusion}, **H)
    assert r.status_code == 422 and "art. 22" in r.json()["message"], r.content
    connecter(chef, "jpmukendi")
    s_ = chef.get("/api/societe").json()["institution"]
    assert "référence et date" in chef.post("/api/societe", {**s_, "fusionControleReference": "BCC/DSIF/2026/090"}, **H).json()["message"]
    r = chef.post("/api/societe", {**s_, "fusionControleReference": "BCC/DSIF/2026/090", "fusionControleLe": "2026-10-15"}, **H)
    assert r.status_code == 200, r.content
    connecter(chef, "gmbuyi")
    assert chef.post(f"/api/droits/{pid('conformite')}", {"droits": fusion}, **H).status_code == 200
    r = chef.post(f"/api/droits/{pid('controle_permanent')}", {"droits": sorted(d["controle_permanent"] | {"SC01"})}, **H)
    assert r.status_code == 200, r.content
    # Une fonction opérationnelle reste refusée, autorisation ou non (art. 17 et 18)
    r = chef.post(f"/api/droits/{pid('conformite')}", {"droits": sorted(set(fusion) | {"S31"})}, **H)
    assert r.status_code == 422 and "art. 17 et 18" in r.json()["message"]
    # L'autorisation ne se retire pas tant qu'un profil réunit les fonctions
    connecter(chef, "jpmukendi")
    s_ = chef.get("/api/societe").json()["institution"]
    assert "Profils qui fusionnent" in chef.post("/api/societe", {**s_, "fusionControleReference": "", "fusionControleLe": ""}, **H).json()["message"]
    assert {c for _, e in ROUTES for c in e} >= {"SC01", "SC06"}


def test_epargne_membres_organes(clients, journee):
    """q28 : contrôle de clôture d'une COOPEC, chaque membre des organes a une épargne au solde positif ; le solde de chacun est montré"""
    from noyau.bd import executer, une
    from noyau.fin_periode import controles
    k = ident("select id from tiers where numero = '0412-000318'")
    executer("update tiers set apparente = 'administrateur' where id = %s", (k,))
    u = une("select * from utilisateur where login = 'plumbala'")
    c = next(x for x in controles(u, 2026, 11) if "épargne au solde positif" in x["libelle"])
    assert "0412-000318" in c["detail"] and not c["bloquant"]
    solde = ident("""select coalesce(sum(case l.sens when 'C' then l.montant_devise else -l.montant_devise end), 0) from ligne_ecriture l
                     join compte_depot k on l.contrat_ref = 'depot:' || k.id join produit_epargne p on p.id = k.produit_id
                     where k.tiers_id = %s and p.categorie_compte = 'Epargne'""", (k,))
    assert c["ok"] == (solde > 0)
    executer("update institution set profil = 'societe_microfinance'")
    assert not any("épargne au solde positif" in x["libelle"] for x in controles(u, 2026, 11))     # une IMF : l'art. 21 vise les COOPEC
    executer("update institution set profil = 'coopec'")
