"""La tranche verticale par HTTP, comme les écrans l'appelleront. Mêmes scénarios que web/src/donnees/api.test.ts."""
import json
import re
import uuid

import pytest
from django.core.management import call_command
from django.test import Client as ClientHttp

pytestmark = pytest.mark.django_db(transaction=False)
H = {"HTTP_X_LIKELEMBA": "1", "content_type": "application/json"}
ADRESSE_KIN = {"province": "Kinshasa", "ville": "Kinshasa", "commune": "Matete", "quartier": "Kinsaku"}   # adresse d'une agence de la graine (registre T375)


@pytest.fixture(autouse=True)
def graine(django_db_setup, django_db_blocker):
    call_command("graine")
    vider_journal_securite()


def vider_journal_securite():
    """Le journal de sécurité s'écrit hors de la transaction du test (connexion à part) : on le vide pour que chaque test parte de zéro"""
    import psycopg
    from django.db import connection
    db = connection.settings_dict
    with psycopg.connect(dbname=db["NAME"], user=db["USER"], password=db["PASSWORD"], host=db["HOST"], port=db["PORT"], autocommit=True) as c:
        c.execute("set session_replication_role = replica")   # le journal se lit seulement (registre T208) : l'essai passe outre pour repartir de zéro
        c.execute("delete from journal_securite")


def sans_donnees_demo():
    """Les essais des référentiels partent de pages vides : on retire les données de démonstration de la graine (replica/demonstration.json)"""
    from noyau.bd import executer
    for t in ("paie_grille_salariale", "paie_rubrique", "paie_grille", "paie_categorie", "paie_classe", "paie_echelon", "paie_grande_famille", "paie_grande_rubrique",
              "paie_type_grille", "paie_type_retenue", "immo_famille", "immo_type", "immo_utilisation", "immo_categorie", "immo_localisation", "taxe"):
        executer(f"delete from {t}")


def profiler(tid: int, niveau: str = "faible"):
    """Profil de risque évalué avant le visa (Instr. BCC 15, art. 33, al. 2 ; loi 22/068, art. 47, al. 1), posé s'il manque, comme la conformité l'aurait fait"""
    from noyau.bd import executer
    executer("""insert into profil_risque (tiers_id, niveau, motif, donnees_revues, evalue_le, evalue_par)
                select t.id, %s, 'Essai', true, coalesce(t.date_demande, current_date), t.cree_par from tiers t
                where t.id = %s and not exists (select 1 from profil_risque r where r.tiers_id = t.id)""", (niveau, tid))


class Client(ClientHttp):
    """Chaque visa d'un client trouve son profil de risque déjà évalué (profiler). Les essais de la règle elle-même passent profil=False."""
    def post(self, path, data=None, *a, profil=True, **k):
        m = re.fullmatch(r"/api/tiers/(\d+)/visa", path)
        if m and profil:
            profiler(int(m.group(1)))
        return super().post(path, data, *a, **k)


def connecter(c: Client, login: str):
    r = c.post("/api/session", {"login": login}, **H)
    assert r.status_code == 200, r.content


def cle():
    return str(uuid.uuid4())


def ident(sql, params=()):
    from noyau.bd import valeur
    return valeur(sql, params)


def lignes_bd(sql, params=()):
    from noyau.bd import lignes
    return [tuple(x.values()) for x in lignes(sql, params)]


def G2():
    return ident("select id from guichet where code = 'G2'")


def C(numero):
    """Compte de dépôt par son numéro : 0412-000318-01 (Kalala, USD), -02 (CDF) ; 000319-01/02 (Mwamba) ; 000320-02 (Lukusa, sans specimen)"""
    return ident("select id from compte_depot where numero = %s", (numero,))


def T(numero):
    return ident("select id from tiers where numero = %s", (numero,))


@pytest.fixture
def clients():
    return {n: Client() for n in ("chef", "caisse", "agent", "compta", "resp", "cc", "conf")}


def arreter_fonds_propres(date_arrete: str, montant: int):
    """Un arrêté des fonds propres posé pour éprouver les plafonds ; à l'écran, le montant se calcule sur la balance (registre T272)"""
    from noyau.bd import executer
    executer("""insert into fonds_propres (institution_id, date_arrete, montant, saisi_par)
                select institution_id, %s, %s, id from utilisateur where login = 'jpmukendi'
                on conflict (institution_id, date_arrete) do update set montant = excluded.montant""", (date_arrete, montant))


def chef_comptable() -> str:
    """Un utilisateur du profil de départ CHEF COMPTABLE (registre T271) : la graine n'en crée pas, l'institution le désigne"""
    from noyau.bd import executer, valeur
    if not valeur("select id from utilisateur where login = 'lkabeya'"):
        u = valeur("""insert into utilisateur (institution_id, agence_id, login, nom, mot_de_passe_hash)
                      select institution_id, agence_id, 'lkabeya', 'Lucie Kabeya', '!' from utilisateur where login = 'jpmukendi' returning id""")
        executer("insert into utilisateur_profil select %s, id from profil where code = 'chef_comptable' and institution_id = (select institution_id from utilisateur where id = %s)", (u, u))
    return "lkabeya"


@pytest.fixture
def journee(clients):
    chef, caisse = clients["chef"], clients["caisse"]
    connecter(chef, "jpmukendi"); connecter(caisse, "engalula")
    connecter(clients["agent"], "bkasongo"); connecter(clients["compta"], "plumbala")
    connecter(clients["resp"], "stshibanda")                       # responsable des opérations : la vérification d'un crédit (Instr. BCC 008, art. 66 ; registres CR-28, T271)
    connecter(clients["cc"], chef_comptable())                     # chef comptable : validation (S114, S57) et visa du service financier (S90)
    connecter(clients["conf"], "rngoy")                            # conformité : lutte anti-blanchiment (Instr. BCC 008, art. 17 et 22)
    j = chef.post("/api/journees", {"date": "2026-11-05"}, **H).json()
    s = caisse.post("/api/caisses", {"guichetId": G2()}, **H).json()
    return j, s


def balance_equilibree(c=None):
    """Toutes les écritures s'équilibrent, lues en base : la lecture de la balance demande son droit (registre T212)"""
    return ident("select coalesce(sum(case when sens = 'D' then montant_cdf else -montant_cdf end), 0) from ligne_ecriture") == 0


def test_graine_equilibree(clients):
    connecter(clients["compta"], "plumbala")
    assert balance_equilibree(clients["compta"])


def test_sans_session_rien(clients):
    assert clients["caisse"].get("/api/etats/balance").status_code == 401
    assert clients["caisse"].get("/api/tiers?q=Kalala").status_code == 401


def test_ecriture_sans_entete_refusee(clients, journee):
    r = clients["caisse"].post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, content_type="application/json")
    assert r.status_code == 403


def test_depot_retrait(clients, journee):
    caisse = clients["caisse"]
    _, s = journee
    assert caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 5000000, "coupures": {"20000": 2, "10000": 1}, "mandataire": ""}, **H).status_code == 200
    comptes = {c["id"]: c for c in caisse.get(f"/api/tiers/{T('0412-000318')}/comptes").json()}
    assert comptes[C("0412-000318-02")]["solde"] == 341250000 + 5000000
    r = caisse.post("/api/guichet/retraits", {"cle": cle(), "compteId": C("0412-000318-01"), "montant": 45000, "coupures": {"100": 4, "50": 1}}, **H)
    assert r.json()["statut"] == "validee", r.content
    assert caisse.get(f"/api/caisses/{s['id']}/theorique?devise=USD").json()["100"] == 136
    assert balance_equilibree(caisse)


def test_procuration_mandataire(clients, journee):
    """E2 : procuration enregistrée (Code civil, art. 526 à 548), mandataire identifié et habilité (loi 22/068, art. 31, al. 3, 33 et 44, 2° ;
    Instr. BCC 15, art. 11, 12, 16 et 29) ; au retrait, le mandataire se choisit parmi les procurations en cours"""
    agent, caisse = clients["agent"], clients["caisse"]
    tid = agent.post("/api/types-procuration", {"libelle": "Retraits"}, **H).json()["id"]
    m = T("0412-000318")
    fiche = {**REP, "mandantId": m, "typeId": tid, "nom": "Kasongo", "prenom": "Albert", "pieceType": "Passeport", "pieceNumero": "OB77",
             "dateDebut": "2026-11-01", "copieActe": PNG, "copiePiece": PNG}
    def refus(corps):
        r = agent.post("/api/procurations", corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "copie de la procuration" in refus({**fiche, "copieActe": None})
    assert "Mandataire : à remplir" in refus({**fiche, "naissance": ""})
    assert "Type de procuration" in refus({**fiche, "typeId": None})
    pr = agent.post("/api/procurations", fiche, **H).json()
    assert (pr["enCours"], pr["type"], pr["copieActe"]) == (True, "Retraits", True)
    # retrait : un nom libre ne suffit plus ; la procuration en cours, oui
    corps = {"cle": cle(), "compteId": C("0412-000318-01"), "montant": 45000, "coupures": {"100": 4, "50": 1}, "mandataire": "Kasongo Albert"}
    r = caisse.post("/api/guichet/retraits", corps, **H); assert r.status_code == 422 and "procuration" in r.json()["message"], r.content
    assert [x["id"] for x in caisse.get(f"/api/guichet/procurations/{m}").json()] == [pr["id"]]
    r = caisse.post("/api/guichet/retraits", {**corps, "cle": cle(), "mandataire": "", "procurationId": pr["id"]}, **H)
    assert r.status_code == 200 and r.json()["remisPar"] == "Kasongo Albert (mandataire)", r.content
    assert ident("select procuration_id from operation where id = %s", (r.json()["id"],)) == pr["id"]
    # fin du mandat (art. 544) : la procuration ne sert plus au guichet, la fiche reste
    assert "Motif" in agent.post(f"/api/procurations/{pr['id']}/fin", {"motif": "Lassitude", "date": "2026-11-05"}, **H).json()["message"]
    fin = agent.post(f"/api/procurations/{pr['id']}/fin", {"motif": "Révocation par le mandant", "date": "2026-11-05"}, **H).json()
    assert (fin["enCours"], fin["finMotif"]) == (False, "Révocation par le mandant")
    r = caisse.post("/api/guichet/retraits", {**corps, "cle": cle(), "mandataire": "", "procurationId": pr["id"]}, **H)
    assert r.status_code == 422 and "terminée" in r.json()["message"]
    assert len(agent.get(f"/api/procurations?tiers={m}").json()) == 1
    # Instr. BCC 52, art. 10 et 15 : le nouveau mandataire, à son jour d'enregistrement, et la fin du mandat, à déclarer à la CIP/SRCC sous deux jours ouvrables
    from noyau.bd import executer
    executer("update procuration set cree_le = '2026-11-05 10:00+01' where id = %s", (pr["id"],))
    l = {x["type"]: x for x in clients["chef"].get("/api/conformite/cip?du=2026-11-01&au=2026-11-30", **H).json() if x["objetId"] == pr["id"]}
    assert [(k, l[k]["typeLibelle"], l[k]["membre"], l[k]["date"], l[k]["echeance"], l[k]["mandataire"]) for k in ("nouveau_mandataire", "fin_mandat")] == \
        [("nouveau_mandataire", "Nouveau mandataire", "0412-000318", "2026-11-05", "2026-11-09", "Kasongo Albert, 02/05/1980, Kinshasa, " + pr["adresse"]),
         ("fin_mandat", "Fin de mandat", "0412-000318", "2026-11-05", "2026-11-09", "Kasongo Albert, 02/05/1980, Kinshasa, " + pr["adresse"])]
    assert clients["chef"].post("/api/conformite/cip/declarations", {"evenements": [{"type": "fin_mandat", "objetId": pr["id"]}], "date": "2026-11-05",
                                                                    "reference": "SRCC-M1"}, **H).status_code == 200


def test_deces_du_titulaire(clients, journee):
    """A16 : décès déclaré sur l'acte ; procurations closes (Code civil, art. 544) ; retrait seulement par un ayant droit, sur la pièce de succession"""
    agent, chef, caisse = clients["agent"], clients["chef"], clients["caisse"]
    tid = agent.post("/api/types-procuration", {"libelle": "Générale"}, **H).json()["id"]
    m = T("0412-000318")
    fiche = {**REP, "mandantId": m, "typeId": tid, "nom": "Kasongo", "prenom": "Albert", "pieceType": "Passeport", "pieceNumero": "OB78",
             "dateDebut": "2026-11-01", "copieActe": PNG, "copiePiece": PNG}
    pr = agent.post("/api/procurations", fiche, **H).json()
    assert "acte de décès" in chef.post(f"/api/tiers/{m}/deces", {"date": "2026-11-04"}, **H).json()["message"]
    assert chef.post(f"/api/tiers/{m}/deces", {"date": "2026-11-04", "reference": "Acte n° 112/2026, Matete"}, **H).json()["decesLe"] == "2026-11-04"
    assert agent.get(f"/api/procurations?tiers={m}", **H).json()[0]["finMotif"] == "Décès du mandant"
    corps = {"cle": cle(), "compteId": C("0412-000318-01"), "montant": 45000, "coupures": {"100": 4, "50": 1}}
    r = caisse.post("/api/guichet/retraits", corps, **H); assert r.status_code == 422 and "décédé" in r.json()["message"]
    r = caisse.post("/api/guichet/retraits", {**corps, "cle": cle(), "procurationId": pr["id"]}, **H); assert r.status_code == 422
    assert "mandat a pris fin" in agent.post("/api/procurations", fiche, **H).json()["message"]
    ad = agent.post("/api/procurations", {**fiche, "ayantDroit": True, "nom": "Kalala", "prenom": "Pierre", "pieceNumero": "OB79"}, **H).json()
    assert ad["ayantDroit"] and ad["enCours"], ad
    r = caisse.post("/api/guichet/retraits", {**corps, "cle": cle(), "procurationId": ad["id"]}, **H)
    assert r.status_code == 200 and r.json()["remisPar"] == "Kalala Pierre (ayant droit)", r.content
    # Instr. BCC 52, art. 15 : le décès, daté du jour où il est saisi, et la fin du mandat à déclarer à la CIP/SRCC ; l'ayant droit n'est pas un mandataire
    from noyau.bd import executer
    executer("update tiers set deces_saisi_le = '2026-11-05 10:00+01' where id = %s", (m,))
    executer("update procuration set cree_le = '2026-11-05 10:00+01' where mandant_id = %s", (m,))
    l = sorted((x["type"], x["objetId"], x["date"], x["echeance"]) for x in chef.get("/api/conformite/cip?du=2026-11-01&au=2026-11-30", **H).json()
               if x["tiersId"] == m and x["type"] in ("deces_client", "nouveau_mandataire", "fin_mandat"))
    assert l == [("deces_client", m, "2026-11-05", "2026-11-09"), ("fin_mandat", pr["id"], "2026-11-04", "2026-11-06"),
                 ("nouveau_mandataire", pr["id"], "2026-11-05", "2026-11-09")]
    assert "Événement inconnu" in chef.post("/api/conformite/cip/declarations", {"evenements": [{"type": "nouveau_mandataire", "objetId": ad["id"]}],
                                                                                 "date": "2026-11-05", "reference": "SRCC-D0"}, **H).json()["message"]
    assert chef.post("/api/conformite/cip/declarations", {"evenements": [{"type": "deces_client", "objetId": m}], "date": "2026-11-05", "reference": "SRCC-D1"}, **H).status_code == 200


def test_retrait_plafond_et_maximum(clients, journee):
    """S08 : retrait au-delà du plafond en attente du visa « Retrait plafond » puis payé (registre S08-5) ; avertissement au-delà du maximum (S08-4)"""
    from noyau.bd import executer
    caisse, chef, compta = clients["caisse"], clients["chef"], clients["compta"]
    executer("delete from guichet_plafond where guichet_id = %s", (G2(),))
    executer("insert into guichet_plafond (guichet_id, devise, maximum, retrait) values (%s, 'USD', 100000, 30000)", (G2(),))
    p = {"cle": cle(), "compteId": C("0412-000318-01"), "montant": 45000, "coupures": {"100": 4, "50": 1}}
    r = caisse.post("/api/guichet/retraits", p, **H).json()
    assert (r["statut"], r["ecritureId"]) == ("visa_requis", None), r
    assert caisse.post("/api/guichet/retraits", p, **H).json()["id"] == r["id"]                      # même clé : la même attente
    d = caisse.post("/api/guichet/retraits", {**p, "cle": cle()}, **H)
    assert d.status_code == 422 and "déjà en attente" in d.json()["message"]
    l = clients["cc"].get("/api/visas/retraits-plafond").json()
    assert [(x["montant"], x["compte"], x["devise"]) for x in l] == [(45000, "0412-000318-01", "USD")]
    assert caisse.post(f"/api/operations/{r['id']}/visa", **H).status_code in (403, 422)                # le caissier ne vise pas
    assert chef.post(f"/api/operations/{r['id']}/visa", **H).json()["statut"] == "visee"
    assert clients["cc"].get("/api/visas/retraits-plafond").json() == []
    paye = caisse.post("/api/guichet/retraits", {**p, "cle": cle()}, **H).json()
    assert (paye["id"], paye["statut"]) == (r["id"], "validee") and paye["ecritureId"]
    assert caisse.post("/api/guichet/retraits", {"cle": cle(), "compteId": C("0412-000318-01"), "montant": 20000, "coupures": {"100": 2}}, **H).json()["statut"] == "validee"
    # maximum autorisé : 1 000 USD ; l'encaisse USD du guichet est bien au-dessus : avertissement, jamais de refus
    v = caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-01"), "montant": 10000, "coupures": {"100": 1}, "mandataire": ""}, **H).json()
    assert v["statut"] == "validee" and "maximum autorisé (1 000 USD)" in v["avertissement"]
    assert "avertissement" not in caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 20000, "coupures": {"20000": 1}, "mandataire": ""}, **H).json()
    assert balance_equilibree(caisse)


def test_voir_solde_client(clients, journee):
    """S10 : sans « Voir solde client », le caissier ne reçoit pas les soldes au guichet (registre S10-1) ; les autres écrans ne sont pas touchés"""
    from noyau.bd import executer
    caisse, chef = clients["caisse"], clients["chef"]
    tid = T("0412-000318")
    assert all(c["solde"] is not None for c in caisse.get(f"/api/tiers/{tid}/comptes").json())          # case cochée dans la graine
    executer("update affectation_guichet set voir_solde = false where fin is null")
    l = caisse.get(f"/api/tiers/{tid}/comptes").json()
    assert all(c["masque"] and c["solde"] is None and c["disponible"] is None for c in l) and l[0]["numero"]
    assert all(c["solde"] is not None for c in chef.get(f"/api/tiers/{tid}/comptes").json())
    r = caisse.post("/api/guichet/retraits", {"cle": cle(), "compteId": C("0412-000319-01"), "montant": 60000, "coupures": {"100": 6}}, **H)
    assert r.status_code == 422 and "solde disponible" in r.json()["message"]                          # le contrôle reste au serveur
    executer("update affectation_guichet set voir_solde = true where fin is null")


def test_journees_en_attente(clients):
    """S12 : des journées attendent leur comptabilisation, au plus « Journée Maxi ouvert » (registre T14, S12-2, S12-5) ; comptabilisées dans l'ordre"""
    from noyau.bd import executer
    chef, caisse = clients["chef"], clients["caisse"]
    connecter(chef, "jpmukendi"); connecter(caisse, "engalula")
    ouvrir = lambda d: chef.post("/api/journees", {"date": d}, **H)
    j1 = ouvrir("2026-11-05").json()
    r = ouvrir("2026-11-06"); assert r.status_code == 422 and "Journée Maxi ouvert atteinte (1)" in r.json()["message"] and "05/11/2026" in r.json()["message"]
    executer("update institution set journee_max = 2")
    j2 = ouvrir("2026-11-06").json()
    assert ouvrir("2026-11-09").status_code == 422                                                   # deux journées en attente : le maximum
    s = caisse.post("/api/caisses", {"guichetId": G2()}, **H).json()
    assert s["journeeId"] == j2["id"]                                                                 # seule la dernière reçoit des opérations
    r = chef.post(f"/api/journees/{j2['id']}/fermeture", **H)
    assert r.status_code == 422 and "Comptabiliser d'abord la journée du 05/11/2026" in r.json()["message"]
    assert chef.post(f"/api/journees/{j1['id']}/fermeture", **H).json()["statut"] == "fermee"
    executer("update institution set journee_max = 1")


def test_meme_cle_ne_paie_pas_deux_fois(clients, journee):
    caisse = clients["caisse"]
    p = {"cle": cle(), "compteId": C("0412-000318-01"), "montant": 10000, "coupures": {"100": 1}}
    a = caisse.post("/api/guichet/retraits", p, **H).json(); b = caisse.post("/api/guichet/retraits", p, **H).json()
    assert a["id"] == b["id"]
    assert ident("select count(*) from ecriture") == 2   # reprise des soldes + un seul retrait


def test_refus(clients, journee):
    caisse = clients["caisse"]
    def msg(route, corps):
        r = caisse.post(route, corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "solde disponible" in msg("/api/guichet/retraits", {"cle": cle(), "compteId": C("0412-000319-01"), "montant": 60000, "coupures": {"100": 6}})
    assert "billetage ne fait pas" in msg("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 30000, "coupures": {"20000": 1}, "mandataire": ""})


def test_depot_retrait_mandataire_motif(clients, journee):
    """S74 (manuel p. 86) : Mandataire et Motif ; pas de visa ni de cases à cocher, que Microfina++ ne montre pas"""
    caisse = clients["caisse"]
    d = caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 500000, "coupures": {"5000": 1},
                                            "mandataire": "Moi même", "motif": "ECOLAGE"}, **H).json()
    assert (d["statut"], d["remisPar"], d["motif"]) == ("validee", "Moi même", "ECOLAGE")
    r = caisse.post("/api/guichet/retraits", {"cle": cle(), "compteId": C("0412-000318-01"), "montant": 150000, "coupures": {"100": 15}, "motif": "Loyer"}, **H).json()
    assert (r["statut"], r["motif"]) == ("validee", "Loyer") and r["remisPar"]


# Fiche d'enrôlement S37 avec les valeurs par défaut de la p. 49
FICHE = {"images": {"copiePiece": "data:image/png;base64,iVBORw0KGgo=", "justificatifAdresse": "data:image/png;base64,iVBORw0KGgo="}, "dateDemande": "2026-11-05", "typeClient": "Client", "produitCode": "EAV-CDF", "premierDepot": 0, "resident": True, "preleverAgios": True,
         "calculerInteret": False, "liees": [], "personneExposee": False,
         # mentions de l'identité et de la pièce (Instr. BCC 15, art. 12 et 13 ; registre S37-1)
         "prenom": "Marie", "naissance": "1990-01-15", "lieuNaissance": "Kinshasa", "adresse": "Matete, avenue Kinsaku 12",
         "pieceDelivreeLe": "2024-01-10", "pieceLieu": "Kinshasa", "pieceAutorite": "DGM", "pieceExpire": "2030-01-10",
         # objet de la relation et origine des fonds (loi 22/068, art. 47 ; Instr. BCC 15, art. 17 b ; confrontation du 21/11/2026, A8)
         "objetRelation": "Épargne et crédit", "origineFonds": "Revenus du commerce"}
PNG = "data:image/png;base64,iVBORw0KGgo="
# mentions d'un représentant, comme pour le client (loi 22/068, art. 33 ; Instr. BCC 15, art. 13 et 16 ; confrontation du 21/11/2026, E1),
# avec la copie de sa pièce et de son pouvoir (Instr. BCC 15, art. 12, al. 2 et 29 ; loi 22/068, art. 33, al. 2)
REP = {"naissance": "1980-05-02", "lieuNaissance": "Kinshasa", "pieceDelivreeLe": "2024-01-10", "pieceLieu": "Kinshasa", "pieceAutorite": "DGM",
       "pieceExpire": "2030-01-10", "province": "Kinshasa", "ville": "Kinshasa", "commune": "Matete", "quartier": "Kinsaku", "qualite": "Gérant",
       "copiePiece": PNG, "copiePouvoir": PNG}


# activité d'une personne morale ou d'un groupe doté de la personnalité juridique (Instr. BCC 15, art. 17 ; loi 22/068, art. 34, al. 3)
ACTIVITE = {"secteurActivite": "Tertiaire", "typeActivite": "Commerce, vente et grande distribution"}
ASBL = "Association sans but lucratif à caractère culturel, social, éducatif ou économique"
# groupe doté de la personnalité juridique : acte, activité, dirigeant (Instr. BCC 15, art. 11, 16, 17 et 21 ; loi 22/068, art. 34)
ASSOCIATION = {**FICHE, **ACTIVITE, "typeClient": "", "formeJuridique": ASBL, "registre": "F.92/0412/2020", "adresse": "Matete, quartier Kinsaku",
               "dirigeant": {**REP, "nom": "Kalala", "prenom": "Didier", "pieceType": "Passeport", "pieceNumero": "DG1"}}


def deposer_statuts(agent, tid):
    """Copie des statuts et du registre, avant le visa d'une entreprise (loi 22/068, art. 34 ; Instr. BCC 15, art. 17 et 29)"""
    assert agent.post(f"/api/tiers/{tid}/specimen", {"copiePiece": PNG, "justificatifAdresse": PNG}, **H).status_code == 200


def test_enrolement(clients, journee):
    agent = clients["agent"]
    base = {**FICHE, "nom": "Tshala", "pieceType": "Passeport", "pieceNumero": "OP1"}
    def refus(corps):
        r = agent.post("/api/tiers", corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "type de compte à créer" in refus({**base, "produitCode": ""})
    assert "Personne liée" in refus({**base, "liees": [999999]})
    assert "PNG ou JPEG" in refus({**base, "images": {"photo": "data:text/html;base64,AA=="}})
    assert "Premier dépôt" in refus({**base, "premierDepot": -5})
    assert "Sexe" in refus({**base, "sexe": "X"})
    r = agent.post("/api/tiers", {**base, "produitCode": "EAV-USD", "premierDepot": 2000, "resident": False, "liees": [T("0412-000318")], "sexe": "F", "telephone": "+243 810 000 000",
                                  "images": {"signature": "data:image/png;base64,iVBORw0KGgo="}}, **H)
    t = r.json()
    assert r.status_code == 200, r.content
    assert (t["sexe"], t["telephone"]) == ("F", "+243 810 000 000")
    assert (t["statut"], t["produitCode"], t["premierDepot"], t["resident"], t["liees"], t["specimen"], t["photo"]) == \
        ("a_viser", "EAV-USD", 2000, False, [T("0412-000318")], True, False)


def test_refus_client(clients, journee):
    """A5 : refus motivé et gardé (loi 22/069, titre III, chap. Ier)"""
    t = clients["agent"].post("/api/tiers", {**FICHE, "nom": "Refusé", "pieceType": "Passeport", "pieceNumero": "RF1"}, **H).json()
    assert "motif" in clients["chef"].post(f"/api/tiers/{t['id']}/refus", {}, **H).json()["message"]
    r = clients["chef"].post(f"/api/tiers/{t['id']}/refus", {"motif": "Lien commun non partagé (loi 002/2002, art. 22, 1°)"}, **H).json()
    assert (r["statut"], r["refusMotif"]) == ("refuse", "Lien commun non partagé (loi 002/2002, art. 22, 1°)")
    assert "pas en attente" in clients["chef"].post(f"/api/tiers/{t['id']}/visa", {}, **H).json()["message"]


def test_piece_identite_univoque(clients, journee):
    """A9 : l'identification représente la personne de manière univoque (Instr. BCC 15, art. 23 ; Code du numérique, art. 171) : une pièce d'identité
    ne sert qu'à une fiche de client en cours ; une fiche refusée ne compte pas"""
    agent, chef = clients["agent"], clients["chef"]
    fiche = lambda nom, numero: agent.post("/api/tiers", {**FICHE, "nom": nom, "pieceType": "Passeport", "pieceNumero": numero}, **H)
    t = fiche("Premier", "UN-1").json()
    assert t["statut"] == "a_viser"
    r = fiche("Second", " un-1 ")
    assert r.status_code == 422 and f"déjà celle du client n° {t['numero']}" in r.json()["message"] and "art. 23" in r.json()["message"]
    assert agent.post("/api/tiers", {**FICHE, "nom": "Second", "pieceType": "Carte d'électeur", "pieceNumero": "UN-1"}, **H).status_code == 200   # autre type de pièce
    chef.post(f"/api/tiers/{t['id']}/refus", {"motif": "Dossier incomplet"}, **H)
    assert fiche("Troisième", "UN-1").json()["statut"] == "a_viser"                                   # la fiche refusée ne compte plus


def test_frais_apparente(clients, journee):
    """P2 : pas de conditions plus avantageuses pour un dirigeant, un salarié ou une personne liée (loi 002/2002, art. 52)"""
    from noyau.bd import executer
    agent, chef = clients["agent"], clients["chef"]
    t = agent.post("/api/tiers", {**FICHE, "nom": "Apparenté", "pieceType": "Passeport", "pieceNumero": "AP1"}, **H).json()
    assert chef.post(f"/api/tiers/{t['id']}/visa", {}, **H).status_code == 200
    f = chef.post("/api/parametrage/frais", {"typeOperation": "ADHESION", "libelle": "Droit d'entrée", "fondement": "droit_adhesion"}, **H).json()
    chef.post("/api/parametrage/frais-adhesion", {"fraisId": f["id"], "nature": "Montant", "valeur": 200000, "compte": "72890000", "typesMembre": ["Physique"]}, **H)
    executer("update tiers set apparente = 'personnel' where id = %s", (t["id"],))
    r = chef.post(f"/api/tiers/{t['id']}/frais", {"frais": [{"fraisId": f["id"], "montant": 100000}]}, **H)
    assert r.status_code == 422 and "art. 52" in r.json()["message"], r.content
    assert chef.post(f"/api/tiers/{t['id']}/frais", {"frais": [{"fraisId": f["id"], "montant": 250000}]}, **H).status_code == 200


def test_piece_admise(clients, journee):
    r = clients["agent"].post("/api/tiers", {**FICHE, "nom": "X", "pieceType": "Carte de membre", "pieceNumero": "1"}, **H)
    assert r.status_code == 422 and "art. 14" in r.json()["message"]
    r = clients["agent"].post("/api/tiers", {**FICHE, "nom": "X", "pieceType": "Passeport", "pieceNumero": "1", "objetRelation": ""}, **H)
    assert r.status_code == 422 and "objet et nature de la relation" in r.json()["message"]   # A8 : loi 22/068, art. 47
    # A7 : une activité déclarée demande la pièce d'habilitation (loi 22/068, art. 33, al. 4 ; Instr. BCC 15, art. 13, al. 2)
    r = clients["agent"].post("/api/tiers", {**FICHE, "nom": "X", "pieceType": "Passeport", "pieceNumero": "1", "secteurActivite": "Primaire"}, **H)
    assert r.status_code == 422 and "habilitation" in r.json()["message"]
    t = clients["agent"].post("/api/tiers", {**FICHE, "nom": "X", "pieceType": "Passeport", "pieceNumero": "1", "secteurActivite": "Primaire",
                                             "habilitationReference": "Patente 0412/2026"}, **H).json()
    assert t["habilitationReference"] == "Patente 0412/2026"
    r = clients["chef"].post(f"/api/tiers/{t['id']}/visa", {}, **H)
    assert r.status_code == 422 and "habilitation" in r.json()["message"], r.content
    assert clients["agent"].post(f"/api/tiers/{t['id']}/specimen", {"copieHabilitation": PNG}, **H).status_code == 200


def test_signaletique_bic(clients, journee):
    """Instr. BCC 65, art. 3 et 5 : données signalétiques transmises aux bureaux d'information sur le crédit ; numéro d'identification national d'une
    personne physique, lorsqu'il existe ; numéro d'identification nationale et numéro d'impôt d'une personne morale (registre T386)"""
    agent, chef = clients["agent"], clients["chef"]
    # personne physique : facultatif, relu sur la fiche
    p = agent.post("/api/tiers", {**FICHE, "nom": "Mbala", "pieceType": "Passeport", "pieceNumero": "NIN-1", "identificationNational": " 1-0412-55 "}, **H)
    assert p.status_code == 200, p.content
    assert agent.get(f"/api/tiers/{p.json()['id']}").json()["identificationNational"] == "1-0412-55"
    sans = agent.post("/api/tiers", {**FICHE, "nom": "Sans", "pieceType": "Passeport", "pieceNumero": "NIN-2"}, **H)
    assert sans.status_code == 200 and sans.json()["identificationNational"] == ""          # « lorsqu'il existe »
    # personne morale : identification nationale et numéro d'impôt, à la création et à la modification
    sig = {**REP, "nom": "Ilunga", "prenom": "Paul", "pieceType": "Passeport", "pieceNumero": "OP9", "signature": "data:image/png;base64,iVBORw0KGgo="}
    e = agent.post("/api/tiers/entreprises", {**FICHE, **ACTIVITE, "typeClient": "Entreprises privées", "zone": "Matete", "nom": "Boulangerie Kinsaku SARL",
                   "formeJuridique": "Société à responsabilité limitée", "registre": "CD/KNG/RCCM/24-B-00001", "adresse": "Matete, avenue Kinsaku",
                   "dirigeant": {**sig, "signature": None}, "signataires": [sig], "idNat": "01-83-N12345A", "numeroImpot": "A1234567B"}, **H)
    assert e.status_code == 200, e.content
    assert (e.json()["idNat"], e.json()["numeroImpot"]) == ("01-83-N12345A", "A1234567B")
    deposer_statuts(agent, e.json()["id"])
    assert chef.post(f"/api/tiers/{e.json()['id']}/visa", **H).status_code == 200
    t = agent.get(f"/api/tiers/{e.json()['id']}").json()
    r = agent.post(f"/api/tiers/{t['id']}/modification", {**t, "numeroImpot": "A7654321C", "dirigeant": {k: v for k, v in t["dirigeant"].items() if k not in ("photo", "specimen", "copiePiece", "copiePouvoir")},
                                                         "signataires": [{**x, "existant": True} for x in t["signataires"]], "membres": []}, **H)
    assert r.status_code == 200, r.content
    assert (r.json()["idNat"], r.json()["numeroImpot"]) == ("01-83-N12345A", "A7654321C")
    # groupement sans personnalité juridique : pas de numéro de personne morale ; le numéro de chaque membre se note avec lui
    mb = {**REP, "nom": "Mbuyi", "prenom": "Anne", "pieceType": "Carte d'électeur", "pieceNumero": "1-0412-7777", "qualite": "", "copiePouvoir": None,
          "identificationNational": "1-0412-99"}
    g = agent.post("/api/tiers/groupes", {**FICHE, "typeClient": "", "formeJuridique": "Groupement sans personnalité juridique", "nom": "Grp Kinsaku 9",
                                          "adresse": "Matete", "origineFonds": "", "membres": [mb], "nbFemmes": 1, "idNat": "X", "numeroImpot": "Y"}, **H)
    assert g.status_code == 200, g.content
    assert (g.json()["idNat"], g.json()["numeroImpot"], g.json()["membres"][0]["identificationNational"]) == ("", "", "1-0412-99")


def test_enrolement_entreprise(clients, journee):
    agent = clients["agent"]
    sig = {**REP, "nom": "Ilunga", "prenom": "Paul", "pieceType": "Passeport", "pieceNumero": "OP9", "signature": "data:image/png;base64,iVBORw0KGgo="}
    base = {**FICHE, **ACTIVITE, "typeClient": "Entreprises privées", "zone": "Matete", "nom": "Boulangerie Kinsaku SARL", "formeJuridique": "Société à responsabilité limitée",
            "registre": "CD/KNG/RCCM/24-B-00001", "adresse": "Matete, avenue Kinsaku", "dirigeant": {**sig, "signature": None}, "signataires": [sig]}
    def refus(corps):
        r = agent.post("/api/tiers/entreprises", corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "zone" in refus({**base, "zone": ""})
    assert "À remplir : activité" in refus({**base, "secteurActivite": "", "typeActivite": ""})   # Instr. BCC 15, art. 17 ; loi 22/068, art. 34, al. 3
    assert "forme juridique" in refus({**base, "formeJuridique": ""})
    assert "Type inconnu" in refus({**base, "typeClient": "Client"})
    assert "Signataire 1 : à remplir : nom" in refus({**base, "signataires": [{**sig, "nom": ""}]})
    assert "Dirigeant" in refus({**base, "dirigeant": {**sig, "pieceType": "Badge"}})
    assert "Dirigeant : à remplir" in refus({**base, "dirigeant": None})        # loi 22/068, art. 34, al. 4 (confrontation du 21/11/2026, E1)
    assert "origine des fonds" in refus({**base, "origineFonds": ""})                # A8 : Instr. BCC 15, art. 17 b
    # mentions complètes (loi 22/068, art. 31 et 33 ; Instr. BCC 15, art. 13 et 16)
    assert "date de naissance" in refus({**base, "dirigeant": {**sig, "naissance": ""}})
    assert "qualité ou pouvoir" in refus({**base, "signataires": [{**sig, "qualite": ""}]})
    assert "adresse" in refus({**base, "dirigeant": {**sig, "quartier": ""}})
    # copies de la pièce et du pouvoir (Instr. BCC 15, art. 12, al. 2 et 29 ; loi 22/068, art. 33, al. 2)
    assert "Signataire 1 : copie de la pièce d'identité à charger" in refus({**base, "signataires": [{**sig, "copiePiece": ""}]})
    assert "Dirigeant : copie du pouvoir de représentation à charger" in refus({**base, "dirigeant": {**sig, "copiePouvoir": None}})
    r = agent.post("/api/tiers/entreprises", base, **H)
    assert r.status_code == 200, r.content
    t = r.json()
    assert (t["type"], t["nom"], t["zone"], t["registre"], t["dirigeant"]["nom"], len(t["signataires"]), t["specimen"]) == \
        ("morale", "Boulangerie Kinsaku SARL", "Matete", "CD/KNG/RCCM/24-B-00001", "Ilunga", 1, True)
    assert any(x["id"] == t["id"] for x in agent.get("/api/tiers?q=boulangerie").json())
    assert ident("select agent_economique from tiers where id = %s", (t["id"],)) == "Entreprises privées"
    assert ident("select count(*) from representant where tiers_id = %s and copie_piece is not null and copie_pouvoir is not null", (t["id"],)) == 2
    assert (t["dirigeant"]["copiePiece"], t["dirigeant"]["copiePouvoir"]) == (True, True)


def test_fiche_entreprise(clients, journee):
    """S38 : listes comme pour S37 (registre S38-1), Retirer côté écran (S38-2), bénéficiaire effectif dans Personnes liées (S38-3 ; Instr. BCC 15, art. 18)"""
    agent = clients["agent"]
    physique = ident("select id from tiers where type = 'physique' order by id limit 1")
    dirigeant = {**REP, "nom": "Ilunga", "prenom": "Paul", "pieceType": "Passeport", "pieceNumero": "OP9"}
    morale = agent.post("/api/tiers/entreprises", {**FICHE, **ACTIVITE, "typeClient": "Entreprises privées", "zone": "Matete", "nom": "Témoin SA",
                        "formeJuridique": "Société anonyme", "registre": "R0", "adresse": "Matete", "dirigeant": dirigeant}, **H).json()["id"]
    sens = ident("select id from agent_agence where sensibilisateur and actif order by id limit 1")
    base = {**FICHE, "typeClient": "Entreprises privées", "zone": "Matete", "nom": "Kinsaku Pain SARL", "formeJuridique": "Société à responsabilité limitée",
            "registre": "R2", "adresse": "Matete", **ACTIVITE, "pays": "", "email": "contact@exemple.cd", "sensibilisateurId": sens,
            "dirigeant": dirigeant}
    def refus(corps):
        r = agent.post("/api/tiers/entreprises", corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "Forme juridique : valeur inconnue" in refus({**base, "formeJuridique": "SARLU"})
    assert "Société à responsabilité limitée unipersonnelle" in agent.get("/api/referentiel", **H).json()["listesFiche"]["formeJuridique"]   # S38-4
    lf = agent.get("/api/referentiel", **H).json()["listesFiche"]
    assert {"Établissement public", "Administration publique (État, province, entité territoriale décentralisée)"} <= set(lf["formeJuridique"])   # S38-6
    assert {"Services à la personne et à la collectivité", "Banque, assurance, immobilier", "Support à l'entreprise"} <= set(lf["typeActivite"])   # S14-6 : ROME/RDC
    assert "Secteur d'activité : valeur inconnue" in refus({**base, "secteurActivite": "Pêche industrielle"})
    assert "Email invalide" in refus({**base, "email": "contact"})
    assert "Bénéficiaire effectif" in refus({**base, "beneficiairesEffectifs": [morale]})
    assert "Bénéficiaire effectif" in refus({**base, "liees": [physique], "beneficiairesEffectifs": [physique]})
    # un prospect n'a pas de pièce relevée : il ne peut être bénéficiaire effectif (Instr. BCC 15, art. 18, al. 2)
    prospect = agent.post("/api/prospects", {"nom": "Tshibangu", "prenom": "Anne", "naissance": "1995-03-01", "lieuNaissance": "Kinshasa", "sexe": "F",
                                             "profession": "Commerçant", "pays": "République démocratique du Congo", "ville": "Kinshasa", "quartier": "Kinsaku",
                                             "telephone": "+243 810 000 111"}, **H).json()["id"]
    assert "sans pièce relevée (prospect)" in refus({**base, "beneficiairesEffectifs": [prospect], "controleEffectifs": [{"nature": "Dirigeant principal", "part": ""}]})
    # nature du contrôle (loi 22/068, art. 34 bis) ; participation de contrôle au-delà de 25 % (art. 39, al. 2)
    assert "nature du contrôle" in refus({**base, "beneficiairesEffectifs": [physique]})
    assert "25 %" in refus({**base, "beneficiairesEffectifs": [physique], "controleEffectifs": [{"nature": "Participation de contrôle", "part": "20"}]})
    t = agent.post("/api/tiers/entreprises", {**base, "beneficiairesEffectifs": [physique], "personneExposee": True,
                                              "controleEffectifs": [{"nature": "Participation de contrôle", "part": "40,5"}]}, **H).json()
    assert t["personneExposee"] is False     # personne physique seulement (loi 22/068, art. 3, 40° ; plan 3.9)
    assert (t["formeJuridique"], t["secteurActivite"], t["email"], t["beneficiairesEffectifs"], t["liees"], t["controleEffectifs"]) == \
        ("Société à responsabilité limitée", "Tertiaire", "contact@exemple.cd", [physique], [], [{"nature": "Participation de contrôle", "part": "40,50"}])
    # copie des statuts et du registre avant le visa (loi 22/068, art. 34 ; confrontation du 21/11/2026, E1)
    r = clients["chef"].post(f"/api/tiers/{t['id']}/visa", {}, **H)
    assert r.status_code == 422 and "copie des statuts" in r.json()["message"], r.content
    deposer_statuts(agent, t["id"])
    assert t["sensibilisateurId"] == sens or sens is None
    # Loi 22/068, art. 53 : « le client ou un bénéficiaire effectif du client » ; une personne exposée parmi les bénéficiaires effectifs
    # d'une entreprise exige l'autorisation de la conformité avant le visa (confrontation du 21/11/2026, E3)
    from noyau.bd import executer
    chef = clients["chef"]
    executer("update tiers set personne_exposee = true where id = %s", (physique,))
    r = chef.post(f"/api/tiers/{t['id']}/visa", {}, **H)
    assert r.status_code == 422 and "bénéficiaires effectifs" in r.json()["message"], r.content
    assert any(x["tiersId"] == t["id"] and x["exposee"] for x in clients["conf"].get("/api/conformite/ppe", **H).json())
    executer("update tiers set personne_exposee = false where id = %s", (physique,))
    # E3 : le dirigeant coché « personne exposée » demande aussi l'autorisation de la conformité (art. 34 bis, 3° et art. 53)
    executer("update representant set personne_exposee = true where tiers_id = %s and role = 'dirigeant'", (t["id"],))
    r = chef.post(f"/api/tiers/{t['id']}/visa", {}, **H)
    assert r.status_code == 422 and "conformité" in r.json()["message"], r.content
    executer("update representant set personne_exposee = false where tiers_id = %s", (t["id"],))
    assert chef.post(f"/api/tiers/{t['id']}/visa", {}, **H).status_code == 200


def test_enrolement_groupe(clients, journee):
    agent = clients["agent"]
    mb = {**REP, "nom": "Mbuyi", "prenom": "Anne", "pieceType": "Carte d'électeur", "pieceNumero": "1-0412-7777", "signature": "data:image/png;base64,iVBORw0KGgo="}
    base = {**ASSOCIATION, "nom": "Mamans de Kinsaku", "nbHommes": 0, "nbFemmes": 12, "membres": [mb]}
    def refus(corps):
        r = agent.post("/api/tiers/groupes", corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    # la forme juridique, toujours remplie, dit si le groupe a la personnalité juridique (Instr. BCC 15, art. 17 et 21)
    assert "forme juridique" in refus({**base, "formeJuridique": ""})
    assert "forme juridique" in refus({**base, "typeClient": "Association", "formeJuridique": ""})
    assert "Nombre" in refus({**base, "nbFemmes": -1})
    assert "Membre 1 : Type de pièce non admis" in refus({**base, "membres": [{**mb, "pieceType": "Badge"}]})
    assert "Membre 1 : copie de la pièce d'identité à charger" in refus({**base, "membres": [{**mb, "copiePiece": None}]})
    # groupe doté de la personnalité juridique : acte, activité, dirigeant, provenance des fonds, pouvoir des membres
    # (Instr. BCC 15, art. 11, 16, 17 a et b, 21 ; loi 22/068, art. 34, al. 1, 3 et 4 ; art. 34 bis, 3°)
    assert "n° du registre ou de l'acte" in refus({**base, "registre": ""})
    assert "À remplir : activité" in refus({**base, "secteurActivite": "", "typeActivite": ""})
    assert "Dirigeant : à remplir" in refus({**base, "dirigeant": None})
    assert "Dirigeant : copie du pouvoir" in refus({**base, "dirigeant": {**base["dirigeant"], "copiePouvoir": None}})
    assert "origine des fonds" in refus({**base, "origineFonds": ""})
    assert "Membre 1 : à remplir : qualité ou pouvoir" in refus({**base, "membres": [{**mb, "qualite": ""}]})
    assert "Membre 1 : copie du pouvoir" in refus({**base, "membres": [{**mb, "copiePouvoir": None}]})
    r = agent.post("/api/tiers/groupes", {**base, "images": {}}, **H)
    assert r.status_code == 200, r.content
    t = r.json()
    assert (t["type"], t["nom"], t["nbFemmes"], len(t["membres"]), t["membres"][0]["specimen"], t["statut"]) == ("groupe", "Mamans de Kinsaku", 12, 1, True, "a_viser")
    assert (t["typeClient"], t["dirigeant"]["nom"], t["dirigeant"]["copiePouvoir"], t["registre"]) == ("Association", "Kalala", True, "F.92/0412/2020")
    assert ident("select agent_economique from tiers where id = %s", (t["id"],)) == "Institutions sans but lucratif"
    # copie des statuts et de l'acte avant le visa, comme une personne morale (loi 22/068, art. 34, al. 1 ; Instr. BCC 15, art. 17 a et 29)
    chef = clients["chef"]
    r = chef.post(f"/api/tiers/{t['id']}/visa", {}, **H)
    assert r.status_code == 422 and "copie des statuts" in r.json()["message"], r.content
    deposer_statuts(agent, t["id"])
    # dirigeant coché « personne exposée » : l'autorisation de la conformité d'abord (loi 22/068, art. 34 bis, 3° et 53 ; Instr. BCC 15, art. 64)
    from noyau.bd import executer
    executer("update representant set personne_exposee = true where tiers_id = %s and role = 'dirigeant'", (t["id"],))
    r = chef.post(f"/api/tiers/{t['id']}/visa", {}, **H)
    assert r.status_code == 422 and "conformité" in r.json()["message"], r.content
    executer("update representant set personne_exposee = false where tiers_id = %s", (t["id"],))
    assert chef.post(f"/api/tiers/{t['id']}/visa", {}, **H).status_code == 200
    # groupement sans personnalité juridique : rien de cela n'est exigé ; ses membres sont des personnes physiques
    g = agent.post("/api/tiers/groupes", {**FICHE, "typeClient": "", "formeJuridique": "Groupement sans personnalité juridique", "nom": "Grp Kinsaku 3",
                                          "adresse": "Matete", "origineFonds": "", "membres": [{**mb, "qualite": "", "copiePouvoir": None}], "nbFemmes": 3}, **H)
    assert g.status_code == 200, g.content
    assert (g.json()["typeClient"], g.json()["dirigeant"]) == ("Groupement solidaire", None)
    assert chef.post(f"/api/tiers/{g.json()['id']}/visa", {}, **H).status_code == 200


def test_fiche_groupe(clients, journee):
    """S39 : listes comme pour S37 et S38 (registre S39-1), type de groupe de S14f (S39-2), Catégorie de groupe de S14j"""
    from noyau.bd import executer
    agent = clients["agent"]
    ins = ident("select institution_id from agence order by id limit 1")
    executer("insert into liste_reference (institution_id, liste, code, libelle) values (%s, 'categorie_groupe', 'G1', 'Groupe de femmes')", (ins,))
    executer("insert into liste_reference (institution_id, liste, code, libelle) values (%s, 'type_groupe', '9', 'Tontine')", (ins,))
    base = {**FICHE, "typeClient": "Tontine", "formeJuridique": "Groupement sans personnalité juridique", "nom": "Tontine Kinsaku", "adresse": "Matete", "membres": [], "secteurActivite": "Primaire",
            "nbHommes": 0, "nbFemmes": 3, "email": "tontine@exemple.cd"}   # catégorie calculée (plan d'allègement, point 2.5)
    def refus(corps):
        r = agent.post("/api/tiers/groupes", corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "Forme juridique : valeur inconnue" in refus({**base, "formeJuridique": "ASBL de fait"})
    assert "Forme juridique : valeur inconnue" in refus({**base, "formeJuridique": "Société anonyme"})                  # forme de société : pas pour un groupe (S39-5)
    assert agent.get("/api/referentiel", **H).json()["listesFiche"]["formeJuridiqueGroupe"][2] == "Organisation non gouvernementale (ONG)"
    assert "Email invalide" in refus({**base, "email": "tontine"})
    assert "Sensibilisateur inconnu" in refus({**base, "sensibilisateurId": 999999})
    r = agent.post("/api/tiers/groupes", base, **H); assert r.status_code == 200, r.content
    t = r.json()
    assert (t["typeClient"], t["categorie"], t["secteurActivite"], t["email"]) == ("Tontine", "Groupe de femmes", "Primaire", "tontine@exemple.cd")
    assert ident("select agent_economique from tiers where id = %s", (t["id"],)) == "menages"   # groupement sans personnalité juridique : ses membres sont des personnes physiques (registre S39-2)
    assert "Tontine" in agent.get("/api/referentiel", **H).json()["typesGroupe"]


def test_visa_client(clients, journee):
    agent, chef = clients["agent"], clients["chef"]
    t = agent.post("/api/tiers", {**FICHE, "nom": "Tshala", "pieceType": "Passeport", "pieceNumero": "OP2", "premierDepot": 200000}, **H).json()
    def refus(corps):
        r = chef.post(f"/api/tiers/{t['id']}/visa", corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "précède" in refus({"dateVisa": "2026-11-01"})
    assert "dépasser" in refus({"dateVisa": "2026-11-06"})
    assert "intitulé" in refus({"intitule": " "})
    r = chef.post(f"/api/tiers/{t['id']}/visa", {"dateVisa": "2026-11-05", "intitule": "TSHALA", "premierDepot": 300000}, **H)
    assert r.status_code == 200, r.content
    v = r.json()
    assert (v["statut"], v["dateVisa"], v["intitule"], v["premierDepot"]) == ("actif", "2026-11-05", "TSHALA", 300000)
    assert "pas en attente" in refus({})


def test_profil_avant_visa(clients, journee):
    """Instr. BCC 15, art. 33, al. 2 ; loi 22/068, art. 47, al. 1 : le profil de risque est évalué avant le visa ; au niveau Élevé, l'admission est approuvée
    par une autre personne que l'évaluateur (Instr. BCC 008, art. 66) ; la personne exposée déjà autorisée par la conformité (art. 64) n'attend pas d'autre approbation"""
    from noyau.bd import executer
    agent, chef, conf, compta = clients["agent"], clients["chef"], clients["conf"], clients["compta"]
    nouveau = lambda nom, numero, **x: agent.post("/api/tiers", {**FICHE, "nom": nom, "pieceType": "Passeport", "pieceNumero": numero, **x}, **H).json()
    viser = lambda t: chef.post(f"/api/tiers/{t['id']}/visa", {}, profil=False, **H)
    evaluer = lambda t, niveau: conf.post(f"/api/conformite/profils/{t['id']}", {"niveau": niveau, "motif": "Essai", "donneesRevues": True}, **H)
    approuver = lambda c, t: c.post(f"/api/conformite/profils/{t['id']}/approbation", {}, **H)
    # sans profil : refusé ; le client à viser figure dans les revues échues, à évaluer
    a = nouveau("Faible", "PR-1")
    r = viser(a); assert r.status_code == 422 and "Profil de risque : à évaluer avant le visa" in r.json()["message"], r.content
    x = next(x for x in conf.get("/api/conformite/profils", **H).json() if x["tiersId"] == a["id"])
    assert (x["niveau"], x["statutClient"], x["echue"]) == ("", "a_viser", True)
    # Faible : visa accepté ; l'approbation ne vaut que pour un profil Élevé
    assert evaluer(a, "faible").status_code == 200
    assert "niveau Élevé" in approuver(conf, a).json()["message"]
    assert viser(a).json()["statut"] == "actif"
    # Élevé : visa refusé ; l'évaluateur n'approuve pas lui-même ; sans le droit SC01 : 403 ; un autre titulaire de SC01 approuve ; le visa passe
    b = nouveau("Eleve", "PR-2")
    assert evaluer(b, "eleve").status_code == 200
    r = viser(b); assert r.status_code == 422 and "Risque élevé : l'admission attend l'approbation" in r.json()["message"], r.content
    assert "Quatre yeux" in approuver(conf, b).json()["message"]
    assert approuver(compta, b).status_code == 403
    executer("insert into profil_droit (profil_id, droit_code) select id, 'SC01' from profil where code = 'comptable'")
    v = approuver(compta, b).json()
    assert (v["niveauLibelle"], v["admissionApprouveePar"], v["admissionApprouveeLe"]) == ("Élevé", "Patrick Lumbala", "2026-11-05"), v
    assert "déjà approuvée" in approuver(compta, b).json()["message"]
    assert viser(b).json()["statut"] == "actif"
    assert "pas en attente de visa" in approuver(compta, b).json()["message"]
    # personne exposée autorisée par la conformité (art. 64) : profil Élevé, visa sans autre approbation
    c = nouveau("Expose", "PR-3", personneExposee=True)
    assert evaluer(c, "eleve").status_code == 200
    assert conf.post(f"/api/conformite/ppe/{c['id']}", {"fonction": "Député provincial", "originePatrimoine": "Indemnités", "categorie": "nationale",
                                                         "qualite": "Membre du Parlement national ou Assemblée provinciale"}, **H).status_code == 200
    assert compta.post(f"/api/conformite/ppe/{c['id']}", {"autoriser": True}, **H).json()["autorisePar"]
    assert viser(c).json()["statut"] == "actif"


def test_mise_a_jour_client(clients, journee):
    agent, caisse = clients["agent"], clients["caisse"]
    k = T("0412-000318")
    ident_ = {c: FICHE[c] for c in ("naissance", "lieuNaissance", "adresse", "pieceDelivreeLe", "pieceLieu", "pieceAutorite", "pieceExpire")}
    t0 = agent.get(f"/api/tiers/{k}").json()
    t = {**t0, **{c: v for c, v in ident_.items() if not t0.get(c)}, "prenom": t0["prenom"] or "Josée"}
    def refus(corps, tid=k):
        r = agent.post(f"/api/tiers/{tid}/modification", corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "nom" in refus({**t, "nom": ""})
    assert "art. 12 et 13" in refus({**t, "lieuNaissance": ""})            # mentions de l'identité obligatoires à la mise à jour (registre S46-3)
    assert "art. 14" in refus({**t, "pieceType": "Badge"})
    assert "propre personne liée" in refus({**t, "liees": [k]})
    r = agent.post(f"/api/tiers/{k}/modification", {**t, "telephone": "+243 990 000 001", "liees": [T("0412-000319")]}, **H)
    assert r.status_code == 200, r.content
    m = r.json()
    assert (m["statut"], m["telephone"], m["liees"]) == ("modifie_a_revalider", "+243 990 000 001", [T("0412-000319")])
    assert ident("select avant->>'telephone' from tiers_modification where tiers_id = %s", (k,)) == ""
    depot = lambda: caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H)
    r = depot()
    assert r.status_code == 422 and "à valider" in r.json()["message"]
    # S42 : validation par le chef, autre que celui qui a modifié
    chef = clients["chef"]
    assert [x["id"] for x in chef.get("/api/tiers/a-revalider").json()] == [k]
    assert agent.post(f"/api/tiers/{k}/activation", **H).status_code == 403
    t9 = chef.get(f"/api/tiers/{T('0412-000319')}").json()
    assert chef.post(f"/api/tiers/{T('0412-000319')}/modification", {**t9, **{c: v for c, v in ident_.items() if not t9.get(c)}, "prenom": t9["prenom"] or "Grâce",
                                                                     "telephone": "1"}, **H).status_code == 403   # celui qui valide ne modifie pas (registre T271)
    assert chef.post(f"/api/tiers/{k}/activation", **H).json()["statut"] == "actif"
    assert "n'attend pas" in chef.post(f"/api/tiers/{k}/activation", **H).json()["message"]
    assert depot().status_code == 200
    # S43 : informations initiales et actuelles
    h = chef.get(f"/api/tiers/{k}/modifications").json()
    assert (h[0]["avant"]["telephone"], h[0]["apres"]["telephone"], h[0]["validePar"] is not None) == ("", "+243 990 000 001", True)
    assert chef.get(f"/api/tiers/{k}/images").json() == {"photo": None, "signature": None, "copiePiece": None, "justificatifAdresse": None, "copieHabilitation": None}   # graine : pas d'image réelle


def test_connexion_avec_mot_de_passe(clients, settings):
    """Site en ligne (registre S01-2) : mot de passe vérifié, même réponse pour un identifiant inconnu et un mauvais mot de passe, liste des identifiants fermée"""
    chef, autre = clients["chef"], Client()
    connecter(chef, "gmbuyi")                                   # le chef crée un compte avec mot de passe (S05)
    ag = chef.get("/api/referentiel").json()["agence"]["id"]
    r = chef.post("/api/gestion-utilisateurs", {"nom": "Essai Test", "agenceId": ag, "login": "etest", "motDePasse": "secret-1", "confirmation": "secret-1",
                                                "portable": "+243 810 000 999"}, **H)
    assert r.status_code == 200, r.content
    settings.SANS_MOT_DE_PASSE = False
    def ouvrir(login, mdp=None):
        return autre.post("/api/session", {"login": login, **({"motDePasse": mdp} if mdp is not None else {})}, **H)
    inconnu, faux, vide = ouvrir("personne", "secret-1"), ouvrir("etest", "mauvais"), ouvrir("etest")
    assert {r.status_code for r in (inconnu, faux, vide)} == {422} and {r.json()["message"] for r in (inconnu, faux, vide)} == {"Nom d'utilisateur ou mot de passe incorrect."}
    assert ouvrir("jpmukendi", "n'importe quoi").status_code == 422        # compte de la graine : aucun mot de passe, donc fermé
    assert autre.get("/api/utilisateurs").json() == [] and autre.get("/api/session/mode").json() == {"motDePasseRequis": True}
    assert ouvrir("etest", "secret-1").status_code == 200
    assert autre.get("/api/session").json()["login"] == "etest"
    assert any(u["login"] == "jpmukendi" for u in autre.get("/api/referentiel").json()["utilisateurs"])   # après connexion : noms des rapports
    # Registre T207 : le mot de passe donné par l'administrateur se remplace à la première connexion, avant toute écriture (Instr. BCC 008, art. 16)
    assert autre.get("/api/session").json()["motDePasseAChanger"] is True
    r = autre.post("/api/credit-referentiels/demarches", {"libelle": "Essai"}, **H)
    assert r.status_code == 403 and "Changez d'abord votre mot de passe" in r.json()["message"]
    changer = lambda corps: autre.post("/api/session/mot-de-passe", corps, **H)
    assert changer({"ancien": "mauvais", "nouveau": "secret-9a", "confirmation": "secret-9a"}).json()["message"] == "Mot de passe actuel incorrect."
    assert "Confirmation" in changer({"ancien": "secret-1", "nouveau": "secret-9a", "confirmation": "secret-9b"}).json()["message"]
    assert "différent de l'actuel" in changer({"ancien": "secret-1", "nouveau": "secret-1", "confirmation": "secret-1"}).json()["message"]
    assert "8 caractères" in changer({"ancien": "secret-1", "nouveau": "court1", "confirmation": "court1"}).json()["message"]
    r = changer({"ancien": "secret-1", "nouveau": "secret-9a", "confirmation": "secret-9a"})
    assert r.status_code == 200 and r.json()["motDePasseAChanger"] is False
    autre.delete("/api/session")
    assert ouvrir("etest", "secret-1").status_code == 422 and ouvrir("etest", "secret-9a").status_code == 200
    import psycopg
    from django.db import connection
    db = connection.settings_dict       # le journal de sécurité s'écrit hors de la transaction du test
    with psycopg.connect(dbname=db["NAME"], user=db["USER"], password=db["PASSWORD"], host=db["HOST"], port=db["PORT"], autocommit=True) as c:
        assert c.execute("select count(*) from journal_securite where evenement = 'mot_de_passe_change' and login = 'etest'").fetchone()[0] == 1


def test_mise_a_jour_entreprise_groupe(clients, journee):
    """S46 : entreprise et groupe, mêmes onglets que leur enrôlement (registre S46-2) ; signataires et membres gardés, retirés ou ajoutés"""
    from noyau.bd import executer
    agent, chef = clients["agent"], clients["chef"]
    sig = {**REP, "nom": "Ilunga", "prenom": "Paul", "pieceType": "Passeport", "pieceNumero": "OP9", "signature": "data:image/png;base64,iVBORw0KGgo="}
    e = agent.post("/api/tiers/entreprises", {**FICHE, **ACTIVITE, "typeClient": "Entreprises privées", "zone": "Matete", "nom": "Boulangerie Kinsaku SARL",
                   "formeJuridique": "Société à responsabilité limitée", "registre": "CD/KNG/RCCM/24-B-00001", "adresse": "Matete, avenue Kinsaku",
                   "dirigeant": {**sig, "signature": None}, "signataires": [sig]}, **H).json()["id"]
    g = agent.post("/api/tiers/groupes", {**ASSOCIATION, "nom": "Mamans de Kinsaku", "nbHommes": 0, "nbFemmes": 12,
                   "membres": [{**sig, "pieceNumero": "OP8"}, {**sig, "nom": "Mbuyi", "pieceNumero": "OP7"}]}, **H).json()["id"]
    deposer_statuts(agent, e)
    for x in (e, g):
        assert chef.post(f"/api/tiers/{x}/visa", **H).status_code == 200
    def corps(tid):
        t = agent.get(f"/api/tiers/{tid}").json()
        sans = lambda r: {k: v for k, v in r.items() if k not in ("photo", "specimen", "copiePiece", "copiePouvoir")}
        return t, {**t, "dirigeant": sans(t["dirigeant"]) if t["dirigeant"] else None,
                   "signataires": [{**r, "existant": True} for r in t["signataires"]], "membres": [{**r, "existant": True} for r in t["membres"]]}
    t, c = corps(e)
    nouveau = {**REP, "nom": "Kabila", "postnom": "", "prenom": "Rose", "pieceType": "Carte d'électeur", "pieceNumero": "9-0412-0001", "pieceExpire": "2031-01-01"}
    r = agent.post(f"/api/tiers/{e}/modification", {**c, "signataires": c["signataires"] + [{**nouveau, "existant": True}]}, **H)
    assert r.status_code == 422 and "Signataire" in r.json()["message"] and "inconnu" in r.json()["message"]
    r = agent.post(f"/api/tiers/{e}/modification", {**c, "registre": "", "signataires": c["signataires"] + [nouveau]}, **H)
    assert r.status_code == 422 and "registre" in r.json()["message"]
    r = agent.post(f"/api/tiers/{e}/modification", {**c, "centreActivite": "Lemba", "signataires": c["signataires"] + [nouveau]}, **H)
    assert r.status_code == 200, r.content
    m = r.json()
    assert (m["statut"], m["centreActivite"], len(m["signataires"])) == ("modifie_a_revalider", "Lemba", len(t["signataires"]) + 1)
    assert [x["specimen"] for x in m["signataires"][:len(t["signataires"])]] == [x["specimen"] for x in t["signataires"]]   # images gardées
    # registre T45 : une fiche enregistrée avant la règle des copies reste telle quelle ; une nouvelle pièce du dirigeant les exige
    executer("update representant set copie_piece = null, copie_pouvoir = null where tiers_id = %s", (e,))
    t, c = corps(e)
    r = agent.post(f"/api/tiers/{e}/modification", c, **H)
    assert r.status_code == 200, r.content
    r = agent.post(f"/api/tiers/{e}/modification", {**c, "dirigeant": {**c["dirigeant"], "pieceNumero": "OP10"}}, **H)
    assert r.status_code == 422 and "Dirigeant : copie de la pièce d'identité à charger" in r.json()["message"]
    t, c = corps(g)
    # groupe doté de la personnalité juridique : dirigeant et acte gardés à la mise à jour (Instr. BCC 15, art. 10, 17 et 21)
    r = agent.post(f"/api/tiers/{g}/modification", {**c, "dirigeant": None}, **H)
    assert r.status_code == 422 and "Dirigeant : à remplir" in r.json()["message"]
    r = agent.post(f"/api/tiers/{g}/modification", {**c, "registre": ""}, **H)
    assert r.status_code == 422 and "registre ou de l'acte" in r.json()["message"]
    r = agent.post(f"/api/tiers/{g}/modification", {**c, "nbFemmes": 20, "membres": c["membres"][1:]}, **H)
    assert r.status_code == 200, r.content
    assert r.json()["dirigeant"]["nom"] == "Kalala" and r.json()["dirigeant"]["copiePiece"] is True
    assert (r.json()["nbFemmes"], len(r.json()["membres"]), r.json()["statut"]) == (20, len(t["membres"]) - 1, "modifie_a_revalider")
    # E8 : le membre retiré reste en base, avec sa signature, sa date de retrait et son auteur (loi 22/068, art. 48)
    assert ident("select count(*) from representant where tiers_id = %s and retire_le is not null and retire_par is not null and signature is not null", (g,)) == 1


def test_adhesion_apres_visa(clients, journee):
    caisse, chef, agent = clients["caisse"], clients["chef"], clients["agent"]
    t = agent.post("/api/tiers", {**FICHE, "nom": "Tshala", "postnom": "Muana", "prenom": "Marie", "naissance": "1990-02-01", "pieceType": "Carte d'électeur",
                                  "pieceNumero": "1-0412-0999", "pieceExpire": "2031-01-01", "adresse": "Matete"}, **H).json()
    corps = {"cle": cle(), "tiersId": t["id"], "parts": 3, "depot": 0, "coupures": {"5000": 2, "1000": 2}}
    assert "visa" in caisse.post("/api/guichet/adhesions", corps, **H).json()["message"]
    assert agent.post(f"/api/tiers/{t['id']}/visa", **H).status_code == 403                 # l'agent n'est pas chef
    assert chef.post(f"/api/tiers/{t['id']}/visa", **H).status_code == 200
    # Frais d'adhésion paramétrés (S16) : le compte est contrôlé sur le plan dès le paramétrage (règle T16)
    f = chef.post("/api/parametrage/frais", {"typeOperation": "ADHESION", "libelle": "Droit d'entrée", "fondement": "droit_adhesion"}, **H).json()
    chef.post("/api/parametrage/frais-adhesion", {"fraisId": f["id"], "nature": "Montant", "valeur": 200000, "compte": "72890000", "typesMembre": ["Physique"]}, **H)
    assert "billetage" in caisse.post("/api/guichet/adhesions", corps, **H).json()["message"]      # 12 000 de parts + 2 000 de frais
    prevu = caisse.get(f"/api/tiers/{t['id']}/compte-adhesion", **H).json()["numero"]            # le numéro affiché avant l'adhésion (registre S73-6)
    assert caisse.post("/api/guichet/adhesions", {**corps, "coupures": {"5000": 2, "1000": 4}}, **H).status_code == 200
    assert caisse.get(f"/api/tiers/{t['id']}/parts").json() == 3
    assert [c["devise"] for c in caisse.get(f"/api/tiers/{t['id']}/comptes").json()] == ["CDF"]
    assert [c["numero"] for c in caisse.get(f"/api/tiers/{t['id']}/comptes").json()] == [f"{t['numero']}-02"] == [prevu]   # S17-6 : sans règle, suffixe du produit CDF
    assert ident("select sum(montant_devise) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like '728%%'") == 200000
    assert caisse.get(f"/api/tiers/{t['id']}/adhesion").json() == ident("select date_comptable::text from journee_comptable where statut = 'ouverte'")   # S43, registre S43-2
    # S41 : après l'encaissement de l'adhésion, les frais ne se modifient plus (registre S41-1, PCCI § 3.4)
    r = chef.post(f"/api/tiers/{t['id']}/frais", {"frais": [{"fraisId": f["id"], "montant": 100000}]}, **H)
    assert r.status_code == 422 and "déjà encaissée" in r.json()["message"]
    assert balance_equilibree(caisse)


def test_ouverture_compte_gratuite(clients, journee):
    """V018-1 : l'ouverture de compte est gratuite sans condition (Instr. BCC 37, art. 3 ; annexe, point 1) ; à l'adhésion, seuls la part sociale et
    le droit d'adhésion d'une coopérative se perçoivent (loi 002/2002, art. 22, 2° et 5°) ; registre T350"""
    from django.db import transaction
    from noyau.bd import executer, valeur
    caisse, chef, agent = clients["caisse"], clients["chef"], clients["agent"]
    r = chef.post("/api/parametrage/frais", {"typeOperation": "ADHESION", "libelle": "Frais d'ouverture", "fondement": "autorisation_bcc", "autorisationBcc": "BCC/DSIF/2026/040"}, **H)
    assert r.status_code == 422 and "Aucun frais à l'ouverture de compte" in r.json()["message"] and "Instr. BCC 37, art. 3" in r.json()["message"], r.content
    f = chef.post("/api/parametrage/frais", {"typeOperation": "ADHESION", "libelle": "Droit d'entrée", "fondement": "droit_adhesion"}, **H).json()
    chef.post("/api/parametrage/frais-adhesion", {"fraisId": f["id"], "nature": "Montant", "valeur": 200000, "compte": "72890000", "typesMembre": ["Physique"]}, **H)
    with pytest.raises(Exception, match="frais_adhesion_gratuite"), transaction.atomic():      # la base refuse aussi un frais d'ouverture nouveau
        executer("insert into frais (institution_id, type_operation, libelle, fondement, autorisation_bcc) select institution_id, 'ADHESION', 'Carnet', 'autorisation_bcc', 'X' from frais where id = %s", (f["id"],))
    # Un frais d'adhésion ancien, sans fondement, n'est plus encaissé
    ancien = valeur("insert into frais (institution_id, type_operation, libelle) select institution_id, 'ADHESION', 'Carnet' from frais where id = %s returning id", (f["id"],))
    executer("insert into parametrage_frais_adhesion (frais_id, type_membre, nature, valeur, compte) values (%s, 'physique', 'montant', 300000, '72890000')", (ancien,))
    # Un frais d'adhésion ancien au fondement de la BCC, d'avant la contrainte : ni encaissé ni publié aux conditions de banque (Instr. BCC 40, art. 6)
    executer("alter table frais drop constraint frais_adhesion_gratuite")
    bcc = valeur("""insert into frais (institution_id, type_operation, libelle, fondement, autorisation_bcc) select institution_id, 'ADHESION', 'Frais d''ouverture',
                    'autorisation_bcc', 'BCC/DSIF/2026/040' from frais where id = %s returning id""", (f["id"],))
    executer("alter table frais add constraint frais_adhesion_gratuite check (type_operation <> 'ADHESION' or fondement is distinct from 'autorisation_bcc') not valid")
    executer("insert into parametrage_frais_adhesion (frais_id, type_membre, nature, valeur, compte) values (%s, 'physique', 'montant', 100000, '72890000')", (bcc,))
    publies = lambda: {x["libelle"] for x in chef.get("/api/parametrage/conditions-banque", **H).json()["frais"] if x["operation"] == "ADHESION"}
    assert "Droit d'entrée" in publies() and not {"Carnet", "Frais d'ouverture"} & publies()
    t = agent.post("/api/tiers", {**FICHE, "nom": "Tshala", "postnom": "Muana", "prenom": "Marie", "naissance": "1990-02-01", "pieceType": "Carte d'électeur",
                                  "pieceNumero": "1-0412-0998", "pieceExpire": "2031-01-01", "adresse": "Matete"}, **H).json()
    assert chef.post(f"/api/tiers/{t['id']}/visa", **H).status_code == 200
    assert [x["libelle"] for x in chef.get(f"/api/tiers/{t['id']}/frais").json()] == ["Part sociale standard", "Droit d'entrée"]
    assert caisse.post("/api/guichet/adhesions", {"cle": cle(), "tiersId": t["id"], "parts": 3, "depot": 0, "coupures": {"5000": 2, "1000": 4}}, **H).status_code == 200
    assert ident("select sum(montant_devise) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like '728%%'") == 200000
    # Dans une institution de microfinance, aucun frais ne se perçoit à l'adhésion
    executer("update institution set profil = 'societe_microfinance'")
    assert [x["libelle"] for x in chef.get(f"/api/tiers/{T('0412-000318')}/frais").json()] == ["Part sociale standard"]
    assert "Droit d'entrée" not in publies()
    executer("update institution set profil = 'coopec'")
    assert balance_equilibree(caisse)


def test_fermeture(clients, journee):
    caisse, chef = clients["caisse"], clients["chef"]
    j, s = journee
    caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000319-02"), "montant": 2000000, "coupures": {"20000": 1}, "mandataire": ""}, **H)
    assert "caisses arrêtées" in chef.post(f"/api/journees/{j['id']}/fermeture", **H).json()["message"]
    for d in ("CDF", "USD"):
        th = caisse.get(f"/api/caisses/{s['id']}/theorique?devise={d}").json()
        caisse.post(f"/api/caisses/{s['id']}/billetages", {"devise": d, "compte": th}, **H)
    for b in chef.get("/api/billetages/a-valider").json():
        chef.post(f"/api/billetages/{b['id']}/validation", **H)
    assert chef.post(f"/api/journees/{j['id']}/fermeture", **H).json()["statut"] == "fermee"
    assert caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000319-02"), "montant": 2000000, "coupures": {"20000": 1}, "mandataire": ""}, **H).status_code == 422


def test_quatre_yeux_billetage(clients):
    chef, caisse = clients["chef"], clients["caisse"]
    connecter(chef, "jpmukendi"); connecter(caisse, "engalula")
    chef.post("/api/journees", {"date": "2026-11-05"}, **H)
    s = caisse.post("/api/caisses", {"guichetId": G2()}, **H).json()
    th = caisse.get(f"/api/caisses/{s['id']}/theorique?devise=CDF").json()
    b = caisse.post(f"/api/caisses/{s['id']}/billetages", {"devise": "CDF", "compte": th}, **H).json()
    assert caisse.post(f"/api/billetages/{b['id']}/validation", **H).status_code == 403


def test_grand_livre_immuable(clients, journee):
    from django.db import connection, DatabaseError
    with pytest.raises(DatabaseError, match="contre-passation"):
        with connection.cursor() as c:
            c.execute("update ecriture set libelle = 'x' where id = (select min(id) from ecriture)")


def test_billetage_valide_une_seule_fois(clients, journee):
    _, s = journee
    chef, caisse = clients["chef"], clients["caisse"]
    th = caisse.get(f"/api/caisses/{s['id']}/theorique?devise=CDF").json()
    b = caisse.post(f"/api/caisses/{s['id']}/billetages", {"devise": "CDF", "compte": th}, **H).json()
    assert chef.post(f"/api/billetages/{b['id']}/validation", **H).status_code == 200
    r = chef.post(f"/api/billetages/{b['id']}/validation", **H)
    assert r.status_code == 422 and "déjà validé" in r.json()["message"]


def test_validation_compte_comptable(clients, journee):
    """S80-2 : la troisième case de la validation est le solde du compte comptable du guichet ; un dépôt l'augmente de son montant"""
    _, s = journee
    caisse = clients["caisse"]
    avant = caisse.get(f"/api/caisses/{s['id']}/solde-comptable?devise=CDF").json()
    assert caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 5000000, "coupures": {"20000": 2, "10000": 1}, "mandataire": ""}, **H).status_code == 200
    assert caisse.get(f"/api/caisses/{s['id']}/solde-comptable?devise=CDF").json() == avant + 5000000


def test_ecart_de_caisse(clients, journee):
    """S80-5 : à la validation, un manquant passe au débit de 671, un excédent au crédit de 7790, par le compte du guichet ;
    le compte comptable rejoint le solde réel du billetage (PCCI 671 et 7790)"""
    _, s = journee
    chef, caisse = clients["chef"], clients["caisse"]
    solde = lambda d: caisse.get(f"/api/caisses/{s['id']}/solde-comptable?devise={d}").json()
    th = caisse.get(f"/api/caisses/{s['id']}/theorique?devise=CDF").json()
    v = max(th, key=lambda k: float(k)); compte = {**th, v: th[v] - 1}      # un billet de moins que prévu : manquant
    avant = solde("CDF")
    b = caisse.post(f"/api/caisses/{s['id']}/billetages", {"devise": "CDF", "compte": compte}, **H).json()
    assert chef.post(f"/api/billetages/{b['id']}/validation", **H).status_code == 200
    manque = round(float(v) * 100)
    assert solde("CDF") == avant - manque
    assert ident("""select c.numero from ligne_ecriture l join compte c on c.id = l.compte_id join billetage b on b.ecriture_ecart_id = l.ecriture_id
                    where b.id = %s and l.sens = 'D'""", (b["id"],)) == "67100000"
    thu = caisse.get(f"/api/caisses/{s['id']}/theorique?devise=USD").json()
    avant = solde("USD")
    b = caisse.post(f"/api/caisses/{s['id']}/billetages", {"devise": "USD", "compte": {**thu, "10": thu.get("10", 0) + 1}}, **H).json()   # un billet de 10 USD de plus : excédent
    assert chef.post(f"/api/billetages/{b['id']}/validation", **H).status_code == 200
    assert solde("USD") == avant + 1000
    assert ident("""select c.numero from ligne_ecriture l join compte c on c.id = l.compte_id join billetage b on b.ecriture_ecart_id = l.ecriture_id
                    where b.id = %s and l.sens = 'C'""", (b["id"],)) == "77900000"
    assert balance_equilibree(caisse)


def test_part_sociale_frais_adhesion(clients):
    """S16 : la part sociale est la ligne « Part sociale standard » des frais d'adhésion (capture p. 89) ; compte 103 du membre (PCCI) ;
    une seule valeur, celle des statuts (loi 002/2002, art. 20) ; registre S16-11"""
    chef = clients["chef"]; connecter(chef, "jpmukendi")
    def refus(chemin, c):
        r = chef.post(chemin, c, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    from noyau.bd import lignes
    parts = {x["type_membre"]: x for x in lignes("select id, type_membre, frais_id, compte, valeur from parametrage_frais_adhesion where compte like '103%%' and supprime_le is null")}
    assert {k: (v["compte"], v["valeur"]) for k, v in parts.items()} == {"physique": ("10300000", 400000), "morale": ("10320000", 400000), "groupe": ("10310000", 400000)}
    assert not any(x["compte"].startswith("103") for x in chef.get("/api/parametrage/frais").json()["adhesion"])   # la part suit la fiche Société (plan 2.18 ; T134)
    assert chef.get("/api/referentiel").json()["valeurPart"] == 400000
    assert "Info société" in refus(f"/api/parametrage/frais-adhesion/{parts['physique']['id']}", {"nature": "Montant", "valeur": 500000, "compte": "10300000"})
    assert "Info société" in refus("/api/parametrage/frais", {"typeOperation": "ADHESION", "libelle": "Autre part", "fondement": "part_sociale"})
    # Nouvelle valeur des statuts, saisie dans la fiche Société avec sa date d'effet : la même sur les trois lignes
    s_ = chef.get("/api/societe").json()["institution"]
    assert "date d'effet" in refus("/api/societe", {**s_, "valeurPart": 500000, "partEffet": ""})
    assert "Modification des statuts" in refus("/api/societe", {**s_, "valeurPart": 500000, "partEffet": "2026-11-01"})       # Instr. BCC 41, art. 31 (T273)
    assert chef.post("/api/societe", {**s_, "valeurPart": 500000, "partEffet": "2026-11-01", "autorisationModifReference": "BCC/DSIF/2026/090",
                                      "autorisationModifLe": "2026-11-01"}, **H).status_code == 200
    assert chef.get("/api/referentiel").json()["valeurPart"] == 500000 and chef.get("/api/societe").json()["institution"]["partEffet"] == "2026-11-01"
    fps = parts["physique"]["frais_id"]
    assert "ne se modifie pas pour un client" in refus(f"/api/tiers/{T('0412-000318')}/frais", {"frais": [{"fraisId": fps, "montant": 1}]})


def test_compte_part_selon_nature():
    """PCCI, compte 103 selon la nature juridique du membre (registre S16-13) : banque, État, église, association, ONG en 1032"""
    from noyau.services import compte_parts
    cas = [("physique", "Client", "1030"), ("groupe", "Groupement solidaire", "1031"), ("groupe", "Association", "1032"), ("groupe", "ONG", "1032"),
           ("morale", "Banques commerciales et autres intermédiaires financiers", "1032"), ("morale", "Administration centrale", "1032"),
           ("morale", "Institutions sans but lucratif", "1032")]
    assert [compte_parts({"type": t, "type_client": c}) for t, c, _ in cas] == [x for _, _, x in cas]


def test_parametrage_frais(clients):
    chef, agent = clients["chef"], clients["agent"]
    connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    def refus(c, route, corps, methode="post"):
        r = getattr(c, methode)(route, corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert "Instr. BCC 37" in refus(chef, "/api/parametrage/frais", {"typeOperation": "DEPOT", "libelle": "FRAIS VERSEMENT"})
    assert "Droit manquant" in refus(agent, "/api/parametrage/frais", {"typeOperation": "ADHESION", "libelle": "Droit d'entrée", "fondement": "droit_adhesion"})
    f = chef.post("/api/parametrage/frais", {"typeOperation": "ADHESION", "libelle": "Droit d'entrée", "fondement": "droit_adhesion"}, **H).json()
    assert "existe déjà" in refus(chef, "/api/parametrage/frais", {"typeOperation": "ADHESION", "libelle": "Droit d'entrée", "fondement": "droit_adhesion"})
    assert "Paramétrage frais Adhésion" in refus(chef, "/api/parametrage/frais-operation", {"fraisId": f["id"], "nature": "Montant", "sousTypes": ["Personne physique"]})
    assert "Compte" in refus(chef, "/api/parametrage/frais-adhesion", {"fraisId": f["id"], "nature": "Montant", "valeur": 500000, "compte": "70A", "typesMembre": ["Physique"]})
    # Règle T16 : le compte de l'exemple du manuel (70291) n'est pas dans le plan de comptes ; S16-2 : un frais d'adhésion est un Montant
    assert "plan de comptes" in refus(chef, "/api/parametrage/frais-adhesion", {"fraisId": f["id"], "nature": "Montant", "valeur": 500000, "compte": "70291", "typesMembre": ["Physique"]})
    assert "Montant" in refus(chef, "/api/parametrage/frais-adhesion", {"fraisId": f["id"], "nature": "Taux", "valeur": 500, "compte": "72700000", "typesMembre": ["Physique"]})
    [pid] = chef.post("/api/parametrage/frais-adhesion", {"fraisId": f["id"], "nature": "Montant", "valeur": 500000, "compte": "72700000", "typesMembre": ["Physique"]}, **H).json()
    assert "Déjà paramétré" in refus(chef, "/api/parametrage/frais-adhesion", {"fraisId": f["id"], "nature": "Montant", "typesMembre": ["Physique"]})
    assert "paramétré" in chef.delete(f"/api/parametrage/frais/{f['id']}", **H).json()["message"]
    assert chef.post(f"/api/parametrage/frais-adhesion/{pid}", {"nature": "Montant", "valeur": 200000, "compte": "72700000"}, **H).status_code == 200
    lu = chef.get("/api/parametrage/frais").json()
    assert [x for x in lu["adhesion"] if x["fraisId"] == f["id"]] == [{"id": pid, "fraisId": f["id"], "typeMembre": "Physique", "valeur": 200000, "compte": "72700000", "nature": "Montant"}]
    assert lu["compteAdhesion"] == "72700000" and "Personne physique" in lu["sousTypes"] and lu["natures"] == ["Montant", "Taux"]   # S16-4, S16-8, S16-2
    assert chef.get(f"/api/tiers/{T('0412-000318')}/frais").json() == [{"fraisId": ident("select id from frais where libelle = 'Part sociale standard'"), "libelle": "Part sociale standard",
                                                                       "compte": "1030", "montant": 400000, "part": True},
                                                                      {"fraisId": f["id"], "libelle": "Droit d'entrée", "compte": "72700000", "montant": 200000, "part": False}]
    # Modifier Catégorie (S16-6) : la ligne passe de Physique à Entreprise
    assert chef.post(f"/api/parametrage/frais-adhesion/{pid}/categorie", {"typeMembre": "Personne morale"}, **H).status_code == 200
    assert next(x for x in chef.get("/api/parametrage/frais").json()["adhesion"] if x["id"] == pid)["typeMembre"] == "Personne morale"
    chef.post(f"/api/parametrage/frais-adhesion/{pid}/categorie", {"typeMembre": "Physique"}, **H)
    # Frais d'opération au taux (S16-2) sur une part sociale (S16-1), sous type de Général (S16-8)
    assert "À remplir : fondement" in refus(chef, "/api/parametrage/frais", {"typeOperation": "PART_SOCIALE", "libelle": "Frais de part"})          # écart E14
    assert "autorisation préalable de la BCC" in refus(chef, "/api/parametrage/frais", {"typeOperation": "PART_SOCIALE", "libelle": "Frais de part", "fondement": "autorisation_bcc"})
    assert "droit d'adhésion se perçoit" in refus(chef, "/api/parametrage/frais", {"typeOperation": "PART_SOCIALE", "libelle": "Frais de part", "fondement": "droit_adhesion"})
    fp = chef.post("/api/parametrage/frais", {"typeOperation": "PART_SOCIALE", "libelle": "Frais de part", "fondement": "autorisation_bcc", "autorisationBcc": "BCC/DSIF/2026/031"}, **H).json()
    assert next(x for x in chef.get("/api/parametrage/frais").json()["frais"] if x["id"] == fp["id"])["autorisationBcc"] == "BCC/DSIF/2026/031"
    assert "Taux invalide" in refus(chef, "/api/parametrage/frais-operation", {"fraisId": fp["id"], "nature": "Taux", "valeur": 20000, "compte": "72700000", "sousTypes": ["Personne physique"]})
    [po] = chef.post("/api/parametrage/frais-operation", {"fraisId": fp["id"], "nature": "Taux", "valeur": 150, "compte": "72700000", "sousTypes": ["Personne physique"]}, **H).json()
    assert chef.get("/api/parametrage/frais").json()["operations"][0]["nature"] == "Taux"
    chef.delete(f"/api/parametrage/frais-operation/{po}", **H); chef.delete(f"/api/parametrage/frais/{fp['id']}", **H)
    # S41 : montant propre au client
    k = T("0412-000318")
    assert "Droit manquant" in refus(agent, f"/api/tiers/{k}/frais", {"frais": [{"fraisId": f["id"], "montant": 0}]})
    assert "Montant" in refus(chef, f"/api/tiers/{k}/frais", {"frais": [{"fraisId": f["id"], "montant": -1}]})
    assert "pas lié" in refus(chef, f"/api/tiers/{k}/frais", {"frais": [{"fraisId": 999999, "montant": 0}]})
    assert next(x for x in chef.post(f"/api/tiers/{k}/frais", {"frais": [{"fraisId": f["id"], "montant": 100000}]}, **H).json() if x["fraisId"] == f["id"])["montant"] == 100000
    assert next(x for x in chef.get(f"/api/tiers/{T('0412-000319')}/frais").json() if x["fraisId"] == f["id"])["montant"] == 200000
    assert chef.delete(f"/api/parametrage/frais-adhesion/{pid}", **H).status_code == 200
    assert chef.delete(f"/api/parametrage/frais/{f['id']}", **H).status_code == 200
    assert [x["libelle"] for x in chef.get("/api/parametrage/frais").json()["frais"]] == []   # la part se règle dans la fiche Société (T134)


def test_groupe_solidaire(clients):
    agent = clients["agent"]
    connecter(agent, "bkasongo")
    def refus(route, corps, methode="post"):
        r = getattr(agent, methode)(route, corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    lu = agent.get("/api/groupes-solidaires").json()
    import re
    assert re.fullmatch(r"0412-\d{6}", lu["codeSuivant"]) and lu["groupes"] == []          # règle S15 en place (registre S44-2)
    assert "nom groupe" in refus("/api/groupes-solidaires", {"code": lu["codeSuivant"], "nom": ""})
    g = agent.post("/api/groupes-solidaires", {"code": lu["codeSuivant"], "nom": "Grp Kinsaku"}, **H).json()
    assert g["code"] == lu["codeSuivant"] and agent.get("/api/groupes-solidaires").json()["codeSuivant"] > g["code"]   # le compteur a avancé
    assert "existe déjà" in refus("/api/groupes-solidaires", {"code": lu["codeSuivant"], "nom": "Autre"})
    k, m = T("0412-000318"), T("0412-000319")
    lu = agent.post(f"/api/groupes-solidaires/{g['id']}/membres", {"tiersIds": [k, m]}, **H).json()
    assert [x["tiersId"] for x in lu["membres"]] == [k, m] and lu["groupes"][0]["agence"] == "Matete"
    assert "déjà membre" in refus(f"/api/groupes-solidaires/{g['id']}/membres", {"tiersIds": [k]})
    g2 = agent.post("/api/groupes-solidaires", {"code": "GS-2", "nom": "Grp Matete"}, **H).json()
    assert "déjà membre du groupe « Grp Kinsaku »" in refus(f"/api/groupes-solidaires/{g2['id']}/membres", {"tiersIds": [k]})   # registre S44-1
    assert agent.delete(f"/api/groupes-solidaires/{g2['id']}", **H).status_code == 200
    r = agent.delete(f"/api/groupes-solidaires/{g['id']}", **H); assert r.status_code == 422 and "membres" in r.json()["message"]
    agent.post(f"/api/groupes-solidaires/{g['id']}/retrait", {"tiersIds": [k, m]}, **H)
    assert agent.post(f"/api/groupes-solidaires/{g['id']}", {"code": "GS/0412/000009", "nom": "Grp Kinsaku 2"}, **H).json()["nom"] == "Grp Kinsaku 2"
    assert agent.delete(f"/api/groupes-solidaires/{g['id']}", **H).status_code == 200


def test_groupement_solidaire(clients, journee):
    """Plan d'allègement, point 3.12 : la fiche de groupement choisit ses membres parmi les fiches actives, avec les règles de l'affectation (S44-1)"""
    agent = clients["agent"]
    k, m = T("0412-000318"), T("0412-000319")
    base = {**FICHE, "typeClient": "", "formeJuridique": "Groupement sans personnalité juridique", "nom": "Grp Kinsaku", "adresse": "Matete", "membres": [], "nbFemmes": 2}
    def refus(corps, route="/api/tiers/groupes"):
        r = agent.post(route, corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "invalides" in refus({**base, "membresSolidaires": [k, k]})
    t = agent.post("/api/tiers/groupes", {**base, "membresSolidaires": [k, m]}, **H).json()
    assert t["typeClient"] == "Groupement solidaire"
    assert [x["tiersId"] for x in agent.get(f"/api/tiers/{t['id']}/membres-solidaires").json()] == [k, m]
    n = ident("select count(*) from tiers")
    assert "déjà membre du groupe « Grp Kinsaku »" in refus({**base, "nom": "Grp Matete", "membresSolidaires": [k]})
    assert ident("select count(*) from tiers") == n                                  # refus : rien n'est écrit
    a = agent.post("/api/tiers/groupes", {**base, **ASSOCIATION, "nom": "Asso", "membresSolidaires": [k]}, **H).json()
    assert agent.get(f"/api/tiers/{a['id']}/membres-solidaires").json() == []        # une association garde la saisie de ses membres


def test_prospect(clients):
    agent = clients["agent"]
    connecter(agent, "bkasongo")
    p = {"nom": "Tshibangu", "prenom": "Anne", "naissance": "1995-03-01", "lieuNaissance": "Kinshasa", "sexe": "F", "profession": "Commerçant",
         "pays": "République démocratique du Congo", "ville": "Kinshasa", "quartier": "Kinsaku", "telephone": "+243 810 000 111"}
    def refus(corps, route="/api/prospects"):
        r = agent.post(route, corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "prénoms" in refus({**p, "prenom": ""})
    assert "quartier inconnu" in refus({**p, "quartier": "Gombe"})
    assert "Email" in refus({**p, "email": "pas-un-email"})
    # profession : champ libre (registre T42)
    t = agent.post("/api/prospects", p, **H).json()
    assert (t["statut"], t["quartier"], t["profession"]) == ("prospect", "Kinsaku", "Commerçant")
    chef = clients["chef"]; connecter(chef, "jpmukendi")               # un quartier ajouté dans Localisation (S20) est proposé aussitôt
    lemba = next(c for c in chef.get("/api/localisation/commune", **H).json()["lignes"] if c["nom"] == "Lemba")
    assert chef.post("/api/localisation/quartier", {"parentId": lemba["id"], "nom": "Quartier d'essai"}, **H).status_code == 200
    assert agent.post(f"/api/prospects/{t['id']}", {**p, "quartier": "Quartier d'essai"}, **H).json()["quartier"] == "Quartier d'essai"
    assert [x["id"] for x in agent.get("/api/prospects").json()] == [t["id"]]
    assert "introuvable" in refus(p, f"/api/prospects/{T('0412-000318')}")
    # « Choisir prospect » à l'enrôlement (S37, p. 49) : le prospect devient le client, même numéro
    fiche = {**FICHE, "dateDemande": "2026-11-07", "nom": "Tshibangu", "prenom": "Anne", "sexe": "F", "pieceType": "Passeport", "pieceNumero": "OP7"}
    assert "Prospect introuvable" in refus({**fiche, "prospectId": T("0412-000318")}, "/api/tiers")
    c = agent.post("/api/tiers", {**fiche, "prospectId": t["id"]}, **H).json()
    assert (c["id"], c["numero"], c["statut"], c["quartier"], c["profession"]) == (t["id"], t["numero"], "a_viser", "Quartier d'essai", "Commerçant")
    assert agent.get("/api/prospects").json() == []


def test_type_procuration(clients):
    agent = clients["agent"]
    connecter(agent, "bkasongo")
    depart = ["Mandat général (actes d'administration)", "Mandat spécial"]   # Code civil, livre III, art. 529 et 530 (registre T132)
    assert [x["libelle"] for x in agent.get("/api/types-procuration").json()] == depart
    r = agent.post("/api/types-procuration", {"libelle": " "}, **H); assert r.status_code == 422 and "libellé" in r.json()["message"]
    t = agent.post("/api/types-procuration", {"libelle": "Procuration générale"}, **H).json()
    r = agent.post("/api/types-procuration", {"libelle": "procuration générale"}, **H); assert r.status_code == 422 and "existe déjà" in r.json()["message"]
    assert [x["libelle"] for x in agent.get("/api/types-procuration").json()] == [*depart, "Procuration générale"]
    assert agent.delete(f"/api/types-procuration/{t['id']}", **H).status_code == 200
    assert [x["libelle"] for x in agent.get("/api/types-procuration").json()] == depart
    # Registre T02 (manuel p. 12) : suppression logique ; la ligne reste en base, datée et signée ; le libellé peut être repris
    from noyau.bd import une
    r = une("select supprime_le, supprime_par from type_procuration where id = %s", (t["id"],))
    assert r and r["supprime_le"] is not None and r["supprime_par"] is not None
    assert agent.post("/api/types-procuration", {"libelle": "Procuration générale"}, **H).status_code == 200
    assert agent.delete(f"/api/types-procuration/{t['id']}", **H).status_code == 422   # une ligne supprimée ne se supprime pas deux fois


def test_motif_depart(clients):
    """S18 (p. 26) : Libellé Motif seul, unique, ordre de saisie ; la résiliation (S48) lit la même liste (registre S18-1, S18-2)"""
    chef = clients["chef"]; connecter(chef, "jpmukendi")
    l = chef.get("/api/listes/motif_depart", **H).json()
    assert l["lignes"][0]["libelle"] == "Départ du pays" and l["liste"]["sansCode"]
    def refus(corps):
        r = chef.post("/api/listes/motif_depart", corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "Libellé Motif" in refus({"code": "", "libelle": ""})
    assert "existe déjà" in refus({"code": "", "libelle": "autres"})
    m = chef.post("/api/listes/motif_depart", {"code": "", "libelle": "Mutation professionnelle"}, **H).json()["lignes"][-1]
    r = chef.post(f"/api/listes/motif_depart/{m['id']}", {"code": "", "libelle": "Mutation"}, **H)
    assert r.status_code == 200, r.content
    assert r.json()["lignes"][-1] == {**m, "libelle": "Mutation"}
    assert "Mutation" in chef.get("/api/referentiel", **H).json()["motifsDepart"]
    assert chef.post(f"/api/listes/motif_depart/{m['id']}/suppression", {}, **H).status_code == 200
    assert "Mutation" not in chef.get("/api/referentiel", **H).json()["motifsDepart"]



COUPURES = {"CDF": [20000, 10000, 5000, 1000, 500, 200, 100, 50], "USD": [100, 50, 20, 10, 5, 1]}


def vider_comptes(chef, caisse, tid):
    """Apurement avant la résiliation (registre S48-1) : retrait du solde de chaque compte au guichet (S74)"""
    for c in chef.get(f"/api/tiers/{tid}/comptes").json():
        if c["solde"]:
            reste, coupures = c["solde"] // 100, {}
            for v in COUPURES[c["devise"]]:
                if reste >= v:
                    coupures[str(v)], reste = reste // v, reste % v
            r = caisse.post("/api/guichet/retraits", {"cle": cle(), "compteId": c["id"], "montant": c["solde"], "coupures": coupures, "mandataire": ""}, **H)
            assert r.status_code == 200 and r.json()["statut"] == "validee", r.content


def test_resiliation(clients, journee):
    chef, agent, caisse = clients["chef"], clients["agent"], clients["caisse"]
    k = T("0412-000320")
    def refus(c, corps, tid=k):
        r = c.post(f"/api/tiers/{tid}/resiliation", corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert "Droit manquant" in refus(agent, {"motif": "Autres"})
    assert "motif" in refus(chef, {"motif": ""})
    assert "Motif inconnu" in refus(chef, {"motif": "Fâché"})
    assert "compte à solder : 0412-000320-02" in refus(chef, {"motif": "Décision du client"})   # registre S48-1 ; loi 002/2002, art. 27
    vider_comptes(chef, caisse, k)
    r = chef.post(f"/api/tiers/{k}/resiliation", {"motif": "Décision du client"}, **H)
    assert r.status_code == 200, r.content
    v = r.json()
    assert (v["statut"], v["motifDepart"], v["resilieLe"]) == ("resilie", "Décision du client", "2026-11-05")
    assert "déjà résilié" in refus(chef, {"motif": "Autres"})
    r = caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000320-02"), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H)
    assert r.status_code == 422 and "résilié" in r.json()["message"]


def test_photo_signature(clients):
    agent = clients["agent"]
    connecter(agent, "bkasongo")
    k = T("0412-000320")                      # Lukusa : sans specimen
    png = "data:image/png;base64,iVBORw0KGgo="
    def refus(corps):
        r = agent.post(f"/api/tiers/{k}/specimen", corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "Aucune" in refus({})
    assert "PNG ou JPEG" in refus({"signature": "data:text/html;base64,AA=="})
    t = agent.post(f"/api/tiers/{k}/specimen", {"signature": png}, **H).json()
    assert (t["specimen"], t["photo"]) == (True, False)
    agent.post(f"/api/tiers/{k}/specimen", {"photo": png}, **H)
    assert agent.get(f"/api/tiers/{k}/images").json() == {"photo": png, "signature": png, "copiePiece": None, "justificatifAdresse": None, "copieHabilitation": None}
    # écart E03 : copie de la pièce et justificatif d'adresse (Instr. BCC 15, art. 12 et 29)
    assert agent.post(f"/api/tiers/{k}/specimen", {"copiePiece": png, "justificatifAdresse": png}, **H).status_code == 200
    assert agent.get(f"/api/tiers/{k}/images").json() == {"photo": png, "signature": png, "copiePiece": png, "justificatifAdresse": png, "copieHabilitation": None}
    assert ident("select depose_par from specimen where tiers_id = %s order by id desc limit 1", (k,)) == ident("select id from utilisateur where login = 'bkasongo'")


def test_consentement(clients):
    agent = clients["agent"]
    connecter(agent, "bkasongo")
    k = T("0412-000318")
    def refus(corps):
        r = agent.post(f"/api/tiers/{k}/consentements", corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "date début" in refus({"commentaire": "x"})     # plus de case Code (T130)
    assert "précède" in refus({"code": "CR-1", "dateDebut": "2026-11-07", "dateFin": "2026-11-01"})
    l = agent.post(f"/api/tiers/{k}/consentements", {"code": "CR-1", "dateDebut": "2026-11-07", "commentaire": "Signé à la demande de crédit"}, **H).json()
    assert [(x["code"], x["dateDebut"], x["dateFin"], x["commentaire"]) for x in l] == [("CR-1", "2026-11-07", "", "Signé à la demande de crédit")]
    assert agent.get(f"/api/tiers/{k}/consentements").json() == l


def test_rapports(clients):
    agent = clients["agent"]
    connecter(agent, "bkasongo")
    l = agent.get("/api/rapports/clients").json()
    assert [x["numero"] for x in l] == ["0412-000318", "0412-000319", "0412-000320"] and all(x["creeLe"] for x in l)
    assert agent.get("/api/rapports/modifications").json() == []


def test_ed_divers_guichet(clients, journee):
    """S78 (p. 89 et 90) : opération du référentiel selon le sens, montant par devise avec billetage, écriture 570 contre le compte (registre S78-1 à S78-6)"""
    caisse, chef = clients["caisse"], clients["chef"]
    connecter(chef, "jpmukendi")
    p = chef.post("/api/operations-diverses", {"sens": "PRODUIT", "compte": "77900000", "statut": "ACTIF", "libelle": "Vente de livret d'épargne"}, **H).json()["operations"][0]
    c = next(x for x in chef.post("/api/operations-diverses", {"sens": "CHARGE", "compte": "67100000", "statut": "ACTIF", "libelle": "Frais de transport"}, **H).json()["operations"]
             if x["sens"] == "CHARGE")
    op = lambda t, oid, montants, coupures, libelle="": caisse.post("/api/guichet/ed-divers", {"cle": cle(), "typeOperation": t, "operationId": oid, "montants": montants,
                                                                                            "coupures": coupures, "libelle": libelle}, **H)
    def refus(*a):
        r = op(*a); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "pas proposée en encaissement" in refus("ENCAISSEMENT", c["id"], {"CDF": 100000}, {"CDF": {"1000": 1}})
    assert "Montant" in refus("ENCAISSEMENT", p["id"], {}, {})
    assert "billetage" in refus("ENCAISSEMENT", p["id"], {"CDF": 200000}, {"CDF": {"1000": 1}})
    # Loi 22/068, art. 23 : 10 000 USD ou plus ne se règle pas en espèces ; hors clientèle, l'Instr. BCC 15 bis ne déroge pas (confrontation du 21/11/2026, E4)
    assert "art. 23" in refus("ENCAISSEMENT", p["id"], {"USD": 1000000}, {"USD": {"100": 100}})
    o = op("ENCAISSEMENT", p["id"], {"CDF": 200000}, {"CDF": {"1000": 2}}, "Livret Kalala").json()
    assert [o["type"], o["tiersId"], o["statut"]] == ["ed_encaissement", None, "validee"]
    r = caisse.get(f"/api/operations/{o['id']}/recu").json()
    assert sorted((l["compte"], l["sens"], l["montant"]) for l in r["lignes"]) == [("57001000", "D", 200000), ("77900000", "C", 200000)]
    th = lambda: caisse.get(f"/api/caisses/{o['sessionId']}/theorique?devise=CDF").json().get("1000", 0)
    avant = th()
    assert op("DECAISSEMENT", c["id"], {"CDF": 100000}, {"CDF": {"1000": 1}}).json()["type"] == "ed_decaissement"
    assert th() == avant - 1
    assert "coupures en caisse" in refus("DECAISSEMENT", c["id"], {"USD": 990000}, {"USD": {"1": 9900}})
    assert balance_equilibree(caisse)


def test_transferts(clients, journee):
    """S81 (p. 92 et 93) : caisse vers caisse par 579, caisse vers banque par 591, comptes d'attente soldés, coupures déplacées (registre S81-1 à S81-7)"""
    _, s = journee
    chef, caisse = clients["chef"], clients["caisse"]
    g1 = ident("select id from guichet where code = 'G1'")
    chef_id = ident("select id from utilisateur where login = 'jpmukendi'")
    assert chef.post("/api/affectations-guichets", {"utilisateurId": chef_id, "guichetId": g1, "voirSolde": True}, **H).status_code == 200
    s1 = chef.post("/api/caisses", {"guichetId": g1}, **H).json()
    l = chef.post("/api/banques", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": "Kinshasa"}, **H).json()
    cb = chef.post("/api/banques/comptes", {"banqueId": l["banques"][0]["id"], "compte": "56010003", "numeroBancaire": "R-CDF-1", "devise": "CDF",
                                            "journalId": l["journaux"][0]["id"], "contactNom": "Mutombo"}, **H).json()["comptes"][0]
    n = lambda sid: caisse.get(f"/api/caisses/{sid}/theorique?devise=CDF").json().get("1000", 0)
    a2, a1 = n(s["id"]), n(s1["id"])
    vc = lambda corps: caisse.post("/api/caisse/transferts/caisse", {"cle": cle(), **corps}, **H)
    vb = lambda corps: caisse.post("/api/caisse/transferts/banque", {"cle": cle(), **corps}, **H)
    def refus(r):
        assert r.status_code == 422, r.content; return r.json()["message"]
    base = {"origineSessionId": s["id"], "destinationSessionId": s1["id"]}
    assert "une autre caisse" in refus(vc({**base, "destinationSessionId": s["id"], "montants": {"CDF": 200000}, "coupures": {"CDF": {"1000": 2}}}))
    assert "billetage" in refus(vc({**base, "montants": {"CDF": 200000}, "coupures": {"CDF": {"1000": 1}}}))
    assert "Pas assez de coupures" in refus(vc({**base, "montants": {"CDF": 10000000000}, "coupures": {"CDF": {"1000": 100000}}}))
    o = vc({**base, "montants": {"CDF": 200000}, "coupures": {"CDF": {"1000": 2}}}).json()
    # Plan d'allègement, point 7.5 : l'entrée attend le billetage du caissier qui reçoit (« Fonds à recevoir ») ; le 579 attend jusque-là
    assert o["type"] == "transfert_sortie" and (n(s["id"]), n(s1["id"])) == (a2 - 2, a1)
    net579 = lambda eids: ident("""select coalesce(sum(case l.sens when 'D' then l.montant_devise else -l.montant_devise end), 0) from ligne_ecriture l
                                  join compte c on c.id = l.compte_id where c.numero like '579%%' and l.ecriture_id = any(%s)""", (eids,))
    assert net579([o["ecritureId"]]) == 200000
    assert caisse.get("/api/caisse/fonds-a-recevoir").json() == []
    f = chef.get("/api/caisse/fonds-a-recevoir").json()
    assert [(x["source"], x["montant"], x["devise"]) for x in f] == [("caisse", 200000, "CDF")]
    recoit = lambda client, corps: client.post("/api/caisse/fonds-a-recevoir", {"cle": cle(), "source": "caisse", "id": f[0]["id"], **corps}, **H)
    assert "pas à recevoir dans votre caisse" in refus(recoit(caisse, {"coupures": {"1000": 2}}))
    assert "billetage" in refus(recoit(chef, {"coupures": {"1000": 1}}))
    r = recoit(chef, {"coupures": {"1000": 2}}).json()
    assert r["statut"] == "validee" and n(s1["id"]) == a1 + 2 and chef.get("/api/caisse/fonds-a-recevoir").json() == []
    assert net579([o["ecritureId"], r["ecritureId"]]) == 0
    assert "bordereau" in refus(vb({"sessionId": s["id"], "compteBancaireId": cb["id"], "montant": 100000, "cheque": "", "coupures": {"1000": 1}}))
    solde = lambda: next(c for c in caisse.get("/api/caisse/transferts").json()["comptes"] if c["id"] == cb["id"])["solde"]
    avant = solde()
    v = vb({"sessionId": s["id"], "compteBancaireId": cb["id"], "montant": 100000, "cheque": "0001234", "coupures": {"1000": 1}}).json()
    assert v["type"] == "versement_banque" and solde() == avant + 100000 and n(s["id"]) == a2 - 3
    assert balance_equilibree(caisse)


def agence_temoin(code="0413", nom="Limete"):
    """Une deuxième agence qui travaille : un chef, une caissière, un guichet créé par le logiciel, la journée du 05/11 et la caisse ouvertes.
    Rend (identifiant de l'agence, client du chef, client de la caissière, session de caisse)."""
    from noyau.bd import executer, valeur
    ag = valeur("""insert into agence (institution_id, zone_id, code, nom, fuseau, jours_travail, pays, province, ville, commune, quartier, rue, numero_rue)
                   select institution_id, zone_id, %s, %s, fuseau, jours_travail, pays, province, ville, commune, quartier, rue, numero_rue from agence
                   where id = (select agence_id from utilisateur where login = 'jpmukendi') returning id""", (code, nom))
    for login, nom_u, profil in ((f"chef{code}", f"Chef {nom}", "chef_agence"), (f"caisse{code}", f"Caissière {nom}", "caissier")):
        uid = valeur("insert into utilisateur (institution_id, agence_id, login, nom, mot_de_passe_hash) select institution_id, id, %s, %s, '!' from agence where id = %s returning id",
                     (login, nom_u, ag))
        executer("insert into utilisateur_profil (utilisateur_id, profil_id) select %s, p.id from profil p join agence a on a.institution_id = p.institution_id where a.id = %s and p.code = %s",
                 (uid, ag, profil))
    chef2, caisse2 = Client(), Client()
    connecter(chef2, f"chef{code}"); connecter(caisse2, f"caisse{code}")
    l = chef2.get("/api/guichets").json()
    r = chef2.post("/api/guichets", {"agenceId": ag, "code": "G1", "designation": "Caisse 1", "typeGuichet": "PRINCIPALE", "journalId": next(x["id"] for x in l["journaux"] if x["code"] == "CA"),
                                     "plafonds": {"CDF": {"maximum": 0, "retrait": 0}, "USD": {"maximum": 0, "retrait": 0}},
                                     "compteGuichet": "57000000", "compteLiaison": "57900000", "billetage": False, "actif": True}, **H)
    assert r.status_code == 200, r.content
    gid = ident("select id from guichet where agence_id = %s and code = 'G1'", (ag,))
    r = chef2.post("/api/affectations-guichets", {"utilisateurId": ident("select id from utilisateur where login = %s", (f"caisse{code}",)), "guichetId": gid, "voirSolde": True}, **H)
    assert r.status_code == 200, r.content
    r = chef2.post("/api/journees", {"date": "2026-11-05"}, **H)
    assert r.status_code == 200, r.content
    r = caisse2.post("/api/caisses", {"guichetId": gid}, **H)
    assert r.status_code == 200, r.content
    return ag, chef2, caisse2, r.json()


def test_fonds_entre_agences(clients, journee):
    """Fonds entre agences, et entre le siège et une agence (PCCI, compte 45 : 450 Sièges et Agences locales, 451 Comptes de liaison inter agences ;
    registre T233). L'envoi sort les billets de la caisse et débite le compte de liaison ; l'agence qui reçoit compte les billets et passe le reflet,
    de même montant et de sens contraire : le compte se solde par agrégation. Entre les deux, les fonds sont en route. Celui qui a envoyé ne reçoit
    pas (Instr. BCC 008, art. 66)."""
    _, s = journee
    chef, caisse = clients["chef"], clients["caisse"]
    ici = ident("select agence_id from utilisateur where login = 'engalula'")
    ag2, chef2, caisse2, s2 = agence_temoin()
    n = lambda c, sid: c.get(f"/api/caisses/{sid}/theorique?devise=CDF").json().get("1000", 0)
    def refus(r):
        assert r.status_code == 422, r.content; return r.json()["message"]
    # l'écran propose les autres agences, jamais la sienne
    assert [(a["code"], a["siege"]) for a in caisse.get("/api/caisse/transferts").json()["agences"]] == [("0413", False)]
    assert [a["code"] for a in caisse2.get("/api/caisse/transferts").json()["agences"]] == ["0412"]
    va = lambda corps, c=caisse: c.post("/api/caisse/transferts/agence", {"cle": cle(), "origineSessionId": s["id"], "agenceId": ag2, **corps}, **H)
    assert "Agence destinataire" in refus(va({"agenceId": None, "montants": {"CDF": 200000}, "coupures": {"CDF": {"1000": 2}}}))
    assert "une autre agence que la vôtre" in refus(va({"agenceId": ici, "montants": {"CDF": 200000}, "coupures": {"CDF": {"1000": 2}}}))
    assert "À remplir : Montant" in refus(va({"montants": {}, "coupures": {}}))
    assert "billetage" in refus(va({"montants": {"CDF": 200000}, "coupures": {"CDF": {"1000": 1}}}))
    assert "Pas assez de coupures" in refus(va({"montants": {"CDF": 10000000000}, "coupures": {"CDF": {"1000": 100000}}}))
    assert "Caisse d'origine" in refus(va({"origineSessionId": s2["id"], "montants": {"CDF": 200000}, "coupures": {"CDF": {"1000": 2}}}))    # la caisse d'une autre agence
    a1, a2 = n(caisse, s["id"]), n(caisse2, s2["id"])
    # 1. Entre deux agences : 451
    k = cle()
    o = caisse.post("/api/caisse/transferts/agence", {"cle": k, "origineSessionId": s["id"], "agenceId": ag2, "montants": {"CDF": 200000}, "coupures": {"CDF": {"1000": 2}}}, **H).json()
    assert (o["type"], o["statut"]) == ("transfert_sortie", "validee") and n(caisse, s["id"]) == a1 - 2
    assert caisse.post("/api/caisse/transferts/agence", {"cle": k, "origineSessionId": s["id"], "agenceId": ag2, "montants": {"CDF": 200000}, "coupures": {"CDF": {"1000": 2}}}, **H).json()["id"] == o["id"]
    assert n(caisse, s["id"]) == a1 - 2                                                              # la même clé ne sort pas les billets deux fois
    assert (solde_compte("451"), solde_compte("450")) == (200000, 0)                                 # fonds en route : créance sur l'agence qui recevra
    # la clôture du mois le signale : le compte 45 se solde par agrégation (PCCI, fiche du compte 45)
    from noyau.fin_periode import controles
    inst = {"institution_id": ident("select institution_id from agence where id = %s", (ag2,))}
    liaison = lambda: next(k for k in controles(inst, 2026, 11) if k["libelle"].startswith("Comptes de liaison (45)"))
    assert (liaison()["ok"], liaison()["bloquant"]) == (False, False) and liaison()["detail"] == "Fonds en route ou reflet en attente : 45100000"
    e = caisse.get("/api/caisse/transferts/envois").json()
    assert [(x["vers"], x["montant"], x["devise"], x["compte"], x["statut"], x["etat"]) for x in e] == [("0413 Limete", 200000, "CDF", "451", "envoye", "En route")]
    assert caisse2.get("/api/caisse/transferts/envois").json() == []                                 # l'autre agence ne voit pas les envois de celle-ci
    f = caisse2.get("/api/caisse/fonds-a-recevoir").json()
    assert [(x["source"], x["de"], x["montant"], x["devise"], x["envoyePar"]) for x in f] == [("agence", "Agence 0412 Matete", 200000, "CDF", "Esther Ngalula")]
    assert not [x for x in caisse.get("/api/caisse/fonds-a-recevoir").json() if x["source"] == "agence"]   # pas dans l'agence qui envoie
    recoit = lambda c, tid, corps: c.post("/api/caisse/fonds-a-recevoir", {"cle": cle(), "source": "agence", "id": tid, **corps}, **H)
    assert "pas à recevoir dans votre agence" in refus(recoit(caisse, f[0]["id"], {"coupures": {"1000": 2}}))
    assert "billetage" in refus(recoit(caisse2, f[0]["id"], {"coupures": {"1000": 1}}))
    assert "Aucune caisse ouverte" in refus(recoit(chef2, f[0]["id"], {"coupures": {"1000": 2}}))
    r = recoit(caisse2, f[0]["id"], {"coupures": {"1000": 2}}).json()
    assert (r["type"], r["statut"]) == ("transfert_entree", "validee") and n(caisse2, s2["id"]) == a2 + 2
    assert (solde_compte("451"), caisse2.get("/api/caisse/fonds-a-recevoir").json()) == (0, [])      # reflet passé : le compte de liaison est soldé
    assert liaison()["ok"] is True
    assert "pas à recevoir" in refus(recoit(caisse2, f[0]["id"], {"coupures": {"1000": 2}}))          # pas deux fois
    # chaque agence garde sa jambe : la créance chez celle qui envoie, la dette chez celle qui reçoit
    jambe = lambda ag: ident("""select coalesce(sum(case l.sens when 'D' then l.montant_devise else -l.montant_devise end), 0) from ligne_ecriture l
                                join compte c on c.id = l.compte_id join ecriture e on e.id = l.ecriture_id join journee_comptable j on j.id = e.journee_id
                                where c.numero like '45%%' and j.agence_id = %s""", (ag,))
    assert (jambe(ici), jambe(ag2)) == (200000, -200000)
    e = caisse.get("/api/caisse/transferts/envois").json()
    assert [(x["statut"], x["etat"], x["recuPar"], x["recuLe"]) for x in e] == [("recu", "Reçus", "Caissière Limete", "2026-11-05")]
    # 2. Reprise : les fonds ne sont pas partis ; l'agence qui a envoyé les reprend dans sa caisse, tant que l'autre ne les a pas reçus
    o2 = va({"montants": {"CDF": 100000}, "coupures": {"CDF": {"1000": 1}}}).json()
    t2 = next(x for x in caisse.get("/api/caisse/transferts/envois").json() if x["statut"] == "envoye")
    # une agence qui a des fonds en route ne se supprime pas ; l'agence de destination, sans client ni guichet ni utilisateur, non plus
    ag3 = ident("insert into agence (institution_id, code, nom) select institution_id, '0414', 'Lemba' from agence where id = %s returning id", (ici,))
    o5 = va({"agenceId": ag3, "montants": {"CDF": 100000}, "coupures": {"CDF": {"1000": 1}}})
    assert o5.status_code == 200, o5.content
    fermeture = {"autorisationReference": "BCC/D.150/0414", "autorisationLe": "2026-11-05"}                  # Instr. BCC 41, art. 35 (T273)
    assert "fonds en route" in refus(chef.post(f"/api/societe/agences/{ag3}/suppression", fermeture, **H))
    t5 = next(x for x in caisse.get("/api/caisse/transferts/envois").json() if x["statut"] == "envoye" and x["vers"] == "0414 Lemba")
    assert caisse.post(f"/api/caisse/transferts/envois/{t5['id']}/reprise", {"cle": cle(), "coupures": {"1000": 1}}, **H).status_code == 200
    assert "Fermeture de l'agence" in refus(chef.post(f"/api/societe/agences/{ag3}/suppression", **H))
    assert chef.post(f"/api/societe/agences/{ag3}/suppression", fermeture, **H).status_code == 200
    reprend = lambda c, tid, corps: c.post(f"/api/caisse/transferts/envois/{tid}/reprise", {"cle": cle(), **corps}, **H)
    assert "Envoi inconnu" in refus(reprend(caisse2, t2["id"], {"coupures": {"1000": 1}}))            # l'autre agence ne reprend pas
    assert "billetage" in refus(reprend(caisse, t2["id"], {"coupures": {"1000": 2}}))
    assert "plus en route" in refus(reprend(caisse, e[0]["id"], {"coupures": {"1000": 2}}))           # déjà reçu
    rp = reprend(caisse, t2["id"], {"coupures": {"1000": 1}}).json()
    assert (rp["type"], rp["statut"]) == ("transfert_entree", "validee") and n(caisse, s["id"]) == a1 - 2 and o2["id"] != rp["id"]
    assert solde_compte("451") == 0 and caisse2.get("/api/caisse/fonds-a-recevoir").json() == []
    assert "plus en route" in refus(reprend(caisse, t2["id"], {"coupures": {"1000": 1}}))
    assert next(x for x in caisse.get("/api/caisse/transferts/envois").json() if x["id"] == t2["id"])["etat"] == "Repris"
    # 3. Avec le siège : 450. La case Siège se coche sur la page Agence (Société) ; une seule agence la porte
    soc = chef.get("/api/societe").json()
    a = next(x for x in soc["agences"] if x["id"] == ici)
    r = chef.post(f"/api/societe/agences/{ici}", {**a, "siege": True}, **H)
    assert r.status_code == 200, r.content
    assert [(x["code"], x["siege"]) for x in r.json()["agences"]] == [("0412", True), ("0413", False)]
    assert [(x["code"], x["siege"]) for x in caisse2.get("/api/caisse/transferts").json()["agences"]] == [("0412", True)]
    o3 = va({"montants": {"CDF": 300000, "USD": 2000}, "coupures": {"CDF": {"1000": 3}, "USD": {"20": 1}}})
    assert o3.status_code == 200, o3.content
    e3 = [x for x in caisse.get("/api/caisse/transferts/envois").json() if x["statut"] == "envoye"]
    assert sorted((x["devise"], x["montant"], x["compte"]) for x in e3) == [("CDF", 300000, "450"), ("USD", 2000, "450")]      # un envoi par devise
    assert solde_compte("451") == 0 and ident("""select count(*) from ligne_ecriture l join compte c on c.id = l.compte_id
                                                where c.numero like '450%%' and l.sens = 'D' and l.contrat_ref = %s""", (f"liaison:{ag2}",)) == 2
    f3 = caisse2.get("/api/caisse/fonds-a-recevoir").json()
    assert sorted((x["devise"], x["montant"]) for x in f3) == [("CDF", 300000), ("USD", 2000)]
    for x in f3:
        assert recoit(caisse2, x["id"], {"coupures": {"1000": 3} if x["devise"] == "CDF" else {"20": 1}}).status_code == 200
    assert (solde_compte("450"), solde_compte("451")) == (0, 0)
    # la case se déplace : la cocher sur l'autre agence la retire à la première
    b = next(x for x in soc["agences"] if x["id"] == ag2) if any(x["id"] == ag2 for x in soc["agences"]) else next(x for x in chef.get("/api/societe").json()["agences"] if x["id"] == ag2)
    r = chef.post(f"/api/societe/agences/{ag2}", {**b, "siege": True}, **H)
    assert r.status_code == 200 and [(x["code"], x["siege"]) for x in r.json()["agences"]] == [("0412", False), ("0413", True)], r.content
    # 4. Celui qui a envoyé ne reçoit pas : la caissière, passée dans l'autre agence, ne reçoit pas son propre envoi
    o4 = va({"montants": {"CDF": 100000}, "coupures": {"CDF": {"1000": 1}}})
    assert o4.status_code == 200, o4.content
    t4 = next(x for x in caisse.get("/api/caisse/transferts/envois").json() if x["statut"] == "envoye")
    from noyau import transferts
    from noyau.bd import ErreurMetier, une
    moi = {"id": ident("select id from utilisateur where login = 'engalula'"), "institution_id": ident("select institution_id from agence where id = %s", (ag2,)), "agence_id": ag2}
    with pytest.raises(ErreurMetier, match="une autre personne les reçoit"):
        transferts.recevoir_d_une_agence(moi, une("select s.*, g.nom from session_caisse s join guichet g on g.id = s.guichet_id where s.id = %s", (s2["id"],)), t4["id"], cle(), {"1000": 1})
    assert recoit(caisse2, t4["id"], {"coupures": {"1000": 1}}).status_code == 200
    # 5. Droits : qui n'a pas le guichet n'envoie pas ; la piste garde l'envoi
    assert clients["agent"].post("/api/caisse/transferts/agence", {"cle": cle(), "origineSessionId": s["id"], "agenceId": ag2, "montants": {"CDF": 100000},
                                                                   "coupures": {"CDF": {"1000": 1}}}, **H).status_code == 403
    assert balance_equilibree(caisse)


def test_journal_caisse(clients, journee):
    """S83 (p. 95) : lignes du compte du guichet, débit à l'entrée d'espèces, crédit à la sortie (PCCI, compte 57), N° Client, période"""
    caisse, agent = clients["caisse"], clients["agent"]
    d = caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-01"), "montant": 10000, "coupures": {"100": 1}, "mandataire": ""}, **H).json()
    assert caisse.get("/api/caisse/journal/contexte").json()["guichetId"] == G2()
    piece = caisse.get(f"/api/operations/{d['id']}/recu").json()["piece"]
    l = caisse.get(f"/api/caisse/journal?guichetId={G2()}&du=2026-11-05&au=2026-11-05").json()
    x = next(x for x in l if x["piece"] == piece)
    assert (x["date"], x["client"], x["debit"], x["credit"], x["devise"]) == ("2026-11-05", "0412-000318", 10000, 0, "USD")
    assert caisse.get(f"/api/caisse/journal?guichetId={G2()}&du=2026-11-06&au=2026-11-06").json() == []
    assert agent.get(f"/api/caisse/journal?guichetId={G2()}&du=2026-11-05&au=2026-11-05").status_code == 403


def test_parts_sociales(clients, journee):
    caisse, agent, chef = clients["caisse"], clients["agent"], clients["chef"]
    k, m = T("0412-000318"), T("0412-000319")                   # Kalala : 2 parts ; Mwamba : 1 part ; 4 000 CDF la part
    op = lambda corps: caisse.post("/api/guichet/parts", {"cle": cle(), **corps}, **H)
    def refus(corps):
        r = op(corps); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "art. 21" in refus({"tiersId": k, "sens": "achat", "nombre": 0, "coupures": {}})
    assert "billetage" in refus({"tiersId": k, "sens": "achat", "nombre": 1, "coupures": {"1000": 3}})
    assert op({"tiersId": k, "sens": "achat", "nombre": 1, "coupures": {"1000": 4}}).json()["statut"] == "validee"
    assert caisse.get(f"/api/tiers/{k}/parts").json() == 3
    assert "art. 22" in refus({"tiersId": m, "sens": "retrait", "nombre": 1, "coupures": {"1000": 4}})
    assert "ne détient que" in refus({"tiersId": k, "sens": "retrait", "nombre": 5, "coupures": {"1000": 20}})
    assert op({"tiersId": k, "sens": "retrait", "nombre": 2, "coupures": {"5000": 1, "1000": 3}}).json()["statut"] == "validee"
    assert caisse.get(f"/api/tiers/{k}/parts").json() == 1
    # Membre résilié : toutes ses parts lui sont rendues (apurement, art. 27)
    vider_comptes(chef, caisse, m)
    # P1 : une exclusion porte la référence et la date de la décision du Conseil d'administration (loi 002/2002, art. 25)
    assert "Exclusion" in chef.post(f"/api/tiers/{m}/resiliation", {"motif": "Autres", "exclusion": {"reference": "", "date": "2026-11-05"}}, **H).json()["message"]
    # Une seule liste de motifs (plan 3.13) : l'exclusion exige la décision, le décès exige le décès déclaré
    assert "Exclusion" in chef.post(f"/api/tiers/{m}/resiliation", {"motif": "Exclusion par le Conseil d'administration"}, **H).json()["message"]
    assert "Décès" in chef.post(f"/api/tiers/{m}/resiliation", {"motif": "Décès"}, **H).json()["message"]
    r = chef.post(f"/api/tiers/{m}/resiliation", {"motif": "Exclusion par le Conseil d'administration", "exclusion": {"reference": "CA du 04/11/2026, décision 7", "date": "2026-11-04"}}, **H)
    assert r.status_code == 200 and r.json()["exclusionReference"] == "CA du 04/11/2026, décision 7", r.content   # les parts restent, remboursées après (art. 22 et 27)
    assert op({"tiersId": m, "sens": "retrait", "nombre": 1, "coupures": {"1000": 4}}).json()["statut"] == "validee"
    assert "résilié" in refus({"tiersId": m, "sens": "achat", "nombre": 1, "coupures": {"1000": 4}})
    # Compte de parts selon le type de client (PCCI, compte 103) : une entreprise en 1032
    e = agent.post("/api/tiers/entreprises", {**FICHE, **ACTIVITE, "typeClient": "Entreprises privées", "zone": "Matete", "nom": "Boulangerie Kinsaku SARL",
        "formeJuridique": "Société à responsabilité limitée", "registre": "R1", "adresse": "Matete", "signataires": [],
        "dirigeant": {**REP, "nom": "Ilunga", "prenom": "Paul", "pieceType": "Passeport", "pieceNumero": "OP9"}}, **H).json()
    deposer_statuts(agent, e["id"])
    chef.post(f"/api/tiers/{e['id']}/visa", {}, **H)
    caisse.post("/api/guichet/adhesions", {"cle": cle(), "tiersId": e["id"], "parts": 1, "depot": 0, "compteUsd": False, "coupures": {"1000": 4}}, **H)
    assert ident("""select c.numero from ligne_ecriture l join compte c on c.id = l.compte_id where l.contrat_ref = %s""", (f"parts:{e['id']}",)) == "10320000"
    assert balance_equilibree(caisse)


def test_banques(clients):
    chef, agent = clients["chef"], clients["agent"]
    connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    def refus(c, route, corps, methode="post"):
        r = getattr(c, methode)(route, corps, **H) if corps is not None else getattr(c, methode)(route, **H)
        assert r.status_code in (403, 422), r.content; return r.json()["message"]
    b = {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": "Kinshasa, Gombe"}
    assert "Droit manquant" in refus(agent, "/api/banques", b)
    assert "compte liaison" in refus(chef, "/api/banques", {**b, "compteLiaison": ""})
    l = chef.post("/api/banques", b, **H).json()
    assert "existe déjà" in refus(chef, "/api/banques", b)
    bid = l["banques"][0]["id"]
    j = l["journaux"][0]["id"]
    c = {"banqueId": bid, "compte": "56010001", "numeroBancaire": "05100-01234567-89", "devise": "USD", "journalId": j, "contactNom": "Mutombo"}
    assert "NOSTRI" in refus(chef, "/api/banques/comptes", {**c, "compte": "5701"})
    assert "nom" in refus(chef, "/api/banques/comptes", {**c, "contactNom": ""})
    l = chef.post("/api/banques/comptes", c, **H).json()
    assert (l["comptes"][0]["libelle"], l["comptes"][0]["intitule"]) == ("Rawbank USD", "Banque et autres intermédiaires financiers")
    assert ident("select classe from compte where numero = '56010001'") == 5
    assert "déjà attribué" in refus(chef, "/api/banques/comptes", {**c, "numeroBancaire": "AUTRE"})
    assert "comptes de l'institution" in refus(chef, f"/api/banques/{bid}", None, "delete")
    cid = l["comptes"][0]["id"]
    assert chef.post(f"/api/banques/comptes/{cid}", {**c, "contactTelephone": "+243 810 000 222"}, **H).json()["comptes"][0]["contactTelephone"] == "+243 810 000 222"
    assert chef.delete(f"/api/banques/comptes/{cid}", **H).json()["comptes"] == []
    assert chef.delete(f"/api/banques/{bid}", **H).json()["banques"] == []


def test_operations_banque(clients, journee):
    """S52 (manuel p. 60 et 61) : trois onglets ; opération saisie, en attente du visa (S57) ; pièce donnée à la comptabilisation (registre S52-2)"""
    chef, compta, agent = clients["chef"], clients["compta"], clients["agent"]
    bid = chef.post("/api/banques", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": ""}, **H).json()["banques"][0]["id"]
    j = chef.get("/api/banques").json()["journaux"][0]["id"]
    for compte, num, dev in (("56010001", "R-USD-1", "USD"), ("56010002", "R-USD-2", "USD"), ("56010003", "R-CDF-1", "CDF")):
        r = chef.post("/api/banques/comptes", {"banqueId": bid, "compte": compte, "numeroBancaire": num, "devise": dev, "journalId": j, "contactNom": "Mutombo"}, **H)
        assert r.status_code == 200, r.content
    lu = compta.get("/api/banque/operations").json()
    usd1, usd2, cdf1 = [next(c["id"] for c in lu["comptes"] if c["numero"] == n) for n in ("R-USD-1", "R-USD-2", "R-CDF-1")]
    assert lu["date"] == "2026-11-05" and {c["solde"] for c in lu["comptes"]} == {0} and lu["guichets"]
    def refus(corps, c=compta):
        r = c.post("/api/banque/operations", {"cle": cle(), "date": "2026-11-05", **corps}, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    enc = {"type": "encaissement", "compteBancaireId": usd1, "compte": "72700000", "libelle": "Commission reçue", "montant": 50000}
    assert "Droit manquant" in refus(enc, agent)
    assert "n'est pas un compte du plan" in refus({**enc, "compte": "7"})
    assert "onglets de virement" in refus({**enc, "compte": "56010000"})
    assert "Montant" in refus({**enc, "montant": 0})
    assert "dépasser la journée" in refus({**enc, "date": "2026-11-06"})
    k = cle()
    o = compta.post("/api/banque/operations", {"cle": k, "date": "2026-11-05", **enc}, **H).json()
    assert (o["statut"], o["piece"], o["devise"], o["montant"]) == ("saisie", "", "USD", 50000)
    assert compta.post("/api/banque/operations", {"cle": k, "date": "2026-11-05", **enc}, **H).json()["id"] == o["id"]      # même clé : même opération
    compta.post("/api/banque/chequiers", {"cle": cle(), "compteBancaireId": usd1, "nbFeuillets": 25, "debut": "0000101", "barre": True}, **H)   # S60
    d = compta.post("/api/banque/operations", {"cle": cle(), "date": "2026-11-05", **enc, "type": "decaissement", "compte": "67100000", "cheque": "0000123"}, **H).json()
    assert (d["type"], d["cheque"]) == ("decaissement", "0000123")
    assert "caisse" in refus({"type": "banque_caisse", "compteBancaireId": cdf1, "montant": 100000})
    assert compta.post("/api/banque/operations", {"cle": cle(), "date": "2026-11-05", "type": "banque_caisse", "compteBancaireId": cdf1, "montant": 100000,
                                                  "guichetId": G2()}, **H).json()["statut"] == "saisie"
    vir = {"type": "banque_banque", "compteBancaireId": usd1, "montant": 20000}
    assert "autre compte" in refus({**vir, "compteBancaireDestId": usd1})
    assert "deux devises" in refus({**vir, "compteBancaireDestId": cdf1})
    assert compta.post("/api/banque/operations", {"cle": cle(), "date": "2026-11-05", **vir, "compteBancaireDestId": usd2}, **H).json()["libelle"] == "Virement banque vers banque"
    assert ident("select count(*) from operation_banque where statut = 'saisie'") == 4
    assert ident("select count(*) from ecriture e join ligne_ecriture l on l.ecriture_id = e.id join compte c on c.id = l.compte_id where c.numero like '5601%%'") == 0   # rien n'est comptabilisé à la saisie


def test_virement_prelevement(clients, journee):
    """S53 (manuel p. 61) : entre le compte d'un client et un compte bancaire ; saisi en attente du visa (S57) ; registre S53-1 à S53-4"""
    chef, compta = clients["chef"], clients["compta"]
    bid = chef.post("/api/banques", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": ""}, **H).json()["banques"][0]["id"]
    j = chef.get("/api/banques").json()["journaux"][0]["id"]
    usd = next(c["id"] for c in chef.post("/api/banques/comptes", {"banqueId": bid, "compte": "56010001", "numeroBancaire": "R-USD-1", "devise": "USD", "journalId": j,
                                                                  "contactNom": "Mutombo"}, **H).json()["comptes"])
    cusd, ccdf = C("0412-000318-01"), C("0412-000318-02")
    dispo = next(c for c in compta.get(f"/api/tiers/{T('0412-000318')}/comptes").json() if c["id"] == cusd)["disponible"]
    # A12 : donneur d'ordre et bénéficiaire (loi 22/068, art. 57 et 61)
    base = {"date": "2026-11-05", "compteBancaireId": usd, "compteDepotId": cusd, "libelle": "Salaire", "montant": 30000,
            "donneurOrdre": {"nom": "Entreprise Lukaku SARL", "compte": "RAW-0001-USD", "identification": "Gombe, avenue du Port 4", "institution": "Rawbank"},
            "beneficiaire": {"nom": "Kalala Mbuyi Josée", "compte": "TMB-778-USD"}}
    def refus(corps, route="/api/banque/virements"):
        r = compta.post(route, {"cle": cle(), **base, **corps}, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert "Type d'opération inconnu" in refus({"type": "virement_client"}, "/api/banque/operations")       # chaque écran sa route, donc son droit
    assert "Type d'opération inconnu" in refus({"type": "encaissement", "compte": "72700000"})
    assert "libellé opération" in refus({"type": "virement_client", "libelle": ""})
    assert "même devise" in refus({"type": "virement_client", "compteDepotId": ccdf})
    assert "disponible insuffisant" in refus({"type": "prelevement_client", "montant": dispo + 1})
    assert "Donneur d'ordre : à remplir : institution" in refus({"type": "virement_client", "donneurOrdre": {**base["donneurOrdre"], "institution": ""}})
    assert "Ordre du client" in refus({"type": "prelevement_client", "montant": 1})      # plan d'allègement, point 7.3 ; Code civil, livre III, art. 185, 2°
    base["ordreClient"] = "Ordre écrit du 05/11/2026"
    assert "Bénéficiaire : à remplir : numéro de compte" in refus({"type": "prelevement_client", "beneficiaire": {"nom": "X"}})
    v = compta.post("/api/banque/virements", {"cle": cle(), **base, "type": "virement_client"}, **H).json()
    assert v["donneurOrdre"]["institution"] == "Rawbank"
    assert (v["statut"], v["compteDepotId"], v["libelle"]) == ("saisie", cusd, "Salaire")
    p = compta.post("/api/banque/virements", {"cle": cle(), **base, "type": "prelevement_client", "montant": dispo}, **H).json()
    assert p["type"] == "prelevement_client"
    from noyau.bd import une
    assert une("select ordre_client from operation_banque where id = %s", (p["id"],))["ordre_client"] == "Ordre écrit du 05/11/2026"
    assert "disponible insuffisant" in refus({"type": "prelevement_client", "montant": 1})      # le prélèvement saisi réserve le disponible


def test_adhesion_par_banque(clients, journee):
    """S56 (manuel p. 64) : adhésion payée par virement sur un compte bancaire en CDF ; saisie en attente du visa (S57) ; registre S56-1 à S56-3"""
    chef, compta, agent, caisse = clients["chef"], clients["compta"], clients["agent"], clients["caisse"]
    bid = chef.post("/api/banques", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": ""}, **H).json()["banques"][0]["id"]
    jn = chef.get("/api/banques").json()["journaux"][0]["id"]
    def banque(compte, num, dev):
        l = chef.post("/api/banques/comptes", {"banqueId": bid, "compte": compte, "numeroBancaire": num, "devise": dev, "journalId": jn, "contactNom": "Mutombo"}, **H).json()
        return next(c["id"] for c in l["comptes"] if c["numeroBancaire"] == num)
    cdf, usd = banque("56010001", "R-CDF-1", "CDF"), banque("56010002", "R-USD-1", "USD")
    t = agent.post("/api/tiers", {**FICHE, "nom": "Tshala", "pieceType": "Passeport", "pieceNumero": "OP2"}, **H).json()
    base = {"date": "2026-11-05", "tiersId": t["id"], "parts": 2, "depot": 50000, "compteBancaireId": cdf}
    def refus(corps, c=compta):
        r = c.post("/api/banque/adhesions", {"cle": cle(), **base, **corps}, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert "visa" in refus({})                                       # client pas encore visé
    assert chef.post(f"/api/tiers/{t['id']}/visa", **H).status_code == 200
    assert "Droit manquant" in refus({}, agent)
    assert "Au moins une part" in refus({"parts": 0})
    assert "Premier dépôt invalide" in refus({"depot": -1})
    assert "en CDF" in refus({"compteBancaireId": usd})
    ap = compta.get(f"/api/banque/adhesions/apercu?tiersId={t['id']}&parts=2&depot=50000").json()
    assert ap["numeroCompte"].startswith(t["numero"]) and ap["total"] == 2 * ap["valeurPart"] + 50000 + sum(f["montant"] for f in ap["frais"])
    o = compta.post("/api/banque/adhesions", {"cle": cle(), **base}, **H).json()
    assert (o["type"], o["statut"], o["montant"], o["parts"], o["premierDepot"], o["devise"]) == ("adhesion_banque", "saisie", ap["total"], 2, 50000, "CDF")
    assert "déjà en cours" in refus({})
    assert ident("select count(*) from compte_depot where tiers_id = %s", (t["id"],)) == 0           # le compte s'ouvre à la validation, pas à la saisie
    assert "Droit manquant" in refus({}, caisse)


def test_arrete_de_caisse(clients, journee):
    """S79 (manuel p. 90 et 91) : pas de comptage à l'ouverture ; Solde Caisse = dernier arrêté validé + opérations du jour ;
    Enregistrer refait la saisie tant que le billetage n'est pas validé"""
    caisse = clients["caisse"]
    _, s = journee
    avant = caisse.get(f"/api/caisses/{s['id']}/theorique?devise=CDF").json()
    assert caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}}, **H).status_code == 200
    apres = caisse.get(f"/api/caisses/{s['id']}/theorique?devise=CDF").json()
    assert apres.get("10000", 0) == avant.get("10000", 0) + 1
    b = caisse.post(f"/api/caisses/{s['id']}/billetages", {"devise": "CDF", "compte": {"10000": 1}}, **H).json()
    b2 = caisse.post(f"/api/caisses/{s['id']}/billetages", {"devise": "CDF", "compte": apres}, **H).json()
    assert b2["id"] == b["id"]                                         # plus de Bon de Caisse (registre T130)


def test_journal_activites(clients):
    """Registre T269 : chaque écriture réussie va au journal des activités ; le chef d'agence le lit pour son agence, la caissière non"""
    chef, caisse = clients["chef"], clients["caisse"]
    connecter(chef, "jpmukendi"); connecter(caisse, "engalula")
    assert chef.post("/api/journees", {"date": "2026-11-05"}, **H).status_code == 200
    l = chef.get("/api/securite/activites?du=2000-01-01&au=2100-12-31").json()
    assert {"Connexion"} <= {x["activite"] for x in l if x["login"] == "engalula"}
    assert any(x["login"] == "jpmukendi" and x["activite"].startswith("Journée du jour") for x in l)
    assert all(x["agence"] for x in l) and l == sorted(l, key=lambda x: x["le"], reverse=True)
    assert caisse.get("/api/securite/activites?du=2000-01-01&au=2100-12-31").status_code == 403
    assert "Du" in chef.get("/api/securite/activites?du=&au=2100-12-31").json()["message"]
    with pytest.raises(Exception):
        executer("delete from journal_activite")


def test_guichets(clients):
    """S08 (p. 18) : champs obligatoires, code unique ; S09 (p. 19) : liste, ouverture d'un guichet actif, fermeture"""
    chef, caisse = clients["chef"], clients["caisse"]
    connecter(chef, "jpmukendi"); connecter(caisse, "engalula")
    chef.post("/api/journees", {"date": "2026-11-05"}, **H)
    l = chef.get("/api/guichets", **H).json()
    ag, jca = l["agences"][0]["id"], next(x["id"] for x in l["journaux"] if x["code"] == "CA")
    corps = {"agenceId": ag, "code": "G3", "designation": "Caisse 3", "typeGuichet": "SECONDAIRE", "journalId": jca,
             "plafonds": {"CDF": {"maximum": 0, "retrait": 0}, "USD": {"maximum": 0, "retrait": 0}}, "compteGuichet": "57000000", "compteLiaison": "57900000", "billetage": False, "actif": False}
    assert [j["code"] for j in l["journaux"]] == ["CA"]                                     # registre S08-2
    assert "plan de comptes" in (lambda r: r.json()["message"])(chef.post("/api/guichets", {**corps, "compteSurplus": "5799"}, **H))   # règle T16
    def refus(c):
        r = chef.post("/api/guichets", c, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "désignation" in refus({**corps, "designation": ""})
    assert "chiffres" in refus({**corps, "compteSurplus": "57A"})
    assert caisse.post("/api/guichets", corps, **H).status_code == 403
    g3 = next(g for g in chef.post("/api/guichets", corps, **H).json()["guichets"] if g["code"] == "G3")
    assert (g3["typeGuichet"], g3["actif"], g3["ouvert"], g3["billetage"]) == ("SECONDAIRE", False, False, True)   # registre S08-6
    # Un type de plus s'ajoute depuis la fiche du guichet (registre T234) : en capitales, sans doublon, puis il se choisit
    at = lambda lib, c=chef: c.post("/api/guichets/types", {"libelle": lib}, **H)
    assert l["types"] == ["PRINCIPALE", "SECONDAIRE"] and caisse.post("/api/guichets/types", {"libelle": "Mobile"}, **H).status_code == 403
    assert [at(x).json()["message"] for x in ("  ", "x" * 31, "secondaire")] == ["À remplir : Nouveau type.", "Nouveau type : 30 caractères au plus.", "Ce type de guichet existe déjà."]
    assert "Type de guichet inconnu" in refus({**corps, "code": "G5", "typeGuichet": "MOBILE"})
    assert at(" point  mobile ").json() == {"types": ["PRINCIPALE", "SECONDAIRE", "POINT MOBILE"], "type": "POINT MOBILE"}
    g5 = next(g for g in chef.post("/api/guichets", {**corps, "code": "G5", "designation": "Caisse 5", "typeGuichet": "POINT MOBILE"}, **H).json()["guichets"] if g["code"] == "G5")
    assert g5["typeGuichet"] == "POINT MOBILE" and chef.get("/api/guichets", **H).json()["types"][-1] == "POINT MOBILE"
    assert "existe déjà" in refus(corps)
    assert "(USD)" in refus({**corps, "code": "G4", "plafonds": {"CDF": {"maximum": 0, "retrait": 0}}})   # registre S08-3 : une valeur par devise tenue
    m = next(g for g in chef.post(f"/api/guichets/{g3['id']}", {**corps, "designation": "Caisse trois",
             "plafonds": {**corps["plafonds"], "USD": {"maximum": 500000, "retrait": 0}}}, **H).json()["guichets"] if g["id"] == g3["id"])
    assert (m["nom"], m["plafonds"]["USD"]["maximum"]) == ("Caisse trois", 500000)          # Modifier, registre S08-8
    assert "inactif" in caisse.post(f"/api/guichets/{g3['id']}/ouverture", **H).json()["message"]
    g2 = caisse.post(f"/api/guichets/{G2()}/ouverture", **H).json()
    g2 = next(g for g in g2["guichets"] if g["id"] == G2())
    assert g2["ouvert"] and g2["dateOuverture"] == "2026-11-05"
    r = caisse.post(f"/api/guichets/{G2()}/fermeture", **H)
    assert r.status_code == 422 and "billetage" in r.json()["message"]                      # registre S09-5
    sid = caisse.get("/api/caisses/moi", **H).json()["id"]
    for dv in ("CDF", "USD"):
        th = caisse.get(f"/api/caisses/{sid}/theorique?devise={dv}", **H).json()
        assert caisse.post(f"/api/caisses/{sid}/billetages", {"devise": dv, "compte": th, "bonCaisse": 0}, **H).status_code == 200
    assert caisse.post(f"/api/guichets/{G2()}/fermeture", **H).status_code == 200
    assert caisse.get("/api/caisses/moi", **H).json()["statut"] == "fermee"
    l = caisse.post(f"/api/guichets/{G2()}/ouverture", {}, **H).json()                       # registre S09-6 : réouverture
    assert next(g for g in l["guichets"] if g["id"] == G2())["ouvert"] and l["derniereJournee"] == "2026-11-05"
    assert caisse.post(f"/api/guichets/{G2()}/fermeture", **H).status_code == 200
    for b in chef.get("/api/billetages/a-valider", **H).json():
        chef.post(f"/api/billetages/{b['id']}/validation", **H)
    r = caisse.post(f"/api/guichets/{G2()}/ouverture", {}, **H)
    assert r.status_code == 422 and "validé" in r.json()["message"]
    r = caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}}, **H)
    assert r.status_code == 422 and "Aucune caisse ouverte" in r.json()["message"]


def test_exercices(clients):
    """S11 (p. 20 et 21) : Nouvel Exercice (année obligatoire et unique, cases Actif, Ouvert, Validé), Ouverture d'un Exercice (journaux)"""
    chef, agent = clients["chef"], clients["agent"]
    connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    l = chef.get("/api/exercices", **H).json()
    assert [(e["annee"], e["ouvert"], e["valide"]) for e in l["exercices"]] == [(2025, True, True), (2026, True, False)] and l["enCours"] == 2026
    def refus(c):
        r = chef.post("/api/exercices", c, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "année" in refus({"annee": ""})
    assert "invalide" in refus({"annee": "20x7"})
    assert "existe déjà" in refus({"annee": "2026"})
    assert agent.post("/api/exercices", {"annee": "2027"}, **H).status_code == 403
    l = chef.post("/api/exercices", {"annee": "2027", "lignes": [{"annee": 2026, "actif": True, "ouvert": True, "valide": False}]}, **H).json()
    assert {"annee": 2027, "actif": False, "ouvert": False, "valide": False, "clotureLe": ""} in l["exercices"]
    assert "Un seul exercice actif" in refus({"lignes": [{"annee": 2027, "actif": True, "ouvert": False, "valide": False}]})            # registre S11-1
    assert "ne se rouvre pas" in refus({"lignes": [{"annee": 2025, "actif": False, "ouvert": True, "valide": False}]})          # registre S11-3
    r = chef.post("/api/journees", {"date": "2027-01-04"}, **H); assert r.status_code == 422 and "pas ouvert" in r.json()["message"]   # registre S11-2
    chef.post("/api/journees", {"date": "2026-11-05"}, **H)
    assert "journée ouverte" in refus({"lignes": [{"annee": 2026, "actif": True, "ouvert": True, "valide": True}]})
    l = chef.post("/api/exercices", {"lignes": [{"annee": 2026, "actif": False, "ouvert": True, "valide": False},
                                                {"annee": 2027, "actif": True, "ouvert": False, "valide": False}]}, **H).json()
    assert next(e for e in l["exercices"] if e["annee"] == 2027)["actif"] and l["enCours"] == 2027
    l = chef.post("/api/exercices/2027/ouverture", **H).json()
    assert len([d for d in l["details"] if d["annee"] == 2027]) == len(l["journaux"]) and l["enCours"] == 2027
    r = chef.post("/api/exercices/2027/ouverture", **H); assert r.status_code == 422 and "déjà ouvert" in r.json()["message"]
    # Compléter journal détail (registre S11-8) : un journal ajouté à l'exercice en cours
    jid = l["journaux"][0]["id"]
    # Plan d'allègement, point 8.6 : sans exercice en cours, le plus ancien exercice ouvert et non clôturé le devient
    l = chef.post("/api/exercices", {"annee": "2028", "lignes": [{"annee": 2027, "actif": False, "ouvert": True, "valide": False}]}, **H).json()
    assert l["enCours"] == 2026
    l = chef.post("/api/exercices", {"lignes": [{"annee": 2026, "actif": False, "ouvert": True, "valide": False},
                                                {"annee": 2028, "actif": True, "ouvert": True, "valide": False}]}, **H).json()
    assert l["enCours"] == 2028 and not [d for d in l["details"] if d["annee"] == 2028]
    r = chef.post("/api/exercices/completer", {"journalIds": []}, **H); assert r.status_code == 422
    l = chef.post("/api/exercices/completer", {"journalIds": [jid]}, **H).json()
    assert [d["journalId"] for d in l["details"] if d["annee"] == 2028] == [jid]


def test_liste_des_journees(clients, journee):
    """S12 (p. 21) : Journée, Ouverte par, Heure ouverture, Date fermeture, Fermée par ; la plus récente d'abord"""
    l = clients["chef"].get("/api/journees", **H).json()
    assert [j["date"] for j in l][:2] == ["2026-11-05", "2026-11-04"] and l[0]["ouverteLe"] and l[0]["fermeeLe"] is None


def test_rapport_des_transactions(clients, journee):
    """S13 (p. 22) : par utilisateur, Nbres Opérations, Nbres Annulations, Nbres Transactions sur la période DU AU"""
    caisse, chef = clients["caisse"], clients["chef"]
    for _ in range(2):
        assert caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}}, **H).status_code == 200
    l = chef.get("/api/rapports/transactions?du=2026-11-05&au=2026-11-05", **H).json()
    assert l == [{"utilisateur": "Esther Ngalula", "operations": 2, "annulations": 0, "transactions": 2}]
    assert chef.get("/api/rapports/transactions?du=2026-11-06&au=2026-11-30", **H).json() == []
    r = chef.get("/api/rapports/transactions?du=&au=2026-11-05", **H); assert r.status_code == 422 and "DU et AU" in r.json()["message"]


def test_profession_libre(clients):
    """Profession : champ libre, sans liste au paramétrage (décision du porteur, registre T140)"""
    chef, agent = clients["chef"], clients["agent"]
    connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    assert chef.get("/api/listes/profession", **H).status_code == 404
    p = {"nom": "Lukaku", "prenom": "Rose", "naissance": "1992-02-02", "lieuNaissance": "Kinshasa", "sexe": "F", "profession": "Vulcanisateur",
         "pays": "République démocratique du Congo", "ville": "Kinshasa", "quartier": "Kinsaku", "telephone": "+243 810 000 222"}
    assert agent.post("/api/prospects", p, **H).json()["profession"] == "Vulcanisateur"


def test_listes_general(clients):
    """S14, S14a à S14o (p. 23 ; S14o : registre S39-5) : obligatoires, code unique, Modifier et Supprimer logique (p. 12), parent ; Type Guichet alimente S08 (S08-1)"""
    chef, agent = clients["chef"], clients["agent"]
    connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    l = chef.get("/api/listes/secteur_activite", **H).json()
    assert [x["code"] for x in l["lignes"]][:3] == ["S1", "S2", "S3"] and l["lignes"][0]["libelle"] == "Primaire" and len(l["catalogue"]) == 7   # pages retirées : plan d'allègement, points 2.2 à 2.7 ; Profession : champ libre (T140)
    def refus(chemin, c):
        r = chef.post(chemin, c, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "N° secteur" in refus("/api/listes/secteur_activite", {"code": "", "libelle": "Pêche"})
    assert "existe déjà" in refus("/api/listes/secteur_activite", {"code": "S1", "libelle": "Pêche"})
    assert agent.post("/api/listes/secteur_activite", {"code": "S9", "libelle": "Pêche"}, **H).status_code == 403
    assert chef.get("/api/listes/inconnue", **H).status_code == 404
    l = chef.post("/api/listes/secteur_activite", {"code": "S9", "libelle": "Peche"}, **H).json()
    s9 = next(x["id"] for x in l["lignes"] if x["code"] == "S9")
    l = chef.post(f"/api/listes/secteur_activite/{s9}", {"code": "S9", "libelle": "Pêche"}, **H).json()
    assert next(x for x in l["lignes"] if x["id"] == s9)["libelle"] == "Pêche"
    assert "Secteur d'activité" in refus("/api/listes/type_activite", {"code": "A1", "libelle": "Pisciculture"})
    l = chef.post("/api/listes/type_activite", {"code": "A1", "libelle": "Pisciculture", "parentId": s9}, **H).json()
    assert (l["lignes"][0]["code"], l["lignes"][0]["parent"]) == ("A1", "Pêche")
    assert "Activité" in refus(f"/api/listes/secteur_activite/{s9}/suppression", {})
    chef.post(f"/api/listes/type_activite/{l['lignes'][0]['id']}/suppression", **H)
    l = chef.post(f"/api/listes/secteur_activite/{s9}/suppression", **H).json()
    assert not [x for x in l["lignes"] if x["code"] == "S9"]
    assert "existe déjà" in refus("/api/listes/secteur_activite", {"code": "S9", "libelle": "Pêche"})
    assert len(chef.get("/api/guichets", **H).json()["types"]) == 2   # deux types, sans page de liste (plan d'allègement, point 2.10)

def test_parametrages_lies_aux_clients(clients):
    """S15 (p. 23, capture p. 24) : Institution obligatoire ; l'ordre reprend les éléments cochés et le compteur"""
    chef, agent = clients["chef"], clients["agent"]
    connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    l = chef.get("/api/numerotation-clients", **H).json()
    i = l["institutions"][0]["id"]; assert l["regles"] == {}
    r = {"institutionId": i, "prefixe": {"actif": True, "valeur": "TJ"}, "suffixe": {"actif": False, "valeur": ""},
         "institution": {"actif": False, "position": 1}, "agence": {"actif": True, "position": 2}, "categorie": {"actif": False, "position": 1},
         "position": 1, "compteur": 1, "ordre": ["PREFIXE", "AGENCE", "COMPTEUR"]}
    def refus(c):
        x = chef.post("/api/numerotation-clients", c, **H); assert x.status_code == 422, x.content; return x.json()["message"]
    assert "Institution" in refus({**r, "institutionId": None})
    assert "Ordre" in refus({**r, "ordre": ["PREFIXE", "COMPTEUR"]})
    assert "Compteur" in refus({**r, "compteur": 0})
    assert agent.post("/api/numerotation-clients", r, **H).status_code == 403
    assert "Préfixe" in refus({**r, "prefixe": {"actif": True, "valeur": ""}})
    # Sans règle : code agence, tiret, compteur (S15-9) ; exemple et compteur par agence (S15-6, S15-7)
    assert l["compteurs"][0]["dernier"] == 320 and l["exemple"]["COMPTEUR"] == 321 and l["exemple"]["INSTITUTION"] == "CTJ"
    p = {"nom": "Tshibangu", "prenom": "Anne", "naissance": "1995-03-01", "lieuNaissance": "Kinshasa", "sexe": "F", "profession": "Commerçant",
         "pays": "République démocratique du Congo", "ville": "Kinshasa", "quartier": "Kinsaku", "telephone": "+243 810 000 111"}
    assert agent.post("/api/prospects", p, **H).json()["numero"] == "0412-000321"
    l = chef.post("/api/numerotation-clients", {**r, "compteur": 500}, **H).json()
    regle = l["regles"][str(i)]
    assert regle["ordre"] == ["PREFIXE", "AGENCE", "COMPTEUR"] and regle["prefixe"]["valeur"] == "TJ"
    assert (regle["agence"]["position"], regle["position"]) == (2, 3)                          # S15-1, S15-2 : rangs
    # La règle vaut pour les clients créés ensuite (S15-9) ; le compteur part de sa valeur de départ (S15-3)
    assert agent.post("/api/prospects", {**p, "nom": "Kabeya"}, **H).json()["numero"] == "TJ-0412-000500"


def test_affectation_des_guichets(clients):
    """S10 (p. 20, 96) : un guichet à la fois, ajout et retrait ; un guichet ne s'ouvre que pour l'utilisateur à qui il est affecté"""
    chef, caisse, agent = clients["chef"], clients["caisse"], clients["agent"]
    connecter(chef, "jpmukendi"); connecter(caisse, "engalula"); connecter(agent, "bkasongo")
    l = chef.get("/api/affectations-guichets", **H).json()
    ligne = lambda l, login: next(x for x in l["utilisateurs"] if x["login"] == login)
    assert ligne(l, "engalula")["guichet"] == "Caisse 2" and ligne(l, "bkasongo")["guichet"] == ""
    g1 = next(g["id"] for g in l["guichets"] if g["code"] == "G1")
    bijou = ligne(l, "bkasongo")["id"]; esther = ligne(l, "engalula")["id"]
    assert agent.post("/api/affectations-guichets", {"utilisateurId": bijou, "guichetId": g1}, **H).status_code == 403
    r = chef.post("/api/affectations-guichets", {"utilisateurId": esther, "guichetId": g1}, **H)
    assert r.status_code == 422 and "déjà un guichet" in r.json()["message"]
    l = chef.post("/api/affectations-guichets", {"utilisateurId": bijou, "guichetId": g1, "voirSolde": True}, **H).json()
    assert ligne(l, "bkasongo")["guichet"] == "Caisse 1" and ligne(l, "bkasongo")["voirSolde"]
    l = chef.post(f"/api/affectations-guichets/{bijou}/retrait", **H).json()
    assert ligne(l, "bkasongo")["guichet"] == ""
    r = chef.post(f"/api/affectations-guichets/{bijou}/retrait", **H); assert r.status_code == 422
    # La caissière ne peut pas ouvrir la Caisse 1, qui ne lui est pas affectée
    chef.post("/api/journees", {"date": "2026-11-05"}, **H)
    r = caisse.post("/api/caisses", {"guichetId": g1}, **H)
    assert r.status_code == 422 and "pas affecté" in r.json()["message"]


def test_journee_suivante_refusee_guichet_ouvert(clients, journee):
    """S12, registre S12-4 : pas de journée suivante tant qu'un guichet est ouvert ; le message nomme le guichet"""
    r = clients["chef"].post("/api/journees", {"date": "2026-11-06"}, **H)
    assert r.status_code == 422 and "Guichet encore ouvert : Caisse 2 (05/11/2026)" in r.json()["message"]


def test_plan_des_comptes(clients):
    """S102 (p. 122, 146) et T20 : le PCCI complet ; compte divisionnaire (PCCI § 9) ; comptes du PCCI non modifiables ; suppression"""
    compta, chef = clients["compta"], clients["chef"]
    connecter(compta, "plumbala"); connecter(chef, "jpmukendi")
    l = compta.get("/api/plan-comptes", **H).json()
    pcci = [c for c in l["comptes"] if c["pcci"]]
    assert len(pcci) == 604 + 9 and l["groupes"]["6"] == "Gestion"                   # 604 comptes et 9 classes
    assert next(c for c in pcci if c["numero"] == "6581")["libelle"] == "Cadres conventionnés"
    corps = {"parent": "5701", "suite": "1", "libelle": "Caisse Matete CDF", "ouvert": True, "saisissable": True}
    def refus(c, route="/api/plan-comptes"):
        r = compta.post(route, c, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert "Parent" in refus({**corps, "parent": "5799"})
    assert "chiffres" in refus({**corps, "suite": "1A"})
    assert "Statut" in refus({**corps, "ouvert": None})
    assert chef.post("/api/plan-comptes", corps, **H).status_code == 403
    assert "existe déjà" in refus({**corps, "parent": "57", "suite": "0"})         # 570 est déjà au PCCI
    l = compta.post("/api/plan-comptes", {**corps, "parent": "570", "suite": "1"}, **H).json()
    c = next(x for x in l["comptes"] if x["numero"] == "5701")
    assert (c["pcci"], c["libelle"], c["ouvert"]) == (False, "Caisse Matete CDF", True)
    l = compta.post("/api/plan-comptes/5701", {**corps, "parent": "570", "suite": "1", "libelle": "Caisse Matete", "ouvert": False, "lettrageAuto": True}, **H).json()
    c = next(x for x in l["comptes"] if x["numero"] == "5701")
    assert (c["libelle"], c["ouvert"], c["lettrageAuto"]) == ("Caisse Matete", False, True)
    assert "PCCI" in refus({**corps, "parent": "57", "suite": "0"}, "/api/plan-comptes/570")              # S102-1
    assert "PCCI" in refus({}, "/api/plan-comptes/570/suppression")
    l = compta.post("/api/plan-comptes/5701/suppression", **H).json()
    assert not [x for x in l["comptes"] if x["numero"] == "5701"]

def test_numero_de_compte(clients):
    """S17 (p. 26) : règle Prefixe, Suffixe, Position ; sans règle, N° Client et suffixe sur deux chiffres"""
    from noyau.services import composer_numero_compte
    assert composer_numero_compte(None, "0412-000321", "0412", 2) == "0412-000321-02"
    assert composer_numero_compte({"prefixe": True, "suffixe": True, "position": 3}, "0412-000321", "0412", 2) == "0412-0412-000321-002"
    assert composer_numero_compte({"prefixe": False, "suffixe": False, "position": 2}, "0412-000321", "0412", 2) == "0412-000321"
    chef, agent = clients["chef"], clients["agent"]
    connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    l = chef.get("/api/numerotation-comptes", **H).json()
    assert l["regle"] is None and l["exemple"]["agence"] == "0412"
    r = chef.post("/api/numerotation-comptes", {"prefixe": True, "suffixe": True, "position": 0}, **H)
    assert r.status_code == 422 and "Position" in r.json()["message"]
    assert agent.post("/api/numerotation-comptes", {"prefixe": True, "suffixe": True, "position": 3}, **H).status_code == 403
    l = chef.post("/api/numerotation-comptes", {"prefixe": True, "suffixe": True, "position": 3}, **H).json()
    assert l["regle"] == {"prefixe": True, "suffixe": True, "position": 3}


def test_budget_referentiels(clients):
    """S19 (p. 27 à 30) : huit référentiels du budget ; obligatoires, code unique, JJ/MM, Param Compte au plan, parents sans boucle,
    Supprimer logique refusé quand la valeur sert ailleurs (registre S19-1 à S19-8)"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    B = "/api/budget-referentiels"
    def ok(page, corps, lid=None):
        r = chef.post(f"{B}/{page}" + (f"/{lid}" if lid else ""), corps, **H); assert r.status_code == 200, r.content; return r.json()
    def refus(page, corps, lid=None):
        r = chef.post(f"{B}/{page}" + (f"/{lid}" if lid else ""), corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    l = chef.get(f"{B}/types_centre", **H).json()
    assert [x["menu"] for x in l["catalogue"]][:2] == ["Types de centre de coût", "Centres de coût"] and l["fiche"]["rafraichir"]
    tc = {x["code"]: x for x in l["lignes"]}
    assert tc["DIR"]["affichage"]["parentId"] == "Direction Générale"
    assert agent.post(f"{B}/types_centre", {"code": "X", "libelle": "X"}, **H).status_code == 403
    assert "Code, Libellé" in refus("types_centre", {"code": "", "libelle": ""})
    assert "existe déjà" in refus("types_centre", {"code": "AG", "libelle": "Autre"})
    assert "ne peut pas" in refus("types_centre", {"code": "INST", "libelle": "Institution", "parentId": tc["SER"]["id"]}, tc["INST"]["id"])
    assert "Type" in refus("centres", {"code": "AGM", "libelle": "Agence de Matete"})
    c = ok("centres", {"code": "AGM", "libelle": "Agence de Matete", "typeId": tc["SER"]["id"]})
    agm = next(x for x in c["lignes"] if x["code"] == "AGM")
    assert agm["affichage"]["typeId"] == "Service"
    assert "Centres de coût" in chef.post(f"{B}/types_centre/{tc['SER']['id']}/suppression", {}, **H).json()["message"]
    assert "Param Compte" in refus("types_budget", {"code": "BX", "libelle": "X", "paramCompte": "6x"})
    assert "aucun compte" in refus("types_budget", {"code": "BX", "libelle": "X", "paramCompte": "6*,99999*"})
    tb = ok("types_budget", {"code": "BX", "libelle": "BUDGET X", "paramCompte": " 6* , 70* "})
    assert next(x for x in tb["lignes"] if x["code"] == "BX")["paramCompte"] == "6*,70*"
    assert "nombre entier" in refus("types_periode", {"code": "BIM", "libelle": "Bimestriel", "dureeMois": "-2"})
    tp = ok("types_periode", {"code": "BIM", "libelle": "Bimestriel", "dureeMois": 2})
    bim = next(x for x in tp["lignes"] if x["code"] == "BIM"); assert (bim["dureeMois"], bim["dureeJours"]) == (2, 0)
    assert "Date Début, Date Fin" in refus("periodes", {"code": "B1", "libelle": "1er bimestre", "typeId": bim["id"]})
    assert "JJ/MM" in refus("periodes", {"code": "B1", "libelle": "1er bimestre", "typeId": bim["id"], "debut": "30/02", "fin": "28/02"})
    assert "précède" in refus("periodes", {"code": "B1", "libelle": "1er bimestre", "typeId": bim["id"], "debut": "01/03", "fin": "28/02"})
    ok("periodes", {"code": "B1", "libelle": "1er bimestre", "typeId": bim["id"], "debut": "01/01", "fin": "28/02"})
    assert "Année inconnu" in refus("plans", {"annee": 1990, "code": "1990-PL", "libelle": "Plan 1990"})
    p = ok("plans", {"annee": 2026, "code": "2026-PL", "libelle": "PLAN BUDGETAIRE ANNEE 2026"})["lignes"][0]
    assert p["affichage"]["annee"] == "2026"
    assert "Centre de coût" in refus("lignes", {"numero": "1", "libelle": "Salaires", "planId": p["id"]})
    li = ok("lignes", {"numero": "1", "libelle": "Salaires", "planId": p["id"], "centreId": agm["id"]})["lignes"][0]
    assert li["affichage"] == {"numero": "1", "libelle": "Salaires", "planId": "PLAN BUDGETAIRE ANNEE 2026", "centreId": "Agence de Matete", "bailleurId": ""}
    assert "existe déjà" in refus("lignes", {"numero": "1", "libelle": "Autre", "planId": p["id"], "centreId": agm["id"]})
    o = ok("operations", {"typeOperation": "DEPOT", "typeBudgetId": next(x for x in tb["lignes"] if x["code"] == "BO")["id"]})["lignes"][0]
    assert o["affichage"]["typeOperation"] == "DEPOT" and o["affichage"]["typeBudgetId"] == "Budget des opérations"
    assert "existe déjà" in refus("operations", {"typeOperation": "DEPOT", "typeBudgetId": o["typeBudgetId"]})
    assert "inconnu" in refus("operations", {"typeOperation": "PRET", "typeBudgetId": o["typeBudgetId"]})
    assert chef.post(f"{B}/lignes/{li['id']}/suppression", {}, **H).status_code == 200
    ok("lignes", {"numero": "1", "libelle": "Salaires", "planId": p["id"], "centreId": agm["id"]})      # numéro d'une ligne retirée : réutilisable
    m = ok("plans", {"annee": 2026, "code": "2026-PL", "libelle": "PLAN 2026"}, p["id"])
    assert m["lignes"][0]["libelle"] == "PLAN 2026"


def test_graine_complete_une_base_existante():
    """Base en ligne remplie le 14/11/2026 : la graine ajoute ce qui manque, sans doubler ni modifier (registre S14-4, S20-6, S131-8)"""
    from noyau.bd import executer, valeur
    from noyau.management.commands.graine import completer
    ins = valeur("select min(id) from institution")
    assert completer(ins) == 0                                                     # déjà complète : rien ajouté
    assert [r for r in (valeur("select string_agg(libelle, ',' order by code) from liste_reference where liste = 'civilite'"),)] == ["Monsieur,Madame"]
    executer("delete from liste_reference where liste in ('civilite', 'situation_matrimoniale')")
    executer("insert into liste_reference (institution_id, liste, code, libelle) values (%s, 'situation_matrimoniale', 'X', 'Union libre')", (ins,))
    executer("delete from schema_comptable where type_evenement = 'immo_dotation'")
    executer("delete from paie_type_retenue")
    assert completer(ins) == 2 + 1 + 5                                             # civilité, schéma comptable, types de retenue
    assert valeur("select string_agg(libelle, ',') from liste_reference where liste = 'situation_matrimoniale'") == "Union libre"   # liste remplie : intacte
    nb = lambda niveau: valeur("select count(*) from localite where niveau = %s", (niveau,))
    assert (nb("province"), nb("ville"), nb("commune")) == (26, 97 + 145, 571 + 476 + 233)       # nomenclature budgétaire 2015, § 3.7 (registre S20-9)
    assert valeur("""select string_agg(e.nature || ' ' || e.nom, ', ' order by e.nature, e.nom) from localite e join localite t on t.id = e.parent_id
                     join localite p on p.id = t.parent_id where p.nom = 'Nord-Ubangi' and t.nom = 'Businga' and t.nature = 'Territoire'""") == \
        "Commune Businga, Secteur Bodangabo, Secteur Businga, Secteur Karawa"
    assert valeur("select count(*) from localite where niveau = 'ville' and nature = 'Territoire'") == 145
    assert valeur("select count(*) from localite where niveau = 'ville' and nom like %s", ("%(territoire)%",)) == 0


def test_exemples_du_site_publie():
    """Exemples du site publié (registre T40) : créés par les règles des écrans, une seule fois ; un exemple refusé est sauté sans défaire les autres"""
    from noyau.bd import valeur
    from noyau.management.commands.exemples import exemples
    from noyau.management.commands.graine import completer
    fait = exemples()
    assert len(fait) == 9 and not any("sauté" in f for f in fait), fait
    assert exemples() == []
    assert valeur("select count(*) from compte_bancaire") == 2 and valeur("select nom from produit_credit") == "Crédit commerce"
    assert valeur("select salaire_base from paie_employe where matricule = 'EMP/000/26'") == 50955 * 26        # classe 7 du décret 25/22, annexe 2
    assert completer(valeur("select min(id) from institution")) == 0


def test_localisation(clients):
    """S20 : le découpage officiel (provinces à chefferies) se lit seulement ; l'institution tient les pays, les quartiers et les groupements
    (registre S20-1 à S20-11) ; un quartier s'ajoute aussi depuis une fiche (registre T41)"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    L = "/api/localisation"
    def refus(niveau, corps, lid=None):
        r = chef.post(f"{L}/{niveau}" + (f"/{lid}" if lid else ""), corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    pr = chef.get(f"{L}/province", **H).json()
    assert len(pr["lignes"]) == 26
    rdc = chef.get(f"{L}/pays", **H).json()["lignes"][0]
    assert (rdc["nationalite"], rdc["code"], rdc["zone"]) == ("Congolaise", "CD", "Afrique")
    assert agent.post(f"{L}/quartier", {"parentId": rdc["id"], "nom": "X"}, **H).status_code == 403
    assert "Nationalite, Code, Zone" in refus("pays", {"nom": "Angola"})
    assert "Zone inconnue" in refus("pays", {"nom": "Angola", "nationalite": "Angolaise", "code": "AO", "zone": "Lune"})
    assert "code existe" in refus("pays", {"nom": "Pays d'essai", "nationalite": "Essai", "code": "cd", "zone": "Afrique"})
    assert "existe déjà" in refus("pays", {"nom": "Congo", "nationalite": "Congolaise", "code": "CG", "zone": "Afrique"})     # pays du monde chargés (registre T42)
    nk = next(x for x in pr["lignes"] if x["nom"] == "Nord-Kivu")
    for niveau, corps in (("province", {"parentId": rdc["id"], "nom": "Nouvelle"}), ("ville", {"parentId": nk["id"], "nom": "Mutiri", "nature": "Ville"}),
                          ("commune", {"parentId": nk["id"], "nom": "Kasando", "nature": "Commune"})):
        assert "découpage officiel" in refus(niveau, corps)
    assert "découpage officiel" in refus("province", {}, nk["id"]) and chef.post(f"{L}/province/{nk['id']}/suppression", {}, **H).status_code == 422
    matete = next(x for x in chef.get(f"{L}/commune", **H).json()["lignes"] if x["nom"] == "Matete")
    assert "Commune, secteur ou chefferie" in refus("quartier", {"nom": "Mbanza-Lemba"})
    q = next(x for x in chef.post(f"{L}/quartier", {"parentId": matete["id"], "nom": "Mbanza-Lemba"}, **H).json()["lignes"] if x["nom"] == "Mbanza-Lemba")
    assert "existe déjà" in refus("quartier", {"parentId": matete["id"], "nom": "mbanza-lemba"})
    assert chef.post(f"{L}/quartier/{q['id']}", {"parentId": matete["id"], "nom": "Mbanza Lemba"}, **H).status_code == 200
    assert chef.post(f"{L}/quartier/{q['id']}/suppression", {}, **H).status_code == 200
    # Depuis la fiche du membre : l'agent ajoute un quartier absent, il rejoint la Localisation (registre T41)
    A = "/api/adresse/quartiers"
    r = agent.post(A, {"province": "Kinshasa", "ville": "Kinshasa", "nom": "Ndanu"}, **H); assert r.status_code == 422 and "Choisissez" in r.json()["message"]
    r = agent.post(A, {"province": "Kinshasa", "ville": "Kinshasa", "commune": "Limete", "nom": "Ndanu"}, **H); assert r.status_code == 200, r.content
    limete = [c for p in r.json()["arbre"] for pv in p["provinces"] if pv["province"] == "Kinshasa" for v in pv["villes"] for c in v["communes"] if c["commune"] == "Limete"]
    assert limete[0]["quartiers"] == ["Ndanu"]
    assert agent.post(A, {"province": "Kinshasa", "ville": "Kinshasa", "commune": "Limete", "nom": "ndanu"}, **H).status_code == 422

def test_credit_general(clients):
    """S21 (p. 32 à 36) : onze onglets ; Degré selon l'Instr. BCC 003, Terme selon le PCCI (registre S21-1 à S21-7)"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    C = "/api/credit-referentiels"
    def ok(page, corps, lid=None):
        r = chef.post(f"{C}/{page}" + (f"/{lid}" if lid else ""), corps, **H); assert r.status_code == 200, r.content; return r.json()
    def refus(page, corps, lid=None):
        r = chef.post(f"{C}/{page}" + (f"/{lid}" if lid else ""), corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    l = chef.get(f"{C}/objets", **H).json()
    assert [x["menu"] for x in l["catalogue"]][:2] == ["Objet Credit", "Type produit Credit"] and len(l["catalogue"]) == 11   # + Démarche de recouvrement (6.17)
    assert {"Prêt à la consommation", "Prêt commercial", "Crédit de trésorerie", "Prêt d'investissement"} <= {x["libelle"] for x in l["lignes"]}   # Instr. BCC 38, art. 6
    assert agent.post(f"{C}/cycles", {"code": "C03", "libelle": "Troisième cycle"}, **H).status_code == 403
    d = chef.get(f"{C}/degres", **H).json()["lignes"]                     # Instr. BCC 003, art. 12
    assert [(x["debut"], x["fin"], x["taux"]) for x in d] == [(0, 0, 0), (1, 30, 5), (31, 60, 25), (61, 90, 50), (91, 180, 75), (181, 365, 100), (366, 999999, 100)]
    assert "ne se modifie pas" in refus("degres", {"libelle": "X"})
    t = chef.get(f"{C}/termes", **H).json()["lignes"]                     # PCCI, classe 3
    assert [(x["libelle"], x["debut"], x["fin"]) for x in t] == [("Court terme", 1, 12), ("Moyen terme", 13, 60), ("Long terme", 61, 9999)]
    assert len(chef.get(f"{C}/periodicites", **H).json()["lignes"]) == 8
    ok("objets", {"libelle": "Achat de filets"})
    assert "existe déjà" in refus("objets", {"libelle": "achat de FILETS"})
    assert "existe déjà" in refus("cycles", {"code": "C01", "libelle": "X"})
    z = chef.get(f"{C}/zones", **H).json()
    ag = z["options"]["agenceId"][0]["id"]
    assert "Description" in refus("zones", {"code": "Z02", "nom": "Lemba", "agenceId": ag})
    assert "existe déjà" in refus("zones", {"code": "Z02", "nom": "matete", "description": "x", "agenceId": ag})
    ok("zones", {"code": "Z02", "nom": "Lemba", "description": "Commune de Lemba", "agenceId": ag})
    assert "Lemba" in chef.get("/api/referentiel", **H).json()["zones"]               # la zone de la fiche client (registre S21-4)
    ta = chef.get(f"{C}/types_assurance", **H).json()["lignes"][0]
    assert "n'existe pas" in refus("assureurs", {"nom": "Assureur A", "typeAssuranceId": ta["id"], "compte": "99999"})
    assert "email invalide" in refus("assureurs", {"nom": "Assureur A", "typeAssuranceId": ta["id"], "email": "x"})
    ok("assureurs", {"nom": "Assureur A", "typeAssuranceId": ta["id"], "portable": "+243 810 000 222"})
    us = chef.get(f"{C}/gestionnaires", **H).json()["options"]["utilisateurId"]
    assert "borne haute" in refus("gestionnaires", {"code": "1-AA", "nom": "Agent A", "montantDe": 500, "montantA": 100})
    g = ok("gestionnaires", {"code": "1-AA", "nom": "Agent A", "utilisateurId": us[0]["id"], "montantDe": 100, "montantA": 500, "enActivite": True})["lignes"][0]
    assert g["affichage"]["enActivite"] == "OUI"
    assert chef.get(f"/api/gestionnaires/{g['id']}/portefeuille", **H).json() == []


def test_ordre_remboursement(clients):
    """S22 (p. 37) : les cinq éléments une fois chacun, code des initiales, ordre unique ; l'ordre de chaque degré (S21) ; Code civil art. 152"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    l = chef.get("/api/ordres-remboursement", **H).json()
    assert [e["code"] for e in l["elements"]] == ["I", "C", "P", "E", "S"] and [x["code"] for x in l["lignes"]] == ["CIPES", "CPIES", "PICES"]
    def refus(corps, oid=None):
        r = chef.post("/api/ordres-remboursement" + (f"/{oid}" if oid else ""), corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert agent.post("/api/ordres-remboursement", {"ordre": list("ICPES")}, **H).status_code == 403
    assert "une fois chacun" in refus({"ordre": list("ICPE")})
    assert "une fois chacun" in refus({"ordre": list("ICPEE")})
    assert "existe déjà" in refus({"ordre": list("CIPES")})
    r = chef.post("/api/ordres-remboursement", {"ordre": list("ICPES")}, **H).json()["lignes"][-1]
    assert (r["code"], r["libelle"]) == ("ICPES", "Intérêt Capital Pénalité Epargne Solidarité")
    m = chef.post(f"/api/ordres-remboursement/{r['id']}", {"ordre": list("IPCES")}, **H).json()["lignes"][-1]
    assert m["id"] == r["id"] and m["code"] == "IPCES"
    d = chef.get("/api/credit-referentiels/degres", **H).json()
    assert d["lignes"][0]["affichage"]["ordre"] == "Pénalité, intérêt, capital, épargne, solidarité"
    cipes = next(x for x in l["lignes"] if x["code"] == "CIPES")
    assert "attaché à un degré" in chef.post(f"/api/ordres-remboursement/{cipes['id']}/suppression", {}, **H).json()["message"]
    d = chef.post("/api/credit-degres/ordres", {"ordres": {"7": m["id"]}}, **H).json()
    assert d["lignes"][6]["affichage"]["ordre"] == "Intérêt, pénalité, capital, épargne, solidarité" and d["lignes"][6]["taux"] == 100
    assert "inconnu" in chef.post("/api/credit-degres/ordres", {"ordres": {"9": m["id"]}}, **H).json()["message"]
    assert chef.post(f"/api/ordres-remboursement/{next(x for x in l['lignes'] if x['code'] == 'CPIES')['id']}/suppression", {}, **H).status_code == 200


PRODUIT = {"typeProduit": "CNO", "numero": "L001", "nom": "Crédit commerce", "devise": "CDF", "modeCalcul": "Dégressif", "typeInteret": "Fixe",
           "tauxInteret": "2,5", "tauxDiffere": 2, "montantMin": 100000, "montantMax": 5000000, "dureeMin": 3, "dureeMax": 12, "differeMin": 0, "differeMax": 2,
           "interetMin": 1, "interetMax": 4, "clientPhysique": True, "periodicite": "M", "modeDiffere": "Réparti", "paiementInteret": "Normal",
           "interetAnticipation": False, "ageMax": 65, "epargneNature": "Taux", "epargneValeur": 10, "categorie": "Prêt commercial",
           "penaliteAnticipation": 50, "frais": [{"typeFrais": "Frais de dossier", "nature": "Taux", "valeur": 1, "compte": "71520000"}]}


def test_simulation_credit(clients, journee):
    """S84 (p. 111) : échéance constante, méthode dégressive (Instr. BCC 38, art. 11) ; taux mensuel ; intérêts du différé répartis ; TEG proportionnel
    et actuariel avec frais et épargne obligatoire (Instr. BCC 38, art. 2, 4, 6, 9, annexe) ; bornes du produit (registre S84-1 à S84-9)"""
    chef, agent = clients["chef"], clients["agent"]
    pid = chef.post("/api/produits-credit", PRODUIT, **H).json()["produits"][0]["id"]
    sim = lambda **k: agent.post("/api/credit/simulation", {"produitId": pid, "montant": 100000000, "duree": 12, **k}, **H)
    assert "entre 3 et 12 mois" in sim(duree=24).json()["message"]
    assert "Montant du prêt" in sim(montant=100).json()["message"]
    r = sim().json()
    assert r["nombreTraites"] == 12 and r["echeanceConstante"] == 9748713                     # 1 000 000 × 2,5 % / (1 − 1,025^−12)
    assert sum(l["capital"] for l in r["echeancier"]) == 100000000 and r["echeancier"][-1]["capitalFin"] == 0
    assert r["echeancier"][0]["interet"] == 2500000 and r["frais"] == 1000000 and r["epargneObligatoire"] == 10000000
    assert (r["tegR"], r["tegA"]) == (38.49, 46.07)                                          # frais 1 % et épargne 10 % compris
    d = sim(differe=2).json()
    assert d["interetDiffere"] == 4000000 and sum(l["interet"] for l in d["echeancier"]) == r["totalInteret"] + 4000000
    assert d["dateDebut"] > r["dateDebut"]
    assert sim(periodicite="S").json()["nombreTraites"] == 12                                  # la périodicité du produit, toujours (registre S84-10)
    # 52 semaines par an (registre S21-3) : 12 mois, 52 échéances hebdomadaires ; 4 mois, 17 ; le taux de la semaine est le taux mensuel × 12 / 52
    ph = chef.post("/api/produits-credit", {**PRODUIT, "numero": "L002", "nom": "Crédit hebdomadaire", "periodicite": "S", "differeMax": 0}, **H).json()["produits"]
    hid = next(x["id"] for x in ph if x["nom"] == "Crédit hebdomadaire")
    w = agent.post("/api/credit/simulation", {"produitId": hid, "montant": 100000000, "duree": 12}, **H).json()
    assert w["nombreTraites"] == 52 and w["echeancier"][0]["interet"] == 576923               # 1 000 000 × 2,5 % × 12 / 52
    assert agent.post("/api/credit/simulation", {"produitId": hid, "montant": 100000000, "duree": 4}, **H).json()["nombreTraites"] == 17
    assert chef.post("/api/credit/simulation", {"produitId": pid, "montant": 100000000, "duree": 12}, **H).status_code == 403


def test_teg_fonds_solidarite(clients, journee):
    """V019-2 : le fonds de solidarité, versement dû au titre du prêt, entre dans le TEG ; rendu au membre, il revient à la dernière échéance ;
    mis en commun, il ne revient pas (Instr. BCC 38, art. 4 ; registre T354)"""
    chef, compta, agent = clients["chef"], clients["compta"], clients["agent"]
    assert compta.post("/api/plan-comptes", {"parent": "172", "suite": "90000", "libelle": "Fonds de solidarité commun", "ouvert": True, "saisissable": True}, **H).status_code == 200
    def produit(numero, **k):
        l = chef.post("/api/produits-credit", {**PRODUIT, "numero": numero, "nom": numero, **k}, **H).json()["produits"]
        return next(x["id"] for x in l if x["nom"] == numero)
    sim = lambda pid: agent.post("/api/credit/simulation", {"produitId": pid, "montant": 100000000, "duree": 12}, **H).json()
    fonds = {"solidariteNature": "Taux", "solidariteValeur": 1}
    sans, membre = sim(produit("L001")), sim(produit("L002", **fonds, solidariteDestination="membre"))
    commun = sim(produit("L003", **fonds, solidariteDestination="commun", solidariteCompte="17290000", solidariteAutorisationBcc="BCC/DSIF/2026/77"))
    assert (sans["tegR"], sans["tegA"], sans["fondsSolidarite"]) == (38.49, 46.07, 0)              # sans fonds : le TEG ne change pas
    assert membre["fondsSolidarite"] == commun["fondsSolidarite"] == 1000000
    assert sans["tegR"] < membre["tegR"] < commun["tegR"] and sans["tegA"] < membre["tegA"] < commun["tegA"]


def test_teg_du_mois(clients, journee):
    """V019-6 : barème des taux créditeurs par maturité et TEG moyen par catégorie, chaque mois ; TEG individuels sans nom ni compte du client
    (Instr. BCC 38, art. 16, al. 1 et 2 ; loi 002/2002, art. 79 ; registre T357)"""
    from noyau.bd import executer, lignes, valeur
    chef, agent = clients["chef"], clients["agent"]
    cid = credit_mis_en_place(clients)
    def colonnes(table, sauf):
        return ", ".join(r["column_name"] for r in lignes("""select column_name from information_schema.columns where table_name = %s and column_name <> all(%s)
                                                              and is_identity = 'NO' and is_generated = 'NEVER'""", (table, sauf)))
    cd, cc = colonnes("demande_credit", ["id", "numero"]), colonnes("credit", ["id", "numero", "demande_id"])
    def copie(numero, teg, le, statut="mis_en_place"):
        did = valeur(f"insert into demande_credit (numero, {cd}) select %s, {cd} from demande_credit where id = (select demande_id from credit where id = %s) returning id", (numero, cid))
        executer(f"insert into credit (numero, demande_id, {cc}) select %s, %s, {cc} from credit where id = %s", (numero, did, cid))
        executer("update credit set teg_r = %s, mis_en_place_le = %s, statut = %s where numero = %s", (teg, le, statut, numero))
    executer("update credit set teg_r = 30 where id = %s", (cid,))
    copie("0412/L001/90002", 40, "2026-11-20"); copie("0412/L001/90003", 90, "2026-10-31"); copie("0412/L001/90004", 99, "2026-11-10", "refuse")
    P = {"numero": 6, "code": "DAT", "famille": "EPARGNE", "libelle": "Dépôt à terme", "devise": "CDF", "soldeMinimum": 0, "nbMaxComptes": 2, "tauxInteret": "6",
         "operer": True, "depotCheque": False, "caution": False, "nantissement": False, "calculerInteret": True, "soldeNegatif": False, "repartitionGroupe": False, "actif": True, "tauxNegociable": True}
    assert chef.post("/api/produits-epargne", P, **H).status_code == 200
    pid = next(x["id"] for x in chef.get("/api/produits-epargne").json()["produits"] if x["code"] == "DAT")
    assert chef.post("/api/parametrage-epargne", {"onglet": "DAT", "produitId": pid, "compteLie": "340"}, **H).status_code == 200
    x = agent.post("/api/epargne/dat", {"cle": cle(), "produitId": pid, "tiersId": T("0412-000318"), "compteEmetteurId": C("0412-000318-02"), "montant": 1000000,
                                        "duree": 12, "tauxPenalite": "2", "aEcheance": True, "dateDepot": "2026-11-05", "observation": "", "reconduction": False}, **H).json()
    assert chef.post(f"/api/epargne/dat/{x['id']}/validation", **H).status_code == 200
    e = chef.get("/api/parametrage/conditions-banque/teg?mois=2026-11", **H).json()
    k = next(c for c in e["tegCategories"] if c["categorie"] == "Prêt commercial")
    assert (k["nombre"], k["tegMoyen"]) == (2, 35.0)                       # 30 et 40 ; ni le crédit d'octobre ni le crédit refusé
    assert [c["categorie"] for c in e["tegCategories"]] == ["Prêt à la consommation", "Prêt commercial", "Crédit de trésorerie", "Prêt d'investissement"]
    assert [(x["teg"], x["date"]) for x in e["tegIndividuels"]] == [(30.0, "2026-11-05"), (40.0, "2026-11-20")]
    assert "Kalala" not in str(e["tegIndividuels"]) and "0412-000318" not in str(e["tegIndividuels"])   # loi 002/2002, art. 79
    dat = next(b for b in e["bareme"] if b["code"] == "DAT")
    assert (dat["aTerme"], dat["durees"], dat["taux"], dat["negociable"]) == (True, [12], 6.0, True)
    assert all(not b["aTerme"] and not b["negociable"] for b in e["bareme"] if b["code"] != "DAT")
    assert chef.get("/api/parametrage/conditions-banque/teg?mois=2026-10", **H).json()["tegCategories"][1]["nombre"] == 1
    for mois, message in (("", "À remplir : mois et année."), ("2026-13", "Mois ou année invalide.")):
        r = chef.get(f"/api/parametrage/conditions-banque/teg?mois={mois}", **H)
        assert r.status_code == 422 and r.json()["message"] == message


def test_analyse_financiere(clients, journee):
    """S85 (p. 112) : revenu net, capacité de remboursement (échéance mensuelle de la simulation S84), bilan, ratios, garanties ; avis obligatoire (registre CR-11, S85)"""
    chef, agent = clients["chef"], clients["agent"]
    pid = chef.post("/api/produits-credit", PRODUIT, **H).json()["produits"][0]["id"]
    D = {"revenus": 300000000, "achats": 150000000, "chargesExploitation": 50000000, "chargesFamiliales": 30000000, "autresEcheances": 0,
         "tresorerie": 20000000, "stocks": 80000000, "creances": 0, "immobilisations": 100000000, "dettesCourtTerme": 40000000, "dettesLongTerme": 0,
         "garanties": [{"type": "Gage", "description": "Moto", "valeur": 150000000}]}
    a = {"type": "developpee", "tiersId": T("0412-000318"), "produitId": pid, "montant": 100000000, "duree": 12, "donnees": D, "avis": "favorable"}
    r = agent.post("/api/credit/analyses", {**a, "avis": ""}, **H)
    assert r.status_code == 422 and "Avis" in r.json()["message"]
    assert "entre 3 et 12 mois" in agent.post("/api/credit/analyses", {**a, "duree": 24}, **H).json()["message"]
    v = agent.post("/api/credit/analyses", a, **H).json()
    assert v["numero"] == "AF000001" and v["resultats"]["echeanceMensuelle"] == 9748713 and v["resultats"]["revenuNet"] == 70000000
    assert (v["resultats"]["capacite"], v["resultats"]["endettement"], v["resultats"]["liquidite"], v["resultats"]["couverture"]) == (13.93, 25.0, 250.0, 150.0)
    assert agent.get(f"/api/credit/analyses?tiersId={T('0412-000318')}", **H).json()["analyses"][0]["numero"] == "AF000001"
    assert clients["caisse"].post("/api/credit/analyses", a, **H).status_code == 403


def test_dossier_credit(clients, journee, monkeypatch):
    """S86 à S88 (p. 113 et 114) : demande avec double saisie, contrôle par un autre utilisateur, approbation : Centrale des risques (Instr. BCC 05),
    fonds propres et plafond par emprunteur (Instr. BCC 002, art. 29 ; loi 002/2002, art. 59), apparenté (Instr. BCC 51) ; registre S86 à S88, CR-2, CR-3, CR-14"""
    chef, agent = clients["chef"], clients["agent"]
    pid = chef.post("/api/produits-credit", PRODUIT, **H).json()["produits"][0]["id"]
    ctx = agent.get("/api/credit/dossiers/contexte", **H).json()
    pr = next(x for x in ctx["provinces"] if x["nom"] == "Kinshasa")["id"]; vi = next(x for x in ctx["villes"] if x["provinceId"] == pr)["id"]
    k = T("0412-000318")                                                          # Kalala, une femme
    e = {"nbHommes": 0, "nbFemmes": 1, "montantHommes": 0, "montantFemmes": 100000000, "nbGroupes": 0}
    d = {"produitId": pid, "tiersId": k, "duree": 12, "provinceId": pr, "villeId": vi, **e, "ressaisie": e, "consentementLe": "2026-11-01", "consentementRef": "CR-1",
         **infos_credit(chef, k)}
    refus = lambda c, url, x: c.post(url, x, **H).json()["message"]
    assert "pièce signée" in refus(agent, "/api/credit/dossiers", {**d, "consentementRef": ""})     # Instr. BCC 05, art. 13 (plan 3.14)
    assert "Objet de crédit" in refus(agent, "/api/credit/dossiers", {**d, "objetId": None})          # la demande porte ce que demandait la mise en place (plan 6.1)
    assert "épargne obligatoire" in refus(agent, "/api/credit/dossiers", {**d, "compteEpargneId": None})
    assert "de son sexe" in refus(agent, "/api/credit/dossiers", {**d, "nbHommes": 1, "nbFemmes": 0, "montantHommes": 100000000, "montantFemmes": 0,
                                                                  "ressaisie": {**e, "nbHommes": 1, "nbFemmes": 0, "montantHommes": 100000000, "montantFemmes": 0}})
    from noyau.bd import executer                                             # plafond facultatif du cycle (plan 2.13 ; registre T141)
    executer("update credit_cycle set montant_max = 500000 where code = 'C01'")
    assert "au plus 500 000 CDF pour le cycle « Premier cycle »" in refus(agent, "/api/credit/dossiers", d)
    executer("update credit_cycle set montant_max = null where code = 'C01'")
    x = agent.post("/api/credit/dossiers", d, **H).json()
    assert (x["numero"], x["statut"], x["montant"], x["cycle"]) == ("DC000001", "saisie", 100000000, "Premier cycle")   # cycle calculé : 1er crédit
    assert "Droit manquant" in refus(agent, f"/api/credit/dossiers/{x['id']}/controle", VERIF)   # l'agent ne vérifie pas (registre T271)
    assert "ne correspond pas" in refus(clients["resp"], f"/api/credit/dossiers/{x['id']}/controle", {**VERIF, "montant": 90000000})   # ressaisi sans le voir
    assert "Centrale des risques" in refus(clients["resp"], f"/api/credit/dossiers/{x['id']}/controle", {**VERIF, "consultationCrRef": ""})
    assert clients["resp"].post(f"/api/credit/dossiers/{x['id']}/controle", {**VERIF, "consultationCrRef": "CR-2026-0001"}, **H).json()["statut"] == "controlee"
    a = {"montantApprouve": 100000000, **DECISION}
    assert "Droit manquant" in refus(clients["resp"], f"/api/credit/dossiers/{x['id']}/approbation", a)   # qui vérifie n'a pas la décision (Instr. BCC 008, art. 66)
    # le consentement signé est enregistré avec la demande (Instr. BCC 05, art. 13 ; plan 3.14)
    assert [(c["code"], c["dateDebut"]) for c in agent.get(f"/api/tiers/{k}/consentements").json()][-1] == ("CR-1", "2026-11-01")
    assert "Fonds propres prudentiels non arrêtés" in refus(chef, f"/api/credit/dossiers/{x['id']}/approbation", a)
    arreter_fonds_propres("2026-10-31", 500000000)            # 5 000 000 CDF : 10 % = 500 000 CDF
    assert "Plafond par emprunteur" in refus(chef, f"/api/credit/dossiers/{x['id']}/approbation", a)
    clients["conf"].post("/api/conformite/apparentes/" + str(k), {"lien": "personnel"}, **H)
    assert "Conseil d'administration" in refus(chef, f"/api/credit/dossiers/{x['id']}/approbation", {**a, "accordBccRef": "BCC/2026/12"})
    # Registre T320 : aucune dérogation de la BCC au plafond de 20 % des fonds propres prudentiels pour les apparentés (Instr. BCC 002, art. 25 ;
    # loi 002/2002, art. 61) ; la référence de la BCC ne lève que les 20 % des dépôts (art. 59, 4°)
    ap = {**a, "accordConseilRef": "CA/2026/3", "accordBccRef": "BCC/2026/12"}
    arreter_fonds_propres("2026-10-31", 400000000)            # 20 % = 800 000 CDF, sous le crédit de 1 000 000 CDF
    assert "art. 25" in refus(chef, f"/api/credit/dossiers/{x['id']}/approbation", ap)
    arreter_fonds_propres("2026-11-01", 100000000000)
    from noyau import dossiers as dos
    monkeypatch.setattr(dos, "depots_membres", lambda u: 400000000)   # 20 % des dépôts = 800 000 CDF
    v = chef.post(f"/api/credit/dossiers/{x['id']}/approbation", ap, **H).json()
    monkeypatch.undo()
    clients["conf"].post("/api/conformite/apparentes/" + str(k), {"lien": None}, **H)
    assert (v["statut"], v["montantApprouve"], v["consultationCrRef"]) == ("mise_en_place", 100000000, "CR-2026-0001")   # le crédit naît à la décision (plan 6.1)
    c = agent.get(f"/api/credit/credits/{v['creditId']}", **H).json()
    assert (c["numero"], c["statut"], c["montant"], c["nombreTraites"], c["tegA"]) == ("0412/L001/00001", "mis_en_place", 100000000, 12, 46.07)
    assert sum(e["capital"] for e in c["echeancier"]) == 100000000 and c["epargneObligatoire"] == 10000000 and c["frais"] == 1000000
    assert agent.get("/api/credit/dossiers?statut=mise_en_place", **H).json()[0]["numero"] == "DC000001"


# Plan d'allègement, point 6.1 : vérification (montant ressaisi sans le voir, Centrale des risques, avis) et décision (commission de crédit d'une COOPEC)
VERIF = {"avis": "accepte", "montant": 100000000, "consultationCrLe": "2026-11-05", "consultationCrRef": "CR-1"}
DECISION = {"membres": [{"nom": n, "avis": "accepte"} for n in ("Mbala", "Ilunga", "Kabeya")], "referencePv": "PV-1"}


def infos_credit(chef, k) -> dict:
    """Ce que la mise en place demandait se saisit à la demande (plan 6.1) : objet, compte d'épargne obligatoire du membre"""
    return {"objetId": objet_credit(chef), "compteEpargneId": ident("select id from compte_depot where tiers_id = %s and statut = 'ouvert' and devise = 'CDF' order by numero limit 1", (k,))}


def demande_verifiee(clients, produit=None, infos=None):
    """Produit, demande complète de Kalala (1 000 000 CDF sur 12 mois), vérifiée par le responsable crédit ; infos : champs de la demande en plus"""
    chef, agent = clients["chef"], clients["agent"]
    pid = chef.post("/api/produits-credit", produit or PRODUIT, **H).json()["produits"][0]["id"]
    ctx = agent.get("/api/credit/dossiers/contexte", **H).json()
    pr = next(x for x in ctx["provinces"] if x["nom"] == "Kinshasa")["id"]; vi = next(x for x in ctx["villes"] if x["provinceId"] == pr)["id"]
    k = T("0412-000318")
    e = {"nbHommes": 0, "nbFemmes": 1, "montantHommes": 0, "montantFemmes": 100000000, "nbGroupes": 0}
    x = agent.post("/api/credit/dossiers", {"produitId": pid, "tiersId": k, "duree": 12, "provinceId": pr, "villeId": vi, **e, "ressaisie": e, "consentementLe": "2026-11-01",
                                            "consentementRef": "CR-1", "consentementBic": True, **infos_credit(chef, k), **(infos or {})}, **H)
    assert x.status_code == 200, x.content
    v = clients["resp"].post(f"/api/credit/dossiers/{x.json()['id']}/controle", VERIF, **H)
    assert v.status_code == 200, v.content
    agent.post(f"/api/tiers/{k}/consentements", {"code": "CR", "dateDebut": "2026-01-01", "dateFin": "", "commentaire": ""}, **H)
    arreter_fonds_propres("2026-10-31", 100000000000)
    return pid, x.json()["id"], k


def test_consentement_bic(clients, journee):
    """Instr. BCC 05, art. 13 et Instr. BCC 65, art. 18 : consentement à la Centrale des risques, recueilli pour chaque demande, lié à son dossier et
    vérifié à la décision ; celui aux bureaux d'information sur le crédit est une case à part, libre (Instr. BCC 65, art. 16 ; choix du porteur q32)"""
    from noyau.bd import executer
    chef = clients["chef"]
    pid, did, k = demande_verifiee(clients)
    assert lignes_bd("select bic, demande_credit_id, commentaire from consentement where demande_credit_id = %s", (did,)) == [(True, did, "Demande de crédit DC000001")]
    v = clients["agent"].get("/api/credit/dossiers?statut=controlee", **H).json()[0]
    assert (v["consentementLe"], v["consentementRef"], v["consentementBic"]) == ("2026-11-01", "CR-1", True)
    # le consentement d'une autre demande, ou celui de l'ancienne route, ne vaut pas pour celle-ci
    executer("update consentement set demande_credit_id = null where demande_credit_id = %s", (did,))
    a = {"montantApprouve": 100000000, **DECISION}
    r = chef.post(f"/api/credit/dossiers/{did}/approbation", a, **H)
    assert r.status_code == 422 and r.json()["message"] == "Pas de consentement écrit à la Centrale des risques pour cette demande (Instr. BCC 05, art. 13 ; Instr. BCC 65, art. 18)."
    # q32 : la Centrale des risques seule suffit au crédit ; le refus des bureaux ne l'empêche pas
    executer("update consentement set demande_credit_id = %s, bic = false where commentaire = 'Demande de crédit DC000001'", (did,))
    assert clients["agent"].get("/api/credit/dossiers?statut=controlee", **H).json()[0]["consentementBic"] is False
    r = chef.post(f"/api/credit/dossiers/{did}/approbation", a, **H)
    assert r.status_code == 200, r.content
    assert lignes_bd("select bic, code from consentement where demande_credit_id = %s order by id", (did,)) == [(False, "CR-1")]


def test_consentement_bic_migration():
    """Migration 0269 : une clause ancienne se lie à la demande dont son commentaire porte le numéro, chez le même client (Instr. BCC 65, art. 18)"""
    from pathlib import Path
    sql = (Path(__file__).resolve().parents[1] / "noyau" / "sql" / "0269_consentement_bic.sql").read_text(encoding="utf-8")
    assert "c.commentaire = 'Demande de crédit ' || d.numero" in sql and "d.tiers_id = c.tiers_id" in sql and "bic boolean not null default false" in sql


def credit_approuve(clients, produit=None, infos=None):
    """Demande vérifiée puis décidée par la commission : le crédit naît à la décision (plan 6.1)"""
    pid, did, k = demande_verifiee(clients, produit, infos)
    a = clients["chef"].post(f"/api/credit/dossiers/{did}/approbation", {"montantApprouve": 100000000, **DECISION}, **H)
    assert a.status_code == 200, a.content
    return pid, did, k


def objet_credit(chef) -> int:
    o = ident("select id from credit_objet where libelle = 'Achat de marchandises'")
    if o:
        return o
    chef.post("/api/credit-referentiels/objets", {"libelle": "Achat de marchandises"}, **H)
    return ident("select id from credit_objet where libelle = 'Achat de marchandises'")


def credit_mis_en_place(clients, produit=None, infos=None) -> int:
    """Crédit de Kalala né à la décision, en attente du visa du service financier (plan 6.1)"""
    _, did, _ = credit_approuve(clients, produit, infos)
    return ident("select id from credit where demande_id = %s", (did,))


def test_visas_credit(clients, journee):
    """Plan d'allègement, point 6.1 : la vérification et la décision tiennent les visas du responsable crédit et du comité ; reste le visa du service
    financier (S90), quatre yeux ; historique, crédits validés non débloqués (S91, S92)"""
    chef, agent, compta = clients["chef"], clients["agent"], clients["compta"]
    cid = credit_mis_en_place(clients)
    file = lambda c, n: [x["id"] for x in c.get(f"/api/credit/visas?niveau={n}", **H).json()]
    assert file(chef, "responsable_credit") == [] and file(chef, "comite") == [] and file(chef, "service_financier") == [cid]
    # ni l'agent, ni qui a vérifié, ni qui a décidé ne vise pour le service financier (Instr. BCC 008, art. 66 ; registres CR-28, T271)
    for c in (agent, clients["resp"], chef):
        assert "Droit manquant" in c.post(f"/api/credit/visas/{cid}/service_financier", {"avis": "accepte"}, **H).json()["message"]
    assert clients["cc"].post(f"/api/credit/visas/{cid}/service_financier", {"avis": "accepte"}, **H).json()["statut"] == "vise"
    h = chef.get("/api/credit/visas-historique?niveau=comite&avis=accepte&du=2026-01-01&au=2026-12-31", **H).json()
    assert h[0]["numero"] == "0412/L001/00001" and h[0]["referencePv"] == "PV-1" and len(h[0]["membres"]) == 3


def test_verification_refus(clients, journee):
    """Plan 6.1 : un refus à la vérification arrête la demande ; aucun crédit ne naît ; l'historique le garde, avec son motif"""
    chef, agent = clients["chef"], clients["agent"]
    pid = chef.post("/api/produits-credit", PRODUIT, **H).json()["produits"][0]["id"]
    ctx = agent.get("/api/credit/dossiers/contexte", **H).json()
    pr = next(x for x in ctx["provinces"] if x["nom"] == "Kinshasa")["id"]; vi = next(x for x in ctx["villes"] if x["provinceId"] == pr)["id"]
    k = T("0412-000318"); e = {"nbHommes": 0, "nbFemmes": 1, "montantHommes": 0, "montantFemmes": 100000000, "nbGroupes": 0}
    x = agent.post("/api/credit/dossiers", {"produitId": pid, "tiersId": k, "duree": 12, "provinceId": pr, "villeId": vi, **e, "ressaisie": e, "consentementLe": "2026-11-01",
                                            "consentementRef": "CR-1", **infos_credit(chef, k)}, **H).json()
    assert "motif" in clients["resp"].post(f"/api/credit/dossiers/{x['id']}/controle", {"avis": "refuse"}, **H).json()["message"]
    r = clients["resp"].post(f"/api/credit/dossiers/{x['id']}/controle", {"avis": "refuse", "motif": "Revenus non justifiés"}, **H).json()
    assert (r["statut"], r["refusNiveau"], r["motif"], r["creditId"]) == ("rejetee", "responsable_credit", "Revenus non justifiés", None)
    h = chef.get("/api/credit/visas-historique?niveau=responsable_credit&avis=refuse&du=2026-01-01&au=2026-12-31", **H).json()
    assert (h[0]["numero"], h[0]["motif"]) == ("DC000001", "Revenus non justifiés")


def test_demande_montant(clients, journee):
    """Plan 6.3 : un « Montant demandé » ; l'effectif d'une personne physique se lit sur sa fiche ; plus de ressaisie"""
    chef, agent = clients["chef"], clients["agent"]
    pid = chef.post("/api/produits-credit", PRODUIT, **H).json()["produits"][0]["id"]
    ctx = agent.get("/api/credit/dossiers/contexte", **H).json()
    pr = next(x for x in ctx["provinces"] if x["nom"] == "Kinshasa")["id"]; vi = next(x for x in ctx["villes"] if x["provinceId"] == pr)["id"]
    k = T("0412-000318")
    base = {"produitId": pid, "tiersId": k, "duree": 12, "provinceId": pr, "villeId": vi, "consentementLe": "2026-11-01", "consentementRef": "CR-1", **infos_credit(chef, k)}
    assert "Montant demandé" in agent.post("/api/credit/dossiers", {**base, "montant": 0}, **H).json()["message"]
    x = agent.post("/api/credit/dossiers", {**base, "montant": 100000000}, **H)
    assert x.status_code == 200, x.content
    assert (x.json()["montant"], x.json()["nbFemmes"], x.json()["nbHommes"], x.json()["montantFemmes"]) == (100000000, 1, 0, 100000000)


def test_commission_unanime(clients, journee):
    """Un seul avis contraire de la commission de crédit refuse la demande à la décision (loi 002/2002, art. 43 ; Instr. BCC 007, art. 32)"""
    chef = clients["chef"]
    _, did, _ = demande_verifiee(clients)
    m = [{"nom": "Mbala", "avis": "accepte"}, {"nom": "Ilunga", "avis": "refuse"}, {"nom": "Kabeya", "avis": "accepte"}]
    assert "trois membres" in chef.post(f"/api/credit/dossiers/{did}/approbation", {"montantApprouve": 100000000, "avis": "accepte"}, **H).json()["message"]
    r = chef.post(f"/api/credit/dossiers/{did}/approbation", {"membres": m, "motif": "Capacité insuffisante", "montantApprouve": 100000000}, **H).json()
    assert (r["statut"], r["refusNiveau"], r["creditId"]) == ("rejetee", "comite", None)


def test_appel_au_conseil(clients, journee):
    """B29 : le Conseil d'administration statue en appel sur un refus de la Commission de crédit (Instr. BCC 007, art. 18). Accordé, le crédit
    naît et attend le visa du service financier ; un refus ne se porte qu'une fois en appel"""
    chef, compta = clients["chef"], clients["compta"]
    _, did, _ = demande_verifiee(clients)
    appel = lambda d: chef.post(f"/api/credit/dossiers/{did}/appel", d, **H)
    assert "Seule une décision de la Commission" in appel({"decision": "accorde", "reference": "CA-7"}).json()["message"]
    m = [{"nom": "Mbala", "avis": "accepte"}, {"nom": "Ilunga", "avis": "refuse"}, {"nom": "Kabeya", "avis": "accepte"}]
    assert chef.post(f"/api/credit/dossiers/{did}/approbation", {"membres": m, "motif": "Capacité insuffisante"}, **H).json()["statut"] == "rejetee"
    assert "Décision du Conseil" in appel({"reference": "CA-7"}).json()["message"]
    assert "Référence de la décision" in appel({"decision": "accorde", "reference": " "}).json()["message"]
    r = appel({"decision": "accorde", "reference": "CA-7"}).json()
    assert (r["statut"], r["appel"]) == ("mise_en_place", "accorde") and r["creditId"]
    assert "Seule une décision de la Commission" in appel({"decision": "confirme", "reference": "CA-8"}).json()["message"]
    assert [x["id"] for x in clients["cc"].get("/api/credit/visas?niveau=service_financier", **H).json()] == [r["creditId"]]
    h = chef.get("/api/credit/visas-historique?niveau=comite&avis=refuse&du=2026-01-01&au=2026-12-31", **H).json()
    assert (h[0]["demandeId"], h[0]["appel"]) == (did, "Accordé (CA-7)")
    assert clients["cc"].post(f"/api/credit/visas/{r['creditId']}/service_financier", {"avis": "accepte"}, **H).json()["statut"] == "vise"


def test_appel_montant_reduit(clients, journee):
    """V037-2 : tout membre se pourvoit devant le Conseil d'administration contre une décision de la Commission de crédit (loi 002/2002, art. 43 ;
    Instr. BCC 007, art. 18), donc aussi contre un montant approuvé inférieur au montant demandé, tant que le crédit attend ses visas. Accordé : le
    montant monte, au plus au montant demandé, et le crédit se recalcule ; confirmé : rien ne change (registre T370)"""
    from noyau.bd import executer
    chef = clients["chef"]
    _, did, _ = demande_verifiee(clients)
    appel = lambda d: chef.post(f"/api/credit/dossiers/{did}/appel", d, **H)
    r = chef.post(f"/api/credit/dossiers/{did}/approbation", {"montantApprouve": 60000000, **DECISION}, **H)
    assert r.status_code == 200, r.content
    cid = r.json()["creditId"]
    montants = lambda: (ident("select montant_approuve from demande_credit where id = %s", (did,)), ident("select montant from credit where id = %s", (cid,)),
                        ident("select sum(capital) from echeance where credit_id = %s", (cid,)))
    hist = lambda: [(x["demandeId"], x["appelPossible"], x["appel"]) for x in chef.get("/api/credit/visas-historique?niveau=comite&avis=accepte&du=2026-01-01&au=2026-12-31", **H).json()]
    assert montants() == (60000000, 60000000, 60000000) and hist() == [(did, True, "")]
    executer("update institution set profil = 'societe_microfinance'")
    assert "propre aux coopératives" in appel({"decision": "accorde", "reference": "CA-9", "montantApprouve": 90000000}).json()["message"]
    executer("update institution set profil = 'coopec'")
    # confirmé : la décision de la Commission reste
    r = appel({"decision": "confirme", "reference": "CA-8"})
    assert r.status_code == 200, r.content
    assert montants() == (60000000, 60000000, 60000000) and hist() == [(did, False, "Décision confirmée (CA-8)")]
    assert "Seule une décision de la Commission" in appel({"decision": "accorde", "reference": "CA-9", "montantApprouve": 90000000}).json()["message"]
    executer("update demande_credit set appel_decision = null, appel_reference = null, appel_le = null, appel_par = null where id = %s", (did,))   # autre appel, pour la suite
    borne = "Montant approuvé : plus que le montant approuvé par la Commission de crédit, au plus le montant demandé."
    assert appel({"decision": "accorde", "reference": "CA-9", "montantApprouve": 60000000}).json()["message"] == borne
    assert appel({"decision": "accorde", "reference": "CA-9", "montantApprouve": 100000001}).json()["message"] == borne
    assert hist() == [(did, True, "")]                                  # refus : rien n'est écrit
    # la hausse passe le plafond par emprunteur : sans référence de la BCC, refusée, rien ne change (Instr. BCC 002, art. 29 ; registre T370)
    arreter_fonds_propres("2026-10-31", 800000000)                    # 10 % = 80 000 000, sous l'encours de 90 000 000 après la hausse
    assert "Plafond par emprunteur dépassé" in appel({"decision": "accorde", "reference": "CA-9", "montantApprouve": 90000000}).json()["message"]
    assert montants() == (60000000, 60000000, 60000000) and hist() == [(did, True, "")]
    arreter_fonds_propres("2026-10-31", 100000000000)
    # commissaire aux comptes client, dans les douze mois avant la prise d'effet du contrat : l'appel accordé est refusé (Instr. BCC 19, art. 23 ; T366)
    cac = lambda d: clients["conf"].post(f"/api/conformite/commissaires/{T('0412-000318')}", d, **H)
    assert cac({"effet": "2027-10-05"}).status_code == 200
    assert "Instr. BCC 19, art. 23" in appel({"decision": "accorde", "reference": "CA-9", "montantApprouve": 90000000}).json()["message"]
    assert montants() == (60000000, 60000000, 60000000) and hist() == [(did, True, "")]
    assert cac({"effet": ""}).status_code == 200
    r = appel({"decision": "accorde", "reference": "CA-9", "montantApprouve": 90000000})
    assert r.status_code == 200, r.content
    assert (r.json()["montantApprouve"], r.json()["statut"], r.json()["creditId"]) == (90000000, "mise_en_place", cid)
    assert montants() == (90000000, 90000000, 90000000) and hist() == [(did, False, "Accordé (CA-9)")]
    assert "Seule une décision de la Commission" in appel({"decision": "accorde", "reference": "CA-10", "montantApprouve": 100000000}).json()["message"]
    # le crédit visé par le service financier : son montant ne change plus
    executer("update demande_credit set appel_decision = null, appel_reference = null, appel_le = null, appel_par = null where id = %s", (did,))
    assert clients["cc"].post(f"/api/credit/visas/{cid}/service_financier", {"avis": "accepte"}, **H).json()["statut"] == "vise"
    assert hist() == [(did, False, "")]
    assert "Seule une décision de la Commission" in appel({"decision": "accorde", "reference": "CA-10", "montantApprouve": 100000000}).json()["message"]


def test_commissaire_aux_comptes(clients, journee):
    """V010-1 : le commissaire aux comptes client (son employeur, un associé, un membre de l'équipe de mission) ne reçoit plus de nouveau crédit après la
    signature du mandat, ni dans les douze mois qui précèdent la prise d'effet du contrat ; les dépôts restent libres (Instr. BCC 19, art. 23 ; T366)"""
    chef, agent, conf, caisse = clients["chef"], clients["agent"], clients["conf"], clients["caisse"]
    pid, did, k = demande_verifiee(clients)
    ctx = agent.get("/api/credit/dossiers/contexte", **H).json()
    pr = next(x for x in ctx["provinces"] if x["nom"] == "Kinshasa")["id"]; vi = next(x for x in ctx["villes"] if x["provinceId"] == pr)["id"]
    demande = lambda: agent.post("/api/credit/dossiers", {"produitId": pid, "tiersId": k, "duree": 12, "provinceId": pr, "villeId": vi, "montant": 100000000,
                                                          "consentementLe": "2026-11-01", "consentementRef": "CR-2", **infos_credit(chef, k)}, **H)
    marquer = lambda d: conf.post(f"/api/conformite/commissaires/{k}", d, **H)
    message = "Commissaire aux comptes de l'institution (ou son employeur, un associé, un membre de l'équipe de mission) : aucun nouveau crédit ni renouvellement " \
              "à partir de la signature du mandat ou de douze mois avant la prise d'effet du contrat (Instr. BCC 19, art. 23)."
    assert agent.post(f"/api/conformite/commissaires/{k}", {"effet": "2027-10-05"}, **H).status_code == 403     # droit SC01 (conformité)
    assert "Prise d'effet" in marquer({"signature": "2026-11-01"}).json()["message"]
    r = marquer({"effet": "2027-10-05"})                                # dans 11 mois : déjà dans les douze mois
    assert r.status_code == 200, r.content
    assert [(x["lien"], x["signature"], x["effet"]) for x in r.json() if x["tiersId"] == k] == [("commissaire", "", "2027-10-05")]
    assert demande().json()["message"] == message
    assert chef.post(f"/api/credit/dossiers/{did}/approbation", {"montantApprouve": 100000000, **DECISION}, **H).json()["message"] == message   # marqué après la demande
    assert marquer({"effet": "2027-12-05"}).status_code == 200          # dans 13 mois, sans signature : permis
    assert demande().status_code == 200
    assert marquer({"effet": "2027-12-05", "signature": "2026-11-05"}).status_code == 200   # mandat signé : plus de crédit
    assert demande().json()["message"] == message
    ce = next(x for x in agent.get(f"/api/credit/engagements/beneficiaire/{k}", **H).json()["comptes"] if x["devise"] == "CDF")
    e = agent.post("/api/credit/engagements", {"tiersId": k, "reference": "ES-CAC", "type": "caution", "description": "Caution", "montant": 1000000, "duree": 6,
                                               "pourcentage": "0", "forfait": 0, "garantie": 0, "compteEpargneId": ce["id"], "compteGarantiId": ce["id"],
                                               "consultationCrLe": "2026-11-04", "consultationCrRef": "CR-9", "consentementLe": "2026-11-03", "consentementRef": "CS-9"}, **H)
    assert e.json()["message"] == message                               # l'engagement par signature est un crédit (loi 22/069, définitions, 17°)
    d = caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H)
    assert d.status_code == 200, d.content                              # les dépôts restent permis
    assert [x for x in marquer({"effet": ""}).json() if x["lien"] == "commissaire"] == []    # retrait du marquage
    assert chef.post(f"/api/credit/dossiers/{did}/approbation", {"montantApprouve": 100000000, **DECISION}, **H).status_code == 200


def credit_vise(clients, produit=None, infos=None) -> int:
    """Crédit de Kalala vérifié, décidé (plan 6.1) et visé par le service financier : prêt au déblocage"""
    chef, compta = clients["chef"], clients["compta"]
    cid = credit_mis_en_place(clients, produit, infos)
    # le service financier : le chef comptable ; ni le chef, qui a décidé, ni le comptable, qui débloque, ne vise (Instr. BCC 008, art. 66 ; registre T271)
    assert clients["cc"].post(f"/api/credit/visas/{cid}/service_financier", {"avis": "accepte"}, **H).json()["statut"] == "vise"
    from noyau.bd import executer                                        # contrat remis quatre jours avant au moins (Instr. BCC 40, art. 14 ; q20)
    executer("update credit set contrat_remis_le = date '2026-01-01' where id = %s", (cid,))
    return cid


def test_deblocage_caisse(clients, journee):
    """S75 (p. 86 et 87) : Encaisser frais puis Débloquer ; frais et épargne obligatoire retenus sur le prêt (CR-6) ; épargne obligatoire bloquée
    en garantie (Instr. BCC 38, art. 9) ; échéances recalées sur la journée ; octroi à déclarer à la Centrale des risques (CR-10) ; contrat (CR-12)"""
    chef, caisse, agent = clients["chef"], clients["caisse"], clients["agent"]
    _, s = journee
    assert caisse.get("/api/credit/deblocage", **H).json() == []
    cid = credit_vise(clients)
    assert [x["id"] for x in caisse.get("/api/credit/deblocage", **H).json()] == [cid]
    d = caisse.get(f"/api/credit/deblocage/{cid}", **H).json()
    assert (d["fraisEncaisses"], d["retenues"]["net"], d["retenues"]["epargneObligatoire"]) == (False, 99000000, 10000000)
    assert d["echeancierDeblocage"][0]["date"] > "2026-11-05"
    def refus(c, route, corps=None):
        r = c.post(route, corps or {}, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert "billetage" in refus(caisse, f"/api/guichet/deblocage/{cid}", {"cle": cle(), "coupures": {}})   # plus d'étape « Encaisser frais » au guichet (plan 4.7)
    assert "Droit manquant" in refus(agent, f"/api/credit/deblocage/{cid}/frais")
    # Mise à l'index après le visa : ni frais ni déblocage (Instr. BCC 13, art. 7 a ; registre CR-9)
    k318 = T("0412-000318")
    assert agent.post("/api/credit/liste-rouge/ajout", {"tiersId": k318, "motif": "Mise à l'index", "referenceBcc": "BCC/MI/2026/11", "requerant": "Banque X"}, **H).status_code == 200
    assert "liste rouge" in refus(caisse, f"/api/credit/deblocage/{cid}/frais")
    assert "liste rouge" in refus(caisse, f"/api/guichet/deblocage/{cid}", {"cle": cle(), "coupures": {"500": 1}})
    assert agent.post("/api/credit/liste-rouge/retrait", {"tiersId": k318, "motif": "Levée", "leveeReference": "BCC/LV/2026/01", "leveeLe": "2026-11-05"}, **H).status_code == 200
    assert caisse.post(f"/api/credit/deblocage/{cid}/frais", **H).json()["fraisEncaisses"] is True
    stock = caisse.get(f"/api/caisses/{s['id']}/theorique?devise=CDF", **H).json()
    cp, reste = {}, 990000                                              # coupures en unités, montants en centimes
    for v in sorted(stock, key=int, reverse=True):
        n = min(stock[v], reste // int(v))
        if n:
            cp[v], reste = n, reste - n * int(v)
    assert reste == 0, stock
    k = cle()
    o = caisse.post(f"/api/guichet/deblocage/{cid}", {"cle": k, "coupures": cp}, **H)
    assert o.status_code == 200, o.content
    o = o.json()
    assert (o["type"], o["montant"], o["statut"]) == ("deblocage_credit", 99000000, "validee")
    assert caisse.post(f"/api/guichet/deblocage/{cid}", {"cle": k, "coupures": cp}, **H).json()["id"] == o["id"]       # même clé : même opération
    assert "pas prêt au déblocage" in refus(caisse, f"/api/guichet/deblocage/{cid}", {"cle": cle(), "coupures": cp})
    assert ident("select statut from credit where id = %s", (cid,)) == "debloque"
    assert ident("select count(*) from blocage where garantie_de = %s", (cid,)) == 1
    assert [x["type"] for x in clients["chef"].get("/api/conformite/centrale-risques?du=2026-11-01&au=2026-11-05", **H).json()] == ["blocage_garantie", "octroi"]   # CR-10, T274
    assert ident("""select sum(case when l.sens = 'D' then l.montant_devise else -l.montant_devise end) from ligne_ecriture l join compte c on c.id = l.compte_id
                    where l.contrat_ref = %s""", (f"credit:{cid}",)) == 100000000
    assert balance_equilibree(caisse)
    c = chef.get(f"/api/credit/credits/{cid}/contrat", **H).json()
    assert c["credit"]["numero"] == "0412/L001/00001" and c["retenues"]["net"] == 99000000
    assert c["penaliteAnticipation"] == 0       # case « Percevoir int. par anticipation » à NON : le contrat dit ce que le calcul applique (T380)


def test_frais_credit_figes(clients, journee):
    """V019-1 : les frais retenus au déblocage sont ceux du produit le jour de la mise en place, qui ont servi au TEG ; une modification
    du produit ensuite ne les change pas (Instr. BCC 38, art. 3, al. 2 ; registre T351)"""
    chef, caisse, agent = clients["chef"], clients["caisse"], clients["agent"]
    cid = credit_vise(clients)
    pid = ident("select produit_id from credit where id = %s", (cid,))
    trois = {**PRODUIT, "frais": [{"typeFrais": "Frais de dossier", "nature": "Taux", "valeur": 3, "compte": "71520000"}]}
    assert chef.post(f"/api/produits-credit/{pid}", trois, **H).status_code == 200
    assert agent.post("/api/credit/simulation", {"produitId": pid, "montant": 100000000, "duree": 12}, **H).json()["frais"] == 3000000   # nouveau tarif
    d = caisse.get(f"/api/credit/deblocage/{cid}", **H).json()
    assert d["retenues"]["frais"] == [{"libelle": "Frais de dossier", "compte": "71520000", "montant": 1000000}]                   # pas 3 000 000
    assert d["retenues"]["net"] == 99000000
    assert chef.get(f"/api/credit/credits/{cid}/contrat", **H).json()["retenues"]["total"] == 1000000


def test_frais_garanties_hors_teg(clients, journee):
    """V019-3 : les frais d'hypothèque et d'inscription des gages, frais de constitution des garanties (Instr. BCC 40, art. 9), sont retenus
    sur le prêt ; perçus pour un tiers (compte de tiers, PCCI classe 4), ils restent hors du TEG ; gardés par l'institution (compte 7152), ils y
    entrent (Instr. BCC 38, art. 10 ; registre T352)"""
    chef, agent = clients["chef"], clients["agent"]
    ligne = lambda t, v, c="71520000": {"typeFrais": t, "nature": "Taux", "valeur": v, "compte": c}
    cid = credit_vise(clients, {**PRODUIT, "frais": [ligne("Frais de dossier", 2), ligne("Frais d'hypothèque", 1, "46100000")]})
    hyp = ident("select produit_id from credit where id = %s", (cid,))
    def produit(numero, frais):
        l = chef.post("/api/produits-credit", {**PRODUIT, "numero": numero, "nom": numero, "frais": frais}, **H).json()["produits"]
        return next(x["id"] for x in l if x["nom"] == numero)
    sim = lambda pid: agent.post("/api/credit/simulation", {"produitId": pid, "montant": 100000000, "duree": 12}, **H).json()
    a, b, c = sim(hyp), sim(produit("L002", [ligne("Frais de dossier", 2)])), sim(produit("L003", [ligne("Frais de dossier", 3)]))
    assert (a["tegR"], a["tegA"]) == (b["tegR"], b["tegA"]) and (a["frais"], a["fraisHorsTeg"], b["fraisHorsTeg"]) == (3000000, 1000000, 0)
    assert c["tegR"] > a["tegR"]                                          # les frais de dossier, eux, entrent dans le TEG
    d = sim(produit("L004", [ligne("Frais de dossier", 2), ligne("Frais d'hypothèque", 1)]))   # gardés par l'institution (compte 7152)
    assert (d["fraisHorsTeg"], d["tegR"], d["tegA"]) == (0, c["tegR"], c["tegA"])
    k = chef.get(f"/api/credit/credits/{cid}/contrat", **H).json()
    assert (k["retenues"]["total"], k["retenues"]["fraisHorsTeg"], k["credit"]["tegR"]) == (3000000, 1000000, a["tegR"])


def test_fonds_solidarite_membre_depose(clients, journee):
    """V021-6, V021-12 : le fonds de solidarité rendu au membre est une épargne forcée : l'emprunteur le dépose d'abord, il n'est pas déduit du
    prêt et reste bloqué en garantie ; fonds et épargne obligatoire sur le même compte, le disponible exigé est la somme (Instr. BCC 40, art. 10
    et 19 ; Instr. BCC 38, art. 9 ; registre T353)"""
    from noyau.bd import executer
    from noyau.depots_terme import disponible
    caisse, chef = clients["caisse"], clients["chef"]
    k = T("0412-000318")
    cpt = ident("select id from compte_depot where tiers_id = %s and statut = 'ouvert' and devise = 'CDF' order by numero limit 1", (k,))
    num = ident("select numero from compte_depot where id = %s", (cpt,))
    P = {**PRODUIT, "solidariteNature": "Taux", "solidariteValeur": 1, "solidariteDestination": "membre"}
    cid = credit_vise(clients, P, {"compteSolidariteId": cpt})
    r = caisse.get(f"/api/credit/deblocage/{cid}", **H).json()["retenues"]
    assert (r["fondsSolidarite"], r["fondsCommun"], r["compteFonds"], r["total"], r["net"]) == (1000000, False, num, 1000000, 99000000)   # frais seuls
    # disponible de 105 000 CDF : l'épargne (100 000) y tient, pas l'épargne et le fonds (110 000)
    executer("insert into blocage (compte_id, montant, motif, pose_par) values (%s, %s, 'Essai', (select id from utilisateur where login = 'jpmukendi'))",
             (cpt, disponible(cpt, "CDF") - 10500000))
    cp, _ = billets(caisse.get(f"/api/caisses/{journee[1]['id']}/theorique?devise=CDF", **H).json(), 99000000)
    o = caisse.post(f"/api/guichet/deblocage/{cid}", {"cle": cle(), "coupures": cp}, **H)
    assert o.status_code == 422 and o.json()["message"] == (f"Fonds de solidarité : l'emprunteur dépose d'abord 10 000 CDF sur le compte {num}, en plus de "
                                                            "l'épargne obligatoire ; il n'est pas retenu sur le prêt (Instr. BCC 40, art. 10 et 19).")
    executer("update blocage set montant = montant - 500000 where compte_id = %s and motif = 'Essai'", (cpt,))     # 110 000 disponibles
    o = caisse.post(f"/api/guichet/deblocage/{cid}", {"cle": cle(), "coupures": cp}, **H)
    assert o.status_code == 200 and o.json()["montant"] == 99000000, o.content
    assert sorted(lignes_bd("select montant from blocage where garantie_de = %s", (cid,))) == [(1000000,), (10000000,)]
    assert ident("""select count(*) from ligne_ecriture l join credit c on c.ecriture_deblocage_id = l.ecriture_id where c.id = %s and l.contrat_ref = %s""",
                 (cid, f"depot:{cpt}")) == 0                                  # rien n'est versé au compte du membre sur le prêt
    k2 = chef.get(f"/api/credit/credits/{cid}/contrat", **H).json()["retenues"]
    assert (k2["fondsCommun"], k2["compteFonds"], k2["net"]) == (False, num, 99000000)


def par_la_file(clients, r):
    """Plan d'allègement, point 7.2 (registre T138) : la saisie attend dans « Opérations en attente » ; visée par le chef, validée par une troisième
    personne (le droit S114 donné au profil de l'agent de crédit, comme S57 dans test_visa_validation_banque) ; rend ce que l'opération a produit"""
    from noyau.bd import executer
    assert r.status_code == 200, r.content
    o = r.json(); assert (o["differee"], o["statut"]) == (True, "saisie"), o
    executer("insert into profil_droit (profil_id, droit_code) select id, 'S114' from profil where code = 'agent_credit' on conflict do nothing")
    v = clients["chef"].post(f"/api/attente/differees/{o['id']}/visa", {}, **H); assert v.status_code == 200, v.content
    v = clients["agent"].post(f"/api/attente/differees/{o['id']}/validation", {}, **H); assert v.status_code == 200, v.content
    return v.json()["resultat"]


def test_deblocage_banque(clients, journee):
    """S54 (p. 62) : Prélever les frais, puis Débloquer par un chèque du chéquier du compte bancaire (registre S54-2 à S54-5, S60-5)"""
    chef, compta = clients["chef"], clients["compta"]
    ids = banque_usd(chef)
    cid = credit_vise(clients)
    def refus(corps):
        r = compta.post(f"/api/banque/deblocage/{cid}", corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    # Dirigeant ou associé d'une société mise à l'index, reconnu par sa pièce : pas de déblocage (Instr. BCC 13, art. 7 b ; registre S97-4)
    agent, soc = clients["agent"], T("0412-000320")
    piece = ident("select piece_numero from tiers_personne where tiers_id = %s", (T("0412-000318"),))
    assert agent.post("/api/credit/liste-rouge/ajout", {"tiersId": soc, "motif": "Mise à l'index", "referenceBcc": "BCC/MI/2026/12", "requerant": "Banque X",
                                                         "personnesVisees": [{"nom": "Kalala", "piece": piece}]}, **H).status_code == 200
    assert "dirigeant ou associé" in refus({"cheque": "0000001"})
    assert agent.post("/api/credit/liste-rouge/retrait", {"tiersId": soc, "motif": "Levée", "leveeReference": "BCC/LV/2026/01", "leveeLe": "2026-11-05"}, **H).status_code == 200
    assert "Banque et Compte" in refus({"cheque": "0000001"})          # plus d'étape « Prélever les frais » (plan d'allègement, point 6.7)
    assert "devise du crédit" in refus({"compteBancaireId": ids["R-USD-1"], "cheque": "0000001"})
    assert "N° chèque" in refus({"compteBancaireId": ids["R-CDF-1"], "cheque": " "})
    assert "aucun chéquier" in refus({"compteBancaireId": ids["R-CDF-1"], "cheque": "0000001"})
    compta.post("/api/banque/chequiers", {"cle": cle(), "compteBancaireId": ids["R-CDF-1"], "nbFeuillets": 25, "debut": "0000001", "barre": True}, **H)
    r = compta.post(f"/api/banque/deblocage/{cid}", {"compteBancaireId": ids["R-CDF-1"], "cheque": "0000001"}, **H)
    assert ident("select statut from credit where id = %s", (cid,)) != "debloque"            # rien ne se passe avant la validation (point 7.2)
    assert "déjà une opération" in refus({"compteBancaireId": ids["R-CDF-1"], "cheque": "0000001"})
    oid = r.json()["id"]
    v = compta.post(f"/api/attente/differees/{oid}/visa", {}, **H); assert v.status_code == 403   # le comptable saisit, il ne vise pas (registre T271)
    assert par_la_file(clients, r)["statut"] == "debloque"
    assert ident("select (mode_deblocage, cheque_deblocage) from credit where id = %s", (cid,)) == ("banque", "0000001")
    assert balance_equilibree(compta)


def billets(stock: dict, montant: int) -> dict:
    """Coupures (en unités) qui font le montant en centimes, prises dans le stock ; plus la plus petite coupure s'il reste des centimes"""
    cp, reste = {}, montant // 100
    for v in sorted(stock, key=int, reverse=True):
        n = min(stock[v], reste // int(v))
        if n:
            cp[v], reste = n, reste - n * int(v)
    return cp, reste


def credit_debloque(clients, journee, produit=None) -> int:
    """Crédit visé puis débloqué en caisse (S75)"""
    caisse = clients["caisse"]
    cid = credit_vise(clients, produit)
    caisse.post(f"/api/credit/deblocage/{cid}/frais", **H)
    net = caisse.get(f"/api/credit/deblocage/{cid}", **H).json()["retenues"]["net"]
    cp, _ = billets(caisse.get(f"/api/caisses/{journee[1]['id']}/theorique?devise=CDF", **H).json(), net)
    assert caisse.post(f"/api/guichet/deblocage/{cid}", {"cle": cle(), "coupures": cp}, **H).status_code == 200
    return cid


def test_remboursement_caisse(clients, journee):
    """S76 (p. 87 et 88) : retard, pénalité au jour le jour (CR-7), ordre du degré (S22-3, CR-20), répartition modifiée, anticipation avec intérêts
    recalculés (Instr. BCC 38, art. 11 et 14), Tout sur le crédit, appoint au compte (S76-8), crédit soldé et garanties libérées"""
    from django.db import connection
    caisse, chef = clients["caisse"], clients["chef"]
    cid = credit_debloque(clients, journee, {**PRODUIT, "penaliteRetard": 3, "interetAnticipation": True})
    with connection.cursor() as cur:                                     # deux échéances déjà passées : la première en retard de 31 jours
        cur.execute("update echeance set date_due = (date_due - interval '2 months')::date where credit_id = %s", (cid,))
    assert [x["id"] for x in caisse.get(f"/api/credit/remboursement/clients/{T('0412-000318')}", **H).json()] == [cid]
    d = caisse.get(f"/api/credit/remboursement/{cid}", **H).json()
    e1 = d["echeancier"][0]
    assert (d["joursRetard"], d["degre"], e1["date"]) == (31, "Douteux", "2026-10-05")
    assert d["du"]["penalite"] == round(e1["capital"] * 0.03 * 31 / 30)   # T2 : sur le capital échu seulement (Code civil, livre III, art. 52)
    assert d["ordre"][0] == "capital"                                    # Douteux : CIPES (graine, S22-3)
    def refus(corps):
        r = caisse.post(f"/api/guichet/remboursement/{cid}", {"cle": cle(), **corps}, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "Mandataire" in refus({"montant": 5000000, "coupures": {"20000": 2, "10000": 1}})
    base = {"mandataire": "Moi-même", "montant": 5000000, "coupures": {"20000": 2, "10000": 1}}
    assert "billetage" in refus({**base, "coupures": {"20000": 2}})
    assert "dû échu" in refus({**base, "repartition": {"penalite": 5000000}})
    p = caisse.post(f"/api/credit/remboursement/{cid}/repartition", {"montant": 5000000}, **H).json()
    assert (p["capital"], p["interet"], p["capitalAnticipe"]) == (5000000, 0, 0)
    m = {"interet": 2500000, "capital": 2500000}
    o = caisse.post(f"/api/guichet/remboursement/{cid}", {"cle": cle(), **base, "repartition": m}, **H)
    assert o.status_code == 200, o.content
    assert (o.json()["type"], o.json()["montant"]) == ("remboursement_credit", 5000000)
    d = caisse.get(f"/api/credit/remboursement/{cid}", **H).json()
    assert d["capitalRestant"] == 97500000 and d["dernierPaiement"] == "2026-11-05"
    tout = d["toutSurLeCredit"]
    cp, reste = billets({str(v): 10 ** 6 for v in (20000, 10000, 5000, 1000, 500, 200, 100, 50)}, tout)   # le client apporte ses billets
    cp["50"] = cp.get("50", 0) + (1 if tout % 5000 else 0)              # centimes : une coupure de 50 de plus, l'appoint va au compte
    assert "au plus le reste dû" in caisse.post(f"/api/credit/remboursement/{cid}/repartition", {"montant": tout + 1}, **H).json()["message"]
    r = caisse.post(f"/api/guichet/remboursement/{cid}", {"cle": cle(), "mandataire": "Moi-même", "montant": tout, "coupures": cp}, **H)
    assert r.status_code == 200, r.content
    assert ident("select statut from credit where id = %s", (cid,)) == "solde"
    assert ident("select count(*) from blocage where garantie_de = %s and fin is null", (cid,)) == 0
    assert [x["typeLibelle"] for x in chef.get("/api/conformite/centrale-risques?du=2026-01-01&au=2026-12-31", **H).json()].count("Remboursement total") == 1   # CR-10
    s = chef.get(f"/api/credit/credits/{cid}/situation", **H).json()
    assert len(s["reel"]) == 2 and s["reel"][1]["repartition"]["anticipation"] > 0 and s["reel"][-1]["capitalRestant"] == 0
    assert balance_equilibree(caisse)
    assert "pas en cours" in refus(base)
    # plan 6.4 : le chef d'agence ouvre la fiche du crédit depuis le portefeuille, et peut y noter un mémo
    assert chef.post(f"/api/credit/credits/{cid}/memos", {"texte": "Client prévenu par téléphone"}, **H).status_code == 200
    assert "Client prévenu" in [x["texte"] for x in caisse.post(f"/api/credit/credits/{cid}/memos", {"texte": "Client prévenu"}, **H).json()]


def test_penalites_figees(clients, journee):
    """V054-1, V054-4 : les conditions de pénalité du contrat sont figées sur le crédit à sa mise en place ; une modification du produit ensuite ne
    les change pas, elle vaut pour les crédits établis après (Code civil, livre III, art. 33 et 50 ; registre T380)"""
    from django.db import connection
    caisse, chef, agent = clients["caisse"], clients["chef"], clients["agent"]
    ancien = {**PRODUIT, "penaliteRetard": 3, "penaliteAnticipation": 10, "interetAnticipation": True}
    cid = credit_debloque(clients, journee, ancien)
    pid = ident("select produit_id from credit where id = %s", (cid,))
    assert chef.post(f"/api/produits-credit/{pid}", {**PRODUIT, "penaliteRetard": 5, "penaliteAnticipation": 20, "interetAnticipation": False}, **H).status_code == 200
    # un crédit établi après la modification prend les nouvelles conditions
    ctx = agent.get("/api/credit/dossiers/contexte", **H).json()
    pr = next(x for x in ctx["provinces"] if x["nom"] == "Kinshasa")["id"]; vi = next(x for x in ctx["villes"] if x["provinceId"] == pr)["id"]
    t = T("0412-000318"); e = {"nbHommes": 0, "nbFemmes": 1, "montantHommes": 0, "montantFemmes": 100000000, "nbGroupes": 0}
    x = agent.post("/api/credit/dossiers", {"produitId": pid, "tiersId": t, "duree": 12, "provinceId": pr, "villeId": vi, **e, "ressaisie": e, "consentementLe": "2026-11-01",
                                            "consentementRef": "CR-1", **infos_credit(chef, t)}, **H)
    assert x.status_code == 200, x.content
    assert clients["resp"].post(f"/api/credit/dossiers/{x.json()['id']}/controle", VERIF, **H).status_code == 200
    assert chef.post(f"/api/credit/dossiers/{x.json()['id']}/approbation", {"montantApprouve": 100000000, **DECISION}, **H).status_code == 200
    n = ident("select id from credit where demande_id = %s", (x.json()["id"],))
    assert ident("select array[penalite_retard, penalite_anticipation, interet_anticipation::int] from credit where id = %s", (n,)) == [5, 20, 0]
    assert chef.get(f"/api/credit/credits/{n}/contrat", **H).json()["penaliteAnticipation"] == 0    # case NON : 0, comme le calcul
    with connection.cursor() as cur:                                     # première échéance en retard de 31 jours
        cur.execute("update echeance set date_due = (date_due - interval '2 months')::date where credit_id = %s", (cid,))
    d = caisse.get(f"/api/credit/remboursement/{cid}", **H).json()
    assert d["du"]["penalite"] == round(d["echeancier"][0]["capital"] * 0.03 * 31 / 30)          # 3 %, pas 5 %
    nonechu = d["interetRestant"] - d["du"]["interet"]
    r = caisse.post(f"/api/credit/remboursement/{cid}/repartition", {"montant": d["toutSurLeCredit"]}, **H).json()
    assert r["anticipation"] == round(nonechu * 0.10) > 0                                           # 10 % des intérêts restant dus, pas 0
    k = chef.get(f"/api/credit/credits/{cid}/contrat", **H).json()
    assert (k["penaliteRetard"], k["penaliteAnticipation"]) == (3, 10)
    assert agent.get(f"/api/credit/consultation/{cid}", **H).json()["interetAnticipation"] is True
    assert ident("select array[penalite_retard, penalite_anticipation] from credit where id = %s", (cid,)) == [3, 10]


def test_remboursement_banque(clients, journee):
    """S55 (p. 63) : remboursement sur un compte bancaire de l'institution, date de règlement au plus la journée"""
    chef, compta = clients["chef"], clients["compta"]
    ids = banque_usd(chef)
    cid = credit_debloque(clients, journee)
    def refus(corps):
        r = compta.post(f"/api/banque/remboursement/{cid}", corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    b = {"compteBancaireId": ids["R-CDF-1"], "montant": 1000000}
    assert "devise du crédit" in refus({**b, "compteBancaireId": ids["R-USD-1"]})
    assert "pas après" in refus({**b, "dateReglement": "2026-11-06"})
    x = par_la_file(clients, compta.post(f"/api/banque/remboursement/{cid}", b, **H))
    assert (x["mode"], x["repartition"]["capitalAnticipe"]) == ("banque", 1000000)
    assert balance_equilibree(compta)


def test_deblocage_epargne(clients, journee):
    """S105 (p. 124 et 157) : Prélever les frais, puis Débloquer : le net est porté au compte d'épargne du client (registre S105-1 à S105-3)"""
    compta, caisse = clients["compta"], clients["caisse"]
    cid = credit_vise(clients)
    d = compta.get(f"/api/credit/deblocage/{cid}", **H).json()
    tid = ident("select tiers_id from credit where id = %s", (cid,))
    assert [x["etat"] for x in clients["chef"].get(f"/api/tiers/{tid}/credits", **H).json()] == ["Visé, à débloquer"]      # S43, onglet Crédits (registre S43-4)
    solde = lambda: next(x for x in compta.get(f"/api/credit/remboursement/comptes/{tid}", **H).json() if x["numero"] == d["comptePositionnement"])
    k, avant = solde()["id"], solde()["solde"]
    assert caisse.post(f"/api/comptabilite/deblocage/{cid}", {}, **H).status_code == 403
    agent = clients["agent"]                                            # mise à l'index : pas de déblocage (Instr. BCC 13, art. 7 a ; registre CR-9)
    assert agent.post("/api/credit/liste-rouge/ajout", {"tiersId": tid, "motif": "Mise à l'index", "referenceBcc": "BCC/MI/2026/13", "requerantInstitution": True}, **H).status_code == 200
    r = compta.post(f"/api/comptabilite/deblocage/{cid}", {}, **H)
    assert r.status_code == 422 and "liste rouge" in r.json()["message"], r.content
    assert agent.post("/api/credit/liste-rouge/retrait", {"tiersId": tid, "motif": "Levée", "leveeReference": "BCC/LV/2026/01", "leveeLe": "2026-11-05"}, **H).status_code == 200
    x = par_la_file(clients, compta.post(f"/api/comptabilite/deblocage/{cid}", {}, **H))        # un seul Débloquer (plan 6.7)
    assert (x["statut"], x["compteCredite"], "OD" in x["piece"]) == ("debloque", d["comptePositionnement"], True)
    assert ident("select mode_deblocage from credit where id = %s", (cid,)) == "epargne"
    apres = solde()["solde"]
    assert apres - avant == d["retenues"]["net"]        # l'épargne obligatoire n'est pas versée par le prêt (Instr. BCC 40, art. 10 ; T136)
    assert balance_equilibree(compta)


def test_profil_chef_comptable(clients):
    """Décision du porteur du 25/11/2026 (registre T203) : le profil de départ CHEF COMPTABLE tient la validation de « Opérations en attente » (S114)"""
    assert ident("""select p.nom || ' ' || string_agg(d.droit_code, ',') from profil p join profil_droit d on d.profil_id = p.id
                    where p.code = 'chef_comptable' group by p.nom""") == "CHEF COMPTABLE S114,S57,S90,S91,S92,S93"   # registre T271


def test_profils_coopec(clients):
    """Plan d'allègement, point 8.9 : RAF, responsable des opérations, agent de recouvrement ; aucun ne saisit ce qu'il valide (Instr. BCC 008, art. 66)"""
    from noyau.bd import lignes
    droits = {r["code"]: set(r["d"].split(",")) for r in lignes("""select p.code, string_agg(d.droit_code, ',') as d from profil p
              join profil_droit d on d.profil_id = p.id where p.code in ('raf', 'responsable_operations', 'agent_recouvrement') group by p.code""")}
    assert droits["raf"] == {"S114", "S90", "S93", "S121", "S122", "S123", "S124", "S125", "S126", "S127", "SA02"}
    assert {"S87", "S93", "S101"} <= droits["responsable_operations"] and not {"S86", "S88", "S105", "S106"} & droits["responsable_operations"]
    assert droits["agent_recouvrement"] == {"SL01", "S93", "S95"}
    saisies = {"S52", "S53", "S56", "S107", "S109", "S116", "S117", "SE03", "S74"}
    assert not any(saisies & d for d in droits.values())


def test_profils_instruction_008(clients):
    """Instr. BCC 008, art. 66 : enregistrement, autorisation, vérification et manipulation des valeurs sur des profils distincts ; art. 17, 18 et 22 :
    contrôle permanent, conformité et gestion des risques, sans fonction opérationnelle (demande du porteur du 28/11/2026, registre T271)"""
    from noyau.bd import lignes
    from noyau.droits import LECTURES_AUDIT, ROUTES
    d = {r["code"]: set(r["d"].split(",")) for r in lignes("""select p.code, string_agg(x.droit_code, ',') as d from profil p
              join profil_droit x on x.profil_id = p.id group by p.code""")}
    d["auditeur"] -= LECTURES_AUDIT          # l'audit interne les lit sans les écrire (Instr. BCC 008, art. 56 ; registre T372)
    saisies = {"S37", "S46", "S52", "S53", "S56", "S86", "S105", "S106", "S107", "S109", "S116", "S117"}
    controles = {"S40", "S57", "S87", "S88", "S90", "S113", "S114"}
    valeurs = {"S73", "S74", "S75", "S76", "S77", "S78", "S82"}
    for code, droits in d.items():
        assert not (droits & saisies and droits & controles), code
        assert not (droits & valeurs and droits & controles), code
    assert d["chef_agence"] & {"S113", "S114"} == {"S113"} and d["chef_comptable"] & {"S113", "S114"} == {"S114"}
    assert len(d["agent_credit"] & {"S86", "S87", "S88", "S90"}) == 1 and "SC01" not in d["chef_agence"]
    ecrits = {c for _, e in ROUTES for c in e}
    assert not (d["controle_permanent"] | d["auditeur"]) & ecrits and d["gestion_risques"] & ecrits == {"SC06"} and d["conformite"] & ecrits == {"SC01"}
    lectures = {c for c in d["auditeur"]}                                       # registre T272 : art. 26, 33 et 56, tous les écrans de lecture
    assert {"S143", "SA01", "SA02"} <= LECTURES_AUDIT and all(lectures <= d[k] for k in ("controle_permanent", "conformite", "gestion_risques"))
    connecter(clients["chef"], "gmbuyi")
    pid = lambda code: ident("select id from profil where code = %s", (code,))
    for code in ("conformite", "controle_permanent", "gestion_risques", "auditeur"):
        r = clients["chef"].post(f"/api/droits/{pid(code)}", {"droits": sorted(d[code] | {"S31"} | (LECTURES_AUDIT if code == "auditeur" else set()))}, **H)
        assert r.status_code == 422 and "art. 17 et 18" in r.json()["message"], code
    # Art. 16 : sans responsable attitré, la gestion des risques assume la sécurité informatique ; un profil d'opération, jamais
    r = clients["chef"].post(f"/api/droits/{pid('gestion_risques')}", {"droits": sorted(d["gestion_risques"] | {"S03", "S04", "S05"})}, **H)
    assert r.status_code == 200, r.content
    r = clients["chef"].post(f"/api/droits/{pid('comptable')}", {"droits": sorted(d["comptable"] | {"S05"})}, **H)
    assert r.status_code == 422 and "art. 16" in r.json()["message"]


def test_fonds_propres_sur_la_balance(clients, journee):
    """Instr. BCC 008, art. 12 : les données des ratios prudentiels respectent la piste d'audit. L'arrêté des fonds propres qui sert aux plafonds
    se calcule sur la balance, comme SN01 (Instr. BCC 002, art. 7 à 11) ; un montant envoyé est ignoré (registre T272)"""
    chef, compta = clients["chef"], clients["compta"]
    r = chef.post("/api/credit/fonds-propres", {"dateArrete": "2026-11-05", "montant": 1}, **H).json()
    sn = compta.get("/api/comptabilite/normes-prudentielles?date=2026-11-05", **H).json()["fondsPropres"]["prudentiels"]
    assert r == {"dateArrete": "2026-11-05", "montant": sn} and sn == 2001600000      # réserve légale 20 000 000 CDF et parts sociales 16 000 CDF (graine)
    assert "pas après la journée" in chef.post("/api/credit/fonds-propres", {"dateArrete": "2026-11-06"}, **H).json()["message"]


def test_textes_relus_29_11(clients, journee):
    """Relecture intégrale du 29/11/2026 (registre T273) : Instr. BCC 41, art. 4, 5, 18, 31 et 35"""
    chef = clients["chef"]
    def refus(chemin, corps):
        r = chef.post(chemin, corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    # Art. 35 : transfert (l'adresse change) sur une nouvelle autorisation de la BCC
    l = chef.get("/api/societe", **H).json()
    a = next(x for x in l["agences"] if x["code"] == "0412")
    from noyau.bd import executer, une
    executer("update agence set autorisation_bcc_reference = 'BCC/D.1/0412', autorisation_bcc_le = '2026-01-02' where id = %s", (a["id"],))
    a = next(x for x in chef.get("/api/societe", **H).json()["agences"] if x["code"] == "0412")
    deplace = {**a, "rue": (a["rue"] or "") + " bis"}
    assert "Transfert de l'agence" in refus(f"/api/societe/agences/{a['id']}", deplace)
    assert chef.post(f"/api/societe/agences/{a['id']}", {**deplace, "autorisationReference": "BCC/D.9/0412", "autorisationLe": "2026-11-05"}, **H).status_code == 200
    # Art. 4, 5 et 31 : changement de catégorie, affiliation, dénomination
    s_ = l["institution"]
    assert "Changement de catégorie" in refus("/api/societe", {**s_, "typeBase": "societe_microfinance"})
    assert "Affiliation à une faîtière" in refus("/api/societe", {**s_, "faitiereAffiliation": "COOCEC Kinshasa"})
    assert "Modification des statuts" in refus("/api/societe", {**s_, "denomination": s_["denomination"] + " Plus"})
    ok = chef.post("/api/societe", {**s_, "faitiereAffiliation": "COOCEC Kinshasa", "autorisationModifReference": "BCC/DSIF/2026/101",
                                    "autorisationModifLe": "2026-11-05"}, **H)
    assert ok.status_code == 200 and ok.json()["institution"]["autorisationModifReference"] == "BCC/DSIF/2026/101"
    assert "Changement de catégorie" in refus("/api/societe", {**ok.json()["institution"], "typeBase": "faitiere"})   # une autorisation ne sert qu'une fois
    # Art. 18 : un membre des organes, personne exposée, se signale au contrôle de clôture
    from noyau.fin_periode import controles
    executer("update tiers set apparente = 'administrateur', personne_exposee = true where id = %s", (T("0412-000318"),))
    c = next(x for x in controles(une("select * from utilisateur where login = 'plumbala'"), 2026, 11) if "politiquement exposée" in x["libelle"])
    assert not c["ok"] and "0412-000318" in c["detail"]


def test_differee_refus(clients, journee):
    """Plan d'allègement, point 7.2 : un déblocage saisi hors guichet attend dans la file ; refusé avec motif par une autre personne, il ne se passe pas ;
    le crédit peut être saisi de nouveau"""
    compta, chef = clients["compta"], clients["chef"]
    cid = credit_vise(clients)
    n = lambda: chef.get("/api/attente/nombre", **H).json()["nombre"]
    avant = n()
    o = compta.post(f"/api/comptabilite/deblocage/{cid}", {}, **H).json()
    assert n() == avant + 1 and [x["id"] for x in chef.get("/api/attente/differees?etape=visa", **H).json()] == [o["id"]]
    assert compta.get("/api/attente/differees?etape=validation", **H).json() == []
    r = compta.post("/api/attente/refus", {"source": "differee", "id": o["id"], "motif": "x"}, **H); assert "Droit manquant" in r.json()["message"]
    r = chef.post("/api/attente/refus", {"source": "differee", "id": o["id"], "motif": "Pièces du dossier incomplètes"}, **H); assert r.status_code == 200, r.content
    assert ident("select statut from operation_differee where id = %s", (o["id"],)) == "refusee" and n() == avant
    assert ident("select statut from credit where id = %s", (cid,)) != "debloque"
    assert compta.post(f"/api/comptabilite/deblocage/{cid}", {}, **H).status_code == 200


def test_remboursement_prelevement(clients, journee):
    """S106 (p. 125 et 157) : remboursement prélevé sur le compte du client, dans la devise du crédit et dans la limite du disponible (registre S106-1 à S106-3)"""
    compta, caisse = clients["compta"], clients["caisse"]
    cid = credit_debloque(clients, journee)
    tid = ident("select tiers_id from credit where id = %s", (cid,))
    comptes = compta.get(f"/api/credit/remboursement/comptes/{tid}", **H).json()
    assert caisse.get(f"/api/credit/remboursement/comptes/{tid}", **H).status_code == 403
    k = next(x for x in comptes if x["devise"] == "CDF" and x["disponible"] >= 1000000)
    def refus(corps):
        r = compta.post(f"/api/comptabilite/remboursement/{cid}", corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    b = {"mandataire": "Moi-même", "compteId": k["id"], "montant": 1000000, "ordreClient": "Ordre écrit du 14/11/2026"}
    assert "Compte Client" in refus({**b, "compteId": None})
    assert "Ordre du client" in refus({**b, "ordreClient": " "})   # T1 : Code civil, livre III, art. 185, 2°
    assert "Mandataire" in refus({**b, "mandataire": " "})
    assert "solde disponible" in refus({**b, "montant": k["disponible"] + 100})
    assert "pas après" in refus({**b, "dateReglement": "2026-11-06"})
    usd = next((x for x in comptes if x["devise"] == "USD"), None)
    if usd:
        assert "devise du crédit" in refus({**b, "compteId": usd["id"]})
    x = par_la_file(clients, compta.post(f"/api/comptabilite/remboursement/{cid}", b, **H))
    assert (x["mode"], "OD" in x["piece"], x["montant"], x["ordreClient"]) == ("epargne", True, 1000000, "Ordre écrit du 14/11/2026")
    apres = next(x for x in compta.get(f"/api/credit/remboursement/comptes/{tid}", **H).json() if x["id"] == k["id"])
    assert k["solde"] - apres["solde"] == 1000000
    assert balance_equilibree(compta)


def test_etat_credit(clients, journee):
    """S93 (p. 115 et 116) : situation des crédits sur une période (date d'approbation) ou à une date fixe ; filtres ; capital restant (registre S93-1 à S93-4)"""
    agent, caisse = clients["agent"], clients["caisse"]
    cid = credit_debloque(clients, journee)
    q = lambda **k: agent.get("/api/credit/etat", k, **H)
    r = q(du="2026-11-01", au="2026-11-05")
    assert r.status_code == 200, r.content
    x = r.json()[0]
    assert (x["id"], x["dateApprobation"], x["statut"], x["capitalRestant"], x["joursRetard"], x["degre"]) == (cid, "2026-11-05", "Débloqué", 100000000, 0, "Sains")
    assert q(du="2026-11-06", au="2026-11-30").json() == []
    assert q(mode="date", date="2026-11-05", niveau="comite").json()[0]["id"] == cid
    assert q(du="2026-11-01", au="2026-11-05", operateur=">", montant=100000000).json() == []
    assert "Date début" in q(du="2026-11-06", au="2026-11-05").json()["message"]
    assert caisse.get("/api/credit/etat", {"du": "2026-11-01", "au": "2026-11-05"}, **H).status_code == 403


def test_portefeuille_credit(clients, journee):
    """Plan d'allègement, point 6.4 : le portefeuille (S93) montre la demande puis le crédit selon son état ; l'historique du crédit (registre S93-5 à S93-7)"""
    chef = clients["chef"]
    q = lambda **k: chef.get("/api/credit/portefeuille", {"du": "2026-01-01", "au": "2026-12-31", **k}, **H)
    _, did, _ = demande_verifiee(clients)
    r = q()
    assert r.status_code == 200, r.content
    assert [(x["type"], x["id"], x["etat"], x["statut"]) for x in r.json()] == [("demande", did, "verifie", "Vérifié")]
    assert q(etat="demande").json() == []
    assert chef.post(f"/api/credit/dossiers/{did}/approbation", {"montantApprouve": 100000000, **DECISION}, **H).status_code == 200
    cid = ident("select id from credit where demande_id = %s", (did,))
    assert [(x["type"], x["id"], x["etat"]) for x in q().json()] == [("credit", cid, "decide")]
    assert clients["cc"].post(f"/api/credit/visas/{cid}/service_financier", {"avis": "accepte"}, **H).json()["statut"] == "vise"
    assert [x["etat"] for x in q(etat="vise").json()] == ["vise"] and q(etat="decide").json() == []
    assert "État inconnu" in q(etat="x").json()["message"]
    h = chef.get(f"/api/credit/credits/{cid}/historique", **H).json()
    assert [x["etape"] for x in h] == ["Demande", "Vérification", "Décision", "Visa du service financier"]
    assert clients["caisse"].get("/api/credit/portefeuille", {"du": "2026-01-01", "au": "2026-12-31"}, **H).status_code == 403


def test_garanties(clients, journee):
    """S94 (p. 116 à 118) : caution bloquée sur le compte d'un autre client et suivie en hors bilan (0112/091) ; dépôt de garantie sur le compte du client ;
    libération partielle puis totale ; rapport (registre S94-1 à S94-7, CR-21)"""
    agent = clients["agent"]
    cid = credit_debloque(clients, journee)
    def refus(route, corps):
        r = agent.post(route, corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    mw, k2 = T("0412-000319"), C("0412-000319-02")
    disp = next(x for x in agent.get(f"/api/tiers/{mw}/comptes", **H).json() if x["id"] == k2)["disponible"]
    base = {"type": "caution", "cautionId": mw, "compteId": k2, "montant": 1000000}
    assert "autre client" in refus(f"/api/credit/garanties/{cid}/ajout", {**base, "cautionId": T("0412-000318"), "compteId": C("0412-000318-02")})
    assert "devise du crédit" in refus(f"/api/credit/garanties/{cid}/ajout", {**base, "compteId": C("0412-000319-01")})
    assert "disponible" in refus(f"/api/credit/garanties/{cid}/ajout", {**base, "montant": disp + 1})
    r = agent.post(f"/api/credit/garanties/{cid}/ajout", base, **H)
    assert r.status_code == 200, r.content
    s = r.json()
    assert (s["total"], s["garanties"][0]["reste"], s["piece"] != "") == (1000000, 1000000, True)
    assert next(x for x in agent.get(f"/api/tiers/{mw}/comptes", **H).json() if x["id"] == k2)["disponible"] == disp - 1000000
    assert ident("select sum(case when l.sens = 'C' then l.montant_devise else -l.montant_devise end) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like '0112%%'") == 1000000
    gid = s["garanties"][0]["id"]
    assert "au plus ce qui reste" in refus(f"/api/credit/garanties/liberation/{gid}", {"montant": 1000001})
    s = agent.post(f"/api/credit/garanties/liberation/{gid}", {"montant": 400000}, **H).json()
    assert (s["totalLibere"], s["garanties"][0]["reste"]) == (400000, 600000)
    assert next(x for x in agent.get(f"/api/tiers/{mw}/comptes", **H).json() if x["id"] == k2)["disponible"] == disp - 600000
    agent.post(f"/api/credit/garanties/liberation/{gid}", {"montant": 600000}, **H)
    assert ident("select count(*) from blocage where garantie_de = %s and compte_id = %s and fin is null", (cid, k2)) == 0
    assert ident("select sum(case when l.sens = 'C' then l.montant_devise else -l.montant_devise end) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like '0112%%'") == 0
    d = agent.post(f"/api/credit/garanties/{cid}/ajout", {"type": "depot_garantie", "compteId": C("0412-000318-02"), "montant": 500000}, **H).json()
    assert (d["total"], d["piece"]) == (500000, "")
    # plan 6.12 : un tableau de toutes les garanties ; l'épargne obligatoire bloquée au déblocage s'y lit une fois (registre S94-8)
    e = agent.get(f"/api/credit/garanties/{cid}/ensemble", **H).json()
    assert [(x["libelle"], x["ajoute"], x["reste"]) for x in e["garanties"]] == [("Épargne obligatoire", 10000000, 10000000), ("Caution", 1000000, 0), ("Dépôt complémentaire", 500000, 500000)]
    assert e["total"] == 10500000 and e["proposees"] == {"analyse": "", "garanties": []}   # pas d'analyse à la demande (plan 6.11)
    l = agent.get("/api/credit/garanties-rapport", {"type": "caution", "du": "2026-11-01", "au": "2026-11-05"}, **H).json()
    assert (l[0]["numeroMembre"], l[0]["numeroCredit"], l[0]["ajoute"], l[0]["libere"], l[0]["reste"]) == ("0412-000319", "0412/L001/00001", 1000000, 1000000, 0)
    assert balance_equilibree(agent)
    assert clients["caisse"].post(f"/api/credit/garanties/{cid}/ajout", base, **H).status_code == 403
    # Une sûreté n'est pas une mesure conservatoire (loi 18/019, art. 78) : les blocages en garantie du crédit ne vont pas à la CIP
    garantis = {r[0] for r in lignes_bd("select id from blocage where garantie_de = %s", (cid,))}
    assert garantis and not garantis & {x["objetId"] for x in clients["chef"].get("/api/conformite/cip?du=2000-01-01&au=2099-12-31", **H).json() if x["type"] == "saisie_blocage"}
    r = clients["chef"].post("/api/conformite/cip/declarations", {"evenements": [{"type": "saisie_blocage", "objetId": min(garantis)}], "date": "2026-11-05", "reference": "X"}, **H)
    assert r.status_code == 422 and r.json()["message"] == "Événement inconnu."


def test_nantissement_materiel(clients, journee):
    """A4 et P3 (confrontation du 21/11/2026) : nantissement du matériel professionnel ; mentions de la loi 11/020, art. 50 ; inscription valable cinq ans,
    renouvelée avant leur expiration (art. 51) ; libération"""
    agent = clients["agent"]
    cid = credit_debloque(clients, journee)
    tid = ident("select tiers_id from credit where id = %s", (cid,))
    from noyau.bd import executer
    executer("update tiers_personne set adresse = 'N° 12, avenue Kasa-Vubu, Matete', profession = 'Menuisier' where tiers_id = %s", (tid,))
    def refus(route, corps):
        r = agent.post(route, corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    b = {"acte": "sous_seing_prive", "nonGreve": True, "description": "Raboteuse électrique, n° de série RB-2210", "emplacement": "Atelier, avenue Kasa-Vubu",
         "deplacable": False, "montant": 50000000, "exigibilite": "Échéances mensuelles du contrat de prêt", "registre": "Registre du commerce, Kinshasa",
         "inscriptionNumero": "NM-0042", "inscriptionLe": "2026-11-01"}
    route = f"/api/credit/garanties-materiel/{cid}/ajout"
    assert "non grevé" in refus(route, {**b, "nonGreve": False})
    assert "Acte" in refus(route, {**b, "acte": ""})
    assert "Description" in refus(route, {**b, "description": " "})
    assert "N° d'inscription" in refus(route, {**b, "inscriptionNumero": ""})
    assert "Date d'inscription" in refus(route, {**b, "inscriptionLe": ""})
    assert "créance garantie" in refus(route, {**b, "montant": 0})
    r = agent.post(route, b, **H)
    assert r.status_code == 200, r.content
    s = r.json()
    assert (s["constituant"]["profession"], len(s["nantissements"])) == ("Menuisier", 1)
    n = s["nantissements"][0]
    assert (n["echeance"], n["perimee"], n["libereLe"]) == ("2031-11-01", False, "")
    ren = f"/api/credit/garanties-materiel/renouvellement/{n['id']}"
    assert "après la dernière inscription" in refus(ren, {"inscriptionNumero": "NM-0043", "inscriptionLe": "2026-10-31"})
    assert "N° d'inscription" in refus(ren, {"inscriptionNumero": "", "inscriptionLe": "2026-11-03"})
    r = agent.post(ren, {"inscriptionNumero": "NM-0043", "inscriptionLe": "2026-11-03"}, **H)
    assert r.status_code == 200, r.content
    assert (r.json()["nantissements"][0]["echeance"], len(r.json()["nantissements"][0]["inscriptions"])) == ("2031-11-03", 2)
    contrat = agent.get(f"/api/credit/credits/{cid}/contrat", **H)
    assert contrat.status_code == 200, contrat.content
    assert any(g["type"] == "materiel" and g["description"].startswith("Raboteuse") for g in contrat.json()["garanties"])
    r = agent.post(f"/api/credit/garanties-materiel/liberation/{n['id']}", {}, **H)
    assert r.status_code == 200, r.content
    assert "déjà libéré" in refus(ren, {"inscriptionNumero": "NM-0044", "inscriptionLe": "2026-11-03"})
    assert clients["caisse"].post(route, b, **H).status_code == 403


def test_hypotheque(clients, journee):
    """V046-10 : hypothèque enregistrée sur le crédit qu'elle couvre (PCCI § 10.8), avec son inscription (Instr. BCC 34, tableau, V.7) ; engagement de garantie
    reçu au hors bilan (0112/091) comme la caution ; rapport ; libération (registre T347)"""
    agent = clients["agent"]
    cid = credit_debloque(clients, journee)
    def refus(route, corps):
        r = agent.post(route, corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    route = f"/api/credit/garanties/{cid}/hypotheque"
    b = {"description": "Parcelle, avenue Kasa-Vubu", "montant": 30000000, "inscriptionNumero": "HY-0012", "inscritLe": "2026-11-02"}
    assert "N° d'inscription" in refus(route, {**b, "inscriptionNumero": " "})
    assert "Date d'inscription" in refus(route, {**b, "inscritLe": ""})
    assert "pas après la journée ouverte" in refus(route, {**b, "inscritLe": "2099-01-01"})
    assert "Montant garanti" in refus(route, {**b, "montant": 0})
    assert "Description du bien" in refus(route, {**b, "description": ""})
    hb = """select coalesce(sum(case when l.sens = 'C' then l.montant_devise else -l.montant_devise end), 0) from ligne_ecriture l join compte c on c.id = l.compte_id
            where c.numero like '0112%%'"""
    avant = ident(hb)
    r = agent.post(route, b, **H)
    assert r.status_code == 200, r.content
    s = r.json()
    assert (s["total"], s["piece"] != "", ident(hb) - avant) == (30000000, True, 30000000)
    h = next(x for x in agent.get(f"/api/credit/garanties/{cid}/ensemble", **H).json()["garanties"] if x["nature"] == "hypotheque")
    assert (h["libelle"], h["compte"], h["ajoute"], h["reste"], h["inscriptionNumero"]) == ("Hypothèque", "Parcelle, avenue Kasa-Vubu", 30000000, 30000000, "HY-0012")
    l = agent.get("/api/credit/garanties-rapport", {"type": "hypotheque", "du": "2026-11-01", "au": "2026-11-05"}, **H).json()
    assert [(x["compte"], x["ajoute"]) for x in l] == [("HY-0012", 30000000)]
    r = agent.post(f"/api/credit/garanties/liberation/{h['id']}", {"montant": 30000000}, **H)
    assert r.status_code == 200, r.content
    assert ident(hb) - avant == 0
    assert next(x for x in agent.get(f"/api/credit/garanties/{cid}/ensemble", **H).json()["garanties"] if x["nature"] == "hypotheque")["reste"] == 0
    assert balance_equilibree(agent)
    assert clients["caisse"].post(route, b, **H).status_code == 403


def test_consulter_pret(clients, journee):
    """S95 (p. 118 et 119) : situation du crédit et champs de la capture (registre S95-1 à S95-3)"""
    agent = clients["agent"]
    cid = credit_debloque(clients, journee)
    assert [x["id"] for x in agent.get(f"/api/credit/consultation/clients/{T('0412-000318')}", **H).json()] == [cid]
    d = agent.get(f"/api/credit/consultation/{cid}", **H).json()
    assert (d["rang"], d["terme"], d["tauxAnnuel"], d["periodiciteLibelle"], d["degre"], d["capitalRestant"], d["interetAnticipation"]) == \
        (1, "Court terme", 30.0, "Mensuel", "Sains", 100000000, False)
    assert clients["caisse"].get(f"/api/credit/consultation/{cid}", **H).status_code == 403
    assert agent.post(f"/api/credit/credits/{cid}/memos", {"texte": "Visite du 05/11"}, **H).json()[0]["texte"] == "Visite du 05/11"


def test_affectation(clients, journee):
    """S96 (p. 119) : le crédit passe du portefeuille d'un gestionnaire à un autre ; transfert tracé (registre S96-1 à S96-3)"""
    agent, chef = clients["agent"], clients["chef"]
    cid = credit_debloque(clients, journee)
    g = {x["nom"]: x["id"] for x in agent.get("/api/credit/affectation/contexte", **H).json()["gestionnaires"]}
    bk, jp = g["Bijou Kasongo"], g["J.-P. Mukendi"]
    assert [x["id"] for x in agent.get(f"/api/credit/affectation/{bk}", **H).json()] == [cid]
    def refus(corps):
        r = agent.post("/api/credit/affectation", corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert "différents" in refus({"de": bk, "vers": bk, "credits": [cid]})
    assert "Cocher" in refus({"de": bk, "vers": jp, "credits": []})
    assert "plus dans le portefeuille" in refus({"de": jp, "vers": bk, "credits": [cid]})
    r = agent.post("/api/credit/affectation", {"de": bk, "vers": jp, "credits": [cid]}, **H).json()
    assert (r["de"], [x["id"] for x in r["vers"]]) == ([], [cid])
    assert ident("select count(*) from credit_affectation where credit_id = %s", (cid,)) == 1
    assert clients["caisse"].post("/api/credit/affectation", {"de": jp, "vers": bk, "credits": [cid]}, **H).status_code == 403


def test_liste_rouge(clients, journee):
    """S97 (p. 119 et 120) : Ajouter, Retirer avec motif ; un inscrit n'obtient ni demande, ni approbation, ni mise en place (CR-9 ; Instr. BCC 13, art. 7)"""
    chef, agent = clients["chef"], clients["agent"]
    k = T("0412-000318")
    def refus(c, route, corps):
        r = c.post(route, corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert "Motif" in refus(agent, "/api/credit/liste-rouge/ajout", {"tiersId": k, "motif": " "})
    l = agent.post("/api/credit/liste-rouge/ajout", {"tiersId": k, "motif": "Impayés répétés", "referenceBcc": "BCC/MI/2026/07", "requerantInstitution": True}, **H).json()
    assert (l[0]["membre"], l[0]["motif"], l[0]["referenceBcc"]) == ("0412-000318", "Impayés répétés", "BCC/MI/2026/07")
    assert "déjà" in refus(agent, "/api/credit/liste-rouge/ajout", {"tiersId": k, "motif": "x"})
    pid = chef.post("/api/produits-credit", {**PRODUIT, "numero": "L009"}, **H).json()["produit"]["id"]
    ctx = agent.get("/api/credit/dossiers/contexte", **H).json()
    pr = next(x for x in ctx["provinces"] if x["nom"] == "Kinshasa")["id"]; vi = next(x for x in ctx["villes"] if x["provinceId"] == pr)["id"]
    e = {"nbHommes": 0, "nbFemmes": 1, "montantHommes": 0, "montantFemmes": 100000000, "nbGroupes": 0}
    dem = {"produitId": pid, "tiersId": k, "duree": 12, "provinceId": pr, "villeId": vi, **e, "ressaisie": e, "consentementLe": "2026-11-01", "consentementRef": "CR-1"}
    assert "liste rouge" in refus(agent, "/api/credit/dossiers", dem)
    # Mise à l'index de la BCC : retirée sur la décision de levée de la BCC, référence et date (Instr. BCC 13, art. 11, al. 1 ; registre T284)
    rt = lambda **k2: refus(agent, "/api/credit/liste-rouge/retrait", {"tiersId": k, "motif": "Régularisé", **k2})
    assert "décision de levée de la BCC" in rt()
    assert "décision de levée de la BCC" in rt(leveeReference="BCC/LV/2026/07", leveeLe="2026-11-06")        # après la journée
    assert "décision de levée de la BCC" in rt(leveeReference="BCC/LV/2026/07", leveeLe="2026-11-04")        # avant l'inscription
    assert "décision de levée de la BCC" in rt(leveeReference=" ", leveeLe="2026-11-05")
    assert agent.post("/api/credit/liste-rouge/retrait", {"tiersId": k, "motif": "Régularisé", "leveeReference": "BCC/LV/2026/07", "leveeLe": "2026-11-05"}, **H).json() == []
    assert ident("select (levee_reference, levee_le::text, motif_retrait) from liste_rouge where tiers_id = %s", (k,)) == ("BCC/LV/2026/07", "2026-11-05", "Régularisé")
    assert "pas sur la liste" in refus(agent, "/api/credit/liste-rouge/retrait", {"tiersId": k, "motif": "x"})
    _, did, _ = demande_verifiee(clients)
    agent.post("/api/credit/liste-rouge/ajout", {"tiersId": k, "motif": "Fraude"}, **H)
    assert "liste rouge" in refus(chef, f"/api/credit/dossiers/{did}/approbation", {"montantApprouve": 100000000, **DECISION})   # à la décision (plan 6.1)
    assert agent.post("/api/credit/liste-rouge/retrait", {"tiersId": k, "motif": "Régularisé"}, **H).json() == []        # inscription de l'institution : le motif seul
    assert clients["caisse"].post("/api/credit/liste-rouge/ajout", {"tiersId": k, "motif": "x"}, **H).status_code == 403


def test_liste_rouge_plan(clients, journee):
    """Instr. BCC 13, art. 11, al. 3 (registre T285) : un plan de remboursement conclu entre parties gèle trois mois l'exécution de la mise à l'index de la
    BCC : demande de crédit, engagement et ouverture de compte acceptés pendant le gel, refusés le jour qui suit ; pas de crédit reçu à porter (T283)"""
    from django.db import connection
    from noyau.bd import ErreurMetier, une
    from noyau.liste_rouge import controler, controler_ouverture
    chef, agent, caisse = clients["chef"], clients["agent"], clients["caisse"]
    k, k320 = T("0412-000318"), T("0412-000320")
    def refus(route, corps):
        r = agent.post(route, corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    plan = lambda tid, le: agent.post("/api/credit/liste-rouge/plan", {"tiersId": tid, "planConcluLe": le}, **H)
    assert agent.post("/api/credit/liste-rouge/ajout", {"tiersId": k320, "motif": "Fraude"}, **H).status_code == 200
    assert "seulement pour une mise à l'index de la BCC" in refus("/api/credit/liste-rouge/plan", {"tiersId": k320, "planConcluLe": "2026-11-05"})
    assert agent.post("/api/credit/liste-rouge/ajout", {"tiersId": k, "motif": "Mise à l'index", "referenceBcc": "BCC/MI/2026/30", "requerant": "Banque X"}, **H).status_code == 200
    arreter_fonds_propres("2026-10-31", 100000000000)
    ce = next(x for x in agent.get(f"/api/credit/engagements/beneficiaire/{k}", **H).json()["comptes"] if x["devise"] == "CDF")
    eng = {"tiersId": k, "reference": "ES-030", "type": "caution", "description": "Caution de marché", "montant": 50000000, "duree": 6, "pourcentage": "1,5",
           "forfait": 100000, "garantie": 200000, "compteEpargneId": ce["id"], "compteGarantiId": ce["id"], "consultationCrLe": "2026-11-04", "consultationCrRef": "CR-2026-0130",
           "consentementLe": "2026-11-03", "consentementRef": "CS-2026-0130"}
    assert chef.post("/api/produits-epargne", {"numero": 5, "code": "G", "famille": "BLOQUE", "libelle": "Epargne De Garantie", "devise": "CDF", "soldeMinimum": 0,
                                               "nbMaxComptes": 1, "operer": True, "depotCheque": False, "caution": False, "nantissement": True, "calculerInteret": False,
                                               "soldeNegatif": False, "repartitionGroupe": False, "actif": True}, **H).status_code == 200
    g = next(x for x in agent.get("/api/epargne/comptes/produits").json() if x["code"] == "G")
    assert "liste rouge" in refus("/api/credit/engagements", eng)
    assert "mise à l'index" in refus("/api/epargne/comptes", {"cle": cle(), "tiersId": k, "produitId": g["id"]}).lower()
    assert "Plan ou arrangement conclu le" in refus("/api/credit/liste-rouge/plan", {"tiersId": k, "planConcluLe": "2026-11-06"})     # après la journée
    assert "Plan ou arrangement conclu le" in refus("/api/credit/liste-rouge/plan", {"tiersId": k, "planConcluLe": "2026-11-04"})     # avant l'inscription
    assert "Plan ou arrangement conclu le" in refus("/api/credit/liste-rouge/plan", {"tiersId": k})
    x = next(y for y in plan(k, "2026-11-05").json() if y["tiersId"] == k)
    assert (x["planConcluLe"], x["gelJusquau"]) == ("2026-11-05", "2027-02-04")          # dernier jour gelé : la veille du même jour trois mois plus tard
    r = agent.post("/api/credit/engagements", eng, **H); assert r.status_code == 200, r.content
    r = agent.post("/api/epargne/comptes", {"cle": cle(), "tiersId": k, "produitId": g["id"]}, **H); assert r.status_code == 200, r.content
    pid = chef.post("/api/produits-credit", {**PRODUIT, "numero": "L030"}, **H).json()["produit"]["id"]
    ctx = agent.get("/api/credit/dossiers/contexte", **H).json()
    pr = next(y for y in ctx["provinces"] if y["nom"] == "Kinshasa")["id"]; vi = next(y for y in ctx["villes"] if y["provinceId"] == pr)["id"]
    r = agent.post("/api/credit/dossiers", {"produitId": pid, "tiersId": k, "duree": 12, "provinceId": pr, "villeId": vi, "consentementLe": "2026-11-01",
                                             "consentementRef": "CR-1", "montant": 100000000, **infos_credit(chef, k)}, **H)
    assert r.status_code == 200, r.content
    r = caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H)
    assert r.status_code == 200, r.content
    assert [y for y in chef.get("/api/conformite/centrale-risques?du=2026-11-01&au=2026-11-05", **H).json() if y["type"] == "credit_recu_index"] == []   # gel
    u = une("select * from utilisateur where login = 'bkasongo'")
    with connection.cursor() as cur:
        cur.execute("update journee_comptable set date_comptable = '2027-02-04' where id = %s", (journee[0]["id"],))
    controler(u, k); controler_ouverture(u, k)                           # dernier jour du gel
    with connection.cursor() as cur:
        cur.execute("update journee_comptable set date_comptable = '2027-02-05' where id = %s", (journee[0]["id"],))
    with pytest.raises(ErreurMetier, match="liste rouge"):
        controler(u, k)
    with pytest.raises(ErreurMetier, match="pas d'ouverture de compte"):
        controler_ouverture(u, k)


def test_liste_rouge_plans_successifs(clients, journee):
    """Registre T389 (Instr. BCC 13, art. 11, al. 3) : chaque plan noté gèle trois mois ; un second plan n'efface pas le gel du premier. Le crédit reçu
    pendant le premier gel reste hors des crédits reçus à porter ; celui reçu entre les deux gels y est"""
    from django.db import connection
    chef, agent, caisse = clients["chef"], clients["agent"], clients["caisse"]
    k = T("0412-000318")
    assert agent.post("/api/credit/liste-rouge/ajout", {"tiersId": k, "motif": "Mise à l'index", "referenceBcc": "BCC/MI/2026/40", "requerant": "Banque X"}, **H).status_code == 200
    with connection.cursor() as cur:
        cur.execute("update liste_rouge set ajoute_le = '2026-08-01' where tiers_id = %s", (k,))
    plan = lambda le: agent.post("/api/credit/liste-rouge/plan", {"tiersId": k, "planConcluLe": le}, **H)
    def jour(le):
        with connection.cursor() as cur:
            cur.execute("update journee_comptable set date_comptable = %s where id = %s", (le, journee[0]["id"]))
    def depot():
        r = caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H)
        assert r.status_code == 200, r.content
    assert plan("2026-08-06").status_code == 200                       # premier gel : du 06/08 au 05/11
    depot()                                                              # 05/11 : dernier jour du premier gel
    jour("2026-11-06"); depot()                                          # 06/11 : entre les deux gels
    jour("2026-11-07")
    x = next(y for y in plan("2026-11-07").json() if y["tiersId"] == k)  # second gel : du 07/11 au 06/02
    assert (x["planConcluLe"], x["gelJusquau"]) == ("2026-11-07", "2027-02-06")
    depot()                                                              # 07/11 : second gel
    assert ident("select count(*) from liste_rouge_plan p join liste_rouge l on l.id = p.liste_rouge_id where l.tiers_id = %s", (k,)) == 2
    recus = [x["date"] for x in chef.get("/api/conformite/centrale-risques?du=2026-11-01&au=2026-11-07", **H).json() if x["type"] == "credit_recu_index"]
    assert recus == ["2026-11-06"]


def test_liste_rouge_office(clients, journee):
    """Registre T390 : la BCC met à l'index d'office ou à la demande d'un établissement (Instr. BCC 13, art. 1er, a). D'office : pas de requérant à saisir ;
    un crédit reçu se porte pour en informer la personne (art. 8). Sinon le requérant reste obligatoire"""
    chef, agent, caisse = clients["chef"], clients["agent"], clients["caisse"]
    k318, k319 = T("0412-000318"), T("0412-000319")
    r = agent.post("/api/credit/liste-rouge/ajout", {"tiersId": k319, "motif": "Mise à l'index", "referenceBcc": "BCC/MI/2026/41"}, **H)
    assert r.status_code == 422 and r.json()["message"] == "À remplir : Organisme requérant (Instr. BCC 13, art. 8).", r.content
    l = agent.post("/api/credit/liste-rouge/ajout", {"tiersId": k318, "motif": "Mise à l'index", "referenceBcc": "BCC/MI/2026/42", "bccOffice": True,
                                                     "requerant": "Banque X"}, **H).json()
    x = next(y for y in l if y["tiersId"] == k318)
    assert (x["bccOffice"], x["requerantInstitution"], x["requerant"]) == (True, False, "")
    assert ident("select bcc_office from liste_rouge where tiers_id = %s", (k318,)) is True
    r = caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H)
    assert r.status_code == 200, r.content
    assert [x["reference"] for x in chef.get("/api/conformite/centrale-risques?du=2026-11-01&au=2026-11-05", **H).json()
            if x["type"] == "credit_recu_index"] == ["0412-000318-02"]
    assert agent.post("/api/credit/liste-rouge/ajout", {"tiersId": T("0412-000320"), "motif": "Fraude", "bccOffice": True}, **H).json()[0]["bccOffice"] is False


def test_produit_credit(clients):
    """S23 (p. 37 et 38) : Information de base de la capture ; méthode dégressive (Instr. BCC 38, art. 11) ; garanties, assurance, frais
    (Instr. BCC 38 art. 6, Instr. BCC 40 art. 8) ; pénalité d'anticipation au plus 50 % (Instr. BCC 38, art. 14) ; registre S23-1 à S23-7"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    l = chef.get("/api/produits-credit", **H).json()
    assert l["options"]["modesCalcul"] == ["Dégressif"] and "CNO" in [t["code"] for t in l["options"]["typesProduit"]]
    def refus(corps, pid=None):
        r = chef.post("/api/produits-credit" + (f"/{pid}" if pid else ""), corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert agent.post("/api/produits-credit", PRODUIT, **H).status_code == 403
    assert "Num Produit, Nom du produit" in refus({**PRODUIT, "numero": "", "nom": ""})
    assert "dégressive" in refus({**PRODUIT, "modeCalcul": "Linéaire"})
    assert "au moins un type" in refus({**PRODUIT, "clientPhysique": False})
    assert "Montant : le maximum" in refus({**PRODUIT, "montantMax": 1000})
    assert "différé maximum" in refus({**PRODUIT, "differeMax": 12})
    assert "hors des bornes" in refus({**PRODUIT, "tauxInteret": 5})
    assert "50 %" in refus({**PRODUIT, "penaliteAnticipation": 60})
    assert "choisir Montant ou Taux" in refus({**PRODUIT, "epargneNature": None})
    assert "type d'assurance" in refus({**PRODUIT, "assuranceNature": "Taux", "assuranceValeur": 2})
    assert "n'existe pas" in refus({**PRODUIT, "frais": [{"typeFrais": "Frais de dossier", "nature": "Taux", "valeur": 1, "compte": "99999"}]})
    assert "deux fois" in refus({**PRODUIT, "frais": PRODUIT["frais"] * 2})
    r = chef.post("/api/produits-credit", PRODUIT, **H); assert r.status_code == 200, r.content
    p = r.json()["produit"]
    assert (p["tauxInteret"], p["frais"][0]["compte"], p["assuranceNature"]) == (2.5, "71520000", None)
    assert r.json()["produits"][0]["typeClient"] == "Physique"
    assert "existe déjà" in refus({**PRODUIT, "numero": "l001"})
    m = chef.post(f"/api/produits-credit/{p['id']}", {**PRODUIT, "nom": "Crédit commerce AGR", "clientGroupe": True, "frais": []}, **H).json()["produit"]
    assert (m["nom"], m["clientGroupe"], m["frais"]) == ("Crédit commerce AGR", True, [])


def test_activation_produits_credit(clients):
    """S25 (p. 39) : Activer et Désactiver les produits cochés (registre S25-1)"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    p = chef.post("/api/produits-credit", PRODUIT, **H).json()["produit"]
    assert len(p["tegIndicatif"]) == 2 and p["tegIndicatif"][0] > 30     # TEG indicatif, frais compris (plan 2.16)
    def refus(corps):
        r = chef.post("/api/produits-credit/activation", corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert agent.post("/api/produits-credit/activation", {"ids": [p["id"]], "actif": False}, **H).status_code == 403
    assert "Cocher" in refus({"ids": [], "actif": False})
    assert "introuvable" in refus({"ids": [p["id"], 999999], "actif": False})
    l = chef.post("/api/produits-credit/activation", {"ids": [p["id"]], "actif": False}, **H).json()
    assert l["produits"][0]["actif"] is False
    assert chef.post("/api/produits-credit/activation", {"ids": [p["id"]], "actif": True}, **H).json()["produits"][0]["actif"] is True


def test_modele_credit(clients):
    """S26 (p. 40) : libellé obligatoire ; comptes capital et intérêt pour chaque degré et terme, au plan (T16) ; comptes proposés par le PCCI"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    l = chef.get("/api/modeles-credit", **H).json()
    assert len(l["degres"]) == 7 and len(l["termes"]) == 3 and [m["libelle"] for m in l["modeles"]] == ["Model normal"]
    d = {(c["degre"], c["terme"]): c for c in l["defauts"]}
    assert (d[(1, 1)]["compteCapital"], d[(1, 1)]["compteInteret"], d[(2, 3)]["compteCapital"], d[(6, 2)]["compteInteret"]) == ("329", "7129", "3900", "7174")
    def refus(corps, mid=None):
        r = chef.post("/api/modeles-credit" + (f"/{mid}" if mid else ""), corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert agent.post("/api/modeles-credit", {"libelle": "X", "comptes": l["defauts"]}, **H).status_code == 403
    assert "Libellé" in refus({"libelle": "", "comptes": l["defauts"]})
    assert "à remplir" in refus({"libelle": "Modèle ressources affectées", "comptes": l["defauts"][1:]})
    faux = [{**c, "compteInterne": "99999"} if (c["degre"], c["terme"]) == (3, 1) else c for c in l["defauts"]]
    assert "n'existe pas" in refus({"libelle": "Modèle ressources affectées", "comptes": faux})
    assert "existe déjà" in refus({"libelle": "model NORMAL", "comptes": l["defauts"]})
    m = chef.post("/api/modeles-credit", {"libelle": "Modèle ressources affectées", "comptes": [{**c, "compteInterne": "3800"} if c["degre"] == 2 else c for c in l["defauts"]]}, **H).json()["modele"]
    assert next(c for c in m["comptes"] if (c["degre"], c["terme"]) == (2, 1))["compteInterne"] == "3800"
    p = chef.post("/api/produits-credit", {**PRODUIT, "modeleId": m["id"]}, **H).json()["produit"]
    assert p["modeleId"] == m["id"]
    assert "produit crédit" in chef.post(f"/api/modeles-credit/{m['id']}/suppression", {}, **H).json()["message"]


def test_produit_epargne(clients):
    """S27 (p. 40) : champs et options de la capture ; Devise ; codes et numéros uniques ; produit avec comptes : devise, famille, numéro figés,
    pas de suppression (registre S27-1 à S27-4)"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    l = chef.get("/api/produits-epargne", **H).json()
    assert l["familles"] == ["EPARGNE", "BLOQUE", "TONTINE"] and {p["code"] for p in l["produits"]} == {"EAV-CDF", "EAV-USD"}
    P = {"numero": 5, "code": "G", "famille": "BLOQUE", "libelle": "Epargne De Garantie", "devise": "CDF", "soldeMinimum": 0, "nbMaxComptes": 1,
         "operer": True, "depotCheque": False, "caution": False, "nantissement": True, "calculerInteret": False, "soldeNegatif": False, "repartitionGroupe": False}
    def refus(corps, pid=None, route="/api/produits-epargne"):
        r = chef.post(route + (f"/{pid}" if pid else ""), corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert agent.post("/api/produits-epargne", P, **H).status_code == 403
    assert "Dépôt de chèque" in refus({**P, "depotCheque": None})
    assert "Famille produit inconnue" in refus({**P, "famille": "DAT"})
    assert "de 1 à 99" in refus({**P, "numero": 120})
    assert "Code produit existe" in refus({**P, "code": "eav-cdf"})
    assert "N° Produit existe" in refus({**P, "numero": 2})
    g = next(p for p in chef.post("/api/produits-epargne", P, **H).json()["produits"] if p["code"] == "G")
    assert (g["famille"], g["nantissement"], g["tenueCompte"], g["actif"]) == ("BLOQUE", True, None, False)
    assert chef.post(f"/api/produits-epargne/{g['id']}", {**P, "actif": True, "libelle": "Epargne de garantie"}, **H).status_code == 200
    eav = next(p for p in l["produits"] if p["code"] == "EAV-CDF")
    assert "ne se change plus" in refus({**{k: eav[k] for k in P}, "devise": "USD"}, eav["id"])
    r = chef.post(f"/api/produits-epargne/{eav['id']}/suppression", {}, **H); assert r.status_code == 422 and "décocher Actif" in r.json()["message"]
    assert chef.post(f"/api/produits-epargne/{g['id']}/suppression", {}, **H).status_code == 200


def test_parametrage_epargne(clients):
    """S28 (p. 41) : onglets Epargne, Courant, DAT, Bloqué ; compte lié de dépôts (PCCI 33 à 35) ; types clients de S14g ; compte figé quand
    des comptes sont ouverts ; le compte lié sert aux écritures (registre S28-1 à S28-3)"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    l = chef.get("/api/parametrage-epargne", **H).json()
    assert [(o["onglet"], o["compte"]) for o in l["onglets"]] == [("Epargne", "330"), ("Courant", "331"), ("DAT", "340"), ("Bloqué", "334")]
    assert [x["libelle"] for x in l["typesClient"]] == ["Client"]                         # S14g de la démonstration (registre S37-2)
    tc = l["typesClient"][0]   # le type client n'a qu'une valeur et n'a plus de page (plan d'allègement, point 2.3)
    eav = next(p for p in l["produits"] if p["code"] == "EAV-CDF")
    def refus(corps):
        r = chef.post("/api/parametrage-epargne", corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert agent.post("/api/parametrage-epargne", {"onglet": "Epargne", "produitId": eav["id"]}, **H).status_code == 403
    assert "Produit" in refus({"onglet": "Epargne"})
    assert "comptes 33 à 35" in refus({"onglet": "Epargne", "produitId": eav["id"], "compteLie": "570"})
    assert "ne se change plus" in refus({"onglet": "Courant", "produitId": eav["id"], "compteLie": "331"})
    assert "Type client inconnu" in refus({"onglet": "Epargne", "produitId": eav["id"], "compteLie": "330", "typesClient": [999999]})
    r = chef.post("/api/parametrage-epargne", {"onglet": "Epargne", "produitId": eav["id"], "compteLie": "330", "typesClient": [tc["id"]]}, **H).json()
    p = next(x for x in r["produits"] if x["code"] == "EAV-CDF")
    assert (p["categorie"], p["compteLie"], p["typesClient"]) == ("Epargne", "330", [tc["id"]])


def test_numero_piece(clients, journee):
    """S29 (p. 41) : numéro de pièce = exercice, puis Agence, Journal, compteur (sans règle) ou dans l'ordre des positions ; Institution si cochée ;
    compteur du journal dans l'exercice, sans trou (PCCI § 3.3 et 3.4 ; registre S11-7, S29-1, S29-2)"""
    from noyau.bd import lignes as lire_bd
    chef, caisse = clients["chef"], clients["caisse"]
    l = chef.get("/api/numerotation-pieces", **H).json()
    assert l["regle"] is None and l["exercice"] == 2026 and l["exemple"]["JOURNAL"] == "CA"
    depot = lambda: caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 500000, "coupures": {"5000": 1}, "mandataire": ""}, **H)
    assert depot().status_code == 200
    def refus(corps):
        r = chef.post("/api/numerotation-pieces", corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    i = l["institutions"][0]["id"]
    assert "Institution" in refus({"positions": {}})
    assert "même position" in refus({"institutionId": i, "institution": False, "positions": {"AGENCE": 1, "JOURNAL": 1, "COMPTEUR": 2}})
    assert "Position compteur" in refus({"institutionId": i, "institution": False, "positions": {"AGENCE": 1, "JOURNAL": 2}})
    r = chef.post("/api/numerotation-pieces", {"institutionId": i, "institution": True, "positions": {"INSTITUTION": 1, "AGENCE": 2, "JOURNAL": 4, "COMPTEUR": 3}}, **H)
    assert r.status_code == 200, r.content
    assert depot().status_code == 200
    nums = [x["numero"] for x in lire_bd("select numero from piece order by id")]
    assert nums[-2:] == ["2026-0412-CA-000001", "2026-CTJ-0412-000002-CA"], nums


def test_journaux(clients, journee):
    """S30 (p. 41 et 42) : Type Journal, Libelle, Code obligatoires ; Actif ; Détail journal dans l'exercice en cours ; un journal qui a servi
    garde son code et son type et ne se supprime pas ; un journal inactif ne reçoit plus d'écriture (registre S30-1 à S30-3)"""
    chef, caisse = clients["chef"], clients["caisse"]
    l = chef.get("/api/journaux", **H).json()
    assert l["exercice"] == 2026 and {j["code"] for j in l["journaux"]} == {"CA", "AN", "BQ", "OD"}
    ca = next(j for j in l["journaux"] if j["code"] == "CA")
    assert (ca["typeLibelle"], ca["actif"], ca["detail"]) == ("Journal de Caisse", True, True)
    def refus(corps, jid=None, suffixe=""):
        r = chef.post("/api/journaux" + (f"/{jid}" if jid else "") + suffixe, corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert "Type Journal, Libellé, Code" in refus({})
    assert "existe déjà" in refus({"type": "caisse", "libelle": "Autre", "code": "ca"})
    r = chef.post("/api/journaux", {"type": "operations_diverses", "libelle": "Opérations diverses 2", "code": "O2", "actif": True, "detail": True}, **H)
    assert r.status_code == 200, r.content
    od = next(j for j in r.json()["journaux"] if j["code"] == "O2")
    assert od["detail"] is True and od["typeLibelle"] == "Journal des Opérations diverses"
    assert chef.post(f"/api/journaux/{od['id']}/suppression", {}, **H).status_code == 200
    depot = lambda: caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 500000, "coupures": {"5000": 1}, "mandataire": ""}, **H)
    assert depot().status_code == 200
    assert "ne se changent plus" in refus({"type": "banque", "libelle": "Caisse", "code": "CA", "actif": True, "detail": True}, ca["id"])
    assert "ne se supprime pas" in refus({}, ca["id"], "/suppression")
    assert chef.post(f"/api/journaux/{ca['id']}", {"type": "caisse", "libelle": "Caisse", "code": "CA", "actif": False, "detail": True}, **H).status_code == 200
    r = depot(); assert r.status_code == 422 and "pas actif" in r.json()["message"]


def test_operations_diverses(clients):
    """S31 (p. 42) : Type Opération, Compte, Statut, Libellé obligatoires ; compte du plan, ouvert et saisissable, hors caisse ; modification par la
    grille ; INACTIF au lieu de supprimer (registre S31-1 à S31-3)"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    l = chef.get("/api/operations-diverses", **H).json()
    assert (l["sens"], l["statuts"], l["operations"]) == (["PRODUIT", "CHARGE"], ["ACTIF", "INACTIF"], [])
    def refus(corps, oid=None):
        r = chef.post("/api/operations-diverses" + (f"/{oid}" if oid else ""), corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    O = {"sens": "PRODUIT", "compte": "77900000", "statut": "ACTIF", "libelle": "Vente de livret d'épargne"}
    assert agent.post("/api/operations-diverses", O, **H).status_code == 403
    assert "Type Opération, Compte, Statut, Libellé opération" in refus({})
    assert "classe" in refus({**O, "compte": "6"})
    assert "caisse" in refus({**O, "compte": "57000000"})
    o = chef.post("/api/operations-diverses", O, **H).json()["operations"][0]
    assert "existe déjà" in refus({**O, "libelle": "vente de livret d'épargne"})
    assert chef.post("/api/operations-diverses", {**O, "sens": "CHARGE", "compte": "67100000"}, **H).status_code == 200    # même libellé, autre sens
    m = chef.post(f"/api/operations-diverses/{o['id']}", {**O, "statut": "INACTIF"}, **H).json()["operations"][0]
    assert m["statut"] == "INACTIF"


def test_info_societe(clients):
    """S32 (p. 42) : Info générale (obligatoires, Type base, localisation S20, comptes hors bilan classe 0, logo) ; page Agence (code figé quand des
    clients existent, suppression refusée si l'agence sert) ; registre S32-1 à S32-5"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    l = chef.get("/api/societe", **H).json()
    i = l["institution"]
    assert (i["code"], i["denomination"], i["typeBase"], i["journeeMax"], i["commune"], i["quartier"]) == ("CTJ", "COOPEC Tujenge", "coopec", 1, "Matete", "Kinsaku")
    assert [t["libelle"] for t in l["types"]] == ["COOPEC", "Société de microfinance", "Entreprise de micro-crédit", "Structure faîtière"]
    def refus(corps, route="/api/societe"):
        r = chef.post(route, corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert agent.post("/api/societe", i, **H).status_code == 403
    assert "Code Institution, Dénomination" in refus({**i, "code": "", "denomination": ""})
    assert "inconnu" in refus({**i, "quartier": "Gombe"})
    assert "commune" in refus({**i, "commune": "Lemba"})                     # Kinsaku est un quartier de Matete, pas de Lemba
    assert "classe 0" in refus({**i, "compteHorsBilan1": "570"})
    assert "PNG ou JPEG" in refus({**i, "logo": "data:text/html;base64,AAAA"})
    r = chef.post("/api/societe", {**i, "directeur": "J.-P. Mukendi", "journeeMax": 2, "logo": "data:image/png;base64,iVBORw0KGgo=", "nrc": "KIN/1234", "agrement": "A-77"}, **H)
    assert r.status_code == 200, r.content
    assert (r.json()["institution"]["directeur"], r.json()["institution"]["journeeMax"], r.json()["institution"]["nrc"]) == ("J.-P. Mukendi", 2, "KIN/1234")
    # En-tête des états financiers (PCCI 14.1) : le contexte porte la dénomination, le sigle, le n° d'agrément et le NRC
    ci = chef.get("/api/referentiel", **H).json()["institution"]
    assert (ci["nom"], ci["sigle"], ci["numeroAgrement"], ci["nrc"]) == (i["denomination"], i["code"], "A-77", "KIN/1234")
    ag = l["agences"][0]
    assert "ne change plus" in refus({"code": "0413", "nom": "Matete"}, f"/api/societe/agences/{ag['id']}")
    assert "existe déjà" in refus({"code": "0412", "nom": "Autre"}, "/api/societe/agences")
    # A3 et B19 : autorisation préalable de la BCC (Instr. BCC 41, art. 35) ; une COOPEC reste dans la province de son siège (art. 66) :
    # l'adresse de son agence va jusqu'au quartier (registre T375)
    assert "Autorisation préalable" in refus({"code": "0413", "nom": "Lemba", **ADRESSE_KIN}, "/api/societe/agences")
    matadi = {"province": "Kongo central", "ville": "Matadi", "commune": "Mvuzi", "quartier": "Quartier 1"}
    assert chef.post("/api/adresse/quartiers", {**matadi, "nom": "Quartier 1"}, **H).status_code == 200
    assert "province du siège" in refus({"code": "0413", "nom": "Lemba", "autorisationReference": "BCC/DSIF/2026/41", "autorisationLe": "2026-10-01",
                                         **matadi}, "/api/societe/agences")
    # Fuseau horaire de l'agence (plan d'allègement, point 11.4 ; registre T153) : Kinshasa ou Lubumbashi, le jour s'y calcule
    lemba = {"code": "0413", "nom": "Lemba", "autorisationReference": "BCC/DSIF/2026/41", "autorisationLe": "2026-10-01", **ADRESSE_KIN}
    assert "fuseau horaire" in refus({**lemba, "fuseau": "Europe/Paris"}, "/api/societe/agences")
    n = next(a for a in chef.post("/api/societe/agences", {**lemba, "fuseau": "Africa/Lubumbashi"}, **H).json()["agences"] if a["code"] == "0413")
    assert (n["autorisationReference"], n["fuseau"]) == ("BCC/DSIF/2026/41", "Africa/Lubumbashi")
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from noyau.fuseau import jour_agence
    assert jour_agence({"agence_id": n["id"]}) == datetime.now(ZoneInfo("Africa/Lubumbashi")).date()
    assert chef.get("/api/referentiel", **H).json()["agence"]["fuseau"] == "Africa/Kinshasa"
    assert "des clients" in refus({}, f"/api/societe/agences/{ag['id']}/suppression")
    assert "Fermeture de l'agence" in refus({}, f"/api/societe/agences/{n['id']}/suppression")              # Instr. BCC 41, art. 35 (T273)
    assert chef.post(f"/api/societe/agences/{n['id']}/suppression", {"autorisationReference": "BCC/DSIF/2026/77", "autorisationLe": "2026-11-05"}, **H).status_code == 200


def test_province_coopec(clients):
    """Instr. BCC 41, art. 66 : la zone d'intervention d'une COOPEC est la province de son siège. La province du siège et l'adresse de l'agence,
    jusqu'au quartier, sont donc à remplir pour une COOPEC ou une faîtière ; une société de microfinance n'y est pas tenue (registre T375)"""
    chef = clients["chef"]; connecter(chef, "jpmukendi")
    from noyau.bd import executer
    i = chef.get("/api/societe", **H).json()["institution"]
    assert i["province"] == "Kinshasa"
    def refus(corps, route="/api/societe"):
        r = chef.post(route, corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert refus({**i, "province": ""}) == "À remplir : Province."
    agence = {"code": "0414", "nom": "Limete", "autorisationReference": "BCC/DSIF/2026/42", "autorisationLe": "2026-10-01", "fuseau": "Africa/Kinshasa"}
    assert refus(agence, "/api/societe/agences") == ("Adresse de l'agence : à remplir : province, ville ou territoire, commune, secteur ou chefferie, "
                                                      "quartier ou groupement.")
    assert refus({**agence, "province": "Kinshasa", "ville": "Kinshasa"}, "/api/societe/agences") == \
        "Adresse de l'agence : à remplir : commune, secteur ou chefferie, quartier ou groupement."
    r = chef.post("/api/societe/agences", {**agence, **ADRESSE_KIN}, **H)
    assert r.status_code == 200 and next(a for a in r.json()["agences"] if a["code"] == "0414")["province"] == "Kinshasa", r.content
    executer("update institution set profil = 'societe_microfinance'")
    r = chef.post("/api/societe/agences", {**agence, "code": "0415", "nom": "Ngaba"}, **H)
    assert r.status_code == 200 and next(a for a in r.json()["agences"] if a["code"] == "0415")["province"] == "", r.content


def test_dissolution(clients):
    """Instr. BCC 41, art. 5 et 60 : la dissolution volontaire est soumise à l'autorisation préalable de la BCC ; art. 61, al. 2 : pendant la liquidation,
    l'établissement ne fait état de sa qualité qu'en précisant qu'il est en phase de dissolution. La mention suit l'agrément (registre T376)"""
    chef, compta = clients["chef"], clients["compta"]; connecter(chef, "jpmukendi"); connecter(compta, "plumbala")
    i = chef.get("/api/societe", **H).json()["institution"]
    assert i["enDissolution"] is False and chef.get("/api/impressions/entete", **H).json()["dissolution"] is False
    i = chef.post("/api/societe", {**i, "agrement": "A-77"}, **H).json()["institution"]
    r = chef.post("/api/societe", {**i, "enDissolution": True}, **H)
    assert r.status_code == 422 and r.json()["message"] == \
        "Dissolution volontaire : autorisation préalable de la BCC, référence et date (Instr. BCC 41, art. 4, 5, 31 et 61).", r.content
    assert chef.get("/api/societe", **H).json()["institution"]["enDissolution"] is False
    r = chef.post("/api/societe", {**i, "enDissolution": True, "autorisationModifReference": "BCC/DSIF/2026/93", "autorisationModifLe": "2026-11-05"}, **H)
    assert r.status_code == 200 and r.json()["institution"]["enDissolution"] is True, r.content
    # La mention : en-tête des documents, contexte des écrans (états financiers), balance remise à la faîtière
    assert chef.get("/api/impressions/entete", **H).json()["dissolution"] is True
    assert chef.get("/api/referentiel", **H).json()["institution"]["enDissolution"] is True
    lg = compta.get("/api/comptabilite/consolidation/export", {"au": "2026-11-05"}, **H).json()["contenu"].split("\r\n")
    assert lg[1] == "Institution;CTJ;COOPEC Tujenge;A-77 (en phase de dissolution)"


def test_agents_agence(clients):
    """S33 (p. 43) : une seule liste d'agents, rôles cochés et utilisateur lié (plan d'allègement, point 2.20) ; le prospect (S45) choisit son
    sensibilisateur et son commercial parmi les agents qui ont ce rôle (registre S33-3, S33-4)"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    A = "/api/agents"
    l = chef.get(A, **H).json()
    assert l["agents"] == [] and l["agenceDefaut"] and l["utilisateurs"]
    def refus(corps, suffixe=""):
        r = chef.post(f"{A}{suffixe}", corps, **H); assert r.status_code in (403, 404, 422), r.content; return r.json()["message"]
    P = {"nom": "Kabeya", "prenom": "Sarah", "sexe": "F", "portable": "+243 810 000 111"}
    assert agent.post(A, {**P, "gestionnaire": True}, **H).status_code == 403
    assert "Nom, Prénom, Sexe, Rôles" in refus({})
    assert "Rôles" in refus(P)
    us = l["utilisateurs"][0]["id"]
    g = chef.post(A, {**P, "gestionnaire": True, "agenceId": l["agenceDefaut"], "utilisateurId": us}, **H).json()["agents"][0]
    assert (g["nom"], g["agenceId"], g["gestionnaire"], g["utilisateurId"]) == ("Kabeya", l["agenceDefaut"], True, us)
    assert "déjà lié" in refus({**P, "nom": "Autre", "commercial": True, "utilisateurId": us})
    s = chef.post(A, {**P, "nom": "Mbuyi", "sensibilisateur": True, "commercial": True}, **H).json()["agents"]
    s = next(x for x in s if x["nom"] == "Mbuyi")
    c = next(x for x in chef.post(A, {**P, "nom": "Tshala", "commercial": True}, **H).json()["agents"] if x["nom"] == "Tshala")
    ctx = chef.get("/api/referentiel", **H).json()
    assert [x["nom"] for x in ctx["sensibilisateurs"]] == ["Mbuyi Sarah"] and [x["nom"] for x in ctx["commerciaux"]] == ["Mbuyi Sarah", "Tshala Sarah"]
    pr = {"nom": "Ilunga", "prenom": "Marc", "naissance": "1988-01-01", "lieuNaissance": "Kinshasa", "sexe": "M", "pays": "République démocratique du Congo",
          "ville": "Kinshasa", "quartier": "Kinsaku", "telephone": "+243 810 000 333"}
    assert "Sensibilisateur inconnu" in agent.post("/api/prospects", {**pr, "sensibilisateurId": c["id"]}, **H).json()["message"]
    t = agent.post("/api/prospects", {**pr, "sensibilisateurId": s["id"], "commercialId": c["id"]}, **H).json()
    assert (t["sensibilisateurId"], t["commercialId"]) == (s["id"], c["id"])
    assert "comme commercial" in refus({**P, "nom": "Tshala", "gestionnaire": True}, f"/{c['id']}")
    assert "Des clients" in refus({}, f"/{c['id']}/suppression")
    assert chef.post(f"{A}/{g['id']}/suppression", {}, **H).status_code == 200


def test_jours_travail_feries(clients):
    """S34 (p. 44) : Journées de travail par agence (Dimanche à Samedi) ; Jours fériés variables de l'institution : date, Description, Exercice,
    ajoutés dans la grille puis enregistrés (registre S34-1 et S34-2)"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    l = chef.get("/api/jours", **H).json()
    a = l["agences"][0]
    assert a["jours"] == [True] * 7 and len(l["institutions"]) == 1 and 2026 in l["exercices"] and len(l["feries"]) == 20   # ordonnance 23-042, art. 1
    assert next(f for f in l["feries"] if f["exercice"] == 2026 and f["description"] == "Journée des Martyrs de l'indépendance")["date"] == "2026-01-03"   # art. 2 : dimanche, pris la veille
    S = [False, True, True, True, True, True, True]
    assert agent.post("/api/jours/journees", {"agenceId": a["id"], "jours": S}, **H).status_code == 403
    assert "Agence" in chef.post("/api/jours/journees", {"jours": S}, **H).json()["message"]
    assert chef.post("/api/jours/journees", {"agenceId": a["id"], "jours": S}, **H).json()["agences"][0]["jours"] == S
    i = l["institutions"][0]["id"]
    def refus(corps):
        r = chef.post("/api/jours/feries", corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    F = {"date": "2026-06-30", "description": "Fête de l'indépendance", "exercice": 2026}
    assert "Institution" in refus({"feries": [F]})
    assert "Description" in refus({"institutionId": i, "feries": [{**F, "description": " "}]})
    assert "pas dans l'exercice 2026" in refus({"institutionId": i, "feries": [{**F, "date": "2025-06-30"}]})
    assert "Exercice inconnu" in refus({"institutionId": i, "feries": [{**F, "exercice": 1990}]})
    assert "deux fois" in refus({"institutionId": i, "feries": [F, F]})
    r = chef.post("/api/jours/feries", {"institutionId": i, "feries": [F]}, **H).json()
    assert r["feries"] == [F]
    # Registre S34-4 : pas de journée un jour férié ni un jour non coché
    chef.post("/api/jours/feries", {"institutionId": i, "feries": [{"date": "2026-12-25", "description": "Noël", "exercice": 2026}]}, **H)
    assert "férié : Noël" in chef.post("/api/journees", {"date": "2026-12-25"}, **H).json()["message"]
    assert "dimanche" in chef.post("/api/journees", {"date": "2026-11-08"}, **H).json()["message"]
    assert chef.post("/api/jours/feries", {"institutionId": i, "feries": []}, **H).json()["feries"] == []


def test_devises_monnaies(clients):
    """S35 (p. 45 et 46) : Devise, Code, Unité, Subdivision ; Type de Monnaie ; Valeur fiduciaire, Billet ou pièce, Devise ;
    franc congolais : FC et cent centimes (D.-L. 080/1998, art. 1 et 2) ; registre S35-1 à S35-4"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    l = chef.get("/api/devises", **H).json()
    cdf = next(x for x in l["devises"] if x["code"] == "CDF")
    assert (cdf["unite"], cdf["subdivision"]) == ("FC", 100)
    assert {"devise": "CDF", "valeur": 500, "typeId": next(t["id"] for t in l["types"] if t["libelle"] == "Billet de 500"), "libelle": "Billet de 500"} in l["monnaies"]
    def refus(url, corps):
        r = chef.post(url, corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    E = {"libelle": "Euro", "code": "eur", "unite": "€", "subdivision": 100}
    assert agent.post("/api/devises", E, **H).status_code == 403
    assert "Devise, Code" in refus("/api/devises", {})
    assert "trois lettres" in refus("/api/devises", {**E, "code": "E"})
    assert "divise 100" in refus("/api/devises", {**E, "subdivision": 3})
    assert "D.-L. 080/1998" in refus("/api/devises/CDF", {**cdf, "unite": "F"})
    assert "existe déjà" in refus("/api/devises", {**E, "code": "USD"})
    assert {"code": "EUR", "libelle": "Euro", "unite": "€", "subdivision": 100} in chef.post("/api/devises", E, **H).json()["devises"]
    assert "ne se modifie pas" in refus("/api/devises/EUR", {**E, "code": "EUA"})
    assert "Type de Monnaie" in refus("/api/types-monnaie", {"libelle": " "})
    assert "existe déjà" in refus("/api/types-monnaie", {"libelle": "billet de 500"})
    t = chef.post("/api/types-monnaie", {"libelle": "Pièce de 50 centimes"}, **H).json()["types"][-1]
    assert "Valeur fiduciaire, Billet ou pièce, Devise" in refus("/api/monnaies", {})
    assert "deux décimales" in refus("/api/monnaies", {"valeur": "0.505", "typeId": t["id"], "devise": "CDF"})
    assert "existe déjà" in refus("/api/monnaies", {"valeur": 500, "typeId": t["id"], "devise": "CDF"})
    m = chef.post("/api/monnaies", {"valeur": "0,50", "typeId": t["id"], "devise": "CDF"}, **H).json()["monnaies"]
    assert {"devise": "CDF", "valeur": 0.5, "typeId": t["id"], "libelle": "Pièce de 50 centimes"} in m
    assert chef.post("/api/monnaies/CDF/50", {"valeur": "0.5", "typeId": t["id"], "devise": "EUR"}, **H).status_code == 200


def test_devise_partout(clients):
    """Une devise créée en S35 sert partout (demande du porteur, 13/11/2026) : guichets, billetage, cours du jour (PCCI § 7.1) ; registre S35-6, S08-3, S79-5"""
    chef = clients["chef"]; connecter(chef, "jpmukendi")
    chef.post("/api/devises", {"libelle": "Euro", "code": "EUR", "unite": "€", "subdivision": 100}, **H)
    t = chef.post("/api/types-monnaie", {"libelle": "Billet de 50 euros"}, **H).json()["types"][-1]
    chef.post("/api/monnaies", {"valeur": 50, "typeId": t["id"], "devise": "EUR"}, **H)
    def refus(url, corps):
        r = chef.post(url, corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "Devise, Date, Cours" in refus("/api/cours", {})
    assert "monnaie de tenue" in refus("/api/cours", {"devise": "CDF", "jour": "2026-11-05", "cours": 1})
    l = chef.post("/api/cours", {"devise": "EUR", "jour": "2026-11-05", "cours": "3100,5"}, **H).json()
    assert {"devise": "EUR", "jour": "2026-11-05", "cours": 3100.5} in l["cours"]
    ctx = chef.get("/api/referentiel", **H).json()
    assert ctx["cours"]["EUR"] == 3100.5 and ctx["monnaies"]["EUR"] == [{"valeur": 50.0, "libelle": "Billet de 50 euros"}]
    g = chef.get("/api/guichets", **H).json()
    assert g["devises"] == ["CDF", "EUR", "USD"]
    x = g["guichets"][0]
    corps = {"agenceId": x["agenceId"], "code": x["code"], "designation": x["nom"], "typeGuichet": x["typeGuichet"], "journalId": x["journalId"],
             "plafonds": {"CDF": {"maximum": 0, "retrait": 0}, "USD": {"maximum": 0, "retrait": 0}}, "actif": x["actif"]}
    assert "(EUR)" in refus(f"/api/guichets/{x['id']}", corps)


def test_facture_elements_types(clients):
    """S36 (p. 46) : Elément Facture (Libellé, Compte, Taux, Taux A., Taux N.A., Retenue Taux, Désactiver, Supprimer) ;
    Référence Commande (Code, Type Commande) ; registre S36-1 et S36-2"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    assert chef.get("/api/facture", **H).json() == {"elements": [], "types": []}
    def refus(url, corps):
        r = chef.post(url, corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    E = {"libelle": "TVA", "compte": "43200000", "taux": "16", "tauxA": "", "tauxNA": "", "retenue": False}
    assert agent.post("/api/facture/elements", E, **H).status_code == 403
    assert "Libellé, Compte" in refus("/api/facture/elements", {})
    assert "plan de comptes" in refus("/api/facture/elements", {**E, "compte": "4329999"})
    assert "0 à 100" in refus("/api/facture/elements", {**E, "taux": "120"})
    e = chef.post("/api/facture/elements", E, **H).json()["elements"][0]
    assert (e["libelle"], e["taux"], e["tauxA"], e["retenue"], e["actif"]) == ("TVA", 16.0, 0.0, False, True)
    assert "existe déjà" in refus("/api/facture/elements", {**E, "libelle": "tva"})
    assert chef.post(f"/api/facture/elements/{e['id']}", {**E, "retenue": True}, **H).json()["elements"][0]["retenue"] is True
    assert chef.post(f"/api/facture/elements/{e['id']}/actif", {"actif": False}, **H).json()["elements"][0]["actif"] is False
    assert chef.post(f"/api/facture/elements/{e['id']}/suppression", {}, **H).json()["elements"] == []
    assert "Code, Type Commande" in refus("/api/facture/types", {})
    t = chef.post("/api/facture/types", {"code": "acha_m", "libelle": "Achat de matériel"}, **H).json()["types"][0]
    assert (t["code"], t["libelle"]) == ("ACHA_M", "Achat de matériel")
    assert "existe déjà" in refus("/api/facture/types", {"code": "ACHA_M", "libelle": "Autre"})
    assert chef.post(f"/api/facture/types/{t['id']}/suppression", {}, **H).json()["types"] == []


def test_profils(clients):
    """S03 (p. 15) : Nom Droit* et Description ; grille Libellé profil, Description profil ; Modifier et Supprimer (p. 12) ;
    les quatre profils de départ gardent leur code (registre T07, S03-1, S03-2)"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "gmbuyi"); connecter(agent, "bkasongo")
    l = chef.get("/api/profils", **H).json()["profils"]
    assert [p["nom"] for p in l] == ["ADMINISTRATEUR SÉCURITÉ", "AGENT DE CRÉDIT", "AGENT DE RECOUVREMENT", "AUDITEUR", "CAISSIER", "CHEF COMPTABLE", "CHEF D'AGENCE", "COMPTABLE",
                                       "CONFORMITÉ", "CONTRÔLE PERMANENT", "GESTION DES RISQUES", "RESPONSABLE ADMINISTRATIF ET FINANCIER", "RESPONSABLE DES OPÉRATIONS"]   # registre T203 ; plan 8.9
    def refus(url, corps):
        r = chef.post(url, corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert agent.post("/api/profils", {"nom": "CONTRÔLE INTERNE"}, **H).status_code == 403
    assert "Nom Droit" in refus("/api/profils", {"nom": " "})
    assert "existe déjà" in refus("/api/profils", {"nom": "caissier"})
    assert "existe déjà" in refus("/api/profils", {"nom": "auditeur"})                     # profil de départ en lecture seule (registre T209)
    a = next(p for p in chef.post("/api/profils", {"nom": "CONTRÔLE INTERNE", "description": "PROFIL DU CONTRÔLE INTERNE"}, **H).json()["profils"] if p["nom"] == "CONTRÔLE INTERNE")
    assert a["description"] == "PROFIL DU CONTRÔLE INTERNE"
    caissier = next(p for p in l if p["nom"] == "CAISSIER")
    assert "Des utilisateurs" in refus(f"/api/profils/{caissier['id']}/suppression", {})
    chef.post(f"/api/profils/{caissier['id']}", {"nom": "CAISSIÈRE", "description": ""}, **H)
    assert chef.get("/api/session", **H).status_code == 200
    connecter(clients["caisse"], "engalula")
    assert "caissier" in clients["caisse"].get("/api/session", **H).json()["roles"]          # le code reste, le nom change
    assert all(p["nom"] != "CONTRÔLE INTERNE" for p in chef.post(f"/api/profils/{a['id']}/suppression", {}, **H).json()["profils"])


def test_droits_profils(clients):
    """S04 (p. 15 et 16) : droits restants et octroyés d'un profil, une tâche par écran ; chaque écriture exige le droit de sa tâche ;
    les quatre profils de départ gardent ce qu'ils faisaient (registre T07, S04-1 à S04-3)"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "gmbuyi"); connecter(agent, "bkasongo")
    pr = {p["nom"]: p["id"] for p in chef.get("/api/profils", **H).json()["profils"]}; CHEF = "CHEF D'AGENCE"
    l = chef.get(f"/api/droits?profil={pr[CHEF]}", **H).json()
    assert "S16" in l["octroyes"] and "S04" not in l["octroyes"] and "S102" not in l["octroyes"]
    assert "S04" in chef.get("/api/session", **H).json()["droits"]
    assert "Droit manquant" in agent.post(f"/api/droits/{pr['AUDITEUR' if 'AUDITEUR' in pr else 'CAISSIER']}", {"droits": []}, **H).json()["message"]
    r = chef.post(f"/api/droits/{pr[CHEF]}", {"droits": ["S99X"]}, **H); assert "Droit inconnu" in r.json()["message"]
    r = chef.post(f"/api/droits/{pr[CHEF]}", {"droits": l["octroyes"] + ["S04"]}, **H); assert "Instr. BCC 008, art. 16" in r.json()["message"]   # registre T29
    sans16 = [c for c in l["octroyes"] if c != "S16"]
    assert chef.post(f"/api/droits/{pr[CHEF]}", {"droits": sans16}, **H).json()["octroyes"] == sans16
    jp = Client(); connecter(jp, "jpmukendi")
    r = jp.post("/api/parametrage/frais", {"typeOperation": "DEPOT", "libelle": "X"}, **H)
    assert r.status_code == 403 and "Frais et opérations" in r.json()["message"]
    chef.post(f"/api/droits/{pr[CHEF]}", {"droits": l["octroyes"]}, **H)
    assert jp.post("/api/parametrage/frais", {"typeOperation": "DEPOT", "libelle": "X"}, **H).status_code != 403
    # V038-4 : le profil auditeur tient ses lectures des dossiers et données ; un droit d'opération lui reste refusé (Instr. BCC 008, art. 17, 18 et 56)
    aud = ident("select id from profil where code = 'auditeur'")
    la = chef.get(f"/api/droits?profil={aud}", **H).json()["octroyes"]
    assert {"S86", "S88", "SC01", "SC06", "SN01"} <= set(la)
    assert chef.post(f"/api/droits/{aud}", {"droits": la}, **H).json()["octroyes"] == la
    assert "Un profil de contrôle" in chef.post(f"/api/droits/{aud}", {"droits": la + ["S31"]}, **H).json()["message"]   # opérations diverses : aucune lecture


def test_utilisateurs_creation(clients):
    """S05 (p. 16 et 17) : champs marqués *, mot de passe confirmé et chiffré, nom utilisateur unique ; grille Nom user, Prenoms user,
    Agence, Telephone ; modifier sans retaper le mot de passe (registre S05-1 à S05-3)"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "gmbuyi"); connecter(agent, "bkasongo")
    l = chef.get("/api/gestion-utilisateurs", **H).json()
    ag = l["agences"][0]["id"]
    def refus(url, corps):
        r = chef.post(url, corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    U = {"nom": "Mbala Joseph", "agenceId": ag, "login": "jmbala", "motDePasse": "secret-1", "confirmation": "secret-1", "portable": "+243 810 000 444"}
    assert agent.post("/api/gestion-utilisateurs", U, **H).status_code == 403
    assert "Nom et prénoms, Agence, Identifiant de connexion, Mot de passe, Confirmation, Portable" in refus("/api/gestion-utilisateurs", {})
    assert "différente" in refus("/api/gestion-utilisateurs", {**U, "confirmation": "x"})
    assert "existe déjà" in refus("/api/gestion-utilisateurs", {**U, "login": "JPMUKENDI"})
    x = next(v for v in chef.post("/api/gestion-utilisateurs", U, **H).json()["utilisateurs"] if v["login"] == "jmbala")
    assert (x["nom"], x["agence"], x["portable"]) == ("Mbala Joseph", "Matete", "+243 810 000 444")
    h = ident("select mot_de_passe_hash from utilisateur where login = 'jmbala'")
    assert h != "secret-1" and h.startswith(("pbkdf2", "argon2", "bcrypt", "scrypt"))
    chef.post(f"/api/gestion-utilisateurs/{x['id']}", {**U, "motDePasse": "", "confirmation": "", "portable": "+243 810 000 555"}, **H)
    assert ident("select mot_de_passe_hash from utilisateur where login = 'jmbala'") == h
    # Désactiver l'utilisateur qui quitte l'institution (Instr. BCC 008, art. 16 ; registre S05-4) : motif, pas soi-même ; plus de connexion ; réactiver
    moi = next(v for v in chef.get("/api/gestion-utilisateurs", **H).json()["utilisateurs"] if v["login"] == "gmbuyi")
    assert "Motif" in refus(f"/api/gestion-utilisateurs/{x['id']}/activation", {"actif": False, "motif": " "})
    assert "soi-même" in refus(f"/api/gestion-utilisateurs/{moi['id']}/activation", {"actif": False, "motif": "Essai"})
    d = next(v for v in chef.post(f"/api/gestion-utilisateurs/{x['id']}/activation", {"actif": False, "motif": "Départ de l'institution"}, **H).json()["utilisateurs"]
             if v["login"] == "jmbala")
    assert d["actif"] is False and d["derniereActivation"].startswith("Départ de l'institution (")
    assert Client().post("/api/session", {"login": "jmbala"}, **H).status_code != 200
    assert "introuvable" in refus(f"/api/gestion-utilisateurs/{x['id']}", {**U, "motDePasse": "", "confirmation": ""})
    assert "déjà désactivé" in refus(f"/api/gestion-utilisateurs/{x['id']}/activation", {"actif": False, "motif": "Encore"})
    chef.post(f"/api/gestion-utilisateurs/{x['id']}/activation", {"actif": True, "motif": "Retour"}, **H)
    connecter(Client(), "jmbala")


def test_profils_utilisateurs(clients):
    """S06 (p. 17) : un utilisateur reçoit un profil ; modules liés ; historique ; pas de profil donné à soi-même ; l'utilisateur
    créé en S05 travaille avec les droits de son profil (registre T07, S06-1 à S06-3)"""
    chef, agent = clients["chef"], clients["agent"]; connecter(chef, "gmbuyi"); connecter(agent, "bkasongo")
    ag = chef.get("/api/gestion-utilisateurs", **H).json()["agences"][0]["id"]
    chef.post("/api/gestion-utilisateurs", {"nom": "Mbala Joseph", "agenceId": ag, "login": "jmbala", "motDePasse": "secret-1", "confirmation": "secret-1", "portable": "1"}, **H)
    l = chef.get("/api/profils-utilisateurs", **H).json()
    x = next(v for v in l["utilisateurs"] if v["login"] == "jmbala")
    caissier = next(p for p in l["profils"] if p["nom"] == "CAISSIER")
    assert caissier["modules"] == ["Exofina"]
    def refus(corps, c=chef):
        r = c.post("/api/profils-utilisateurs", corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert "Nom et prénoms, Choix du profil" in refus({})
    assert "Droit manquant" in refus({"utilisateurId": x["id"], "profilId": caissier["id"]}, agent)
    moi = next(v for v in l["utilisateurs"] if v["login"] == "gmbuyi")
    assert "propre profil" in refus({"utilisateurId": moi["id"], "profilId": caissier["id"]})
    r = chef.post("/api/profils-utilisateurs", {"utilisateurId": x["id"], "profilId": caissier["id"]}, **H).json()
    assert r["profilId"] == caissier["id"] and r["historique"][0]["profil"] == "CAISSIER" and r["historique"][0]["attribuePar"] == "Grâce Mbuyi"
    assert "déjà ce profil" in refus({"utilisateurId": x["id"], "profilId": caissier["id"]})
    j = clients["compta"]; connecter(j, "jmbala")
    s = j.get("/api/session", **H).json()
    assert s["roles"] == ["caissier"] and "S74" in s["droits"]


def test_connexions(clients):
    """S07 (p. 18) : Connecté, Machine, Actif ; Déconnecter un utilisateur : sa session tombe ; « Control utilisateur connecté » (S05)
    empêche une seconde connexion (registre S07-1 à S07-3)"""
    chef, caisse = clients["chef"], clients["caisse"]; connecter(chef, "gmbuyi"); connecter(caisse, "engalula")
    l = chef.get("/api/connexions", **H).json()["utilisateurs"]
    e = next(x for x in l if x["login"] == "engalula")
    assert e["connecte"] and e["machine"] == "127.0.0.1" and e["actif"]
    moi = next(x for x in l if x["login"] == "gmbuyi")
    assert "bouton de sortie" in chef.post(f"/api/connexions/{moi['id']}/deconnexion", **H).json()["message"]
    assert "Droit manquant" in caisse.post(f"/api/connexions/{moi['id']}/deconnexion", **H).json()["message"]
    assert not next(x for x in chef.post(f"/api/connexions/{e['id']}/deconnexion", **H).json()["utilisateurs"] if x["login"] == "engalula")["connecte"]
    assert caisse.get("/api/session", **H).json() is None                                  # sa session est tombée
    assert caisse.get("/api/guichets", **H).status_code == 401
    ag = chef.get("/api/gestion-utilisateurs", **H).json()["agences"][0]["id"]
    chef.post("/api/gestion-utilisateurs", {"nom": "Mbala Joseph", "agenceId": ag, "login": "jmbala", "motDePasse": "secret-1", "confirmation": "secret-1", "portable": "1",
                                            "controleConnecte": True}, **H)
    connecter(caisse, "jmbala")
    r = clients["agent"].post("/api/session", {"login": "jmbala"}, **H)
    assert r.status_code == 422 and "Déjà connecté" in r.json()["message"]
    caisse.delete("/api/session", **H)
    connecter(clients["agent"], "jmbala")


def test_connexion_expire(clients):
    """S07 : la connexion tombe d'elle-même après la durée de la session ; « Control utilisateur connecté » ne bloque plus le lendemain (registre S07-4)"""
    chef, caisse = clients["chef"], clients["caisse"]; connecter(chef, "gmbuyi")
    ag = chef.get("/api/gestion-utilisateurs", **H).json()["agences"][0]["id"]
    chef.post("/api/gestion-utilisateurs", {"nom": "Mbala Joseph", "agenceId": ag, "login": "jmbala", "motDePasse": "secret-1", "confirmation": "secret-1", "portable": "1",
                                            "controleConnecte": True}, **H)
    connecter(caisse, "jmbala")
    assert "Déjà connecté" in clients["agent"].post("/api/session", {"login": "jmbala"}, **H).json()["message"]
    from noyau.bd import executer
    executer("update utilisateur set connecte_le = now() - interval '9 hours' where login = 'jmbala'")
    assert not next(x for x in chef.get("/api/connexions", **H).json()["utilisateurs"] if x["login"] == "jmbala")["connecte"]
    assert caisse.get("/api/session", **H).json() is None                                   # l'ancienne session est expirée
    connecter(clients["agent"], "jmbala")                                                     # nouvelle connexion acceptée
    assert next(x for x in chef.get("/api/connexions", **H).json()["utilisateurs"] if x["login"] == "jmbala")["connecte"]


def test_fiche_client_physique(clients, journee):
    """S37 (p. 48 et 49) : mentions de l'Instr. BCC 15, art. 12 et 13 ; listes de paramétrage (S14, S20, S33) ; fiche Bénéficiaire
    (registre S37-1 à S37-3)"""
    agent, chef = clients["agent"], clients["chef"]
    connecter(chef, "jpmukendi")
    chef.post("/api/listes/situation_matrimoniale", {"code": "1", "libelle": "Marié(e)"}, **H)
    chef.post("/api/listes/filiation", {"code": "1", "libelle": "Enfant"}, **H)
    primaire = next(x for x in chef.get("/api/listes/secteur_activite", **H).json()["lignes"] if x["libelle"] == "Primaire")
    chef.post("/api/listes/type_activite", {"code": "A1", "libelle": "Pisciculture", "parentId": primaire["id"]}, **H)
    base = {**FICHE, "nom": "Kalonji", "pieceType": "Passeport", "pieceNumero": "OP77"}
    def refus(corps):
        r = agent.post("/api/tiers", corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "prénom, date de naissance, lieu de naissance, adresse, délivrée le, lieu de délivrance, autorité de délivrance, valide jusqu'au (Instr. BCC 15" in refus(
        {**base, **{k: "" for k in ("prenom", "naissance", "lieuNaissance", "adresse", "pieceDelivreeLe", "pieceLieu", "pieceAutorite", "pieceExpire")}})
    assert "Pièce expirée" in refus({**base, "pieceExpire": "2020-01-01"})
    assert "Situation matrimoniale" in refus({**base, "situationMatrimoniale": "Pacsé"})
    assert "Type d'activité" in refus({**base, "secteurActivite": "Secondaire", "typeActivite": "Pisciculture"})
    assert "Nationalité" in refus({**base, "nationalite": "Atlantide"})
    assert "Pays, ville, commune ou quartier" in refus({**base, "pays": "République démocratique du Congo", "ville": "Kinshasa", "quartier": "Nulle part"})
    assert "Agent de crédit inconnu" in refus({**base, "gestionnaireId": 999999})
    assert "Bénéficiaire 1 : à remplir : nom" in refus({**base, "beneficiaires": [{"nom": ""}]})
    assert "filiation inconnue" in refus({**base, "beneficiaires": [{"nom": "Kalonji", "filiation": "Cousin"}]})
    t = agent.post("/api/tiers", {**base, "situationMatrimoniale": "Marié(e)", "nationalite": "République démocratique du Congo", "pere": "Kalonji Pierre",
                                  "mere": "Mbuyi Anne", "secteurActivite": "Primaire", "typeActivite": "Pisciculture", "habilitationReference": "Autorisation de pêche 12",
                                  "beneficiaires": [{"nom": "Kalonji", "prenom": "Paul", "filiation": "Enfant", "sexe": "M"}]}, **H).json()
    assert "situationMatrimoniale" in t, t
    assert (t["situationMatrimoniale"], t["pere"], t["typeActivite"], t["beneficiaires"][0]["filiation"]) == ("Marié(e)", "Kalonji Pierre", "Pisciculture", "Enfant")


def banque_usd(chef):
    bid = chef.post("/api/banques", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": ""}, **H).json()["banques"][0]["id"]
    j = chef.get("/api/banques").json()["journaux"][0]["id"]
    ids = {}
    for compte, num, dev in (("56010001", "R-USD-1", "USD"), ("56010003", "R-CDF-1", "CDF")):
        l = chef.post("/api/banques/comptes", {"banqueId": bid, "compte": compte, "numeroBancaire": num, "devise": dev, "journalId": j, "contactNom": "Mutombo"}, **H)
        assert l.status_code == 200, l.content
    for c in chef.get("/api/banques").json()["comptes"]:
        ids[c["numeroBancaire"]] = c["id"]
    return ids


def test_visa_validation_banque(clients, journee):
    """S57 (manuel p. 65 à 67) : visa puis validation, par d'autres personnes que celle qui a saisi (registre S57-1)"""
    chef, compta, agent = clients["chef"], clients["compta"], clients["agent"]
    ids = banque_usd(chef)
    o = compta.post("/api/banque/operations", {"cle": cle(), "date": "2026-11-05", "type": "encaissement", "compteBancaireId": ids["R-USD-1"], "compte": "72700000",
                                               "libelle": "Commission", "montant": 50000}, **H).json()
    assert [x["id"] for x in chef.get("/api/banque/visas?etape=visa&liste=enc_dec").json()] == [o["id"]]
    def refus(c, etape, corps=None):
        r = c.post(f"/api/banque/visas/{o['id']}/{etape}", corps or {}, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert "Droit manquant" in refus(compta, "visa")   # le comptable saisit, il ne vise pas (registre T271)
    assert "Droit manquant" in refus(agent, "visa")
    from noyau.bd import executer
    executer("insert into profil_droit (profil_id, droit_code) select id, 'S57' from profil where code = 'agent_credit'")   # le chef d'agence l'a au départ (registre S57-3)
    assert "Rien à valider" in refus(chef, "validation")
    assert chef.post(f"/api/banque/visas/{o['id']}/visa", {}, **H).json()["statut"] == "visee"
    assert "autre personne que celle qui a visé" in refus(chef, "validation")
    assert "précède" in refus(agent, "validation", {"date": "2026-11-04"})
    v = agent.post(f"/api/banque/visas/{o['id']}/validation", {}, **H).json()
    assert (v["statut"], v["piece"]) == ("validee", "")


def test_fonds_a_recevoir_banque(clients, journee):
    """Plan d'allègement, point 7.5 : un virement de banque vers caisse, validé dans la file, attend le billetage du caissier du guichet qui reçoit ;
    D 570 de sa caisse, C 591 (PCCI, compte 59) ; reçu une seule fois"""
    _, s = journee
    chef, compta, agent, caisse = clients["chef"], clients["compta"], clients["agent"], clients["caisse"]
    ids = banque_usd(chef)
    from noyau.bd import executer, une
    executer("insert into profil_droit (profil_id, droit_code) select id, 'S57' from profil where code = 'agent_credit' on conflict do nothing")
    o = compta.post("/api/banque/operations", {"cle": cle(), "date": "2026-11-05", "type": "banque_caisse", "compteBancaireId": ids["R-CDF-1"], "montant": 100000,
                                               "guichetId": G2()}, **H).json()
    assert caisse.get("/api/caisse/fonds-a-recevoir").json() == []            # pas avant la validation
    chef.post(f"/api/banque/visas/{o['id']}/visa", {}, **H); agent.post(f"/api/banque/visas/{o['id']}/validation", {}, **H)
    f = caisse.get("/api/caisse/fonds-a-recevoir").json()
    assert [(x["source"], x["id"], x["montant"], x["devise"]) for x in f] == [("banque", o["id"], 100000, "CDF")]
    n = lambda: caisse.get(f"/api/caisses/{s['id']}/theorique?devise=CDF").json().get("1000", 0)
    avant = n()
    assert chef.post("/api/caisse/fonds-a-recevoir", {"cle": cle(), "source": "banque", "id": o["id"], "coupures": {"1000": 1}}, **H).status_code == 422   # pas sa caisse
    r = caisse.post("/api/caisse/fonds-a-recevoir", {"cle": cle(), "source": "banque", "id": o["id"], "coupures": {"1000": 1}}, **H).json()
    assert (r["type"], r["statut"], n()) == ("transfert_entree", "validee", avant + 1)
    assert ident("""select c.numero || l.sens from ligne_ecriture l join compte c on c.id = l.compte_id where l.ecriture_id = %s and c.numero like '59%%'""",
                 (r["ecritureId"],)) == "59100000C"
    assert une("select recu_operation_id from operation_banque where id = %s", (o["id"],))["recu_operation_id"] == r["id"]
    assert caisse.get("/api/caisse/fonds-a-recevoir").json() == []
    assert caisse.post("/api/caisse/fonds-a-recevoir", {"cle": cle(), "source": "banque", "id": o["id"], "coupures": {"1000": 1}}, **H).status_code == 422


def test_operations_en_attente(clients, journee):
    """Plan d'allègement 7.1 : une file ; le nombre pour le menu ; Refuser avec motif, par une autre personne que celle qui a saisi (Instr. BCC 008, art. 66 ;
    registre T138) ; l'opération refusée quitte la file et ne passe pas au grand livre"""
    chef, compta, caisse = clients["chef"], clients["compta"], clients["caisse"]
    ids = banque_usd(chef)
    nombre = lambda c: c.get("/api/attente/nombre").json()["nombre"]
    avant = nombre(chef)
    o = compta.post("/api/banque/operations", {"cle": cle(), "date": "2026-11-05", "type": "encaissement", "compteBancaireId": ids["R-USD-1"], "compte": "72700000",
                                               "libelle": "Commission", "montant": 50000}, **H).json()
    assert nombre(chef) == avant + 1 and nombre(caisse) == 0
    R = "/api/attente/refus"
    def refus(c, corps):
        r = c.post(R, corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert "motif" in refus(chef, {"source": "banque", "id": o["id"], "motif": " "})
    assert "Droit manquant" in refus(compta, {"source": "banque", "id": o["id"], "motif": "Pièce absente"})
    assert "Droit manquant" in refus(caisse, {"source": "banque", "id": o["id"], "motif": "Pièce absente"})
    assert "inconnue" in refus(chef, {"source": "autre", "id": o["id"], "motif": "x"})
    r = chef.post(R, {"source": "banque", "id": o["id"], "motif": "Pièce justificative absente"}, **H)
    assert r.status_code == 200 and r.json()["statut"] == "refusee", r.content
    assert ident("select statut from operation_banque where id = %s", (o["id"],)) == "refusee"
    assert ident("select motif || ' ' || etape from motif_refus where source = 'banque' and objet_id = %s", (o["id"],)) == "Pièce justificative absente visa"
    assert nombre(chef) == avant and "Rien à refuser" in refus(chef, {"source": "banque", "id": o["id"], "motif": "encore"})
    assert o["id"] not in [x["id"] for x in chef.get("/api/banque/visas?etape=visa&liste=enc_dec").json()]


def test_cheques_clients(clients, journee):
    """S59 (manuel p. 68 et 69) : dépôt, encaissement par une autre personne, retour, historique (registre S59-1 à S59-5)"""
    chef, compta, agent = clients["chef"], clients["compta"], clients["agent"]
    ids = banque_usd(chef)
    base = {"date": "2026-11-05", "compteDepotId": C("0412-000318-01"), "compteBancaireId": ids["R-USD-1"], "numeroCheque": "0001234", "tireur": "Kabeya Jean",
            "banqueTireur": "Equity", "montant": 40000, "deposant": "Kabeya Jean"}
    def refus(corps, c=compta):
        r = c.post("/api/banque/cheques", {"cle": cle(), **base, **corps}, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert "Droit manquant" in refus({}, agent)
    assert "même devise" in refus({"compteBancaireId": ids["R-CDF-1"]})
    assert "déposant" in refus({"deposant": ""})
    x = compta.post("/api/banque/cheques", {"cle": cle(), **base}, **H).json()
    assert x["statut"] == "depose"
    assert "déjà enregistré" in refus({"tireur": "KABEYA J."})                        # même numéro, même banque
    from noyau.bd import executer
    executer("update produit_epargne set depot_cheque = false where id = (select produit_id from compte_depot where id = %s)", (base["compteDepotId"],))
    assert "Dépôt de chèque = Non" in refus({"numeroCheque": "0009999"})                 # registre S74-5
    executer("update produit_epargne set depot_cheque = true where id = (select produit_id from compte_depot where id = %s)", (base["compteDepotId"],))
    y = compta.post("/api/banque/cheques", {"cle": cle(), **base, "numeroCheque": "0001235"}, **H).json()
    def traiter(c, cid, action, corps=None):
        return c.post(f"/api/banque/cheques/{cid}/{action}", corps or {}, **H)
    r = traiter(compta, x["id"], "encaisser", {"dateEncaissement": "2026-11-05"})
    assert r.status_code == 422 and "Quatre yeux" in r.json()["message"]
    assert traiter(chef, x["id"], "encaisser", {"dateEncaissement": "2026-11-05"}).json()["statut"] == "encaisse"   # le chef a S59 au départ
    assert traiter(chef, y["id"], "retourner").json()["statut"] == "retourne"
    assert compta.post("/api/banque/cheques", {"cle": cle(), **base, "numeroCheque": "0001235"}, **H).status_code == 200   # un chèque retourné peut revenir
    assert [c["statut"] for c in chef.get(f"/api/banque/cheques?compteBancaireId={ids['R-USD-1']}").json()] == ["encaisse", "retourne", "depose"]


def test_chequier_institution(clients, journee):
    """S60 (manuel p. 69) : chéquier généré, chèque utilisé une fois dans S52 ; un refus annule toute la requête"""
    chef, compta, agent = clients["chef"], clients["compta"], clients["agent"]
    ids = banque_usd(chef)
    base = {"compteBancaireId": ids["R-USD-1"], "nbFeuillets": 25, "debut": "0001001", "barre": True}
    def refus(route, corps, c=compta):
        r = c.post(route, {"cle": cle(), **corps}, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert "Droit manquant" in refus("/api/banque/chequiers", base, agent)
    assert "Nb.Feuillet" in refus("/api/banque/chequiers", {**base, "nbFeuillets": 30})
    assert "1 à 8 chiffres" in refus("/api/banque/chequiers", {**base, "debut": "123456789"})
    ch = compta.post("/api/banque/chequiers", {"cle": cle(), **base}, **H).json()
    assert (ch["debut"], ch["fin"]) == ("0001001", "0001025")
    assert "existent déjà" in refus("/api/banque/chequiers", {**base, "debut": "0001020"})
    assert "Type de chèque" in refus("/api/banque/chequiers", {**base, "compteBancaireId": ids["R-CDF-1"], "type": "vise"})
    compta.post("/api/banque/chequiers", {"cle": cle(), **base, "compteBancaireId": ids["R-CDF-1"], "type": "certifie"}, **H)
    lu = compta.get("/api/banque/operations").json()
    assert len([q for q in lu["cheques"] if q["compteBancaireId"] == ids["R-USD-1"]]) == 25
    # Registre T139 (Instr. BCC 25, zone 4) : le type est marqué sur chaque chèque généré ; ordinaire par défaut
    assert {q["type"] for q in lu["cheques"] if q["compteBancaireId"] == ids["R-USD-1"]} == {"ordinaire"}
    assert {q["type"] for q in lu["cheques"] if q["compteBancaireId"] == ids["R-CDF-1"]} == {"certifie"}
    dec = {"type": "decaissement", "date": "2026-11-05", "compteBancaireId": ids["R-USD-1"], "compte": "67100000", "libelle": "Frais", "montant": 1000}
    n = ident("select count(*) from operation_banque")
    assert "aucun chéquier" in refus("/api/banque/operations", {**dec, "cheque": "0009999"})
    assert ident("select count(*) from operation_banque") == n          # le refus a tout annulé, même l'opération déjà écrite
    assert compta.post("/api/banque/operations", {"cle": cle(), **dec, "cheque": "0001001"}, **H).json()["cheque"] == "0001001"
    assert "déjà servi" in refus("/api/banque/operations", {**dec, "cheque": "0001001"})


def test_emprunts_bancaires(clients, journee):
    """S61 (manuel p. 70) : mise en place au compte 533 (PCCI, compte 53), remboursement plafonné au capital restant"""
    chef, compta, agent = clients["chef"], clients["compta"], clients["agent"]
    ids = banque_usd(chef)
    base = {"compteBancaireId": ids["R-USD-1"], "reference": "RAW-2026-01", "montant": 1000000, "duree": 24, "dateEmprunt": "2026-11-05", "taux": "12,5",
            "totalInteret": 125000, "totalCommission": 5000, "totalFrais": 0, "commentaire": "", "compteEmprunt": "53300000", "decisionConseil": "CA du 30/10/2026, résolution 3"}
    def refus(route, corps, c=compta):
        r = c.post(route, {"cle": cle(), **corps}, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    assert "Droit manquant" in refus("/api/banque/emprunts", base, agent)
    assert "compte 533" in refus("/api/banque/emprunts", {**base, "compteEmprunt": "16190000"})
    assert "Taux annuel" in refus("/api/banque/emprunts", {**base, "taux": "1e2"})
    assert "Décision du Conseil" in refus("/api/banque/emprunts", {**base, "decisionConseil": " "})                    # B29 : Instr. BCC 007, art. 17
    assert "au moins cinq ans" in refus("/api/banque/emprunts", {**base, "compteEmprunt": "16220000"})                     # B21 : Instr. BCC 002, art. 10
    assert "Autorisation BCC" in refus("/api/banque/emprunts", {**base, "compteEmprunt": "16220000", "duree": 72})
    e = compta.post("/api/banque/emprunts", {"cle": cle(), **base}, **H).json()
    assert (e["numero"], e["devise"], e["taux"], e["compteInteret"], e["capitalRestant"]) == (1, "USD", "12,5", "6020", 1000000)
    assert compta.post("/api/banque/emprunts", {"cle": cle(), **base, "duree": 6}, **H).json()["compteInteret"] == "6021"
    assert compta.get("/api/banque/emprunts?numero=1").json()["reference"] == "RAW-2026-01"
    r = {"date": "2026-11-05", "amortissement": 400000, "interet": 10000, "commission": 0}
    assert "Rien à rembourser" in refus(f"/api/banque/emprunts/{e['id']}/remboursements", {**r, "amortissement": 0, "interet": 0})
    assert compta.post(f"/api/banque/emprunts/{e['id']}/remboursements", {"cle": cle(), **r}, **H).json()["capitalRestant"] == 600000
    assert "capital restant" in refus(f"/api/banque/emprunts/{e['id']}/remboursements", {**r, "amortissement": 600001})
    # Plan d'allègement 7.16 : le remboursement choisit l'emprunt dans la liste des emprunts en cours
    assert [(x["numero"], x["capitalRestant"]) for x in compta.get("/api/banque/emprunts/en-cours").json()] == [(1, 600000), (2, 1000000)]
    compta.post(f"/api/banque/emprunts/{e['id']}/remboursements", {"cle": cle(), **r, "amortissement": 600000, "interet": 0}, **H)
    assert [x["numero"] for x in compta.get("/api/banque/emprunts/en-cours").json()] == [2]


def test_emprunt_subordonne_remboursement_anticipe(clients, journee):
    """Conformité C1 (V031-4) : rembourser du capital d'un emprunt subordonné avant son échéance demande l'accord préalable de la BCC (Instr. BCC 002,
    art. 10, al. 1, 2e et 3e tirets) ; sa référence se garde avec le remboursement. Un intérêt seul n'en demande pas ; un emprunt 533 non plus"""
    from noyau.bd import valeur
    chef, compta = clients["chef"], clients["compta"]
    ids = banque_usd(chef)
    base = {"compteBancaireId": ids["R-USD-1"], "reference": "SUB-2026-01", "montant": 1000000, "duree": 72, "dateEmprunt": "2026-11-05", "taux": "8",
            "totalInteret": 0, "totalCommission": 0, "totalFrais": 0, "commentaire": "", "compteEmprunt": "16220000", "decisionConseil": "CA du 30/10/2026, résolution 4",
            "autorisationBcc": "BCC/DSIF/2026/77"}
    e = compta.post("/api/banque/emprunts", {"cle": cle(), **base}, **H).json()
    route = f"/api/banque/emprunts/{e['id']}/remboursements"
    r = {"date": "2026-11-05", "amortissement": 100000, "interet": 0, "commission": 0}
    x = compta.post(route, {"cle": cle(), **r}, **H)
    assert x.status_code == 422 and "Accord BCC" in x.json()["message"] and "art. 10" in x.json()["message"]
    assert compta.post(route, {"cle": cle(), **r, "amortissement": 0, "interet": 20000}, **H).status_code == 200          # intérêt seul : rien à demander
    assert compta.post(route, {"cle": cle(), **r, "accordBcc": "BCC/DSIF/2026/90"}, **H).json()["capitalRestant"] == 900000
    assert valeur("select accord_bcc from remboursement_emprunt where emprunt_id = %s and amortissement = 100000", (e["id"],)) == "BCC/DSIF/2026/90"
    o = compta.post("/api/banque/emprunts", {"cle": cle(), **base, "compteEmprunt": "53300000", "autorisationBcc": "", "reference": "RAW-2026-09"}, **H).json()
    assert compta.post(f"/api/banque/emprunts/{o['id']}/remboursements", {"cle": cle(), **r}, **H).json()["capitalRestant"] == 900000   # 533 : comme avant


def test_rapport_banque(clients, journee):
    """S62 (manuel p. 71) : journal des opérations de la banque sur la période, hors refusées"""
    chef, compta = clients["chef"], clients["compta"]
    ids = banque_usd(chef)
    b = chef.get("/api/banques").json()["banques"][0]["id"]
    compta.post("/api/banque/operations", {"cle": cle(), "type": "encaissement", "date": "2026-11-05", "compteBancaireId": ids["R-USD-1"], "compte": "72700000",
                                           "libelle": "Commission", "montant": 50000}, **H)
    assert compta.get("/api/banque/rapport/contexte").json()["agences"]
    r = compta.get(f"/api/banque/rapport?du=2026-01-01&au=2026-11-05&banqueId={b}").json()
    assert [(x["operation"], x["numeroComptable"]) for x in r] == [("Encaissement divers", "72700000")]
    assert compta.get(f"/api/banque/rapport?du=2026-11-06&au=2026-11-30&banqueId={b}").json() == []
    assert compta.get(f"/api/banque/rapport?du=2026-11-06&au=2026-11-01&banqueId={b}").status_code == 422


def test_banques_complements(clients, journee):
    """S58 (manuel p. 67) : compte de liaison et compte de pénalité contrôlés sur le plan (T16), adresse du gestionnaire"""
    chef = clients["chef"]
    r = chef.post("/api/banques", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "99999", "adresse": ""}, **H)
    assert r.status_code == 422 and "n'existe pas au plan de comptes" in r.json()["message"]
    bid = chef.post("/api/banques", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": ""}, **H).json()["banques"][0]["id"]
    j = chef.get("/api/banques").json()["journaux"][0]["id"]
    c = {"banqueId": bid, "compte": "56010001", "numeroBancaire": "R-1", "devise": "USD", "journalId": j, "contactNom": "Mutombo"}
    for compte, motif in (("60888", "n'existe pas au plan"), ("7791", "compte de charges du compte 60"), ("670", "compte de charges du compte 60")):
        r = chef.post("/api/banques/comptes", {**c, "comptePenalite": compte}, **H)
        assert r.status_code == 422 and motif in r.json()["message"], (compte, r.content)
    l = chef.post("/api/banques/comptes", {**c, "comptePenalite": "60720000", "contactAdresse": "Boulevard du 30 Juin, Gombe"}, **H).json()
    assert (l["comptes"][0]["comptePenalite"], l["comptes"][0]["contactAdresse"]) == ("60720000", "Boulevard du 30 Juin, Gombe")


def test_nouveau_compte(clients, journee):
    """S63 (manuel p. 72 et 73) : un compte de plus pour un membre, Max compte à créer, N° selon la numérotation, ouverture gratuite"""
    chef, agent, caisse = clients["chef"], clients["agent"], clients["caisse"]
    P = {"numero": 5, "code": "G", "famille": "BLOQUE", "libelle": "Epargne De Garantie", "devise": "CDF", "soldeMinimum": 0, "nbMaxComptes": 1,
         "operer": True, "depotCheque": False, "caution": False, "nantissement": True, "calculerInteret": False, "soldeNegatif": False, "repartitionGroupe": False, "actif": True}
    assert chef.post("/api/produits-epargne", P, **H).status_code == 200
    g = next(x for x in agent.get("/api/epargne/comptes/produits").json() if x["code"] == "G")
    kalala = T("0412-000318")
    assert agent.get(f"/api/epargne/comptes/apercu?tiersId={kalala}&produitId={g['id']}").json()["numero"] == "0412-000318-05"
    # P4 : mise à l'index de la BCC, pas d'ouverture de compte (Instr. BCC 13, art. 7 a)
    from noyau.bd import executer
    agent.post("/api/credit/liste-rouge/ajout", {"tiersId": kalala, "motif": "Impayés", "referenceBcc": "BCC/MI/2026/09", "requerantInstitution": True}, **H)
    r = agent.post("/api/epargne/comptes", {"cle": cle(), "tiersId": kalala, "produitId": g["id"]}, **H)
    assert r.status_code == 422 and "mise à l'index" in r.json()["message"].lower(), r.content
    assert agent.post("/api/credit/liste-rouge/retrait", {"tiersId": kalala, "motif": "Levée BCC", "leveeReference": "BCC/LV/2026/01", "leveeLe": "2026-11-05"}, **H).status_code == 200
    k = cle()
    c = agent.post("/api/epargne/comptes", {"cle": k, "tiersId": kalala, "produitId": g["id"]}, **H).json()
    assert (c["numero"], c["devise"], c["ouvertLe"]) == ("0412-000318-05", "CDF", "2026-11-05")
    assert agent.post("/api/epargne/comptes", {"cle": k, "tiersId": kalala, "produitId": g["id"]}, **H).json()["id"] == c["id"]
    r = agent.post("/api/epargne/comptes", {"cle": cle(), "tiersId": kalala, "produitId": g["id"]}, **H)
    assert r.status_code == 422 and "Max compte à créer" in r.json()["message"]
    assert ident("select count(*) from ligne_ecriture l join compte_depot d on 'depot:' || d.id = l.contrat_ref where d.id = %s", (c["id"],)) == 0   # gratuite, sans écriture
    assert caisse.post("/api/epargne/comptes", {"cle": cle(), "tiersId": kalala, "produitId": g["id"]}, **H).status_code == 403


def test_releve_situation(clients, journee):
    """S64 (manuel p. 73 et 74) : relevé (report, mouvements, totaux, solde comptable) et situation du client"""
    agent, caisse = clients["agent"], clients["caisse"]
    cid = C("0412-000318-02")
    r = agent.get(f"/api/epargne/releve?compteId={cid}&du=2020-01-01&au=2026-11-05").json()
    assert r["report"] == 0 and r["lignes"]
    assert r["report"] + r["totalCredit"] - r["totalDebit"] == r["soldeFin"] == r["soldeComptable"]
    assert r["client"]["numero"] == "0412-000318" and r["entete"]["nom"]
    tard = agent.get(f"/api/epargne/releve?compteId={cid}&du=2026-11-06&au=2026-11-30").json()
    assert (tard["report"], tard["lignes"], tard["soldeFin"]) == (r["soldeFin"], [], r["soldeFin"])
    assert agent.get(f"/api/epargne/releve?compteId={cid}&du=2026-11-06&au=2026-11-01").status_code == 422
    e1 = agent.post("/api/epargne/releve/edition", {"compteId": cid, "du": "2020-01-01", "au": "2026-11-05"}, **H).json()
    e2 = agent.post("/api/epargne/releve/edition", {"compteId": cid, "du": "2020-01-01", "au": "2026-11-05"}, **H).json()
    assert (e1["numeroReleve"], e2["numeroReleve"], e1["soldeDisponible"], e1["effetsEnInstance"]) == (1, 2, r["soldeFin"] - r["montantBloque"], 0)
    assert ident("select count(*) from releve_edition") == 2
    s = agent.get(f"/api/epargne/situation?tiersId={T('0412-000318')}&date=2026-11-05").json()
    ligne = next(x for x in s["comptes"] if x["compte"] == "0412-000318-02")
    assert ligne["credit"] == r["soldeComptable"]


def test_securite(clients, settings):
    """Sécurité (registre T22 à T26) : blocage après des connexions refusées, journal de sécurité, règle des mots de passe, refus de droit noté,
    documentation de l'API fermée, en-têtes de sécurité"""
    from noyau.bd import valeur as v
    settings.SANS_MOT_DE_PASSE = False
    autre = Client()
    def essai(login, mdp):
        return autre.post("/api/session", {"login": login, "motDePasse": mdp}, **H)
    for _ in range(5):
        assert essai("jpmukendi", "faux-mot-1").status_code == 422
    r = essai("jpmukendi", "faux-mot-1")
    assert r.status_code == 429 and "Trop d'essais" in r.json()["message"]
    import psycopg
    from django.db import connection
    db = connection.settings_dict
    with psycopg.connect(dbname=db["NAME"], user=db["USER"], password=db["PASSWORD"], host=db["HOST"], port=db["PORT"], autocommit=True) as c:
        n = c.execute("select count(*) from journal_securite where login = 'jpmukendi' and evenement in ('connexion_refusee', 'connexion_bloquee')").fetchone()[0]
        c.execute("set session_replication_role = replica"); c.execute("delete from journal_securite")   # la trace survit au refus ; on nettoie
    assert n >= 6
    settings.SANS_MOT_DE_PASSE = True
    chef = clients["chef"]; connecter(chef, "gmbuyi")
    ag = chef.get("/api/gestion-utilisateurs", **H).json()["agences"][0]["id"]
    U = {"nom": "Essai Mot", "agenceId": ag, "login": "emot", "portable": "1"}
    r = chef.post("/api/gestion-utilisateurs", {**U, "motDePasse": "court1", "confirmation": "court1"}, **H)
    assert r.status_code == 422 and "8 caractères" in r.json()["message"]
    assert chef.post("/api/gestion-utilisateurs", {**U, "motDePasse": "Kinshasa2026", "confirmation": "Kinshasa2026"}, **H).status_code == 200
    r = chef.post("/api/banque/operations", {"cle": cle(), "type": "encaissement"}, content_type="application/json")   # sans l'en-tête de l'application
    assert r.status_code == 403
    assert chef.get("/api/docs").status_code in (200, 404)    # ouverte en développement seulement (DEBUG=1 ici)
    agent = clients["agent"]; connecter(agent, "bkasongo")      # registre T27 : lectures d'administration verrouillées
    for route in ("/api/gestion-utilisateurs", "/api/connexions", "/api/droits", "/api/profils-utilisateurs", "/api/profils"):
        assert agent.get(route).status_code == 403, route
    assert chef.get("/api/gestion-utilisateurs").status_code == 200


def test_depot_terme(clients, journee):
    """S65, S66 (manuel p. 75 et 76) : mise en place, calculs, validation par une autre personne, écriture du compte émetteur au compte DAT (PCCI 340)"""
    chef, agent = clients["chef"], clients["agent"]
    P = {"numero": 6, "code": "DAT", "famille": "EPARGNE", "libelle": "Dépôt à terme", "devise": "CDF", "soldeMinimum": 0, "nbMaxComptes": 1,
         "operer": True, "depotCheque": False, "caution": False, "nantissement": False, "calculerInteret": True, "soldeNegatif": False, "repartitionGroupe": False, "actif": True,
         "tauxInteret": "7,5"}
    assert chef.post("/api/produits-epargne", P, **H).status_code == 200
    pid = next(x["id"] for x in chef.get("/api/produits-epargne").json()["produits"] if x["code"] == "DAT")
    assert agent.get("/api/epargne/dat/produits").json() == []
    assert chef.post("/api/parametrage-epargne", {"onglet": "DAT", "produitId": pid, "compteLie": "340"}, **H).status_code == 200
    kalala = T("0412-000318"); em = C("0412-000318-02")
    cdat = agent.post("/api/epargne/comptes", {"cle": cle(), "tiersId": kalala, "produitId": pid}, **H).json()["id"]
    base = {"produitId": pid, "tiersId": kalala, "compteEmetteurId": em, "compteDatId": cdat, "montant": 1000000, "duree": 12, "tauxInteret": "7,5",
            "tauxPenalite": "2", "aEcheance": True, "dateDepot": "2026-11-05", "observation": "", "reconduction": False}
    from noyau.depots_terme import compte_interet
    assert [compte_interet(m) for m in (6, 7, 9, 10, 12, 13)] == ["6124", "6122", "6122", "6122", "6122", "6121"]   # registre S65-4
    r = agent.post("/api/epargne/dat", {"cle": cle(), **base, "duree": 0}, **H)
    assert r.status_code == 422 and "au moins 1 mois" in r.json()["message"]
    r = agent.post("/api/epargne/dat", {"cle": cle(), **base, "compteDatId": em}, **H)
    assert r.status_code == 422 and "Compte DAT" in r.json()["message"]
    r = agent.post("/api/epargne/dat", {"cle": cle(), **base, "tauxInteret": "8"}, **H)         # registre T142 : taux du produit, non négociable ici
    assert r.status_code == 422 and "non négociable" in r.json()["message"]
    x = agent.post("/api/epargne/dat", {"cle": cle(), **base}, **H).json()
    assert (x["certificat"], x["statut"], x["montantInteret"], x["montantAVerser"], x["dateEcheance"], x["compteInteret"]) == (1, "saisie", 75000, 1075000, "2027-11-05", "6122")
    assert agent.post(f"/api/epargne/dat/{x['id']}/validation", **H).status_code == 403
    avant = ident("select coalesce(sum(case sens when 'C' then montant_devise else -montant_devise end), 0) from ligne_ecriture where contrat_ref = %s", (f"depot:{em}",))
    rv = chef.post(f"/api/epargne/dat/{x['id']}/validation", **H)
    assert rv.status_code == 200, rv.json()
    v = rv.json()
    assert v["statut"] == "valide" and v["piece"]
    apres = ident("select coalesce(sum(case sens when 'C' then montant_devise else -montant_devise end), 0) from ligne_ecriture where contrat_ref = %s", (f"depot:{em}",))
    assert avant - apres == 1000000
    assert ident("select sum(montant_devise) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like '340%%' and l.contrat_ref = %s", (f"depot:{cdat}",)) == 1000000
    assert chef.get(f"/api/epargne/dat/{x['id']}/contrat").json()["dat"]["certificat"] == 1
    sans = {k: v for k, v in base.items() if k not in ("compteDatId", "tauxInteret")}              # point 5.2 : compte DAT d'office, taux du produit
    y = agent.post("/api/epargne/dat", {"cle": cle(), **sans, "montant": 50000}, **H).json()        # Annuler (S65-6)
    assert (y["compteDat"], y["tauxInteret"]) == (x["compteDat"], "7,5")
    ri = agent.get(f"/api/epargne/releve?compteId={em}&du=2026-01-01&au=2026-11-05").json()
    assert ri["soldeIndicatif"] == ri["soldeComptable"] - 50000                                      # S64-2 : DAT en attente compris
    assert agent.post(f"/api/epargne/dat/{y['id']}/annulation", **H).json()["statut"] == "annule"
    r = agent.post(f"/api/epargne/dat/{x['id']}/annulation", **H)
    assert r.status_code == 422 and "se rompt" in r.json()["message"]
    rch = lambda c: [(y["certificat"], y["terme"]) for y in chef.get(f"/api/epargne/dat/recherche?choix={c}&du=2026-01-01&au=2026-11-05", **H).json()]
    assert (rch("mise_en_place"), rch("encours"), rch("echus")) == ([(1, "Court terme")], [(1, "Court terme")], [])   # S68
    # S67 : 90 jours sur 1 000 000 à 7,5 % = 18 493 ; pénalité 2 % ; retenue 20 % sur l'intérêt brut (loi 23/053, art. 120)
    from datetime import date as D
    from decimal import Decimal as Dec
    from noyau.depots_terme import calcul_rupture
    dat = {"montant": 1000000, "taux_interet": Dec("7.5"), "taux_penalite": Dec("2"), "date_depot": D(2026, 8, 7), "date_echeance": D(2027, 8, 7), "tiers_id": kalala}
    assert calcul_rupture(dat, D(2026, 11, 5)) == {"jours": 90, "interet": 18493, "penalite": 20000, "tauxIrc": "20", "irc": 3699, "montantAVerser": 994794}
    assert agent.post(f"/api/epargne/dat/{x['id']}/rupture", {}, **H).status_code == 403
    assert chef.get(f"/api/epargne/dat/{x['id']}/rupture", **H).json()["tauxIrc"] == "20"
    r = chef.post(f"/api/epargne/dat/{x['id']}/rupture", {"dateRupture": "2026-11-06"}, **H)
    assert r.status_code == 422 and "journée ouverte" in r.json()["message"]
    rp = chef.post(f"/api/epargne/dat/{x['id']}/rupture", {}, **H)
    assert rp.status_code == 200, rp.json()
    rr = rp.json()["rupture"]
    assert (rp.json()["statut"], rr["interet"], rr["penalite"], rr["montantAVerser"], bool(rr["piece"])) == ("rompu", 0, 20000, 980000, True)
    fin = ident("select coalesce(sum(case sens when 'C' then montant_devise else -montant_devise end), 0) from ligne_ecriture where contrat_ref = %s", (f"depot:{em}",))
    assert apres - fin == -980000
    assert ident("select coalesce(sum(case sens when 'C' then montant_devise else -montant_devise end), 0) from ligne_ecriture where contrat_ref = %s", (f"depot:{cdat}",)) == 0
    assert ident("select sum(montant_devise) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like '7791%%'") == 20000
    assert chef.post(f"/api/epargne/dat/{x['id']}/rupture", {}, **H).status_code == 422
    assert rch("encours") == []


def test_dat_echeance(clients, journee):
    """S65, reconduction automatique (manuel p. 75) : à l'ouverture de journée, un DAT échu est versé au compte émetteur, ou reconduit aux mêmes
    conditions avec l'intérêt net versé au compte émetteur (décisions du porteur, 19/11/2026) ; retenue de 20 % (loi 23/053, art. 120)"""
    from noyau.bd import une
    from noyau.depots_terme import traiter_echeances
    j, _ = journee
    chef, agent = clients["chef"], clients["agent"]
    P = {"numero": 6, "code": "DAT", "famille": "EPARGNE", "libelle": "Dépôt à terme", "devise": "CDF", "soldeMinimum": 0, "nbMaxComptes": 2,
         "operer": True, "depotCheque": False, "caution": False, "nantissement": False, "calculerInteret": True, "soldeNegatif": False, "repartitionGroupe": False, "actif": True, "tauxNegociable": True}
    assert chef.post("/api/produits-epargne", P, **H).status_code == 200
    pid = next(x["id"] for x in chef.get("/api/produits-epargne").json()["produits"] if x["code"] == "DAT")
    assert chef.post("/api/parametrage-epargne", {"onglet": "DAT", "produitId": pid, "compteLie": "340"}, **H).status_code == 200
    kalala = T("0412-000318"); em = C("0412-000318-02")
    solde = lambda c: ident("select coalesce(sum(case sens when 'C' then montant_devise else -montant_devise end), 0) from ligne_ecriture where contrat_ref = %s", (f"depot:{c}",))
    dats = []
    cdat = agent.post("/api/epargne/comptes", {"cle": cle(), "tiersId": kalala, "produitId": pid}, **H).json()["id"]   # un compte DAT porte les deux contrats
    for reconduction in (True, False):
        x = agent.post("/api/epargne/dat", {"cle": cle(), "produitId": pid, "tiersId": kalala, "compteEmetteurId": em, "compteDatId": cdat, "montant": 1000000,
                                            "duree": 12, "tauxInteret": "7,5", "tauxPenalite": "2", "aEcheance": True, "dateDepot": "2025-11-05",
                                            "observation": "", "reconduction": reconduction}, **H).json()
        assert x["dateEcheance"] == "2026-11-05", x
        assert chef.post(f"/api/epargne/dat/{x['id']}/validation", **H).status_code == 200
        dats.append((x, cdat))
    avant = solde(em)
    u = une("select * from utilisateur where login = 'jpmukendi'")
    assert traiter_echeances(u, {"id": j["id"], "date": j["date"]}) == 2
    (xr, cr), (xe, ce) = dats
    # Intérêt 1 000 000 × 7,5 % sur 12 mois = 75 000 ; retenue 20 % = 15 000 ; net 60 000
    assert solde(em) - avant == 60000 + 1060000
    assert solde(cdat) == 1000000                                                 # le capital reconduit reste, l'autre est rendu
    vieux = une("select * from depot_terme where id = %s", (xr["id"],))
    neuf = une("select * from depot_terme where reconduit_de = %s", (xr["id"],))
    assert (vieux["statut"], vieux["irc"], vieux["montant_verse"]) == ("reconduit", 15000, 60000)
    assert (neuf["statut"], neuf["montant"], neuf["duree_mois"], float(neuf["taux_interet"]), neuf["date_depot"].isoformat(), neuf["date_echeance"].isoformat(),
            neuf["reconduction"]) == ("valide", 1000000, 12, 7.5, "2026-11-05", "2027-11-05", True)
    assert une("select statut from depot_terme where id = %s", (xe["id"],))["statut"] == "echu"
    assert traiter_echeances(u, {"id": j["id"], "date": j["date"]}) == 0          # rien deux fois
    assert balance_equilibree(clients["compta"])


def test_plan_epargne(clients, journee):
    """S69 (manuel p. 78 à 80) : plan d'épargne sur un produit à régime spécial (PCCI 35), intérêt par échéance sur le cumul versé (taux du produit),
    cotisations prélevées sur le compte épargne, rupture sans pénalité, fin à l'ouverture de journée (décisions du porteur du 19/11/2026)"""
    from noyau.bd import une
    from noyau.plans_epargne import traiter_fins
    j, _ = journee
    chef, agent = clients["chef"], clients["agent"]
    P = {"numero": 7, "code": "PE", "famille": "EPARGNE", "libelle": "Plan épargne scolaire", "devise": "CDF", "soldeMinimum": 0, "nbMaxComptes": 1, "tauxInteret": "6",
         "operer": True, "depotCheque": False, "caution": False, "nantissement": False, "calculerInteret": True, "soldeNegatif": False, "repartitionGroupe": False, "actif": True}
    r = chef.post("/api/produits-epargne", {**P, "tauxInteret": "abc"}, **H); assert r.status_code == 422 and "pourcentage" in r.json()["message"]
    assert chef.post("/api/produits-epargne", P, **H).status_code == 200
    pid = next(x["id"] for x in chef.get("/api/produits-epargne").json()["produits"] if x["code"] == "PE")
    assert agent.get("/api/epargne/plans/contexte").json()["produits"] == []            # pas encore au compte 35
    assert chef.post("/api/parametrage-epargne", {"onglet": "Epargne", "produitId": pid, "compteLie": "354"}, **H).status_code == 200
    assert [p["taux"] for p in agent.get("/api/epargne/plans/contexte").json()["produits"]] == ["6"]
    s = agent.post("/api/epargne/plans/simulation", {"duree": 12, "periodicite": "M", "montantTerme": 1200000}, **H).json()
    assert s == {"echeances": 12, "montantTerme": 1200000, "montantPeriodique": 100000}
    r = agent.post("/api/epargne/plans/simulation", {"duree": 1, "periodicite": "Trim", "montantPeriodique": 1}, **H)
    assert r.status_code == 422 and "ne se découpe pas" in r.json()["message"]
    kalala = T("0412-000318"); em = C("0412-000318-02")
    solde = lambda c: ident("select coalesce(sum(case sens when 'C' then montant_devise else -montant_devise end), 0) from ligne_ecriture where contrat_ref = %s", (f"depot:{c}",))
    cpl = agent.post("/api/epargne/comptes", {"cle": cle(), "tiersId": kalala, "produitId": pid}, **H).json()["id"]
    base = {"tiersId": kalala, "produitId": pid, "compteEpargneId": em, "comptePlanId": cpl, "duree": 12, "periodicite": "M", "montant": 100000, "modeReglement": "CHEQUE"}
    r = agent.post("/api/epargne/plans", {"cle": cle(), **base, "compteEpargneId": cpl}, **H); assert r.status_code == 422 and "autre compte" in r.json()["message"]
    x = agent.post("/api/epargne/plans", {"cle": cle(), **base}, **H).json()
    assert (x["numero"], x["statut"], x["dateDebut"], x["dateFin"], x["taux"]) == (1, "en_cours", "2026-11-05", "2027-11-05", "6")
    tb = agent.get(f"/api/epargne/plans/{x['id']}/tableau", **H).json()
    assert [(l["rang"], l["datePrevue"], l["interetPrevu"]) for l in tb["lignes"][:2]] == [(1, "2026-11-05", 500), (2, "2026-12-05", 1000)]   # 6 % / 12 sur le cumul
    assert tb["total"]["capital"] == 1200000 and tb["total"]["interetPrevu"] == 39000
    avant = solde(em)
    ids = [l["id"] for l in tb["lignes"][:2]]
    c = agent.post(f"/api/epargne/plans/{x['id']}/cotisations", {"echeances": ids}, **H).json()
    assert [l["interetReel"] for l in c["lignes"][:3]] == [500, 1000, 0]
    assert (avant - solde(em), solde(cpl)) == (200000, 200000)
    r = agent.post(f"/api/epargne/plans/{x['id']}/cotisations", {"echeances": ids[:1]}, **H); assert r.status_code == 422 and "déjà cotisée" in r.json()["message"]
    assert len(agent.get(f"/api/epargne/plans/{x['id']}/tableau?filtre=cotisees", **H).json()["lignes"]) == 2
    # Rupture le 05/11/2026 : seule l'échéance 1 est atteinte : intérêt 500, retenue 20 % = 100 ; versé 200 000 ; sans pénalité
    a = agent.get(f"/api/epargne/plans/{x['id']}/rupture", **H).json()
    assert (a["verse"], a["interet"], a["irc"], a["montantAVerser"]) == (200000, 500, 100, 200400)
    assert agent.post(f"/api/epargne/plans/{x['id']}/rupture", {}, **H).json()["statut"] == "rompu"
    assert (solde(cpl), avant - solde(em)) == (0, -400)
    # Fin à l'ouverture de journée : un plan échu le 05/11/2026, ses douze échéances cotisées
    cpl2 = cpl
    y = agent.post("/api/epargne/plans", {"cle": cle(), **base, "comptePlanId": cpl2, "dateDebut": "2025-11-05"}, **H).json()
    tous = [l["id"] for l in agent.get(f"/api/epargne/plans/{y['id']}/tableau", **H).json()["lignes"]]
    assert agent.post(f"/api/epargne/plans/{y['id']}/cotisations", {"echeances": tous}, **H).status_code == 200
    avant = solde(em)
    assert traiter_fins(une("select * from utilisateur where login = 'jpmukendi'"), {"id": j["id"], "date": j["date"]}) == 1
    fin = une("select * from plan_epargne where id = %s", (y["id"],))
    assert (fin["statut"], fin["interet_verse"], fin["irc"], fin["montant_verse"]) == ("termine", 39000, 7800, 1231200)
    assert solde(em) - avant == 1231200 and solde(cpl2) == 0
    assert ident("select sum(montant_devise) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like '6134%%'") == 39500
    assert balance_equilibree(clients["compta"])


def test_profil_imf(clients, journee):
    """Profil de l'institution (S32) : une IMF n'a pas de parts sociales (loi 11/020, art. 14 et 15 ; PCCI 100) ni de condition d'adhésion préalable ;
    une entreprise de micro-crédit ne collecte pas l'épargne (loi 11/020, art. 12) : seul le dépôt de garantie (famille BLOQUE)"""
    from django.db import connection
    caisse, chef, agent = clients["caisse"], clients["chef"], clients["agent"]
    with connection.cursor() as c:
        c.execute("update institution set profil = 'societe_microfinance'")
    t = agent.post("/api/tiers", {**FICHE, "nom": "Ilunga", "postnom": "Kasa", "prenom": "Rose", "naissance": "1991-03-01", "pieceType": "Carte d'électeur",
                                  "pieceNumero": "1-0412-0888", "pieceExpire": "2031-01-01", "adresse": "Matete"}, **H).json()
    assert chef.post(f"/api/tiers/{t['id']}/visa", **H).status_code == 200
    r = caisse.post("/api/guichet/adhesions", {"cle": cle(), "tiersId": t["id"], "parts": 2, "depot": 0, "coupures": {}}, **H)
    assert r.status_code == 422 and "Pas de parts sociales" in r.json()["message"]
    compta = clients["compta"]; connecter(compta, "plumbala")         # l'aperçu de l'adhésion par banque se lit avec S56 (registre T212)
    a = compta.get(f"/api/banque/adhesions/apercu?tiersId={t['id']}&depot=500000", **H).json()
    assert a["valeurPart"] == 0 and a["total"] % 100000 == 0, a       # montants en centimes
    r = caisse.post("/api/guichet/adhesions", {"cle": cle(), "tiersId": t["id"], "parts": 0, "depot": 500000, "coupures": {"1000": a["total"] // 100000}}, **H)
    assert r.status_code == 200, r.json()
    assert ident("select count(*) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like '103%%' and l.contrat_ref = %s", (f"parts:{t['id']}",)) == 0
    assert caisse.get(f"/api/tiers/{t['id']}/parts").json() == 0
    r = caisse.post("/api/guichet/parts", {"cle": cle(), "sens": "achat", "tiersId": t["id"], "nombre": 1, "coupures": {}}, **H)
    assert r.status_code == 422 and "Pas de parts sociales" in r.json()["message"]
    P = {"numero": 7, "code": "EPX", "famille": "EPARGNE", "libelle": "Epargne X", "devise": "CDF", "soldeMinimum": 0, "nbMaxComptes": 1,
         "operer": True, "depotCheque": False, "caution": False, "nantissement": False, "calculerInteret": False, "soldeNegatif": False, "repartitionGroupe": False, "actif": True}
    with connection.cursor() as c:
        c.execute("update institution set profil = 'entreprise_microcredit'")
    r = chef.post("/api/produits-epargne", P, **H)
    assert r.status_code == 422 and "micro-crédit ne collecte pas" in r.json()["message"]
    assert chef.post("/api/produits-epargne", {**P, "famille": "BLOQUE", "libelle": "Garantie"}, **H).status_code == 200
    r = caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 500000, "coupures": {"5000": 1}}, **H)
    assert r.status_code == 422 and "micro-crédit ne collecte pas" in r.json()["message"]


def examen_autorise(clients, d):
    """Examen renforcé demandé par le caissier puis autorisé par la conformité (registre E01-2)"""
    e = clients["caisse"].post("/api/conformite/examens", {**d, "cle": cle()}, **H).json()
    a = clients["conf"].post(f"/api/conformite/examens/{e['id']}/examen", {"decision": "autorise", "origineFonds": "Vente de stock", "destinationFonds": "Épargne",
                                                                         "objet": "Versement"}, **H)
    assert a.status_code == 200, a.content


REMETTANT = {**REP, "qualite": "", "nom": "Kabongo", "prenom": "Paul", "pieceType": "Passeport", "pieceNumero": "OP77", "copiePiece": PNG}


def test_remettant_identifie(clients, journee):
    """Celui qui verse des espèces pour le titulaire, au seuil de l'examen renforcé, est identifié comme un client avec la copie de sa pièce
    (Instr. BCC 15, art. 9, 12, 29 et 61, al. 3 ; loi 22/068, art. 32 modifié par la loi 25/048)"""
    from django.db import connection
    caisse = clients["caisse"]
    op = {"compteId": C("0412-000318-01"), "montant": 1000000, "coupures": {"100": 100}, "mandataire": "Kabongo Paul"}
    examen_autorise(clients, {"type": "depot", "tiersId": T("0412-000318"), "compteId": op["compteId"], "montant": 1000000, "devise": "USD"})
    def refus(corps):
        r = caisse.post("/api/guichet/depots", {"cle": cle(), **op, **corps}, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "Remettant : identité et copie de la pièce" in refus({})
    assert "Remettant : copie de la pièce d'identité à charger" in refus({"remettant": {**REMETTANT, "copiePiece": None}})
    assert "Remettant : à remplir : date de naissance" in refus({"remettant": {**REMETTANT, "naissance": ""}})
    o = caisse.post("/api/guichet/depots", {"cle": cle(), **op, "remettant": REMETTANT}, **H)
    assert o.status_code == 200, o.content
    assert lignes_bd("select nom, piece_numero, copie_piece is not null from remettant where operation_id = %s", (o.json()["id"],)) == [("Kabongo", "OP77", True)]
    # versé par le titulaire : pas de remettant
    examen_autorise(clients, {"type": "depot", "tiersId": T("0412-000318"), "compteId": op["compteId"], "montant": 1000000, "devise": "USD"})
    assert caisse.post("/api/guichet/depots", {"cle": cle(), **op, "mandataire": ""}, **H).json()["statut"] == "validee"
    # sous le seuil, un remettant fourni est contrôlé de même
    sous = {"compteId": C("0412-000318-02"), "montant": 500000, "coupures": {"5000": 1}, "mandataire": "Kabongo Paul"}
    r = caisse.post("/api/guichet/depots", {"cle": cle(), **sous, "remettant": {**REMETTANT, "copiePiece": None}}, **H)
    assert r.status_code == 422 and "copie de la pièce" in r.json()["message"], r.content
    assert caisse.post("/api/guichet/depots", {"cle": cle(), **sous}, **H).status_code == 200
    # remboursement en espèces (S76) : 9 990 USD déjà versés dans la journée, le remboursement passe le seuil
    cid = credit_debloque(clients, journee)
    with connection.cursor() as cur:
        cur.execute("update echeance set date_due = (date_due - interval '2 months')::date where credit_id = %s", (cid,))
    assert caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-01"), "montant": 999000, "coupures": {"100": 99, "50": 1, "20": 2},
                                               "mandataire": ""}, **H).status_code == 200
    rb = {"montant": 5000000, "coupures": {"20000": 2, "10000": 1}}
    examen_autorise(clients, {"type": "remboursement_credit", "tiersId": T("0412-000318"), "montant": 5000000, "devise": "CDF"})
    r = caisse.post(f"/api/guichet/remboursement/{cid}", {"cle": cle(), **rb, "mandataire": "Kabongo Paul"}, **H)
    assert r.status_code == 422 and "Remettant : identité" in r.json()["message"], r.content
    assert caisse.post(f"/api/guichet/remboursement/{cid}", {"cle": cle(), **rb, "mandataire": "Le titulaire"}, **H).status_code == 200


def test_examen_deblocage_credit(clients, journee):
    """Instr. BCC 15 bis, art. 4 (l'octroi des crédits est une opération), art. 6 et 7 ; registre E01-5 : le déblocage en espèces au seuil est transmis
    à l'examen renforcé, autorisé par la conformité, puis lié à l'opération"""
    from noyau.bd import executer
    caisse, conf = clients["caisse"], clients["conf"]
    cid = credit_vise(clients)
    caisse.post(f"/api/credit/deblocage/{cid}/frais", **H)
    net = caisse.get(f"/api/credit/deblocage/{cid}", **H).json()["retenues"]["net"]
    cp, _ = billets(caisse.get(f"/api/caisses/{journee[1]['id']}/theorique?devise=CDF", **H).json(), net)
    executer("update cours_change set cours = 0.3 where devise = 'USD'")             # essai : avec un dollar à 0,30 CDF, le net remis dépasse 10 000 USD
    r = caisse.post(f"/api/guichet/deblocage/{cid}", {"cle": cle(), "coupures": cp}, **H)
    assert r.status_code == 422 and "Examen renforcé requis" in r.json()["message"], r.content
    e = caisse.post("/api/conformite/examens", {"cle": cle(), "type": "deblocage_credit", "tiersId": T("0412-000318"), "compteId": None, "montant": net, "devise": "CDF"}, **H)
    assert e.status_code == 200 and e.json()["typeLibelle"] == "Déblocage de crédit", e.content
    assert "attend la conformité" in caisse.post(f"/api/guichet/deblocage/{cid}", {"cle": cle(), "coupures": cp}, **H).json()["message"]
    a = conf.post(f"/api/conformite/examens/{e.json()['id']}/examen", {"decision": "autorise", "origineFonds": "Crédit octroyé", "destinationFonds": "Fonds de commerce",
                                                                     "objet": "Déblocage du crédit"}, **H)
    assert a.status_code == 200, a.content
    o = caisse.post(f"/api/guichet/deblocage/{cid}", {"cle": cle(), "coupures": cp}, **H)
    assert o.status_code == 200 and o.json()["type"] == "deblocage_credit", o.content
    assert conf.get("/api/conformite/examens?statut=autorise", **H).json()[0]["operationFaite"] is True


def test_examen_renforce(clients, journee):
    """Écart E01 : espèces de 10 000 USD ou plus (loi 22/068, art. 23 ; Instr. BCC 15, art. 61 et 62 ; Instr. BCC 15 bis, art. 5 à 7)"""
    caisse, chef = clients["caisse"], clients["chef"]
    op = {"compteId": C("0412-000318-01"), "montant": 1000000, "coupures": {"100": 100}, "mandataire": ""}
    r = caisse.post("/api/guichet/depots", {"cle": cle(), **op}, **H)
    assert r.status_code == 422 and "Examen renforcé requis" in r.json()["message"]
    d = {"type": "depot", "tiersId": T("0412-000318"), "compteId": op["compteId"], "montant": 1000000, "devise": "USD"}
    assert "Sous le seuil" in caisse.post("/api/conformite/examens", {**d, "cle": cle(), "montant": 500000}, **H).json()["message"]
    e = caisse.post("/api/conformite/examens", {**d, "cle": cle()}, **H).json()
    assert (e["numero"], e["statut"], e["cumulUsd"]) == (1, "a_examiner", 10000.0)
    assert "attend la conformité" in caisse.post("/api/guichet/depots", {"cle": cle(), **op}, **H).json()["message"]
    assert caisse.get("/api/conformite/examens", **H).status_code == 403                          # confidentiel
    assert caisse.post(f"/api/conformite/examens/{e['id']}/examen", {"decision": "autorise"}, **H).status_code == 403
    r = clients["conf"].post(f"/api/conformite/examens/{e['id']}/examen", {"decision": "autorise", "origineFonds": "Vente de stock"}, **H)
    assert r.status_code == 422 and "Destination des fonds, Objet" in r.json()["message"]
    a = clients["conf"].post(f"/api/conformite/examens/{e['id']}/examen", {"decision": "autorise", "origineFonds": "Vente de stock", "destinationFonds": "Épargne",
                                                                "objet": "Dépôt de la recette"}, **H).json()
    assert a["statut"] == "autorise"
    assert caisse.post("/api/guichet/depots", {"cle": cle(), **op}, **H).json()["statut"] == "validee"
    assert "Examen renforcé requis" in caisse.post("/api/guichet/depots", {"cle": cle(), **op}, **H).json()["message"]   # l'autorisation sert une fois
    assert clients["conf"].get("/api/conformite/examens?statut=autorise", **H).json()[0]["operationFaite"] is True
    dc = clients["conf"].post(f"/api/conformite/examens/{e['id']}/declaration", {"date": "2026-11-05", "reference": "CENAREF-2026-118"}, **H).json()
    assert dc["declareLe"] == "2026-11-05" and clients["conf"].get("/api/conformite/examens?statut=a_declarer", **H).json() == []
    assert clients["conf"].get(f"/api/conformite/examens/{e['id']}/rapport", **H).json()["examen"]["objet"] == "Dépôt de la recette"
    # un examen refusé est une tentative : il entre dans la liste à déclarer (loi 22/068, art. 92 ; confrontation du 21/11/2026, E6)
    e3 = caisse.post("/api/conformite/examens", {**d, "cle": cle(), "montant": 1200000}, **H).json()
    rf = clients["conf"].post(f"/api/conformite/examens/{e3['id']}/examen", {"decision": "refuse", "origineFonds": "Non justifiée", "destinationFonds": "Épargne",
                                                                 "objet": "Dépôt", "observations": "Origine des fonds non justifiée"}, **H).json()
    assert rf["statut"] == "refuse"
    assert [x["id"] for x in clients["conf"].get("/api/conformite/examens?statut=a_declarer", **H).json()] == [e3["id"]]
    clients["conf"].post(f"/api/conformite/examens/{e3['id']}/declaration", {"date": "2026-11-05", "reference": "CENAREF-2026-119"}, **H)
    assert clients["conf"].get("/api/conformite/examens?statut=a_declarer", **H).json() == []
    # quatre yeux : celui qui demande n'examine pas
    e2 = clients["conf"].post("/api/conformite/examens", {**d, "cle": cle(), "type": "retrait"}, **H)
    assert e2.status_code == 403                                                                      # le chef n'a pas le guichet


def test_examen_donneur_ordre(clients, journee):
    """Loi 22/068, art. 54, al. 3 ; Instr. BCC 15 bis, art. 7 : le rapport confidentiel porte l'identité du donneur d'ordre ; vide quand le titulaire opère"""
    caisse, conf = clients["caisse"], clients["conf"]
    d = {"type": "depot", "tiersId": T("0412-000318"), "compteId": C("0412-000318-01"), "montant": 1000000, "devise": "USD"}
    e = caisse.post("/api/conformite/examens", {**d, "cle": cle(), "donneurOrdre": "  Kabongo   Paul "}, **H).json()
    assert e["donneurOrdre"] == "Kabongo Paul"
    assert [x["donneurOrdre"] for x in conf.get("/api/conformite/examens?statut=a_examiner", **H).json()] == ["Kabongo Paul"]
    assert conf.get(f"/api/conformite/examens/{e['id']}/rapport", **H).json()["examen"]["donneurOrdre"] == "Kabongo Paul"
    e2 = caisse.post("/api/conformite/examens", {**d, "cle": cle(), "montant": 1100000}, **H).json()   # le titulaire verse lui-même
    assert e2["donneurOrdre"] == ""


def test_examen_cumul_toutes_agences(clients, journee):
    """Instr. BCC 15 bis, art. 1er (somme « globalement égale ou supérieure ») ; loi 22/068, art. 23, al. 1 ; registre E01-1 : les espèces du client se
    cumulent dans toutes les agences de l'institution, à la même date comptable"""
    from noyau.bd import executer, valeur
    caisse, sid = clients["caisse"], journee[1]["id"]
    depot = lambda m: caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-01"), "montant": m, "coupures": {"100": m // 10000}, "mandataire": ""}, **H)
    assert depot(600000).status_code == 200                                                          # 6 000 USD
    # ce versement est passé dans une autre agence de l'institution, à la même date comptable
    ag2 = valeur("insert into agence (institution_id, code, nom) select institution_id, '0413', 'Limete' from agence limit 1 returning id")
    j2 = valeur("insert into journee_comptable (agence_id, date_comptable, statut) values (%s, '2026-11-05', 'ouverte') returning id", (ag2,))
    g2 = valeur("insert into guichet (agence_id, code, nom) values (%s, 'G1', 'Guichet 1') returning id", (ag2,))
    s2 = valeur("""insert into session_caisse (guichet_id, journee_id, caissier_id, statut) select %s, %s, caissier_id, 'ouverte' from session_caisse
                   where id = %s returning id""", (g2, j2, sid))
    executer("update operation set session_caisse_id = %s, journee_id = %s, agence_id = %s where tiers_id = %s and session_caisse_id = %s", (s2, j2, ag2, T("0412-000318"), sid))
    r = depot(500000)                                                                                 # 6 000 + 5 000 USD : examen renforcé
    assert r.status_code == 422 and "Examen renforcé requis" in r.json()["message"]
    assert depot(300000).status_code == 200                                                          # 6 000 + 3 000 USD : sous le seuil
    executer("update journee_comptable set date_comptable = '2026-11-04' where id = %s", (j2,))       # une autre date comptable : hors du cumul
    assert depot(500000).status_code == 200                                                          # 3 000 + 5 000 USD


def test_declarations_systematiques(clients, journee):
    """Loi 22/068, art. 92 bis, al. 3 (loi 25/048) ; confrontation du 21/11/2026, E5 ; registre T38 : entrées et sorties de fonds d'un client cumulées sur le
    mois civil, espèces et banque ; au seuil de 10 000 USD, la ligne est à déclarer ; déclaration notée ; complément quand le total augmente"""
    from noyau.bd import executer, lignes
    caisse, chef, agent = clients["caisse"], clients["conf"], clients["agent"]
    S, compte = "/api/conformite/systematiques", C("0412-000320-02")
    tid = ident("select tiers_id from compte_depot where id = %s", (compte,))
    ligne = lambda: next((x for x in chef.get(f"{S}?annee=2026&mois=11", **H).json()["lignes"] if x["tiersId"] == tid and x["sens"] == "entree"), None)
    depot = lambda m: caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": compte, "montant": m, "coupures": {"10000": m // 1000000}, "mandataire": ""}, **H)
    assert depot(2000000).status_code == 200 and depot(1000000).status_code == 200            # 20 000 et 10 000 CDF
    assert ligne() is None                                                                      # très loin de 10 000 USD
    assert agent.get(f"{S}?annee=2026&mois=11", **H).status_code == 403                         # confidentiel : droit de l'écran de conformité
    cours_usd = lignes("select id, cours from cours_change where devise = 'USD'")
    def cours(bas: bool):                         # essai : avec un dollar à 0,30 CDF, 30 000 CDF valent 100 000 USD
        if bas:
            executer("update cours_change set cours = 0.3 where devise = 'USD'")
        else:
            for x in cours_usd:
                executer("update cours_change set cours = %s where id = %s", (x["cours"], x["id"]))
    cours(True)
    l = ligne()
    # le client avait déjà une entrée de 89 000 CDF dans le mois (graine) : trois opérations, 119 000 CDF
    assert (l["operations"], l["totalUsd"], l["plusGrosseUsd"], l["modes"], l["statut"], l["declarations"]) == (3, 396666.67, 296666.67, "Espèces", "a_declarer", [])
    d = {"tiersId": tid, "annee": 2026, "mois": 11, "sens": "entree", "date": "2026-11-05", "reference": "CENAREF-S-1"}
    assert "référence" in chef.post(f"{S}/declarations", {**d, "reference": ""}, **H).json()["message"]
    assert "Ligne inconnue" in chef.post(f"{S}/declarations", {**d, "sens": "autre"}, **H).json()["message"]
    assert "Sous le seuil" in chef.post(f"{S}/declarations", {**d, "sens": "sortie"}, **H).json()["message"]
    assert chef.post(f"{S}/declarations", d, **H).status_code == 200
    l = ligne()
    assert (l["statut"], l["declarations"][0]["reference"], l["declarations"][0]["totalUsd"]) == ("declaree", "CENAREF-S-1", 396666.67)
    assert "déjà notée" in chef.post(f"{S}/declarations", d, **H).json()["message"]
    # un nouveau versement dans le même mois : la déclaration est à compléter
    cours(False)
    assert depot(1000000).status_code == 200
    cours(True)
    l = ligne()
    assert (l["operations"], l["statut"]) == (4, "a_completer")
    assert chef.post(f"{S}/declarations", {**d, "reference": "CENAREF-S-2"}, **H).status_code == 200
    assert [x["reference"] for x in ligne()["declarations"]] == ["CENAREF-S-1", "CENAREF-S-2"] and ligne()["statut"] == "declaree"
    cours(False)


def test_declarations_de_soupcon(clients, journee):
    """Loi 22/068, art. 92 à 94 ; confrontation du 21/11/2026, E6 : registre des déclarations de soupçon, rubriques de l'art. 94, tentative ou opération,
    confirmation écrite d'une déclaration faite par téléphone, accusé de réception ; confidentiel"""
    chef, agent = clients["conf"], clients["agent"]
    S = "/api/conformite/soupcons"
    assert chef.get(S, **H).json() == [] and agent.get(S, **H).status_code == 403
    d = {"membre": "0412-000318", "nature": "tentative", "description": "Retrait de 9 500 USD demandé trois jours de suite", "personnes": "Le titulaire, seul",
         "raisons": "Montants juste sous le seuil, sans rapport avec l'activité connue", "delai": "", "transmiseLe": "2026-11-05", "moyen": "telephone"}
    refus = lambda corps, chemin=S: chef.post(chemin, corps, **H).json()["message"]
    assert "nature" in refus({**d, "nature": ""})
    assert "Description de l'opération, Raisons" in refus({**d, "description": "", "raisons": ""})
    assert "N° client inconnu" in refus({**d, "membre": "9999-999999"})
    assert "journée ouverte" in refus({**d, "transmiseLe": "2026-12-01"})
    assert "moyen" in refus({**d, "moyen": "fax"})
    # Loi 22/068, art. 94 ; Instr. BCC 15, art. 94 : opération déjà exécutée ou à exécuter ; pour celle-ci, le délai dans lequel elle doit l'être
    assert refus({**d, "nature": "inconnue"}) == "À remplir : nature (opération exécutée, opération à exécuter ou tentative)."
    assert refus({**d, "nature": "a_executer"}) == "À remplir (loi 22/068, art. 94 ; Instr. BCC 15, art. 94) : délai d'exécution."
    x = chef.post(S, d, **H).json()
    assert (x["numero"], x["origine"], x["natureLibelle"], x["client"] != "", x["moyenLibelle"], x["accuseLe"]) == (1, "Registre", "Tentative", True, "Téléphone", "")
    sans_client = chef.post(S, {**d, "membre": "", "nature": "operation", "moyen": "ecrit"}, **H).json()         # une personne qui n'est pas cliente
    assert (sans_client["numero"], sans_client["client"]) == (2, "")
    suivi = f"{S}/{x['id']}/suivi"
    assert "Rien à noter" in refus({}, suivi)
    assert "par téléphone" in refus({"confirmeeLe": "2026-11-05"}, f"{S}/{sans_client['id']}/suivi")
    assert chef.post(suivi, {"confirmeeLe": "2026-11-05"}, **H).json()["confirmeeLe"] == "2026-11-05"
    assert "déjà notée" in refus({"confirmeeLe": "2026-11-05"}, suivi)
    assert "référence" in refus({"accuseLe": "2026-11-05"}, suivi)
    assert "pas avant la transmission" in refus({"accuseLe": "2026-11-01", "accuseReference": "AR-1"}, suivi)
    a = chef.post(suivi, {"accuseLe": "2026-11-05", "accuseReference": "AR-2026-17"}, **H).json()
    assert (a["accuseReference"], a["accuseLe"]) == ("AR-2026-17", "2026-11-05")
    assert "déjà noté" in refus({"accuseLe": "2026-11-05", "accuseReference": "AR-2"}, suivi)
    assert [r["numero"] for r in chef.get(S, **H).json()] == [2, 1]
    e = chef.post(S, {**d, "nature": "a_executer", "delai": "Retrait annoncé pour le 10/11/2026", "moyen": "ecrit"}, **H).json()
    assert (e["numero"], e["natureLibelle"], e["delai"]) == (3, "Opération à exécuter", "Retrait annoncé pour le 10/11/2026")
    from django.db import transaction
    from noyau.bd import executer
    with pytest.raises(Exception, match="declaration_soupcon_delai_check"), transaction.atomic():     # la base refuse aussi l'opération à exécuter sans délai
        executer("update declaration_soupcon set delai = null where id = %s", (e["id"],))
    assert agent.post(S, d, **H).status_code == 403


def test_personne_exposee(clients, journee):
    """Écart E02 : Instr. BCC 15, art. 41, 64, 65 ; Instr. BCC 52, art. 26"""
    from noyau.bd import executer
    agent, chef, compta = clients["agent"], clients["chef"], clients["compta"]
    t = agent.post("/api/tiers", {**FICHE, "nom": "Mbala", "postnom": "Kanku", "prenom": "Pierre", "naissance": "1970-04-02", "pieceType": "Passeport",
                                  "pieceNumero": "OP-778899", "pieceExpire": "2031-01-01", "adresse": "Gombe", "personneExposee": True}, **H).json()
    r = chef.post(f"/api/tiers/{t['id']}/visa", **H)
    assert r.status_code == 422 and "autorisation de la conformité" in r.json()["message"]
    assert [x["client"] for x in clients["conf"].get("/api/conformite/ppe", **H).json()] == ["Mbala Kanku Pierre"]
    assert "Origine du patrimoine" in clients["conf"].post(f"/api/conformite/ppe/{t['id']}", {"fonction": "Député provincial"}, **H).json()["message"]
    assert "catégorie et qualité" in clients["conf"].post(f"/api/conformite/ppe/{t['id']}", {"fonction": "Député provincial", "originePatrimoine": "Indemnités, ferme"}, **H).json()["message"]
    assert clients["conf"].post(f"/api/conformite/ppe/{t['id']}", {"fonction": "Député provincial", "originePatrimoine": "Indemnités, ferme", "categorie": "nationale",
                                                        "qualite": "Membre du Parlement national ou Assemblée provinciale"}, **H).status_code == 200   # P6 : Instr. BCC 15, art. 5
    assert "Quatre yeux" in clients["conf"].post(f"/api/conformite/ppe/{t['id']}", {"autoriser": True}, **H).json()["message"]
    assert agent.get("/api/conformite/ppe", **H).status_code == 403
    assert compta.post(f"/api/conformite/ppe/{t['id']}", {"autoriser": True}, **H).status_code == 403
    executer("insert into profil_droit (profil_id, droit_code) select id, 'SC01' from profil where code = 'comptable'")
    assert compta.post(f"/api/conformite/ppe/{t['id']}", {"autoriser": True}, **H).json()["autorisePar"]
    assert compta.post(f"/api/conformite/ppe/{t['id']}/information", {"date": "2026-11-05", "reference": "CENAREF-PPE-07"}, **H).json()["informeLe"] == "2026-11-05"
    assert chef.post(f"/api/tiers/{t['id']}/visa", **H).json()["statut"] == "actif"
    # Instr. BCC 52, art. 26 : la liste des clients PPE déclarée à la CIP (sous-registre LBC/FT), datée de l'autorisation du dossier, sans délai fixé
    executer("update dossier_ppe set autorise_le = '2026-11-05 10:00+01' where tiers_id = %s", (t["id"],))
    cip = lambda q="": [x for x in chef.get(f"/api/conformite/cip?du=2026-11-01&au=2026-11-30{q}", **H).json() if x["type"] == "personne_exposee"]
    assert [(x["tiersId"], x["typeLibelle"], x["date"], x["echeance"], x["enRetard"]) for x in cip()] == [(t["id"], "Personne politiquement exposée", "2026-11-05", "", False)]
    dec = lambda oid, le: chef.post("/api/conformite/cip/declarations", {"evenements": [{"type": "personne_exposee", "objetId": oid}], "date": le, "reference": "SRLBC-1"}, **H)
    assert dec(T("0412-000318"), "2026-11-05").json()["message"] == "Événement inconnu."      # client non exposé
    assert dec(t["id"], "2026-11-04").json()["message"] == "La déclaration précède l'événement."
    assert dec(t["id"], "2026-11-05").status_code == 200
    assert [(x["declareLe"], x["reference"]) for x in cip("&statut=declare")] == [("2026-11-05", "SRLBC-1")] and cip("&statut=a_declarer") == []
    p = clients["conf"].get("/api/conformite/ppe", **H).json()[0]                               # l'information de la CENAREF reste à part (registre E02-2)
    assert (p["informeLe"], p["referenceCenaref"]) == ("2026-11-05", "CENAREF-PPE-07")


def test_profil_risque(clients, journee):
    """Écart E08 : Instr. BCC 15, art. 27, 28, 41, 51"""
    agent, chef = clients["agent"], clients["chef"]
    echues = clients["conf"].get("/api/conformite/profils", **H).json()
    k = next(x for x in echues if x["membre"] == "0412-000318")
    assert k["niveau"] == "" and k["echue"] is True
    # A10 : boîte postale signalée (Instr. BCC 15, art. 39)
    from noyau.bd import executer as ex_
    ex_("update tiers_personne set bp = 'BP 1234 Kinshasa' where tiers_id = %s", (k["tiersId"],))
    k = next(x for x in clients["conf"].get("/api/conformite/profils", **H).json() if x["membre"] == "0412-000318")
    assert any("boîte postale" in x for x in k["signaux"]), k
    # Instr. BCC 15, art. 39 : courrier domicilié chez un tiers, puis aux guichets d'un établissement de crédit ; une autre valeur est refusée
    fiche = {**FICHE, "nom": "Courrier", "pieceType": "Passeport", "pieceNumero": "CD-1"}
    r = agent.post("/api/tiers", {**fiche, "courrierDomicilie": "boite"}, **H)
    assert r.status_code == 422 and "Courrier domicilié : valeur inconnue" in r.json()["message"], r.content
    c = agent.post("/api/tiers", {**fiche, "courrierDomicilie": "chez_tiers"}, **H).json()
    assert c["courrierDomicilie"] == "chez_tiers"
    x = next(x for x in clients["conf"].get("/api/conformite/profils", **H).json() if x["tiersId"] == c["id"])
    assert x["signaux"] == ["Courrier domicilié chez un tiers (Instr. BCC 15, art. 39)"]
    ex_("update tiers set courrier_domicilie = 'guichet_etablissement' where id = %s", (c["id"],))
    v = clients["conf"].post(f"/api/conformite/profils/{c['id']}", {"niveau": "moyen", "motif": "Courrier aux guichets", "donneesRevues": True}, **H).json()
    assert v["signaux"] == ["Courrier domicilié aux guichets d'un établissement de crédit (Instr. BCC 15, art. 39)"]
    assert agent.get("/api/conformite/profils", **H).status_code == 403
    assert agent.post(f"/api/conformite/profils/{k['tiersId']}", {"niveau": "faible", "motif": "x", "donneesRevues": True}, **H).status_code == 403
    assert "Motif" in clients["conf"].post(f"/api/conformite/profils/{k['tiersId']}", {"niveau": "faible"}, **H).json()["message"]
    assert "données d'identification" in clients["conf"].post(f"/api/conformite/profils/{k['tiersId']}", {"niveau": "faible", "motif": "Commerçante, opérations régulières"}, **H).json()["message"]
    v = clients["conf"].post(f"/api/conformite/profils/{k['tiersId']}", {"niveau": "moyen", "motif": "Commerçante, opérations régulières", "donneesRevues": True}, **H).json()
    assert (v["niveauLibelle"], v["evalueLe"], v["prochaineRevue"], v["echue"]) == ("Moyen", "2026-11-05", "2027-05-05", False)
    assert all(x["membre"] != "0412-000318" for x in clients["conf"].get("/api/conformite/profils", **H).json())
    assert any(x["membre"] == "0412-000318" for x in clients["conf"].get("/api/conformite/profils?filtre=tous", **H).json())
    from noyau.bd import executer
    executer("update tiers set personne_exposee = true where id = %s", (k["tiersId"],))
    assert "niveau Élevé" in clients["conf"].post(f"/api/conformite/profils/{k['tiersId']}", {"niveau": "faible", "motif": "x", "donneesRevues": True}, **H).json()["message"]


def test_operations_atypiques(clients, journee):
    """Écart E09 : Instr. BCC 15, art. 31, 35, 36"""
    agent, chef, caisse = clients["agent"], clients["chef"], clients["caisse"]
    P = "?du=2026-01-01&au=2026-11-05"
    assert clients["conf"].get("/api/conformite/atypiques" + P, **H).json() == []                      # aucun critère fixé : rien n'est surveillé
    assert "au moins 2" in clients["conf"].post("/api/conformite/atypiques/criteres", {"nombreJour": 1}, **H).json()["message"]
    assert agent.post("/api/conformite/atypiques/criteres", {"montantUsd": 100}, **H).status_code == 403
    assert clients["conf"].post("/api/conformite/atypiques/criteres", {"montantUsd": "300", "nombreJour": 2}, **H).json() == {"montantUsd": 300.0, "montantEleveUsd": None, "nombreJour": 2, "reveilMois": None, "fractionnementUsd": None}
    for _ in range(2):    # 10 000 CDF, deux fois : petits montants, deux mouvements du compte dans la journée
        assert caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H).status_code == 200
    al = [x for x in clients["conf"].get("/api/conformite/atypiques" + P, **H).json() if x["compte"] == "0412-000318-02" and x["date"] == "2026-11-05"]
    assert len(al) == 2 and all("2 mouvements ou plus" in " ".join(x["criteres"]) for x in al)
    assert agent.get("/api/conformite/atypiques" + P, **H).status_code == 403
    assert "Analyse" in clients["conf"].post("/api/conformite/atypiques/analyses", {"cle": al[0]["cle"], "conclusion": "atypique"}, **H).json()["message"]
    assert "Seule une opération conclue atypique" in clients["conf"].post("/api/conformite/atypiques/declarations", {"cle": al[0]["cle"], "date": "2026-11-05", "reference": "R"}, **H).json()["message"]
    # Instr. BCC 15, art. 61, al. 3, et art. 63 : l'opération conclue atypique passe à l'examen renforcé (origine, destination, objet ; acteurs facultatifs)
    m = clients["conf"].post("/api/conformite/atypiques/analyses", {"cle": al[0]["cle"], "conclusion": "atypique", "analyse": "Dépôts fractionnés sans motif", "objet": "Épargne"}, **H).json()["message"]
    assert m == "À remplir (Instr. BCC 15, art. 61 et 63) : Origine des fonds, Destination des fonds."
    examen = {"origineFonds": "Vente de marchandises, non justifiée", "destinationFonds": "Retrait annoncé en espèces", "objet": "Épargne"}
    v = clients["conf"].post("/api/conformite/atypiques/analyses", {"cle": al[0]["cle"], "conclusion": "atypique", "analyse": "Dépôts fractionnés sans motif", **examen}, **H).json()
    assert (v["statut"], v["analysePar"], v["origineFonds"], v["acteurs"]) == ("atypique", "Ruth Ngoy", "Vente de marchandises, non justifiée", "")
    assert "déjà analysée" in clients["conf"].post("/api/conformite/atypiques/analyses", {"cle": al[0]["cle"], "conclusion": "justifiee", "analyse": "x"}, **H).json()["message"]
    d = clients["conf"].post("/api/conformite/atypiques/declarations", {"cle": al[0]["cle"], "date": "2026-11-05", "reference": "CENAREF-DOS-03"}, **H).json()
    assert d["declareLe"] == "2026-11-05"
    r = clients["conf"].get("/api/conformite/atypiques/rapport" + P, **H).json()
    assert [x["reference"] for x in r["operations"]] == ["CENAREF-DOS-03"]
    o = r["operations"][0]                                                                    # art. 62 : modalités de l'opération et examen renforcé
    assert {k: o[k] for k in examen} == examen and o["libelle"] and o["sens"] in ("C", "D") and "piece" in o
    assert all(x["statut"] != "a_analyser" for x in clients["conf"].get("/api/conformite/atypiques" + P + "&statut=analysee", **H).json())
    # P7 : fractionnement (deux dépôts de 10 000 CDF, chacun sous 5 USD, 7 USD et plus au total) ; parts sociales surveillées aussi (Instr. BCC 15, art. 36)
    clients["conf"].post("/api/conformite/atypiques/criteres", {"fractionnementUsd": "5"}, **H)
    al = [x for x in clients["conf"].get("/api/conformite/atypiques" + P + "&statut=", **H).json() if x["compte"] == "0412-000318-02" and x["date"] == "2026-11-05"]
    assert al and all("Fractionnement" in " ".join(x["criteres"]) for x in al if x["statut"] == "a_analyser"), al
    j = next(x for x in al if x["statut"] == "a_analyser")                                   # conclusion « justifiée » : pas d'examen renforcé
    v = clients["conf"].post("/api/conformite/atypiques/analyses", {"cle": j["cle"], "conclusion": "justifiee", "analyse": "Recettes de la boutique", "origineFonds": "x"}, **H).json()
    assert (v["statut"], v["origineFonds"], v["objet"]) == ("justifiee", "", "")
    clients["conf"].post("/api/conformite/atypiques/criteres", {"montantUsd": "0.01"}, **H)
    assert caisse.post("/api/guichet/parts", {"cle": cle(), "tiersId": T("0412-000318"), "sens": "achat", "nombre": 1, "coupures": {"1000": 4}}, **H).status_code == 200
    assert any(x["compte"] == "Parts sociales" for x in clients["conf"].get("/api/conformite/atypiques" + P + "&statut=", **H).json())


def test_atypique_donneur_ordre_et_analyse_ancienne(clients, journee):
    """Instr. BCC 15, art. 62 (identité du donneur d'ordre) et art. 36, 4e tiret (déclaration rapide) : registre T300"""
    from noyau.bd import executer
    caisse, conf = clients["caisse"], clients["conf"]
    P = "?du=2026-01-01&au=2026-11-05"
    conf.post("/api/conformite/atypiques/criteres", {"montantUsd": "0.01"}, **H)
    assert caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": "Ilunga Paul"},
                       **H).status_code == 200
    assert caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 2000000, "coupures": {"10000": 2}, "mandataire": ""},
                       **H).status_code == 200
    al = {x["montant"]: x for x in conf.get("/api/conformite/atypiques" + P, **H).json() if x["compte"] == "0412-000318-02" and x["date"] == "2026-11-05"}
    assert (al[1000000]["donneurOrdre"], al[2000000]["donneurOrdre"]) == ("Ilunga Paul", al[2000000]["client"])   # versé par un tiers ; par le titulaire
    # une analyse conclue atypique avant l'examen renforcé (sans origine, destination ni objet) se déclare encore à la CENAREF
    e, r = (int(x) for x in al[1000000]["cle"].split(":"))
    u = ident("select id from utilisateur where login = 'rngoy'")
    executer("""insert into analyse_atypique (institution_id, ecriture_id, rang, criteres, conclusion, justification, analyse_par, analyse_le, examen_exige)
                select institution_id, %s, %s, 'Montant', 'atypique', 'Versement par un tiers', %s, '2026-11-05', false from utilisateur where id = %s""", (e, r, u, u))
    d = conf.post("/api/conformite/atypiques/declarations", {"cle": al[1000000]["cle"], "date": "2026-11-05", "reference": "CENAREF-DOS-07"}, **H).json()
    assert (d["declareLe"], d["origineFonds"], d["donneurOrdre"]) == ("2026-11-05", "", "Ilunga Paul"), d
    rp = conf.get("/api/conformite/atypiques/rapport" + P, **H).json()["operations"]
    assert [(x["reference"], x["donneurOrdre"]) for x in rp] == [("CENAREF-DOS-07", "Ilunga Paul")]
    # une nouvelle analyse atypique sans examen renforcé reste refusée par la base
    e, r = (int(x) for x in al[2000000]["cle"].split(":"))
    with pytest.raises(Exception, match="analyse_atypique_examen_renforce"):
        executer("""insert into analyse_atypique (institution_id, ecriture_id, rang, criteres, conclusion, justification, analyse_par, analyse_le)
                    select institution_id, %s, %s, 'Montant', 'atypique', 'x', %s, '2026-11-05' from utilisateur where id = %s""", (e, r, u, u))


def test_gel_des_avoirs(clients, journee):
    """Écart E10 : loi 22/068 modifiée, art. 158 bis et 162 ; loi 22/069, art. 71 à 77"""
    agent, chef, caisse = clients["agent"], clients["chef"], clients["caisse"]
    d = {"membre": "0412-000318", "source": "conasafic", "decisionReference": "CONASAFIC/2026/014", "decisionLe": "2026-11-05", "motif": "Inscription sur la liste nationale"}
    assert agent.post("/api/conformite/gels", d, **H).status_code == 403
    assert "Référence de la décision" in clients["conf"].post("/api/conformite/gels", {**d, "decisionReference": ""}, **H).json()["message"]
    g = clients["conf"].post("/api/conformite/gels", d, **H).json()
    assert (g["client"], g["sourceLibelle"]) == ("Kalala Mbuyi Josée", "Liste nationale (CONASAFIC)")
    assert "déjà gelés" in clients["conf"].post("/api/conformite/gels", d, **H).json()["message"]
    r = caisse.post("/api/guichet/retraits", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}}, **H)
    assert r.status_code == 422 and "Avoirs gelés" in r.json()["message"]
    assert caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H).status_code == 200
    assert clients["conf"].post(f"/api/conformite/gels/{g['id']}/information", {"date": "2026-11-05", "reference": "CENAREF-GEL-02"}, **H).json()["informeLe"] == "2026-11-05"
    assert [x["id"] for x in clients["conf"].get("/api/conformite/gels", **H).json()] == [g["id"]]
    assert clients["conf"].post(f"/api/conformite/gels/{g['id']}/levee", {"date": "2026-11-05", "reference": "CONASAFIC/2026/020"}, **H).json()["levePar"] == "Ruth Ngoy"
    assert clients["conf"].get("/api/conformite/gels", **H).json() == []
    assert caisse.post("/api/guichet/retraits", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}}, **H).status_code == 200
    # A14 : la tentative sur des fonds gelés reste au journal de sécurité (loi 22/068, art. 162, al. 2)
    assert ident("select count(*) from journal_securite where evenement = 'fonds_geles' and utilisateur_id is not null") >= 1


def test_listes_de_gel(clients, journee):
    """A13 : liste de désignation importée, clients rapprochés, correspondance examinée (loi 22/068 modifiée, art. 158 bis, 161 bis, 168 bis)"""
    agent, chef = clients["agent"], clients["chef"]
    entete = "Nom;Autres noms;Date de naissance;N° de pièce;Référence de désignation;Date de désignation"
    csv = entete + "\nKALALA Josée Mbuyi;;15/01/1970;;CDi.001;01/11/2026\nPersonne Inconnue;;;;CDi.002;01/11/2026\n"
    d = {"source": "conasafic", "reference": "CONASAFIC/LN/2026/03", "publieLe": "2026-11-02", "contenu": csv}
    assert agent.post("/api/conformite/listes-gel", d, **H).status_code == 403
    assert "Colonnes attendues" in clients["conf"].post("/api/conformite/listes-gel", {**d, "contenu": "Nom,Prénom\nA,B"}, **H).json()["message"]
    r = clients["conf"].post("/api/conformite/listes-gel", d, **H).json()
    assert (r["lignes"], r["correspondances"]) == (2, 1), r
    l = clients["conf"].get("/api/conformite/listes-gel", **H).json()
    c = l["correspondances"][0]
    assert (c["membre"], c["statut"], c["designe"]) == ("0412-000318", "a_examiner", "KALALA Josée Mbuyi")
    # un nouvel enrôlement au même nom est rapproché tout de suite, et son visa attend l'examen
    t = agent.post("/api/tiers", {**FICHE, "nom": "Personne", "prenom": "Inconnue", "pieceType": "Passeport", "pieceNumero": "ZZ1"}, **H).json()
    r = chef.post(f"/api/tiers/{t['id']}/visa", {}, **H)
    assert r.status_code == 422 and "liste de gel" in r.json()["message"], r.content
    autre = next(x for x in clients["conf"].get("/api/conformite/listes-gel", **H).json()["correspondances"] if x["tiersId"] == t["id"])
    assert "Observation" in clients["conf"].post(f"/api/conformite/correspondances-gel/{autre['id']}", {"decision": "ecartee"}, **H).json()["message"]
    assert clients["conf"].post(f"/api/conformite/correspondances-gel/{autre['id']}", {"decision": "ecartee", "observation": "Homonyme : autre date de naissance"},
                     **H).json()["statut"] == "ecartee"
    # confirmer : les avoirs sont gelés sans délai (art. 158 bis)
    assert clients["conf"].post(f"/api/conformite/correspondances-gel/{c['id']}", {"decision": "confirmee"}, **H).json()["statut"] == "confirmee"
    g = clients["conf"].get("/api/conformite/gels", **H).json()
    assert [(x["membre"], x["decisionReference"]) for x in g] == [("0412-000318", "CDi.001")]


def test_reporting_lcb_mensuel(clients, journee):
    """A11 : reporting LCB-FT mensuel à la BCC (Instr. BCC 15, art. 95, b ; annexe DSIF, codes LAB) : cellules calculées, cellules saisies gardées"""
    chef, caisse = clients["chef"], clients["caisse"]
    assert caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-01"), "montant": 950000, "coupures": {"100": 95}, "mandataire": ""},
                       **H).status_code == 200   # 9 500 USD en espèces (au-delà, l'examen renforcé d'abord)
    r = clients["conf"].get("/api/conformite/reporting-mensuel?annee=2026&mois=11", **H).json()
    t = {x["cle"]: {l["code"]: l for l in x["lignes"]} for x in r["tableaux"]}
    assert [x["cle"] for x in r["tableaux"]] == ["dispositif", "localisation", "portefeuille", "produits", "canaux"]
    assert int(t["dispositif"]["LAB6"]["valeur"]) >= 1 and t["dispositif"]["LAB5"]["calcule"]
    assert int(t["produits"]["LAB10"]["valeur"]) >= 1 and int(t["portefeuille"]["LAB6"]["valeur"]) >= 1
    assert t["dispositif"]["LAB1"]["rubrique"] and t["dispositif"]["LAB19"]["valeur"] == ""
    assert "calculée" in clients["conf"].post("/api/conformite/reporting-mensuel", {"annee": 2026, "mois": 11, "saisies": {"dispositif:LAB5": "3"}}, **H).json()["message"]
    r = clients["conf"].post("/api/conformite/reporting-mensuel", {"annee": 2026, "mois": 11, "saisies": {"dispositif:LAB19": "4", "canaux:LAB1": "0"}}, **H).json()
    t = {x["cle"]: {l["code"]: l for l in x["lignes"]} for x in r["tableaux"]}
    assert (t["dispositif"]["LAB19"]["valeur"], t["canaux"]["LAB1"]["valeur"]) == ("4", "0")
    assert clients["agent"].post("/api/conformite/reporting-mensuel", {"annee": 2026, "mois": 11, "saisies": {}}, **H).status_code == 403


def test_attente_operation_soupconnee(clients, journee):
    """P9 : l'opération soupçonnée attend la déclaration (Instr. BCC 15, art. 36, 4e tiret) : mise en attente, puis déclaration qui libère ; le message
    du guichet ne révèle ni le soupçon ni la déclaration (loi 22/068, art. 37 et 93 ; registre T249)"""
    chef, caisse = clients["chef"], clients["caisse"]
    a = clients["conf"].post("/api/conformite/attentes", {"membre": "0412-000318", "motif": "Virements entrants sans lien avec l'activité"}, **H).json()
    assert "déjà en attente" in clients["conf"].post("/api/conformite/attentes", {"membre": "0412-000318", "motif": "x"}, **H).json()["message"]
    retrait = {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}}
    r = caisse.post("/api/guichet/retraits", retrait, **H); assert r.status_code == 422 and "autoriser par le responsable" in r.json()["message"], r.content
    assert not any(mot in r.json()["message"].lower() for mot in ("soupçon", "cenaref", "déclar", "conformité"))
    assert caisse.post("/api/guichet/depots", {**retrait, "cle": cle(), "mandataire": ""}, **H).status_code == 200      # l'entrée de fonds passe
    clients["conf"].post("/api/conformite/soupcons", {"nature": "operation", "description": "Virements", "personnes": "Kalala", "raisons": "Sans lien avec l'activité",
                                           "membre": "0412-000318", "transmiseLe": "2026-11-05", "moyen": "ecrit"}, **H)
    l = next(x for x in clients["conf"].get("/api/conformite/attentes", **H).json() if x["id"] == a["id"])
    assert l["leveeLe"] and "Déclaration de soupçon" in l["leveeMotif"], l
    assert caisse.post("/api/guichet/retraits", {**retrait, "cle": cle()}, **H).status_code == 200
    assert clients["agent"].post("/api/conformite/attentes", {"membre": "0412-000318", "motif": "x"}, **H).status_code == 403


def test_arrondi_des_contre_valeurs(clients, journee):
    """PCCI § 7.1 ; décision du porteur du 21/11/2026 (registre T37) : arrondir chaque ligne en devise peut laisser un centime entre débits et crédits
    en CDF ; il va au compte 474 « Compte d'ajustement », l'écriture n'est plus refusée. Un vrai déséquilibre reste refusé par la base."""
    import uuid
    from datetime import date
    from noyau.bd import executer, lignes, valeur
    from noyau.services import charger_utilisateur, journee_courante, nouvelle_piece, poster
    u = charger_utilisateur(valeur("select id from utilisateur where login = 'plumbala'"))
    j = journee_courante(u)
    executer("update cours_change set cours = 2847.35 where devise = 'USD'")
    def passer(montants):
        return poster(u, journal="OD", journee_id=j["id"], libelle="Essai d'arrondi", piece=nouvelle_piece(u, "OD", date.fromisoformat(j["date"])),
                      evenement="operation_comptable", cle=str(uuid.uuid4()), valide_par=u["id"],
                      lignes_ecr=[{"compte": "570", "sens": "D", "devise": "USD", "montant": sum(montants)}] +
                                 [{"compte": "330", "sens": "C", "devise": "USD", "montant": m} for m in montants])
    # 1,00 USD = 2 847,35 CDF ; deux fois 0,50 USD = deux fois 1 423,68 CDF : un centime de plus au crédit
    eid = passer([50, 50])
    executer("set constraints all immediate")                    # l'équilibre se vérifie en fin de transaction : on le vérifie ici
    ajust = lignes("""select c.numero, l.sens, trim(l.devise) as devise, l.montant_devise, l.montant_cdf from ligne_ecriture l join compte c on c.id = l.compte_id
                      where l.ecriture_id = %s order by l.rang""", (eid,))
    assert [x["sens"] for x in ajust] == ["D", "D", "C", "C"], ajust                          # débits d'abord, puis crédits (registre T242)
    assert ajust[1] == {"numero": "47400000", "sens": "D", "devise": "USD", "montant_devise": 0, "montant_cdf": 1}, ajust
    assert sum(x["montant_cdf"] if x["sens"] == "D" else -x["montant_cdf"] for x in ajust) == 0
    executer("set constraints all deferred")
    # sans écart, aucune ligne d'ajustement
    eid = passer([100])
    assert valeur("select count(*) from ligne_ecriture where ecriture_id = %s", (eid,)) == 2


def test_comptes_inactifs(clients, journee):
    """Écart E11 : loi 22/069, titre III, chap. Ier (dix ans ; lettre six mois avant)"""
    from noyau.bd import executer
    chef, agent = clients["chef"], clients["agent"]
    assert chef.get("/api/epargne/inactifs", **H).json() == []                         # comptes ouverts le 15/01/2026
    executer("update compte_depot set ouvert_le = '2016-12-01' where numero = '0412-000320-02'")   # sans opération depuis, hors reprise des soldes
    k = next(x for x in chef.get("/api/epargne/inactifs", **H).json() if x["compte"] == "0412-000320-02")
    assert (k["derniereOperation"], k["lettreDue"], k["echeance"], k["statut"]) == ("2016-12-01", "2026-06-01", "2026-12-01", "lettre")
    assert agent.get("/api/epargne/inactifs", **H).status_code == 403
    assert "accusé de réception" in chef.post(f"/api/epargne/inactifs/{k['compteId']}/lettre", {"date": "2026-11-05"}, **H).json()["message"]
    v = chef.post(f"/api/epargne/inactifs/{k['compteId']}/lettre", {"date": "2026-11-05", "reference": "AR-0001"}, **H).json()
    assert (v["statut"], v["referenceLettre"]) == ("lettre_envoyee", "AR-0001")
    assert chef.get(f"/api/epargne/inactifs/{k['compteId']}/lettre", **H).json()["compte"]["echeance"] == "2026-12-01"
    executer("update compte_depot set ouvert_le = '2016-04-01' where numero = '0412-000320-02'")
    assert next(x for x in chef.get("/api/epargne/inactifs", **H).json() if x["compte"] == "0412-000320-02")["statut"] == "a_cloturer"
    # une opération du titulaire fait sortir le compte de la liste
    assert clients["caisse"].post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000320-02"), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H).status_code == 200
    assert all(x["compte"] != "0412-000320-02" for x in chef.get("/api/epargne/inactifs", **H).json())
    # une écriture passée par l'institution (intérêts, frais de tenue : S128) n'est pas une opération « de la part de leurs titulaires » :
    # elle ne repousse pas les dix ans (loi 22/069, titre III, chap. Ier ; confrontation du 21/11/2026, E7)
    executer("""insert into calcul_periodique (institution_id, agence_id, type, exercice, mois, compte_depot_id, montant, devise, ecriture_id, passe_par)
                select e.institution_id, (select agence_id from utilisateur where id = e.saisi_par), 'interet_dav', 2026, row_number() over (order by e.id), %s, 100, 'CDF', e.id, e.saisi_par
                from ecriture e join journal jl on jl.id = e.journal_id
                where jl.type <> 'a_nouveaux' and exists (select 1 from ligne_ecriture l where l.ecriture_id = e.id and l.contrat_ref = %s)""",
             (C("0412-000320-02"), f"depot:{C('0412-000320-02')}"))
    assert any(x["compte"] == "0412-000320-02" for x in chef.get("/api/epargne/inactifs", **H).json())


def test_cloture_compte(clients, journee):
    """S70 (manuel p. 80, écran complété) : clôture à la demande, gratuite, solde nul (Instr. BCC 37, annexe ; registre S48-1) ;
    compte inactif depuis dix ans, lettre notée : solde aux avoirs en cours de prescription (PCCI 369), puis versé à la BCC (loi 22/069, titre III, chap. Ier)"""
    from noyau.bd import executer
    chef, agent, caisse = clients["chef"], clients["agent"], clients["caisse"]
    solde = lambda ref: ident("select coalesce(sum(case sens when 'C' then montant_devise else -montant_devise end), 0) from ligne_ecriture where contrat_ref = %s", (ref,))
    cdf = C("0412-000318-02")
    r = chef.post("/api/epargne/clotures", {"compteId": cdf}, **H); assert r.status_code == 422 and "encore un solde" in r.json()["message"]
    assert agent.post("/api/epargne/clotures", {"compteId": cdf}, **H).status_code == 403
    # Compte inactif : Lukusa, sans opération depuis le 01/04/2016 ; la lettre d'abord
    luk = C("0412-000320-02")
    executer("update compte_depot set ouvert_le = '2016-04-01' where id = %s", (luk,))
    r = chef.post("/api/epargne/clotures/inactifs", {"compteId": luk}, **H); assert r.status_code == 422 and "lettre" in r.json()["message"]
    assert chef.post(f"/api/epargne/inactifs/{luk}/lettre", {"date": "2026-05-01", "reference": "AR-0007"}, **H).status_code == 200
    s0 = solde(f"depot:{luk}")
    assert s0 > 0
    v = chef.post("/api/epargne/clotures/inactifs", {"compteId": luk}, **H).json()
    assert (v["motif"], v["solde"], v["verseeBccLe"]) == ("inactivite", s0, "")
    assert (solde(f"depot:{luk}"), solde(f"prescription:{luk}")) == (0, s0)
    assert all(x["compte"] != "0412-000320-02" for x in chef.get("/api/epargne/inactifs", **H).json())
    r = caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": luk, "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H)
    assert r.status_code == 422 and "clôturé" in r.json()["message"]                                # registre S70-6
    # Versement à la BCC depuis le compte de l'institution à la BCC
    bid = chef.post("/api/banques", {"code": "BCC", "libelle": "Banque Centrale du Congo", "compteLiaison": "56010000", "adresse": ""}, **H).json()["banques"][0]["id"]
    j = chef.get("/api/banques").json()["journaux"][0]["id"]
    assert chef.post("/api/banques/comptes", {"banqueId": bid, "compte": "56010003", "numeroBancaire": "BCC-CDF", "devise": "CDF", "journalId": j, "contactNom": "Service"}, **H).status_code == 200
    cb = next(c["id"] for c in chef.get("/api/banques").json()["comptes"] if c["numeroBancaire"] == "BCC-CDF")
    a = chef.get("/api/epargne/clotures/avoirs", **H).json()
    assert [x["compte"] for x in a] == ["0412-000320-02"]
    r = chef.post("/api/epargne/clotures/versement-bcc", {"ids": [a[0]["id"]], "compteBancaireId": cb}, **H); assert r.status_code == 422 and "Référence" in r.json()["message"]
    w = chef.post("/api/epargne/clotures/versement-bcc", {"ids": [a[0]["id"]], "compteBancaireId": cb, "reference": "BCC-2026-114"}, **H).json()
    assert (w["total"], w["avoirs"][0]["verseeBccLe"], w["avoirs"][0]["referenceBcc"]) == (s0, "2026-11-05", "BCC-2026-114")
    assert solde(f"prescription:{luk}") == 0
    r = chef.post("/api/epargne/clotures/versement-bcc", {"ids": [a[0]["id"]], "compteBancaireId": cb, "reference": "X"}, **H); assert r.status_code == 422
    # Clôture à la demande : un compte ouvert sans solde
    P = {"numero": 8, "code": "EPV", "famille": "EPARGNE", "libelle": "Épargne vacances", "devise": "USD", "soldeMinimum": 0, "nbMaxComptes": 1,
         "operer": True, "depotCheque": False, "caution": False, "nantissement": False, "calculerInteret": False, "soldeNegatif": False, "repartitionGroupe": False, "actif": True}
    assert chef.post("/api/produits-epargne", P, **H).status_code == 200
    pid = next(x["id"] for x in chef.get("/api/produits-epargne").json()["produits"] if x["code"] == "EPV")
    rn = agent.post("/api/epargne/comptes", {"cle": cle(), "tiersId": T("0412-000318"), "produitId": pid}, **H)
    assert rn.status_code == 200, rn.content
    neuf = rn.json()["id"]
    v = chef.post("/api/epargne/clotures", {"compteId": neuf, "observation": "Demande du client"}, **H).json()
    assert (v["motif"], v["solde"], v["observation"]) == ("demande", 0, "Demande du client")
    assert chef.post("/api/epargne/clotures", {"compteId": neuf}, **H).status_code == 422                 # déjà clos
    assert balance_equilibree(clients["compta"])


def test_blocage_compte_et_montant(clients, journee):
    """S71 (manuel p. 81) : bloquer un montant ou tout le compte, avec motif ; déblocage depuis l'historique (modèle S94) ; le disponible suit"""
    chef, agent, caisse = clients["chef"], clients["agent"], clients["caisse"]
    usd = C("0412-000318-01")
    e = chef.get(f"/api/epargne/blocages?compteId={usd}", **H).json()
    assert (e["montantBloque"], e["compteBloque"], e["historique"]) == (0, False, [])
    solde = e["solde"]
    def refus(corps):
        r = chef.post("/api/epargne/blocages", {"compteId": usd, **corps}, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    assert "Motif" in refus({"bloquerMontant": True, "montant": 1000})
    assert "Choisir" in refus({"motif": "x"})
    assert "épargne libre" in refus({"bloquerMontant": True, "montant": solde + 1, "motif": "Saisie"})
    assert agent.post("/api/epargne/blocages", {"compteId": usd, "bloquerMontant": True, "montant": 1000, "motif": "x"}, **H).status_code == 403
    e = chef.post("/api/epargne/blocages", {"compteId": usd, "bloquerMontant": True, "montant": 100000, "motif": "Litige"}, **H).json()
    assert (e["montantBloque"], e["epargneLibre"]) == (100000, solde - 100000)
    assert next(c for c in caisse.get(f"/api/tiers/{T('0412-000318')}/comptes").json() if c["id"] == usd)["disponible"] == solde - 100000
    e = chef.post("/api/epargne/blocages", {"compteId": usd, "bloquerCompte": True, "motif": "Décision de justice"}, **H).json()
    assert (e["compteBloque"], e["montantBloque"], e["epargneLibre"]) == (True, solde, 0)
    # Loi 18/019, art. 78, al. 3, 2° : les blocages se déclarent immédiatement à la BCC (CIP) ; en retard dès le lendemain sans déclaration
    from noyau.bd import executer
    ids = {b["action"]: b["id"] for b in e["historique"]}
    executer("update blocage set debut = '2026-11-04 10:00+01' where id = %s", (ids["Bloqué Montant"],))
    executer("update blocage set debut = '2026-11-05 10:00+01' where id = %s", (ids["Bloquer compte"],))
    cip = {x["objetId"]: x for x in chef.get("/api/conformite/cip?du=2026-11-01&au=2026-11-30", **H).json() if x["type"] == "saisie_blocage"}
    assert [(cip[i]["date"], cip[i]["echeance"], cip[i]["enRetard"], cip[i]["mesure"], cip[i]["compte"]) for i in (ids["Bloqué Montant"], ids["Bloquer compte"])] == \
        [("2026-11-04", "2026-11-04", True, "Litige", "0412-000318-01"), ("2026-11-05", "2026-11-05", False, "Décision de justice", "0412-000318-01")]
    r = caisse.post("/api/guichet/retraits", {"cle": cle(), "compteId": usd, "montant": 100, "coupures": {"1": 1}}, **H)
    assert r.status_code == 422 and "disponible" in r.json()["message"]
    assert "déjà bloqué" in refus({"bloquerCompte": True, "motif": "x"})
    tout = next(b for b in e["historique"] if b["action"] == "Bloquer compte")
    r = chef.post(f"/api/epargne/blocages/{tout['id']}/deblocage", {}, **H); assert r.status_code == 422 and "Motif" in r.json()["message"]
    e = chef.post(f"/api/epargne/blocages/{tout['id']}/deblocage", {"motif": "Mainlevée"}, **H).json()
    assert (e["compteBloque"], e["montantBloque"]) == (False, 100000)
    m = next(b for b in e["historique"] if b["action"] == "Bloqué Montant")
    e = chef.post(f"/api/epargne/blocages/{m['id']}/deblocage", {"motif": "Litige réglé"}, **H).json()
    assert (e["montantBloque"], e["montantDebloque"], e["epargneLibre"]) == (0, 100000, solde)
    assert [b["enCours"] for b in e["historique"]] == [False, False]


def test_saisie_arret(clients, journee):
    """Saisie-arrêt (PCCI, compte 36 : comptes frappés par une décision judiciaire ; 361 Comptes bloqués (Saisie arrêt) ; registre T245) : la somme saisie
    passe du compte du membre au 361, avec la référence de la décision ; la mainlevée la rend"""
    from noyau.bd import valeur
    chef, caisse = clients["chef"], clients["caisse"]
    usd = C("0412-000318-01")
    au_361 = lambda: valeur("""select coalesce(sum(case l.sens when 'C' then l.montant_devise else -l.montant_devise end), 0) from ligne_ecriture l join compte c on c.id = l.compte_id
                                where c.numero like '361%%'""")
    solde = chef.get(f"/api/epargne/blocages?compteId={usd}", **H).json()["solde"]
    r = chef.post("/api/epargne/blocages", {"compteId": usd, "saisieArret": True, "montant": 50000, "motif": "Créance civile"}, **H)
    assert r.status_code == 422 and "Référence de la décision" in r.json()["message"]
    r = chef.post("/api/epargne/blocages", {"compteId": usd, "saisieArret": True, "reference": "RC 1234", "montant": solde + 1, "motif": "Créance civile"}, **H)
    assert r.status_code == 422 and "épargne libre" in r.json()["message"]
    e = chef.post("/api/epargne/blocages", {"compteId": usd, "saisieArret": True, "reference": "RC 1234", "montant": 50000, "motif": "Créance civile"}, **H).json()
    assert (e["solde"], e["montantBloque"], e["epargneLibre"], au_361()) == (solde - 50000, 0, solde - 50000, 50000)
    s = next(b for b in e["historique"] if b["action"] == "Saisie-arrêt")
    assert (s["reference"], s["saisie"], s["enCours"], s["montant"]) == ("RC 1234", True, True, 50000)
    # Loi 18/019, art. 78, al. 3, 2° et 3° : saisie ou avis à tiers détenteur déclaré immédiatement à la BCC (CIP)
    from noyau.bd import executer
    executer("update blocage set debut = '2026-11-05 10:00+01' where id = %s", (s["id"],))
    x = next(x for x in chef.get("/api/conformite/cip?du=2026-11-01&au=2026-11-30", **H).json() if x["type"] == "saisie_blocage" and x["objetId"] == s["id"])
    assert (x["typeLibelle"], x["date"], x["echeance"], x["enRetard"], x["mesure"]) == ("Saisie, blocage ou avis à tiers détenteur", "2026-11-05", "2026-11-05", False, "RC 1234 : Créance civile")
    ev = [{"type": "saisie_blocage", "objetId": s["id"]}]
    assert "précède" in chef.post("/api/conformite/cip/declarations", {"evenements": ev, "date": "2026-11-04", "reference": "CIP-S1"}, **H).json()["message"]
    assert chef.post("/api/conformite/cip/declarations", {"evenements": ev, "date": "2026-11-05", "reference": "CIP-S1"}, **H).status_code == 200
    assert [x["reference"] for x in chef.get("/api/conformite/cip?du=2026-11-01&au=2026-11-30&statut=declare", **H).json() if x["type"] == "saisie_blocage"] == ["CIP-S1"]
    assert chef.post("/api/epargne/blocages", {"compteId": usd, "motif": "x"}, **H).json()["message"] == "Choisir Tout le compte, Un montant ou Saisie-arrêt ou avis à tiers détenteur."
    assert next(c for c in caisse.get(f"/api/tiers/{T('0412-000318')}/comptes").json() if c["id"] == usd)["disponible"] == solde - 50000
    e = chef.post(f"/api/epargne/blocages/{s['id']}/deblocage", {"motif": "Mainlevée du tribunal"}, **H).json()
    assert (e["solde"], e["epargneLibre"], au_361()) == (solde, solde, 0)
    assert balance_equilibree(clients["compta"])


def test_rapports_epargne(clients, journee):
    """S72 (manuel p. 82 à 84) : virements compte à compte, garanties, données de la recherche multicritère, indicateurs, comptes inactifs et dormants"""
    from noyau.bd import executer
    chef, agent, caisse = clients["chef"], clients["agent"], clients["caisse"]
    assert caisse.get("/api/epargne/rapports/virements?du=2026-01-01&au=2026-11-05", **H).status_code == 403
    assert agent.get("/api/epargne/rapports/virements?du=2026-01-01&au=2026-11-05", **H).json() == []
    # Un DAT constitué : le compte émetteur et le compte DAT bougent dans la même écriture (registre S72-1)
    P = {"numero": 6, "code": "DAT", "famille": "EPARGNE", "libelle": "Dépôt à terme", "devise": "CDF", "soldeMinimum": 0, "nbMaxComptes": 1,
         "operer": True, "depotCheque": False, "caution": False, "nantissement": False, "calculerInteret": True, "soldeNegatif": False, "repartitionGroupe": False, "actif": True, "tauxNegociable": True}
    assert chef.post("/api/produits-epargne", P, **H).status_code == 200
    pid = next(x["id"] for x in chef.get("/api/produits-epargne").json()["produits"] if x["code"] == "DAT")
    assert chef.post("/api/parametrage-epargne", {"onglet": "DAT", "produitId": pid, "compteLie": "340"}, **H).status_code == 200
    kalala, em = T("0412-000318"), C("0412-000318-02")
    cdat = agent.post("/api/epargne/comptes", {"cle": cle(), "tiersId": kalala, "produitId": pid}, **H).json()["id"]
    x = agent.post("/api/epargne/dat", {"cle": cle(), "produitId": pid, "tiersId": kalala, "compteEmetteurId": em, "compteDatId": cdat, "montant": 500000, "duree": 6,
                                        "tauxInteret": "5", "tauxPenalite": "1", "aEcheance": True, "dateDepot": "2026-11-05", "observation": "", "reconduction": False}, **H).json()
    assert chef.post(f"/api/epargne/dat/{x['id']}/validation", **H).status_code == 200
    v = agent.get("/api/epargne/rapports/virements?du=2026-11-05&au=2026-11-05", **H).json()
    assert sorted((l["compte"], l["debit"], l["credit"]) for l in v) == [("0412-000318-02", 500000, 0), (f"0412-000318-{6:02d}", 0, 500000)]
    assert agent.get("/api/epargne/rapports/garanties?du=2026-01-01&au=2026-11-05", **H).json() == []        # aucun crédit encore
    cs = {c["compte"]: c for c in agent.get("/api/epargne/rapports/comptes?du=2026-11-05&au=2026-11-05", **H).json()}
    assert cs["0412-000318-02"]["debits"] == 500000 and cs["0412-000318-02"]["operations"][0]["debit"] == 500000
    # Comptes dormants : dix ans sans opération (loi 22/069) ; inactifs : selon le nombre de jours
    executer("update compte_depot set ouvert_le = '2016-04-01' where numero = '0412-000320-02'")
    assert [c["compte"] for c in chef.get("/api/epargne/rapports/inactivite?date=2026-11-05", **H).json()] == ["0412-000320-02"]
    tous = chef.get("/api/epargne/rapports/inactivite?date=2026-11-05&jours=0&tous=true", **H).json()
    assert len(tous) >= 5 and next(c for c in tous if c["compte"] == "0412-000320-02")["jours"] == 3870
    assert chef.get("/api/epargne/rapports/inactivite?date=2026-11-05&jours=1", **H).json() != []
    ind = chef.get("/api/epargne/rapports/indicateurs?date=2026-11-05", **H).json()
    assert ind["annee"] == 2026 and sum(x["total"] for x in ind["comptesParSexe"]) >= 5 and ind["regroupementParSexe"] and ind["creditsEncours"] == []
    assert sum(x["parts"] for x in ind["partsSociales"]) > 0


def test_registre_des_membres(clients, journee):
    """Écart E12 : loi 002/2002, art. 67"""
    from noyau.bd import executer
    chef, agent, caisse = clients["chef"], clients["agent"], clients["caisse"]
    m = chef.get("/api/clients/registre-membres", **H).json()["membres"]
    assert [(x["rang"], x["numero"]) for x in m[:3]] == [(1, "0412-000318"), (2, "0412-000319"), (3, "0412-000320")]
    k = m[0]
    assert (k["nom"], k["prenom"], k["piece"], k["partsSouscrites"], k["partsLiberees"], k["admissionLe"]) == ("Kalala Mbuyi", "Josée", "Carte d'électeur n° 1-0412-0089", 2, 2, "2026-01-15")
    assert agent.get("/api/clients/registre-membres", **H).status_code == 200
    assert caisse.get("/api/clients/registre-membres", **H).status_code == 403
    executer("update institution set profil = 'societe_microfinance'")
    assert "propre aux coopératives" in chef.get("/api/clients/registre-membres", **H).json()["message"]


def test_conditions_de_banque(clients, journee):
    """Écart E15 : Instr. BCC 40, art. 2 à 6"""
    e = clients["chef"].get("/api/parametrage/conditions-banque", **H).json()
    assert e["date"] == "2026-11-05" and e["retenueInterets"] == 20
    assert {"EAV-CDF", "EAV-USD"} <= {p["code"] for p in e["epargne"]}
    f = next(x for x in e["frais"] if x["libelle"] == "Part sociale standard")
    assert (f["operation"], f["nature"], f["fondement"]) == ("ADHESION", "Montant", "Part sociale (loi 002/2002, art. 22, 2°)")
    assert f["part"] is True and all(not x["part"] for x in e["frais"] if x["libelle"] != "Part sociale standard")   # publiée à part (registre SP01-4)
    assert all("tauxInteret" in p for p in e["epargne"])                                                      # le taux, pas « Oui » ou « Non » (Instr. BCC 40, art. 2)
    # V021-1, V021-4 : taux du DAT, du produit, négociable ou non ; taux différé et fonds de solidarité des produits de crédit (Instr. BCC 40, art. 2 et 6 ; registre T358)
    chef = clients["chef"]
    for numero, code, negociable in ((6, "DAT6", True), (7, "DAT7", False)):
        assert chef.post("/api/produits-epargne", {"numero": numero, "code": code, "famille": "EPARGNE", "libelle": code, "devise": "CDF", "soldeMinimum": 0, "nbMaxComptes": 1,
                         "tauxInteret": "6", "operer": True, "depotCheque": False, "caution": False, "nantissement": False, "calculerInteret": True, "soldeNegatif": False,
                         "repartitionGroupe": False, "actif": True, "tauxNegociable": negociable}, **H).status_code == 200
    assert chef.post("/api/produits-credit", {**PRODUIT, "numero": "L001", "nom": "L001", "solidariteNature": "Taux", "solidariteValeur": 1, "solidariteDestination": "membre"}, **H).status_code == 200
    assert chef.post("/api/produits-credit", {**PRODUIT, "numero": "L002", "nom": "L002"}, **H).status_code == 200
    e = chef.get("/api/parametrage/conditions-banque", **H).json()
    d = {p["code"]: p["tauxNegociable"] for p in e["epargne"]}
    assert (d["DAT6"], d["DAT7"]) == (True, False)
    c = {p["nom"]: p for p in e["credit"]}
    assert c["L001"]["solidarite"] == {"nature": "Taux", "valeur": 1.0, "destination": "Rendu au membre"} and c["L001"]["tauxDiffere"] is not None
    assert c["L002"]["solidarite"]["valeur"] in (None, 0.0) and c["L002"]["solidarite"]["destination"] in ("", "Rendu au membre")
    # V021-2 : l'écran écrit l'opération en clair (enClair) ; le serveur ne renvoie que les codes connus de TYPES_OPERATION (registre T359)
    from noyau.frais import TYPES_OPERATION
    assert e["frais"] and {f["operation"] for f in e["frais"]} <= set(TYPES_OPERATION)
    assert chef.post("/api/parametrage/frais", {"libelle": "Inconnu", "typeOperation": "INCONNU"}, **H).json()["message"] == "Type d'opération inconnu."


def test_retenues_a_reverser(clients, journee):
    """Écart E16 : arrêté 008/2025, art. 2 (reversement au plus tard le 15 du mois suivant) ; loi 23/053, art. 120"""
    from noyau.bd import executer
    chef, agent, compta = clients["chef"], clients["agent"], clients["compta"]
    P = {"numero": 6, "code": "DAT", "famille": "EPARGNE", "libelle": "Dépôt à terme", "devise": "CDF", "soldeMinimum": 0, "nbMaxComptes": 1,
         "operer": True, "depotCheque": False, "caution": False, "nantissement": False, "calculerInteret": True, "soldeNegatif": False, "repartitionGroupe": False, "actif": True, "tauxNegociable": True}
    chef.post("/api/produits-epargne", P, **H)
    pid = next(x["id"] for x in chef.get("/api/produits-epargne").json()["produits"] if x["code"] == "DAT")
    chef.post("/api/parametrage-epargne", {"onglet": "DAT", "produitId": pid, "compteLie": "340"}, **H)
    kalala = T("0412-000318"); em = C("0412-000318-02")
    cdat = agent.post("/api/epargne/comptes", {"cle": cle(), "tiersId": kalala, "produitId": pid}, **H).json()["id"]
    x = agent.post("/api/epargne/dat", {"cle": cle(), "produitId": pid, "tiersId": kalala, "compteEmetteurId": em, "compteDatId": cdat, "montant": 1000000, "duree": 12,
                                         "tauxInteret": "7,5", "tauxPenalite": "2", "aEcheance": True, "dateDepot": "2026-08-07", "observation": "", "reconduction": False}, **H).json()
    chef.post(f"/api/epargne/dat/{x['id']}/validation", **H)
    assert chef.post(f"/api/epargne/dat/{x['id']}/rupture", {}, **H).json()["statut"] == "rompu"
    assert chef.get("/api/comptabilite/retenues?annee=2026&mois=11", **H).status_code == 403           # le chef n'a pas SF01
    e = compta.get("/api/comptabilite/retenues?annee=2026&mois=11", **H).json()
    assert (e["echeance"], e["statut"], e["totaux"]) == ("2026-12-15", "a_reverser", [{"devise": "CDF", "montant": 3699}])
    r = e["retenues"][0]
    assert (r["client"], r["certificat"], r["base"], r["taux"], r["retenue"]) == ("Kalala Mbuyi Josée", 1, 18493, 20.0, 3699)
    assert compta.get("/api/comptabilite/retenues?annee=2026&mois=10", **H).json()["statut"] == "aucune"
    assert "quittance" in compta.post("/api/comptabilite/retenues/reversements", {"annee": 2026, "mois": 11, "date": "2026-11-05"}, **H).json()["message"]
    v = compta.post("/api/comptabilite/retenues/reversements", {"annee": 2026, "mois": 11, "date": "2026-11-05", "reference": "DGI-Q-0042"}, **H).json()
    assert (v["statut"], v["reference"]) == ("reverse", "DGI-Q-0042")
    assert "déjà noté" in compta.post("/api/comptabilite/retenues/reversements", {"annee": 2026, "mois": 11, "date": "2026-11-05", "reference": "X"}, **H).json()["message"]
    assert agent.post("/api/comptabilite/retenues/reversements", {"annee": 2026, "mois": 11, "date": "2026-11-05", "reference": "X"}, **H).status_code == 403


def test_journal_de_securite(clients, journee):
    """Écart E17 : Instr. BCC 008, art. 16"""
    from noyau.bd import executer
    from noyau.fuseau import jour_agence
    chef, compta = clients["chef"], clients["compta"]
    jour = jour_agence().isoformat()       # le jour de l'agence, jamais le jour UTC : le journal range les événements au jour de l'agence (point 11.4)
    assert chef.post("/api/session", {"login": "inconnu"}, **H).status_code >= 400                  # identifiant inconnu : noté
    r = chef.get(f"/api/securite/journal?du={jour}&au={jour}", **H)
    assert r.status_code == 403                                                                      # aucun profil de départ n'a SA01
    connecter(chef, "jpmukendi")
    executer("insert into profil_droit (profil_id, droit_code) select id, 'SA01' from profil where code = 'comptable'")
    ev = compta.get(f"/api/securite/journal?du={jour}&au={jour}", **H).json()
    types = {x["evenement"] for x in ev}
    assert {"connexion", "connexion_impossible", "acces_refuse"} <= types
    assert any(x["login"] == "inconnu" and x["evenementLibelle"] == "Connexion impossible" for x in ev)
    assert all(x["evenement"] == "acces_refuse" for x in compta.get(f"/api/securite/journal?du={jour}&au={jour}&evenement=acces_refuse", **H).json())
    assert "Événement inconnu" in compta.get(f"/api/securite/journal?du={jour}&au={jour}&evenement=x", **H).json()["message"]


def test_client_mineur(clients, journee):
    """Écart E18 : Code de la famille, art. 219, 221, 289 ; loi 002/2002, art. 22"""
    from noyau.bd import executer
    agent, chef = clients["agent"], clients["chef"]
    def enroler(nom, naissance, piece):
        return agent.post("/api/tiers", {**FICHE, "nom": nom, "prenom": "Junior", "naissance": naissance, "pieceType": "Passeport", "pieceNumero": piece,
                                         "pieceExpire": "2031-01-01", "adresse": "Matete"}, **H).json()
    m = enroler("Ilunga", "2010-03-01", "OP-100001")
    r = chef.post(f"/api/tiers/{m['id']}/visa", {}, **H)
    assert r.status_code == 422 and "ne peut être admis comme membre" in r.json()["message"]
    v = chef.post(f"/api/tiers/{m['id']}/visa", {"emancipationReference": "TPE Matete RC 112/2026"}, **H).json()
    assert (v["statut"], v["emancipationReference"]) == ("actif", "TPE Matete RC 112/2026")
    d = enroler("Kabeya", "2008-11-05", "OP-100002")                       # dix-huit ans accomplis le jour du visa
    assert chef.post(f"/api/tiers/{d['id']}/visa", {}, **H).json()["statut"] == "actif"
    executer("update institution set profil = 'societe_microfinance'")
    k = enroler("Mbuyi", "2012-06-01", "OP-100003")
    assert "représentant légal" in chef.post(f"/api/tiers/{k['id']}/visa", {}, **H).json()["message"]
    # le représentant légal, identifié comme un client, avec les copies de sa pièce et de l'acte qui fonde son pouvoir (Instr. BCC 15, art. 12, al. 2, 16 et 29)
    pere = {**REP, "nom": "Mbuyi", "prenom": "Jean", "qualite": "Père", "pieceType": "Passeport", "pieceNumero": "OP-200300"}
    r = chef.post(f"/api/tiers/{k['id']}/visa", {"representantLegal": "Mbuyi Jean, père, passeport OP-200300"}, **H)
    assert r.status_code == 422 and "Représentant légal invalide" in r.json()["message"]
    r = chef.post(f"/api/tiers/{k['id']}/visa", {"representantLegal": {**pere, "copiePouvoir": ""}}, **H)
    assert r.status_code == 422 and "Représentant légal : copie du pouvoir de représentation à charger" in r.json()["message"]
    r = chef.post(f"/api/tiers/{k['id']}/visa", {"representantLegal": {**pere, "qualite": ""}}, **H)
    assert r.status_code == 422 and "qualité ou pouvoir" in r.json()["message"]
    # le représentant légal passe aussi au rapprochement des listes de gel, sous son rôle (loi 22/068, art. 158 bis, 4° ; registre T295)
    liste = "Nom;Autres noms;Date de naissance;N° de pièce;Référence de désignation;Date de désignation\nMBUYI Jean;;;;CDi.009;01/11/2026\n"
    assert clients["conf"].post("/api/conformite/listes-gel", {"source": "conasafic", "reference": "CONASAFIC/LN/2026/09", "publieLe": "2026-11-02", "contenu": liste},
                                **H).status_code == 200
    v = chef.post(f"/api/tiers/{k['id']}/visa", {"representantLegal": pere}, **H).json()
    assert (v["statut"], v["representantLegal"]) == ("actif", "Mbuyi Jean, Père")
    assert ident("select count(*) from representant where tiers_id = %s and role = 'representant_legal' and copie_piece is not null and copie_pouvoir is not null",
                 (k["id"],)) == 1
    c = [x["personne"] for x in clients["conf"].get("/api/conformite/listes-gel", **H).json()["correspondances"] if x["tiersId"] == k["id"]]
    assert c == ["Représentant légal : Mbuyi Jean"], c                    # le mineur lui-même (Mbuyi Junior) ne correspond pas


def test_retrait_mineur_representant(clients, journee):
    """V054-8 : le retrait d'un titulaire mineur non émancipé se paie à son représentant légal, enregistré au visa ; le paiement fait à un créancier
    incapable n'est point valable (Code civil, livre III, art. 139 ; Code de la famille, art. 219 et 221, al. 2 ; registre T382)"""
    from noyau.bd import executer
    caisse = clients["caisse"]
    k = T("0412-000318")
    retrait = lambda: caisse.post("/api/guichet/retraits", {"cle": cle(), "compteId": C("0412-000318-01"), "montant": 100000, "coupures": {"100": 10}}, **H)
    titulaire = retrait().json()["remisPar"]                               # majeur : le titulaire, comme avant
    assert titulaire and "représentant" not in titulaire
    executer("update tiers_personne set date_naissance = '2012-06-01' where tiers_id = %s", (k,))
    r = retrait()                                                         # mineur sans représentant enregistré : refusé
    assert r.status_code == 422 and "représentant légal" in r.json()["message"], r.content
    executer("update tiers set representant_legal = 'Mbuyi Jean, Père' where id = %s", (k,))
    assert retrait().json()["remisPar"] == "Mbuyi Jean, Père (représentant légal)"
    p = caisse.post("/api/guichet/parts", {"cle": cle(), "tiersId": k, "sens": "retrait", "nombre": 1, "coupures": {"1000": 4}}, **H)   # COOPEC : parts
    assert p.status_code == 200 and p.json()["remisPar"] == "Mbuyi Jean, Père (représentant légal)", p.content
    executer("update tiers set emancipation_reference = 'TPE Matete RC 112/2026' where id = %s", (k,))
    assert retrait().json()["remisPar"] == titulaire                     # émancipé : le titulaire


def test_retrait_deplace_mineur_representant(clients, journee):
    """V054-8 : le retrait déplacé (S116, payé en caisse S82) d'un titulaire mineur non émancipé se paie à son représentant légal, comme au guichet ;
    sans représentant enregistré, il est refusé (Code civil, livre III, art. 139 ; Code de la famille, art. 221, al. 2 ; registre T382)"""
    from noyau.bd import executer, valeur
    chef, compta, caisse = clients["chef"], clients["compta"], clients["caisse"]
    ag2 = valeur("insert into agence (institution_id, code, nom) select institution_id, '0413', 'Limete' from agence limit 1 returning id")
    tid = T("0412-000319")
    executer("update tiers set agence_id = %s where id = %s", (ag2, tid))
    num = ident("select numero from compte_depot where tiers_id = %s and trim(devise) = 'CDF' order by numero limit 1", (tid,))
    def retrait():
        o = compta.post(f"{OC}/deplacee", {"cle": cle(), "agenceId": ag2, "sens": "RETRAIT", "reference": "AV-9", "numeroClient": "0412-000319",
                                           "nom": "Mbuyi Paul", "numeroCompte": num, "montant": 1000000}, **H).json()
        assert chef.post(f"{OC}/{o['id']}/visa", **H).json()["statut"] == "visee"
        return o["id"]
    payer = lambda oid: caisse.post(f"/api/caisse/operations-compta/{oid}/validation", {"cle": cle(), "coupures": {"10000": 1}}, **H)
    remis = lambda oid: ident("select o.remis_par from operation o join operation_comptable c on c.operation_id = o.id where c.id = %s", (oid,))
    o1 = retrait()
    assert payer(o1).json()["statut"] == "payee" and remis(o1) == "Mbuyi Paul"              # majeur : la personne saisie, comme avant
    executer("update tiers_personne set date_naissance = '2012-06-01' where tiers_id = %s", (tid,))
    o2 = retrait()
    r = payer(o2)                                                                             # mineur sans représentant enregistré : refusé
    assert r.status_code == 422 and "représentant légal" in r.json()["message"], r.content
    assert ident("select statut from operation_comptable where id = %s", (o2,)) == "visee"
    executer("update tiers set representant_legal = 'Mbuyi Jean, Père' where id = %s", (tid,))
    assert payer(o2).json()["statut"] == "payee" and remis(o2) == "Mbuyi Jean, Père (représentant légal)"
    assert balance_equilibree(caisse)


def test_parts_a_rembourser_et_auxiliaires(clients, journee):
    """Écarts E19 (loi 002/2002, art. 27) et E20 (loi 002/2002, art. 23)"""
    from noyau.bd import executer
    agent, chef = clients["agent"], clients["chef"]
    executer("update tiers set statut = 'resilie', resilie_le = '2025-10-01' where numero = '0412-000320'")
    r = chef.get("/api/clients/registre-membres", **H).json()["aRembourser"]
    k = next(x for x in r if x["numero"] == "0412-000320")
    assert (k["parts"], k["sortieLe"], "echeance" in k) == (1, "2025-10-01", False)   # le délai suit les statuts (loi 002/2002, art. 22, 5°)
    assert chef.post(f"/api/clients/registre-membres/{k['tiersId']}/report", {"reference": "x", "date": "2026-09-20"}, **H).status_code in (404, 405)
    m = agent.post("/api/tiers", {**FICHE, "nom": "Tshibola", "prenom": "Junior", "naissance": "2011-05-01", "pieceType": "Passeport", "pieceNumero": "OP-100009",
                                  "pieceExpire": "2031-01-01", "adresse": "Matete"}, **H).json()
    assert "statuts le prévoient" in chef.post(f"/api/tiers/{m['id']}/visa", {"auxiliaire": True}, **H).json()["message"]
    executer("update institution set membres_auxiliaires = 'Statuts, art. 12'")
    assert "représentant légal" in chef.post(f"/api/tiers/{m['id']}/visa", {"auxiliaire": True}, **H).json()["message"]
    v = chef.post(f"/api/tiers/{m['id']}/visa", {"auxiliaire": True, "representantLegal": {**REP, "nom": "Tshibola", "prenom": "Marie", "qualite": "Mère",
                                                                                          "pieceType": "Carte d'électeur", "pieceNumero": "1-0412-0555"}}, **H).json()
    assert (v["statut"], v["auxiliaire"]) == ("actif", True)
    assert next(x for x in chef.get("/api/clients/registre-membres", **H).json()["membres"] if x["numero"] == v["numero"])["categorie"] == "Auxiliaire"


def test_options_du_produit_au_guichet(clients, journee):
    """Registre S74-5 : solde minimum, retrait maximum par jour, Opérer sur compte, Dépôt de chèque (S27, p. 40)"""
    from noyau.bd import executer
    caisse = clients["caisse"]
    cpt = C("0412-000318-02")
    dep = lambda: caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": cpt, "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H)
    ret = lambda: caisse.post("/api/guichet/retraits", {"cle": cle(), "compteId": cpt, "montant": 1000000, "coupures": {"10000": 1}}, **H)
    for _ in range(3):
        assert dep().status_code == 200
    executer("update produit_epargne set retrait_max_jour = 1500000 where code = 'EAV-CDF'")
    assert ret().status_code == 200
    r = ret()
    assert r.status_code == 422 and "Retrait maximum par jour du produit : 15 000 CDF ; déjà retiré ce jour : 10 000 CDF" in r.json()["message"]
    executer("update produit_epargne set retrait_max_jour = null where code = 'EAV-CDF'")
    solde = ident("select sum(case sens when 'C' then montant_devise else -montant_devise end) from ligne_ecriture where contrat_ref = %s", (f"depot:{cpt}",))
    executer("update produit_epargne set solde_minimum = %s where code = 'EAV-CDF'", (solde - 500000,))
    r = ret()
    assert r.status_code == 422 and "solde minimum du produit compris" in r.json()["message"]
    executer("update produit_epargne set solde_minimum = 0, operer_compte = false where code = 'EAV-CDF'")
    r = dep()
    assert r.status_code == 422 and "Opérer sur compte = Non" in r.json()["message"]
    assert "Opérer sur compte = Non" in ret().json()["message"]


def test_adhesion_compte_en_usd(clients, journee):
    """Registre S73-1 : frais et parts en CDF, premier dépôt dans la devise du compte, un billetage par devise (T12)"""
    caisse, chef, agent = clients["caisse"], clients["chef"], clients["agent"]
    t = agent.post("/api/tiers", {**FICHE, "produitCode": "EAV-USD", "nom": "Kabongo", "prenom": "Ruth", "pieceType": "Passeport", "pieceNumero": "OP-300001",
                                  "pieceExpire": "2031-01-01", "adresse": "Matete"}, **H).json()
    assert chef.post(f"/api/tiers/{t['id']}/visa", **H).status_code == 200
    corps = {"cle": cle(), "tiersId": t["id"], "parts": 1, "depot": 10000, "coupures": {"1000": 4}}
    assert "billetage" in caisse.post("/api/guichet/adhesions", corps, **H).json()["message"]          # 100 USD sans billetage en USD
    o = caisse.post("/api/guichet/adhesions", {**corps, "coupuresDepot": {"100": 1}}, **H).json()
    assert (o["devise"], o["montant"]) == ("CDF", 400000)
    assert [(c["devise"], c["solde"]) for c in caisse.get(f"/api/tiers/{t['id']}/comptes").json()] == [("USD", 10000)]
    assert caisse.get(f"/api/tiers/{t['id']}/parts").json() == 1
    assert ident("select count(*) from operation where tiers_id = %s and type = 'depot' and trim(devise) = 'USD' and montant = 10000", (t["id"],)) == 1


def test_solde_negatif_seulement_compte_courant(clients):
    """Registre S27-4, S74-6 : PCCI, compte 33 ; Instr. BCC 003, art. 7"""
    chef = clients["chef"]; connecter(chef, "jpmukendi")
    P = {"numero": 7, "code": "CC", "famille": "EPARGNE", "libelle": "Compte courant", "devise": "CDF", "soldeMinimum": 0, "nbMaxComptes": 1,
         "operer": True, "depotCheque": True, "caution": False, "nantissement": False, "calculerInteret": False, "soldeNegatif": False, "repartitionGroupe": False, "actif": True}
    r = chef.post("/api/produits-epargne", {**P, "soldeNegatif": True}, **H)
    assert r.status_code == 422 and "seulement pour un compte courant" in r.json()["message"]
    assert chef.post("/api/produits-epargne", P, **H).status_code == 200
    pid = next(x["id"] for x in chef.get("/api/produits-epargne").json()["produits"] if x["code"] == "CC")
    assert chef.post("/api/parametrage-epargne", {"onglet": "Courant", "produitId": pid, "compteLie": "331"}, **H).status_code == 200
    assert chef.post(f"/api/produits-epargne/{pid}", {**P, "soldeNegatif": True}, **H).status_code == 200
    r = chef.post("/api/parametrage-epargne", {"onglet": "Epargne", "produitId": pid, "compteLie": "330"}, **H)
    assert r.status_code == 422 and "il se range seulement en Courant" in r.json()["message"]


def test_convention_et_admission(clients, journee):
    """Écart E04 : convention de compte (loi 22/069, titre III) ; écart E05 : admission par le Conseil d'Administration (loi 002/2002, art. 22, 6°)"""
    from noyau.bd import executer
    agent, chef = clients["agent"], clients["chef"]
    cv = agent.get(f"/api/epargne/comptes/{C('0412-000318-02')}/convention", **H).json()
    assert (cv["compte"]["numero"], cv["client"]["numero"], cv["coopec"]) == ("0412-000318-02", "0412-000318", True)
    t = agent.post("/api/tiers", {**FICHE, "nom": "Ngoy", "postnom": "Mwamba", "prenom": "Anne", "naissance": "1988-06-01", "pieceType": "Carte d'électeur",
                                  "pieceNumero": "1-0412-0777", "pieceExpire": "2031-01-01", "adresse": "Matete"}, **H).json()
    executer("update institution set delegation_admission = null")
    r = chef.post(f"/api/tiers/{t['id']}/visa", **H)
    assert r.status_code == 422 and "décision du Conseil d'Administration" in r.json()["message"]
    v = chef.post(f"/api/tiers/{t['id']}/visa", {"admissionLe": "2026-11-04", "admissionReference": "PV CA n° 12/2026"}, **H).json()
    assert (v["statut"], v["admissionLe"], v["admissionReference"]) == ("actif", "2026-11-04", "PV CA n° 12/2026")


def test_centrale_incidents(clients, journee):
    """Écart E06 : Instr. BCC 52, art. 10, 13, 15"""
    agent, chef = clients["agent"], clients["chef"]
    t = agent.post("/api/tiers", {**FICHE, "nom": "Kasa", "postnom": "Lufu", "prenom": "Rita", "naissance": "1993-07-01", "pieceType": "Carte d'électeur",
                                  "pieceNumero": "1-0412-0666", "pieceExpire": "2031-01-01", "adresse": "Matete"}, **H).json()
    connecter(clients["caisse"], "engalula")
    assert clients["caisse"].get("/api/conformite/cip?du=2026-01-01&au=2026-12-31", **H).status_code == 403   # la caissière n'a pas les Centrales de la BCC
    assert chef.post(f"/api/tiers/{t['id']}/visa", **H).status_code == 200
    l = chef.get("/api/conformite/cip?du=2026-11-01&au=2026-11-30&statut=a_declarer", **H).json()
    nc = next(e for e in l if e["type"] == "nouveau_client" and e["tiersId"] == t["id"])
    assert (nc["date"], nc["echeance"], nc["icu"]) == ("2026-11-05", "2026-11-09", "")
    ev = [{"type": nc["type"], "objetId": nc["objetId"]}]
    assert "précède" in chef.post("/api/conformite/cip/declarations", {"evenements": ev, "date": "2026-11-04", "reference": "CIP-1"}, **H).json()["message"]
    assert chef.post("/api/conformite/cip/declarations", {"evenements": ev, "date": "2026-11-05", "reference": "CIP-1"}, **H).status_code == 200
    assert "déjà déclaré" in chef.post("/api/conformite/cip/declarations", {"evenements": ev, "date": "2026-11-05", "reference": "CIP-2"}, **H).json()["message"]
    assert [(e["membre"], e["reference"]) for e in chef.get("/api/conformite/cip?du=2026-11-01&au=2026-11-30&statut=declare", **H).json()] == [(t["numero"], "CIP-1")]
    assert clients["agent"].post(f"/api/conformite/cip/icu/{t['id']}", {"icu": "ICU-0001"}, **H).status_code == 200   # dans la fiche du membre (S46)
    assert "déjà noté" in clients["agent"].post(f"/api/conformite/cip/icu/{T('0412-000318')}", {"icu": "ICU-0001"}, **H).json()["message"]
    # Registre E06-2 (Instr. BCC 52, art. 13) : la consultation préalable du SRCC se note pour une ouverture de compte, avec la trace de la réponse
    tous = chef.get("/api/conformite/cip?du=2000-01-01&au=2026-11-30", **H).json()
    oc = next(e for e in tous if e["type"] == "ouverture_compte")
    assert (oc["consulteLe"], oc["reponseSrcc"]) == ("", "")
    noter = lambda corps: chef.post("/api/conformite/cip/consultations", corps, **H)
    assert "À remplir" in noter({"compteId": oc["objetId"], "date": oc["date"], "reference": ""}).json()["message"]
    assert "précède l'ouverture" in noter({"compteId": oc["objetId"], "date": "2026-11-30", "reference": "SRCC-77"}).json()["message"]
    assert noter({"compteId": 999999, "date": oc["date"], "reference": "SRCC-77"}).json()["message"] == "Compte inconnu."
    assert noter({"compteId": oc["objetId"], "date": oc["date"], "reference": "SRCC-77"}).json()["reponseSrcc"] == "SRCC-77"
    assert "déjà notée" in noter({"compteId": oc["objetId"], "date": oc["date"], "reference": "SRCC-78"}).json()["message"]
    relu = next(e for e in chef.get("/api/conformite/cip?du=2000-01-01&au=2026-11-30", **H).json() if e["type"] == "ouverture_compte" and e["objetId"] == oc["objetId"])
    assert (relu["consulteLe"], relu["reponseSrcc"]) == (oc["date"], "SRCC-77")
    assert clients["caisse"].post("/api/conformite/cip/consultations", {"compteId": oc["objetId"], "date": oc["date"], "reference": "X"}, **H).status_code == 403
    # Les jours fériés de l'institution sortent de l'échéance : jeudi 5, vendredi 6 férié, donc mardi 10
    from datetime import date as _d
    from noyau.cip import echeance as _ech
    assert _ech(_d(2026, 11, 5)) == _d(2026, 11, 9) and _ech(_d(2026, 11, 5), frozenset({_d(2026, 11, 6)})) == _d(2026, 11, 10)
    # Incident de paiement et sa régularisation (Instr. BCC 52, art. 10, 11 et 17) ; le compte d'abord au SRCC (art. 20)
    usd = C("0412-000318-01")
    i = chef.post("/api/conformite/incidents", {"type": "incident_paiement", "description": "Avis de prélèvement falsifié", "compteId": usd, "instrument": "avis_prelevement",
                                                 "instrumentReference": "AP-2026-090", "motif": "instrument_irregulier", "constateLe": "2026-11-05"}, **H).json()["incidents"][0]
    chef.post(f"/api/conformite/incidents/{i['id']}/traitement", {"traitement": "Prélèvement rejeté", "regularise": True}, **H)
    l = {x["type"]: x for x in chef.get("/api/conformite/cip?du=2026-11-01&au=2026-11-30", **H).json() if x["objetId"] == i["id"]}
    assert [(k, l[k]["typeLibelle"], l[k]["date"], l[k]["echeance"], l[k]["compte"]) for k in ("incident_paiement", "regularisation_incident")] == \
        [("incident_paiement", "Incident de paiement", "2026-11-05", "2026-11-09", "0412-000318-01"),
         ("regularisation_incident", "Régularisation d'un incident de paiement", "2026-11-05", "2026-11-09", "0412-000318-01")]
    ev = [{"type": "incident_paiement", "objetId": i["id"]}]
    r = chef.post("/api/conformite/cip/declarations", {"evenements": ev, "date": "2026-11-05", "reference": "CIP-I1"}, **H)
    assert r.status_code == 422 and r.json()["message"] == "Compte 0412-000318-01 : déclarer d'abord son ouverture au SRCC (Instr. BCC 52, art. 20)."
    # Art. 14 : la déclaration d'ouverture contient le RIB du compte ; refusée tant qu'il est incomplet (registre T363)
    declarer_ouv = lambda: chef.post("/api/conformite/cip/declarations", {"evenements": [{"type": "ouverture_compte", "objetId": usd}], "date": "2026-11-05",
                                                                          "reference": "SRCC-1"}, **H)
    RIB_INCOMPLET = ("Compte 0412-000318-01 : RIB incomplet, remplir le Code établissement (BCC) dans Info société et le Code agence (RIB) de l'agence "
                     "(Instr. BCC 52, art. 14 ; Instr. BCC 28, annexe).")
    r = declarer_ouv()
    assert r.status_code == 422 and r.json()["message"] == RIB_INCOMPLET
    # Art. 14 : la ligne d'un compte porte l'identité du titulaire, le type, la nature, le RIB (Instr. BCC 28, annexe), la devise et le statut du compte
    soc = chef.get("/api/societe", **H).json()["institution"]
    lu = lambda: next(x for x in chef.get("/api/conformite/cip?du=2000-01-01&au=2026-11-30", **H).json() if x["type"] == "ouverture_compte" and x["objetId"] == usd)
    assert soc["codeEtablissement"] == "" and lu()["rib"] == ""                     # code établissement absent : pas de RIB
    assert chef.post("/api/societe", {**soc, "codeEtablissement": "123456"}, **H).json()["message"] == "Code établissement (BCC) : cinq chiffres au plus (Instr. BCC 28, annexe)."
    assert chef.post("/api/societe", {**soc, "codeEtablissement": "123"}, **H).status_code == 200
    x = lu()
    assert [x[k] for k in ("genre", "dateNaissance", "lieuNaissance", "adresse", "formeJuridique", "typeCompte", "natureCompte", "devise", "statutCompte")] == \
        ["Féminin", "", "", "Matete, quartier Kinsaku", "", "Compte d'épargne", "Compte individuel", "USD", "Ouvert"]
    assert x["rib"] == ""                                                           # code agence du RIB pas encore attribué (registre T362)
    nk = next(e for e in chef.get("/api/conformite/cip?du=2026-11-01&au=2026-11-30", **H).json() if e["type"] == "nouveau_client" and e["tiersId"] == t["id"])
    assert [nk[k] for k in ("dateNaissance", "lieuNaissance", "typeCompte", "natureCompte", "rib", "statutCompte")] == ["1993-07-01", "Kinshasa", "", "", "", ""]
    r = declarer_ouv()
    assert r.status_code == 422 and r.json()["message"] == RIB_INCOMPLET            # le code agence manque encore
    a = chef.get("/api/societe", **H).json()["agences"][0]
    assert chef.post(f"/api/societe/agences/{a['id']}", {**a, "codeRib": "00412"}, **H).status_code == 200
    assert declarer_ouv().status_code == 200 and len(lu()["rib"]) == 23
    assert chef.post("/api/conformite/cip/declarations", {"evenements": ev + [{"type": "regularisation_incident", "objetId": i["id"]}], "date": "2026-11-05",
                                                         "reference": "CIP-I1"}, **H).status_code == 200


def test_coordonnees_bancaires(clients, journee):
    """Instr. BCC 28, annexe (registres T362 et T363) : code agence du RIB, cinq chiffres attribués par l'institution, sur la page Agence (§ 1 et 6) ;
    numéro de compte de onze chiffres attribué à l'ouverture (§ 1 et 7) ; RIB de 23 chiffres, clé 97 - (100 x N modulo 97) (§ 2 et 4), porté par
    la déclaration du compte au SRCC (Instr. BCC 52, art. 14)"""
    from noyau.bd import valeur
    from noyau.cip import rib
    chef = clients["chef"]
    assert rib("123", "00412", "00000000318") == "00123004120000000031858" and int("00123004120000000031858") % 97 == 0
    assert [rib("", "00412", "00000000318"), rib("123", "", "00000000318"), rib("123", "412", "00000000318"), rib("123", "00412", "0412-000318")] == ["", "", "", ""]
    # Numéro de compte du RIB : onze chiffres tirés de l'identifiant, attribués à l'ouverture ; le numéro de Microfina++ (S17) ne change pas
    usd = C("0412-000318-01")
    assert valeur("select numero_rib from compte_depot where id = %s", (usd,)) == str(usd).zfill(11)
    assert valeur("select count(*) from compte_depot where numero_rib <> lpad(id::text, 11, '0')") == 0
    # Code agence du RIB : cinq chiffres, un par agence ; vide permis (pas encore attribué)
    soc = chef.get("/api/societe", **H).json()
    a = soc["agences"][0]
    assert a["codeRib"] == ""
    r = chef.post(f"/api/societe/agences/{a['id']}", {**a, "codeRib": "412"}, **H)
    assert r.status_code == 422 and r.json()["message"] == "Code agence (RIB) : cinq chiffres (Instr. BCC 28, annexe)."
    r = chef.post(f"/api/societe/agences/{a['id']}", {**a, "codeRib": "00412"}, **H)
    assert r.status_code == 200, r.content
    assert next(x for x in r.json()["agences"] if x["id"] == a["id"])["codeRib"] == "00412"
    lemba = {"code": "0413", "nom": "Lemba", "autorisationReference": "BCC/DSIF/2026/41", "autorisationLe": "2026-10-01", "fuseau": "Africa/Kinshasa", **ADRESSE_KIN}
    r = chef.post("/api/societe/agences", {**lemba, "codeRib": "00412"}, **H)
    assert r.status_code == 422 and r.json()["message"] == "Ce Code agence (RIB) existe déjà."
    assert chef.post("/api/societe/agences", {**lemba, "codeRib": ""}, **H).status_code == 200
    # Déclaration au SRCC : vide sans code établissement ; puis 23 chiffres, reste nul par 97 ; rien pour un événement sans compte
    lu = lambda t: [e for e in chef.get("/api/conformite/cip?du=2000-01-01&au=2026-11-30", **H).json() if e["type"] == t]
    assert next(e for e in lu("ouverture_compte") if e["objetId"] == usd)["rib"] == ""
    assert chef.post("/api/societe", {**soc["institution"], "codeEtablissement": "123"}, **H).status_code == 200
    x = next(e for e in lu("ouverture_compte") if e["objetId"] == usd)["rib"]
    assert x == rib("123", "00412", str(usd).zfill(11)) and len(x) == 23 and x.startswith("0012300412") and int(x) % 97 == 0
    assert {e["rib"] for e in lu("nouveau_client")} == {""}
    # Instr. BCC 52, art. 16 : avant toute déclaration d'ouverture au SRCC, les deux codes se changent ; ensuite ils ne changent plus (registres T292 et T362)
    a = next(x for x in chef.get("/api/societe", **H).json()["agences"] if x["id"] == a["id"])
    agence = lambda code: chef.post(f"/api/societe/agences/{a['id']}", {**a, "codeRib": code}, **H)
    etablissement = lambda code: chef.post("/api/societe", {**chef.get("/api/societe", **H).json()["institution"], "codeEtablissement": code}, **H)
    assert agence("00414").status_code == 200 and agence("00412").status_code == 200
    assert etablissement("124").status_code == 200 and etablissement("123").status_code == 200
    assert chef.post("/api/conformite/cip/declarations", {"evenements": [{"type": "ouverture_compte", "objetId": usd}], "date": "2026-11-05", "reference": "SRCC-1"},
                     **H).status_code == 200
    r = agence("00414")
    assert r.status_code == 422 and r.json()["message"] == \
        "Des comptes de cette agence sont déclarés au SRCC : leur RIB porte ce code agence, il ne change plus (Instr. BCC 52, art. 16)."
    r = etablissement("124")
    assert r.status_code == 422 and r.json()["message"] == \
        "Des comptes sont déclarés au SRCC : leur RIB porte ce code établissement, il ne change plus (Instr. BCC 52, art. 16)."
    assert agence("00412").status_code == 200 and etablissement("123").status_code == 200        # inchangés : permis
    l = next(x for x in chef.get("/api/societe", **H).json()["agences"] if x["code"] == "0413")     # Lemba : aucun compte déclaré
    assert chef.post(f"/api/societe/agences/{l['id']}", {**l, "codeRib": "00415"}, **H).status_code == 200
    assert chef.post(f"/api/societe/agences/{l['id']}", {**l, "codeRib": "00416"}, **H).status_code == 200


def test_index_bcc_comptes_ouverts(clients, journee):
    """Choix du porteur (registre T396) : la personne mise à l'index par la BCC garde dépôts et retraits de son épargne (Code civil, livre III, art. 508),
    mais n'ordonne plus de virement et ne place plus de nouveau dépôt à terme (Instr. BCC 13, art. 7)"""
    agent, compta, chef = clients["agent"], clients["compta"], clients["chef"]
    kalala, autre = T("0412-000318"), T("0412-000319")
    assert agent.post("/api/credit/liste-rouge/ajout", {"tiersId": kalala, "motif": "Mise à l'index", "referenceBcc": "BCC/MI/2026/40", "requerantInstitution": True},
                      **H).status_code == 200
    comptes = lambda tid: compta.get(f"{OC}/comptes/{tid}", **H).json()
    k = next(x for x in comptes(kalala) if x["devise"] == "CDF" and x["famille"] == "EPARGNE")
    r = next(x for x in comptes(autre) if x["devise"] == "CDF")
    cc = {"cle": cle(), "onglet": "dav", "emetteurId": k["id"], "recepteurId": r["id"], "montant": 2000, "ordreClient": "Ordre du 05/11/2026"}
    x = compta.post(f"{OC}/compte-a-compte", cc, **H)
    assert x.status_code == 422 and x.json()["message"].startswith("Mise à l'index de la BCC (décision BCC/MI/2026/40) : virement refusé"), x.content
    v = {"cle": cle(), "type": "prelevement", "date": "2026-11-05", "compteDepotId": k["id"], "ordreClient": "Clause 4", "lignes": [{"compte": "72700000", "libelle": "Commission", "montant": 500}]}
    assert "prélèvement refusé" in compta.post(f"{OC}/virement", v, **H).json()["message"]
    assert compta.post(f"{OC}/compte-a-compte", {**cc, "cle": cle(), "emetteurId": r["id"], "recepteurId": k["id"]}, **H).status_code == 200   # il reçoit encore
    P = {"numero": 6, "code": "DAT", "famille": "EPARGNE", "libelle": "Dépôt à terme", "devise": "CDF", "soldeMinimum": 0, "nbMaxComptes": 2, "tauxInteret": "6",
         "operer": True, "depotCheque": False, "caution": False, "nantissement": False, "calculerInteret": True, "soldeNegatif": False, "repartitionGroupe": False, "actif": True, "tauxNegociable": True}
    assert chef.post("/api/produits-epargne", P, **H).status_code == 200
    pid = next(x["id"] for x in chef.get("/api/produits-epargne").json()["produits"] if x["code"] == "DAT")
    assert chef.post("/api/parametrage-epargne", {"onglet": "DAT", "produitId": pid, "compteLie": "340"}, **H).status_code == 200
    d = agent.post("/api/epargne/dat", {"cle": cle(), "produitId": pid, "tiersId": kalala, "compteEmetteurId": C("0412-000318-02"), "montant": 1000000,
                                        "duree": 12, "tauxPenalite": "2", "aEcheance": True, "dateDepot": "2026-11-05", "observation": "", "reconduction": False}, **H)
    assert d.status_code == 422 and "nouveau dépôt à terme refusé" in d.json()["message"], d.content


def test_interdiction_judiciaire(clients, journee):
    """Loi 18/019, art. 91 : l'interdiction judiciaire, notée sur la fiche (S46), interdit d'établir un ordre de virement ou une autorisation de prélèvement,
    pour deux à cinq ans, jusqu'à la mainlevée ; Instr. BCC 52, art. 10 : sa notification et sa levée vont à la CIP endéans deux jours ouvrables"""
    agent, compta, chef = clients["agent"], clients["compta"], clients["chef"]
    kalala, autre = T("0412-000318"), T("0412-000319")
    I = f"/api/conformite/cip/interdictions/{kalala}"
    def refus(c, route, corps):
        r = c.post(route, corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    b = {"prononceeLe": "2026-10-20", "dureeAns": 3, "reference": "RP 145/2026"}
    assert refus(agent, I, {}) == "À remplir : Interdiction judiciaire prononcée le, Durée (ans), Référence."
    assert "de deux à cinq ans" in refus(agent, I, {**b, "dureeAns": 1}) and "de deux à cinq ans" in refus(agent, I, {**b, "dureeAns": 6})
    assert "journée ouverte" in refus(agent, I, {**b, "prononceeLe": "2026-11-06"})
    assert clients["caisse"].post(I, b, **H).status_code == 403
    x = agent.post(I, b, **H).json()
    assert (x["prononceeLe"], x["dureeAns"], x["reference"], x["enCours"]) == ("2026-10-20", 3, "RP 145/2026", True)
    assert "déjà en cours" in refus(agent, I, b)
    assert agent.get(f"/api/tiers/{kalala}", **H).json()["interdiction"]["enCours"] is True
    assert agent.get(f"/api/tiers/{autre}", **H).json()["interdiction"] is None
    # Tant qu'elle court : ni ordre de virement, ni autorisation de prélèvement du client
    comptes = lambda tid: compta.get(f"{OC}/comptes/{tid}", **H).json()
    k = next(x for x in comptes(kalala) if x["devise"] == "CDF" and x["famille"] == "EPARGNE")
    r = next(x for x in comptes(autre) if x["devise"] == "CDF")
    msg = "Client 0412-000318 : interdiction judiciaire en cours, il ne peut établir ni ordre de virement ni autorisation de prélèvement (loi 18/019, art. 91)."
    cc = {"onglet": "dav", "emetteurId": k["id"], "recepteurId": r["id"], "montant": 2000, "ordreClient": "Ordre de virement du 05/11/2026"}
    v = {"type": "prelevement", "date": "2026-11-05", "compteDepotId": k["id"], "ordreClient": "Clause 4", "lignes": [{"compte": "72700000", "libelle": "Commission", "montant": 500}]}
    dom = {"mode": "domiciliation", "compteInstitutionId": k["id"], "total": 3000, "ordreClient": "Convention n° 12", "lignes": [{"compteDepotId": r["id"], "montant": 3000, "commission": 0}]}
    pa = {"mode": "prelevement", "compteInstitutionId": r["id"], "lignes": [{"compteDepotId": k["id"], "montant": 1500, "autorisation": "AP-2026-031"}]}
    cas = [(f"{OC}/compte-a-compte", cc), (f"{OC}/virement", v), (f"{OC}/mensuel", dom), (f"{OC}/mensuel", pa)]
    for route, corps in cas:
        assert refus(compta, route, {"cle": cle(), **corps}) == msg, route
    vi = {"cle": cle(), "type": "virement", "compteDepotId": k["id"], "lignes": [{"compte": "61000000", "libelle": "Intérêts", "montant": 300}]}
    assert compta.post(f"{OC}/virement", vi, **H).status_code == 200                       # un virement reçu reste permis
    assert compta.post(f"{OC}/compte-a-compte", {"cle": cle(), **cc, "emetteurId": r["id"], "recepteurId": k["id"]}, **H).status_code == 200
    # Mainlevée
    L = I + "/mainlevee"
    assert refus(agent, L, {}) == "À remplir : Mainlevée le, Référence."
    assert "précède" in refus(agent, L, {"mainleveeLe": "2026-10-19", "reference": "Arrêt 12"})
    assert "journée ouverte" in refus(agent, L, {"mainleveeLe": "2026-11-06", "reference": "Arrêt 12"})
    assert "Aucune interdiction" in refus(agent, f"/api/conformite/cip/interdictions/{autre}/mainlevee", {"mainleveeLe": "2026-11-05", "reference": "x"})
    m = agent.post(L, {"mainleveeLe": "2026-11-05", "reference": "Arrêt 12"}, **H).json()
    assert (m["mainleveeLe"], m["mainleveeReference"], m["enCours"]) == ("2026-11-05", "Arrêt 12", False)
    assert "Aucune interdiction" in refus(agent, L, {"mainleveeLe": "2026-11-05", "reference": "Arrêt 12"})
    for route, corps in cas:
        assert compta.post(route, {"cle": cle(), **corps}, **H).status_code == 200, route
    # Une nouvelle interdiction peut être notée une fois la précédente levée
    assert agent.post(I, {**b, "prononceeLe": "2026-11-05", "dureeAns": 2}, **H).json()["enCours"] is True
    # CIP (Instr. BCC 52, art. 10) : notification et levée, datées du jour où elles sont notées
    from noyau.bd import executer
    executer("update interdiction_judiciaire set notee_le = '2026-11-05 10:00+01'")
    executer("update interdiction_judiciaire set mainlevee_notee_le = '2026-11-05 11:00+01' where mainlevee_le is not null")
    l = [(e["type"], e["typeLibelle"], e["membre"], e["date"], e["echeance"]) for e in chef.get("/api/conformite/cip?du=2026-11-01&au=2026-11-30", **H).json()
         if e["type"] in ("interdiction_judiciaire", "levee_interdiction_judiciaire")]
    assert sorted(l) == [("interdiction_judiciaire", "Interdiction judiciaire", "0412-000318", "2026-11-05", "2026-11-09")] * 2 + \
        [("levee_interdiction_judiciaire", "Levée d'une interdiction judiciaire", "0412-000318", "2026-11-05", "2026-11-09")]
    j = ident("select min(id) from interdiction_judiciaire")
    ev = [{"type": "interdiction_judiciaire", "objetId": j}, {"type": "levee_interdiction_judiciaire", "objetId": j}]
    assert chef.post("/api/conformite/cip/declarations", {"evenements": ev, "date": "2026-11-05", "reference": "CIP-J1"}, **H).status_code == 200
    # Chaque interdiction se juge seule : celle notée après la levée des autres, au prononcé antérieur, court, se montre sur la fiche et se lève
    assert agent.post(L, {"mainleveeLe": "2026-11-05", "reference": "Arrêt 13"}, **H).status_code == 200
    x = agent.post(I, {**b, "prononceeLe": "2026-10-01", "reference": "RP 7/2026"}, **H).json()
    assert (x["prononceeLe"], x["reference"], x["enCours"]) == ("2026-10-01", "RP 7/2026", True)
    f = agent.get(f"/api/tiers/{kalala}", **H).json()["interdiction"]
    assert (f["reference"], f["enCours"]) == ("RP 7/2026", True)
    assert refus(compta, cas[0][0], {"cle": cle(), **cas[0][1]}) == msg
    m = agent.post(L, {"mainleveeLe": "2026-11-05", "reference": "Arrêt 14"}, **H).json()
    assert (m["reference"], m["mainleveeReference"], m["enCours"]) == ("RP 7/2026", "Arrêt 14", False)
    assert "Aucune interdiction" in refus(agent, L, {"mainleveeLe": "2026-11-05", "reference": "Arrêt 15"})


def test_interdiction_judiciaire_banque_et_credit(clients, journee):
    """Loi 18/019, art. 91 : le prélèvement S53 et le remboursement par prélèvement (S106) refusés au client frappé d'interdiction judiciaire"""
    chef, compta, agent = clients["chef"], clients["compta"], clients["agent"]
    cid = credit_debloque(clients, journee)
    tid = ident("select tiers_id from credit where id = %s", (cid,))
    k = next(x for x in compta.get(f"/api/credit/remboursement/comptes/{tid}", **H).json() if x["devise"] == "CDF" and x["disponible"] >= 1000)
    bid = chef.post("/api/banques", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": ""}, **H).json()["banques"][0]["id"]
    j = chef.get("/api/banques").json()["journaux"][0]["id"]
    cdf = next(c["id"] for c in chef.post("/api/banques/comptes", {"banqueId": bid, "compte": "56010002", "numeroBancaire": "R-CDF-1", "devise": "CDF", "journalId": j,
                                                                  "contactNom": "Mutombo"}, **H).json()["comptes"])
    s53 = {"type": "prelevement_client", "date": "2026-11-05", "compteBancaireId": cdf, "compteDepotId": k["id"], "libelle": "Facture", "montant": 1000,
           "ordreClient": "Ordre écrit du 05/11/2026", "beneficiaire": {"nom": "Regideso", "compte": "RAW-77-CDF"}}
    rb = {"mandataire": "Moi-même", "compteId": k["id"], "montant": 1000, "ordreClient": "Ordre écrit du 05/11/2026"}
    assert agent.post(f"/api/conformite/cip/interdictions/{tid}", {"prononceeLe": "2026-11-01", "dureeAns": 5, "reference": "RP 9/2026"}, **H).status_code == 200
    for route, corps in (("/api/banque/virements", {"cle": cle(), **s53}), (f"/api/comptabilite/remboursement/{cid}", rb)):
        r = compta.post(route, corps, **H)
        assert r.status_code == 422 and "interdiction judiciaire en cours" in r.json()["message"] and "art. 91" in r.json()["message"], (route, r.content)
    assert agent.post(f"/api/conformite/cip/interdictions/{tid}/mainlevee", {"mainleveeLe": "2026-11-05", "reference": "Arrêt 3"}, **H).status_code == 200
    assert compta.post("/api/banque/virements", {"cle": cle(), **s53}, **H).status_code == 200

def test_cessation_personne_morale(clients, journee):
    """Instr. BCC 52, art. 15 : cessation d'activité ou liquidation d'une personne morale, déclarée sur l'acte avant la résiliation pour ce motif (S48) ;
    déclarée à la CIP/SRCC dans les deux jours ouvrables, datée du jour où elle est saisie"""
    agent, chef = clients["agent"], clients["chef"]
    e = agent.post("/api/tiers/entreprises", {**FICHE, **ACTIVITE, "typeClient": "Entreprises privées", "zone": "Matete", "nom": "Boulangerie Kinsaku SARL",
        "formeJuridique": "Société à responsabilité limitée", "registre": "R1", "adresse": "Matete", "signataires": [],
        "dirigeant": {**REP, "nom": "Ilunga", "prenom": "Paul", "pieceType": "Passeport", "pieceNumero": "OP9"}}, **H).json()
    deposer_statuts(agent, e["id"])
    assert chef.post(f"/api/tiers/{e['id']}/visa", {}, **H).status_code == 200
    motif, phys = "Cessation d'activité ou liquidation", T("0412-000319")
    assert motif in chef.get("/api/referentiel", **H).json()["motifsDepart"]
    for tid in (e["id"], phys):   # une personne morale dont la cessation est déclarée
        assert chef.post(f"/api/tiers/{tid}/resiliation", {"motif": motif}, **H).json()["message"] == \
            "Cessation d'activité ou liquidation : une personne morale dont la cessation est déclarée (date et référence de l'acte)."
    route = f"/api/tiers/{e['id']}/cessation"
    assert agent.post(route, {"date": "2026-11-04", "reference": "J 45"}, **H).status_code == 403
    assert chef.post(f"/api/tiers/{phys}/cessation", {"date": "2026-11-04", "reference": "J 45"}, **H).json()["message"] == "Personne morale introuvable."
    assert chef.post(route, {"date": "2026-11-04"}, **H).json()["message"] == "À remplir : date de la cessation (pas dans le futur) et référence de l'acte."
    assert "pas dans le futur" in chef.post(route, {"date": "2099-01-01", "reference": "J 45"}, **H).json()["message"]
    x = chef.post(route, {"date": "2026-11-04", "reference": "Jugement de liquidation n° 45/2026"}, **H).json()
    assert (x["cessationLe"], x["cessationReference"]) == ("2026-11-04", "Jugement de liquidation n° 45/2026")
    assert chef.post(route, {"date": "2026-11-04", "reference": "J 45"}, **H).json()["message"] == "Cessation déjà déclarée."
    r = chef.post(f"/api/tiers/{e['id']}/resiliation", {"motif": motif}, **H)
    assert r.status_code == 200 and (r.json()["motifDepart"], r.json()["cessationLe"]) == (motif, "2026-11-04"), r.content
    from noyau.bd import executer
    executer("update tiers set cessation_saisie_le = '2026-11-05 10:00+01' where id = %s", (e["id"],))
    l = [(x["type"], x["typeLibelle"], x["categorie"], x["date"], x["echeance"]) for x in chef.get("/api/conformite/cip?du=2026-11-01&au=2026-11-30", **H).json()
         if x["tiersId"] == e["id"] and x["type"] == "cessation_personne_morale"]
    assert l == [("cessation_personne_morale", "Cessation d'activité ou liquidation", "Personne morale", "2026-11-05", "2026-11-09")]
    # Art. 14 : identité d'une personne morale (forme juridique, RCCM, identification nationale, siège social)
    executer("update tiers_morale set id_nat = '01-83-N12345A' where tiers_id = %s", (e["id"],))
    x = next(x for x in chef.get("/api/conformite/cip?du=2026-11-01&au=2026-11-30", **H).json() if x["tiersId"] == e["id"] and x["type"] == "cessation_personne_morale")
    assert [x[k] for k in ("formeJuridique", "rccm", "idNat", "siege", "genre", "adresse", "typeCompte")] == \
        ["Société à responsabilité limitée", "R1", "01-83-N12345A", "Matete", "", "", ""]
    assert chef.post("/api/conformite/cip/declarations", {"evenements": [{"type": "cessation_personne_morale", "objetId": e["id"]}], "date": "2026-11-05",
                                                         "reference": "SRCC-C1"}, **H).status_code == 200


def test_visa_sans_copie_piece(clients, journee):
    """Écart E03, décision du porteur (15/11/2026) : pas de visa d'une personne physique sans copie de sa pièce (Instr. BCC 15, art. 12 et 29)"""
    agent, chef = clients["agent"], clients["chef"]
    fiche = {k: v for k, v in FICHE.items() if k != "images"}
    t = agent.post("/api/tiers", {**fiche, "nom": "Lusamba", "postnom": "Kitenge", "prenom": "Paul", "naissance": "1985-02-03", "pieceType": "Carte d'électeur",
                                  "pieceNumero": "1-0412-0555", "pieceExpire": "2031-01-01", "adresse": "Matete"}, **H).json()
    r = chef.post(f"/api/tiers/{t['id']}/visa", **H)
    assert r.status_code == 422 and "copie de la pièce d'identité, justificatif d'adresse" in r.json()["message"]
    assert agent.post(f"/api/tiers/{t['id']}/specimen", {"copiePiece": "data:image/png;base64,iVBORw0KGgo="}, **H).status_code == 200
    r = chef.post(f"/api/tiers/{t['id']}/visa", **H)
    assert r.status_code == 422 and "Manquant : justificatif d'adresse" in r.json()["message"]
    assert agent.post(f"/api/tiers/{t['id']}/specimen", {"justificatifAdresse": "data:image/png;base64,iVBORw0KGgo="}, **H).status_code == 200
    assert chef.post(f"/api/tiers/{t['id']}/visa", **H).json()["statut"] == "actif"


def test_plaintes(clients, journee):
    """Écart E07 : Instr. BCC 39, art. 5, 7, 10, 15, 19"""
    caisse, chef, compta = clients["caisse"], clients["chef"], clients["compta"]
    p = caisse.post("/api/plaintes", {"cle": cle(), "tiersId": T("0412-000318"), "canal": "personne", "provenance": "guichet", "nature": "retrait",
                                      "objet": "Attente de deux heures au guichet"}, **H).json()
    assert (p["reference"], p["recueLe"], p["echeance"]) == ("PL-2026-000001", "2026-11-05", "2026-12-20")
    r = caisse.post("/api/plaintes", {"cle": cle(), "canal": "fax", "provenance": "agence", "nature": "frais", "objet": ""}, **H)
    assert r.status_code == 422 and "Plaignant, Objet" in r.json()["message"]
    assert caisse.post(f"/api/plaintes/{p['id']}/reponse", {"fondee": True, "reponse": "Excuses"}, **H).status_code == 403
    assert "réparation" in chef.post(f"/api/plaintes/{p['id']}/reponse", {"fondee": True, "reponse": "Excuses"}, **H).json()["message"]
    rp = chef.post(f"/api/plaintes/{p['id']}/reponse", {"fondee": True, "reponse": "Excuses", "reparation": "Frais remboursés", "operationExterieur": False}, **H).json()
    assert (rp["statut"], rp["fondee"]) == ("repondue", True)
    rap = chef.get("/api/plaintes/rapport?du=2026-10-01&au=2026-12-31", **H).json()
    assert (rap["total"], rap["suites"]["fondee"]) == (1, 1)
    assert [x["reference"] for x in chef.get("/api/plaintes?statut=repondue&du=&au=", **H).json()] == ["PL-2026-000001"]   # sans dates : toute la liste
    assert compta.get("/api/plaintes", **H).status_code == 403
    # Loi 18/019, art. 45, al. 2 et art. 46 : opération de paiement non autorisée ou mal exécutée, trente jours calendaires à compter de la réception
    pl = lambda recue, nature: caisse.post("/api/plaintes", {"cle": cle(), "recueLe": recue, "tiersId": T("0412-000318"), "canal": "lettre", "provenance": "agence",
                                                              "nature": nature, "objet": "Prélèvement non autorisé"}, **H)
    q = pl("2026-10-06", "paiement").json()
    assert (q["echeance"], q["enRetard"], q["natureLibelle"]) == ("2026-11-05", False, "Opération de paiement non autorisée ou mal exécutée")
    q = pl("2026-10-05", "paiement").json()
    assert (q["echeance"], q["enRetard"]) == ("2026-11-04", True)                           # J + 31 sans suite : en retard
    q = pl("2026-10-05", "autre").json()
    assert (q["echeance"], q["enRetard"]) == ("2026-11-19", False)                          # les autres natures gardent 45 jours (Instr. BCC 39, art. 5)
    assert "nature de l'opération" in pl("2026-10-05", "virement").json()["message"]


def test_plainte_bureau_credit(clients, journee):
    """Instr. BCC 65, art. 21 et 22 (registre T388) : réclamation sur un rapport de bureau d'information sur le crédit, bureau concerné, accusé de réception,
    transmission au bureau dans les cinq jours ouvrables de sa réception (hors samedi, dimanche et jours fériés), avec la référence de sa trace écrite"""
    from datetime import date
    from noyau.bd import executer
    from noyau.cip import echeance
    caisse, chef = clients["caisse"], clients["chef"]
    assert echeance(date(2026, 12, 4), frozenset(), 5) == date(2026, 12, 11)                   # reçue un vendredi
    assert echeance(date(2026, 12, 4), frozenset({date(2026, 12, 8)}), 5) == date(2026, 12, 14)
    corps = {"recueLe": "2026-10-30", "tiersId": T("0412-000318"), "canal": "personne", "provenance": "guichet", "nature": "bic",
             "objet": "Crédit soldé déclaré impayé", "bureau": "BIC Kinshasa"}
    r = caisse.post("/api/plaintes", {**corps, "cle": cle(), "bureau": " "}, **H)
    assert r.status_code == 422 and r.json()["message"] == "À remplir : bureau d'information sur le crédit concerné (Instr. BCC 65, art. 22)."
    p = caisse.post("/api/plaintes", {**corps, "cle": cle()}, **H).json()
    assert (p["natureLibelle"], p["bureau"], p["echeance"], p["enRetard"]) == ("Rapport d'un bureau d'information sur le crédit", "BIC Kinshasa", "2026-11-06", False)
    executer("insert into jour_ferie (institution_id, date_ferie, description, annee) select institution_id, '2026-11-04', 'Essai', 2026 from utilisateur where login = 'jpmukendi'")
    assert [y for y in chef.get("/api/plaintes?statut=recue", **H).json() if y["id"] == p["id"]][0]["echeance"] == "2026-11-09"
    assert ident("select bureau from plainte where id = %s", (p["id"],)) == "BIC Kinshasa"
    rep = lambda d: chef.post(f"/api/plaintes/{p['id']}/reponse", d, **H)
    for d in ({"reponse": "LR-2026-41"}, {"repondueLe": "2026-11-05"}, {"repondueLe": "2026-10-32", "reponse": "LR-2026-41"}):
        r = rep(d)
        assert r.status_code == 422 and r.json()["message"] == "À remplir : date de transmission au bureau et référence de la trace écrite (Instr. BCC 65, art. 22)."
    for le in ("2026-10-29", "2026-11-06"):
        assert rep({"repondueLe": le, "reponse": "LR-2026-41"}).json()["message"] == "La date de transmission ne peut pas précéder la réception ni dépasser la journée ouverte."
    assert caisse.post(f"/api/plaintes/{p['id']}/reponse", {"repondueLe": "2026-11-05", "reponse": "LR-2026-41"}, **H).status_code == 403
    r = rep({"repondueLe": "2026-11-05", "reponse": "LR-2026-41"}).json()
    assert (r["statut"], r["fondee"], r["reponse"], r["repondueLe"], r["reparation"], r["echeanceReparation"]) == ("repondue", None, "LR-2026-41", "2026-11-05", "", "")
    # les autres natures gardent leurs délais calendaires ; la base refuse une nature inconnue et une réclamation sans bureau
    q = caisse.post("/api/plaintes", {**corps, "cle": cle(), "nature": "autre", "bureau": ""}, **H).json()
    assert (q["echeance"], q["bureau"]) == ("2026-12-14", "")
    import pytest
    from django.db import IntegrityError, transaction
    for sql in ("update plainte set nature = 'inconnue' where id = %s", "update plainte set bureau = null where id = %s"):
        with pytest.raises(IntegrityError), transaction.atomic():
            executer(sql, (p["id"],))


def test_plainte_unite_centrale(clients, journee):
    """Instr. BCC 39, art. 4 (registre T364) : le client peut s'adresser directement à l'Unité Centrale ; la plainte reçue par un utilisateur de
    « Toutes les agences » se rattache à l'agence cochée Siège, et l'Unité Centrale y répond"""
    from noyau.bd import executer
    caisse, chef = clients["caisse"], clients["chef"]
    corps = {"cle": cle(), "recueLe": "2026-11-05", "plaignant": "Mbala Jean", "canal": "lettre", "provenance": "siege", "nature": "credit", "objet": "Retard de déblocage"}
    p = caisse.post("/api/plaintes", {**corps, "cle": cle()}, **H).json()
    assert p["agence"] == ident("select a.nom from agence a join utilisateur u on u.agence_id = a.id where u.login = 'engalula'")   # rattachée à son agence
    executer("update utilisateur set agence_id = null where login = 'jpmukendi'")
    executer("update agence set siege = false")
    r = chef.post("/api/plaintes", corps, **H)
    assert r.status_code == 422 and r.json()["message"].startswith("Cocher l'agence Siège")
    executer("update agence set siege = true where id = (select min(id) from agence)")
    r = chef.post("/api/plaintes", corps, **H)
    assert r.status_code == 200, r.content
    assert r.json()["agence"] == ident("select nom from agence where siege")
    rp = chef.post(f"/api/plaintes/{r.json()['id']}/reponse", {"fondee": False, "reponse": "Déblocage fait le jour prévu au contrat", "repondueLe": "2026-11-05"}, **H)
    assert rp.status_code == 200 and rp.json()["statut"] == "repondue"


def test_plainte_reparation_exterieur(clients, journee):
    """Instr. BCC 39, art. 15, al. 1 et 2 (registre T365) : la plainte fondée est réparée immédiatement ; sur une opération avec l'extérieur, la réparation
    se réalise dans les 45 jours ouvrables (du lundi au vendredi, hors jours fériés de l'institution, registre E06-2) et sa date se note"""
    from datetime import date
    from noyau.bd import executer
    from noyau.cip import echeance
    caisse, chef = clients["caisse"], clients["chef"]
    assert echeance(date(2026, 9, 7), frozenset(), 45) == date(2026, 11, 9)
    pl = lambda recue: caisse.post("/api/plaintes", {"cle": cle(), "recueLe": recue, "plaignant": "Kanku Marie", "canal": "lettre", "provenance": "agence",
                                                     "nature": "autre", "objet": "Transfert reçu de l'étranger non crédité"}, **H).json()
    rep = lambda p, d: chef.post(f"/api/plaintes/{p['id']}/reponse", {"fondee": True, "reponse": "Erreur reconnue", "reparation": "Montant crédité", **d}, **H)
    rpr = lambda c, p, d: c.post(f"/api/plaintes/{p['id']}/reparation", d, **H)
    vue = lambda p: [y for y in chef.get("/api/plaintes?statut=repondue", **H).json() if y["id"] == p["id"]][0]
    p = pl("2026-08-31")
    for d in ({}, {"operationExterieur": "oui"}):
        r = rep(p, {**d, "repondueLe": "2026-08-31"})
        assert r.status_code == 422 and "opération avec l'extérieur (Instr. BCC 39, art. 15)" in r.json()["message"]
    r = rep(p, {"operationExterieur": True, "repondueLe": "2026-08-31"})
    assert r.status_code == 200, r.content
    assert {k: r.json()[k] for k in ("operationExterieur", "repareeLe", "echeanceReparation", "reparationEnRetard")} == \
        {"operationExterieur": True, "repareeLe": "", "echeanceReparation": "2026-11-02", "reparationEnRetard": True}   # 45 jours ouvrables, dépassés le 05/11
    assert rpr(caisse, p, {}).status_code == 403
    for le in ("2026-08-30", "2026-11-06", "05/11/2026"):
        r = rpr(chef, p, {"repareeLe": le})
        assert r.status_code == 422 and r.json()["message"] == "Date de réparation invalide."
    r = rpr(chef, p, {"repareeLe": "2026-11-04"})
    assert r.status_code == 200, r.content
    assert (r.json()["repareeLe"], r.json()["reparationEnRetard"]) == ("2026-11-04", False)
    assert rpr(chef, p, {}).json()["message"] == "Cette plainte n'attend pas de réparation."
    executer("insert into jour_ferie (institution_id, date_ferie, description, annee) select institution_id, '2026-10-01', 'Essai', 2026 from utilisateur where login = 'jpmukendi'")
    assert vue(p)["echeanceReparation"] == "2026-11-03"                                   # un jour férié de l'institution ne compte pas
    q = pl("2026-11-02")
    r = rep(q, {"operationExterieur": False}).json()                                       # al. 1 : réparation immédiate, à la date de la réponse
    assert (r["repareeLe"], r["echeanceReparation"], r["reparationEnRetard"]) == (r["repondueLe"], "", False)
    assert rpr(chef, q, {}).json()["message"] == "Cette plainte n'attend pas de réparation."
    q = pl("2026-11-02")
    r = chef.post(f"/api/plaintes/{q['id']}/reponse", {"fondee": False, "reponse": "Transfert crédité le jour de sa réception", "operationExterieur": True}, **H).json()
    assert (r["operationExterieur"], r["repareeLe"], r["echeanceReparation"]) == (None, "", "")
    assert rpr(chef, q, {}).json()["message"] == "Cette plainte n'attend pas de réparation."


def test_balance_agee(clients, journee):
    """S98 (p. 120) : Date lancement, Lancer la balance âgée ; classement à la date (Instr. BCC 003, art. 3, 6, 7) ; un crédit sain d'un client qui a un
    crédit litigieux est classé impayé (art. 6, al. 2) ; une nouvelle génération à la même date remplace la précédente (registre S98-1 à S98-4, CR-16)"""
    from django.db import connection
    agent, caisse = clients["agent"], clients["caisse"]
    c1 = credit_debloque(clients, journee)
    lancer = lambda d: agent.post("/api/credit/balance-agee", {"date": d}, **H)
    r = lancer("2026-11-05")
    assert r.status_code == 200, r.content
    assert r.json()["credits"] == 1 and r.json()["message"].startswith("Opération effectuée avec succès en ")
    assert ident("select classe from balance_agee_ligne") == "sain"
    c2 = credit_debloque(clients, journee, {**PRODUIT, "numero": "L009"})
    with connection.cursor() as cur:                                     # première échéance de c1 passée depuis 10 jours, puis 31 jours
        cur.execute("update echeance set date_due = (date_due - interval '40 days')::date where credit_id = %s", (c1,))
    lancer("2026-11-05")
    assert ident("select count(*) from balance_agee") == 1
    l = {x[0]: x[1:] for x in lignes_bd("select credit_id, classe, jours_retard, assimile from balance_agee_ligne")}
    assert l == {c1: ("impaye", 10, False), c2: ("impaye", 0, True)}
    with connection.cursor() as cur:
        cur.execute("update echeance set date_due = (date_due - interval '21 days')::date where credit_id = %s", (c1,))
    lancer("2026-11-05")
    assert ident(f"select classe || ' ' || jours_retard from balance_agee_ligne where credit_id = {c1}") == "douteux 31"
    assert "obligatoire" in lancer("").json()["message"]
    assert "pas après" in lancer("2026-11-06").json()["message"]
    assert lancer("2026-11-01").json()["credits"] == 0                  # aucun crédit débloqué à cette date
    assert caisse.post("/api/credit/balance-agee", {"date": "2026-11-05"}, **H).status_code == 403


def test_assimile_compte_courant_douteux(clients, journee, monkeypatch):
    """V033-2 : le crédit sain d'un client dont le compte courant est douteux (débiteur sans versement depuis plus de 30 jours) est assimilé impayé,
    avant comme après Classer et provisionner ; sain de nouveau une fois la créance recouvrée (Instr. BCC 003, art. 4, art. 6, al. 2, et art. 7, al. 2)"""
    from datetime import date as D
    from noyau import balance_agee as ba, decouverts as dc
    from noyau.bd import executer, une
    from noyau.services import compte_du_produit, solde_contrat
    agent = clients["agent"]
    c1 = credit_debloque(clients, journee)
    kid = C("0412-000318-02")
    k = une("select c.*, p.famille, p.compte_lie from compte_depot c join produit_epargne p on p.id = c.produit_id where c.id = %s", (kid,))
    executer("update produit_epargne set categorie_compte = 'Courant', solde_negatif = true where id = %s", (k["produit_id"],))
    util = une("select u.id, u.login, u.nom, u.institution_id, u.agence_id from utilisateur u where u.login = 'plumbala'")
    util["roles"] = ["comptable"]
    solde = solde_contrat(f"depot:{kid}", "CDF", "C")
    dc.ecrire(util, D(2026, 11, 5), "Découvert d'essai", "provision_credit",        # le compte passe débiteur de 3 000 000
              [{"compte": compte_du_produit(k), "contrat": f"depot:{kid}", "sens": "D", "devise": "CDF", "montant": solde + 3_000_000},
               {"compte": "57000000", "contrat": "", "sens": "C", "devise": "CDF", "montant": solde + 3_000_000}])
    executer("update echeance set date_due = (date_due + interval '60 days')::date where credit_id = %s", (c1,))     # le crédit reste sain au 20/12
    for m in (ba, dc):
        monkeypatch.setattr(m, "jour", lambda u: D(2026, 12, 20))                   # 45 jours sans versement : compte courant douteux (art. 7, al. 2)
    def classe():
        assert agent.post("/api/credit/balance-agee", {"date": "2026-12-20"}, **H).status_code == 200
        return lignes_bd("select classe, assimile from balance_agee_ligne where credit_id = %s", (c1,))
    assert classe() == [("impaye", True)]
    x = agent.post("/api/credit/provisions/decouverts/classement", **H).json()["creances"][0]    # viré au 39 : la créance reste due
    assert classe() == [("impaye", True)]
    dc.ecrire(util, D(2026, 11, 5), "Versement d'essai", "provision_credit",
              [{"compte": "57000000", "contrat": "", "sens": "D", "devise": "CDF", "montant": 3_000_000},
               {"compte": compte_du_produit(k), "contrat": f"depot:{kid}", "sens": "C", "devise": "CDF", "montant": 3_000_000}])
    assert agent.post(f"/api/credit/provisions/decouverts/{x['id']}/recouvrement", {"montant": 3_000_000}, **H).json()["creances"] == []
    assert classe() == [("sain", False)]


def test_irrecuperable_date_a_date():
    """Conformité C2 (V033-3) : irrécupérable au-delà de 12 mois de retard, comptés de date à date (Instr. BCC 003, art. 9)"""
    from datetime import date as D
    from noyau.remboursements import degre_de
    assert degre_de(366, D(2028, 12, 31)) == (6, "Douteux")              # échéance du 31/12/2027 : 12 mois tout juste (2028 a un 29 février)
    assert degre_de(367, D(2029, 1, 1)) == (7, "Irrécupérables")         # un jour de plus
    assert degre_de(366, D(2027, 12, 31)) == (7, "Irrécupérables")       # échéance du 30/12/2026 : 12 mois et un jour
    assert degre_de(365, D(2027, 12, 31)) == (6, "Douteux")
    assert degre_de(366) == (7, "Irrécupérables")                        # sans date : la table des degrés (S21-1)


def test_decision_bcc_credit(clients, journee):
    """Choix du porteur (04/12/2026, q11) : la BCC peut imposer toute provision ou passation en perte additionnelle (Instr. BCC 003, art. 13, al. 2).
    Sur l'écran Balance âgée et provisions : référence de la décision et provision imposée ; la provision ne descend plus sous ce montant (389 pour un
    crédit sain, puis le 380 de la tranche) ; avec la référence, le passage en perte accepte le crédit à toute date et quelle que soit sa classe"""
    from django.db import connection
    agent = clients["agent"]
    solde = lambda n: ident("select coalesce(sum(case when l.sens = 'D' then l.montant_devise else -l.montant_devise end), 0) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like %s", (n + '%',))
    cid = credit_debloque(clients, journee, {**PRODUIT, "epargneValeur": 0})
    cap = ident("select montant from credit where id = %s", (cid,))
    agent.post("/api/credit/balance-agee", {"date": "2026-11-05"}, **H)
    assert "31 décembre" in agent.post("/api/credit/provisions/radiation", {"date": "2026-11-05", "credits": [cid]}, **H).json()["message"]
    route = "/api/credit/provisions/decision-bcc"
    assert agent.post(route, {"date": "2026-11-05", "credit": cid, "provision": 1}, **H).json()["message"] == "À remplir : Référence de la décision."
    assert agent.post(route, {"date": "2026-11-05", "credit": cid, "reference": "BCC/2026/12", "provision": cap + 1}, **H).json()["message"] == (
        "Provision imposée : au plus le capital restant dû.")
    assert clients["caisse"].post(route, {"date": "2026-11-05", "credit": cid, "reference": "BCC/2026/12", "provision": 1}, **H).status_code == 403
    imp = cap // 10
    r = agent.post(route, {"date": "2026-11-05", "credit": cid, "reference": " BCC/2026/12 ", "provision": imp}, **H)
    assert r.status_code == 200, r.content
    x = r.json()["lignes"][0]
    assert (x["decisionBcc"], x["provisionImposee"], x["taux"], x["provisionRequise"]) == ("BCC/2026/12", imp, 0, imp)
    assert agent.post("/api/credit/provisions/tout", {"date": "2026-11-05"}, **H).status_code == 200
    assert (solde("389"), solde("6902")) == (-imp, imp)                            # crédit sain : PCCI 389, Autres provisions
    with connection.cursor() as cur:                                               # 10 jours de retard : impayé, 5 % < provision imposée
        cur.execute("update echeance set date_due = (date_due - interval '40 days')::date where credit_id = %s", (cid,))
    agent.post("/api/credit/balance-agee", {"date": "2026-11-05"}, **H)
    assert agent.post("/api/credit/provisions/tout", {"date": "2026-11-05"}, **H).status_code == 200
    assert (solde("389"), solde("3800"), solde("6902"), ident("select provision from credit where id = %s", (cid,))) == (0, -imp, imp, imp)
    # Passage en perte hors du 31 décembre et hors des irrécupérables : la décision de la BCC le permet ; sa référence est gardée
    r = agent.post("/api/credit/provisions/radiation", {"date": "2026-11-05", "credits": [cid]}, **H)
    assert r.status_code == 200, r.content
    assert ident("select statut from credit where id = %s", (cid,)) == "passe_en_perte"
    assert ident("select autorisation_bcc_ref from provision_credit where credit_id = %s and nature = 'radiation'", (cid,)) == "BCC/2026/12"
    assert (solde("6910"), solde("6911"), solde("3800"), solde("0612")) == (imp, cap - imp, 0, cap)
    assert balance_equilibree(agent)


def test_provisions(clients, journee):
    """S99 (p. 121) : Charger crédits (balance âgée de la date, S98) ; Provisionner : capital déclassé en 390 et provision au taux de la tranche en 380
    (Instr. BCC 003, art. 12 ; PCCI 38, 39, 6902, 7902) ; remboursement porté au compte déclassé ; Radier par anticipation seulement pour un
    irrécupérable au 31 décembre (art. 9 et 10 ; CR-18), perte 6910 et suivi hors bilan 0612/096 (registre S99-1 à S99-6)"""
    from django.db import connection
    agent, caisse = clients["agent"], clients["caisse"]
    solde = lambda n: ident("select coalesce(sum(case when l.sens = 'D' then l.montant_devise else -l.montant_devise end), 0) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like %s", (n + '%',))
    cid = credit_debloque(clients, journee, {**PRODUIT, "epargneValeur": 0})    # sans épargne obligatoire : pas de dépôt nanti à compenser (CR-21b)
    cap = ident("select montant from credit where id = %s", (cid,))
    sain = solde("329")
    def recule(n):
        with connection.cursor() as cur:
            cur.execute("update echeance set date_due = (date_due - %s * interval '1 day')::date where credit_id = %s", (n, cid))
    q = lambda: agent.get("/api/credit/provisions", {"date": "2026-11-05"}, **H)
    assert "lancer d'abord" in q().json()["message"]
    recule(40)                                                         # 10 jours de retard : impayé, 5 %
    agent.post("/api/credit/balance-agee", {"date": "2026-11-05"}, **H)
    x = q().json()[0]
    assert (x["id"], x["capitalRestant"], x["joursRetard"], x["degre"], x["taux"], x["provisionRequise"], x["provision"]) == (cid, cap, 10, "Impayés", 5, cap * 5 // 100, 0)
    assert "Cocher" in agent.post("/api/credit/provisions/provisionner", {"date": "2026-11-05", "credits": []}, **H).json()["message"]
    r = agent.post("/api/credit/provisions/provisionner", {"date": "2026-11-05", "credits": [cid]}, **H)
    assert r.status_code == 200, r.content
    assert (solde("3900"), solde("329"), solde("6902"), solde("3800")) == (cap, sain - cap, cap * 5 // 100, -(cap * 5 // 100))
    recule(21)                                                         # 31 jours : douteux, 25 %
    agent.post("/api/credit/balance-agee", {"date": "2026-11-05"}, **H)
    assert agent.post("/api/credit/provisions/tout", {"date": "2026-11-05"}, **H).status_code == 200
    assert (solde("3900"), solde("3901"), solde("3800"), solde("3801"), solde("6902")) == (0, cap, 0, -(cap * 25 // 100), cap * 25 // 100)
    assert balance_equilibree(agent)
    # Remboursement : le capital sort du compte déclassé (3901)
    r = caisse.post(f"/api/guichet/remboursement/{cid}", {"cle": cle(), "mandataire": "Moi-même", "montant": 5000000, "coupures": {"20000": 2, "10000": 1}}, **H)
    assert r.status_code == 200, r.content
    pc = ident("select (repartition->>'capital')::bigint from remboursement where credit_id = %s", (cid,))
    assert pc > 0 and solde("3901") == cap - pc and solde("329") == sain - cap
    cap -= pc
    # Radiation : refusée hors du 31 décembre et pour un crédit non irrécupérable
    assert "31 décembre" in agent.post("/api/credit/provisions/radiation", {"date": "2026-11-05", "credits": [cid]}, **H).json()["message"]
    with connection.cursor() as cur:
        cur.execute("update journee_comptable set date_comptable = '2026-12-31' where id = %s", (journee[0]["id"],))
    agent.post("/api/credit/balance-agee", {"date": "2026-12-31"}, **H)
    assert "irrécupérable" in agent.post("/api/credit/provisions/radiation", {"date": "2026-12-31", "credits": [cid]}, **H).json()["message"]
    recule(400)
    agent.post("/api/credit/balance-agee", {"date": "2026-12-31"}, **H)
    # Conformité C3 (V024-9) : société de microfinance, la radiation du crédit d'une personne apparentée demande l'autorisation préalable de la BCC
    # (Instr. BCC 51, art. 2 et 14 ; registre T335) ; une COOPEC n'est pas visée
    from noyau.bd import executer
    executer("update tiers set apparente = 'dirigeant' where id = (select tiers_id from credit where id = %s)", (cid,))
    lu = lambda: agent.get("/api/credit/provisions", {"date": "2026-12-31"}, **H).json()[0]["apparente"]
    assert lu() is False
    executer("update institution set profil = 'societe_microfinance'")
    assert lu() is True
    n = ident("select numero from credit where id = %s", (cid,))
    assert agent.post("/api/credit/provisions/radiation", {"date": "2026-12-31", "credits": [cid]}, **H).json()["message"] == (
        f"Crédit {n} : personne apparentée, référence de l'autorisation préalable de la Banque Centrale du Congo pour la radiation (Instr. BCC 51, art. 14).")
    assert ident("select count(*) from provision_credit where credit_id = %s and nature = 'radiation'", (cid,)) == 0
    assert ident("select statut from credit where id = %s", (cid,)) != "passe_en_perte"
    r = agent.post("/api/credit/provisions/radiation", {"date": "2026-12-31", "credits": [cid], "autorisationsBcc": {str(cid): " BCC/2026/77 "}}, **H)
    assert r.status_code == 200, r.content
    assert ident("select autorisation_bcc_ref from provision_credit where credit_id = %s and nature = 'radiation'", (cid,)) == "BCC/2026/77"
    executer("update institution set profil = 'coopec'")
    executer("update tiers set apparente = null where id = (select tiers_id from credit where id = %s)", (cid,))
    assert ident("select statut from credit where id = %s", (cid,)) == "passe_en_perte"
    hb = solde("0630")                                                   # intérêts non réglés, suivis en hors bilan (CR-19)
    assert hb > 0 and hb == ident("select interets_hors_bilan from credit where id = %s", (cid,))
    assert (solde("3904"), solde("3901"), solde("3801"), solde("3804"), solde("6910"), solde("0612"), solde("096")) == (0, 0, 0, 0, cap, cap, -cap - hb)
    assert balance_equilibree(agent)
    assert clients["caisse"].get("/api/credit/provisions", {"date": "2026-12-31"}, **H).status_code == 403
    # B18 : rentrée sur la créance passée en perte : produit 791, sortie du hors bilan (PCCI, compte 79 ; hors bilan 06)
    rad = agent.get("/api/credit/provisions/radies", **H).json()
    assert [(x["id"], x["reste"]) for x in rad] == [(cid, cap)]
    tid = ident("select tiers_id from credit where id = %s", (cid,))
    k = next(x for x in agent.get(f"/api/tiers/{tid}/comptes", **H).json() if x["devise"] == "CDF" and x["disponible"] >= 500000)
    route = f"/api/credit/provisions/radies/{cid}/rentree"
    assert "Ordre du client" in agent.post(route, {"compteId": k["id"], "montant": 500000}, **H).json()["message"]
    assert "au plus ce qui reste" in agent.post(route, {"compteId": k["id"], "montant": cap + 1, "ordreClient": "Ordre du 31/12"}, **H).json()["message"]
    r = agent.post(route, {"compteId": k["id"], "montant": 500000, "ordreClient": "Ordre du 31/12"}, **H)
    assert r.status_code == 200, r.content
    assert (r.json()[0]["reste"], solde("791"), solde("0612")) == (cap - 500000, -500000, cap - 500000)
    assert balance_equilibree(agent)


def test_perte_proroge_contentieux(clients, journee):
    """Conformité C2 (V033-4) : un crédit prorogé ou contentieux de plus de 12 mois de retard est irrécupérable : la clôture annuelle le signale et il
    passe en perte au 31 décembre (Instr. BCC 003, art. 4, 9 et 10) ; un contentieux de moins de 12 mois, non"""
    from noyau.bd import executer, valeur
    from noyau.fin_periode import controles
    agent = clients["agent"]
    solde = lambda n: ident("select coalesce(sum(case when l.sens = 'D' then l.montant_devise else -l.montant_devise end), 0) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like %s", (n + '%',))
    pr = credit_debloque(clients, journee, {**PRODUIT, "epargneValeur": 0})
    ct = credit_debloque(clients, journee, {**PRODUIT, "numero": "L009", "epargneValeur": 0})
    inst, uid = ident("select institution_id from credit where id = %s", (pr,)), valeur("select id from utilisateur limit 1")
    executer("update journee_comptable set date_comptable = '2026-12-31' where id = %s", (journee[0]["id"],))
    # Prorogé : nouvel échéancier à jour, échéancier initial impayé depuis le 01/12/2025
    executer("update echeance set date_due = (date_due + interval '60 days')::date where credit_id = %s", (pr,))
    ini = [{"rang": r, "date": f"2025-{m:02d}-01", "capital": c, "interet": i}
           for r, m, c, i in ((1, 12, 1000000, 25000), (2, 12, 1000000, 25000))]
    executer("""insert into credit_prorogation (credit_id, date_prorogation, demande_le, mois, motif, echeancier_initial, par)
                values (%s, '2026-11-05', '2026-11-04', 2, 'Essai', %s, %s)""", (pr, json.dumps(ini), uid))
    # Contentieux : dossier ouvert, échéances en retard de 40 jours
    executer("update echeance set date_due = (date_due - interval '14 days')::date where credit_id = %s", (ct,))
    executer("insert into credit_contentieux (credit_id, type, ouvert_le, reference, ouvert_par) values (%s, 'judiciaire', '2026-12-01', 'RC 1', %s)", (ct, uid))
    lancer = lambda: agent.post("/api/credit/balance-agee", {"date": "2026-12-31"}, **H)
    lancer()
    ch = {x["id"]: x for x in agent.get("/api/credit/provisions", {"date": "2026-12-31"}, **H).json()}
    assert (ch[pr]["irrecuperable"], ch[ct]["irrecuperable"]) == (True, False)
    assert lignes_bd("select credit_id, classe, degre from balance_agee_ligne order by credit_id") == [(pr, "proroge", 7), (ct, "contentieux", 3)]
    r = agent.post("/api/credit/provisions/radiation", {"date": "2026-12-31", "credits": [ct]}, **H)
    assert r.status_code == 422 and "seul un crédit irrécupérable" in r.json()["message"]
    executer("update echeance set date_due = (date_due - interval '400 days')::date where credit_id = %s", (ct,))   # plus de 12 mois de retard
    lancer()
    assert ident("select degre from balance_agee_ligne where credit_id = %s", (ct,)) == 7
    k = next(x for x in controles({"institution_id": inst}, 2026, None) if x["libelle"] == "Crédits irrécupérables passés en perte")
    num = lambda i: ident("select numero from credit where id = %s", (i,))
    assert not k["ok"] and num(pr) in k["detail"] and num(ct) in k["detail"]
    cap = ident("select sum(capital_restant) from balance_agee_ligne")
    r = agent.post("/api/credit/provisions/radiation", {"date": "2026-12-31", "credits": [pr, ct]}, **H)
    assert r.status_code == 200, r.content
    assert lignes_bd("select statut from credit where id in (%s, %s)", (pr, ct)) == [("passe_en_perte",), ("passe_en_perte",)]
    assert (solde("6910") + solde("6911"), solde("0612"), solde("39")) == (cap, cap, 0)
    assert next(x for x in controles({"institution_id": inst}, 2026, None) if x["libelle"] == "Crédits irrécupérables passés en perte")["ok"]
    assert balance_equilibree(agent)


def test_engagement_signature(clients, journee):
    """S100 (p. 121) : engagement par signature en hors bilan (0012 contre 090), frais = montant × pourcentage + forfait prélevés sur le compte épargne
    (715, sous-compte du terme : PCCI, compte 71 ; registre T340), garantie saisie bloquée sur le compte garanti ; plafond par client avec les crédits
    (Instr. BCC 002, art. 23 et 28 ; CR-14, CR-22)"""
    agent, chef, caisse = clients["agent"], clients["chef"], clients["caisse"]
    solde = lambda n: ident("select coalesce(sum(case when l.sens = 'D' then l.montant_devise else -l.montant_devise end), 0) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like %s", (n + '%',))
    k = T("0412-000318")
    b = agent.get(f"/api/credit/engagements/beneficiaire/{k}", **H).json()
    ce = next(x for x in b["comptes"] if x["devise"] == "CDF")
    base = {"tiersId": k, "reference": "ES-001", "type": "caution", "description": "Caution de marché", "montant": 50000000, "duree": 6, "pourcentage": "1,5",
            "forfait": 100000, "garantie": 200000, "compteEpargneId": ce["id"], "compteGarantiId": ce["id"], "consultationCrLe": "2026-11-04", "consultationCrRef": "CR-2026-0101",
            "consentementLe": "2026-11-03", "consentementRef": "CS-2026-0101", "consentementBic": True}
    refus = lambda corps: agent.post("/api/credit/engagements", corps, **H).json()["message"]
    assert "Référence, Type engagement" in refus({**base, "reference": " ", "type": "x"})
    # Consultation préalable de la Centrale des risques (Instr. BCC 05, annexe I, art. 4 et 13 ; registre T275)
    assert refus({**base, "consultationCrLe": ""}) == "À remplir : Date de consultation de la Centrale des risques (Instr. BCC 05, annexe I, art. 4)."
    assert "date (pas après la journée)" in refus({**base, "consultationCrLe": "2026-11-06"})
    assert "référence du rapport" in refus({**base, "consultationCrRef": " "})
    # Consentement écrit de l'emprunteur (Instr. BCC 05, annexe I, art. 13, al. 2 ; registre T280)
    assert refus({**base, "consentementLe": ""}) == "À remplir : Consentement à la Centrale des risques, signé le (Instr. BCC 05, art. 13)."
    assert "référence de la pièce signée" in refus({**base, "consentementRef": ""})
    assert "ne peut pas être après la journée" in refus({**base, "consentementLe": "2026-11-06"})
    assert "Fonds propres" in refus(base)
    arreter_fonds_propres("2026-10-31", 100000000)
    assert "Plafond par emprunteur" in refus(base)                      # 500 000 CDF > 5 % ou 10 % de 1 000 000 CDF
    arreter_fonds_propres("2026-10-31", 100000000000)
    assert "Garantie" in refus({**base, "garantie": ce["disponible"]})
    r = agent.post("/api/credit/engagements", base, **H)
    assert r.status_code == 200, r.content
    e = r.json()
    assert (e["frais"], e["dateFin"], e["typeLibelle"], e["piece"] != "") == (50000000 * 15 // 1000 + 100000, "2027-05-05", "Caution", True)
    assert (e["consultationCrLe"], e["consultationCrRef"]) == ("2026-11-04", "CR-2026-0101")
    assert lignes_bd("select code, date_debut::text, date_fin, commentaire from consentement where tiers_id = %s and commentaire like 'Engagement%%'", (k,)) == \
        [("CS-2026-0101", "2026-11-03", None, "Engagement par signature ES-001")]
    # Instr. BCC 65, art. 16 et 18 : la clause vise aussi les bureaux d'information sur le crédit et reste au dossier de l'engagement (registre T385)
    assert lignes_bd("select bic, engagement_id, demande_credit_id from consentement where tiers_id = %s and commentaire like 'Engagement%%'", (k,)) == [(True, e["id"], None)]
    assert (solde("0012"), solde("090"), solde("7152"), solde("727")) == (50000000, -50000000, -e["frais"], 0)     # 6 mois : court terme
    c2 = next(x for x in agent.get(f"/api/credit/engagements/beneficiaire/{k}", **H).json()["comptes"] if x["id"] == ce["id"])
    assert c2["disponible"] == ce["disponible"] - e["frais"] - 200000
    assert "déjà utilisée" in refus(base)
    assert [(x["typeLibelle"], x["reference"], x["montant"]) for x in chef.get("/api/conformite/centrale-risques?du=2026-11-05&au=2026-11-05", **H).json()
            if x["type"] == "blocage_garantie"] == [("Épargne bloquée en garantie", "ES-001", 200000)]        # sûreté de l'engagement (registre T274)
    assert [x for x in chef.get("/api/conformite/cip?du=2000-01-01&au=2099-12-31", **H).json() if x["type"] == "saisie_blocage"] == []   # pas une mesure conservatoire (loi 18/019, art. 78)
    assert [x["reference"] for x in agent.get("/api/credit/engagements", **H).json()] == ["ES-001"]
    from noyau.dossiers import encours
    assert encours({"institution_id": ident("select institution_id from tiers where id = %s", (k,)), "agence_id": ident("select id from agence limit 1")}, [k]) >= 50000000
    assert caisse.get("/api/credit/engagements", **H).status_code == 403
    # Fin de l'engagement (S100-7 ; PCCI, compte 00) : mainlevée, le hors bilan est soldé et la garantie libérée
    fin = lambda corps: agent.post(f"/api/credit/engagements/{e['id']}/fin", corps, **H)
    assert "pas encore atteinte" in fin({"motif": "echeance"}).json()["message"]
    assert "Compte Banque" in fin({"motif": "mise_en_jeu", "montant": 1000000}).json()["message"]
    f = fin({"motif": "mainlevee"})
    assert f.status_code == 200 and (f.json()["clotureLe"], f.json()["motifFin"]) == ("2026-11-05", "Mainlevée")
    assert (solde("0012"), solde("090")) == (0, 0)
    c3 = next(x for x in agent.get(f"/api/credit/engagements/beneficiaire/{k}", **H).json()["comptes"] if x["id"] == ce["id"])
    assert c3["disponible"] == ce["disponible"] - e["frais"]
    assert "déjà pris fin" in fin({"motif": "mainlevee"}).json()["message"]
    # Au-delà du plafond, l'accord préalable de la BCC, sa référence notée (Instr. BCC 002, art. 28, al. 2 ; registres S100-5, T321)
    arreter_fonds_propres("2026-10-31", 100000000)
    b2 = {**base, "reference": "ES-002", "garantie": 0, "consentementRef": "CS-2026-0102"}
    assert "Plafond par emprunteur" in refus(b2)
    r2 = agent.post("/api/credit/engagements", {**b2, "accordBccRef": " BCC/2026/40 "}, **H)
    assert r2.status_code == 200, r2.content
    assert r2.json()["accordBccRef"] == "BCC/2026/40"
    assert [x["accordBccRef"] for x in agent.get("/api/credit/engagements", **H).json()] == ["BCC/2026/40", ""]
    assert lignes_bd("select montant from incident where type = 'depassement_limite' and description like %s", ("%Référence BCC : BCC/2026/40",)) == [(50000000,)]
    r3 = agent.post("/api/credit/engagements", {**b2, "reference": "ES-003", "consentementRef": "CS-2026-0103", "duree": 24, "accordBccRef": "BCC/2026/41"}, **H)
    assert r3.status_code == 200, r3.content
    assert (solde("7151"), solde("7152"), solde("727")) == (-r3.json()["frais"], -e["frais"] - r2.json()["frais"], 0)     # 24 mois : moyen terme


def test_engagement_creance(clients, journee):
    """V048-2 : à la mise en jeu, la part que ni la garantie ni le compte épargne ne couvrent devient une créance au compte 3900 (PCCI, compte 39 : « des
    créances douteuses, non payées à l'échéance sur engagements par signature ») ; elle se rembourse sur un compte du client (registre T348)"""
    from noyau.bd import executer
    agent, chef = clients["agent"], clients["chef"]
    solde = lambda n, c=None: ident("""select coalesce(sum(case when l.sens = 'D' then l.montant_devise else -l.montant_devise end), 0) from ligne_ecriture l
                                       join compte k on k.id = l.compte_id where k.numero like %s and (%s::text is null or l.contrat_ref = %s)""", (n + "%", c, c))
    l = chef.post("/api/banques", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": "Kinshasa"}, **H).json()
    r = chef.post("/api/banques/comptes", {"banqueId": l["banques"][0]["id"], "compte": "56010003", "numeroBancaire": "R-CDF-1", "devise": "CDF",
                                           "journalId": l["journaux"][0]["id"], "contactNom": "Mutombo"}, **H)
    assert r.status_code == 200, r.content
    cb = next(x["id"] for x in agent.get("/api/credit/engagements/contexte", **H).json()["banques"] if x["numero"] == "R-CDF-1")
    arreter_fonds_propres("2026-10-31", 100000000000)
    k = T("0412-000318")
    ce = next(x for x in agent.get(f"/api/credit/engagements/beneficiaire/{k}", **H).json()["comptes"] if x["devise"] == "CDF")
    r = agent.post("/api/credit/engagements", {"tiersId": k, "reference": "ES-090", "type": "caution", "description": "Caution de marché", "montant": 1000000, "duree": 6,
                                               "pourcentage": "0", "forfait": 0, "garantie": 30000, "compteEpargneId": ce["id"], "compteGarantiId": ce["id"], "compteBancaireId": cb,
                                               "consultationCrLe": "2026-11-04", "consultationCrRef": "CR-2026-0190", "consentementLe": "2026-11-03",
                                               "consentementRef": "CS-2026-0190"}, **H)
    assert r.status_code == 200, r.content
    eid = r.json()["id"]
    dispo = next(x for x in agent.get(f"/api/credit/engagements/beneficiaire/{k}", **H).json()["comptes"] if x["id"] == ce["id"])["disponible"]
    executer("insert into blocage (compte_id, montant, motif, pose_par) values (%s, %s, 'Essai', %s)", (ce["id"], dispo - 20000, ident("select min(id) from utilisateur")))
    f = agent.post(f"/api/credit/engagements/{eid}/fin", {"motif": "mise_en_jeu", "montant": 100000}, **H)   # 30 000 de garantie, 20 000 disponibles
    assert f.status_code == 200, f.content
    assert (f.json()["creance"], f.json()["creanceRemboursee"], f.json()["utilise"]) == (50000, 0, 100000)
    assert (solde("3900", "engagement:ES-090"), solde("56010003")) == (50000, -100000)
    assert ident("""select sum(l.montant_devise) from ligne_ecriture l where l.contrat_ref = %s and l.sens = 'D'
                    and l.ecriture_id = (select max(ecriture_id) from ligne_ecriture where contrat_ref = 'engagement:ES-090')""", (f"depot:{ce['id']}",)) == 50000
    rem = lambda corps: agent.post(f"/api/credit/engagements/{eid}/creance", corps, **H)
    assert "solde disponible" in rem({"montant": 50000, "compteId": ce["id"]}).json()["message"]
    executer("update blocage set fin = now() where motif = 'Essai'")
    assert "au plus la créance" in rem({"montant": 50001, "compteId": ce["id"]}).json()["message"]
    assert "Compte du client" in rem({"montant": 50000, "compteId": None}).json()["message"]
    r = rem({"montant": 50000, "compteId": ce["id"]})
    assert r.status_code == 200, r.content
    assert (r.json()["creanceRemboursee"], solde("3900", "engagement:ES-090")) == (50000, 0)
    assert "pas de créance" in rem({"montant": 1, "compteId": ce["id"]}).json()["message"]
    assert balance_equilibree(agent)
    assert clients["caisse"].post(f"/api/credit/engagements/{eid}/creance", {"montant": 1, "compteId": ce["id"]}, **H).status_code == 403


def test_engagement_apparente_conseil(clients, journee):
    """Conformité C3 (V024-3) : société de microfinance ou entreprise de microcrédit, l'engagement par signature d'une personne apparentée porte la
    référence de l'approbation préalable du Conseil d'administration (Instr. BCC 51, art. 2 et 8) ; une COOPEC n'est pas visée par l'Instr. 51"""
    from noyau.bd import executer
    agent = clients["agent"]
    k = T("0412-000318")
    ce = next(x for x in agent.get(f"/api/credit/engagements/beneficiaire/{k}", **H).json()["comptes"] if x["devise"] == "CDF")
    base = {"tiersId": k, "type": "caution", "description": "Caution de marché", "montant": 50000000, "duree": 6, "pourcentage": "0", "forfait": 0, "garantie": 0,
            "compteEpargneId": ce["id"], "compteGarantiId": ce["id"], "consultationCrLe": "2026-11-04", "consultationCrRef": "CR-2026-0101", "consentementLe": "2026-11-03"}
    eng = lambda ref, **x: agent.post("/api/credit/engagements", {**base, "reference": ref, "consentementRef": f"CS-{ref}", **x}, **H)
    arreter_fonds_propres("2026-10-31", 100000000000)
    executer("update tiers set apparente = 'administrateur' where id = %s", (k,))
    r = eng("ES-C1")                                                     # COOPEC : comme avant
    assert r.status_code == 200, r.content
    assert r.json()["accordConseilRef"] == ""
    executer("update institution set profil = 'societe_microfinance'")
    assert eng("ES-S1").json()["message"] == "Personne apparentée : référence de l'accord préalable du Conseil d'administration (Instr. BCC 51, art. 8)."
    assert ident("select count(*) from engagement_signature where reference = 'ES-S1'") == 0
    r = eng("ES-S1", accordConseilRef=" CA/2026/7 ")
    assert r.status_code == 200, r.content
    assert r.json()["accordConseilRef"] == "CA/2026/7"
    assert ident("select accord_conseil_ref from engagement_signature where reference = 'ES-S1'") == "CA/2026/7"
    executer("update tiers set apparente = null where id = %s", (k,))   # client non apparenté : sans référence
    assert eng("ES-S2").status_code == 200


def test_engagement_faitiere(clients, journee):
    """Conformité F1 (V030-1) : l'engagement par signature est un crédit (loi 22/069, définitions, 17°) ; COOPEC affiliée, au-delà du plafond ou pour une
    personne apparentée, la référence de l'autorisation de la faîtière (Instr. BCC 0011, art. 8 ; registre T273)"""
    from noyau.bd import executer
    agent = clients["agent"]
    k = T("0412-000318")
    ce = next(x for x in agent.get(f"/api/credit/engagements/beneficiaire/{k}", **H).json()["comptes"] if x["devise"] == "CDF")
    base = {"tiersId": k, "type": "caution", "description": "Caution de marché", "montant": 50000000, "duree": 6, "pourcentage": "0", "forfait": 0, "garantie": 0,
            "compteEpargneId": ce["id"], "compteGarantiId": ce["id"], "consultationCrLe": "2026-11-04", "consultationCrRef": "CR-2026-0101", "consentementLe": "2026-11-03"}
    eng = lambda ref, **x: agent.post("/api/credit/engagements", {**base, "reference": ref, "consentementRef": f"CS-{ref}", **x}, **H)
    arreter_fonds_propres("2026-10-31", 100000000000)
    executer("update tiers set apparente = 'administrateur' where id = %s", (k,))
    assert agent.get("/api/credit/engagements/contexte", **H).json()["faitiere"] == ""
    r = eng("ES-A1")                                                     # sans faîtière d'affiliation : aucune exigence
    assert r.status_code == 200, r.content
    executer("update institution set faitiere_affiliation = 'COOCEC Kinshasa'")
    assert agent.get("/api/credit/engagements/contexte", **H).json()["faitiere"] == "COOCEC Kinshasa"
    assert eng("ES-A2").json()["message"] == "Personne apparentée : référence de l'autorisation de la faîtière (COOCEC Kinshasa) (Instr. BCC 0011, art. 8)."
    assert ident("select count(*) from engagement_signature where reference = 'ES-A2'") == 0
    r = eng("ES-A2", accordFaitiereRef=" FAIT/2026/3 ")
    assert r.status_code == 200, r.content
    assert r.json()["accordFaitiereRef"] == "FAIT/2026/3"
    assert ident("select accord_faitiere_ref from engagement_signature where reference = 'ES-A2'") == "FAIT/2026/3"
    assert [x["accordFaitiereRef"] for x in agent.get("/api/credit/engagements", **H).json() if x["reference"] in ("ES-A1", "ES-A2")] == ["FAIT/2026/3", ""]
    executer("update tiers set apparente = null where id = %s", (k,))
    assert eng("ES-A3").status_code == 200                               # ni apparenté ni au-delà du plafond : sans référence
    arreter_fonds_propres("2026-10-31", 100000000)
    assert eng("ES-A4", accordBccRef="BCC/2026/60").json()["message"] == \
        "Plafond par emprunteur dépassé : référence de l'autorisation de la faîtière (COOCEC Kinshasa) (Instr. BCC 0011, art. 8)."
    assert eng("ES-A4", accordBccRef="BCC/2026/60", accordFaitiereRef="FAIT/2026/4").status_code == 200

def test_faitiere_assujettis(clients, journee):
    """Conformité F1 (V030-2) : une faîtière ne consent du crédit qu'à ses assujettis, une COOPEC ou une COOCEC affiliée (Instr. BCC 0011, art. 1er, 1° et
    art. 18) : la forme juridique de la fiche le dit, à la demande comme à l'engagement par signature ; une COOPEC n'est pas visée (registres T273, T368)"""
    from noyau.bd import executer
    agent, chef = clients["agent"], clients["chef"]
    assert "Coopérative centrale d'épargne et de crédit (COOCEC)" in agent.get("/api/referentiel", **H).json()["listesFiche"]["formeJuridique"]
    k = T("0412-000318")
    arreter_fonds_propres("2026-10-31", 100000000000)
    ce = next(x for x in agent.get(f"/api/credit/engagements/beneficiaire/{k}", **H).json()["comptes"] if x["devise"] == "CDF")
    eng = lambda ref: agent.post("/api/credit/engagements", {"tiersId": k, "reference": ref, "type": "caution", "description": "Caution de marché", "montant": 1000000,
                                                             "duree": 6, "pourcentage": "0", "forfait": 0, "garantie": 0, "compteEpargneId": ce["id"], "compteGarantiId": ce["id"],
                                                             "consultationCrLe": "2026-11-04", "consultationCrRef": "CR-2026-0101", "consentementLe": "2026-11-03",
                                                             "consentementRef": f"CS-{ref}"}, **H)
    pid = chef.post("/api/produits-credit", {**PRODUIT, "clientEntreprise": True}, **H).json()["produits"][0]["id"]
    ctx = agent.get("/api/credit/dossiers/contexte", **H).json()
    pr = next(x for x in ctx["provinces"] if x["nom"] == "Kinshasa")["id"]; vi = next(x for x in ctx["villes"] if x["provinceId"] == pr)["id"]
    e = {"nbHommes": 0, "nbFemmes": 1, "montantHommes": 0, "montantFemmes": 100000000, "nbGroupes": 0}
    dem = lambda: agent.post("/api/credit/dossiers", {"produitId": pid, "tiersId": k, "duree": 12, "provinceId": pr, "villeId": vi, **e, "ressaisie": e,
                                                      "consentementLe": "2026-11-01", "consentementRef": "CR-1", **infos_credit(chef, k)}, **H)
    msg = "Une faîtière ne consent du crédit qu'à ses assujettis, une COOPEC ou une COOCEC affiliée (Instr. BCC 0011, art. 1er, 1° et art. 18)."
    executer("update institution set profil = 'faitiere'")
    assert (dem().json()["message"], eng("ES-P1").json()["message"]) == (msg, msg)                    # personne physique
    executer("update tiers set type = 'morale' where id = %s", (k,))
    executer("insert into tiers_morale (tiers_id, raison_sociale, forme) values (%s, 'Kinsaku SARL', 'Société à responsabilité limitée')", (k,))
    assert (dem().json()["message"], eng("ES-P1").json()["message"]) == (msg, msg)                    # société : pas un assujetti
    assert ident("select count(*) from engagement_signature where reference = 'ES-P1'") == 0
    executer("update tiers_morale set forme = 'Coopérative centrale d''épargne et de crédit (COOCEC)' where tiers_id = %s", (k,))
    r = eng("ES-P1")
    assert r.status_code == 200, r.content
    r = dem()
    assert r.status_code == 200, r.content
    executer("update tiers_morale set forme = 'Coopérative d''épargne et de crédit (COOPEC)' where tiers_id = %s", (k,))
    r = eng("ES-P2")
    assert r.status_code == 200, r.content
    executer("update tiers_morale set forme = 'Société à responsabilité limitée' where tiers_id = %s", (k,))
    executer("update institution set profil = 'coopec'")                # une COOPEC prête à ses membres, sociétés comprises : rien ne change
    r = eng("ES-P3")
    assert r.status_code == 200, r.content

def test_apparentes_filiale_ec(clients, journee):
    """Conformité C3 (V024-7, V024-8) : société de microfinance ou entreprise de microcrédit, une filiale ou une participation qui est un établissement de
    crédit est hors du plafond de 20 % des apparentés et hors de la part déduite des fonds propres de base (Instr. BCC 51, art. 2 et 13, al. 2) ; l'accord
    du Conseil reste exigé (art. 8) ; une COOPEC n'est pas visée par l'Instr. 51 (registre T334)"""
    from datetime import date as D
    from noyau.bd import executer
    from noyau.normes import elements
    agent, conf = clients["agent"], clients["conf"]
    k = T("0412-000318")
    assert conf.post(f"/api/conformite/apparentes/{k}", {"lien": "filiale"}, **H).json()["message"] == ("Lien : actionnaire ou fondateur, administrateur, dirigeant, "
                                                                                                        "personnel, famille, société liée, contrat, ou filiale ou participation établissement de crédit.")
    assert conf.post(f"/api/conformite/apparentes/{k}", {"lien": "filiale_ec"}, **H).status_code == 200
    assert ident("select apparente from tiers where id = %s", (k,)) == "filiale_ec"
    ce = next(x for x in agent.get(f"/api/credit/engagements/beneficiaire/{k}", **H).json()["comptes"] if x["devise"] == "CDF")
    base = {"tiersId": k, "type": "caution", "description": "Caution de marché", "montant": 50000000, "duree": 6, "pourcentage": "0", "forfait": 0, "garantie": 0,
            "compteEpargneId": ce["id"], "compteGarantiId": ce["id"], "consultationCrLe": "2026-11-04", "consultationCrRef": "CR-2026-0101", "consentementLe": "2026-11-03",
            "accordBccRef": "BCC/2026/51"}
    eng = lambda ref, **x: agent.post("/api/credit/engagements", {**base, "reference": ref, "consentementRef": f"CS-{ref}", **x}, **H)
    arreter_fonds_propres("2026-10-31", 200000000)                      # 20 % = 400 000 CDF, sous l'engagement de 500 000 CDF
    assert "art. 25" in eng("ES-F1").json()["message"]                 # COOPEC : la filiale compte
    executer("update institution set profil = 'societe_microfinance'")
    assert "Conseil d'administration" in eng("ES-F1").json()["message"]
    r = eng("ES-F1", accordConseilRef="CA/2026/9")
    assert r.status_code == 200, r.content                               # hors du plafond de 20 % (art. 13, al. 2)
    conf.post(f"/api/conformite/apparentes/{k}", {"lien": "administrateur"}, **H)
    assert "art. 25" in eng("ES-F2", accordConseilRef="CA/2026/9").json()["message"]
    # les normes : la filiale ne compte pas dans les apparentés d'une société de microfinance ; elle compte pour une COOPEC
    conf.post(f"/api/conformite/apparentes/{k}", {"lien": None}, **H)
    executer("update institution set profil = 'coopec'")
    arreter_fonds_propres("2026-10-31", 100000000000)
    cid = credit_debloque(clients, journee)
    comptabiliser_journee(clients, journee)
    u = {"institution_id": ident("select institution_id from credit where id = %s", (cid,))}
    executer("update tiers set apparente = 'filiale_ec' where id = %s", (k,))
    tout = elements(u, D(2026, 11, 5), {})["apparentes"]
    assert tout > 0
    executer("update institution set profil = 'societe_microfinance'")
    assert elements(u, D(2026, 11, 5), {})["apparentes"] == 0
    executer("update tiers set apparente = 'administrateur' where id = %s", (k,))
    assert elements(u, D(2026, 11, 5), {})["apparentes"] == tout


def test_rapports_credit(clients, journee):
    """S101 (p. 121, menu seul) : huit rapports (registre S101-1 à S101-10, CR-13) ; indicateur de gestion selon l'annexe de l'Instr. BCC 004 (CR-26)"""
    from django.db import connection
    agent, caisse = clients["agent"], clients["caisse"]
    cid = credit_debloque(clients, journee)
    cap = ident("select montant from credit where id = %s", (cid,))
    with connection.cursor() as cur:                                     # première échéance due il y a 10 jours
        cur.execute("update echeance set date_due = (date_due - interval '40 days')::date where credit_id = %s", (cid,))
    e1 = lignes_bd("select date_due, capital, interet from echeance where credit_id = %s order by rang limit 1", (cid,))[0]
    r = lambda nom, **k: agent.get(f"/api/credit/rapports/{nom}", k, **H)
    j = r("journal", du="2026-11-01", au="2026-11-05").json()
    assert [c["titre"] for c in j["colonnes"]][:3] == ["Date", "N°Pièce", "N° crédit"] and any(x["v"][2] == "0412/L001/00001" for x in j["lignes"])
    b = r("base", du="2026-11-01", au="2026-11-05").json()["lignes"]
    assert (b[0]["v"][0], b[0]["v"][8], b[0]["v"][9], b[0]["v"][10]) == ("0412/L001/00001", cap, cap, "Débloqué")
    g = r("multicritere", date="2026-11-05", mode="groupe", ordre="degre").json()["lignes"]
    assert [x["v"][:2] for x in g] == [["Impayés", 1]]
    assert "lancer d'abord" in r("synthese", date="2026-11-05").json()["message"]
    agent.post("/api/credit/balance-agee", {"date": "2026-11-05"}, **H)
    s = r("synthese", date="2026-11-05").json()["lignes"]
    assert (s[0]["v"][1], s[0]["v"][2], s[0]["v"][5], s[0]["v"][6], s[0]["v"][7]) == (1, cap, 100, 5, cap * 5 // 100)
    t = r("taux", du="2026-10-01", au="2026-11-05").json()["lignes"]
    assert (t[0]["v"][1], t[0]["v"][2], t[0]["v"][4]) == (e1[1] + e1[2], 0, 0)
    x = r("exigibles", du="2026-10-01", au="2026-11-05").json()["lignes"]
    assert (x[0]["v"][5], x[0]["v"][8], x[0]["v"][9]) == (e1[0].isoformat(), e1[1] + e1[2], 10)
    pv = r("previsionnel", du="2026-11-01", au="2027-12-31").json()["lignes"]
    assert pv[-1]["v"][3] == e1[1] and sum(y["v"][1] for y in pv) == ident("select sum(capital) from echeance where credit_id = %s and date_due > '2026-11-05'", (cid,))
    # Indicateur de gestion : écritures définitives seulement ; le crédit débloqué dans la journée ouverte n'y entre qu'à sa fermeture (T336)
    lire_ind = lambda: {y["v"][1]: y["v"] for y in r("indicateurs", du="2026-11-01", au="2026-11-05").json()["lignes"]}
    ind = lire_ind()
    assert ind["Portefeuille à Risque"][3] == 0 and ind["Nombre d'emprunteurs par agent de crédit"][2] == 0
    with connection.cursor() as cur:
        cur.execute("update journee_comptable set statut = 'fermee' where id = %s", (journee[0]["id"],))
    ind = lire_ind()
    with connection.cursor() as cur:
        cur.execute("update journee_comptable set statut = 'ouverte' where id = %s", (journee[0]["id"],))
    assert ind["Portefeuille à Risque"][4] == 100 and ind["Portefeuille à Risque"][6] == "Non"
    assert ind["Nombre d'emprunteurs par agent de crédit"][4] == 1
    # Registre T248 : dix plus importants débiteurs, prêts aux personnes apparentées (Instr. BCC 002, art. 25 à 29)
    tid, numero = ident("select tiers_id from credit where id = %s", (cid,)), ident("select t.numero from tiers t join credit c on c.tiers_id = t.id where c.id = %s", (cid,))
    db = r("debiteurs", date="2026-11-05").json()
    assert [c["titre"] for c in db["colonnes"]] == ["Rang", "N°Membre", "Noms et postnoms", "Encours de prêts"]
    assert [x["v"][:2] + x["v"][3:] for x in db["lignes"]] == [[1, numero, cap], [None, "", cap]]
    assert r("apparentes", date="2026-11-05").json()["lignes"] == []
    with connection.cursor() as cur:
        cur.execute("update tiers set apparente = 'dirigeant' where id = %s", (tid,))
    ap = r("apparentes", date="2026-11-05").json()["lignes"]
    assert [x["v"] for x in ap] == [[numero, ap[0]["v"][1], "Dirigeant", cap], ["", "Total", "", cap]]
    assert "Date" in r("debiteurs").json()["message"]
    assert "Rapport inconnu" in r("x").json()["message"] and "Du" in r("base", du="2026-11-06", au="2026-11-05").json()["message"]
    assert caisse.get("/api/credit/rapports/base", {"du": "2026-11-01", "au": "2026-11-05"}, **H).status_code == 403


def test_indicateurs_performance(clients, journee):
    """V034 : indicateurs de performance de l'annexe de l'Instr. BCC 004 : rendement du portefeuille sur les intérêts perçus (pas les intérêts courus
    passés aux créances rattachées) ; sans les écritures de clôture de l'exercice ; portefeuille lu sur toute l'institution, quelle que soit l'agence de
    l'utilisateur ; total actif sans compensation entre contrats (PCCI § 4.3.8). Conformité C3 (V027-1) : écritures définitives seulement, une journée
    encore ouverte ne compte pas (Instr. BCC 55, art. 8, al. 2 ; registre T336)"""
    from datetime import date as D
    from django.db import connection
    from noyau import decouverts as dc
    from noyau.bd import executer, une
    from noyau.fin_periode import ecrire as ecrire_cloture
    from noyau.services import compte_du_produit, solde_contrat
    agent, compta = clients["agent"], clients["compta"]
    cid = credit_debloque(clients, journee)
    executer("update credit set debloque_le = '2026-10-16' where id = %s", (cid,))                 # crédit sain, débloqué 20 jours avant la journée
    executer("update echeance set date_due = (date_due - interval '20 days')::date where credit_id = %s", (cid,))
    lit = lambda: {y["v"][1]: y["v"] for y in agent.get("/api/credit/rapports/indicateurs", {"du": "2026-11-01", "au": "2026-11-05"}, **H).json()["lignes"]}
    jid = journee[0]["id"]

    def ind():
        """La journée fermée le temps de la lecture : ses écritures deviennent définitives"""
        st = ident("select statut from journee_comptable where id = %s", (jid,))
        executer("update journee_comptable set statut = 'fermee' where id = %s", (jid,))
        try:
            return lit()
        finally:
            executer("update journee_comptable set statut = %s where id = %s", (st, jid))
    avant = ind()
    assert compta.post("/api/autres/calculs/interets-credits", {"date": "2026-11-05"}, **H).status_code == 200   # intérêts courus non échus : D 3x8, C 71
    assert ident("select interets_courus from credit where id = %s", (cid,)) > 0
    assert ind()["Rendement du portefeuille"][2] == avant["Rendement du portefeuille"][2]                         # pas encore perçus
    # Réévaluation des créances rattachées d'un crédit en devise (PCCI § 7.1) : l'écart va au 723, le numérateur ne bouge pas
    util = une("select u.id, u.login, u.nom, u.institution_id, u.agence_id from utilisateur u where u.login = 'plumbala'"); util["roles"] = ["comptable"]
    r3x8 = ident("""select c.numero from ligne_ecriture l join compte c on c.id = l.compte_id where l.contrat_ref = %s and c.numero ~ '^3[0-2]8'
                    order by c.numero limit 1""", (f"credit:{cid}",))
    avant = ind()
    ecrire_cloture(util, jid, D(2026, 11, 5), "Réévaluation d'essai", "reevaluation", "reevaluation",
                   [{"compte": r3x8, "contrat": f"credit:{cid}", "sens": "D", "devise": "USD", "montant": 0, "cdf": 10_000},
                    {"compte": "723", "sens": "C", "devise": "CDF", "montant": 10_000, "cdf": 10_000}])
    apres = ind()
    assert apres["Rendement du portefeuille"][2] == avant["Rendement du portefeuille"][2]                          # toujours les intérêts perçus
    assert apres["Autosuffisance opérationnelle"][2] == avant["Autosuffisance opérationnelle"][2] + 10_000           # le profit de change est un produit
    # Écriture de clôture de l'exercice (vidage) : produits soldés par le compte 13 ; les indicateurs n'en tiennent pas compte
    p71 = ident("""select c.numero from ligne_ecriture l join compte c on c.id = l.compte_id join ecriture e on e.id = l.ecriture_id
                   where c.numero like '71%%' and e.date_valeur between '2026-11-01' and '2026-11-05' order by c.numero limit 1""")
    r13 = "130"                                                                                   # résultat net : bénéfice (fin_periode.cloturer)
    avant = ind()
    ecrire_cloture(util, journee[0]["id"], D(2026, 11, 5), "Vidage d'essai", "vidage", "cloture_exercice",
                   [{"compte": p71, "sens": "D", "devise": "CDF", "montant": 1_000_000, "cdf": 1_000_000}, {"compte": r13, "sens": "C", "devise": "CDF", "montant": 1_000_000, "cdf": 1_000_000}])
    assert ind() == avant
    # Portefeuille de toute l'institution, même pour l'utilisateur d'une agence dont le client n'est pas membre (registre T213 : états consolidés)
    k = T("0412-000318")
    with connection.cursor() as cur:
        cur.execute("""insert into agence (institution_id, zone_id, code, nom, fuseau) select institution_id, zone_id, '0413', 'Témoin', fuseau from agence
                       where id = (select agence_id from tiers where id = %s) returning id""", (k,))
        b = cur.fetchone()[0]
        cur.execute("update tiers set agence_id = %s where id = %s", (b, k))
        cur.execute("update compte_depot set agence_id = %s where tiers_id = %s", (b, k))
    assert ind() == avant and avant["Taux d'encours de crédit"][2] > 0
    # Compte courant débiteur sur le même compte que des dépôts : le découvert compte à l'actif, contrat par contrat
    kid = C("0412-000319-02")
    kd = une("select c.*, p.famille, p.compte_lie from compte_depot c join produit_epargne p on p.id = c.produit_id where c.id = %s", (kid,))
    executer("update produit_epargne set categorie_compte = 'Courant', solde_negatif = true where id = %s", (kd["produit_id"],))
    solde = solde_contrat(f"depot:{kid}", "CDF", "C")
    assert ident("""select count(distinct contrat_ref) from ligne_ecriture where compte_id in (select compte_id from ligne_ecriture where contrat_ref = %s)""",
                 (f"depot:{kid}",)) > 1                                                     # le compte PCCI porte aussi les dépôts d'autres membres
    ouvert = lit()
    dc.ecrire(util, D(2026, 11, 5), "Découvert d'essai", "provision_credit",        # le compte passe débiteur de 3 000 000 (contrepartie hors actif)
              [{"compte": compte_du_produit(kd), "contrat": f"depot:{kid}", "sens": "D", "devise": "CDF", "montant": solde + 3_000_000},
               {"compte": "130", "contrat": "", "sens": "C", "devise": "CDF", "montant": solde + 3_000_000}])
    assert lit() == ouvert                                                                            # journée encore ouverte : rien ne change
    apres = ind()
    assert apres["Taux d'encaisse oisive"][3] == avant["Taux d'encaisse oisive"][3] + 3_000_000        # le découvert compte au total actif
    assert apres["Taux d'encours de crédit"][3] == apres["Taux des immobilisations"][3] == apres["Taux d'encaisse oisive"][3]
    assert apres["Taux d'encaisse oisive"][2] == avant["Taux d'encaisse oisive"][2]


def test_rapports_epargne_credit(clients, journee):
    """S72-2 et S72-4 lus du module Crédit : épargne obligatoire (S75), dépôt de garantie et caution (S94), crédits en cours par produit et devise"""
    agent, chef = clients["agent"], clients["chef"]
    cid = credit_debloque(clients, journee)
    c = lignes_bd("select montant, epargne_obligatoire from credit where id = %s", (cid,))[0]
    mw, k2 = T("0412-000319"), C("0412-000319-02")
    assert agent.post(f"/api/credit/garanties/{cid}/ajout", {"type": "caution", "cautionId": mw, "compteId": k2, "montant": 1000000}, **H).status_code == 200
    g = agent.get("/api/epargne/rapports/garanties?du=2026-11-01&au=2026-11-05", **H).json()
    assert [(x["credit"], x["montantPret"], x["epargneGarantie"], x["garantieEncours"], x["garantieLiberee"]) for x in g] == \
        [("0412/L001/00001", c[0], c[1], c[1] + 1000000, 0)]
    gid = agent.get(f"/api/credit/garanties/{cid}?type=caution", **H).json()["garanties"][0]["id"]
    agent.post(f"/api/credit/garanties/liberation/{gid}", {"montant": 400000}, **H)
    g = agent.get("/api/epargne/rapports/garanties?du=2026-11-01&au=2026-11-05", **H).json()[0]
    assert (g["garantieEncours"], g["garantieLiberee"]) == (c[1] + 600000, 400000)
    ind = chef.get("/api/epargne/rapports/indicateurs?date=2026-11-05", **H).json()
    assert (ind["garantieEpargne"], ind["caution"]) == (c[1], 600000)
    assert ind["creditsEncours"] == [{"produit": ident("select nom from produit_credit limit 1"), "devise": "CDF", "prets": 1, "encours": c[0]}]


def test_refinancement_retard(clients, journee):
    """CR-15 : un client dont un crédit est en retard n'obtient ni nouvelle demande ni approbation (Instr. BCC 003, art. 5, al. 3)"""
    from django.db import connection
    agent, chef = clients["agent"], clients["chef"]
    cid = credit_debloque(clients, journee)
    pid = ident("select produit_id from credit where id = %s", (cid,))
    ctx = agent.get("/api/credit/dossiers/contexte", **H).json()
    pr = next(x for x in ctx["provinces"] if x["nom"] == "Kinshasa")["id"]; vi = next(x for x in ctx["villes"] if x["provinceId"] == pr)["id"]
    e = {"nbHommes": 0, "nbFemmes": 1, "montantHommes": 0, "montantFemmes": 100000000, "nbGroupes": 0}
    corps = {"produitId": pid, "tiersId": T("0412-000318"), "duree": 12, "provinceId": pr, "villeId": vi, **e, "ressaisie": e, "consentementLe": "2026-11-01", "consentementRef": "CR-1",
             **infos_credit(chef, T("0412-000318"))}
    x = agent.post("/api/credit/dossiers", corps, **H)                   # crédit à jour : la demande passe
    assert x.status_code == 200, x.content
    clients["resp"].post(f"/api/credit/dossiers/{x.json()['id']}/controle", VERIF, **H)
    with connection.cursor() as cur:
        cur.execute("update echeance set date_due = (date_due - interval '40 days')::date where credit_id = %s", (cid,))
    r = agent.post("/api/credit/dossiers", corps, **H)
    assert r.status_code == 422 and "en retard de 10 jours" in r.json()["message"] and "art. 5" in r.json()["message"]
    a = chef.post(f"/api/credit/dossiers/{x.json()['id']}/approbation", {"montantApprouve": 100000000, **DECISION}, **H)
    assert a.status_code == 422 and "en retard" in a.json()["message"]


def test_refinancement_compte_courant_douteux(clients, journee, monkeypatch):
    """V033-1 : le compte courant douteux du client (débiteur sans versement depuis plus de 30 jours) compte comme un crédit en retard : ni demande ni
    approbation, avant comme après Classer et provisionner, jusqu'au recouvrement total (Instr. BCC 003, art. 5, al. 3 ; art. 7, al. 2)"""
    from datetime import date as D
    from noyau import decouverts as dc, dossiers as ds
    from noyau.bd import executer, une
    from noyau.services import compte_du_produit, solde_contrat
    agent, chef = clients["agent"], clients["chef"]          # S99 : droit de l'agent de crédit
    cid = credit_debloque(clients, journee)
    pid = ident("select produit_id from credit where id = %s", (cid,))
    mw, kid = T("0412-000319"), C("0412-000319-02")
    k = une("select c.*, p.famille, p.compte_lie from compte_depot c join produit_epargne p on p.id = c.produit_id where c.id = %s", (kid,))
    executer("update produit_epargne set categorie_compte = 'Courant', solde_negatif = true where id = %s", (k["produit_id"],))
    ctx = agent.get("/api/credit/dossiers/contexte", **H).json()
    pr = next(x for x in ctx["provinces"] if x["nom"] == "Kinshasa")["id"]; vi = next(x for x in ctx["villes"] if x["provinceId"] == pr)["id"]
    e = {"nbHommes": 0, "nbFemmes": 1, "montantHommes": 0, "montantFemmes": 100000000, "nbGroupes": 0}
    corps = {"produitId": pid, "tiersId": mw, "duree": 12, "provinceId": pr, "villeId": vi, **e, "ressaisie": e, "consentementLe": "2026-11-01", "consentementRef": "CR-1",
             **infos_credit(chef, mw)}
    x = agent.post("/api/credit/dossiers", corps, **H)                   # compte courant créditeur : la demande passe
    assert x.status_code == 200, x.content
    clients["resp"].post(f"/api/credit/dossiers/{x.json()['id']}/controle", VERIF, **H)
    util = une("select u.id, u.login, u.nom, u.institution_id, u.agence_id from utilisateur u where u.login = 'plumbala'")
    util["roles"] = ["comptable"]
    solde = solde_contrat(f"depot:{kid}", k["devise"], "C")
    dc.ecrire(util, D(2026, 11, 5), "Découvert d'essai", "provision_credit",        # le compte passe débiteur de 3 000 000
              [{"compte": compte_du_produit(k), "contrat": f"depot:{kid}", "sens": "D", "devise": "CDF", "montant": solde + 3_000_000},
               {"compte": "57000000", "contrat": "", "sens": "C", "devise": "CDF", "montant": solde + 3_000_000}])
    approuver = lambda: chef.post(f"/api/credit/dossiers/{x.json()['id']}/approbation", {"montantApprouve": 100000000, **DECISION}, **H)
    for m in (dc, ds):
        monkeypatch.setattr(m, "jour", lambda u: D(2026, 12, 20))                   # 45 jours sans versement : crédit douteux (art. 7, al. 2)
    for r in (agent.post("/api/credit/dossiers", corps, **H), approuver()):
        assert r.status_code == 422 and "Le compte courant 0412-000319-02 de ce client est un crédit douteux (débiteur sans versement" in r.json()["message"] \
            and "art. 5, al. 3" in r.json()["message"], r.content
    c = agent.post("/api/credit/provisions/decouverts/classement", **H).json()["creances"][0]        # viré au 39 : la créance reste due
    assert solde_contrat(f"depot:{kid}", "CDF", "C") == 0
    for r in (agent.post("/api/credit/dossiers", corps, **H), approuver()):                # le compte n'est plus débiteur : la créance virée au 39 bloque
        assert r.status_code == 422 and r.json()["message"] == (
            "La créance du compte courant 0412-000319-02 de ce client, virée en créances douteuses (Instr. BCC 003, art. 7, al. 2), n'est pas recouvrée : "
            "aucun nouveau crédit ne peut servir à rembourser un crédit en retard (Instr. BCC 003, art. 5, al. 3)."), r.content
    dc.ecrire(util, D(2026, 11, 5), "Versement d'essai", "provision_credit",
              [{"compte": "57000000", "contrat": "", "sens": "D", "devise": "CDF", "montant": 3_000_000},
               {"compte": compte_du_produit(k), "contrat": f"depot:{kid}", "sens": "C", "devise": "CDF", "montant": 3_000_000}])
    assert agent.post(f"/api/credit/provisions/decouverts/{c['id']}/recouvrement", {"montant": 3_000_000}, **H).json()["creances"] == []
    assert approuver().status_code == 200                                         # recouvrement total : l'approbation passe


def test_bureaux_credit(clients, journee):
    """Instr. BCC 65, art. 3, 5, 8 et 10 (registre T387) : extraction du mois pour les bureaux d'information sur le crédit, crédits par mise à disposition
    des fonds et par signature, comptes ordinaires débiteurs, membres d'un groupe sans personnalité juridique ; transmission au plus tard quinze jours
    après la fin du mois, notée avec son bureau, plusieurs fois s'il le faut"""
    from datetime import date as D
    from django.db import connection
    from noyau import decouverts as dc
    from noyau.bd import executer, une
    from noyau.services import compte_du_produit, solde_contrat
    chef, agent, caisse = clients["chef"], clients["agent"], clients["caisse"]
    cid = credit_debloque(clients, journee)
    k = T("0412-000318")
    with connection.cursor() as cur:                                    # débloqué le 10/10, première échéance le 20/10, impayée
        cur.execute("update credit set debloque_le = '2026-10-10' where id = %s", (cid,))
        cur.execute("update echeance set date_due = (date_due - ((select min(date_due) from echeance where credit_id = %s) - date '2026-10-20') * interval '1 day')::date where credit_id = %s", (cid, cid))
    e1 = lignes_bd("select capital + interet from echeance where credit_id = %s and rang = 1", (cid,))[0][0]
    ext = lambda m, c=chef: c.get(f"/api/conformite/bureaux-credit?mois={m}", **H).json()
    o = ext("2026-10")
    assert (o["echeance"], o["enRetard"], o["transmissions"]) == ("2026-11-15", False, [])        # quinze jours après la fin du mois (art. 8)
    x = next(y for y in o["lignes"] if y["reference"] == ident("select numero from credit where id = %s", (cid,)))
    montant = ident("select montant from credit where id = %s", (cid,))
    assert (x["nature"], x["personne"], x["misEnPlaceLe"], x["encours"], x["impayesMois"], x["joursRetard"], x["consentement"]) == \
        ("Mise à disposition des fonds", "Personne physique", "2026-10-10", montant, e1, 11, "Oui")
    assert x["membre"] == "0412-000318" and x["pieceNumero"]
    s = ext("2026-09")
    assert s["lignes"] == [] and s["enRetard"]                         # rien transmis, échéance du 15/10 passée
    # passé en perte avant le mois : absent
    executer("update credit set radie_le = '2026-10-31' where id = %s", (cid,))
    assert ext("2026-10")["lignes"][0]["perteLe"] == "2026-10-31" and not [y for y in ext("2026-11")["lignes"] if y["nature"] == "Mise à disposition des fonds"]
    executer("update credit set radie_le = null where id = %s", (cid,))
    # groupe sans personnalité juridique : une ligne par membre, avec sa part (art. 3, « client »)
    mb = {**REP, "nom": "Mbuyi", "prenom": "Anne", "pieceType": "Carte d'électeur", "pieceNumero": "1-0412-7777", "qualite": "", "copiePouvoir": None}
    g = agent.post("/api/tiers/groupes", {**FICHE, "typeClient": "", "formeJuridique": "Groupement sans personnalité juridique", "nom": "Grp Kinsaku 7",
                                          "adresse": "Matete", "origineFonds": "", "membres": [mb, {**mb, "nom": "Kabila", "prenom": "Rose", "pieceNumero": "1-0412-8888"}],
                                          "nbFemmes": 2}, **H)
    assert g.status_code == 200, g.content
    r1 = ident("select min(id) from representant where tiers_id = %s and role = 'membre'", (g.json()["id"],))
    with connection.cursor() as cur:                                    # la seconde part, notée avant l'id du membre : retrouvée par son nom
        cur.execute("update credit set tiers_id = %s, parts = %s::jsonb where id = %s",
                    (g.json()["id"], f'[{{"membre": "Mbuyi Anne", "montant": {montant - 1000000}, "representantId": {r1}}}, {{"membre": "Kabila Rose", "montant": 1000000}}]', cid))
    gl = [y for y in ext("2026-10")["lignes"] if y["tiersId"] == g.json()["id"]]
    assert [(y["nom"], y["pieceNumero"], y["part"]) for y in gl] == [("Mbuyi", "1-0412-7777", montant - 1000000), ("Kabila", "1-0412-8888", 1000000)]
    assert sum(y["part"] for y in gl) == montant
    executer("update credit set tiers_id = %s, parts = '[]' where id = %s", (k, cid))
    # crédit par signature en cours, d'une personne morale sans numéro d'impôt : « À compléter » le cite
    sig = {**REP, "nom": "Ilunga", "prenom": "Paul", "pieceType": "Passeport", "pieceNumero": "OP9", "signature": "data:image/png;base64,iVBORw0KGgo="}
    e = agent.post("/api/tiers/entreprises", {**FICHE, **ACTIVITE, "typeClient": "Entreprises privées", "zone": "Matete", "nom": "Boulangerie Kinsaku SARL",
                   "formeJuridique": "Société à responsabilité limitée", "registre": "CD/KNG/RCCM/24-B-00001", "adresse": "Matete, avenue Kinsaku",
                   "dirigeant": {**sig, "signature": None}, "signataires": [sig], "idNat": "01-83-N12345A"}, **H)
    assert e.status_code == 200, e.content
    kc = C("0412-000318-02")
    executer("""insert into engagement_signature (institution_id, reference, tiers_id, type, description, date_debut, date_fin, duree_mois, montant, devise,
                compte_epargne_id, compte_garanti_id, saisi_par) select institution_id, 'ES-BIC', %s, 'caution', 'Caution', '2026-10-01', '2027-03-31', 6, 50000000, 'CDF',
                %s, %s, id from utilisateur where login = 'jpmukendi'""", (e.json()["id"], kc, kc))
    es = next(y for y in ext("2026-10")["lignes"] if y["reference"] == "ES-BIC")
    assert (es["nature"], es["personne"], es["denomination"], es["encours"], es["finLe"], es["consentement"]) == \
        ("Signature", "Personne morale", "Boulangerie Kinsaku SARL", 50000000, "2027-03-31", "Non")
    assert es["aCompleter"] == "Numéro d'impôt"
    # compte ordinaire débiteur à la fin du mois
    kid = C("0412-000319-02")
    kk = une("select c.*, p.famille, p.compte_lie from compte_depot c join produit_epargne p on p.id = c.produit_id where c.id = %s", (kid,))
    executer("update produit_epargne set categorie_compte = 'Courant', solde_negatif = true where id = %s", (kk["produit_id"],))
    util = une("select u.id, u.login, u.nom, u.institution_id, u.agence_id from utilisateur u where u.login = 'plumbala'"); util["roles"] = ["comptable"]
    solde = solde_contrat(f"depot:{kid}", kk["devise"], "C")
    dc.ecrire(util, D(2026, 11, 5), "Découvert d'essai", "provision_credit",
              [{"compte": compte_du_produit(kk), "contrat": f"depot:{kid}", "sens": "D", "devise": "CDF", "montant": solde + 3_000_000},
               {"compte": "57000000", "contrat": "", "sens": "C", "devise": "CDF", "montant": solde + 3_000_000}])
    cd = [y for y in ext("2026-11")["lignes"] if y["nature"] == "Compte ordinaire débiteur"]
    assert [(y["reference"], y["encours"]) for y in cd] == [("0412-000319-02", 3_000_000)]
    # groupement solidaire (plan 3.12) : ses membres sont des fiches, sans membre noté sur la fiche du groupe ; une ligne par membre, sinon une ligne
    # à compléter, jamais rien (art. 5 et 9 : tout crédit, informations exhaustives)
    m1, m2 = k, T("0412-000319")
    gs = agent.post("/api/tiers/groupes", {**FICHE, "typeClient": "Groupement solidaire", "formeJuridique": "Groupement sans personnalité juridique",
                                           "nom": "Grp Solidaire BIC", "adresse": "Matete", "origineFonds": "", "membres": [], "membresSolidaires": [m1, m2],
                                           "nbFemmes": 1}, **H)
    assert gs.status_code == 200, gs.content
    gs = gs.json()["id"]
    executer("update compte_depot set tiers_id = %s where id = %s", (gs, kid))
    cd = [y for y in ext("2026-11")["lignes"] if y["nature"] == "Compte ordinaire débiteur"]
    noms = [ident("select nom from tiers_personne where tiers_id = %s", (x,)) for x in (m1, m2)]
    assert [(y["tiersId"], y["reference"], y["personne"], y["nom"], y["part"]) for y in cd] == \
        [(gs, "0412-000319-02", "Personne physique", noms[0], None), (gs, "0412-000319-02", "Personne physique", noms[1], None)]
    assert all(y["pieceNumero"] for y in cd)
    executer("delete from groupe_solidaire_membre where groupe_id = (select id from groupe_solidaire where tiers_id = %s)", (gs,))
    cd = [y for y in ext("2026-11")["lignes"] if y["nature"] == "Compte ordinaire débiteur"]
    assert [(y["tiersId"], y["nom"], y["aCompleter"]) for y in cd] == \
        [(gs, "", "Nom, Post-nom, Prénom, Date de naissance, Lieu de naissance, Type de pièce, Numéro de pièce")]
    executer("update compte_depot set tiers_id = %s where id = %s", (m2, kid))
    # transmission : mois fini, bureau, date et référence ; plusieurs par mois et par bureau (art. 10)
    refus = lambda corps: chef.post("/api/conformite/bureaux-credit/transmissions", corps, **H).json()["message"]
    base = {"mois": "2026-10", "bureau": "BIC Kinshasa", "transmisLe": "2026-11-05", "reference": "BIC-2026-10"}
    assert refus({**base, "mois": "2026-13"}) == "Mois invalide (AAAA-MM)."
    assert refus({**base, "mois": "2026-11"}) == "Le mois n'est pas fini : sa transmission suit la fin du mois (Instr. BCC 65, art. 8)."
    assert refus({**base, "bureau": " "}) == "À remplir : bureau, date et référence de la transmission (Instr. BCC 65, art. 8)."
    assert refus({**base, "transmisLe": "2026-11-06"}) == "La date de la transmission ne peut pas dépasser la journée ouverte."
    assert refus({**base, "transmisLe": "2026-10-31"}) == "La date de la transmission suit la fin du mois transmis (Instr. BCC 65, art. 8)."
    for le in ("2026-11-31", "2026-02-30"):                            # bien formée mais qui n'existe pas : refusée, pas d'erreur du serveur
        assert refus({**base, "transmisLe": le}) == "À remplir : bureau, date et référence de la transmission (Instr. BCC 65, art. 8)."
    assert chef.post("/api/conformite/bureaux-credit/transmissions", base, **H).status_code == 200
    r = chef.post("/api/conformite/bureaux-credit/transmissions", {**base, "reference": "BIC-2026-10-B"}, **H)
    assert r.status_code == 200 and [t["reference"] for t in r.json()["transmissions"]] == ["BIC-2026-10", "BIC-2026-10-B"]
    assert caisse.get("/api/conformite/bureaux-credit?mois=2026-10", **H).status_code == 403
    # agence : le membre d'une autre agence n'y est pas (registre T213)
    with connection.cursor() as cur:
        cur.execute("""insert into agence (institution_id, zone_id, code, nom, fuseau) select institution_id, zone_id, '0413', 'Témoin', fuseau from agence
                       where id = (select agence_id from tiers where id = %s) returning id""", (k,))
        cur.execute("update tiers set agence_id = %s where id = %s", (cur.fetchone()[0], k))
    assert not [y for y in ext("2026-10")["lignes"] if y["tiersId"] == k]


def test_centrale_risques(clients, journee):
    """Écart E26, CR-10 : octroi, chaque remboursement, engagement par signature, modification du client pendant le crédit ; déclaration notée
    (Instr. BCC 05, annexe I, art. 1, 4, 5, 7 et 10)"""
    from django.db import connection
    chef, caisse, agent = clients["chef"], clients["caisse"], clients["agent"]
    cid = credit_debloque(clients, journee)
    k = T("0412-000318")
    r = caisse.post(f"/api/guichet/remboursement/{cid}", {"cle": cle(), "mandataire": "Moi-même", "montant": 5000000, "coupures": {"20000": 2, "10000": 1}}, **H)
    assert r.status_code == 200, r.content
    uid = ident("select min(id) from utilisateur")
    with connection.cursor() as cur:
        for t in (k, T("0412-000320")):
            cur.execute("insert into tiers_modification (tiers_id, avant, apres, modifie_par, valide_par, valide_le) values (%s, '{}', '{}', %s, %s, '2026-11-05 10:00')", (t, uid, uid))
    l = chef.get("/api/conformite/centrale-risques?du=2026-11-01&au=2026-11-05&statut=a_declarer", **H).json()
    assert sorted(x["type"] for x in l) == ["blocage_garantie", "modification", "octroi", "remboursement"]       # le client sans crédit n'y est pas
    rb = next(x for x in l if x["type"] == "remboursement")
    assert (rb["typeLibelle"], rb["montant"], rb["reference"]) == ("Remboursement", 5000000, "0412/L001/00001")
    refus = lambda corps: chef.post("/api/conformite/centrale-risques/declarations", corps, **H).json()["message"]
    ev = [{"type": x["type"], "objetId": x["objetId"]} for x in l]
    assert "date et référence" in refus({"evenements": ev, "date": "2026-11-05", "reference": ""})
    assert "précède" in refus({"evenements": ev, "date": "2026-11-04", "reference": "CR-1"})
    assert chef.post("/api/conformite/centrale-risques/declarations", {"evenements": ev, "date": "2026-11-05", "reference": "CR-2026-11-05"}, **H).status_code == 200
    assert "déjà déclaré" in refus({"evenements": ev[:1], "date": "2026-11-05", "reference": "CR-2"})
    assert chef.get("/api/conformite/centrale-risques?du=2026-11-01&au=2026-11-05&statut=a_declarer", **H).json() == []
    assert caisse.get("/api/conformite/centrale-risques?du=2026-11-01&au=2026-11-05", **H).status_code == 403
    # agence : les événements d'un membre d'une autre agence ne sont pas montrés au chef de cette agence (registre T213)
    assert {x["tiersId"] for x in chef.get("/api/conformite/centrale-risques?du=2026-11-01&au=2026-11-05", **H).json()} == {k}
    with connection.cursor() as cur:
        cur.execute("""insert into agence (institution_id, zone_id, code, nom, fuseau) select institution_id, zone_id, '0413', 'Témoin', fuseau from agence
                       where id = (select agence_id from tiers where id = %s) returning id""", (k,))
        cur.execute("update tiers set agence_id = %s where id = %s", (cur.fetchone()[0], k))
    assert chef.get("/api/conformite/centrale-risques?du=2026-11-01&au=2026-11-05", **H).json() == []


def test_centrale_credit_douteux(clients, journee):
    """Registre T281 : crédit douteux à déclarer à la BCC au 31e jour de retard, une fois, jamais « en retard » (Instr. BCC 13, art. 2 a ; Instr. BCC 003,
    art. 7) ; échéance payée avant le 31e jour : rien ; crédit prorogé : retard compté sur l'échéancier initial (art. 12)"""
    from datetime import timedelta
    from django.db import connection
    chef, agent, caisse = clients["chef"], clients["agent"], clients["caisse"]
    cid = credit_debloque(clients, journee)
    with connection.cursor() as cur:                                     # première échéance due ce jour, payée ce jour
        cur.execute("update echeance set date_due = (date_due - ((select min(date_due) from echeance where credit_id = %s) - date '2026-11-05') * interval '1 day')::date where credit_id = %s", (cid, cid))
    echu = sum(caisse.get(f"/api/credit/remboursement/{cid}", **H).json()["du"].values())
    assert caisse.post(f"/api/guichet/remboursement/{cid}", {"cle": cle(), "mandataire": "Moi-même", "montant": echu, "coupures": {"50": -(-echu // 5000)}}, **H).status_code == 200
    e2 = lambda: lignes_bd("select date_due from echeance where credit_id = %s and rang = 2", (cid,))[0][0]

    def recule(n):                                                       # échéances et paiement reculés de n jours : la première reste payée à sa date
        with connection.cursor() as cur:
            cur.execute("update echeance set date_due = (date_due - %s * interval '1 day')::date where credit_id = %s", (n, cid))
            cur.execute("update remboursement set date_reglement = (date_reglement - %s * interval '1 day')::date where credit_id = %s", (n, cid))
    dt = lambda: [(x["typeLibelle"], x["date"], x["enRetard"], x["objetId"]) for x in chef.get("/api/conformite/centrale-risques?du=2026-01-01&au=2026-11-05", **H).json()
                  if x["type"] == "douteux"]
    recule((e2() - __import__("datetime").date(2026, 10, 6)).days)      # deuxième échéance impayée depuis 30 jours : rien
    assert dt() == []
    recule(1)                                                            # 31e jour : crédit douteux
    assert dt() == [("Crédit douteux", "2026-11-05", False, cid)]
    recule(5)
    d = (e2() + timedelta(days=31)).isoformat()
    assert dt() == [("Crédit douteux", d, False, cid)]                   # une seule fois, jamais en retard
    with connection.cursor() as cur:                                     # la première payée 20 jours après sa date, avant son 31e jour : rien pour elle
        cur.execute("update remboursement set date_reglement = (select date_due from echeance where credit_id = %s and rang = 1) + 20 where credit_id = %s", (cid, cid))
    assert dt() == [("Crédit douteux", d, False, cid)]
    # prorogation : les échéances avancent, le retard reste compté sur l'échéancier initial
    assert agent.post(f"/api/credit/litigieux/{cid}/prorogation", {"mois": 2, "motif": "Marché incendié", "demandeLe": "2026-11-04"}, **H).status_code == 200
    assert e2() > __import__("datetime").date(2026, 11, 5) and dt() == [("Crédit douteux", d, False, cid)]
    ok = lambda o: chef.post("/api/conformite/centrale-risques/declarations", {"evenements": [{"type": "douteux", "objetId": o}], "date": "2026-11-05", "reference": "BCC-D1"}, **H)
    assert ok(cid).status_code == 200 and "Événement inconnu" in ok(cid + 1).json()["message"]


def test_centrale_credit_recu_index(clients, journee):
    """Instr. BCC 13, art. 8 (registre T283) : un crédit reçu en faveur d'une personne mise à l'index à la demande d'un autre organisme s'inscrit à la
    Centrale des risques, pour en informer le jour même la personne et le requérant ; dirigeant ou associé visé compris ; rien quand l'institution est
    le requérant, ni après le retrait"""
    from django.db import connection
    chef, caisse, agent = clients["chef"], clients["caisse"], clients["agent"]
    lr = lambda route, corps: agent.post(f"/api/credit/liste-rouge/{route}", corps, **H)
    k318, k319 = T("0412-000318"), T("0412-000319")
    r = lr("ajout", {"tiersId": k318, "motif": "Mise à l'index", "referenceBcc": "BCC/MI/2026/20"})
    assert r.status_code == 422 and "Organisme requérant" in r.json()["message"], r.content
    l = lr("ajout", {"tiersId": k318, "motif": "Mise à l'index", "referenceBcc": "BCC/MI/2026/20", "requerant": "Banque X"}).json()
    assert (l[0]["requerant"], l[0]["requerantInstitution"]) == ("Banque X", False)
    depot = lambda compte: caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C(compte), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H)
    recus = lambda au: [(x["typeLibelle"], x["reference"], x["montant"], x["enRetard"]) for x in
                        chef.get(f"/api/conformite/centrale-risques?du=2026-11-01&au={au}", **H).json() if x["type"] == "credit_recu_index"]
    assert depot("0412-000318-02").status_code == 200
    assert recus("2026-11-05") == [("Crédit reçu, personne mise à l'index", "0412-000318-02", 1000000, False)]
    piece = ident("select piece_numero from tiers_personne where tiers_id = %s", (k319,))     # associé d'une société mise à l'index, reconnu par sa pièce
    assert lr("ajout", {"tiersId": T("0412-000320"), "motif": "Mise à l'index", "referenceBcc": "BCC/MI/2026/21", "requerant": "Banque Y",
                        "personnesVisees": [{"nom": "Mwamba", "piece": piece}]}).status_code == 200
    assert depot("0412-000319-02").status_code == 200
    assert [x[1] for x in recus("2026-11-05")] == ["0412-000318-02", "0412-000319-02"]
    assert lr("retrait", {"tiersId": k318, "motif": "Levée", "leveeReference": "BCC/LV/2026/20", "leveeLe": "2026-11-05"}).status_code == 200
    with connection.cursor() as cur:
        cur.execute("update journee_comptable set date_comptable = '2026-11-06' where id = %s", (journee[0]["id"],))
    assert depot("0412-000318-02").status_code == 200                              # après le retrait : rien
    assert lr("ajout", {"tiersId": k318, "motif": "Mise à l'index", "referenceBcc": "BCC/MI/2026/22", "requerantInstitution": True}).json()[0]["requerant"] == ""
    assert depot("0412-000318-02").status_code == 200                              # l'institution est le requérant : rien
    assert recus("2026-11-06") == [("Crédit reçu, personne mise à l'index", "0412-000318-02", 1000000, True), ("Crédit reçu, personne mise à l'index", "0412-000319-02", 1000000, True)]
    ev = [{"type": x["type"], "objetId": x["objetId"]} for x in chef.get("/api/conformite/centrale-risques?du=2026-11-01&au=2026-11-06", **H).json() if x["type"] == "credit_recu_index"]
    assert chef.post("/api/conformite/centrale-risques/declarations", {"evenements": ev, "date": "2026-11-06", "reference": "INF-2026-1"}, **H).status_code == 200
    assert [x[3] for x in recus("2026-11-06")] == [False, False]


def test_centrale_modification_credit_solde(clients, journee):
    """Registre T279 : la modification du client se déclare quand un crédit était en cours à sa date, même soldé depuis (Instr. BCC 05, annexe I, art. 7, al. 2)"""
    from django.db import connection
    chef = clients["chef"]
    cid = credit_debloque(clients, journee)
    k = T("0412-000318")
    r = clients["caisse"].post(f"/api/guichet/remboursement/{cid}", {"cle": cle(), "mandataire": "Moi-même", "montant": 5000000, "coupures": {"20000": 2, "10000": 1}}, **H)
    assert r.status_code == 200, r.content
    uid = ident("select min(id) from utilisateur")
    with connection.cursor() as cur:                                     # une modification le jour du dernier remboursement, une le lendemain ; puis le crédit est soldé
        for le in ("2026-11-05 10:00", "2026-11-06 10:00"):
            cur.execute("insert into tiers_modification (tiers_id, avant, apres, modifie_par, valide_par, valide_le) values (%s, '{}', '{}', %s, %s, %s)", (k, uid, uid, le))
        cur.execute("update credit set statut = 'solde' where id = %s", (cid,))
    mod = lambda: [x["date"] for x in chef.get("/api/conformite/centrale-risques?du=2026-11-01&au=2026-11-30", **H).json() if x["type"] == "modification"]
    assert mod() == ["2026-11-05"]                                       # pendant le crédit : reste à déclarer ; après le solde : rien
    with connection.cursor() as cur:                                     # passé en perte le 06/11 : en cours jusque-là
        cur.execute("update credit set statut = 'passe_en_perte', radie_le = '2026-11-06' where id = %s", (cid,))
    assert mod() == ["2026-11-05", "2026-11-06"]


def test_centrale_radiation(clients, journee):
    """Registre T277 : radiation d'un client à encours nul depuis trois ans, sans engagement en cours (Instr. BCC 05, annexe I, art. 6 et art. 3, 9°).
    Un crédit passé en perte garde son encours ; la radiation, facultative, n'est jamais « en retard »"""
    from django.db import connection
    chef, agent = clients["chef"], clients["agent"]
    cid = credit_debloque(clients, journee)
    k = T("0412-000318")
    rad = lambda au: [(x["date"], x["enRetard"]) for x in chef.get(f"/api/conformite/centrale-risques?du=2020-01-01&au={au}", **H).json() if x["type"] == "radiation"]
    r = clients["caisse"].post(f"/api/guichet/remboursement/{cid}", {"cle": cle(), "mandataire": "Moi-même", "montant": 5000000, "coupures": {"20000": 2, "10000": 1}}, **H)
    assert r.status_code == 200, r.content
    with connection.cursor() as cur:                                     # crédit soldé le 01/06/2022
        cur.execute("update remboursement set date_reglement = '2022-06-01' where credit_id = %s", (cid,))
        cur.execute("update credit set statut = 'solde' where id = %s", (cid,))
    assert rad("2026-11-05") == [("2025-06-01", False)]                  # trois ans après, jamais en retard
    # un nouveau crédit autorisé (visa du service financier), pas encore débloqué : nouvel engagement, pas de radiation (art. 3, 6° ; registre T391)
    with connection.cursor() as cur:
        cols = lambda t, sauf: ", ".join(r[0] for r in lignes_bd(f"""select quote_ident(column_name) from information_schema.columns where table_schema = current_schema()
                                                                       and table_name = '{t}' and is_identity = 'NO' and is_generated = 'NEVER'
                                                                       and column_name not in ({sauf}) order by ordinal_position"""))
        cd = cols("demande_credit", "'numero'")
        cur.execute(f"""insert into demande_credit ({cd}, numero) select {cd}, numero || '-B' from demande_credit
                        where id = (select demande_id from credit where id = %s) returning id""", (cid,))
        d2 = cur.fetchone()[0]
        cc = cols("credit", "'numero', 'statut', 'debloque_le', 'demande_id'")
        cur.execute(f"insert into credit ({cc}, numero, statut, demande_id) select {cc}, numero || '-B', 'vise', %s from credit where id = %s returning id", (d2, cid))
        c2 = cur.fetchone()[0]
        cv = cols("visa_credit", "'credit_id'")
        cur.execute(f"insert into visa_credit ({cv}, credit_id) select {cv}, %s from visa_credit where credit_id = %s and niveau = 'service_financier'", (c2, cid))
    assert rad("2030-12-31") == []
    with connection.cursor() as cur:                                     # refusé : plus d'engagement, la radiation revient
        cur.execute("update visa_credit set avis = 'refuse' where credit_id = %s", (c2,))
    assert rad("2026-11-05") == [("2025-06-01", False)]
    with connection.cursor() as cur:
        cur.execute("delete from visa_credit where credit_id = %s", (c2,))
        cur.execute("delete from credit where id = %s", (c2,))
        cur.execute("delete from demande_credit where id = %s", (d2,))
    # agence : la radiation d'un membre d'une autre agence n'est pas montrée (registre T213)
    with connection.cursor() as cur:
        ag = ident("select agence_id from tiers where id = %s", (k,))
        cur.execute("""insert into agence (institution_id, zone_id, code, nom, fuseau) select institution_id, zone_id, '0413', 'Témoin', fuseau from agence
                       where id = %s returning id""", (ag,))
        cur.execute("update tiers set agence_id = %s where id = %s", (cur.fetchone()[0], k))
    assert rad("2026-11-05") == []
    with connection.cursor() as cur:
        cur.execute("update tiers set agence_id = %s where id = %s", (ag, k))
    arreter_fonds_propres("2026-10-31", 100000000000)
    ce = next(x for x in agent.get(f"/api/credit/engagements/beneficiaire/{k}", **H).json()["comptes"] if x["devise"] == "CDF")
    e = agent.post("/api/credit/engagements", {"tiersId": k, "reference": "ES-R1", "type": "caution", "description": "Caution", "montant": 1000000, "duree": 6,
                                               "compteEpargneId": ce["id"], "compteGarantiId": ce["id"], "consultationCrLe": "2026-11-05", "consultationCrRef": "CR-R1",
                                               "consentementLe": "2026-11-05", "consentementRef": "CS-R1"}, **H)
    assert e.status_code == 200, e.content
    assert rad("2030-12-31") == []                                       # engagement en cours : pas de radiation
    with connection.cursor() as cur:                                     # engagement terminé un an après le solde : la radiation recule d'autant
        cur.execute("update engagement_signature set cloture_le = '2023-06-01' where id = %s", (e.json()["id"],))
    assert rad("2026-11-05") == [("2026-06-01", False)]
    with connection.cursor() as cur:                                     # crédit passé en perte : encours non nul, jamais radié
        cur.execute("update credit set statut = 'passe_en_perte', radie_le = '2021-01-01' where id = %s", (cid,))
    assert rad("2031-12-31") == []


def test_centrale_autorisation_refusee(clients, journee):
    """Registre T276 : un refus du service financier arrête le crédit ; rien n'est autorisé, rien ne se déclare (Instr. BCC 05, annexe I, art. 3, 6°)"""
    chef = clients["chef"]
    cid = credit_mis_en_place(clients)
    r = clients["agent"].post(f"/api/credit/garanties/{cid}/ajout", {"type": "caution", "cautionId": T("0412-000319"), "compteId": C("0412-000319-02"),
                                                                    "montant": 1000000, "dateOperation": "2026-11-03"}, **H)
    assert r.status_code == 200, r.content
    r = clients["cc"].post(f"/api/credit/visas/{cid}/service_financier", {"avis": "refuse", "motif": "Garanties insuffisantes"}, **H)
    assert r.status_code == 200 and r.json()["statut"] == "refuse", r.content
    assert [x for x in chef.get("/api/conformite/centrale-risques?du=2026-01-01&au=2030-12-31", **H).json()
            if x["type"] in ("autorisation", "garantie", "nantissement", "blocage_garantie")] == []    # ni l'autorisation, ni ses sûretés (T274)
    assert "Événement inconnu" in chef.post("/api/conformite/centrale-risques/declarations", {"evenements": [{"type": "autorisation", "objetId": cid}],
                                                                                            "date": "2026-11-05", "reference": "CR-AUT-2"}, **H).json()["message"]


def test_centrale_impayes_suretes(clients, journee):
    """Registre T274 : sûretés et échéances impayées à déclarer (Instr. BCC 05, art. 1er, 3e et 4e tirets ; annexe I, art. 3, 8° ; Instr. BCC 003, art. 6).
    La sûreté d'un crédit se déclare dès qu'il est autorisé (visa du service financier) ; l'échéance que les paiements faits à sa date ne couvrent pas,
    le lendemain ; crédit prorogé : la date de l'échéancier initial"""
    from django.db import connection
    chef, agent, caisse = clients["chef"], clients["agent"], clients["caisse"]
    cid = credit_mis_en_place(clients)
    cr = lambda t: [(x["typeLibelle"], x["date"], x["montant"], x["reference"]) for x in chef.get("/api/conformite/centrale-risques?du=2026-01-01&au=2026-11-05", **H).json()
                    if x["type"] == t]
    r = agent.post(f"/api/credit/garanties/{cid}/ajout", {"type": "caution", "cautionId": T("0412-000319"), "compteId": C("0412-000319-02"), "montant": 1000000,
                                                          "dateOperation": "2026-11-03"}, **H)
    assert r.status_code == 200, r.content
    assert cr("garantie") == [] and cr("autorisation") == []            # crédit pas encore autorisé
    assert clients["cc"].post(f"/api/credit/visas/{cid}/service_financier", {"avis": "accepte"}, **H).json()["statut"] == "vise"
    with connection.cursor() as cur:
        cur.execute("update visa_credit set le = '2026-11-04 10:00+01' where credit_id = %s and niveau = 'service_financier'", (cid,))
    assert cr("garantie") == [("Garantie constituée", "2026-11-04", 1000000, "0412/L001/00001")]     # datée du visa, après son ajout
    # Crédit autorisé dès le visa du service financier (Instr. BCC 05, annexe I, art. 3, 6° et art. 4, 2° ; registre T276)
    assert cr("autorisation") == [("Crédit autorisé", "2026-11-04", ident("select montant from credit where id = %s", (cid,)), "0412/L001/00001")]
    assert chef.post("/api/conformite/centrale-risques/declarations", {"evenements": [{"type": "autorisation", "objetId": cid}], "date": "2026-11-05",
                                                                       "reference": "CR-AUT-1"}, **H).status_code == 200
    assert [x["referenceDeclaration"] for x in chef.get("/api/conformite/centrale-risques?du=2026-11-04&au=2026-11-04&statut=declare", **H).json()] == ["CR-AUT-1"]
    caisse.post(f"/api/credit/deblocage/{cid}/frais", **H)
    ident("update credit set contrat_remis_le = date '2026-01-01' where id = %s returning id", (cid,))   # Instr. BCC 40, art. 14 (q20)
    net = caisse.get(f"/api/credit/deblocage/{cid}", **H).json()["retenues"]["net"]
    cp, _ = billets(caisse.get(f"/api/caisses/{journee[1]['id']}/theorique?devise=CDF", **H).json(), net)
    assert caisse.post(f"/api/guichet/deblocage/{cid}", {"cle": cle(), "coupures": cp}, **H).status_code == 200
    assert cr("blocage_garantie") == [("Épargne bloquée en garantie", "2026-11-05", 10000000, "0412/L001/00001")]
    gid = ident("select id from garantie where credit_id = %s", (cid,))
    assert agent.post(f"/api/credit/garanties/liberation/{gid}", {"montant": 400000}, **H).status_code == 200
    assert cr("liberation_garantie") == [("Garantie libérée", "2026-11-05", 400000, "0412/L001/00001")]
    b = {"acte": "sous_seing_prive", "nonGreve": True, "description": "Raboteuse", "emplacement": "Atelier", "deplacable": False, "montant": 50000000,
         "exigibilite": "Échéances du contrat", "registre": "Registre du commerce", "inscriptionNumero": "NM-1", "inscriptionLe": "2026-11-01"}
    with connection.cursor() as cur:
        cur.execute("update tiers_personne set adresse = 'N° 12, avenue Kasa-Vubu, Matete', profession = 'Menuisier' where tiers_id = %s", (T("0412-000318"),))
    n = agent.post(f"/api/credit/garanties-materiel/{cid}/ajout", b, **H).json()["nantissements"][0]
    assert agent.post(f"/api/credit/garanties-materiel/liberation/{n['id']}", {}, **H).status_code == 200
    assert (cr("nantissement"), cr("liberation_nantissement")) == ([("Nantissement de matériel", "2026-11-05", 50000000, "0412/L001/00001")],
                                                                   [("Nantissement libéré", "2026-11-05", 50000000, "0412/L001/00001")])
    # Première échéance due ce jour et payée ce jour ; puis tout reculé de 40 jours : la première est payée à sa date, la deuxième ne l'est pas
    with connection.cursor() as cur:
        cur.execute("update echeance set date_due = (date_due - ((select min(date_due) from echeance where credit_id = %s) - date '2026-11-05') * interval '1 day')::date where credit_id = %s", (cid, cid))
    du = caisse.get(f"/api/credit/remboursement/{cid}", **H).json()["du"]
    echu = sum(du.values())
    assert caisse.post(f"/api/guichet/remboursement/{cid}", {"cle": cle(), "mandataire": "Moi-même", "montant": echu, "coupures": {"50": -(-echu // 5000)}}, **H).status_code == 200
    assert cr("impaye") == []
    with connection.cursor() as cur:
        cur.execute("update echeance set date_due = (date_due - interval '40 days')::date where credit_id = %s", (cid,))
        cur.execute("update remboursement set date_reglement = (date_reglement - interval '40 days')::date where credit_id = %s", (cid,))
    e2 = lignes_bd("select date_due, capital + interet from echeance where credit_id = %s and rang = 2", (cid,))[0]
    lendemain = (e2[0] + __import__("datetime").timedelta(days=1)).isoformat()
    assert cr("impaye") == [("Échéance impayée", lendemain, e2[1], "0412/L001/00001")]
    l = [x for x in chef.get("/api/conformite/centrale-risques?du=2026-01-01&au=2026-11-05&statut=a_declarer", **H).json() if x["type"] == "impaye"]
    assert (l[0]["objetId"], l[0]["enRetard"]) == (cid * 10000 + 2, True)
    # prorogation après l'impayé : l'événement garde la date de l'échéancier initial
    assert agent.post(f"/api/credit/litigieux/{cid}/prorogation", {"mois": 2, "motif": "Marché incendié", "demandeLe": "2026-11-04"}, **H).status_code == 200
    assert cr("impaye")[0][1] == lendemain
    assert chef.post("/api/conformite/centrale-risques/declarations", {"evenements": [{"type": "impaye", "objetId": cid * 10000 + 2}], "date": "2026-11-05",
                                                                       "reference": "CR-IMP-1"}, **H).status_code == 200
    assert "Événement inconnu" in chef.post("/api/conformite/centrale-risques/declarations", {"evenements": [{"type": "impaye", "objetId": cid * 10000 + 1}],
                                                                                              "date": "2026-11-05", "reference": "CR-IMP-2"}, **H).json()["message"]


def test_profil_auditeur(clients):
    """Profil de départ AUDITEUR en lecture seule (demande du porteur du 25/11/2026 ; capture p. 15) : hors LECTURES_AUDIT, ses écrans ne figurent dans aucune
    route d'écriture ; il lit les dossiers et données (Instr. BCC 008, art. 56 ; V038-4) sans les modifier ; toute écriture lui est refusée (registres T209, T372)"""
    from django.db import connection
    from noyau.droits import DROITS_DEPART, LECTURES_AUDIT, ROUTES
    lus = set(DROITS_DEPART["auditeur"])
    assert LECTURES_AUDIT <= lus and not (lus - LECTURES_AUDIT) & {e for _, l in ROUTES for e in l}
    assert ident("""select string_agg(d.droit_code, ',' order by d.droit_code) from profil p join profil_droit d on d.profil_id = p.id
                    where p.code = 'auditeur'""") == ",".join(sorted(lus))
    connection.cursor().execute("""update utilisateur_profil set profil_id = (select id from profil where code = 'auditeur')
                                   where utilisateur_id = (select id from utilisateur where login = 'bkasongo')""")
    a = clients["agent"]; connecter(a, "bkasongo")
    assert set(a.get("/api/session", **H).json()["droits"]) == lus
    r = a.post("/api/credit-referentiels/demarches", {"libelle": "Essai"}, **H)   # S21 : il lit le portefeuille d'un gestionnaire, sans rien écrire
    assert r.status_code == 403 and "Lecture seule" in r.json()["message"]
    r = a.post("/api/operations-diverses", {"libelle": "Essai"}, **H)               # S31 : aucune lecture, aucun droit
    assert r.status_code == 403 and "Droit manquant" in r.json()["message"]
    assert a.get("/api/referentiel", **H).status_code == 200
    # V038-4 : il lit les dossiers de crédit, les incidents, les normes, les plaintes, les provisions, les engagements, le litigieux, la conformité, le relevé
    for route in ("/api/credit/dossiers?statut=controlee", "/api/conformite/incidents", "/api/comptabilite/normes-prudentielles?date=2026-11-05", "/api/plaintes",
                  "/api/credit/engagements", "/api/conformite/apparentes", f"/api/epargne/releve?compteId={C('0412-000318-01')}&du=2026-01-01&au=2026-12-31"):
        r = a.get(route, **H)
        assert r.status_code == 200, (route, r.content)
    for route in ("/api/credit/provisions?date=2026-12-31", "/api/credit/litigieux/retards"):   # le droit passe ; il faut une journée
        assert "Aucune journée ouverte" in a.get(route, **H).json()["message"], route
    # V038-4 (reprise) : toutes les lectures reliées à un droit, hors gestion des accès (Instr. BCC 008, art. 16 et 56) : garanties, comptes inactifs,
    # liste rouge, emprunts bancaires, lettrage, paie, budget
    for route in (f"/api/credit/garanties/clients/{T('0412-000318')}", "/api/epargne/inactifs", "/api/credit/liste-rouge", "/api/banque/emprunts/en-cours",
                  "/api/comptabilite/lettrage/comptes", "/api/paie/contexte", "/api/budget/contexte"):
        r = a.get(route, **H)
        assert r.status_code == 200, (route, r.content)
    assert a.get("/api/profils", **H).status_code == 403 and a.get("/api/connexions", **H).status_code == 403
    # ... sans rien modifier
    lecture_seule = "Lecture seule : l'audit interne accède aux dossiers et données sans les modifier (Instr. BCC 008, art. 56)."
    for route, corps in ((f"/api/credit/dossiers/1/approbation", {"montantApprouve": 1}), ("/api/conformite/incidents/1/traitement", {"traitement": "x"}),
                         (f"/api/conformite/apparentes/{T('0412-000318')}", {"lien": "personnel"}), ("/api/plaintes", {})):
        r = a.post(route, corps, **H)
        assert (r.status_code, r.json()["message"]) == (403, lecture_seule), route
    # un second profil garde ses écritures : auditeur et agent de crédit, la demande de crédit (S86) s'écrit par l'agent
    connection.cursor().execute("""insert into utilisateur_profil (utilisateur_id, profil_id) select u.id, p.id from utilisateur u, profil p
                                   where u.login = 'bkasongo' and p.code = 'agent_credit'""")
    r = a.post("/api/credit/dossiers", {}, **H)
    assert r.status_code == 422 and "Lecture seule" not in r.json()["message"]
    assert a.post("/api/conformite/incidents/1/traitement", {"traitement": "x"}, **H).json()["message"] == lecture_seule   # SC06 : le seul auditeur


def test_journal_audit(clients):
    """Audit du 21/11/2026, point B10 (F16, F17) : chaque changement de paramètre ou de droit s'écrit au journal d'audit (avant, après, auteur), chaîné par
    empreinte ; le journal se lit seulement, par le responsable de la sécurité informatique (Instr. BCC 008, art. 16 ; registre T208)"""
    from django.db import connection, transaction
    chef, admin, agent = clients["chef"], clients["compta"], clients["agent"]
    connecter(chef, "jpmukendi"); connecter(admin, "gmbuyi"); connecter(agent, "bkasongo")
    assert chef.post("/api/credit-referentiels/demarches", {"libelle": "Appel téléphonique"}, **H).status_code == 200
    nid = ident("select id from credit_demarche_nature where libelle = 'Appel téléphonique'")
    assert chef.post(f"/api/credit-referentiels/demarches/{nid}", {"libelle": "Appel au téléphone"}, **H).status_code == 200
    q = "?du=2000-01-01&au=2100-12-31"
    assert agent.get("/api/securite/audit" + q, **H).status_code == 403             # droit SA01 seulement
    j = admin.get("/api/securite/audit" + q + "&objet=credit_demarche_nature", **H).json()
    assert j["integre"] is True
    l = [x for x in j["lignes"] if x["objetId"] == str(nid)]
    assert [(x["action"], x["utilisateur"], x["objet"]) for x in l] == [("Modification", "J.-P. Mukendi", "Démarche de recouvrement"),
                                                                        ("Ajout", "J.-P. Mukendi", "Démarche de recouvrement")]
    assert l[0]["changement"] == "libelle : Appel téléphonique → Appel au téléphone"
    # Le mot de passe ne va jamais au journal ; son changement s'y note sans valeur
    connection.cursor().execute("update utilisateur set mot_de_passe_hash = 'x', connecte_le = now() where login = 'bkasongo'")
    u = admin.get("/api/securite/audit" + q + "&objet=utilisateur", **H).json()["lignes"][0]
    assert u["changement"] == "mot_de_passe : None → changé".replace("None", "") and "hash" not in json.dumps(u)
    # Ni modification ni suppression du journal ; une ligne retouchée en passant outre se voit dans la chaîne
    for sql in ("delete from journal_audit", "update journal_securite set detail = 'x'"):
        with pytest.raises(Exception, match="se lit seulement"):
            with transaction.atomic():
                connection.cursor().execute(sql)
    with connection.cursor() as cur:
        cur.execute("set session_replication_role = replica")
        cur.execute("update journal_audit set apres = apres || '{\"libelle\": \"Autre\"}' where id = (select max(id) from journal_audit where objet = 'credit_demarche_nature')")
        cur.execute("set session_replication_role = origin")
    j = admin.get("/api/securite/audit" + q, **H).json()
    assert j["integre"] is False and j["rupture"] == ident("select max(id) from journal_audit where objet = 'credit_demarche_nature'")


def test_recouvrement(clients, journee):
    """Plan d'allègement, point 6.17 : démarches de recouvrement sur un crédit en retard, liste des crédits en retard avec la dernière démarche ; la commission
    de crédit s'assure du déclenchement des démarches de recouvrement (Instr. BCC 007, art. 33 ; registre T206)"""
    from django.db import connection
    agent, caisse, chef = clients["agent"], clients["caisse"], clients["chef"]
    cid = credit_debloque(clients, journee)
    s = agent.get(f"/api/credit/litigieux/{cid}", **H).json()
    nat = {n["libelle"]: n["id"] for n in s["natures"]}
    assert list(nat) == ["Visite", "Lettre de rappel", "Convocation", "Mise en demeure", "Transfert à l'agent de recouvrement", "Saisine de l'avocat"]
    assert s["demarches"] == []
    refus = lambda corps: agent.post(f"/api/credit/litigieux/{cid}/demarche", corps, **H).json()["message"]
    assert "pas en retard" in refus({"natureId": nat["Visite"], "date": "2026-11-05"})
    assert all(r["id"] != cid for r in agent.get("/api/credit/litigieux/retards", **H).json())
    with connection.cursor() as cur:            # dix jours de retard sur la première échéance
        cur.execute("update echeance set date_due = (date_due - ((select min(date_due) from echeance where credit_id = %s) - date '2026-11-05' + 10) * interval '1 day')::date where credit_id = %s", (cid, cid))
    assert "Démarche" in refus({"date": "2026-11-05"})
    assert "Date de la démarche" in refus({"natureId": nat["Visite"], "date": ""})
    assert "pas après" in refus({"natureId": nat["Visite"], "date": "2026-11-06"})
    assert caisse.post(f"/api/credit/litigieux/{cid}/demarche", {"natureId": nat["Visite"], "date": "2026-11-03"}, **H).status_code == 403   # sans le droit SL01
    r = agent.post(f"/api/credit/litigieux/{cid}/demarche", {"natureId": nat["Visite"], "date": "2026-11-03", "issue": "Client absent"}, **H)
    assert r.status_code == 200, r.content
    r = agent.post(f"/api/credit/litigieux/{cid}/demarche", {"natureId": nat["Lettre de rappel"], "date": "2026-11-04"}, **H).json()
    assert [(d["date"], d["nature"], d["issue"]) for d in r["demarches"]] == [("2026-11-04", "Lettre de rappel", ""), ("2026-11-03", "Visite", "Client absent")]
    assert r["demarches"][0]["par"] == "Bijou Kasongo"
    l = [x for x in chef.get("/api/credit/litigieux/retards", **H).json() if x["id"] == cid][0]
    assert (l["joursRetard"], l["derniereDemarche"], l["derniereLe"], l["joursDepuis"]) == (10, "Lettre de rappel", "2026-11-04", 1)
    # L'institution complète la liste des natures dans le référentiel du crédit (S21)
    assert chef.post("/api/credit-referentiels/demarches", {"libelle": "Appel téléphonique"}, **H).status_code == 200
    assert "Appel téléphonique" in [n["libelle"] for n in agent.get(f"/api/credit/litigieux/{cid}", **H).json()["natures"]]


def test_compensation_a_l_echeance(clients, journee):
    """V054-10 : à l'ouverture de la journée, le dépôt nanti se compense avec l'échu impayé, à la date de chaque échéance impayée ; aucune pénalité ne
    court sur la part éteinte (Code civil, livre III, art. 182 ; loi 11/020, art. 48 ; registre T383)"""
    from django.db import connection
    from noyau.bd import executer, une
    from noyau.provisions import compenser_echus
    j, _ = journee
    caisse = clients["caisse"]
    u = une("select * from utilisateur where login = 'jpmukendi'")
    cid = credit_debloque(clients, journee, {**PRODUIT, "penaliteRetard": 3})
    oblig = ident("select epargne_obligatoire from credit where id = %s", (cid,))
    sans = credit_debloque(clients, journee, {**PRODUIT, "numero": "L002", "nom": "Crédit 2"})   # son dépôt nanti déjà levé : rien à compenser
    with connection.cursor() as cur:                                     # deux échéances impayées avant la journée : 05/09 et 05/10
        cur.execute("update blocage set fin = now() where garantie_de = %s", (sans,))
        cur.execute("update echeance set date_due = (date_due - interval '3 months')::date where credit_id = any(%s)", ([cid, sans],))
    d = caisse.get(f"/api/credit/remboursement/{cid}", **H).json()
    e1, e2 = d["echeancier"][0], d["echeancier"][1]
    assert (e1["date"], e2["date"]) == ("2026-09-05", "2026-10-05") and e1["capital"] + e1["interet"] < oblig < e1["capital"] + e1["interet"] + e2["capital"] + e2["interet"]
    sans_avant = caisse.get(f"/api/credit/remboursement/{sans}", **H).json()["du"]["penalite"]
    # avoirs gelés : pas de compensation (loi 11/020, art. 46, 1°)
    g = clients["conf"].post("/api/conformite/gels", {"membre": "0412-000318", "source": "conasafic", "decisionReference": "CONASAFIC/2026/014",
                                                      "decisionLe": "2026-11-05", "motif": "Inscription sur la liste nationale"}, **H)
    assert g.status_code == 200, g.content
    assert compenser_echus(u, {"id": j["id"], "date": j["date"]}) == 0
    executer("update gel_avoirs set leve_le = '2026-11-05' where tiers_id = %s", (T("0412-000318"),))
    assert compenser_echus(u, {"id": j["id"], "date": j["date"]}) == 2   # une compensation à la date de chaque échéance impayée
    rb = lignes_bd("select mode, date_reglement::text, montant, (repartition->>'penalite')::bigint from remboursement where credit_id = %s order by id", (cid,))
    assert rb == [("compensation", "2026-09-05", e1["capital"] + e1["interet"], 0), ("compensation", "2026-10-05", oblig - e1["capital"] - e1["interet"], 0)]
    assert ident("select coalesce(sum(montant), 0) from blocage where garantie_de = %s and fin is null", (cid,)) == 0
    d = caisse.get(f"/api/credit/remboursement/{cid}", **H).json()
    assert 0 < d["du"]["penalite"] <= round(e2["capital"] * 0.03 * 31 / 30)          # pas de pénalité sur la première échéance, éteinte le 05/09
    assert caisse.get(f"/api/credit/remboursement/{sans}", **H).json()["du"]["penalite"] == sans_avant
    assert ident("select count(*) from remboursement where credit_id = %s", (sans,)) == 0
    assert compenser_echus(u, {"id": j["id"], "date": j["date"]}) == 0   # rien deux fois
    assert balance_equilibree(caisse)


def test_compensation_a_l_ouverture_de_journee(clients, journee):
    """V054-10 : la compensation se fait à l'ouverture de la journée suivante, par l'ouverture elle-même (S12) : un remboursement en mode compensation,
    daté de l'échéance impayée, et le blocage baisse d'autant (Code civil, livre III, art. 182 ; loi 11/020, art. 48 ; registre T383)"""
    from django.db import connection
    chef, caisse = clients["chef"], clients["caisse"]
    cid = credit_debloque(clients, journee)
    with connection.cursor() as cur:                                     # première échéance impayée au 05/10, avant l'ouverture du 06/11
        cur.execute("update echeance set date_due = (date_due - interval '2 months')::date where credit_id = %s", (cid,))
    e1 = caisse.get(f"/api/credit/remboursement/{cid}", **H).json()["echeancier"][0]
    bloque = lambda: ident("select coalesce(sum(montant), 0) from blocage where garantie_de = %s and fin is null", (cid,))
    avant = bloque()
    assert e1["date"] == "2026-10-05" and avant > 0
    comptabiliser_journee(clients, journee)
    assert ident("select count(*) from remboursement where credit_id = %s", (cid,)) == 0              # rien avant l'ouverture
    r = chef.post("/api/journees", {"date": "2026-11-06"}, **H)
    assert r.status_code == 200, r.content
    rb = lignes_bd("select mode, date_reglement::text, montant from remboursement where credit_id = %s order by id", (cid,))
    assert rb and rb[0][:2] == ("compensation", "2026-10-05") and all(x[0] == "compensation" for x in rb), rb
    assert avant - bloque() == sum(x[2] for x in rb)
    assert balance_equilibree(caisse)


def test_reserve_des_interets(clients, journee):
    """V055-2 : capital soldé, intérêts encore dus, le crédit reste ouvert : l'avis de remboursement porte la réserve des intérêts
    (Code civil, livre III, art. 481 ; registre T384)"""
    from django.db import connection
    caisse, chef = clients["caisse"], clients["chef"]
    cid = credit_debloque(clients, journee, PRODUIT)
    with connection.cursor() as cur:                                     # tout est échu
        cur.execute("update echeance set date_due = '2026-10-05' where credit_id = %s", (cid,))
    cap = caisse.get(f"/api/credit/remboursement/{cid}", **H).json()["du"]["capital"]
    def payer(capital):
        cp, _ = billets({str(v): 10 ** 6 for v in (20000, 10000, 5000, 1000, 500, 200, 100, 50)}, capital)
        cp["50"] = cp.get("50", 0) + (1 if capital % 5000 else 0)
        r = caisse.post(f"/api/guichet/remboursement/{cid}", {"cle": cle(), "mandataire": "Moi-même", "montant": capital, "coupures": cp,
                                                             "repartition": {"capital": capital}}, **H)
        assert r.status_code == 200, r.content
        return chef.get(f"/api/credit/credits/{cid}/situation", **H).json()["reel"][-1]["capitalRestant"]
    assert payer(cap // 2) > 0                                          # capital encore dû : pas de réserve sur l'avis
    assert payer(cap - cap // 2) == 0
    d = caisse.get(f"/api/credit/remboursement/{cid}", **H).json()
    assert d["interetRestant"] > 0 and ident("select statut from credit where id = %s", (cid,)) == "debloque"


def test_credits_litigieux(clients, journee):
    """Fin des partiels du Crédit : compensation du dépôt nanti (CR-21b ; loi 11/020, art. 48), intérêts en hors bilan (CR-19 ; Instr. BCC 003, art. 11),
    prorogation une seule fois et contentieux (CR-16b ; art. 5, 8 et 12), dirigeants et associés d'une société indexée (S97-4 ; Instr. BCC 13, art. 7 b)"""
    from django.db import connection
    agent, caisse, chef = clients["agent"], clients["caisse"], clients["chef"]
    solde = lambda n: ident("select coalesce(sum(case when l.sens = 'D' then l.montant_devise else -l.montant_devise end), 0) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like %s", (n + '%',))
    cid = credit_debloque(clients, journee)
    oblig = ident("select epargne_obligatoire from credit where id = %s", (cid,))
    def recule(n):
        with connection.cursor() as cur:
            cur.execute("update echeance set date_due = (date_due - %s * interval '1 day')::date where credit_id = %s", (n, cid))
    # Prorogation : refusée sans motif, faite une fois, refusée la seconde fois ; les échéances non soldées sont reportées
    lt = lambda: agent.get(f"/api/credit/litigieux/{cid}", **H).json()
    e1 = lt()["echeances"][0]["date"]
    refus = lambda route, corps: agent.post(f"/api/credit/litigieux/{cid}/{route}", corps, **H).json()["message"]
    assert "Motif" in refus("prorogation", {"mois": 2, "motif": " ", "demandeLe": "2026-11-04"})
    assert "pas d'impayé" in refus("contentieux", {"type": "amiable", "reference": "REC-1"})
    r = agent.post(f"/api/credit/litigieux/{cid}/prorogation", {"mois": 2, "motif": "Marché incendié", "demandeLe": "2026-11-04"}, **H)
    assert r.status_code == 200, r.content
    assert r.json()["prorogation"]["mois"] == 2 and r.json()["echeances"][0]["date"] == "2027-02-05" and e1 == "2026-12-05"
    assert "une seule fois" in refus("prorogation", {"mois": 1, "motif": "x", "demandeLe": "2026-11-04"})
    agent.post("/api/credit/balance-agee", {"date": "2026-11-05"}, **H)
    assert lignes_bd("select classe, degre, jours_retard from balance_agee_ligne where credit_id = %s", (cid,)) == [("proroge", 2, 0)]
    # Retard de 10 jours sur le nouvel échéancier : la compensation paie l'échu avec l'épargne obligatoire nantie, la pénalité d'abord
    recule(ident("select (min(date_due) - date '2026-11-05') + 10 from echeance where credit_id = %s", (cid,)))
    agent.post("/api/credit/balance-agee", {"date": "2026-11-05"}, **H)
    du = caisse.get(f"/api/credit/remboursement/{cid}", **H).json()["du"]
    exigible = du["capital"] + du["interet"] + du["penalite"] + du["tva"]
    assert agent.post("/api/credit/provisions/provisionner", {"date": "2026-11-05", "credits": [cid]}, **H).status_code == 200
    rb = lignes_bd("select mode, montant, (repartition->>'penalite')::bigint from remboursement where credit_id = %s", (cid,))
    assert rb == [("compensation", min(oblig, exigible), du["penalite"])]
    assert ident("select coalesce(sum(montant), 0) from blocage where garantie_de = %s and fin is null", (cid,)) == oblig - min(oblig, exigible)
    assert balance_equilibree(agent)
    # Contentieux : dossier ouvert sur un impayé, classe « contentieux », puis clos
    with connection.cursor() as cur:
        cur.execute("update blocage set fin = now() where garantie_de = %s and fin is null", (cid,))      # plus de dépôt nanti pour la suite
    recule(40)
    assert agent.post(f"/api/credit/litigieux/{cid}/contentieux", {"type": "judiciaire", "reference": "RC 1234", "observation": "Tribunal de commerce"}, **H).status_code == 200
    agent.post("/api/credit/balance-agee", {"date": "2026-11-05"}, **H)
    l = lignes_bd("select classe, interet_impaye from balance_agee_ligne where credit_id = %s", (cid,))[0]
    assert l[0] == "contentieux" and l[1] > 0
    # Intérêts non réglés suivis en hors bilan (0630 contre 096), sortis à l'encaissement
    agent.post("/api/credit/provisions/provisionner", {"date": "2026-11-05", "credits": [cid]}, **H)
    assert (solde("0630"), solde("096"), ident("select interets_hors_bilan from credit where id = %s", (cid,))) == (l[1], -l[1], l[1])
    d = caisse.get(f"/api/credit/remboursement/{cid}", **H).json()
    tout_echu = sum(d["du"].values())
    r = caisse.post(f"/api/guichet/remboursement/{cid}", {"cle": cle(), "mandataire": "Moi-même", "montant": tout_echu, "coupures": {"50": -(-tout_echu // 5000)}}, **H)
    assert r.status_code == 200, r.content
    assert (solde("0630"), ident("select interets_hors_bilan from credit where id = %s", (cid,))) == (0, 0)
    assert "Issue" in refus("cloture", {"issue": ""})
    assert agent.post(f"/api/credit/litigieux/{cid}/cloture", {"issue": "Accord de paiement respecté"}, **H).json()["contentieux"][0]["closLe"] == "2026-11-05"
    ev = sorted(x["type"] for x in chef.get("/api/conformite/centrale-risques?du=2026-11-01&au=2026-11-05", **H).json())
    assert "prorogation" in ev and "contentieux" in ev
    # Société mise à l'index : un associé visé par la décision, reconnu par sa pièce, n'obtient pas de crédit
    piece = ident("select piece_numero from tiers_personne where tiers_id = %s", (T("0412-000319"),))
    soc = T("0412-000320")                                               # tient lieu de société indexée
    lr = lambda corps: agent.post("/api/credit/liste-rouge/ajout", corps, **H)
    assert "Réf. décision BCC" in lr({"tiersId": soc, "motif": "Mise à l'index", "personnesVisees": [{"nom": "Mwamba", "piece": piece}]}).json()["message"]
    assert lr({"tiersId": soc, "motif": "Mise à l'index", "referenceBcc": "BCC/MI/2026/09", "requerant": "Banque X", "personnesVisees": [{"nom": "Mwamba Ilunga", "piece": piece}]}).status_code == 200
    from noyau.liste_rouge import controler
    from noyau.bd import ErreurMetier, une
    with pytest.raises(ErreurMetier, match="dirigeant ou associé"):
        controler(une("select * from utilisateur where login = 'bkasongo'"), T("0412-000319"))



def test_crise_est(clients, journee):
    """Instr. BCC 44 (modification n°2), art. 3 à 5 et 14 ; Instr. BCC 003, art. 5, al. 2, et art. 12 (registre T373) : le crédit en souffrance d'un client
    touché par la crise sécuritaire à l'Est se note ; ses pénalités de retard sont annulées et ses prorogations ne sont plus limitées. Sans la note, une
    seule prorogation, gardée aussi par la base ; la balance âgée compte le retard sur l'échéancier d'avant la première prorogation"""
    from django.db import connection, transaction
    from noyau.bd import executer
    agent, caisse = clients["agent"], clients["caisse"]
    cid = credit_debloque(clients, journee, {**PRODUIT, "penaliteRetard": 3})
    refus = lambda route, corps=None: agent.post(f"/api/credit/litigieux/{cid}/{route}", corps or {}, **H).json()["message"]
    assert "pas en souffrance" in refus("crise-est")
    with connection.cursor() as cur:                                     # première échéance en retard de 40 jours
        cur.execute("update echeance set date_due = (date_due - %s * interval '1 day')::date where credit_id = %s",
                    (ident("select (min(date_due) - date '2026-11-05') + 40 from echeance where credit_id = %s", (cid,)), cid))
    pro = lambda mois: agent.post(f"/api/credit/litigieux/{cid}/prorogation", {"mois": mois, "motif": "Stock pillé", "demandeLe": "2026-11-04"}, **H)
    assert pro(1).status_code == 200                                     # 26/09 reporté au 26/10 : encore 10 jours de retard
    assert "une seule fois" in refus("prorogation", {"mois": 1, "motif": "x", "demandeLe": "2026-11-04"})
    with pytest.raises(Exception, match="une seule fois"), transaction.atomic():      # la base garde aussi la prorogation unique
        executer("""insert into credit_prorogation (credit_id, date_prorogation, demande_le, mois, motif, echeancier_initial, par)
                    select credit_id, date_prorogation, demande_le, 1, 'x', echeancier_initial, par from credit_prorogation where credit_id = %s""", (cid,))
    avant = caisse.get(f"/api/credit/remboursement/{cid}", **H).json()
    assert avant["du"]["penalite"] > 0
    r = agent.post(f"/api/credit/litigieux/{cid}/crise-est", {}, **H)
    assert r.status_code == 200, r.content
    assert r.json()["criseEstLe"] == "2026-11-05"
    assert "déjà noté" in refus("crise-est")
    apres = caisse.get(f"/api/credit/remboursement/{cid}", **H).json()
    assert (apres["du"]["penalite"], apres["resteAPayer"]) == (0, avant["resteAPayer"] - avant["du"]["penalite"])
    e = agent.get(f"/api/credit/litigieux/{cid}", **H).json()["echeances"][0]["date"]
    r = pro(2)                                                           # client touché : seconde prorogation acceptée
    assert r.status_code == 200, r.content
    s = r.json()
    assert [x["mois"] for x in s["prorogations"]] == [1, 2] and s["prorogation"]["mois"] == 2
    assert (e, s["echeances"][0]["date"]) == ("2026-10-26", "2026-12-26")
    agent.post("/api/credit/balance-agee", {"date": "2026-11-05"}, **H)
    assert lignes_bd("select classe, jours_retard from balance_agee_ligne where credit_id = %s", (cid,)) == [("proroge", 40)]   # échéancier initial


def test_crise_est_apres_prorogation(clients, journee):
    """Instr. BCC 003, art. 4 : le crédit prorogé reste litigieux, même sans retard sur son échéancier reporté ; Instr. BCC 44, art. 4 (registre T373) :
    la note « crise sécuritaire à l'Est » lui est permise, puis une seconde prorogation. La garde en base verrouille le crédit (prorogations simultanées)"""
    from django.db import connection
    agent = clients["agent"]
    cid = credit_debloque(clients, journee)
    with connection.cursor() as cur:                                     # première échéance en retard de 40 jours
        cur.execute("update echeance set date_due = (date_due - %s * interval '1 day')::date where credit_id = %s",
                    (ident("select (min(date_due) - date '2026-11-05') + 40 from echeance where credit_id = %s", (cid,)), cid))
    pro = lambda mois: agent.post(f"/api/credit/litigieux/{cid}/prorogation", {"mois": mois, "motif": "Stock pillé", "demandeLe": "2026-11-04"}, **H)
    s = pro(2).json()                                                    # 26/09 reporté au 26/11 : plus de retard sur l'échéancier reporté
    assert s["joursRetard"] == 0 and s["echeances"][0]["date"] == "2026-11-26"
    assert "une seule fois" in pro(1).json()["message"]
    r = agent.post(f"/api/credit/litigieux/{cid}/crise-est", {}, **H)
    assert r.status_code == 200, r.content
    r = pro(1)                                                           # client touché : seconde prorogation acceptée
    assert r.status_code == 200, r.content
    assert [x["mois"] for x in r.json()["prorogations"]] == [2, 1]
    assert "for update" in ident("select pg_get_functiondef('credit_prorogation_unique'::regproc)")


def test_creances_restructurees(clients, journee):
    """Instr. BCC 44 (modification n°2), art. 6 (registre S93-5) : le portefeuille, Etat « Prorogé » à une date fixe, donne la liste des créances
    restructurées avec leur encours, même avec un dossier contentieux ouvert ; ni une prorogation postérieure à la date, ni un crédit passé en perte"""
    from django.db import connection
    agent, chef = clients["agent"], clients["chef"]
    cid = credit_debloque(clients, journee)
    montant = ident("select montant from credit where id = %s", (cid,))
    with connection.cursor() as cur:                                     # crédit accordé le 01/10, première échéance en retard de 40 jours
        cur.execute("update demande_credit set approuve_le = '2026-10-01' where id = (select demande_id from credit where id = %s)", (cid,))
        cur.execute("update credit set debloque_le = '2026-10-01' where id = %s", (cid,))
        cur.execute("update echeance set date_due = (date_due - %s * interval '1 day')::date where credit_id = %s",
                    (ident("select (min(date_due) - date '2026-11-05') + 40 from echeance where credit_id = %s", (cid,)), cid))
    assert agent.post(f"/api/credit/litigieux/{cid}/prorogation", {"mois": 1, "motif": "Marché incendié", "demandeLe": "2026-11-04"}, **H).status_code == 200
    assert agent.post(f"/api/credit/litigieux/{cid}/contentieux", {"type": "amiable", "reference": "REC-9"}, **H).status_code == 200
    pf = lambda d, **k: [(x["id"], x["etat"], x["statut"], x["capitalRestant"]) for x in chef.get("/api/credit/portefeuille", {"mode": "date", "date": d, **k}, **H).json()
                         if x["type"] == "credit"]
    assert pf("2026-11-05", etat="proroge") == [(cid, "proroge", "Prorogé", montant)]
    assert pf("2026-11-05") == [(cid, "contentieux", "Contentieux", montant)]       # les autres choix d'Etat ne changent pas
    assert pf("2026-11-04", etat="proroge") == []                                   # prorogé le 05/11
    with connection.cursor() as cur:
        cur.execute("update credit set radie_le = '2026-11-05' where id = %s", (cid,))
    assert pf("2026-11-05", etat="proroge") == []                                   # passé en perte

def test_referentiels_compta(clients, journee):
    """S104 Taxes (p. 123 et 124) et S103 Plan des tiers (p. 123) : référentiels partagés (replica/referentiels.json) ; Type de suivi du plan (S102-7)"""
    sans_donnees_demo()
    compta, caisse = clients["compta"], clients["caisse"]
    tx = lambda corps, lid=None: compta.post("/api/referentiels/taxes/taxes" + (f"/{lid}" if lid else ""), corps, **H)
    assert "Code, Désignation, Taux, Compte" in tx({}).json()["message"]
    assert "deux décimales" in tx({"code": "TVA", "designation": "Taxe sur la valeur ajoutée", "taux": "seize", "compte": "43200000"}).json()["message"]
    assert "432" in tx({"code": "TVA", "designation": "Taxe sur la valeur ajoutée", "taux": "16", "compte": "40000000"}).json()["message"]   # plan 2.26
    r = tx({"code": "TVA", "designation": "Taxe sur la valeur ajoutée", "taux": "16.00", "compte": "43200000"})
    assert r.status_code == 200, r.content
    l = r.json()["lignes"][0]
    assert (l["affichage"]["designation"], l["taux"]) == ("Taxe sur la valeur ajoutée", "16,00")
    assert "existe déjà" in tx({"code": "tva", "designation": "x", "taux": "1", "compte": "43200000"}).json()["message"]
    assert tx({"code": "TVA", "designation": "TVA", "taux": "16", "compte": "43200000"}, l["id"]).json()["lignes"][0]["designation"] == "TVA"
    ti = lambda corps: compta.post("/api/referentiels/tiers/tiers", corps, **H)
    base = {"typeTiers": "FOURNISSEUR", "intitule": "Papeterie du Fleuve", "qualite": "SARL", "compte": "40000000", "pays": "RDC", "dateCreation": "05/11/2026", "compteBanque": "00012-34567"}
    assert "Type Tiers inconnu" in ti({**base, "typeTiers": "AMI"}).json()["message"]
    assert "n'existe pas au plan" in ti({**base, "compte": "999999"}).json()["message"]
    assert "JJ/MM/AAAA" in ti({**base, "dateCreation": "2026-11-05"}).json()["message"]
    assert "Banque inconnu" in ti({**base, "banqueId": 999}).json()["message"]   # liste des banques (plan 2.26)
    r = ti(base)
    assert r.status_code == 200, r.content
    assert [f["cle"] for f in r.json()["fiche"]["champs"] if f.get("rang") == 1] == ["compteBanque"]
    assert compta.get("/api/plan-comptes", **H).json()["typesSuivi"][0] == "FOURNISSEUR"
    assert caisse.post("/api/referentiels/taxes/taxes", {"code": "X", "designation": "x", "taux": "1", "compte": "43300000"}, **H).status_code == 403


def test_virement_banque_banque_592(clients, journee):
    """PCCI, compte 59 (592 « Virement banque à banque ») : le virement d'une banque à une autre passe par le 592, soldé dans la même écriture (registre T338)"""
    chef, compta, agent = clients["chef"], clients["compta"], clients["agent"]
    ids = banque_usd(chef)
    bid = chef.get("/api/banques").json()["banques"][0]["id"]
    j = chef.get("/api/banques").json()["journaux"][0]["id"]
    chef.post("/api/banques/comptes", {"banqueId": bid, "compte": "56010002", "numeroBancaire": "R-USD-2", "devise": "USD", "journalId": j, "contactNom": "Mutombo"}, **H)
    usd2 = next(c["id"] for c in chef.get("/api/banques").json()["comptes"] if c["numeroBancaire"] == "R-USD-2")
    from noyau.bd import executer
    executer("insert into profil_droit (profil_id, droit_code) select id, 'S57' from profil where code = 'agent_credit'")
    vir = {"cle": cle(), "date": "2026-11-05", "type": "banque_banque", "compteBancaireId": ids["R-USD-1"], "montant": 20000}
    assert "autre compte" in compta.post("/api/banque/operations", {**vir, "compteBancaireDestId": ids["R-USD-1"]}, **H).json()["message"]
    o = compta.post("/api/banque/operations", {**vir, "cle": cle(), "compteBancaireDestId": usd2}, **H).json()
    chef.post(f"/api/banque/visas/{o['id']}/visa", {}, **H)
    agent.post(f"/api/banque/visas/{o['id']}/validation", {}, **H)
    att = [x for x in compta.get(f"/api/comptabilite/comptabilisation/{journee[0]['id']}", **H).json()["lignes"] if not x["piece"]]
    numero = lambda i: ident("select c.numero from compte_bancaire cb join compte c on c.id = cb.compte_id where cb.id = %s", (i,))
    assert [(x["compte"], x["debit"], x["credit"]) for x in att] == [("592", 20000, 0), (numero(ids["R-USD-1"]), 0, 20000), (numero(usd2), 20000, 0), ("592", 0, 20000)]


def test_date_valeur_libelle(clients, journee):
    """PCCI § 3.4, al. 2 : l'opération dont la date de valeur est déjà clôturée s'enregistre à la journée ouverte, sa date de valeur mentionnée dans le
    libellé ; une opération du jour garde son libellé (registre T343)"""
    chef, compta, agent = clients["chef"], clients["compta"], clients["agent"]
    ids = banque_usd(chef)
    from noyau.bd import executer
    executer("insert into profil_droit (profil_id, droit_code) select id, 'S57' from profil where code = 'agent_credit'")
    ops = [compta.post("/api/banque/operations", {"cle": cle(), "date": d, "type": "encaissement", "compteBancaireId": ids["R-USD-1"], "compte": "72700000",
                                                    "libelle": lib, "montant": 50000}, **H).json() for d, lib in (("2026-11-04", "Commission de la veille"), ("2026-11-05", "Commission du jour"))]
    for o in ops:
        chef.post(f"/api/banque/visas/{o['id']}/visa", {}, **H)
        agent.post(f"/api/banque/visas/{o['id']}/validation", {}, **H)
    comptabiliser_journee(clients, journee)
    libelle = lambda oid: ident("""select e.libelle from operation_banque o join piece p on p.numero = o.piece join ecriture e on e.piece_id = p.id where o.id = %s""", (oid,))
    assert [libelle(o["id"]) for o in ops] == ["Commission de la veille, valeur 04/11/2026", "Commission du jour"]


def test_hors_bilan_cloture(clients, journee):
    """PCCI § 7.1, al. 2 et § 7.3.1.2, al. 4 : à la clôture, le hors bilan en devise est porté au cours du dernier jour, sans résultat de change ; une
    caution reçue au-delà du capital restant dû bloque la clôture jusqu'à Libérer caution (registre T345)"""
    from datetime import date as D
    from noyau import decouverts as dc
    from noyau.bd import executer, une
    compta, chef, agent = clients["compta"], clients["chef"], clients["agent"]
    A, q, ctl = "/api/autres", {"exercice": 2026, "mois": 11}, "Cautions et hypothèques reçues au plus égales au restant dû"
    cid = credit_mis_en_place(clients)                                                   # pas encore débloqué : restant dû nul
    r = agent.post(f"/api/credit/garanties/{cid}/ajout", {"type": "caution", "cautionId": T("0412-000319"), "compteId": C("0412-000319-02"), "montant": 1000000}, **H)
    assert r.status_code == 200, r.content
    gid = r.json()["garanties"][0]["id"]
    util = une("select u.id, u.login, u.nom, u.institution_id, u.agence_id from utilisateur u where u.login = 'plumbala'")
    util["roles"] = ["comptable"]
    ln = lambda compte, sens, contrat: {"compte": compte, "contrat": contrat, "sens": sens, "devise": "USD", "montant": 100000}
    dc.ecrire(util, D(2026, 11, 5), "Aval et caution reçue en devise", "ecriture_manuelle",
              [ln("0012", "D", "engagement:ES-HB"), ln("090", "C", "engagement:ES-HB"), ln("091", "D", "credit:999"), ln("0112", "C", "credit:999")])
    cdf = lambda n: ident("""select coalesce(sum(case when l.sens = 'D' then l.montant_cdf else -l.montant_cdf end), 0) from ligne_ecriture l
                             join compte c on c.id = l.compte_id where c.numero like %s and l.devise = 'USD'""", (n + '%',))
    livre = cdf("0012")
    comptabiliser_journee(clients, journee)
    assert chef.post("/api/journees", {"date": "2026-12-01"}, **H).status_code == 200
    executer("insert into cours_change (institution_id, devise, jour, cours) select id, 'USD', '2026-11-30', 2900 from institution")
    v = compta.get(f"{A}/cloture/comptabilite", q, **H).json()["mois"]
    c = next(x for x in v["controles"] if x["libelle"] == ctl)
    assert (c["ok"], c["bloquant"]) == (False, True), c
    ecart = 100000 * 2900 - livre
    assert ecart and sorted((x["compte"][:3], x["ecart"]) for x in v["reevaluation"]["lignes"] if x["compte"].startswith("0")) == sorted(
        [("001", ecart), ("011", -ecart), ("090", -ecart), ("091", ecart)])
    r = compta.post(f"{A}/cloture/mois", q, **H)
    assert r.status_code == 422 and ctl in r.json()["message"], r.content
    assert agent.post(f"/api/credit/garanties/liberation/{gid}", {"montant": 1000000}, **H).status_code == 200
    r = compta.post(f"{A}/cloture/mois", q, **H)
    assert r.status_code == 200 and r.json()["periodes"][10]["cloture"], r.content
    assert [cdf("0012"), cdf("090"), cdf("091"), cdf("0112")] == [290000000, -290000000, 290000000, -290000000]
    lg = lignes_bd("""select c.numero, l.montant_devise, e.type from ligne_ecriture l join ecriture e on e.id = l.ecriture_id
                      join compte c on c.id = l.compte_id where e.libelle = 'Actualisation du hors bilan au 30/11/2026'""")
    assert len(lg) == 4 and all(n.startswith("0") and m == 0 and t == "reevaluation" for n, m, t in lg), lg
    assert ident("""select count(*) from ligne_ecriture l join ecriture e on e.id = l.ecriture_id join compte c on c.id = l.compte_id
                    where e.type = 'reevaluation' and l.devise = 'USD' and left(c.numero, 3) in ('623', '723', '472', '473')
                      and exists (select 1 from ligne_ecriture x join compte y on y.id = x.compte_id where x.ecriture_id = e.id and left(y.numero, 1) = '0')""") == 0


def test_garantie_credit_passe_en_perte(clients, journee):
    """PCCI § 7.3.1.2, al. 4 : les engagements de garantie reçus se corrigent en fonction des engagements restant dus. Un crédit passé en perte reste dû,
    suivi au 0612 : sa caution reste engagée au plus pour ce reste, sinon la clôture est refusée (registre T345)"""
    from datetime import date as D
    from noyau import decouverts as dc
    from noyau.bd import executer, une
    compta, chef, agent = clients["compta"], clients["chef"], clients["agent"]
    q, ctl = {"exercice": 2026, "mois": 11}, "Cautions et hypothèques reçues au plus égales au restant dû"
    cid = credit_mis_en_place(clients)
    r = agent.post(f"/api/credit/garanties/{cid}/ajout", {"type": "caution", "cautionId": T("0412-000319"), "compteId": C("0412-000319-02"), "montant": 1000000}, **H)
    assert r.status_code == 200, r.content
    executer("update credit set statut = 'passe_en_perte', radie_le = '2026-11-05' where id = %s", (cid,))
    dv = ident("select trim(devise) from credit where id = %s", (cid,))
    util = une("select u.id, u.login, u.nom, u.institution_id, u.agence_id from utilisateur u where u.login = 'plumbala'")
    util["roles"] = ["comptable"]
    radier = lambda m, d, c: dc.ecrire(util, D(2026, 11, 5), "Essai : reste du crédit suivi en hors bilan", "ecriture_manuelle",
                                       [{"compte": "0612", "contrat": f"credit:{cid}", "sens": d, "devise": dv, "montant": m},
                                        {"compte": "096", "contrat": f"credit:{cid}", "sens": c, "devise": dv, "montant": m}])
    radier(1000000, "D", "C")
    comptabiliser_journee(clients, journee)
    assert chef.post("/api/journees", {"date": "2026-12-01"}, **H).status_code == 200
    controle = lambda: next(x for x in compta.get("/api/autres/cloture/comptabilite", q, **H).json()["mois"]["controles"] if x["libelle"] == ctl)
    assert controle()["ok"] is True                                                    # caution égale au reste radié : admise
    radier(400000, "C", "D")                                                            # le reste suivi au 0612 baisse à 600 000
    c = controle()
    assert (c["ok"], c["bloquant"]) == (False, True), c
    r = compta.post("/api/autres/cloture/mois", q, **H)
    assert r.status_code == 422 and ctl in r.json()["message"], r.content


def test_creance_engagement_anciennete(clients, journee, monkeypatch):
    """PCCI, compte 39 : la créance née de la mise en jeu d'un engagement par signature passe, à la clôture, au sous-compte 390x de son ancienneté
    (3900 de 1 à 30 jours ; 3901 de 31 à 60 jours) ; son remboursement crédite le sous-compte où elle se trouve (registre T348)"""
    from noyau.bd import executer
    agent, chef, compta = clients["agent"], clients["chef"], clients["compta"]
    solde = lambda n: ident("""select coalesce(sum(case when l.sens = 'D' then l.montant_devise else -l.montant_devise end), 0) from ligne_ecriture l
                               join compte k on k.id = l.compte_id where k.numero like %s and l.contrat_ref = 'engagement:ES-091'""", (n + "%",))
    l = chef.post("/api/banques", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": "Kinshasa"}, **H).json()
    assert chef.post("/api/banques/comptes", {"banqueId": l["banques"][0]["id"], "compte": "56010003", "numeroBancaire": "R-CDF-1", "devise": "CDF",
                                              "journalId": l["journaux"][0]["id"], "contactNom": "Mutombo"}, **H).status_code == 200
    cb = next(x["id"] for x in agent.get("/api/credit/engagements/contexte", **H).json()["banques"] if x["numero"] == "R-CDF-1")
    arreter_fonds_propres("2026-10-31", 100000000000)
    k = T("0412-000318")
    ce = next(x for x in agent.get(f"/api/credit/engagements/beneficiaire/{k}", **H).json()["comptes"] if x["devise"] == "CDF")
    r = agent.post("/api/credit/engagements", {"tiersId": k, "reference": "ES-091", "type": "caution", "description": "Caution de marché", "montant": 1000000, "duree": 6,
                                               "pourcentage": "0", "forfait": 0, "garantie": 0, "compteEpargneId": ce["id"], "compteGarantiId": ce["id"], "compteBancaireId": cb,
                                               "consultationCrLe": "2026-11-04", "consultationCrRef": "CR-2026-0191", "consentementLe": "2026-11-03",
                                               "consentementRef": "CS-2026-0191"}, **H)
    assert r.status_code == 200, r.content
    eid = r.json()["id"]
    dispo = next(x for x in agent.get(f"/api/credit/engagements/beneficiaire/{k}", **H).json()["comptes"] if x["id"] == ce["id"])["disponible"]
    executer("insert into blocage (compte_id, montant, motif, pose_par) values (%s, %s, 'Essai', %s)", (ce["id"], dispo, ident("select min(id) from utilisateur")))
    assert agent.post(f"/api/credit/engagements/{eid}/fin", {"motif": "mise_en_jeu", "montant": 80000}, **H).status_code == 200
    assert ident("select creance_le from engagement_signature where id = %s", (eid,)).isoformat() == "2026-11-05"
    executer("update engagement_signature set creance_le = '2026-10-16' where id = %s", (eid,))      # mise en jeu 45 jours avant la fin de novembre
    comptabiliser_journee(clients, journee)
    assert chef.post("/api/journees", {"date": "2026-12-01"}, **H).status_code == 200
    from noyau import fin_periode
    monkeypatch.setattr(fin_periode, "controles", lambda *a: [])           # les contrôles de clôture sont éprouvés par test_calculs_et_clotures
    r = compta.post("/api/autres/cloture/mois", {"exercice": 2026, "mois": 11}, **H)
    assert r.status_code == 200, r.content
    assert (solde("3900"), solde("3901")) == (0, 80000)
    assert ident("select count(*) from ecriture where libelle = 'Reclassement des créances sur engagements par signature au 30/11/2026'") == 1
    executer("update blocage set fin = now() where motif = 'Essai'")
    assert agent.post(f"/api/credit/engagements/{eid}/creance", {"montant": 30000, "compteId": ce["id"]}, **H).status_code == 200
    assert (solde("3900"), solde("3901")) == (0, 50000)
    assert balance_equilibree(agent)


def test_comptabilisation_banque(clients, journee):
    """S111 (p. 130 et 155) : la grille montre les écritures de la journée et celles en attente ; Comptabiliser passe l'opération de banque validée,
    l'emprunt et son remboursement avec leur N° de pièce (registre S111-1 à S111-5, S52-2, S61-4), puis ferme la journée"""
    chef, compta, agent, caisse = clients["chef"], clients["compta"], clients["agent"], clients["caisse"]
    solde = lambda n: ident("select coalesce(sum(case when l.sens = 'D' then l.montant_devise else -l.montant_devise end), 0) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like %s", (n + '%',))
    ids = banque_usd(chef)
    from noyau.bd import executer
    executer("insert into profil_droit (profil_id, droit_code) select id, 'S57' from profil where code = 'agent_credit'")
    o = compta.post("/api/banque/operations", {"cle": cle(), "date": "2026-11-05", "type": "encaissement", "compteBancaireId": ids["R-USD-1"], "compte": "72700000",
                                               "libelle": "Commission", "montant": 50000}, **H).json()
    chef.post(f"/api/banque/visas/{o['id']}/visa", {}, **H)
    agent.post(f"/api/banque/visas/{o['id']}/validation", {}, **H)
    e = compta.post("/api/banque/emprunts", {"cle": cle(), "compteBancaireId": ids["R-USD-1"], "reference": "RAW-1", "montant": 1000000, "duree": 24,
                                             "dateEmprunt": "2026-11-05", "taux": "12,5", "totalInteret": 125000, "totalCommission": 5000, "totalFrais": 0,
                                             "commentaire": "", "compteEmprunt": "53300000", "decisionConseil": "CA du 30/10/2026"}, **H).json()
    compta.post(f"/api/banque/emprunts/{e['id']}/remboursements", {"cle": cle(), "date": "2026-11-05", "amortissement": 400000, "interet": 10000, "commission": 0}, **H)
    jid = journee[0]["id"]
    g = compta.get(f"/api/comptabilite/comptabilisation/{jid}", **H).json()
    att = [x for x in g["lignes"] if not x["piece"]]
    assert sorted((x["compte"], x["debit"], x["credit"]) for x in att if x["intitule"] == "Commission") == sorted([("72700000", 0, 50000), (ident("select c.numero from compte_bancaire cb join compte c on c.id = cb.compte_id where cb.id = %s", (ids["R-USD-1"],)), 50000, 0)])
    assert len(att) == 2 + 2 + 3
    assert "caisses arrêtées" in compta.post(f"/api/comptabilite/comptabilisation/{jid}", **H).json()["message"]
    q = "du=2026-11-01&au=2026-11-05&exercice=2026"
    avant = [x["compte"] for x in compta.get(f"/api/comptabilite/grand-livre?{q}", **H).json()["comptes"]]
    assert "727" not in avant and "533" not in avant                      # rien de la journée n'est définitif avant sa comptabilisation (T13)
    sid = journee[1]["id"]
    for dv in ("CDF", "USD"):
        th = caisse.get(f"/api/caisses/{sid}/theorique?devise={dv}").json()
        caisse.post(f"/api/caisses/{sid}/billetages", {"devise": dv, "compte": th}, **H)
    for b in chef.get("/api/billetages/a-valider").json():
        chef.post(f"/api/billetages/{b['id']}/validation", **H)
    r = compta.post(f"/api/comptabilite/comptabilisation/{jid}", **H)
    assert r.status_code == 200 and r.json()["statut"] == "fermee", r.content
    assert (solde("727"), solde("533"), solde("6020")) == (-50000, -600000, 10000)
    assert ident("select statut || ' ' || (piece <> '') from operation_banque where id = %s", (o["id"],)) == "comptabilisee true"
    assert ident("select statut from emprunt where id = %s", (e["id"],)) == "comptabilisee"
    assert ident("select count(*) from remboursement_emprunt where statut = 'comptabilisee'") == 1
    assert balance_equilibree(compta)
    # S120 grand livre et S121 balance : écritures définitives de la période, en CDF
    cdf = ident("select sum(l.montant_cdf) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like '727%%'")
    gl = compta.get(f"/api/comptabilite/grand-livre?{q}", **H).json()
    c727 = next(x for x in gl["comptes"] if x["compte"] == "72700000")
    assert (c727["soldeInitial"], c727["credit"], c727["soldeFinal"], c727["lignes"][0]["libelle"]) == (0, cdf, -cdf, "Commission")
    assert gl["totalDebit"] == gl["totalCredit"] > 0
    assert [x["compte"] for x in compta.get(f"/api/comptabilite/grand-livre?{q}&type=classe7", **H).json()["comptes"]] == ["72700000"]
    assert "exercice 2026" in compta.get("/api/comptabilite/grand-livre?du=2025-12-01&au=2026-11-05&exercice=2026", **H).json()["message"]
    b = compta.get(f"/api/comptabilite/balance?{q}&type=8&balance=groupee&niveau=2", **H).json()
    l72 = next(x for x in b["lignes"] if x["compte"] == "72")
    assert (l72["intitule"], l72["mouvementCredit"], l72["soldeCredit"], b["equilibree"]) == ("Produits financiers divers", cdf, cdf, True)
    # Une balance groupée nomme chaque ligne (registre T236) : la classe au niveau 1 ; plus bas, le compte du plan le plus proche au-dessus
    b1 = {x["compte"]: x["intitule"] for x in compta.get(f"/api/comptabilite/balance?{q}&type=8&balance=groupee&niveau=1", **H).json()["lignes"]}
    assert b1["7"] == "COMPTES DE PRODUITS" and all(b1.values())
    b5 = {x["compte"]: x["intitule"] for x in compta.get(f"/api/comptabilite/balance?{q}&type=8&balance=groupee&niveau=5", **H).json()["lignes"]}
    assert b5["72700"] == "Autres Commissions" and all(b5.values())
    assert [x["compte"] for x in compta.get(f"/api/comptabilite/balance?{q}&compteDe=7&compteA=79999999", **H).json()["lignes"]] == ["72700000"]
    an = compta.get(f"/api/comptabilite/balance?{q}&analytique=true&compteDe=33&compteA=37", **H).json()["lignes"]
    assert all(x["auxiliaire"].startswith("depot:") for x in an) and an
    assert compta.get("/api/comptabilite/etats/contexte", **H).json()["analytique"] is True    # allègement 7.12 : « Plan : Général / Analytique » montré
    assert caisse.get(f"/api/comptabilite/balance?{q}", **H).status_code == 403


# ---------- Comptabilité : opérations saisies, visées, validées (S109, S113, S114, S115, S116, S117) et payées en caisse (S82) ----------
OC = "/api/comptabilite/operations"


def comptabiliser_journee(clients, journee):
    """Billetages arrêtés et validés, puis Comptabiliser (S111)"""
    chef, compta, caisse = clients["chef"], clients["compta"], clients["caisse"]
    sid = journee[1]["id"]
    for dv in ("CDF", "USD"):
        th = caisse.get(f"/api/caisses/{sid}/theorique?devise={dv}").json()
        caisse.post(f"/api/caisses/{sid}/billetages", {"devise": dv, "compte": th}, **H)
    for b in chef.get("/api/billetages/a-valider").json():
        chef.post(f"/api/billetages/{b['id']}/validation", **H)
    r = compta.post(f"/api/comptabilite/comptabilisation/{journee[0]['id']}", **H)
    assert r.status_code == 200 and r.json()["statut"] == "fermee", r.content


def viser_valider(clients, oid):
    """Le chef vise, l'agent valide (droit S114 donné pour l'essai) : trois personnes distinctes (Instr. BCC 008, art. 66)"""
    from noyau.bd import executer
    executer("""insert into profil_droit (profil_id, droit_code) select id, 'S114' from profil p where code = 'agent_credit'
                and not exists (select 1 from profil_droit x where x.profil_id = p.id and x.droit_code = 'S114')""")
    assert clients["chef"].post(f"{OC}/{oid}/visa", **H).json()["statut"] == "visee"
    r = clients["agent"].post(f"{OC}/{oid}/validation", {}, **H)
    assert r.status_code == 200 and r.json()["statut"] == "validee", r.content


def solde_compte(n):
    return ident("""select coalesce(sum(case when l.sens = 'D' then l.montant_devise else -l.montant_devise end), 0) from ligne_ecriture l
                    join compte c on c.id = l.compte_id where c.numero like %s""", (n + '%',))


def test_contexte_operations_sans_agence(clients, journee):
    """Un utilisateur laissé sans agence (audit interne, conformité, vérification) ouvre Virement entre comptes (SE03) : agence vide, comme le contexte
    général (services.contexte), au lieu d'une agence absente qui faisait tomber l'écran (contrôle du site en ligne, 04/12/2026)"""
    from noyau.bd import executer
    executer("update utilisateur set agence_id = null where login = 'plumbala'")
    r = clients["compta"].get(f"{OC}/contexte", **H)
    assert r.status_code == 200, r.content
    assert r.json()["agence"] == {"id": None, "code": "", "nom": ""}


def test_saisie_ecriture(clients, journee):
    """S109 (p. 128 et 129) : choix du journal et de la période, lignes ajoutées une à une ; l'écriture équilibrée part au visa (S113), puis à la validation
    (S114) et passe à la comptabilisation (S111) ; journaux comptables (S115). Registre S109-1 à S109-6, S102-10."""
    chef, compta, agent, caisse = clients["chef"], clients["compta"], clients["agent"], clients["caisse"]
    ctx = compta.get(f"{OC}/contexte", **H).json()
    od = next(j["id"] for j in ctx["journaux"] if j["code"] == "OD")
    assert "11/2026" in ctx["periodes"] and "12/2026" not in ctx["periodes"] and all(j["type"] != "a_nouveaux" for j in ctx["journaux"])
    assert caisse.get(f"{OC}/contexte", **H).status_code == 403
    base = {"journalId": od, "periode": "11/2026"}
    assert compta.post("/api/comptabilite/ecritures/ouverture", base, **H).json()["id"] is None
    def refus(corps):
        r = compta.post("/api/comptabilite/ecritures/lignes", corps, **H); assert r.status_code in (403, 422), r.content; return r.json()["message"]
    l1 = {**base, "jour": 5, "reference": "FA-12", "libelle": "Honoraires", "compte": "46100000", "credit": 250000}
    assert "Jour" in refus({**l1, "jour": 31})
    assert "pas après la journée ouverte" in refus({**l1, "jour": 6})
    assert "tenu par la gestion" in refus({**l1, "compte": "57000000"})
    assert "tenu par la gestion" in refus({**l1, "compte": "33000000"})
    assert "n'est pas un compte du plan" in refus({**l1, "compte": "6"}) or "saisissable" in refus({**l1, "compte": "6"})
    assert "Débit ou Crédit" in refus({**l1, "debit": 5})
    assert "Période" in refus({**l1, "periode": "12/2026"})
    assert "Libellé" in refus({**l1, "libelle": " "})
    e = compta.post("/api/comptabilite/ecritures/lignes", l1, **H).json()
    assert (e["statut"], e["credit"], len(e["lignes"]), e["jour"], e["reference"]) == ("brouillon", 250000, 1, 5, "FA-12")
    assert chef.get(f"{OC}/visas/visa/ecriture", **H).json() == []                      # pas équilibrée : pas au visa
    suite = {**base, "id": e["id"], "libelle": "Honoraires du mois"}
    compta.post("/api/comptabilite/ecritures/lignes", {**suite, "compte": "61000000", "debit": 200000}, **H)
    e = compta.post("/api/comptabilite/ecritures/lignes", {**suite, "compte": "61240000", "debit": 50000}, **H).json()
    assert (e["statut"], e["debit"], e["credit"]) == ("saisie", 250000, 250000)
    # le crédit saisi en premier s'affiche après les débits ; chaque ligne garde son rang de saisie (registre T242)
    assert [(x["sens"], x["compte"], x["rang"]) for x in e["lignes"]] == [("D", "61000000", 2), ("D", "61240000", 3), ("C", l1["compte"], 1)]
    e = compta.post(f"/api/comptabilite/ecritures/{e['id']}/lignes/3/suppression", **H).json()
    assert [x["compte"] for x in e["lignes"]] == ["61000000", l1["compte"]]                 # la ligne choisie part, pas celle de la même place
    assert e["statut"] == "brouillon" and len(e["lignes"]) == 2
    assert compta.post("/api/comptabilite/ecritures/ouverture", base, **H).json()["id"] == e["id"]      # la transaction à compléter revient
    e = compta.post("/api/comptabilite/ecritures/lignes", {**base, "libelle": "Honoraires du mois", "compte": "61240000", "debit": 50000}, **H).json()
    v = chef.get(f"{OC}/visas/visa/ecriture", **H).json()
    assert [(x["id"], x["montant"], x["date"], x["libelle"]) for x in v] == [(e["id"], 250000, "2026-11-05", "Honoraires")]
    assert "Droit manquant" in compta.post(f"{OC}/{e['id']}/visa", **H).json()["message"]
    assert agent.post(f"{OC}/{e['id']}/visa", **H).status_code == 403
    viser_valider(clients, e["id"])
    assert "déjà visée" in refus({**suite, "compte": "61000000", "debit": 1})
    assert "déjà visée" in compta.post(f"/api/comptabilite/ecritures/{e['id']}/lignes/1/suppression", **H).json()["message"]
    assert compta.post("/api/comptabilite/ecritures/ouverture", base, **H).json()["id"] is None        # écriture partie : nouvelle transaction
    att = [x for x in compta.get(f"/api/comptabilite/comptabilisation/{journee[0]['id']}", **H).json()["lignes"] if not x["piece"]]
    assert sorted((x["compte"], x["debit"], x["credit"]) for x in att) == [("46100000", 0, 250000), ("61000000", 200000, 0), ("61240000", 50000, 0)]
    comptabiliser_journee(clients, journee)
    assert (solde_compte("461"), solde_compte("610"), solde_compte("612")) == (-250000, 200000, 50000)
    assert ident("select statut || ' ' || (piece like '%%OD%%') from operation_comptable where id = %s", (e["id"],)) == "comptabilisee true"
    assert balance_equilibree(compta)
    # S115 : journaux comptables, lignes définitives ; journal centralisé : totaux par journal et par compte
    jc = compta.get("/api/comptabilite/journaux-comptables/contexte", **H).json()
    assert jc["exerciceActif"] == 2026 and len(jc["mois"]) == 12
    q = lambda **k: compta.get("/api/comptabilite/journaux-comptables", {"exercice": 2026, "mois": 11, **k}, **H).json()
    j = q(journalId=od)
    assert sorted((x["compte"], x["debit"], x["credit"]) for x in j["lignes"]) == [("46100000", 0, 250000), ("61000000", 200000, 0), ("61240000", 50000, 0)]
    assert j["totalDebit"] == j["totalCredit"] == 250000
    assert [x["compte"] for x in q(journalId=od, mouvement="C")["lignes"]] == ["46100000"]
    assert [x["compte"] for x in q(journalId=od, montant=200000)["lignes"]] == ["61000000"]
    assert q(journalId=od, libelle="onoraires", libelleMode="debut")["lignes"] == [] and len(q(journalId=od, libelle="onoraires", libelleMode="contient")["lignes"]) == 3
    c = q(type="operations_diverses")
    assert all(x["journal"].startswith("OD") for x in c["lignes"]) and c["totalDebit"] == c["totalCredit"]
    assert q(mois=10)["lignes"] == [] and "Exercice" in compta.get("/api/comptabilite/journaux-comptables", **H).json()["message"]
    assert caisse.get("/api/comptabilite/journaux-comptables?exercice=2026", **H).status_code == 403
    # B22 : schémas comptables appliqués, par évènement (Instr. BCC 008, art. 9 ; PCCI § 3.1)
    SC = "/api/comptabilite/journaux-comptables/schemas"      # plan d'allègement, point 7.18 : au paramétrage des journaux (S30)
    assert compta.get(SC, {"exercice": 2026}, **H).status_code == 403
    sc = chef.get(SC, {"exercice": 2026}, **H).json()
    em = next(x for x in sc["schemas"] if x["evenement"] == "ecriture_manuelle")
    assert (em["libelle"], em["journaux"], em["ecritures"]) == ("Écriture saisie", ["OD"], 1)
    assert ([x["compte"] for x in em["debit"]], [x["compte"] for x in em["credit"]]) == (["61000000", "61240000"], ["46100000"])
    assert sc["exercice"] == 2026 and sc["edition"]["numero"] >= 1 and [x["libelle"] for x in sc["schemas"]] == sorted(x["libelle"] for x in sc["schemas"])
    assert chef.get(SC, {"exercice": 2025}, **H).json()["schemas"] == [] and "Exercice" in chef.get(SC, **H).json()["message"]
    assert caisse.get(SC + "?exercice=2026", **H).status_code == 403


def test_autres_operations(clients, journee):
    """S116 (p. 133 à 135 ; 160 et 161) : virement et prélèvement sur le compte d'un client, compte à compte ; visa (S113), validation (S114),
    comptabilisation (S111). Le disponible tient compte des sorties saisies (registre T21). Sans frais (Instr. BCC 37)."""
    compta, caisse, chef = clients["compta"], clients["caisse"], clients["chef"]
    kalala, autre = T("0412-000318"), T("0412-000319")
    comptes = lambda tid: compta.get(f"{OC}/comptes/{tid}", **H).json()
    k = next(x for x in comptes(kalala) if x["devise"] == "CDF" and x["famille"] == "EPARGNE")
    r = next(x for x in comptes(autre) if x["devise"] == "CDF")
    usd = next(x for x in comptes(autre) if x["devise"] == "USD")
    assert k["numeroComptable"] == "330" and k["solde"] > 0
    def refus(chemin, corps):
        x = compta.post(f"{OC}/{chemin}", corps, **H); assert x.status_code in (403, 422), x.content; return x.json()["message"]
    v = {"cle": cle(), "type": "prelevement", "date": "2026-11-05", "compteDepotId": k["id"], "lignes": [{"compte": "72700000", "libelle": "Commission de tenue", "montant": 5000}]}
    assert "Ordre du client" in refus("virement", v)      # plan d'allègement, point 7.3 ; Code civil, livre III, art. 185, 2°
    v["ordreClient"] = "Clause 4 du contrat de compte"
    assert "Type opération" in refus("virement", {**v, "type": ""})
    assert "N° Compte" in refus("virement", {**v, "compteDepotId": None})
    assert "tenu par la gestion" in refus("virement", {**v, "lignes": [{"compte": "57000000", "libelle": "x", "montant": 5}]})
    assert "multiligne" in refus("virement", {**v, "lignes": v["lignes"] * 2})
    assert "insuffisant" in refus("virement", {**v, "lignes": [{"compte": "72700000", "libelle": "x", "montant": k["solde"] + 100}]})
    assert "dépasser la journée" in refus("virement", {**v, "date": "2026-11-06"})
    p = compta.post(f"{OC}/virement", v, **H).json()
    assert (p["statut"], p["debit"], p["credit"], p["compteEpargne"], p["numeroComptable"]) == ("saisie", 5000, 0, k["numero"], "330")
    assert compta.post(f"{OC}/virement", v, **H).json()["id"] == p["id"]                           # même clé : la même opération
    assert next(x for x in comptes(kalala) if x["id"] == k["id"])["solde"] == k["solde"] - 5000   # la sortie saisie réduit le disponible (T21)
    guichet = next(x for x in caisse.get(f"/api/tiers/{kalala}/comptes", **H).json() if x["id"] == k["id"])
    assert guichet["disponible"] == k["solde"] - 5000 and guichet["solde"] == k["solde"] + guichet["bloque"]
    vi = compta.post(f"{OC}/virement", {"cle": cle(), "type": "virement", "compteDepotId": k["id"], "multiligne": True,
                                        "lignes": [{"compte": "61000000", "libelle": "Intérêts du mois", "montant": 300}, {"compte": "61240000", "libelle": "Bonus", "montant": 200}]}, **H).json()
    assert (vi["credit"], vi["debit"], vi["montant"]) == (500, 0, 500)
    # compte à compte : même devise, émetteur à vue, disponible
    c = {"cle": cle(), "onglet": "dav", "emetteurId": k["id"], "recepteurId": r["id"], "montant": 20000}
    assert "loi 18/019, art. 42" in refus("compte-a-compte", c)                                    # consentement du payeur : l'ordre de virement
    c["ordreClient"] = "Ordre de virement du 05/11/2026"
    assert "même devise" in refus("compte-a-compte", {**c, "recepteurId": usd["id"]})
    assert "autre compte" in refus("compte-a-compte", {**c, "recepteurId": k["id"]})
    assert "insuffisant" in refus("compte-a-compte", {**c, "montant": k["solde"]})                  # 5 000 déjà engagés
    assert "compte tontine" in refus("compte-a-compte", {**c, "onglet": "tontine"})
    cc = compta.post(f"{OC}/compte-a-compte", c, **H).json()
    assert (cc["type"], cc["compteEmetteur"], cc["compteRecepteur"], cc["montant"]) == ("compte_a_compte", k["numero"], r["numero"], 20000)
    assert ident("select ordre_client from operation_comptable where id = %s", (cc["id"],)) == "Ordre de virement du 05/11/2026"
    assert [x["id"] for x in chef.get(f"{OC}/visas/visa/virement", **H).json()] == [p["id"], vi["id"]]
    assert [x["id"] for x in chef.get(f"{OC}/visas/visa/compte_a_compte", **H).json()] == [cc["id"]]
    assert [x["id"] for x in compta.get(f"{OC}/saisies/prelevement", **H).json()] == [p["id"]]
    assert "Liste inconnue" in chef.get(f"{OC}/visas/validation/diverse", **H).json()["message"]
    for o in (p, vi, cc):
        viser_valider(clients, o["id"])
    assert [x["id"] for x in chef.get(f"{OC}/visas/validation/virement", **H).json()] == []
    comptabiliser_journee(clients, journee)
    apres_k, apres_r = next(x for x in comptes(kalala) if x["id"] == k["id"]), next(x for x in comptes(autre) if x["id"] == r["id"])
    assert (apres_k["solde"], apres_r["solde"]) == (k["solde"] - 5000 + 500 - 20000, r["solde"] + 20000)
    assert (solde_compte("727"), solde_compte("610"), solde_compte("612")) == (-5000, 300, 200)
    assert ident("select count(*) from operation_comptable where statut = 'comptabilisee' and piece <> ''") == 3
    assert balance_equilibree(compta)


def test_participation_autorisation_bcc(clients, journee):
    """Choix du porteur (04/12/2026, q27) : un compte 251 « Titres de participation » (PCCI, compte 25) au débit demande la référence de l'autorisation
    préalable de la BCC (Instr. BCC 41, art. 5, 9e tiret, et art. 62 ; Instr. BCC 53, art. 38 et 41), en saisie d'écriture (S109), en opération diverse
    (S116) et en décaissement bancaire (S52). Au crédit (cession), rien n'est demandé."""
    chef, compta = clients["chef"], clients["compta"]
    msg = "Autorisation de la BCC"
    def refus(chemin, corps):
        r = compta.post(chemin, corps, **H); assert r.status_code == 422, r.content; return r.json()["message"]
    od = next(j["id"] for j in compta.get(f"{OC}/contexte", **H).json()["journaux"] if j["code"] == "OD")
    base = {"journalId": od, "periode": "11/2026", "jour": 5, "libelle": "Prise de participation"}
    assert msg in refus("/api/comptabilite/ecritures/lignes", {**base, "compte": "25100000", "debit": 1000000})
    assert msg in refus("/api/comptabilite/ecritures/lignes", {**base, "compte": "25100000", "debit": 1000000, "autorisationBcc": "  "})
    e = compta.post("/api/comptabilite/ecritures/lignes", {**base, "compte": "25100000", "debit": 1000000, "autorisationBcc": " BCC/2026/07 "}, **H).json()
    assert [(x["compte"], x.get("autorisationBcc")) for x in e["lignes"]] == [("25100000", "BCC/2026/07")]
    e = compta.post("/api/comptabilite/ecritures/lignes", {**base, "id": e["id"], "compte": "46100000", "credit": 1000000}, **H).json()
    assert e["statut"] == "saisie" and "autorisationBcc" not in next(x for x in e["lignes"] if x["compte"] == "46100000")
    c = compta.post("/api/comptabilite/ecritures/lignes", {**base, "libelle": "Cession", "compte": "25100000", "credit": 400000}, **H).json()
    assert c["lignes"][0]["sens"] == "C" and "autorisationBcc" not in c["lignes"][0]
    d = {"cle": cle(), "sens": "DECAISSEMENT", "date": "2026-11-05", "lignes": [{"compte": "25100000", "libelle": "Souscription de parts", "montant": 500000}]}
    assert msg in refus(f"{OC}/diverse", d)
    o = compta.post(f"{OC}/diverse", {**d, "autorisationBcc": "BCC/2026/08"}, **H).json()
    assert o["statut"] == "saisie" and o["lignes"][0]["autorisationBcc"] == "BCC/2026/08"
    assert compta.post(f"{OC}/diverse", {**d, "cle": cle(), "sens": "ENCAISSEMENT"}, **H).json()["statut"] == "saisie"
    bid = chef.post("/api/banques", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": ""}, **H).json()["banques"][0]["id"]
    j = chef.get("/api/banques").json()["journaux"][0]["id"]
    chef.post("/api/banques/comptes", {"banqueId": bid, "compte": "56010003", "numeroBancaire": "R-CDF-1", "devise": "CDF", "journalId": j, "contactNom": "Mutombo"}, **H)
    cb = next(x["id"] for x in compta.get("/api/banque/operations").json()["comptes"] if x["numero"] == "R-CDF-1")
    dec = {"cle": cle(), "date": "2026-11-05", "type": "decaissement", "compteBancaireId": cb, "compte": "25100000", "libelle": "Prise de participation", "montant": 700000}
    assert msg in refus("/api/banque/operations", dec)
    b = compta.post("/api/banque/operations", {**dec, "autorisationBcc": "BCC/2026/09"}, **H).json()
    assert ident("select autorisation_bcc_ref from operation_banque where id = %s", (b["id"],)) == "BCC/2026/09"
    enc = {**dec, "cle": cle(), "type": "encaissement"}
    assert compta.post("/api/banque/operations", enc, **H).json()["statut"] == "saisie"


def test_operations_diverses_et_deplacees(clients, journee):
    """S116 (p. 134 et 135), S113 (visa), S82 (p. 93 et 94) : l'opération diverse et l'opération déplacée sont saisies en comptabilité, visées, puis payées
    en caisse avec leur billetage ; l'opération déplacée passe par le compte de liaison 451 et son reflet dans l'agence du client (PCCI, compte 45)."""
    chef, compta, caisse, agent = clients["chef"], clients["compta"], clients["caisse"], clients["agent"]
    sid = journee[1]["id"]
    def refus(c, chemin, corps):
        x = c.post(chemin, corps, **H); assert x.status_code in (403, 422), x.content; return x.json()["message"]
    d = {"cle": cle(), "sens": "DECAISSEMENT", "date": "2026-11-05", "lignes": [{"compte": "61000000", "libelle": "Prime d'assurance", "montant": 5000000}]}
    assert "Type opération" in refus(compta, f"{OC}/diverse", {**d, "sens": "X"})
    assert "tenu par la gestion" in refus(compta, f"{OC}/diverse", {**d, "lignes": [{"compte": "57000000", "libelle": "x", "montant": 5}]})
    o = compta.post(f"{OC}/diverse", d, **H).json()
    assert (o["statut"], o["debit"], o["credit"], o["dateVisa"]) == ("saisie", 5000000, 0, "")
    e = compta.post(f"{OC}/diverse", {"cle": cle(), "sens": "ENCAISSEMENT", "lignes": [{"compte": "72700000", "libelle": "Vente de carnets", "montant": 1000000}]}, **H).json()
    assert [x["id"] for x in chef.get(f"{OC}/visas/visa/diverse", **H).json()] == [o["id"], e["id"]]
    assert caisse.get("/api/caisse/operations-compta/diverse", **H).json() == []                   # pas visées : rien à la caisse
    for x in (o, e):
        assert chef.post(f"{OC}/{x['id']}/visa", **H).json()["statut"] == "visee"
    assert "Rien à valider" in refus(agent, f"{OC}/{o['id']}/validation", {}) or "Droit manquant" in refus(agent, f"{OC}/{o['id']}/validation", {})
    file = caisse.get("/api/caisse/operations-compta/diverse", **H).json()
    assert [(x["id"], x["debit"], x["credit"], x["lignes"][0]["compte"]) for x in file] == [(o["id"], 5000000, 0, "61000000"), (e["id"], 0, 1000000, "72700000")]
    avant = caisse.get(f"/api/caisses/{sid}/theorique?devise=CDF").json()
    cp, _ = billets(avant, 5000000)
    assert "billetage" in refus(caisse, f"/api/caisse/operations-compta/{o['id']}/validation", {"cle": cle(), "coupures": {}})
    k1 = cle()
    r = caisse.post(f"/api/caisse/operations-compta/{o['id']}/validation", {"cle": k1, "coupures": cp}, **H)
    assert r.status_code == 200 and (r.json()["statut"], "CA" in r.json()["piece"]) == ("payee", True), r.content
    assert "Rien à valider" in refus(caisse, f"/api/caisse/operations-compta/{o['id']}/validation", {"cle": cle(), "coupures": cp})
    assert caisse.post(f"/api/caisse/operations-compta/{e['id']}/validation", {"cle": cle(), "coupures": {"10000": 1}}, **H).json()["statut"] == "payee"
    apres = caisse.get(f"/api/caisses/{sid}/theorique?devise=CDF").json()
    assert sum(int(v) * n for v, n in apres.items()) - sum(int(v) * n for v, n in avant.items()) == (1000000 - 5000000) // 100
    assert (solde_compte("610"), solde_compte("727")) == (5000000, -1000000)
    # Opération déplacée : un client d'une autre agence dépose ici ; 451 ici, reflet dans son agence dès qu'elle a une journée ouverte
    from noyau.bd import executer, valeur
    ag2 = valeur("insert into agence (institution_id, code, nom) select institution_id, '0413', 'Limete' from agence limit 1 returning id")
    tid = T("0412-000319")
    executer("update tiers set agence_id = %s where id = %s", (ag2, tid))
    num = ident("select numero from compte_depot where tiers_id = %s and trim(devise) = 'CDF' order by numero limit 1", (tid,))
    cid = ident("select id from compte_depot where numero = %s", (num,))
    ici = ident("select agence_id from utilisateur where login = 'plumbala'")
    dp = {"cle": cle(), "agenceId": ag2, "sens": "DEPOT", "reference": "AV-7", "numeroClient": "0412-000319", "nom": "Mbuyi Paul", "numeroCompte": num, "montant": 3000000}
    assert "autre que la vôtre" in refus(compta, f"{OC}/deplacee", {**dp, "agenceId": ici})
    assert "aucun compte" in refus(compta, f"{OC}/deplacee", {**dp, "numeroCompte": "0412-000318-02"})
    assert "Nom et Prénoms" in refus(compta, f"{OC}/deplacee", {**dp, "nom": ""})
    dep = compta.post(f"{OC}/deplacee", dp, **H).json()
    assert (dep["statut"], dep["sens"], dep["agenceClient"], dep["nomClient"], dep["compteEpargne"]) == ("saisie", "DEPOT", "Limete", "Mbuyi Paul", num)
    ret = compta.post(f"{OC}/deplacee", {**dp, "cle": cle(), "sens": "RETRAIT", "montant": 1000000}, **H).json()
    assert "insuffisant" in refus(compta, f"{OC}/deplacee", {**dp, "cle": cle(), "sens": "RETRAIT", "montant": 10**12})
    for x in (dep, ret):
        chef.post(f"{OC}/{x['id']}/visa", **H)
    assert [x["id"] for x in caisse.get("/api/caisse/operations-compta/deplacee", **H).json()] == [dep["id"], ret["id"]]
    solde_client = lambda: ident("select coalesce(sum(case sens when 'C' then montant_devise else -montant_devise end), 0) from ligne_ecriture where contrat_ref = %s", (f"depot:{cid}",))
    s0 = solde_client()
    assert caisse.post(f"/api/caisse/operations-compta/{dep['id']}/validation", {"cle": cle(), "coupures": {"10000": 3}}, **H).json()["statut"] == "payee"
    assert (solde_compte("451"), solde_client() - s0) == (-3000000, 0)                                # l'agence du client n'a pas de journée ouverte : reflet en attente
    executer("insert into journee_comptable (agence_id, date_comptable, statut, ouverte_par) select %s, '2026-11-05', 'ouverte', id from utilisateur where login = 'jpmukendi'", (ag2,))
    assert caisse.post(f"/api/caisse/operations-compta/{ret['id']}/validation", {"cle": cle(), "coupures": {"10000": 1}}, **H).json()["statut"] == "payee"
    assert ident("select reflet_ecriture_id is not null from operation_comptable where id = %s", (ret["id"],)) is True
    assert solde_client() - s0 == -1000000                                                             # reflet du retrait passé tout de suite
    # le reflet du dépôt passe à la comptabilisation de l'agence du client
    from noyau import comptabilisation
    u2 = {"id": ident("select id from utilisateur where login = 'jpmukendi'"), "institution_id": ident("select institution_id from agence where id = %s", (ag2,)), "agence_id": ag2}
    j2 = __import__("noyau.bd", fromlist=["une"]).une("select * from journee_comptable where agence_id = %s", (ag2,))
    assert comptabilisation.passer(u2, j2) == 1
    assert (solde_compte("451"), solde_client() - s0) == (0, 2000000)
    assert balance_equilibree(compta)


def test_virements_mensuels(clients, journee):
    """S117 (p. 135 et 136) : domiciliation de salaire, du compte de l'institution vers les comptes de la liste ; prélèvement automatique, l'inverse.
    Aucune commission (Instr. BCC 37, annexe). Registre S117-1 à S117-4."""
    compta = clients["compta"]
    kalala, autre = T("0412-000318"), T("0412-000319")
    comptes = lambda tid: compta.get(f"{OC}/comptes/{tid}", **H).json()
    inst = next(x for x in comptes(kalala) if x["devise"] == "CDF" and x["famille"] == "EPARGNE")
    emp = next(x for x in comptes(autre) if x["devise"] == "CDF")
    usd = next(x for x in comptes(autre) if x["devise"] == "USD")
    def refus(corps):
        x = compta.post(f"{OC}/mensuel", corps, **H); assert x.status_code in (403, 422), x.content; return x.json()["message"]
    d = {"cle": cle(), "mode": "domiciliation", "compteInstitutionId": inst["id"], "total": 60000, "lignes": [{"compteDepotId": emp["id"], "montant": 60000, "commission": 0}]}
    assert "Ordre du client (loi 18/019, art. 42" in refus(d)                                     # consentement du client qui paie les salaires
    d["ordreClient"] = "Convention de domiciliation n° 12"
    assert "Commission : aucune" in refus({**d, "lignes": [{"compteDepotId": emp["id"], "montant": 60000, "commission": 500}]})
    assert "Salaire total" in refus({**d, "total": 50000})
    assert "devise" in refus({**d, "lignes": [{"compteDepotId": usd["id"], "montant": 60000}]})
    assert "déjà dans la liste" in refus({**d, "total": 120000, "lignes": d["lignes"] * 2})
    assert "au moins un compte" in refus({**d, "lignes": []})
    o = compta.post(f"{OC}/mensuel", d, **H).json()
    assert (o["type"], o["debit"], o["montant"], o["lignes"][0]["numero"]) == ("domiciliation", 60000, 60000, emp["numero"])
    assert ident("select ordre_client from operation_comptable where id = %s", (o["id"],)) == "Convention de domiciliation n° 12"
    pr = {"cle": cle(), "mode": "prelevement", "compteInstitutionId": inst["id"], "lignes": [{"compteDepotId": emp["id"], "montant": 1500}]}
    assert f"Compte {emp['numero']} : à remplir : Autorisation de prélèvement (loi 18/019, art. 42 et 58)" in refus(pr)
    pr["lignes"][0]["autorisation"] = "AP-2026-031"
    pa = compta.post(f"{OC}/mensuel", pr, **H).json()
    assert (pa["type"], pa["credit"], pa["lignes"][0]["autorisation"]) == ("prelevement_auto", 1500, "AP-2026-031")
    assert next(x for x in comptes(autre) if x["id"] == emp["id"])["solde"] == emp["solde"] - 1500     # engagé (T21)
    # Salaire du personnel (registre S117-7) : du compte 421 de l'institution vers les comptes des employés
    sp = {"cle": cle(), "mode": "personnel", "devise": "CDF", "total": 40000, "lignes": [{"compteDepotId": emp["id"], "montant": 40000}]}
    assert "Salaire total" in refus({**sp, "total": 1})
    assert "devise" in refus({**sp, "lignes": [{"compteDepotId": usd["id"], "montant": 40000}]})
    ps = compta.post(f"{OC}/mensuel", sp, **H).json()
    assert (ps["type"], ps["operation"], ps["credit"]) == ("salaire_personnel", "Salaire du personnel", 40000)
    assert [x["id"] for x in clients["chef"].get(f"{OC}/visas/visa/virement", **H).json()] == [o["id"], pa["id"], ps["id"]]
    avant421 = solde_compte("421")
    for x in (o, pa, ps):
        viser_valider(clients, x["id"])
    comptabiliser_journee(clients, journee)
    assert next(x for x in comptes(kalala) if x["id"] == inst["id"])["solde"] == inst["solde"] - 60000 + 1500
    assert next(x for x in comptes(autre) if x["id"] == emp["id"])["solde"] == emp["solde"] + 60000 - 1500 + 40000
    assert solde_compte("421") - avant421 == 40000
    assert balance_equilibree(compta)


# ---------- Comptabilité : factures des fournisseurs (S107), règlement en espèces (S141), déclaration de taxe (S108) ----------
FF = "/api/comptabilite/factures"


def socle_factures(clients):
    """Taxes (S104), fournisseur (S103), type de commande (S36) ; droit S114 à l'agent pour valider en troisième personne"""
    chef, compta = clients["chef"], clients["compta"]
    from noyau.bd import executer
    executer("""insert into profil_droit (profil_id, droit_code) select p.id, 'S114' from profil p where p.code = 'agent_credit'
                and not exists (select 1 from profil_droit x where x.profil_id = p.id and x.droit_code = 'S114')""")
    for t in ({"code": "TVA", "designation": "Taxe sur la valeur ajoutée", "taux": "16", "compte": "43200000"}, {"code": "PNR", "designation": "Prélèvement prestataires non-résidents", "taux": "14", "compte": "43300000"}):
        assert compta.post("/api/referentiels/taxes/taxes", t, **H).status_code == 200
    assert compta.post("/api/referentiels/tiers/tiers", {"typeTiers": "FOURNISSEUR", "intitule": "Papeterie du Fleuve", "compte": "40000000"}, **H).status_code == 200
    assert chef.post("/api/facture/types", {"code": "ACHA_M", "libelle": "Achat de matériel"}, **H).status_code == 200
    ctx = compta.get(f"{FF}/contexte", **H).json()
    return ctx, ctx["fournisseurs"][0]["id"], ctx["typesCommande"][0]["id"], {t["code"]: t["id"] for t in ctx["taxes"]}


def test_factures_fournisseurs(clients, journee):
    """S107 (p. 124 à 128, 147 à 153) : bon de commande et tranches de paiement, validation ; facture d'une tranche, visa, validation ; règlement par chèque
    (Infos Chèque) et en espèces à la caisse (S141) ; écritures 40, 432, 433 (PCCI) ; rapport ; déclaration de taxe (S108)"""
    sans_donnees_demo()
    chef, compta, agent, caisse = clients["chef"], clients["compta"], clients["agent"], clients["caisse"]
    ctx, four, tc, tx = socle_factures(clients)
    assert [m["code"] for m in ctx["modes"]] == ["CHEQUE", "ESPECE", "PRELEVEMENT", "VIREMENT"] and all(c["numero"][0] in "26" or c["numero"].startswith("47") for c in ctx["comptes"])
    def refus(c, chemin, corps):
        x = c.post(chemin, corps, **H); assert x.status_code in (403, 422), x.content; return x.json()["message"]
    ligne = {"compte": "61000000", "designation": "Rames de papier", "unite": "Rame", "quantite": "50", "prixUnitaire": 55000, "tva": True}
    cmd = {"cle": cle(), "typeCommandeId": tc, "fournisseurId": four, "libelle": "Fournitures du trimestre", "lignes": [ligne],
           "tranches": [{"date": "2026-11-05", "taux": "44"}, {"date": "2026-12-05", "taux": "56"}]}
    assert "Type Commande" in refus(compta, f"{FF}/commandes", {**cmd, "typeCommandeId": None})
    assert "Fournisseur" in refus(compta, f"{FF}/commandes", {**cmd, "fournisseurId": None})
    assert "classes 2 ou 6" in refus(compta, f"{FF}/commandes", {**cmd, "lignes": [{**ligne, "compte": "72700000"}]})
    assert "Quantité" in refus(compta, f"{FF}/commandes", {**cmd, "lignes": [{**ligne, "quantite": "0"}]})
    assert "100 %" in refus(compta, f"{FF}/commandes", {**cmd, "tranches": [{"date": "2026-11-05", "taux": "44"}]})
    assert "autre que la TVA" in refus(compta, f"{FF}/commandes", {**cmd, "lignes": [{**ligne, "retenueTaxeId": tx["TVA"]}]})
    assert caisse.post(f"{FF}/commandes", cmd, **H).status_code == 403
    c = compta.post(f"{FF}/commandes", cmd, **H).json()
    assert (c["numero"], c["ht"], c["tva"], c["ttc"], c["statut"]) == ("CMDE_F00001", 2750000, 440000, 3190000, "saisie")
    assert [(t["taux"], t["montant"]) for t in c["tranches"]] == [("44", 1210000), ("56", 1540000)]
    assert compta.post(f"{FF}/commandes", cmd, **H).json()["id"] == c["id"]                      # même clé : la même commande
    assert compta.get(f"{FF}/fournisseurs/{four}/commandes", **H).json() == []                    # pas encore validée
    assert "Droit manquant" in refus(compta, f"{FF}/commandes/{c['id']}/validation", {})   # le comptable saisit, le chef comptable valide (registre T271)
    assert clients["cc"].post(f"{FF}/commandes/{c['id']}/validation", **H).json()["statut"] == "validee"
    assert [x["id"] for x in compta.get(f"{FF}/commandes?statut=validee", **H).json()] == [c["id"]]
    bon = compta.get(f"{FF}/commandes/{c['id']}/bon", **H).json()
    assert bon["commande"]["lignes"][0]["designation"] == "Rames de papier" and bon["entete"]["nom"]
    # facture de la première tranche (44 %)
    fa = {"cle": cle(), "fournisseurId": four, "commandeId": c["id"], "tranche": 1, "reference": "FA-2026-118", "libelle": "Premier acompte", "dateEcheance": "2026-11-20"}
    ap = compta.post(f"{FF}/apercu", fa, **H).json()
    assert (ap["typeFacture"], ap["ht"], ap["tva"], ap["ttc"], ap["aPayer"], ap["charges"]) == ("ACHA_M", 1210000, 193600, 1403600, 1403600, [])
    assert "Réf. Facture" in refus(compta, f"{FF}/enregistrement", {**fa, "reference": ""})
    assert "Tranche" in refus(compta, f"{FF}/enregistrement", {**fa, "tranche": 3})
    assert "Date Echéance" in refus(compta, f"{FF}/enregistrement", {**fa, "dateEcheance": "2026-11-01"})
    f1 = compta.post(f"{FF}/enregistrement", fa, **H).json()
    assert (f1["numero"], f1["statut"], f1["du"], f1["reste"], f1["etat"]) == ("000001", "saisie", 1403600, 1403600, "encours")
    assert "déjà facturée" in refus(compta, f"{FF}/enregistrement", {**fa, "cle": cle(), "reference": "FA-X"})
    assert "déjà enregistrée" in refus(compta, f"{FF}/enregistrement", {**fa, "cle": cle(), "tranche": 2})
    assert compta.get(f"{FF}/fournisseurs/{four}/factures", **H).json() == []                     # pas encore validée : pas de règlement
    assert [x["id"] for x in chef.get(f"{FF}/visas/visa/facture", **H).json()] == [f1["id"]]
    assert "Droit manquant" in refus(compta, f"{FF}/facture/{f1['id']}/visa", {})
    assert chef.post(f"{FF}/facture/{f1['id']}/visa", **H).json()["statut"] == "visee"
    assert "Droit manquant" in refus(chef, f"{FF}/facture/{f1['id']}/validation", {})
    assert agent.post(f"{FF}/facture/{f1['id']}/validation", {}, **H).json()["statut"] == "validee"
    # facture directe, avec une retenue paramétrée (élément de facture, S36)
    chef.post("/api/facture/elements", {"libelle": "Retenue sur loyers", "compte": "43300000", "taux": "20", "retenue": True}, **H)
    fd = {"cle": cle(), "fournisseurId": four, "directe": True, "compte": "61240000", "montantHt": 500000, "reference": "LOY-11", "libelle": "Loyer de novembre"}
    assert "classes 2 ou 6" in refus(compta, f"{FF}/enregistrement", {**fd, "compte": "40000000"})
    f2 = compta.post(f"{FF}/enregistrement", fd, **H).json()
    assert (f2["ht"], f2["tva"], f2["du"], f2["aPayer"], f2["charges"][0]["montant"], f2["charges"][0]["retenue"]) == (500000, 0, 500000, 400000, 100000, True)
    chef.post(f"{FF}/facture/{f2['id']}/visa", **H); agent.post(f"{FF}/facture/{f2['id']}/validation", {}, **H)
    assert [x["id"] for x in compta.get(f"{FF}/fournisseurs/{four}/factures", **H).json()] == [f1["id"], f2["id"]]
    # règlements : par chèque (Infos Chèque à la validation) et en espèces (caisse)
    ids = banque_usd(chef)
    compta.post("/api/banque/chequiers", {"cle": cle(), "compteBancaireId": ids["R-CDF-1"], "nbFeuillets": 25, "debut": "0000001", "barre": True}, **H)
    rg = {"cle": cle(), "factureId": f1["id"], "montant": 1403600, "mode": "CHEQUE", "observations": "Solde de l'acompte"}
    assert "Mode Règlement" in refus(compta, f"{FF}/reglements", {**rg, "mode": ""})
    assert "reste à régler" in refus(compta, f"{FF}/reglements", {**rg, "montant": 1403601})
    r1 = compta.post(f"{FF}/reglements", rg, **H).json()
    assert (r1["statut"], r1["aPayer"], r1["modeLibelle"]) == ("saisie", 1403600, "CHEQUE")
    assert compta.get(f"{FF}/{f2['id']}/reglement-apercu?montant=250000", **H).json() == {"charges": [{**f2["charges"][0], "montant": 50000}], "aPayer": 200000}
    # Loi 22/068, art. 23 : un fournisseur ne se règle pas en espèces à 10 000 USD ou plus (E4) ; essai avec un cours du dollar abaissé
    from noyau.bd import executer as _ex, lignes as _lg
    cours_usd = _lg("select id, cours from cours_change where devise = 'USD'")
    _ex("update cours_change set cours = 0.3 where devise = 'USD'")
    assert "art. 23" in refus(compta, f"{FF}/reglements", {"cle": cle(), "factureId": f2["id"], "montant": 500000, "mode": "ESPECE"})
    for x in cours_usd:
        _ex("update cours_change set cours = %s where id = %s", (x["cours"], x["id"]))
    r2 = compta.post(f"{FF}/reglements", {"cle": cle(), "factureId": f2["id"], "montant": 500000, "mode": "ESPECE"}, **H).json()
    assert (r2["aPayer"], r2["totalCharges"]) == (400000, 100000)
    for r in (r1, r2):
        assert chef.post(f"{FF}/reglement/{r['id']}/visa", **H).json()["statut"] == "visee"
    assert "Banque et N° Compte Bancaire" in refus(agent, f"{FF}/reglement/{r1['id']}/validation", {})
    assert "N° Chèque" in refus(agent, f"{FF}/reglement/{r1['id']}/validation", {"compteBancaireId": ids["R-CDF-1"]})
    assert "aucun chéquier" in refus(agent, f"{FF}/reglement/{r1['id']}/validation", {"compteBancaireId": ids["R-CDF-1"], "cheque": "9999999"})
    assert "francs congolais" in refus(agent, f"{FF}/reglement/{r1['id']}/validation", {"compteBancaireId": ids["R-USD-1"], "cheque": "0000001"})
    v = agent.post(f"{FF}/reglement/{r1['id']}/validation", {"compteBancaireId": ids["R-CDF-1"], "cheque": "0000001", "dateEmission": "2026-11-05"}, **H).json()
    assert (v["statut"], v["cheque"]) == ("validee", "0000001")
    assert agent.post(f"{FF}/reglement/{r2['id']}/validation", {}, **H).json()["statut"] == "validee"
    # état de validation du règlement : la fiche d'imputation (p. 154), équilibrée, sans pièce avant la comptabilisation
    fi, fe = agent.get(f"{FF}/reglements/{r1['id']}/fiche", **H).json(), agent.get(f"{FF}/reglements/{r2['id']}/fiche", **H).json()
    assert (fi["piece"], fi["debit"], fi["lignes"][0]["compte"], fi["lignes"][0]["debit"], bool(fi["saisiPar"])) == ("", fi["credit"], "40000000", r1["montant"], True)
    assert (fe["journal"], fe["debit"], [x["compte"] for x in fe["lignes"]][:2]) == ("CA", fe["credit"], ["40000000", "570"])
    # S141 : la caissière paie le règlement en espèces, avec son billetage
    assert [x["id"] for x in caisse.get("/api/caisse/reglements-factures", **H).json()] == [r2["id"]]
    assert "billetage" in refus(caisse, f"/api/caisse/reglements-factures/{r2['id']}/paiement", {"cle": cle(), "coupures": {}})
    assert "Rien à régler" in refus(caisse, f"/api/caisse/reglements-factures/{r1['id']}/paiement", {"cle": cle(), "coupures": {}})
    stock = caisse.get(f"/api/caisses/{journee[1]['id']}/theorique?devise=CDF").json()
    cp, _ = billets(stock, 400000)
    pay = caisse.post(f"/api/caisse/reglements-factures/{r2['id']}/paiement", {"cle": cle(), "coupures": cp}, **H)
    assert pay.status_code == 200 and (pay.json()["statut"], "CA" in pay.json()["piece"]) == ("payee", True), pay.content
    assert (solde_compte("433"), solde_compte("400")) == (-100000, 500000)                     # le paiement est passé ; la facture se constate à la comptabilisation
    # S111 : la comptabilisation passe les deux factures et le règlement par chèque
    comptabiliser_journee(clients, journee)
    assert (solde_compte("610"), solde_compte("612"), solde_compte("432"), solde_compte("400"), solde_compte("433")) == (1210000, 500000, 193600, 0, -100000)
    assert ident("select count(*) from facture_fournisseur where statut = 'comptabilisee' and piece <> ''") == 2
    assert ident("select statut from reglement_fournisseur where id = %s", (r1["id"],)) == "comptabilisee"
    fi = agent.get(f"{FF}/reglements/{r1['id']}/fiche", **H).json()
    assert fi["piece"] != "" and fi["debit"] == fi["credit"] == r1["montant"] and all(x["intitule"] for x in fi["lignes"])
    assert balance_equilibree(compta)
    # rapport et déclaration de taxe
    q = lambda **k: compta.get(f"{FF}/rapport", {"du": "2026-11-01", "au": "2026-11-30", **k}, **H).json()
    assert [(x["reference"], x["etat"]) for x in q()["lignes"]] == [("FA-2026-118", "soldee"), ("LOY-11", "soldee")]
    assert q(etat="encours")["lignes"] == [] and q(visa="visee")["lignes"] == []
    g = q(resultat="groupe")
    assert g["groupe"] is True and (g["groupes"][0]["nombre"], g["groupes"][0]["ttc"], g["groupes"][0]["reste"]) == (2, 1903600, 0)
    assert "Date Début" in compta.get(f"{FF}/rapport", **H).json()["message"]
    dt = compta.get("/api/comptabilite/declaration-taxes", {"exercice": 2026, "mois": 11, "taxeId": tx["TVA"]}, **H).json()
    assert (dt["total"], dt["totalBase"], dt["lignes"][0]["reference"]) == (193600, 1210000, "FA-2026-118")
    assert compta.get("/api/comptabilite/declaration-taxes", {"exercice": 2026, "mois": 11, "taxeId": tx["PNR"]}, **H).json()["lignes"] == []
    assert "Taxe" in compta.get("/api/comptabilite/declaration-taxes", {"exercice": 2026, "mois": 11}, **H).json()["message"]
    assert caisse.get("/api/comptabilite/declaration-taxes?exercice=2026&mois=11", **H).status_code == 403
    # Plan d'allègement 7.10 : échéance le 15 du mois qui suit (O.-L. 10/001, art. 60 ; loi 004/2003, art. 22 bis) ; la quittance se note une fois
    assert (dt["echeance"], dt["statut"], dt["reference"]) == ("2026-12-15", "a_reverser", "")
    RT, bt = "/api/comptabilite/declaration-taxes/reversements", {"exercice": 2026, "mois": 11, "taxeId": tx["TVA"]}
    assert "référence" in compta.post(RT, {**bt, "date": "2026-11-05", "reference": " "}, **H).json()["message"]
    assert "Aucune ligne" in compta.post(RT, {**bt, "taxeId": tx["PNR"], "date": "2026-11-05", "reference": "Q-1"}, **H).json()["message"]
    assert "journée ouverte" in compta.post(RT, {**bt, "date": "2026-11-06", "reference": "Q-1"}, **H).json()["message"]
    assert caisse.post(RT, {**bt, "date": "2026-11-05", "reference": "Q-1"}, **H).status_code == 403
    rt = compta.post(RT, {**bt, "date": "2026-11-05", "reference": "DGI-TVA-2026-11"}, **H)
    assert rt.status_code == 200 and (rt.json()["statut"], rt.json()["reverseLe"], rt.json()["reference"]) == ("reverse", "2026-11-05", "DGI-TVA-2026-11"), rt.content
    assert "déjà noté" in compta.post(RT, {**bt, "date": "2026-11-05", "reference": "X"}, **H).json()["message"]
    # journal achat : les écritures des factures et de leurs règlements
    ja = compta.get("/api/comptabilite/journaux-comptables", {"exercice": 2026, "mois": 11, "achats": "1"}, **H).json()
    assert {x["compte"] for x in ja["lignes"]} >= {"40000000", "61000000", "61240000", "43200000", "43300000"} and ja["totalDebit"] == ja["totalCredit"]


def test_retenue_sur_commande(clients, journee):
    """S107 : une taxe de la liste (S104) posée en retenue sur une ligne de commande est retenue au règlement et figure à la déclaration (S108) ;
    loi 23/053, art. 142 à 144 : prélèvement sur les prestataires non-résidents, dû au paiement"""
    sans_donnees_demo()
    chef, compta, agent = clients["chef"], clients["compta"], clients["agent"]
    ctx, four, tc, tx = socle_factures(clients)
    c = compta.post(f"{FF}/commandes", {"cle": cle(), "typeCommandeId": tc, "fournisseurId": four, "lignes": [
        {"compte": "61000000", "designation": "Audit informatique", "quantite": "1", "prixUnitaire": 1000000, "retenueTaxeId": tx["PNR"]}]}, **H).json()
    assert (c["ht"], c["tva"], c["lignes"][0]["retenue"], len(c["tranches"])) == (1000000, 0, 140000, 1)
    clients["cc"].post(f"{FF}/commandes/{c['id']}/validation", **H)
    f = compta.post(f"{FF}/enregistrement", {"cle": cle(), "fournisseurId": four, "commandeId": c["id"], "tranche": 1, "reference": "AUD-1", "libelle": "Audit"}, **H).json()
    assert (f["du"], f["aPayer"], f["charges"][0]["taxeId"]) == (1000000, 860000, tx["PNR"])
    chef.post(f"{FF}/facture/{f['id']}/visa", **H); agent.post(f"{FF}/facture/{f['id']}/validation", {}, **H)
    ids = banque_usd(chef)
    regle = lambda m: compta.post(f"{FF}/reglements", {"cle": cle(), "factureId": f["id"], "montant": m, "mode": "VIREMENT"}, **H).json()
    r1, r2 = regle(300000), regle(700000)
    assert (r1["totalCharges"], r1["aPayer"], r2["totalCharges"], r2["aPayer"]) == (42000, 258000, 98000, 602000)       # la retenue suit le montant ; le dernier prend le reste
    for r in (r1, r2):
        chef.post(f"{FF}/reglement/{r['id']}/visa", **H)
        assert agent.post(f"{FF}/reglement/{r['id']}/validation", {"compteBancaireId": ids["R-CDF-1"]}, **H).json()["statut"] == "validee"
    comptabiliser_journee(clients, journee)
    assert (solde_compte("400"), solde_compte("433"), solde_compte("610")) == (0, -140000, 1000000)
    dt = compta.get("/api/comptabilite/declaration-taxes", {"exercice": 2026, "mois": 11, "taxeId": tx["PNR"]}, **H).json()
    assert (dt["total"], dt["totalBase"], len(dt["lignes"])) == (140000, 1000000, 2)
    assert balance_equilibree(compta)


# ---------- Comptabilité : rapprochement (S110, S112), lettrage (S119), contrôles (S118, S143), annulation d'un règlement de crédit (S142) ----------
def test_rapprochement_bancaire(clients, journee):
    """S110 (p. 129, 153 et 154) : le journal de la banque, les opérations cochées, l'état du rapprochement (suspens, écart) ; enregistré, il entre à
    l'historique (S112) et ses lignes pointées ne reviennent plus ; « Nouveau » saisit une opération de banque (S52)"""
    chef, compta, agent, caisse = clients["chef"], clients["compta"], clients["agent"], clients["caisse"]
    ids = banque_usd(chef)
    from noyau.bd import executer
    executer("insert into profil_droit (profil_id, droit_code) select id, 'S57' from profil where code = 'agent_credit'")
    def banque(type_, compte, montant, libelle):
        o = compta.post("/api/banque/operations", {"cle": cle(), "date": "2026-11-05", "type": type_, "compteBancaireId": ids["R-CDF-1"], "compte": compte, "libelle": libelle, "montant": montant}, **H).json()
        chef.post(f"/api/banque/visas/{o['id']}/visa", {}, **H); agent.post(f"/api/banque/visas/{o['id']}/validation", {}, **H)
    banque("encaissement", "72700000", 500000, "Commission reçue"); banque("decaissement", "61000000", 120000, "Frais de tenue")
    comptabiliser_journee(clients, journee)
    R = "/api/comptabilite/rapprochement"
    ctx = compta.get(f"{R}/contexte", **H).json()
    assert any(c["id"] == ids["R-CDF-1"] for c in ctx["comptes"]) and caisse.get(f"{R}/contexte", **H).status_code == 403
    q = {"compteBancaireId": ids["R-CDF-1"], "du": "2026-11-01", "au": "2026-11-30"}
    j = compta.get(f"{R}/journal", q, **H).json()
    assert (j["soldeDebut"], j["soldeComptable"], [(x["libelle"], x["debit"], x["credit"]) for x in j["lignes"]]) == (0, 380000, [("Commission reçue", 500000, 0), ("Frais de tenue", 0, 120000)])
    assert "Banque et Compte" in compta.get(f"{R}/journal", {"du": "2026-11-01", "au": "2026-11-30"}, **H).json()["message"]
    assert "Solde Fin" in compta.post(f"{R}/etat", {**q, "lignes": []}, **H).json()["message"]
    enc = j["lignes"][0]["id"]
    e = compta.post(f"{R}/etat", {**q, "soldeFin": 500000, "lignes": [enc]}, **H).json()
    assert (e["suspensDebit"], e["suspensCredit"], e["soldeTheorique"], e["ecart"]) == (0, 120000, 500000, 0)        # le décaissement n'est pas encore débité par la banque
    assert compta.post(f"{R}/etat", {**q, "soldeFin": 480000, "lignes": [enc]}, **H).json()["ecart"] == -20000
    assert "plus dans le journal" in compta.post(f"{R}/etat", {**q, "soldeFin": 1, "lignes": ["999:1"]}, **H).json()["message"]
    r = compta.post(R, {**q, "soldeFin": 500000, "lignes": [enc]}, **H)
    assert r.status_code == 200 and r.json()["id"], r.content
    assert "couvre déjà" in compta.post(R, {**q, "soldeFin": 500000, "lignes": []}, **H).json()["message"]
    j2 = compta.get(f"{R}/journal", {**q, "du": "2026-12-01", "au": "2026-12-31"}, **H).json()
    assert (j2["soldeDebut"], [x["libelle"] for x in j2["lignes"]]) == (500000, ["Frais de tenue"])                 # la ligne pointée ne revient plus
    h = compta.get(f"{R}/historique", {"du": "2026-01-01", "au": "2099-12-31"}, **H).json()
    assert [(x["soldeReleve"], x["soldeComptable"], x["ecart"], x["lignes"]) for x in h] == [(500000, 380000, 0, 1)]
    assert compta.get(f"{R}/historique", {"du": "2026-01-01", "au": "2099-12-31", "periodeDu": "2027-01-01"}, **H).json() == []


def test_lettrage_et_controles(clients, journee):
    """S119 (p. 138 et 160) : les lignes définitives d'un compte, lettrées quand le débit coché égale le crédit ; S143 (p. 136 et 162) : trésorerie
    (caisses et banques) ; détail par jour du compte de résultat (S122, ancien état des revenus de S118, plan d'allègement 7.11)"""
    chef, compta, caisse = clients["chef"], clients["compta"], clients["caisse"]
    od = next(j["id"] for j in compta.get(f"{OC}/contexte", **H).json()["journaux"] if j["code"] == "OD")
    base = {"journalId": od, "periode": "11/2026", "jour": 5, "libelle": "Facture à recevoir"}
    def ecriture(lignes):
        e = None
        for compte, sens, m in lignes:
            e = compta.post("/api/comptabilite/ecritures/lignes", {**base, "compte": compte, sens: m}, **H).json()
        viser_valider(clients, e["id"])
    ecriture([("61000000", "debit", 300000), ("46100000", "credit", 300000)])
    ecriture([("46100000", "debit", 300000), ("72700000", "credit", 300000)])
    L = "/api/comptabilite/lettrage"
    assert compta.get(L, {"compte": "46100000", "du": "2026-11-01"}, **H).json()["lignes"] == []                         # rien de définitif avant la comptabilisation
    tr = compta.get("/api/comptabilite/controle/tresorerie", {"date": "2026-11-05"}, **H).json()
    assert tr["caisses"] and tr["totalCaisses"]["CDF"] == sum(x["solde"] for x in tr["caisses"] if x["devise"] == "CDF")
    assert "Date" in compta.get("/api/comptabilite/controle/tresorerie", **H).json()["message"]
    assert caisse.get("/api/comptabilite/controle/tresorerie?date=2026-11-05", **H).status_code == 403
    comptabiliser_journee(clients, journee)
    l = compta.get(L, {"compte": "46100000", "du": "2026-11-01"}, **H).json()
    assert (l["intitule"], [(x["debit"], x["credit"], x["lettre"]) for x in l["lignes"]]) == ("Créditeurs divers", [(0, 300000, ""), (300000, 0, "")])
    # Plan d'allègement 7.13 : le compte se choisit parmi les comptes lettrables (lignes définitives au débit et au crédit)
    cl = [x["compte"] for x in compta.get(f"{L}/comptes", **H).json()]
    assert "46100000" in cl and "61000000" not in cl and "72700000" not in cl
    ids_ = [x["id"] for x in l["lignes"]]
    assert "au moins deux" in compta.post(L, {"compte": "46100000", "lignes": ids_[:1]}, **H).json()["message"]
    assert "Compte" in compta.post(L, {"compte": "", "lignes": ids_}, **H).json()["message"]
    r = compta.post(L, {"compte": "46100000", "lignes": ids_}, **H)
    assert r.status_code == 200 and r.json() == {"code": "A", "montant": 300000}, r.content
    assert "déjà lettrée" in compta.post(L, {"compte": "46100000", "lignes": ids_}, **H).json()["message"]
    assert compta.get(L, {"compte": "46100000", "du": "2026-11-01"}, **H).json()["lignes"] == []
    assert [x["lettre"] for x in compta.get(L, {"compte": "46100000", "du": "2026-11-01", "etat": "lettrees"}, **H).json()["lignes"]] == ["A", "A"]
    l610 = compta.get(L, {"compte": "61000000", "du": "2026-11-01"}, **H).json()["lignes"]
    l727 = compta.get(L, {"compte": "72700000", "du": "2026-11-01"}, **H).json()["lignes"]
    assert "total débit doit égaler" in compta.post(L, {"compte": "61000000", "lignes": [l610[0]["id"], l610[0]["id"]]}, **H).json()["message"] and l727
    # Plan d'allègement 7.11 : l'état des revenus devient l'option « Détail par jour » du compte de résultat (S122) ; l'ancienne adresse n'existe plus
    rj = compta.get("/api/comptabilite/etats-financiers/resultat", {"du": "2026-11-01", "au": "2026-11-30", "parJour": "true"}, **H).json()["jours"]
    assert (sum(x["charges"] for x in rj), sum(x["produits"] for x in rj), sum(x["resultat"] for x in rj), rj[0]["date"]) == (300000, 300000, 0, "2026-11-05")
    assert "jours" not in compta.get("/api/comptabilite/etats-financiers/resultat", {"du": "2026-11-01", "au": "2026-11-30"}, **H).json()
    assert compta.get("/api/comptabilite/controle/revenus", {"du": "2026-11-01", "au": "2026-11-30"}, **H).status_code == 404


def test_annulation_reglement_credit(clients, journee):
    """S142 (p. 158) : annulation d'un règlement de crédit fait par prélèvement sur compte : écriture inverse liée (PCCI § 3.3), le règlement quitte le
    crédit ; par une autre personne que celle qui l'a saisi ; rapport des annulations (S118)"""
    chef, compta, caisse = clients["chef"], clients["compta"], clients["caisse"]
    cid = credit_debloque(clients, journee)
    tid = ident("select tiers_id from credit where id = %s", (cid,))
    k = next(x for x in compta.get(f"/api/credit/remboursement/comptes/{tid}", **H).json() if x["devise"] == "CDF" and x["disponible"] >= 1000000)
    echeances = lambda: lignes_bd("select rang, capital, interet from echeance where credit_id = %s order by rang", (cid,))
    ech0 = echeances()
    par_la_file(clients, compta.post(f"/api/comptabilite/remboursement/{cid}", {"mandataire": "Moi-même", "compteId": k["id"], "montant": 1000000, "ordreClient": "Ordre écrit"}, **H))
    assert echeances() != ech0                                                                       # remboursement anticipé : l'échéancier est recalculé
    avant_cap = ident("select coalesce(sum(case sens when 'D' then montant_devise else -montant_devise end), 0) from ligne_ecriture where contrat_ref = %s", (f"credit:{cid}",))
    A = "/api/comptabilite/annulation-reglement"
    l = compta.get(A, **H).json()
    assert [(x["credit"] != "", x["montant"], x["compteClient"]) for x in l] == [(True, 1000000, k["numero"])]
    rid = l[0]["id"]
    CR = "/api/conformite/centrale-risques"
    ann = lambda: [(x["typeLibelle"], x["date"], x["montant"]) for x in chef.get(f"{CR}?du=2026-11-01&au=2026-11-05", **H).json() if x["type"] == "annulation_remboursement"]
    rb = next(x for x in chef.get(f"{CR}?du=2026-11-01&au=2026-11-05", **H).json() if x["type"] == "remboursement")
    assert chef.post(f"{CR}/declarations", {"evenements": [{"type": "remboursement", "objetId": rb["objetId"]}], "date": "2026-11-05", "reference": "CR-RB-1"}, **H).status_code == 200
    assert "Quatre yeux" in compta.post(f"{A}/{rid}", **H).json()["message"]
    assert caisse.post(f"{A}/{rid}", **H).status_code == 403
    r = chef.post(f"{A}/{rid}", **H)
    assert r.status_code == 200 and "OD" in r.json()["pieceAnnulation"], r.content
    assert ident("select count(*) from remboursement where credit_id = %s", (cid,)) == 0 and ident("select count(*) from remboursement_annule where credit_id = %s", (cid,)) == 1
    apres = next(x for x in compta.get(f"/api/credit/remboursement/comptes/{tid}", **H).json() if x["id"] == k["id"])
    assert apres["solde"] == k["solde"]                                                             # le client retrouve la somme prélevée
    assert echeances() == ech0                                                                       # les échéances d'avant le règlement reviennent
    assert ident("select coalesce(sum(case sens when 'D' then montant_devise else -montant_devise end), 0) from ligne_ecriture where contrat_ref = %s", (f"credit:{cid}",)) > avant_cap
    assert ident("select type || ' ' || (contre_passe_id is not null) from ecriture order by id desc limit 1") == "contre_passation true"
    assert chef.get(A, **H).json() == [] and "N° de pièce" in chef.post(f"{A}/{rid}", **H).json()["message"]
    # Remboursement déjà déclaré puis annulé : déclaration de modification (Instr. BCC 05, annexe I, art. 7, al. 1 ; registre T278)
    assert ann() == [("Remboursement annulé", "2026-11-05", 1000000)]
    assert chef.post(f"{CR}/declarations", {"evenements": [{"type": "annulation_remboursement", "objetId": rb["objetId"]}], "date": "2026-11-05", "reference": "CR-RB-2"},
                     **H).status_code == 200
    an = compta.get("/api/comptabilite/controle/annulations", {"du": "2026-11-01", "au": "2026-11-30"}, **H).json()
    assert [(x["type"], x["montant"], x["ancienne"] != x["nouvelle"], x["nom"] != "") for x in an] == [("Remboursement de crédit", 1000000, True, True)]
    assert compta.get("/api/comptabilite/controle/annulations", {"du": "2026-11-01", "au": "2026-11-30", "type": "depot"}, **H).json() == []
    assert balance_equilibree(compta)
    # Remboursement annulé avant toute déclaration : rien à déclarer
    par_la_file(clients, compta.post(f"/api/comptabilite/remboursement/{cid}", {"mandataire": "Moi-même", "compteId": k["id"], "montant": 1000000, "ordreClient": "Ordre écrit"}, **H))
    r2 = compta.get(A, **H).json()[0]["id"]
    assert chef.post(f"{A}/{r2}", **H).status_code == 200
    assert len(ann()) == 1
    assert "Événement inconnu" in chef.post(f"{CR}/declarations", {"evenements": [{"type": "annulation_remboursement", "objetId": r2}], "date": "2026-11-05",
                                                                   "reference": "CR-RB-3"}, **H).json()["message"]


# ---------- Comptabilité : états financiers (S122) et indicateurs financiers (S123) ----------
def test_livre_inventaire(clients, journee):
    """Livre d'inventaire (PCCI § 3.3 ; registre T244) : bilan et compte de résultat de l'exercice, soldes des comptes de bilan au 31 décembre et
    inventaire des immobilisations ; numéroté et daté à son établissement (PCCI chap. 3, § 8) ; droit des états financiers (S122)"""
    compta, caisse = clients["compta"], clients["caisse"]
    od = next(j["id"] for j in compta.get(f"{OC}/contexte", **H).json()["journaux"] if j["code"] == "OD")
    base = {"journalId": od, "periode": "11/2026", "jour": 5, "libelle": "Loyer du siège"}
    e = None
    for compte, sens, m in (("64000000", "debit", 300000), ("46100000", "credit", 300000)):
        e = compta.post("/api/comptabilite/ecritures/lignes", {**base, "compte": compte, sens: m}, **H).json()
    viser_valider(clients, e["id"])
    comptabiliser_journee(clients, journee)
    LI = "/api/comptabilite/etats-financiers/livre-inventaire"
    assert caisse.get(LI, {"exercice": 2026}, **H).status_code == 403
    r = compta.get(LI, {"exercice": 1990}, **H); assert r.status_code == 422 and "Exercice inconnu" in r.json()["message"]
    r = compta.get(LI, {}, **H); assert r.status_code == 422 and "Exercice" in r.json()["message"]
    li = compta.get(LI, {"exercice": 2026}, **H).json()
    assert (li["exercice"], li["du"], li["au"], li["cloture"]) == (2026, "2026-01-01", "2026-12-31", False)
    assert li["edition"]["numero"] >= 1 and li["edition"]["le"]
    assert compta.get(LI, {"exercice": 2026}, **H).json()["edition"]["numero"] == li["edition"]["numero"] + 1      # chaque établissement prend le numéro suivant
    assert li["bilan"]["equilibre"] and li["bilan"]["au"] == "2026-12-31" and li["resultat"]["lignes"][-1]["libelle"] == "Résultat net de l'exercice"
    assert {"compte": "46100000", "intitule": "Créditeurs divers", "debit": 0, "credit": 300000} in li["comptes"]
    assert all(c["compte"][0] in "12345" and (c["debit"] == 0 or c["credit"] == 0) for c in li["comptes"])
    net = li["resultat"]["lignes"][-1]["n"]
    assert sum(c["debit"] for c in li["comptes"]) - sum(c["credit"] for c in li["comptes"]) == net      # le résultat de l'exercice ferme l'inventaire des comptes
    assert li["immobilisations"] == []


def test_etats_financiers(clients, journee):
    """S122 (p. 140 et 141) : bilan, hors bilan, compte de résultat et états annexes selon les modèles du PCCI (chap. 14) ; S123 (p. 142) : les onze
    indicateurs de l'Instr. BCC 004. Écritures définitives seulement ; le bilan est équilibré ; le tableau de flux retombe sur les liquidités."""
    compta, caisse = clients["compta"], clients["caisse"]
    od = next(j["id"] for j in compta.get(f"{OC}/contexte", **H).json()["journaux"] if j["code"] == "OD")
    base = {"journalId": od, "periode": "11/2026", "jour": 5, "libelle": "Loyer du siège"}
    e = None
    for compte, sens, m in (("64000000", "debit", 300000), ("46100000", "credit", 300000)):
        e = compta.post("/api/comptabilite/ecritures/lignes", {**base, "compte": compte, sens: m}, **H).json()
    viser_valider(clients, e["id"])
    EF, q = "/api/comptabilite/etats-financiers", {"du": "2026-01-01", "au": "2026-11-05", "exercice": 2026}
    ctx = compta.get(f"{EF}/contexte", **H).json()
    assert [a["code"] for a in ctx["annexes"]] == ["emplois", "flux", "credits", "depots", "avoirs", "monnaies", "emprunts", "engagements-normaux", "engagements-litigieux", "engagements-recus", "hors-bilan-litigieux", "agr", "balance-agee-nature", "durees-initiales", "durees-residuelles", "pertes-prets", "risques-generaux", "parties-liees", "agents-economiques", "rapport-activites", "pilier-3"] and ctx["typesBilan"][0]["libelle"] == "Version développée"
    avant = compta.get(f"{EF}/bilan", q, **H).json()
    comptabiliser_journee(clients, journee)
    b = compta.get(f"{EF}/bilan", q, **H).json()
    assert b["equilibre"] and b["totalActif"]["n"] == b["totalPassif"]["n"] > 0 and b["nonRattaches"] == [], (b["totalActif"], b["totalPassif"], b["nonRattaches"])
    assert [x["code"] for x in b["actif"]] == [str(i) for i in range(1, 9)] and [x["code"] for x in b["passif"]] == [str(i) for i in range(1, 15)]
    autres = lambda x: next(y for y in x["passif"] if y["libelle"] == "Autres passifs")
    assert {"compte": "46100000", "intitule": "Créditeurs divers", "n": 300000, "n1": 0} in autres(b)["comptes"]
    assert autres(b)["n"] - autres(avant)["n"] == 300000                                         # la journée pas encore comptabilisée ne comptait pas (T13)
    m = compta.get(f"{EF}/bilan", {**q, "type": "masses"}, **H).json()                           # Par masses (registre S122-14) : quatre masses, total identique
    assert [len(m["actif"]), len(m["passif"]), m["equilibre"], m["totalActif"]["n"]] == [4, 4, True, b["totalActif"]["n"]], (m["totalActif"], m["totalPassif"], b["totalActif"])
    assert all(c["n"] or c["n1"] for x in m["actif"] + m["passif"] for c in x["comptes"]) and {"compte": "57", "intitule": "Caisse"}.items() <= next(c for c in m["actif"][0]["comptes"] if c["compte"] == "57").items()
    assert compta.get(f"{EF}/resultat", {**q, "type": "masses"}, **H).status_code == 422
    r = compta.get(f"{EF}/resultat", {**q, "sansVidage": True}, **H).json()
    libelles = [x["libelle"] for x in r["lignes"]]
    assert libelles[8] == "Produit Net Financier" and libelles[-1] == "Résultat net de l'exercice" and len(libelles) == 25
    charges = next(x for x in r["lignes"] if x["libelle"] == "Charges générales d'exploitation")
    assert charges["n"] >= 300000 and {"compte": "64000000", "n": 300000} in [{"compte": c["compte"], "n": c["n"]} for c in charges["comptes"]]
    net = r["lignes"][-1]["n"]
    formation = next((c["n"] for c in b["passif"][-1]["comptes"] if c["intitule"].startswith("Résultat en formation")), 0)
    assert net == formation and r["nonRattaches"] == []
    pnf, rbe, rcai = r["lignes"][8]["n"], r["lignes"][13]["n"], r["lignes"][18]["n"]
    signe = lambda x: x["n"] if x["signe"] == "+" else -x["n"]
    assert pnf == sum(signe(x) for x in r["lignes"][:8]) and rbe == pnf + sum(signe(x) for x in r["lignes"][9:13]) and rcai == rbe + sum(signe(x) for x in r["lignes"][14:18])
    # la subvention d'exploitation (76) est au résultat exceptionnel, après le résultat courant (PCCI, classe 8 ; registre S122-6)
    assert [x["libelle"] for x in r["lignes"][19:23]] == ["Subvention d'exploitation", "Produits exceptionnels", "Pertes exceptionnelles", "Résultat exceptionnel"]
    h = compta.get(f"{EF}/hors-bilan", q, **H).json()
    assert [x["code"] for x in h["postes"]] == ["00", "01", "04", "06"] and [l["libelle"] for l in h["postes"][0]["lignes"]] == ["Engagements de financement", "Engagements de garanties"]
    fl = compta.get(f"{EF}/annexe", {**q, "annexe": "flux"}, **H).json()
    assert fl["controle"] and fl["lignes"][0]["titre"] and fl["lignes"][-1]["libelle"].startswith("LIQUIDITES ET EQUIVALENTS")
    assert fl["lignes"][-1]["n"] == sum(x["n"] for x in b["actif"][0]["comptes"] if x["compte"].startswith(("56", "57", "59"))) - sum(
        x["n"] for x in b["passif"][0]["comptes"] if x["compte"].startswith(("56", "59")))
    em = compta.get(f"{EF}/annexe", {**q, "annexe": "emplois"}, **H).json()
    assert em["emplois"] == em["ressources"] and len(em["lignes"]) == 22
    dep = compta.get(f"{EF}/annexe", {**q, "annexe": "depots"}, **H).json()
    for code in ("engagements-normaux", "engagements-litigieux", "engagements-recus", "hors-bilan-litigieux", "agr", "balance-agee-nature"):   # B7 : Instr. BCC 009, art. 1er
        x = compta.get(f"{EF}/annexe", {**q, "annexe": code}, **H)
        assert x.status_code == 200, x.content
        assert x.json()["forme"] == ("tableau" if code in ("agr", "balance-agee-nature") else "ventilation")
    assert dep["n"] == sum(x["n"] for x in b["passif"][1]["comptes"]) - sum(x["n"] for x in b["actif"][1]["comptes"] if x["compte"][:2] in ("33", "34", "35", "36", "37"))
    mo = compta.get(f"{EF}/annexe", {**q, "annexe": "monnaies"}, **H).json()
    assert "CDF" in [x["devise"] for x in mo["lignes"]] and sum(x["positionCdf"] for x in mo["lignes"]) == formation + sum(
        c["n"] for c in b["passif"][-2]["comptes"] if not c["compte"])                         # avoirs moins engagements : le résultat pas encore viré
    assert "Annexe" in compta.get(f"{EF}/annexe", q, **H).json()["message"]
    # État trimestriel (PCCI § 2.2) : la période se choisit ; le quatrième trimestre donne le même résultat que la période depuis le 1er octobre
    tri = {"exercice": 2026, "du": "2026-10-01", "au": "2026-12-31", "sansVidage": "true"}
    rt = compta.get(f"{EF}/resultat", tri, **H)
    assert rt.status_code == 200, rt.content
    assert compta.get(f"{EF}/bilan", tri, **H).json()["equilibre"] is True and rt.json()["du"] == "2026-10-01"
    assert "exercice 2026" in compta.get(f"{EF}/bilan", {**q, "du": "2025-12-01"}, **H).json()["message"]
    assert caisse.get(f"{EF}/bilan", q, **H).status_code == 403
    ind = compta.get("/api/comptabilite/indicateurs-financiers", {"exercice": 2026, "indicateur": "mensuel", "mois": 11}, **H).json()
    assert (ind["du"], ind["au"], len(ind["lignes"])) == ("2026-11-01", "2026-11-30", 11) and ind["lignes"][0]["v"][1] == "Portefeuille à Risque"
    assert compta.get("/api/comptabilite/indicateurs-financiers", {"exercice": 2026, "indicateur": "annuel"}, **H).json()["du"] == "2026-01-01"
    assert "Mois" in compta.get("/api/comptabilite/indicateurs-financiers", {"exercice": 2026}, **H).json()["message"]


# ---------- Budget : financement (S126), nouveau budget (S124), consultation, suivi et consommation (S125) ----------
def test_budget_et_financement(clients, journee):
    """S126 (p. 143 à 145) : types de financement, bailleurs, lignes de financement. S124 (p. 142) : définir un budget, le reconduire. S125 (p. 143) :
    consultation, modification, suppression ; suivi budgétaire : le réalisé vient des écritures définitives, rattachées à leur ligne budgétaire."""
    chef, compta, caisse = clients["chef"], clients["compta"], clients["caisse"]
    F, B, BG = "/api/referentiels/financement", "/api/budget-referentiels", "/api/budget"
    def ok(c, url, corps):
        r = c.post(url, corps, **H); assert r.status_code == 200, r.content; return r.json()
    msg = lambda c, url, corps: c.post(url, corps, **H).json()["message"]
    # S126 : listes ; le bailleur rejoint le référentiel du budget (S19, plan d'allègement, point 9.4) : le chef les tient
    t = ok(chef, f"{F}/types_financement", {"code": "RES_AFFECT", "libelle": "Ressources affectées"})
    assert t["fiche"]["entete"] == "Types de lignes de financement" and [x["menu"] for x in t["catalogue"]] == ["Lignes de financement", "Types de financement", "Bailleur"]
    ta = t["lignes"][0]["id"]
    assert "existe déjà" in msg(chef, f"{F}/types_financement", {"code": "res_affect", "libelle": "Autre"})
    b = ok(chef, f"{F}/bailleurs", {"typeBailleur": "Institutions sans but lucratif", "code": "B0000001", "nom": "Fonds Exemple"})
    bid = b["lignes"][0]["id"]
    assert "inconnu" in msg(chef, f"{F}/bailleurs", {"typeBailleur": "Autre", "code": "B2", "nom": "X"})
    for _ in range(2):                                               # deux lignes peuvent porter le même libellé (capture p. 144)
        lf = ok(chef, f"{F}/lignes_financement", {"libelle": "Fonds Exemple", "montant": 0, "typeId": ta})
    assert [x["affichage"]["typeId"] for x in lf["lignes"]] == ["Ressources affectées", "Ressources affectées"]
    assert "Type" in msg(chef, f"{F}/lignes_financement", {"libelle": "Sans type", "montant": 0})
    assert "Lignes de financement" in msg(chef, f"{F}/types_financement/{ta}/suppression", {})
    assert caisse.post(f"{F}/bailleurs", {"code": "B9", "nom": "X"}, **H).status_code == 403
    # S19 : plans, types, période, centre, lignes (le bailleur vient de S126)
    tc = {x["code"]: x["id"] for x in chef.get(f"{B}/types_centre", **H).json()["lignes"]}
    ce = next(x["id"] for x in ok(chef, f"{B}/centres", {"code": "SIE", "libelle": "Siège", "typeId": tc["SER"]})["lignes"] if x["code"] == "SIE")
    tb = {x["code"]: x["id"] for x in ok(chef, f"{B}/types_budget", {"code": "FONC", "libelle": "Fonctionnement", "paramCompte": "6*"})["lignes"]}
    tp = next(x["id"] for x in ok(chef, f"{B}/types_periode", {"code": "ANN", "libelle": "Annuel", "dureeMois": 12})["lignes"] if x["code"] == "ANN")
    pe = next(x["id"] for x in ok(chef, f"{B}/periodes", {"code": "A", "libelle": "Année", "typeId": tp, "debut": "01/01", "fin": "31/12"})["lignes"] if x["code"] == "A")
    assert compta.post(f"{B}/plans", {"annee": 2026, "code": "B26", "libelle": "Budget 2026"}, **H).status_code == 403
    ok(compta, "/api/budget/plans", {"annee": 2026, "code": "B26", "libelle": "Budget 2026"})   # point 9.4 : le budget se crée dans l'écran Budgets
    pl = {x["code"]: x["id"] for x in ok(chef, f"{B}/plans", {"annee": 2025, "code": "B25", "libelle": "Budget 2025"})["lignes"]}
    ok(chef, f"{B}/lignes", {"numero": "L1", "libelle": "Loyers", "planId": pl["B26"], "centreId": ce, "bailleurId": bid})
    lg = {x["numero"]: x["id"] for x in ok(chef, f"{B}/lignes", {"numero": "L2", "libelle": "Fournitures", "planId": pl["B26"], "centreId": ce})["lignes"] if x["planId"] == pl["B26"]}
    assert "Ligne de plan budgétaire" in msg(chef, f"{F}/bailleurs/{bid}/suppression", {})
    # S124 : définir le budget
    ctx = compta.get(f"{BG}/contexte", **H).json()
    assert next(x for x in ctx["lignes"] if x["numero"] == "L1")["financement"] == "Fonds Exemple" and ctx["plans"][0]["code"] == "B26"
    cpt = compta.get(f"{BG}/comptes", {"typeId": tb["FONC"]}, **H).json()
    assert cpt and all(c["numero"].startswith("6") for c in cpt)
    base = {"planId": pl["B26"], "typeId": tb["FONC"], "periodeId": pe}
    assert "Ligne budgétaire" in msg(compta, f"{BG}/valeurs", base)
    assert "Compte" in msg(compta, f"{BG}/valeurs", {**base, "ligneId": lg["L1"], "valeur": 1})
    assert "type de budget" in msg(compta, f"{BG}/valeurs", {**base, "ligneId": lg["L1"], "compte": "461", "valeur": 100})
    assert "Valeur" in msg(compta, f"{BG}/valeurs", {**base, "ligneId": lg["L1"], "compte": "640"})
    ok(compta, f"{BG}/valeurs", {**base, "ligneId": lg["L1"], "compte": "640", "valeur": 1000000})
    v = ok(compta, f"{BG}/valeurs", {**base, "ligneId": lg["L2"], "compte": "640", "valeur": 500000})
    assert (v["total"], [(x["numero"], x["financement"], x["valeur"]) for x in v["lignes"]]) == (1500000, [("L1", "Fonds Exemple", 1000000), ("L2", "", 500000)])
    assert "déjà une valeur" in msg(compta, f"{BG}/valeurs", {**base, "ligneId": lg["L1"], "compte": "640", "valeur": 5})
    assert caisse.post(f"{BG}/valeurs", {**base, "ligneId": lg["L1"], "compte": "64100000", "valeur": 5}, **H).status_code == 403
    # S125 : modifier, puis suivi ; une écriture saisie sur la ligne L1, une autre sans ligne
    v = ok(compta, f"{BG}/valeurs/{v['lignes'][1]['id']}", {"valeur": 600000})
    assert v["total"] == 1600000
    od = next(j["id"] for j in compta.get(f"{OC}/contexte", **H).json()["journaux"] if j["code"] == "OD")
    def ecriture(libelle, montant, ligne=None):
        e = None
        for compte, sens in (("64000000", "debit"), ("46100000", "credit")):
            e = compta.post("/api/comptabilite/ecritures/lignes", {"journalId": od, "periode": "11/2026", "jour": 5, "libelle": libelle, "compte": compte, sens: montant,
                                                                 **({"typeBudgetId": tb["FONC"], "ligneBudgetId": ligne} if ligne and compte == "64000000" else {})}, **H).json()
        viser_valider(clients, e["id"])
    ecriture("Loyer", 300000, lg["L1"]); ecriture("Divers", 40000)
    s0 = compta.get(f"{BG}/suivi", {"planId": pl["B26"], "periodeId": pe}, **H).json()
    assert s0["realise"] == 0                                                                    # rien de définitif avant la comptabilisation (T13)
    comptabiliser_journee(clients, journee)
    s = compta.get(f"{BG}/suivi", {"planId": pl["B26"], "periodeId": pe}, **H).json()
    assert [(x["numero"], x["prevu"], x["realise"], x["ecart"], x["taux"]) for x in s["lignes"]] == [("L1", 1000000, 300000, 700000, 30.0), ("L2", 600000, 0, 600000, 0.0)]
    assert s["nonAffectes"] == [{"compte": "640", "realise": 40000}] and (s["du"], s["au"]) == ("2026-01-01", "2026-12-31")
    fi = compta.get(f"{BG}/suivi", {"planId": pl["B26"], "periodeId": pe, "mode": "financement"}, **H).json()["groupes"]
    assert [(g["libelle"], g["prevu"], g["realise"]) for g in fi] == [("Fonds Exemple", 1000000, 300000), ("Sans bailleur", 600000, 0)]
    an = compta.get(f"{BG}/suivi", {"planId": pl["B26"], "periodeId": pe, "mode": "analytique"}, **H).json()["groupes"]
    assert [(g["libelle"], g["charges"], g["resultat"]) for g in an] == [("Siège", 300000, -300000)]
    assert "Date fin" in compta.get(f"{BG}/suivi", {"planId": pl["B26"], "periodeId": pe, "dateFin": "2027-01-15"}, **H).json()["message"]
    assert compta.get(f"{BG}/suivi", {"planId": pl["B26"], "periodeId": pe, "dateFin": "2026-10-31"}, **H).json()["realise"] == 0
    co = compta.get(f"{BG}/consommation", {"exercice": 2026, "periodeId": pe}, **H).json()
    assert [(x["centre"], x["numero"], x["prevu"], x["consomme"], x["disponible"]) for x in co["lignes"]] == [("Siège", "L1", 1000000, 300000, 700000), ("Siège", "L2", 600000, 0, 600000)]
    assert "Exercice" in compta.get(f"{BG}/consommation", {"periodeId": pe}, **H).json()["message"]
    # S124 : reconduire dans le budget 2025 (vide) ; S125 : supprimer le budget du type et de la période
    assert "autre budget" in msg(compta, f"{BG}/reconduction", {"ancienPlanId": pl["B26"], "nouveauPlanId": pl["B26"]})
    r = ok(compta, f"{BG}/reconduction", {"ancienPlanId": pl["B26"], "nouveauPlanId": pl["B25"]})
    assert (r["budget"]["code"], r["total"], [x["numero"] for x in r["lignes"]]) == ("B25", 1600000, ["L1", "L2"])
    assert "déjà des valeurs" in msg(compta, f"{BG}/reconduction", {"ancienPlanId": pl["B26"], "nouveauPlanId": pl["B25"]})
    assert compta.get(f"{BG}/valeurs", {"planId": pl["B25"], "tout": "true"}, **H).json()["total"] == 1600000
    assert ok(compta, f"{BG}/suppression", {**base, "planId": pl["B25"]})["lignes"] == []
    assert "Rien à supprimer" in msg(compta, f"{BG}/suppression", {**base, "planId": pl["B25"]})


def test_interets_dav_livret_611(clients):
    """S128, intérêts sur DAV : un compte sur livret (332) au compte 611, un compte d'épargne (330) au 610 (PCCI, compte 61 ; registre T339)"""
    from noyau.bd import executer
    chef, compta = clients["chef"], clients["compta"]
    connecter(chef, "jpmukendi"); connecter(compta, "plumbala")
    executer("update produit_epargne set calcul_interet = true, taux_interet = 12 where code in ('EAV-CDF', 'EAV-USD')")
    executer("update produit_epargne set compte_lie = '332' where code = 'EAV-CDF'")
    r = chef.post("/api/journees", {"date": "2026-11-30"}, **H); assert r.status_code == 200, r.content
    q = {"exercice": 2026, "mois": 11}
    a = [x for x in compta.get("/api/autres/calculs/interets-dav", q, **H).json()["lignes"] if x["etat"] == "À servir"]
    cdf, usd = [x for x in a if x["devise"] == "CDF"], [x for x in a if x["devise"] == "USD"]
    assert cdf and usd, a
    r = compta.post("/api/autres/calculs/interets-dav", q, **H); assert r.status_code == 200, r.content
    assert (solde_compte("611"), solde_compte("610")) == (sum(x["interet"] for x in cdf), sum(x["interet"] for x in usd))
    assert "Aucun intérêt à servir" in compta.post("/api/autres/calculs/interets-dav", q, **H).json()["message"]


def test_calculs_et_clotures(clients, journee):
    """S128 (p. 163) : frais de tenue de compte, intérêts courus des DAT. S127 : clôture du mois (PCCI § 3.4, réévaluation § 7.1) et de l'exercice
    (classe 8, résultat au compte 13)."""
    from noyau.bd import executer
    chef, compta, agent = clients["chef"], clients["compta"], clients["agent"]
    A = "/api/autres"
    msg = lambda r: r.json()["message"]
    executer("update produit_epargne set tenue_compte = true where code = 'EAV-CDF'")
    executer("update tiers set sous_type_client = 'Homme' where numero = '0412-000318'")
    q = {"exercice": 2026, "mois": 11}
    assert "Paramétrage > Frais" in msg(compta.get(f"{A}/calculs/tenue", q, **H))
    f = chef.post("/api/parametrage/frais", {"typeOperation": "TENUE_COMPTE", "libelle": "Tenue de compte", "fondement": "autorisation_bcc", "autorisationBcc": "BCC/2026/001"}, **H).json()
    assert "Montant" in msg(chef.post("/api/parametrage/frais-operation", {"fraisId": f["id"], "nature": "Taux", "valeur": 100, "compte": "72000000", "sousTypes": ["Personne physique"]}, **H))
    assert chef.post("/api/parametrage/frais-operation", {"fraisId": f["id"], "nature": "Montant", "valeur": 50000, "compte": "72000000", "sousTypes": ["Personne physique"]}, **H).status_code == 200
    em = C("0412-000318-02")
    a = compta.get(f"{A}/calculs/tenue", q, **H).json()
    etats = {x["numero"]: x["etat"] for x in a["lignes"]}
    n = sum(1 for e in etats.values() if e == "À prélever")   # frais par nature du membre : toutes les personnes physiques (plan d'allègement, point 2.2)
    assert etats["0412-000318-02"] == "À prélever" and n >= 2, etats
    avant = solde_compte("720")
    r = compta.post(f"{A}/calculs/tenue", q, **H)
    assert r.status_code == 200 and r.json()["passes"] == n, r.content
    assert avant - solde_compte("720") == 50000 * n
    assert "Rien à prélever" in msg(compta.post(f"{A}/calculs/tenue", q, **H))
    assert "pas fini" in msg(compta.get(f"{A}/calculs/interets-dav", q, **H))
    assert clients["caisse"].post(f"{A}/calculs/tenue", q, **H).status_code == 403
    # Intérêts courus d'un DAT : 1 000 000 à 7,5 %, 92 jours sur 365 = 18 904
    P = {"numero": 6, "code": "DAT", "famille": "EPARGNE", "libelle": "Dépôt à terme", "devise": "CDF", "soldeMinimum": 0, "nbMaxComptes": 1,
         "operer": True, "depotCheque": False, "caution": False, "nantissement": False, "calculerInteret": True, "soldeNegatif": False, "repartitionGroupe": False, "actif": True, "tauxNegociable": True}
    assert chef.post("/api/produits-epargne", P, **H).status_code == 200
    pid = next(x["id"] for x in chef.get("/api/produits-epargne").json()["produits"] if x["code"] == "DAT")
    chef.post("/api/parametrage-epargne", {"onglet": "DAT", "produitId": pid, "compteLie": "340"}, **H)
    kalala = T("0412-000318")
    cdat = agent.post("/api/epargne/comptes", {"cle": cle(), "tiersId": kalala, "produitId": pid}, **H).json()["id"]
    x = agent.post("/api/epargne/dat", {"cle": cle(), "produitId": pid, "tiersId": kalala, "compteEmetteurId": em, "compteDatId": cdat, "montant": 1000000, "duree": 12,
                                        "tauxInteret": "7,5", "tauxPenalite": "2", "aEcheance": True, "dateDepot": "2026-08-05", "observation": "", "reconduction": False}, **H).json()
    assert chef.post(f"/api/epargne/dat/{x['id']}/validation", **H).status_code == 200
    d = compta.get(f"{A}/calculs/interets-dat", **H).json()
    assert [(l["couru"], l["aPasser"], l["compteCharge"], l["compteDette"]) for l in d["lignes"]] == [(18904, 18904, "6122", "349")], d
    assert compta.post(f"{A}/calculs/interets-dat", {}, **H).json()["passes"] == 1 and solde_compte("349") == -18904
    assert "Aucun intérêt couru" in msg(compta.post(f"{A}/calculs/interets-dat", {}, **H))
    assert compta.get(f"{A}/cloture/depot", **H).json()["lignes"][0]["dejaPasse"] == 18904
    r = chef.post(f"/api/epargne/dat/{x['id']}/rupture", {"dateRupture": "2026-11-05", "dateDemande": "2026-11-05"}, **H)
    assert r.status_code == 200, r.content
    assert solde_compte("349") == 0                                                          # la rupture reprend les intérêts courus
    assert "Aucune balance âgée" in msg(compta.get(f"{A}/calculs/provisions", {"date": "2026-11-05"}, **H))
    # Clôture du mois : novembre ne se clôture qu'une fois ses journées comptabilisées et une journée ouverte après lui
    r = compta.post(f"{A}/cloture/mois", q, **H)
    assert r.status_code == 422 and "Période terminée" in msg(r) and "Journées comptabilisées" in msg(r)
    comptabiliser_journee(clients, journee)
    j2 = chef.post("/api/journees", {"date": "2026-12-01"}, **H).json()
    executer("insert into cours_change (institution_id, devise, jour, cours) select id, 'USD', '2026-11-30', 2900 from institution")
    v = compta.get(f"{A}/cloture/comptabilite", q, **H).json()
    assert all(c["ok"] for c in v["mois"]["controles"] if c["bloquant"]) and v["mois"]["reevaluation"]["lignes"], v["mois"]
    assert "15/12/2026" in v["mois"]["echeances"][0] and "fin janvier 2027" in " ".join(v["echeances"])     # B31 : Instr. BCC 009, art. 1er ; Instr. BCC 41, art. 67
    executer("update institution set faitiere_affiliation = 'COOCEC Kinshasa'")                           # B30 : Instr. BCC 0011, art. 29
    assert "Cotisation au fonds de sécurité de COOCEC Kinshasa : 1 %" in " ".join(compta.get(f"{A}/cloture/comptabilite", q, **H).json()["echeances"])
    reev = v["mois"]["reevaluation"]
    p723, p623 = solde_compte("723"), solde_compte("623")
    r = compta.post(f"{A}/cloture/mois", q, **H)
    assert r.status_code == 200, r.content
    assert [p["cloture"] for p in r.json()["periodes"]] == [True] * 11 + [False]
    assert (p723 - solde_compte("723"), solde_compte("623") - p623) == (reev["profit"], reev["perte"])
    # B9 (PCCI § 7.1) : la position de change (472, créditeur) et sa contre-valeur (473, débiteur) se répondent en CDF après la clôture
    cdf = lambda n: ident("""select coalesce(sum(case when l.sens = 'D' then l.montant_cdf else -l.montant_cdf end), 0) from ligne_ecriture l
                             join compte c on c.id = l.compte_id where c.numero like %s""", (n + '%',))
    assert cdf("473") == -cdf("472") and cdf("474") == 0
    assert compta.get(f"{A}/cloture/comptabilite", q, **H).json()["mois"]["reevaluation"]["lignes"] == []
    assert "déjà clôturé" in msg(compta.post(f"{A}/cloture/mois", q, **H))
    assert "Décembre" in msg(compta.post(f"{A}/cloture/mois", {"exercice": 2026, "mois": 12}, **H))
    assert balance_equilibree(compta)
    # Clôture de l'exercice : les comptes de gestion sont soldés, le résultat net va au compte 13
    assert "Période terminée" in msg(compta.post(f"{A}/cloture/exercice", {"exercice": 2026}, **H))
    assert compta.post(f"/api/comptabilite/comptabilisation/{j2['id']}", **H).status_code == 200
    executer("insert into exercice (institution_id, annee, statut, ouvert) select id, 2027, 'ouvert', true from institution on conflict (institution_id, annee) do update set ouvert = true")
    r = chef.post("/api/journees", {"date": "2027-01-04"}, **H); assert r.status_code == 200, r.content.decode()
    net = next(s["montant"] for s in compta.get(f"{A}/cloture/comptabilite", {"exercice": 2026}, **H).json()["soldes"] if s["compte"] == "87")
    ind = lambda: {y["v"][1]: y["v"] for y in agent.get("/api/credit/rapports/indicateurs", {"du": "2026-01-01", "au": "2026-12-31"}, **H).json()["lignes"]}
    avant = ind()
    r = compta.post(f"{A}/cloture/exercice", {"exercice": 2026}, **H)
    assert r.status_code == 200 and r.json()["ecritures"] >= 2 and r.json()["clotureLe"], r.content
    # Conformité C3 (V027-1, V027-2) : l'exercice clôturé garde ses indicateurs, sans les écritures de clôture (Instr. BCC 55, art. 8, al. 2, et art. 9 ; T336)
    apres = ind()
    assert apres == avant and apres["Rentabilité des fonds propres"][2] != 0 and apres["Rendement sur actif"][2] == apres["Rentabilité des fonds propres"][2]
    gestion = ident("""select coalesce(sum(case l.sens when 'D' then l.montant_cdf else -l.montant_cdf end), 0) from ligne_ecriture l join ecriture e on e.id = l.ecriture_id
                       join compte c on c.id = l.compte_id where left(c.numero, 1) in ('6', '7', '8') and extract(year from e.date_valeur) = 2026""")
    r13 = ident("""select coalesce(sum(case l.sens when 'C' then l.montant_cdf else -l.montant_cdf end), 0) from ligne_ecriture l join ecriture e on e.id = l.ecriture_id
                   join compte c on c.id = l.compte_id where (c.numero like '130%%' or c.numero like '131%%') and e.type = 'vidage'""")
    assert gestion == 0 and r13 == net != 0, (gestion, r13, net)
    assert ident("select count(*) from periode where annee = 2026 and statut = 'cloturee'") == 12 and ident("select ouvert from exercice where annee = 2026") is False
    assert "déjà clôturé" in msg(compta.post(f"{A}/cloture/exercice", {"exercice": 2026}, **H))
    assert balance_equilibree(compta)
    # Affectation du résultat 2026, en 2027, sur décision de l'assemblée générale (loi 002/2002, art. 59, 1° ; Instr. BCC 002, art. 19 à 21 ; A1, B14)
    executer("insert into journal_detail (institution_id, annee, journal_id) select institution_id, 2027, id from journal where code = 'OD' on conflict do nothing")
    a = compta.get(f"{A}/cloture/affectation", {"exercice": 2026}, **H).json()
    assert a["resultat"] == r13 and a["cloture"] and not a["affectee"], a
    total = abs(a["resultat"]) - a["imputation"]
    corps = {"exercice": 2026, "decisionReference": "AG ordinaire du 15/03/2027, résolution 3", "decisionLe": "2027-01-04"}
    if a["resultat"] > 0:
        assert a["reserveMinimum"] == -(-a["base"] * 15 // 100) and a["reserveLegale"] in (0, -(-a["resultat"] * 10 // 100))   # loi 22/069, art. 54 (T379)
        if a["reserveMinimum"]:
            assert "au moins 15 %" in msg(compta.post(f"{A}/cloture/affectation", {**corps, "montants": {"reportANouveau": total}}, **H))
        mini = max(a["reserveMinimum"], a["reserveLegale"])
        montants = {"reserveGenerale": mini, "reportANouveau": total - mini}
    else:
        montants = {"reportANouveau": total}
    assert "assemblée générale" in msg(compta.post(f"{A}/cloture/affectation", {**corps, "decisionReference": "", "montants": montants}, **H))
    assert "doit faire le résultat" in msg(compta.post(f"{A}/cloture/affectation", {**corps, "montants": {"reportANouveau": total + 100}}, **H))
    r = compta.post(f"{A}/cloture/affectation", {**corps, "montants": montants}, **H)
    assert r.status_code == 200 and r.json()["affectee"], r.content
    assert solde_compte("130") + solde_compte("131") == 0
    assert "déjà affecté" in msg(compta.post(f"{A}/cloture/affectation", {**corps, "montants": montants}, **H))
    assert balance_equilibree(compta)


def test_reserve_legale(clients, journee):
    """Conformité F3 (V050-3) : réserve légale d'au moins 10 % du résultat net positif, suspendue quand elle atteint le capital libéré, en plus des 15 %
    de la réserve générale ; hors entreprise de micro-crédit (loi 22/069, art. 1er et 54 ; loi 002/2002, art. 59, 1° ; Instr. BCC 002, art. 19 ; T379)"""
    from datetime import date
    from noyau import fin_periode
    from noyau.bd import executer, une
    compta, A = clients["compta"], "/api/autres"
    msg = lambda r: r.json()["message"]
    u = une("select id, institution_id, agence_id from utilisateur where login = 'jpmukendi'")
    ecr = lambda d, c, m: fin_periode.ecrire(u, journee[0]["id"], date(2026, 11, 5), "Essai", "normale", "cloture_exercice",
                                             [{"compte": d, "sens": "D", "devise": "CDF", "montant": m, "cdf": m}, {"compte": c, "sens": "C", "devise": "CDF", "montant": m, "cdf": m}])
    credit = lambda n: -solde_compte(n)
    assert (credit("130"), credit("131"), credit("121")) == (0, 0, 0)
    r1110 = credit("1110")
    ecr("461", "1030", r1110 + 5_000_000 - credit("10"))                  # capital libéré (parts sociales, PCCI 103) : 5 000 000 au-dessus de la réserve légale
    ecr("461", "130", 1_000_000)                                          # excédent de l'exercice
    ecr("121", "461", 600_000)                                            # report à nouveau déficitaire : 60 % du résultat
    executer("update exercice set cloture_le = now() where annee = 2026")
    apercu = lambda: compta.get(f"{A}/cloture/affectation", {"exercice": 2026}, **H).json()
    a = apercu()
    assert (a["resultat"], a["reserveLegale"], a["imputation"], a["base"], a["reserveMinimum"]) == (1_000_000, 100_000, 600_000, 400_000, 60_000), a
    # report de 95 % : l'imputation s'arrête au résultat moins la réserve légale
    ecr("121", "461", 350_000)
    a = apercu()
    assert (a["reserveLegale"], a["imputation"], a["base"], a["reserveMinimum"]) == (100_000, 900_000, 50_000, 7_500), a
    ecr("461", "121", 350_000)
    # réserve légale au niveau du capital libéré : obligation suspendue
    ecr("461", "1110", 5_000_000)
    assert apercu()["reserveLegale"] == 0
    ecr("1110", "461", 5_000_000)
    # entreprise de micro-crédit : société financière, hors art. 54
    profil = ident("select profil from institution")
    executer("update institution set profil = 'entreprise_microcredit'")
    assert apercu()["reserveLegale"] == 0
    executer("update institution set profil = %s", (profil,))
    corps = {"exercice": 2026, "decisionReference": "AG du 15/03/2027, résolution 3", "decisionLe": "2026-11-05"}
    r = compta.post(f"{A}/cloture/affectation", {**corps, "montants": {"reserveGenerale": 60_000, "reportANouveau": 340_000}}, **H)
    assert r.status_code == 422 and "Réserve légale : au moins 10 % du résultat, soit 1 000,00 CDF (loi 22/069, art. 54)." in msg(r), r.content
    r = compta.post(f"{A}/cloture/affectation", {**corps, "montants": {"reserveGenerale": 100_000, "reportANouveau": 300_000}}, **H)
    assert r.status_code == 200 and r.json()["affectee"], r.content
    assert (credit("130"), credit("1110") - r1110, credit("121")) == (0, 100_000, 0)

def test_liquidation(clients, journee, monkeypatch):
    """Conformité D1 (V045-2) : en cas de cessation d'activité, la durée des opérations de liquidation est comptée pour un seul exercice, sous réserve
    de situations annuelles provisoires (PCCI, annexé à l'Instr. BCC 006, § 2.2, al. 1 ; § 4.3.1, al. 2 ; registre T349)"""
    from datetime import date
    from noyau import fin_periode
    from noyau.bd import executer, une
    chef, compta = clients["chef"], clients["compta"]
    A = "/api/autres"
    msg = lambda r: r.json()["message"]
    monkeypatch.setattr(fin_periode, "controles", lambda *a: [])           # les contrôles de clôture sont éprouvés par test_calculs_et_clotures
    monkeypatch.setattr(fin_periode, "reevaluer", lambda *a: 0)
    u = une("select id, institution_id, agence_id from utilisateur where login = 'jpmukendi'")

    def gestion(jid, jour, produit, charge):
        fin_periode.ecrire(u, jid, jour, "Essai : produit", "normale", "cloture_exercice", [{"compte": "461", "sens": "D", "devise": "CDF", "montant": produit, "cdf": produit},
                                                                                          {"compte": "727", "sens": "C", "devise": "CDF", "montant": produit, "cdf": produit}])
        fin_periode.ecrire(u, jid, jour, "Essai : charge", "normale", "cloture_exercice", [{"compte": "640", "sens": "D", "devise": "CDF", "montant": charge, "cdf": charge},
                                                                                         {"compte": "461", "sens": "C", "devise": "CDF", "montant": charge, "cdf": charge}])
    entre = lambda du, au, f="('6', '7', '8')": ident(f"""select coalesce(sum(case l.sens when 'D' then l.montant_cdf else -l.montant_cdf end), 0) from ligne_ecriture l
                                                         join ecriture e on e.id = l.ecriture_id join compte c on c.id = l.compte_id
                                                         where left(c.numero, 1) in {f} and e.date_valeur between %s and %s""", (du, au))
    r13 = lambda: ident("""select coalesce(sum(case l.sens when 'C' then l.montant_cdf else -l.montant_cdf end), 0) from ligne_ecriture l join ecriture e on e.id = l.ecriture_id
                           join compte c on c.id = l.compte_id where (c.numero like '130%%' or c.numero like '131%%') and e.type = 'vidage'""")
    # Cessation d'activité le : au plus tard à la journée ouverte, par le profil d'Exercices (S11)
    assert "au plus tard le 05/11/2026" in msg(chef.post("/api/exercices", {"annee": "", "lignes": [], "cessationLe": "2026-11-06"}, **H))
    assert clients["caisse"].post("/api/exercices", {"annee": "", "lignes": [], "cessationLe": "2026-11-05"}, **H).status_code == 403
    r = chef.post("/api/exercices", {"annee": "", "lignes": [], "cessationLe": "2026-11-05"}, **H)
    assert r.status_code == 200 and r.json()["cessationLe"] == "2026-11-05", r.content
    gestion(journee[0]["id"], date(2026, 11, 5), 500000, 200000)
    comptabiliser_journee(clients, journee)
    j2 = chef.post("/api/journees", {"date": "2026-11-06"}, **H).json()
    gestion(j2["id"], date(2026, 11, 6), 300000, 100000)
    # L'exercice de la cessation va du 1er janvier au 05/11/2026 ; la liquidation commence le lendemain (PCCI § 4.3.1, al. 2)
    v = compta.get(f"{A}/cloture/comptabilite", {"exercice": 2026}, **H).json()
    net = next(x["montant"] for x in v["soldes"] if x["compte"] == "87")
    assert v["liquidation"] and not v["provisoire"] and net == -entre("2026-01-01", "2026-11-05", "('6', '7')") and net != 0, v["soldes"]
    assert "au plus tôt le 06/11/2026" in msg(compta.get("/api/comptabilite/balance", {"du": "2026-01-01", "au": "2026-12-31", "exercice": 2026}, **H))
    assert compta.get("/api/comptabilite/balance", {"du": "2026-01-01", "au": "2026-11-05", "exercice": 2026}, **H).status_code == 200
    r = compta.post(f"{A}/cloture/exercice", {"exercice": 2026}, **H)
    assert r.status_code == 200, r.content
    # Les écritures de clôture soldent la gestion jusqu'à la cessation, à la journée du 05/11 ; la liquidation reste ouverte (situation provisoire)
    assert entre("2026-01-01", "2026-11-05") == 0 and r13() == net
    assert entre("2026-11-06", "2026-12-31", "('6', '7')") == 100000 - 300000
    assert ident("select count(*) from ecriture where type = 'vidage' and date_valeur <> '2026-11-05'") == 0
    assert "clôturé" in msg(chef.post("/api/exercices", {"annee": "", "lignes": [], "cessationLe": "2026-11-04"}, **H))
    # Le livre d'inventaire de l'année de la cessation commence au début de la liquidation (PCCI § 2.2, al. 1 ; § 4.3.1, al. 2)
    LI = "/api/comptabilite/etats-financiers/livre-inventaire"
    li = compta.get(LI, {"exercice": 2026}, **H)
    assert li.status_code == 200 and (li.json()["du"], li.json()["au"]) == ("2026-11-06", "2026-12-31"), li.content
    # L'année suivante : la liquidation continue, un seul exercice depuis le 06/11/2026
    assert compta.post(f"/api/comptabilite/comptabilisation/{j2['id']}", **H).status_code == 200
    executer("insert into exercice (institution_id, annee, statut, ouvert) select id, 2027, 'ouvert', true from institution on conflict (institution_id, annee) do update set ouvert = true")
    executer("insert into journal_detail (institution_id, annee, journal_id) select institution_id, 2027, id from journal where code = 'OD' on conflict do nothing")
    j3 = chef.post("/api/journees", {"date": "2027-01-04"}, **H).json()
    gestion(j3["id"], date(2027, 1, 4), 50000, 400000)
    # Les états de la liquidation prennent ses comptes de gestion depuis le 06/11/2026, même l'année suivante ; la balance reste équilibrée
    b = compta.get("/api/comptabilite/balance", {"du": "2026-11-06", "au": "2027-01-04", "exercice": 2027, "type": "8"}, **H).json()
    mv = {x["compte"][:3]: (x["mouvementDebit"], x["mouvementCredit"]) for x in b["lignes"]}
    assert b["equilibree"] and mv["727"] == (0, 300000) and mv["640"] == (100000, 0), b
    li = compta.get(LI, {"exercice": 2027}, **H).json()
    assert (li["du"], li["au"]) == ("2026-11-06", "2027-12-31") and li["bilan"]["equilibre"], li
    v = compta.get(f"{A}/cloture/comptabilite", {"exercice": 2027}, **H).json()
    assert v["liquidation"] and v["provisoire"] and next(x["montant"] for x in v["soldes"] if x["compte"] == "87") == (300000 - 100000) + (50000 - 400000), v["soldes"]
    fin = {"exercice": 2027, "finLiquidation": True}
    assert "dans l'exercice 2027" in msg(compta.post(f"{A}/cloture/exercice", {**fin, "finLiquidationLe": "2026-12-31"}, **H))
    assert "au plus tôt le 04/01/2027" in msg(compta.post(f"{A}/cloture/exercice", {**fin, "finLiquidationLe": "2027-01-03"}, **H))
    avant = r13()
    r = compta.post(f"{A}/cloture/exercice", {**fin, "finLiquidationLe": "2027-01-04"}, **H)
    assert r.status_code == 200 and r.json()["finLiquidationLe"] == "2027-01-04", r.content
    # Fin de la liquidation : un seul résultat pour toute la liquidation, au compte 13
    assert entre("2026-11-06", "2027-01-04") == 0 and r13() - avant == (300000 - 100000) + (50000 - 400000)
    assert chef.get("/api/exercices", **H).json()["finLiquidationLe"] == "2027-01-04"
    assert balance_equilibree(compta)


def test_paie(clients, journee):
    """Paie (manuel p. 269 à 278) : données de base (S131), grilles et états (S132), nouvel employé (S133), rubriques, maquette, liste (S134),
    retenues mises en place puis visées par une autre personne (S135). Code du travail, art. 39 à 41 et 112."""
    sans_donnees_demo()
    compta, chef, caisse = clients["compta"], clients["chef"], clients["caisse"]
    R, RS, RR = "/api/referentiels/paie", "/api/referentiels/paie_structure", "/api/referentiels/paie_rubriques"
    def ok(c, url, corps):
        r = c.post(url, corps, **H); assert r.status_code == 200, r.content; return r.json()
    msg = lambda c, url, corps: c.post(url, corps, **H).json()["message"]
    ident_ = lambda r, k, v: next(x["id"] for x in r["lignes"] if x[k] == v)
    a = ok(compta, f"{R}/categories", {"libelle": "A"})
    assert [x["menu"] for x in a["catalogue"]][:3] == ["Allocation", "Bârème d'imposition", "Catégorie Classe et Echelon"] and a["catalogue"][3]["onglet"] == "Classe"
    cat = ident_(a, "libelle", "A")
    cla = ident_(ok(compta, f"{R}/classes", {"libelle": "I"}), "libelle", "I")
    ech = ident_(ok(compta, f"{R}/echelons", {"libelle": "1"}), "libelle", "1")
    assert "existe déjà" in msg(compta, f"{R}/categories", {"libelle": "a"})
    g = ok(compta, f"{R}/grilles_salariales", {"classeId": cla, "categorieId": cat, "echelonId": ech, "salaire": "250000"})
    assert g["lignes"][0]["affichage"]["categorieId"] == "A"
    assert "Max" in msg(compta, f"{R}/baremes", {"min": "100", "max": "10", "taux": "3", "montantTcs": "0"})
    assert "100 %" in msg(compta, f"{R}/allocations", {"nombrePersonne": "1", "taux": "120", "limiteAssurance": "0", "montant": "0"})
    ok(compta, f"{R}/baremes", {"min": "0", "max": "162000", "taux": "3", "montantTcs": "0"})
    fam = ident_(ok(compta, f"{R}/grandes_familles", {"libelle": "Salaire de base"}), "libelle", "Salaire de base")
    gr = ident_(ok(compta, f"{R}/grandes_rubriques", {"code": "G01", "libelle": "Salaire catégoriel", "imposable": "Oui"}), "code", "G01")
    assert "inconnu" in msg(compta, f"{R}/grandes_rubriques", {"code": "G02", "libelle": "X", "imposable": "Peut-être"})
    ok(compta, f"{R}/types_heure_sup", {"code": "HS1", "libelle": "Heures de nuit", "taux": "30", "elementId": gr})
    tg = ident_(ok(compta, f"{R}/types_grille", {"libelle": "Grille fiscale"}), "libelle", "Grille fiscale")
    assert "Compte" in msg(compta, f"{R}/types_retenue", {"libelle": "Avance sur salaire"})
    tr = ident_(ok(compta, f"{R}/types_retenue", {"libelle": "Avance sur salaire", "compte": "42000000"}), "libelle", "Avance sur salaire")
    assert "Grille salariale" in msg(compta, f"{R}/classes/{cla}/suppression", {})
    # S132
    gi = ident_(ok(compta, f"{RS}/grilles", {"libelle": "IPR", "typeGrilleId": tg}), "libelle", "IPR")
    assert "Gestion des grilles" in msg(compta, f"{R}/types_grille/{tg}/suppression", {})
    ok(compta, f"{RS}/etats", {"code": "E1", "titre": "BULLETIN", "description": "BULLETIN DE PAYE"})
    # S134 : rubrique
    rub = ident_(ok(compta, f"{RR}/rubriques", {"familleId": fam, "grandeRubriqueId": gr, "code": "R100", "libelle": "Salaire de base"}), "code", "R100")
    # S133 : nouvel employé
    E = {"matricule": "EMP/001/26", "sexe": "Féminin", "civilite": "Madame", "nom": "MUJINGA", "prenoms": "Rose", "dateNaissance": "1990-04-02",
         "dateEmbauche": "2024-02-01", "situationMatrimoniale": "", "categorieId": cat, "classeId": cla, "echelonId": ech, "salairePredefini": "Régime catégoriel",
         "salaireBase": 250000, "grilles": [gi], "poste": "Caissière", "fonction": "Guichet", "typeContrat": "Contrat à durée déterminée",
         "dateDebutContrat": "2024-02-01", "dateFinContrat": "2026-01-31", "personnes": [{"nom": "MUJINGA", "prenoms": "Paul", "dateNaissance": "2018-05-01",
                                                                                          "conjoint": False, "employe": False, "enfantPropre": True}], "personnesACharge": 1}
    assert "Matricule" in msg(compta, "/api/paie/employes", {})
    assert "art. 41" in msg(compta, "/api/paie/employes", {**E, "dateFinContrat": "2026-03-01"})
    assert "art. 39" in msg(compta, "/api/paie/employes", {**E, "typeContrat": "Contrat à durée indéterminée"})
    e = ok(compta, "/api/paie/employes", E)
    assert (e["matricule"], e["grilles"], len(e["personnes"]), e["agenceId"] is not None) == ("EMP/001/26", [gi], 1, True)
    assert "existe déjà" in msg(compta, "/api/paie/employes", {**E, "matricule": "emp/001/26"})
    ok(compta, f"/api/paie/employes/{e['id']}", {**E, "typeContrat": "Contrat à durée indéterminée", "dateFinContrat": ""})
    l = compta.get("/api/paie/employes", {"sexe": "Féminin"}, **H).json()
    assert [(x["matricule"], x["categorieSalariale"], x["typeContrat"]) for x in l] == [("EMP/001/26", "A - I - 1", "Contrat à durée indéterminée")]
    assert caisse.get("/api/paie/employes", **H).status_code == 403
    ok(compta, f"{RS}/etats", {"code": "E2", "titre": "ETAT IRPP", "signataireId": e["id"]})
    # S134 : maquette
    assert "Session" in msg(compta, "/api/paie/maquette", {"employeId": e["id"], "rubriqueId": rub, "montant": 250000})
    m = ok(compta, "/api/paie/maquette", {"employeId": e["id"], "rubriqueId": rub, "montant": 250000, "active": True, "permanente": True})
    assert [(x["rubrique"], x["permanente"], x["session"]) for x in m] == [("R100 Salaire de base", True, "")]
    assert "Maquette de paie" in msg(compta, f"{RR}/rubriques/{rub}/suppression", {})
    assert ok(compta, f"/api/paie/maquette/{m[0]['id']}/suppression", {}) == []
    # S135 : retenue mise en place par le comptable, visée par le chef
    assert "Durée" in msg(compta, "/api/paie/retenues", {"employeId": e["id"], "typeId": tr, "session": "2026-11", "montant": 300000})
    r = ok(compta, "/api/paie/retenues", {"employeId": e["id"], "typeId": tr, "session": "2026-11", "montant": 300000, "duree": 3})
    assert (r["statut"], r["mensualite"]) == ("saisie", 100000)
    assert "autre personne" in msg(compta, f"/api/paie/retenues/{r['id']}/visa", {})
    assert ok(chef, f"/api/paie/retenues/{r['id']}/visa", {})["statut"] == "visee"
    assert "déjà visée" in msg(chef, f"/api/paie/retenues/{r['id']}/visa", {})
    assert [x["statut"] for x in compta.get("/api/paie/retenues", {"employeId": e["id"]}, **H).json()] == ["visee"]


def test_calcul_paie(clients, journee):
    """Calcul de la paie (registre T251 à T254) : CNSS (décret 18/041), INPP (arrêté du 24/09/2025), ONEM (arrêté 028/2025), IRPP (loi 23/053, art. 69, 71,
    118, 123, 150) ; logement immunisé jusqu'à 30 % ; écriture au visa (PCCI 65, 421, 433, 461), une paie par session, supprimable avant le visa."""
    sans_donnees_demo()
    compta, chef = clients["compta"], clients["chef"]
    R, RR = "/api/referentiels/paie", "/api/referentiels/paie_rubriques"
    def ok(c, url, corps):
        r = c.post(url, corps, **H); assert r.status_code == 200, r.content; return r.json()
    msg = lambda c, url, corps: c.post(url, corps, **H).json()["message"]
    ident_ = lambda r, k, v: next(x["id"] for x in r["lignes"] if x[k] == v)
    fam = ident_(ok(compta, f"{R}/grandes_familles", {"libelle": "Prime et indemnité"}), "libelle", "Prime et indemnité")
    g = {c: ident_(ok(compta, f"{R}/grandes_rubriques", {"code": c, "libelle": l, "imposable": i}), "code", c)
         for c, l, i in (("G01", "Salaire catégoriel", "Oui"), ("G03", "Indemnité de logement", "Non"), ("G04", "Indemnité de transport", "Non"))}
    rub = {c: ident_(ok(compta, f"{RR}/rubriques", {"familleId": fam, "grandeRubriqueId": g[gr], "code": c, "libelle": l}), "code", c)
           for c, gr, l in (("HS", "G01", "Heures supplémentaires"), ("IL", "G03", "Indemnité de logement"), ("IT", "G04", "Indemnité de transport"))}
    tr = ident_(ok(compta, f"{R}/types_retenue", {"libelle": "Avance sur salaire", "compte": "42000000"}), "libelle", "Avance sur salaire")
    E = {"matricule": "EMP/010/26", "sexe": "Masculin", "civilite": "Monsieur", "nom": "KABEYA", "prenoms": "Jean", "dateNaissance": "1985-03-02",
         "dateEmbauche": "2024-01-02", "salaireBase": 2000000, "personnesACharge": 2, "typeContrat": "Contrat à durée indéterminée", "dateDebutContrat": "2024-01-02",
         "fonction": "Comptable"}
    assert "Type d'employé inconnu" in msg(compta, "/api/paie/employes", {**E, "typeEmploye": "Cadre"})
    e = ok(compta, "/api/paie/employes", E)
    for code, montant, session in (("IL", 800000, None), ("IT", 100000, None), ("HS", 150000, "2026-11")):
        ok(compta, "/api/paie/maquette", {"employeId": e["id"], "rubriqueId": rub[code], "montant": montant, "active": True, "permanente": session is None, "session": session or ""})
    r = ok(compta, "/api/paie/retenues", {"employeId": e["id"], "typeId": tr, "session": "2026-10", "montant": 300000, "duree": 3})
    ok(chef, f"/api/paie/retenues/{r['id']}/visa", {})
    lire = lambda s: compta.get("/api/paie/calcul", {"session": s}, **H)
    assert "2026-01" in lire("2025-12").json()["message"] and "mois en cours" in lire("2099-12").json()["message"]
    assert "journée ouverte" in msg(compta, "/api/paie/calcul", {"session": "2026-12"})
    assert "Type d'employé" in lire("2026-11").json()["message"]                     # PCCI 65 : la catégorie de salariés choisit le sous-compte
    ok(compta, f"/api/paie/employes/{e['id']}", {**E, "typeEmploye": "Agent de catégorie"})
    p = lire("2026-11").json()
    b = p["bulletins"][0]
    # rémunération 2 150 000 ; CNSS 5 % = 107 500 ; imposable 2 150 000 + (800 000 - 645 000) - 107 500 = 2 197 500 -> 2 197 000 ;
    # barème mensuel 369 660, réduction 2 charges 4 % = 14 786,40, impôt 354 873,60 -> 354 900 (art. 150) ; retenue 2e mois 100 000
    assert (b["brut"], b["remuneration"], b["cnss"], b["imposable"], b["irpp"], [x["montant"] for x in b["retenues"]], b["net"]) == \
        (3050000, 2150000, 107500, 2197000, 354900, [100000], 2487600)
    assert ([x["montant"] for x in b["employeur"]["cnss"]], b["employeur"]["inpp"], b["employeur"]["onem"], p["tauxInpp"]) == ([107500, 139750, 32250], 75250, 10750, 3.5)
    assert p["enregistree"] is None and p["totaux"]["net"] == 2487600
    o = ok(compta, "/api/paie/calcul", {"session": "2026-11"})
    assert o["enregistree"]["statut"] == "saisie" and "déjà enregistrée" in msg(compta, "/api/paie/calcul", {"session": "2026-11"})
    from noyau.bd import une
    l = une("select lignes, montant, statut, periode from operation_comptable where id = %s", (o["enregistree"]["operationId"],))
    from noyau.services import json_lu
    # francs de la paie, centimes au grand livre (registre S131-5)
    assert sorted((x["compte"], x["sens"], x["montant"] // 100) for x in json_lu(l["lignes"])) == sorted([
        ("6502", "D", 2150000), ("6522", "D", 900000), ("6512", "D", 279500 + 75250 + 10750),
        ("421", "C", 2487600), ("461", "C", 107500 + 279500 + 75250 + 10750), ("433", "C", 354900), ("42000000", "C", 100000)])
    assert (l["montant"], l["statut"], l["periode"]) == (341550000, "saisie", "11/2026")
    # Le salaire de la maquette change : la paie enregistrée ne bouge pas ; supprimée avant le visa, elle se recalcule
    ok(compta, "/api/paie/maquette", {"employeId": e["id"], "rubriqueId": rub["HS"], "montant": 10000, "active": True, "session": "2026-10"})
    assert lire("2026-11").json()["bulletins"][0]["net"] == 2487600
    assert ok(compta, "/api/paie/calcul/2026-11/suppression", {})["enregistree"] is None
    o = ok(compta, "/api/paie/calcul", {"session": "2026-11"})
    viser_valider(clients, o["enregistree"]["operationId"])
    assert "déjà visée" in msg(compta, "/api/paie/calcul/2026-11/suppression", {})
    comptabiliser_journee(clients, journee)                            # l'écriture passe au grand livre comme toute écriture (S111)
    assert (solde_compte("6502"), solde_compte("6512"), solde_compte("6522"), solde_compte("421"), solde_compte("4200")) == (215000000, 36550000, 90000000, -248760000, -10000000)
    assert lire("2026-11").json()["enregistree"]["statut"] == "comptabilisee" and balance_equilibree(compta)


def test_immobilisations(clients, journee):
    """Immobilisations (manuel, chap. 7) : données de base (S136), création de bien (S137), affectation, transferts, libération (S138), amortissement,
    inventaire, sortie (S139), rapports (S140). PCCI, classe 2, comptes 28, 681, 673."""
    sans_donnees_demo()
    compta = clients["compta"]
    R = "/api/referentiels/immobilisations"
    def ok(url, corps):
        r = compta.post(url, corps, **H); assert r.status_code == 200, r.content; return r.json()
    msg = lambda url, corps: compta.post(url, corps, **H).json()["message"]
    ident_ = lambda r, k, v: next(x["id"] for x in r["lignes"] if x[k] == v)
    ty = ident_(ok(f"{R}/types", {"code": "CORP", "libelle": "Immobilisation corporelle"}), "code", "CORP")
    assert "T.V.A" in msg(f"{R}/utilisations", {"code": "ENT", "libelle": "ENTREPRISE", "tvaApplicable": True})
    ut = ident_(ok(f"{R}/utilisations", {"code": "ENT", "libelle": "ENTREPRISE", "tvaApplicable": True, "tva": "16"}), "code", "ENT")
    assert "ans à" in msg(f"{R}/coefficients", {"coefficient": "2", "de": "6", "a": "5"})
    ok(f"{R}/coefficients", {"coefficient": "2", "de": "5", "a": "6"})
    cat = ident_(ok(f"{R}/categories", {"code": "MAB", "libelle": "MATERIEL DE BUREAU"}), "code", "MAB")
    F = {"code": "FAM1", "typeId": ty, "categorieId": cat, "libelle": "Matériel de bureau", "systeme": "Linéaire", "dureeMin": "1", "dureeMax": "10", "periodicite": "Annuelle",
         "compteAcquisition": "22000000", "compteDotation": "68100000", "compteAmortissement": "28100000", "compteChargeVcn": "67300000"}
    assert "Durée Max" in msg(f"{R}/familles", {**F, "dureeMin": "11"})
    assert "classe 2, hors 28" in msg(f"{R}/familles", {**F, "compteAcquisition": "28100000"}) and "un compte 28" in msg(f"{R}/familles", {**F, "compteAmortissement": "22000000"})
    assert "un compte 68" in msg(f"{R}/familles", {**F, "compteDotation": "64000000"})                 # PCCI : classe 2, compte 28, compte 68
    fam = ident_(ok(f"{R}/familles", F), "code", "FAM1")
    loc = ident_(ok(f"{R}/localisations", {"code": "10.DG.01", "libelle": "Bureau Directeur Général"}), "code", "10.DG.01")
    loc2 = ident_(ok(f"{R}/localisations", {"code": "10.DG.02", "libelle": "Salle d'attente"}), "code", "10.DG.02")
    B = {"codification": "MAB-001", "categorieId": cat, "familleId": fam, "libelle": "Ordinateur", "dateAcquisition": "2026-07-01", "dureeVie": 3, "utilisationId": ut,
         "localisationId": loc, "dateMiseService": "2026-07-15", "montantTtc": 1160000, "amortissable": True, "subventionne": False, "autorisationBcc": "BCC/DSIF/2026/044"}
    assert "Codification" in msg("/api/immobilisations/biens", {})
    assert "Acquisition au-delà de 10 %" in msg("/api/immobilisations/biens", {**B, "montantTtc": 2500000, "autorisationBcc": ""})     # Instr. BCC 41, art. 33 : au-delà de 2 001 600 CDF (graine, registre T272)
    assert "entre 1 et 10" in msg("/api/immobilisations/biens", {**B, "dureeVie": 12})
    b = ok("/api/immobilisations/biens", B)
    assert (b["tva"], b["prixAcquisition"], b["statut"], b["numeroPiece"]) == (160000, 1000000, "LIBRE", "")   # aucune pièce sans écriture (registre S137-2)
    assert b["autorisationBcc"] == "BCC/DSIF/2026/044"
    assert "existe déjà" in msg("/api/immobilisations/biens", {**B, "codification": "mab-001"})
    t = compta.get(f"/api/immobilisations/biens/{b['id']}/tableau", **H).json()
    assert [(x["exercice"], x["dotation"]) for x in t] == [(2026, 166667), (2027, 333333), (2028, 333333), (2029, 166667)]
    # S138 : deux employés (S133)
    E = {"sexe": "Féminin", "civilite": "Madame", "prenoms": "X", "dateNaissance": "1990-01-01", "dateEmbauche": "2020-01-01"}
    e1 = ok("/api/paie/employes", {**E, "matricule": "E1", "nom": "MBUYI"})["id"]
    e2 = ok("/api/paie/employes", {**E, "matricule": "E2", "nom": "KASA"})["id"]
    assert "au moins un bien" in msg("/api/immobilisations/affectation", {"employeId": e1, "date": "2026-11-05T09:00", "biens": []})
    assert ok("/api/immobilisations/affectation", {"employeId": e1, "date": "2026-11-05T09:00", "biens": [b["id"]]})[0]["statut"] == "AFFECTE"
    assert "déjà affecté" in msg("/api/immobilisations/affectation", {"employeId": e2, "date": "2026-11-05T09:00", "biens": [b["id"]]})
    x = ok("/api/immobilisations/transfert-bien", {"bienId": b["id"], "employeId": e2, "localisationId": loc2, "date": "2026-11-05T10:00"})
    assert (x["detenteurId"], x["localisationId"]) == (e2, loc2)
    assert ok("/api/immobilisations/transfert-employe", {"ancienId": e2, "nouveauId": e1, "date": "2026-11-05T11:00", "biens": [b["id"]]})[0]["detenteurId"] == e1
    assert "libérer d'abord" in msg("/api/immobilisations/sortie", {"type": "Mise au rebut", "bienId": b["id"], "date": "2026-11-05"})
    assert ok("/api/immobilisations/liberation", {"date": "2026-11-05T12:00", "biens": [b["id"]]})[0]["statut"] == "LIBRE"
    # S139
    avant = solde_compte("2810")
    assert ok("/api/immobilisations/amortissement", {"par": "materiel", "bienId": b["id"], "exercice": 2026})["amortis"] == 1
    assert avant - solde_compte("2810") == 166667 * 100                           # francs du module, centimes au grand livre
    assert "Rien à amortir" in msg("/api/immobilisations/amortissement", {"par": "lot", "exercice": 2026})
    assert "ne se modifie plus" in msg(f"/api/immobilisations/biens/{b['id']}", B)
    assert "État du bien" in msg("/api/immobilisations/inventaire", {"bienId": b["id"], "date": "2026-11-05"})
    ok("/api/immobilisations/inventaire", {"bienId": b["id"], "etat": "Bon", "date": "2026-11-05", "observation": "RAS"})
    from noyau.bd import executer as _ex, valeur as _val
    prix = _val("select prix_acquisition from immo_bien where id = %s", (b["id"],))
    _ex("update immo_bien set prix_acquisition = 900000000000 where id = %s", (b["id"],))            # B28 : au-delà de 10 % des fonds propres de base
    assert "Autorisation BCC" in msg("/api/immobilisations/sortie", {"type": "Cession", "bienId": b["id"], "date": "2026-11-05"})
    _ex("update immo_bien set prix_acquisition = %s where id = %s", (prix, b["id"]))
    s = ok("/api/immobilisations/sortie", {"type": "Mise au rebut", "bienId": b["id"], "date": "2026-11-05", "observation": "Hors service"})
    assert (s["statut"], s["vnc"]) == ("SORTI", 833333)
    assert solde_compte("2810") == avant and solde_compte("673") == 833333 * 100
    assert "déjà sorti" in msg("/api/immobilisations/sortie", {"type": "Cession", "bienId": b["id"], "date": "2026-11-05"})
    # Cession (PCCI, classe 2 ; registre S139-5) : prix au compte qui le reçoit, plus-value au 774, moins-value au 674 ; le compte de la famille (673) n'en est pas un sous-compte
    b2 = ok("/api/immobilisations/biens", {**B, "codification": "MAB-002"})
    b3 = ok("/api/immobilisations/biens", {**B, "codification": "MAB-003"})
    assert "Prix de cession" in msg("/api/immobilisations/sortie", {"type": "Cession", "bienId": b2["id"], "date": "2026-11-05", "autorisationBcc": "BCC/DSIF/2026/051"})
    assert "classe 5" in msg("/api/immobilisations/sortie", {"type": "Cession", "bienId": b2["id"], "date": "2026-11-05", "autorisationBcc": "BCC/DSIF/2026/051", "prixCession": 120000000, "compteContrepartie": "67300000"})
    c570, c774, c674 = solde_compte("570"), solde_compte("774"), solde_compte("674")
    s2 = ok("/api/immobilisations/sortie", {"type": "Cession", "bienId": b2["id"], "date": "2026-11-05", "autorisationBcc": "BCC/DSIF/2026/051", "prixCession": 120000000, "compteContrepartie": "57000000"})   # 1 200 000 CDF saisis, en centimes
    assert (s2["prixCession"], s2["resultatCession"]) == (1200000, 200000)
    assert (solde_compte("570") - c570, c774 - solde_compte("774")) == (120000000, 20000000)
    s3 = ok("/api/immobilisations/sortie", {"type": "Cession", "bienId": b3["id"], "date": "2026-11-05", "autorisationBcc": "BCC/DSIF/2026/051", "prixCession": 0})
    assert s3["resultatCession"] == -1000000 and solde_compte("674") - c674 == 100000000
    # S140
    q = {"rechercher": "periode", "du": "2026-01-01", "au": "2026-12-31"}
    assert [x["codification"] for x in compta.get("/api/immobilisations/rapports/biens", q, **H).json()] == ["MAB-001", "MAB-002", "MAB-003"]
    assert [x["etat"] for x in compta.get("/api/immobilisations/rapports/inventaires", q, **H).json()] == ["Bon"]
    assert len(compta.get("/api/immobilisations/rapports/suivi", {**q, "resultat": "transfert"}, **H).json()) == 2
    sim = compta.get("/api/immobilisations/rapports/simulation", {"systeme": "Dégressif", "coefficient": "2", "dateAcquisition": "2026-01-01", "duree": 5, "montant": 1000000}, **H).json()
    assert [x["dotation"] for x in sim] == [400000, 240000, 144000, 108000, 108000]
    assert clients["caisse"].get("/api/immobilisations/biens", **H).status_code == 403
    assert balance_equilibree(compta)


def test_balance_vers_grand_livre(clients, journee):
    """Registre T31 (demande du porteur, 21/11/2026) : le grand livre d'un compte cliqué dans la balance, et seulement de ce compte (ou de ses sous-comptes)"""
    compta = clients["compta"]
    comptabiliser_journee(clients, journee)
    q = {"du": "2026-01-01", "au": "2026-11-05", "exercice": 2026, "type": "global"}
    tout = compta.get("/api/comptabilite/grand-livre", q, **H).json()["comptes"]
    assert len({c["compte"][:2] for c in tout}) > 1
    seul = compta.get("/api/comptabilite/grand-livre", {**q, "compte": "57"}, **H).json()["comptes"]
    assert seul and all(c["compte"].startswith("57") for c in seul)
    assert "chiffres" in compta.get("/api/comptabilite/grand-livre", {**q, "compte": "5x"}, **H).json()["message"]


def test_normes_prudentielles_calcul():
    """A2, B5, B6 (confrontation du 21/11/2026) : Instr. BCC 002, art. 7 à 43, sur une balance connue (montants en centimes, débit positif)"""
    from noyau.normes import calculer, fonds_propres
    s = {"1030": -50_000_000, "1110": -10_000_000, "1210": 2_000_000, "1622": -30_000_000, "18": -5_000_000, "2410": 20_000_000, "2810": -4_000_000,
         "3210": 60_000_000, "3810": -3_000_000, "3300": -70_000_000, "3400": -20_000_000, "5700": 15_000_000, "5610": 25_000_000, "0010": 4_000_000}
    fp = fonds_propres(s, -1_000_000)
    assert fp["base"] == 50_000_000 + 10_000_000 - 2_000_000 - 1_000_000          # art. 8 : 10, 111, moins 121, perte de l'exercice
    assert fp["complementaires"] == min(30_000_000, 57_000_000 // 2) + 5_000_000   # art. 9 et 11 : subordonnés dans la limite de 50 % de la base
    assert fp["prudentiels"] == 57_000_000 + 33_500_000
    x = {n["code"]: n for n in calculer("coopec", s, -1_000_000, 0, 0, {}, {7: 6_000_000}, 0, 2800.0, False)["normes"]}
    assert x["liquidite"]["numerateur"] == 40_000_000 and x["liquidite"]["denominateur"] == 70_000_000 and x["liquidite"]["respect"] is True   # art. 16 à 18
    pondere = round(20_000_000 - 4_000_000 + 60_000_000 - 3_000_000 + 15_000_000 * 0.2 + 25_000_000 * 0.25) + 4_000_000
    assert x["solvabilite"]["denominateur"] == pondere                            # art. 15 : caisse 20 %, banques 25 %, autres 100 %, hors bilan donné
    assert x["risques"]["numerateur"] == 60_000_000 + 25_000_000 + 4_000_000 and x["risques"]["denominateur"] == 90_000_000   # art. 23 et 24
    assert x["division"]["norme"] == 10 and x["division_depots"]["numerateur"] == 6_000_000   # art. 29 ; loi 002/2002, art. 59, 6°
    assert "capital" not in x
    imf = {n["code"]: n for n in calculer("entreprise_microcredit", s, -1_000_000, 0, 0, {"USD": {"position": 9_000_000, "volume": 1}}, {}, 0, 2800.0, False)["normes"]}
    assert imf["solvabilite"]["applicable"] is False and imf["solvabilite"]["respect"] is None   # art. 12 : sauf entreprises de microcrédit
    assert imf["capital"]["denominateur"] == 250000 * 2800 * 100 and imf["division"]["norme"] == 5   # Instr. BCC 0010, art. 4 ; art. 28
    assert imf["change_USD"]["norme"] == 15 and imf["change_USD"]["respect"] is True   # art. 40 : devise la plus utilisée, 15 %
    assert fonds_propres(s, -1_000_000, 10_000_000)["complementaires"] == 20_000_000 + 5_000_000   # B21 : décote des subordonnés (art. 10)
    co = {n["code"]: n for n in calculer("coopec", s, -1_000_000, 0, 0, {}, {}, 0, 2800.0, False, 0, 25_000_000)["normes"]}["correspondants"]
    assert (co["numerateur"], co["norme"]) == (25_000_000, 10)                                    # B15 : art. 29, al. 2
    # Conformité C1 (V031-5) : art. 15, crédits après déduction des dépôts de garantie sous convention de fusion ; banques non congolaises à 100 % ;
    # provisions des prêts à terme et des comptes NOSTRI (581, 582) à 25 % comme les avoirs qu'elles corrigent (registre T318)
    sol = lambda s_, **k: {n["code"]: n for n in calculer("coopec", s_, -1_000_000, 0, 0, {}, {}, 0, 2800.0, False, **k)["normes"]}["solvabilite"]["denominateur"]
    assert sol(s) == pondere and sol(s, fusion=5_000_000) == pondere - 5_000_000
    assert sol(s, etrangers=8_000_000) == pondere + 6_000_000
    assert sol({**s, "5810": -4_000_000}) == pondere - 1_000_000 and sol({**s, "5820": -4_000_000}) == pondere - 1_000_000
    assert sol({**s, "5800": -4_000_000}) == pondere - 4_000_000                                  # titres à court terme : 100 %
    # Conformité C1 (V031-6, V031-8) : art. 17 et 23, les disponibilités et les avoirs se prennent en soldes débiteurs ; un compte LORI (562) ou un emprunt
    # à terme (533) créditeur est une dette, il ne vient pas en moins (PCCI § 4.3.8 ; registre T319)
    y = {n["code"]: n for n in calculer("coopec", {**s, "5620": -8_000_000, "5330": -12_000_000}, -1_000_000, 0, 0, {}, {}, 0, 2800.0, False)["normes"]}
    assert (y["liquidite"]["numerateur"], y["risques"]["numerateur"]) == (40_000_000, 89_000_000)
    assert {n["code"]: n for n in calculer("coopec", {**s, "5300": 2_000_000}, -1_000_000, 0, 0, {}, {}, 0, 2800.0, False)["normes"]}["risques"]["numerateur"] == 91_000_000
    # Conformité C1 (V035-1, V035-2) : immobilisations retenues au plus 50 % des fonds propres prudentiels, jugé sur les montants ; des fonds propres
    # négatifs ou nuls ne couvrent aucune immobilisation (Instr. BCC 005, art. 3 et 4 ; Instr. BCC 002, art. 35 et 36 ; registre T323)
    for profil in ("coopec", "entreprise_microcredit"):
        im = lambda s_, r: {n["code"]: n for n in calculer(profil, s_, r, 0, 0, {}, {}, 0, 2800.0, False)["normes"]}["immobilisations"]
        neg = im({"2410": 20_000_000, "1030": -5_000_000}, -30_000_000)
        assert neg["denominateur"] < 0 and neg["respect"] is False
        assert (im({"2410": 20_000_000, "1030": -5_000_000}, -5_000_000)["ratio"], im({"2410": 20_000_000, "1030": -5_000_000}, -5_000_000)["respect"]) == (None, False)
        assert im({"1030": -5_000_000}, -5_000_000)["respect"] is True                       # sans immobilisations, rien à couvrir
        assert im({"2410": 20_000_000, "1030": -40_000_000}, 0)["respect"] is True and im({"2410": 20_000_000, "1030": -39_000_000}, 0)["respect"] is False
    # Conformité C3 (V024-7) : société de microfinance, entreprise de microcrédit, la part des apparentés au-delà de 20 % des fonds propres réglementaires
    # se déduit des fonds propres de base (Instr. BCC 51, art. 2 et 13, al. 1 ; registre T334) ; une COOPEC n'est pas visée
    avant = fonds_propres(s, -1_000_000)
    exc = 25_000_000 - avant["prudentiels"] * 20 // 100
    for profil in ("societe_microfinance", "entreprise_microcredit"):
        smf = fonds_propres(s, -1_000_000, 0, profil, 25_000_000)
        assert exc > 0 and (smf["deductionApparentes"], smf["base"], smf["prudentielsAvantDeduction"]) == (exc, avant["base"] - exc, avant["prudentiels"])
        assert smf["complementaires"] == min(30_000_000, (avant["base"] - exc) // 2) + 5_000_000 and smf["prudentiels"] == smf["base"] + smf["retenus"]
    assert fonds_propres(s, -1_000_000, 0, "coopec", 25_000_000) == {**avant, "deductionApparentes": 0, "prudentielsAvantDeduction": avant["prudentiels"]}
    assert fonds_propres(s, -1_000_000, 0, "societe_microfinance", 18_000_000)["deductionApparentes"] == 0    # sous les 20 %
    ap = {n["code"]: n for n in calculer("societe_microfinance", s, -1_000_000, 0, 0, {}, {}, 25_000_000, 2800.0, False)["normes"]}["apparentes"]
    assert (ap["denominateur"], ap["reference"]) == (avant["prudentiels"], "Instr. BCC 002, art. 25 et 27 ; Instr. BCC 51, art. 13")
    assert {n["code"]: n for n in calculer("coopec", s, -1_000_000, 0, 0, {}, {}, 25_000_000, 2800.0, False)["normes"]}["apparentes"]["reference"] == "Instr. BCC 002, art. 25 et 27"
    # Conformité F3 (V044-6) : les risques portés par les bailleurs de fonds, sur les ressources affectées, sortent du 5° et du 6° de l'art. 59, pas de
    # l'Instr. BCC 002, art. 29 (loi 002/2002, art. 60, al. 2)
    af = lambda **k: {n["code"]: n for n in calculer("coopec", s, -1_000_000, 0, 0, {}, {7: 12_000_000}, 0, 2800.0, False, **k)["normes"]}
    sans, avec = af(), af(affectees=10_000_000, encours_hors={7: 2_000_000})
    assert (sans["risques"]["numerateur"], sans["division_depots"]["numerateur"], sans["division_depots"]["respect"]) == (89_000_000, 12_000_000, False)
    assert (avec["risques"]["numerateur"], avec["division_depots"]["numerateur"], avec["division_depots"]["respect"]) == (79_000_000, 2_000_000, True)
    assert (avec["division"]["numerateur"], avec["division"]["respect"]) == (12_000_000, False)          # Instr. BCC 002, art. 29 : sans exclusion
    assert avec["risques"]["reference"] == "Instr. BCC 002, art. 22 à 24 ; loi 002/2002, art. 59, 5°, et art. 60"
    assert af(encours_hors={})["division_depots"]["numerateur"] == 0


def test_normes_participations_2510():
    """Choix du porteur (04/12/2026, q10) : seul le sous-compte 2510, participations dans des établissements de crédit ou institutions financières,
    se retranche des fonds propres de base, des actifs pondérés et des immobilisations retenues ; une autre participation (2511) reste aux immobilisations
    et aux actifs pondérés (Instr. BCC 002, art. 8, B, et 34 ; Instr. BCC 005, art. 2 ; PCCI, compte 25)"""
    from noyau.normes import calculer, fonds_propres
    s = {"1030": -100_000_000, "2410": 10_000_000, "2510": 6_000_000, "2511": 4_000_000, "3300": -50_000_000, "5700": 30_000_000}
    assert fonds_propres(s, 0)["base"] == 100_000_000 - 6_000_000
    x = {n["code"]: n for n in calculer("coopec", s, 0, 0, 0, {}, {}, 0, 2800.0, False)["normes"]}
    assert x["immobilisations"]["numerateur"] == 10_000_000 + 4_000_000
    assert x["solvabilite"]["denominateur"] == 10_000_000 + 4_000_000 + round(30_000_000 * 0.2)
    assert x["participations"]["numerateur"] == 10_000_000                                 # art. 30 : toutes les participations


def test_normes_plafonds_sur_les_montants():
    """Reprise C1 (V035-1, V035-2 ; T394) : les plafonds sur les fonds propres prudentiels se jugent sur les montants, comme les immobilisations (T323) :
    apparentés (Instr. BCC 002, art. 25), plus gros risque (art. 28 et 29), plus gros avoir chez un correspondant (art. 28, al. 4 ; art. 29, al. 2),
    participations (art. 30), positions de change (art. 40). Des fonds propres nuls ou négatifs ne couvrent rien."""
    from noyau.normes import calculer
    codes = ("apparentes", "division", "correspondants", "participations", "change_USD", "change")
    def x(s, r, pos=1_000_000):
        return {n["code"]: n for n in calculer("coopec", s, r, 0, 0, {"USD": {"position": pos, "volume": 1}}, {7: 1_000_000}, 1_000_000, 2800.0, False, 0, 1_000_000)["normes"]}
    base = {"1030": -100_000_000, "2510": 0, "2520": 1_000_000, "2530": 1_000_000}
    ok = x(base, 0)
    assert all(ok[c]["respect"] is True for c in codes), [(c, ok[c]["respect"]) for c in codes]
    neg = x(base, -150_000_000)
    assert neg["division"]["denominateur"] < 0 and all(neg[c]["ratio"] < 0 and neg[c]["respect"] is False for c in codes)
    assert x(base, -150_000_000, -1_000_000)["change_USD"]["respect"] is False                     # position courte, fourchette de -15 % à 15 %
    nul = x(base, -99_000_000)
    assert nul["division"]["denominateur"] == 0 and all(nul[c]["ratio"] is None and nul[c]["respect"] is False for c in codes)
    rien = {n["code"]: n for n in calculer("coopec", {"1030": -5_000_000}, -5_000_000, 0, 0, {"USD": {"position": 0, "volume": 1}}, {}, 0, 2800.0, False)["normes"]}
    assert all(rien[c]["respect"] is True for c in codes)                                           # rien à couvrir
    assert x(base, 0, 16_000_000)["change_USD"]["respect"] is False and x(base, 0, -14_000_000)["change_USD"]["respect"] is True


def test_normes_ressources_affectees(clients, journee):
    """Conformité F3 (V044-6) : un crédit sur une ligne de financement (ressources affectées, registre S89-3) sort des risques du 5° et du plus gros
    risque du 6° de l'art. 59 ; il reste dans le plus gros risque de l'Instr. BCC 002, art. 29 (loi 002/2002, art. 60, al. 2)"""
    from datetime import date as D
    from noyau.bd import executer, valeur
    from noyau.normes import elements
    compta = clients["compta"]
    cid = credit_debloque(clients, journee)
    comptabiliser_journee(clients, journee)
    i, tid = lignes_bd("select institution_id, tiers_id from credit where id = %s", (cid,))[0]
    u = {"institution_id": i}
    encours = ident("""select sum(case l.sens when 'D' then l.montant_cdf else -l.montant_cdf end) from ligne_ecriture l join compte c on c.id = l.compte_id
                       where l.contrat_ref = %s and left(c.numero, 2) in ('30', '31', '32', '39')""", (f"credit:{cid}",))
    sn = lambda: {n["code"]: n for n in compta.get("/api/comptabilite/normes-prudentielles?date=2026-11-05", **H).json()["normes"]}
    avant, n0 = elements(u, D(2026, 11, 5), {}), sn()
    assert encours > 0 and avant["affectees"] == 0 and avant["groupes"][tid] == avant["groupesHors"][tid] == encours
    tc = valeur("insert into budget_type_centre (institution_id, code, libelle) values (%s, 'F3-TC', 'Bailleurs') returning id", (i,))
    ce = valeur("insert into budget_centre (institution_id, code, libelle, type_id) values (%s, 'F3-C', 'Projet', %s) returning id", (i, tc))
    pl = valeur("insert into budget_plan (institution_id, annee, code, libelle) values (%s, 2026, 'F3-P', 'Plan 2026') returning id", (i,))
    lb = valeur("insert into budget_ligne (institution_id, numero, libelle, plan_id, centre_id) values (%s, 'F3-L', 'Fonds affectés', %s, %s) returning id", (i, pl, ce))
    executer("update credit set ligne_budget_id = %s where id = %s", (lb, cid))
    apres, n1 = elements(u, D(2026, 11, 5), {}), sn()
    assert apres["affectees"] == encours and tid not in apres["groupesHors"] and apres["groupes"][tid] == encours
    assert n1["risques"]["numerateur"] == n0["risques"]["numerateur"] - encours and n1["division"]["numerateur"] == n0["division"]["numerateur"]
    assert n1["division_depots"]["numerateur"] == max(apres["groupesHors"].values(), default=0) <= n0["division_depots"]["numerateur"]


def test_plafonds_ressources_affectees(clients, journee):
    """Conformité F3, reprise (V044-6, V050-2 ; registre T395) : à l'engagement par signature (S100) comme à l'approbation (S88), un crédit d'une COOPEC sur
    ressources affectées compte dans le plafond de 10 % des fonds propres prudentiels (Instr. BCC 002, art. 29) ; il ne sort que du 10 % des dépôts des
    membres (loi 002/2002, art. 59, 6°, et art. 60, al. 2)"""
    from noyau.bd import executer, valeur
    from noyau.dossiers import depots_membres
    agent = clients["agent"]
    cid = credit_debloque(clients, journee)
    i, tid = lignes_bd("select institution_id, tiers_id from credit where id = %s", (cid,))[0]
    depots = depots_membres({"institution_id": i})
    assert depots > 0
    executer("update credit set montant = %s where id = %s", (depots, cid))      # le crédit affecté dépasse à lui seul 10 % des dépôts
    tc = valeur("insert into budget_type_centre (institution_id, code, libelle) values (%s, 'F3-TC', 'Bailleurs') returning id", (i,))
    ce = valeur("insert into budget_centre (institution_id, code, libelle, type_id) values (%s, 'F3-C', 'Projet', %s) returning id", (i, tc))
    pl = valeur("insert into budget_plan (institution_id, annee, code, libelle) values (%s, 2026, 'F3-P', 'Plan 2026') returning id", (i,))
    lb = valeur("insert into budget_ligne (institution_id, numero, libelle, plan_id, centre_id) values (%s, 'F3-L', 'Fonds affectés', %s, %s) returning id", (i, pl, ce))
    affecter = lambda oui: executer("update credit set ligne_budget_id = %s where id = %s", (lb if oui else None, cid))
    m = depots // 20
    k = next(x for x in agent.get(f"/api/credit/engagements/beneficiaire/{tid}", **H).json()["comptes"] if x["devise"] == "CDF")
    eng = lambda ref: agent.post("/api/credit/engagements", {"tiersId": tid, "reference": ref, "type": "caution", "description": "Caution", "montant": m, "duree": 6,
                                                            "pourcentage": "0", "forfait": 0, "garantie": 0, "compteEpargneId": k["id"], "compteGarantiId": k["id"],
                                                            "consultationCrLe": "2026-11-04", "consultationCrRef": "CR-F3", "consentementLe": "2026-11-03",
                                                            "consentementRef": f"CS-{ref}"}, **H)
    affecter(True)
    arreter_fonds_propres("2026-10-31", m * 10 + 1)                               # l'engagement seul tiendrait sous 10 % des fonds propres
    r = eng("ES-F3-1")
    assert r.status_code == 422 and r.json()["message"] == ("Plafond par emprunteur dépassé : 10 % des fonds propres prudentiels (Instr. BCC 002, art. 29). "
                                                            "Il faut l'accord préalable ou la dérogation de la BCC, référence à noter."), r.content
    arreter_fonds_propres("2026-10-31", 100000000000)
    affecter(False)
    r = eng("ES-F3-2")
    assert r.status_code == 422 and "10 % des dépôts des membres (loi 002/2002, art. 59, 6°)" in r.json()["message"], r.content
    affecter(True)
    r = eng("ES-F3-3")
    assert r.status_code == 200, r.content                                         # hors du 6° : seul l'engagement compte, sous 10 % des dépôts


def test_normes_correspondants_par_banque(clients):
    """Conformité C1 (V031-5, V031-11, V031-12) : une banque est congolaise par défaut ; les avoirs chez un même correspondant s'additionnent (Instr. BCC 002,
    art. 28, al. 4, et art. 29, al. 2) ; ceux d'une banque non congolaise pèsent 100 % (art. 15) ; registre T318"""
    from datetime import date as D
    from noyau.bd import executer
    from noyau.normes import elements
    chef = clients["chef"]
    connecter(chef, "jpmukendi")
    l = chef.post("/api/banques", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": ""}, **H).json()
    assert l["banques"][0]["congolaise"] is True
    r = chef.post("/api/banques", {"code": "CIT", "libelle": "Citibank Londres", "compteLiaison": "56010000", "adresse": "", "congolaise": False}, **H)
    assert r.status_code == 200, r.content
    b = {x["code"]: x for x in r.json()["banques"]}
    assert (b["RAW"]["congolaise"], b["CIT"]["congolaise"]) == (True, False)
    assert chef.post(f"/api/banques/{b['RAW']['id']}", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": "", "congolaise": False}, **H).json()["banques"][1]["congolaise"] is False
    chef.post(f"/api/banques/{b['RAW']['id']}", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": ""}, **H)
    j = r.json()["journaux"][0]["id"]
    for banque, compte, num in (("RAW", "56010001", "R-1"), ("RAW", "56010002", "R-2"), ("CIT", "56010003", "C-1")):
        x = chef.post("/api/banques/comptes", {"banqueId": b[banque]["id"], "compte": compte, "numeroBancaire": num, "devise": "CDF", "journalId": j, "contactNom": "Mutombo"}, **H)
        assert x.status_code == 200, x.content
    u = {"institution_id": ident("select institution_id from utilisateur where login = 'jpmukendi'")}
    s = {"56010001": 3_000_000, "56010002": 4_000_000, "56010003": 5_000_000, "53000001": 6_500_000, "56010004": -9_000_000}
    e = elements(u, D(2026, 11, 5), s)
    assert (e["correspondant"], e["etrangers"], e["fusion"]) == (7_000_000, 5_000_000, 0)      # Rawbank : 3 000 000 + 4 000 000 ; le compte 530 reste seul
    assert elements(u, D(2026, 11, 5), {**s, "53000001": 7_500_000})["correspondant"] == 7_500_000
    executer("update compte set reseau = true where numero = '56010002'")
    assert elements(u, D(2026, 11, 5), s)["correspondantHorsReseau"] == 6_500_000                # pour la faîtière, sans les comptes « Réseau »
    # Reprise C1 (T393) : un prêt à terme (530) ou sa créance rattachée (538) se rattache à sa banque ; il s'additionne avec ses comptes NOSTRI et pèse 100 %
    # chez une banque non congolaise (Instr. BCC 002, art. 15 et 28, al. 4) ; un emprunt à terme (533) n'est pas un compte de banque
    r = chef.post("/api/banques/comptes", {"banqueId": b["RAW"]["id"], "compte": "53300001", "numeroBancaire": "R-9", "devise": "CDF", "journalId": j, "contactNom": "Mutombo"}, **H)
    assert r.status_code == 422 and "de 530 « Prêts à terme » ou de 538" in r.json()["message"]
    for banque, compte, num in (("RAW", "53000001", "R-3"), ("CIT", "53800001", "C-2")):
        x = chef.post("/api/banques/comptes", {"banqueId": b[banque]["id"], "compte": compte, "numeroBancaire": num, "devise": "CDF", "journalId": j, "contactNom": "Mutombo"}, **H)
        assert x.status_code == 200, x.content
    e = elements(u, D(2026, 11, 5), {**s, "53800001": 1_000_000})
    assert (e["correspondant"], e["correspondantHorsReseau"], e["etrangers"]) == (3_000_000 + 4_000_000 + 6_500_000, 3_000_000 + 6_500_000, 5_000_000 + 1_000_000)


def test_normes_depot_garantie_fusion(clients, journee):
    """Conformité C1 (V031-5) : un dépôt de garantie sous convention de fusion de compte en cas d'impayés se déduit des crédits (Instr. BCC 002, art. 15) :
    ce qui reste engagé à la date, au plus l'encours du crédit ; rien après sa libération totale (registre T318)"""
    from datetime import date as D
    from noyau.bd import executer, valeur
    from noyau.normes import elements
    agent = clients["agent"]
    cid = credit_debloque(clients, journee)
    k = C("0412-000318-02")
    r = agent.post(f"/api/credit/garanties/{cid}/ajout", {"type": "depot_garantie", "compteId": k, "montant": 300000, "fusionCompte": True}, **H)
    assert r.status_code == 200, r.content
    assert [g["fusionCompte"] for g in r.json()["garanties"]] == [True]
    r = agent.post(f"/api/credit/garanties/{cid}/ajout", {"type": "depot_garantie", "compteId": k, "montant": 200000}, **H).json()
    assert [g["fusionCompte"] for g in r["garanties"]] == [True, False]
    gid = r["garanties"][0]["id"]
    u = {"institution_id": ident("select institution_id from credit where id = %s", (cid,))}
    assert elements(u, D(2026, 11, 5), {})["fusion"] == 0                 # le crédit n'est pas encore en comptabilité : rien à déduire
    comptabiliser_journee(clients, journee)
    assert elements(u, D(2026, 11, 5), {})["fusion"] == 300000 and elements(u, D(2026, 11, 4), {})["fusion"] == 0
    encours = ident("""select sum(case l.sens when 'D' then l.montant_cdf else -l.montant_cdf end) from ligne_ecriture l join compte c on c.id = l.compte_id
                       where l.contrat_ref = %s and left(c.numero, 2) in ('30', '31', '32', '39')""", (f"credit:{cid}",))
    executer("update garantie set montant = %s where id = %s", (encours + 1_000_000, gid))
    assert elements(u, D(2026, 11, 5), {})["fusion"] == encours           # au plus l'encours du crédit
    executer("insert into garantie_liberation (garantie_id, montant, date_op, par) values (%s, %s, '2026-11-05', %s)",
             (gid, encours + 1_000_000, valeur("select id from utilisateur where login = 'bkasongo'")))
    assert elements(u, D(2026, 11, 5), {})["fusion"] == 0


def test_normes_capital_social_libere():
    """Conformité C1 (V029-1, V031-1) : une IMF dispose à tout moment d'un capital social libéré au moins égal au capital minimum (Instr. BCC 0010, art. 2 et 4 ;
    Instr. BCC 002, art. 3). Le capital libéré se lit au compte 100 (PCCI 1000) ; les fonds propres de base gardent leur ligne (art. 6)"""
    from noyau.normes import calculer
    mini = 250000 * 2800 * 100
    s = {"1000": -50_000_000, "1110": -mini, "5700": mini + 50_000_000}
    x = {n["code"]: n for n in calculer("entreprise_microcredit", s, 0, 0, 0, {}, {}, 0, 2800.0, False)["normes"]}
    assert (x["capital_libere"]["numerateur"], x["capital_libere"]["denominateur"], x["capital_libere"]["respect"]) == (50_000_000, mini, False)
    assert (x["capital"]["numerateur"], x["capital"]["respect"]) == (mini + 50_000_000, True)
    assert x["capital_libere"]["reference"] == "Instr. BCC 0010, art. 2 et 4 ; Instr. BCC 002, art. 3" and x["capital"]["reference"] == "Instr. BCC 002, art. 6 ; Instr. BCC 0010, art. 4"
    s["1000"] = -mini
    assert {n["code"]: n for n in calculer("entreprise_microcredit", s, 0, 0, 0, {}, {}, 0, 2800.0, False)["normes"]}["capital_libere"]["respect"] is True
    sm = {n["code"]: n for n in calculer("societe_microfinance", s, 0, 0, 0, {}, {}, 0, 2800.0, False)["normes"]}["capital_libere"]
    assert (sm["denominateur"], sm["respect"]) == (700000 * 2800 * 100, False)
    assert "capital_libere" not in {n["code"] for n in calculer("coopec", s, 0, 0, 0, {}, {}, 0, 2800.0, False)["normes"]}   # art. 4 : une COOPEC, des parts sociales


def test_une_seule_signature(clients, journee):
    """B16 (confrontation du 21/11/2026) : le client et la structure qu'il contrôle font une seule signature (Instr. BCC 002, art. 28, al. 3)"""
    from noyau.bd import executer, une
    from noyau.dossiers import groupe_signature
    util = une("select u.id, u.institution_id, u.agence_id from utilisateur u where u.login = 'plumbala'")
    a, b, c = T("0412-000318"), T("0412-000319"), T("0412-000320")
    assert groupe_signature(util, a) == [a]
    executer("insert into lien_tiers (tiers_id, autre_id, role, nature, part) values (%s, %s, 'beneficiaire_effectif', 'Participation de contrôle', 60)", (b, a))
    executer("insert into lien_tiers (tiers_id, autre_id, role, nature, part) values (%s, %s, 'beneficiaire_effectif', 'Participation de contrôle', 40)", (c, a))
    assert groupe_signature(util, a) == sorted([a, b, c]) and groupe_signature(util, c) == sorted([a, b, c])


def test_normes_prudentielles_etat(clients, journee):
    """SN01 : état à la date de la journée, droit du comptable"""
    compta = clients["compta"]
    r = compta.get("/api/comptabilite/normes-prudentielles?date=2026-11-05", **H)
    assert r.status_code == 200, r.content
    codes = [n["code"] for n in r.json()["normes"]]
    assert {"solvabilite", "liquidite", "ressources", "immobilisations", "connexes"} <= set(codes)
    assert "Date de l'arrêté" in compta.get("/api/comptabilite/normes-prudentielles?date=", **H).json()["message"]
    assert clients["caisse"].get("/api/comptabilite/normes-prudentielles?date=2026-11-05", **H).status_code == 403
    # Police d'assurance de la trésorerie déclarée dans la fiche de l'institution (registre SN01-4) : plus de case à cocher à chaque calcul
    chef = clients["chef"]
    assert r.json()["assuranceTresorerie"]["couverte"] is False
    i = chef.get("/api/societe", **H).json()["institution"]
    assert "assureur, numéro de police" in chef.post("/api/societe", {**i, "assurancePolice": "POL-1"}, **H).json()["message"]
    assert chef.post("/api/societe", {**i, "assuranceAssureur": "SONAS", "assurancePolice": "POL-1", "assuranceEcheance": "2026-12-31"}, **H).status_code == 200
    a = compta.get("/api/comptabilite/normes-prudentielles?date=2026-11-05", **H).json()["assuranceTresorerie"]
    assert (a["couverte"], a["police"]) == (True, "POL-1")
    chef.post("/api/societe", {**i, "assuranceAssureur": "SONAS", "assurancePolice": "POL-1", "assuranceEcheance": "2026-10-31"}, **H)
    assert compta.get("/api/comptabilite/normes-prudentielles?date=2026-11-05", **H).json()["assuranceTresorerie"]["couverte"] is False   # échue à l'arrêté


def test_bilan_sans_compensation():
    """B1 (confrontation du 21/11/2026) : PCCI § 4.3.8, un compte de dépôt débiteur chez un client et créditeur chez un autre se range des deux côtés"""
    from noyau.etats_financiers import poste_de, postes_bilan
    s = {"3300": -15_000_000}
    sans = postes_bilan(s, 0, 0, lambda n: True)
    avec = postes_bilan(s, 0, 0, lambda n: True, {"3300": (5_000_000, -20_000_000)})
    ca, ia = poste_de("3300", 5_000_000)
    cp, ip = poste_de("3300", -20_000_000)
    assert sum(p["valeur"] for p in sans["actif"]) == 0
    assert (ca, avec["actif"][ia]["valeur"]) == ("actif", 5_000_000) and (cp, avec["passif"][ip]["valeur"]) == ("passif", 20_000_000)
    assert sum(p["valeur"] for p in avec["passif"]) - sum(p["valeur"] for p in avec["actif"]) == 15_000_000


def test_controle_provisions_cloture(clients, journee):
    """B2 et B3 (confrontation du 21/11/2026) : à la clôture, provision requise contre provision constatée (Instr. BCC 003, art. 12) et pénalité de 1 %
    de l'insuffisance (art. 14) ; irrécupérables à passer en perte au 31 décembre (art. 9 et 10)"""
    from noyau.bd import executer, valeur
    from noyau.fin_periode import controles
    from noyau.provisions import taux
    cid = credit_debloque(clients, journee)
    c = lignes_bd("select tiers_id, montant, institution_id from credit where id = %s", (cid,))[0]
    u = {"institution_id": c[2]}
    uid = valeur("select id from utilisateur limit 1")
    for d, degre, classe in (("2026-11-30", 3, "douteux"), ("2026-12-31", 7, "irrecuperable")):
        b = valeur("insert into balance_agee (institution_id, date_lancement, lance_par) values (%s, %s, %s) returning id", (c[2], d, uid))
        executer("""insert into balance_agee_ligne (balance_id, credit_id, tiers_id, devise, montant, capital_restant, capital_impaye, interet_impaye, jours_retard, degre, classe)
                    values (%s, %s, %s, 'CDF', %s, %s, 0, 0, 45, %s, %s)""", (b, cid, c[0], c[1], 40_000_000, degre, classe))
    x = next(k for k in controles(u, 2026, 11) if k["libelle"].startswith("Provisions au niveau requis"))
    manque = 40_000_000 * taux(3) // 100
    assert x["ok"] is False and f"{manque / 100:,.2f}".replace(",", " ") in x["detail"] and "art. 12 et 14" in x["detail"]
    an = controles(u, 2026, None)
    assert any(k["libelle"] == "Crédits irrécupérables passés en perte" and not k["ok"] for k in an)


def test_controle_provisions_decouverts(clients, journee, monkeypatch):
    """V033-7 : le niveau requis du contrôle de provisionnement comprend les comptes courants douteux, classés ou non : la provision du découvert ne
    masque plus le manque d'un crédit (Instr. BCC 003, art. 7, al. 2, art. 12 et art. 14)"""
    from datetime import date as D
    from noyau import decouverts as dc
    from noyau.bd import executer, une, valeur
    from noyau.fin_periode import controles
    from noyau.provisions import taux
    from noyau.services import compte_du_produit, solde_contrat
    cid = credit_debloque(clients, journee)
    c = lignes_bd("select tiers_id, montant, institution_id from credit where id = %s", (cid,))[0]
    u, uid = {"institution_id": c[2]}, valeur("select id from utilisateur limit 1")
    b = valeur("insert into balance_agee (institution_id, date_lancement, lance_par) values (%s, '2026-12-31', %s) returning id", (c[2], uid))
    executer("""insert into balance_agee_ligne (balance_id, credit_id, tiers_id, devise, montant, capital_restant, capital_impaye, interet_impaye, jours_retard, degre, classe)
                values (%s, %s, %s, 'CDF', %s, %s, 0, 0, 45, 3, 'douteux')""", (b, cid, c[0], c[1], 40_000_000))
    credit = 40_000_000 * taux(3) // 100                                             # le crédit n'est pas provisionné
    manque = lambda: next(k for k in controles(u, 2026, 12) if k["libelle"].startswith("Provisions au niveau requis"))["detail"]
    montant = lambda m: f"Insuffisance : {m / 100:,.2f}".replace(",", " ")
    kid = C("0412-000319-02")
    k = une("select c.*, p.famille, p.compte_lie from compte_depot c join produit_epargne p on p.id = c.produit_id where c.id = %s", (kid,))
    executer("update produit_epargne set categorie_compte = 'Courant', solde_negatif = true where id = %s", (k["produit_id"],))
    util = une("select u.id, u.login, u.nom, u.institution_id, u.agence_id from utilisateur u where u.login = 'plumbala'"); util["roles"] = ["comptable"]
    solde = solde_contrat(f"depot:{kid}", k["devise"], "C")
    dc.ecrire(util, D(2026, 11, 5), "Découvert d'essai", "provision_credit",        # le compte passe débiteur de 3 000 000
              [{"compte": compte_du_produit(k), "contrat": f"depot:{kid}", "sens": "D", "devise": "CDF", "montant": solde + 3_000_000},
               {"compte": "57000000", "contrat": "", "sens": "C", "devise": "CDF", "montant": solde + 3_000_000}])
    cand = dc.candidats(util, D(2026, 12, 31))
    assert [x["solde"] for x in cand] == [3_000_000]
    assert montant(credit + 3_000_000 * cand[0]["taux"] // 100) in manque()            # compte débiteur pas encore classé
    monkeypatch.setattr(dc, "jour", lambda u: D(2026, 12, 20))
    x = clients["agent"].post("/api/credit/provisions/decouverts/classement", **H).json()["creances"][0]   # viré au 39 et provisionné au 380
    assert x["provision"] == 3_000_000 * x["taux"] // 100 and x["taux"] == cand[0]["taux"]
    assert montant(credit) in manque()                                                 # seul le manque du crédit reste


def test_etats_numerotes(clients, journee):
    """B12 (confrontation du 21/11/2026) : les états périodiques sont numérotés et datés (PCCI § 3.4), numéro continu"""
    compta = clients["compta"]
    a = compta.get("/api/comptabilite/normes-prudentielles?date=2026-11-05", **H).json()["edition"]
    b = compta.get("/api/comptabilite/etats-financiers/bilan?exercice=2026&du=2026-01-01&au=2026-11-05", **H).json()
    assert b.get("edition", {}).get("numero") == a["numero"] + 1, b
    assert a["le"][:4] == str(__import__("noyau.fuseau", fromlist=["jour_agence"]).jour_agence().year)


def test_solde_depot_jamais_negatif(clients, journee):
    """Audit du 21/11/2026, constat F11 (registre T210) : un débit au-delà du solde d'un compte de dépôt est refusé par le serveur, et par la base si on
    passe outre ; le compte courant à « Solde négatif = Oui » reste possible (registre S27-4, S74-6 ; PCCI, compte 33)"""
    from datetime import date as D
    from django.db import connection, transaction
    from noyau import decouverts as dc
    from noyau.bd import ErreurMetier, une
    from noyau.services import compte_du_produit, solde_contrat
    kid = C("0412-000319-02")
    k = une("select c.*, p.famille, p.compte_lie from compte_depot c join produit_epargne p on p.id = c.produit_id where c.id = %s", (kid,))
    util = une("select u.id, u.login, u.nom, u.institution_id, u.agence_id from utilisateur u where u.login = 'plumbala'"); util["roles"] = ["comptable"]
    solde = solde_contrat(f"depot:{kid}", k["devise"], "C")
    trop = [{"compte": compte_du_produit(k), "contrat": f"depot:{kid}", "sens": "D", "devise": "CDF", "montant": solde + 1},
            {"compte": "57000000", "contrat": "", "sens": "C", "devise": "CDF", "montant": solde + 1}]
    with pytest.raises(ErreurMetier, match="passerait en solde négatif"):
        dc.ecrire(util, D(2026, 11, 5), "Débit d'essai", "provision_credit", trop)
    dc.ecrire(util, D(2026, 11, 5), "Débit d'essai", "provision_credit", [{**trop[0], "montant": solde}, {**trop[1], "montant": solde}])   # jusqu'à zéro : permis
    eid = ident("select max(ecriture_id) from ligne_ecriture where contrat_ref = %s", (f"depot:{kid}",))
    with pytest.raises(Exception, match="passerait en solde négatif"):
        with transaction.atomic():
            with connection.cursor() as cur:
                cur.execute("set constraints solde_depot immediate")
                cur.execute("""insert into ligne_ecriture (ecriture_id, rang, compte_id, contrat_ref, sens, devise, montant_devise, montant_cdf)
                               select ecriture_id, 90, compte_id, contrat_ref, 'D', devise, 1, 1 from ligne_ecriture
                               where ecriture_id = %s and contrat_ref = %s limit 1""", (eid, f"depot:{kid}"))


def test_comptes_courants_debiteurs(clients, journee, monkeypatch):
    """B4 (confrontation du 21/11/2026) : compte courant débiteur sans versement depuis plus de 30 jours : viré au 39, provisionné au taux de sa tranche,
    puis recouvré (Instr. BCC 003, art. 7, al. 2, et art. 12 ; PCCI, comptes 33, 38, 39)"""
    from datetime import date as D
    from noyau import decouverts as dc
    from noyau.bd import executer, une, valeur
    from noyau.provisions import taux
    from noyau.remboursements import degre_de
    compta = clients["agent"]            # S99 : droit de l'agent de crédit
    kid = C("0412-000319-02")
    k = une("select c.*, p.famille, p.compte_lie from compte_depot c join produit_epargne p on p.id = c.produit_id where c.id = %s", (kid,))
    executer("update produit_epargne set categorie_compte = 'Courant', solde_negatif = true where id = %s", (k["produit_id"],))   # S27-4 : seul un compte courant devient débiteur
    util = une("select u.id, u.login, u.nom, u.institution_id, u.agence_id from utilisateur u where u.login = 'plumbala'")
    util["roles"] = ["comptable"]
    from noyau.services import compte_du_produit, solde_contrat
    solde = solde_contrat(f"depot:{kid}", k["devise"], "C")
    dc.ecrire(util, D(2026, 11, 5), "Découvert d'essai", "provision_credit",        # le compte passe débiteur de 3 000 000
              [{"compte": compte_du_produit(k), "contrat": f"depot:{kid}", "sens": "D", "devise": "CDF", "montant": solde + 3_000_000},
               {"compte": "57000000", "contrat": "", "sens": "C", "devise": "CDF", "montant": solde + 3_000_000}])
    assert dc.candidats(util, D(2026, 11, 20)) == []                                # moins de 30 jours
    monkeypatch.setattr(dc, "jour", lambda u: D(2026, 12, 20))                      # 45 jours après : tranche de 31 à 60 jours
    r = compta.get("/api/credit/provisions/decouverts", **H).json(); assert "candidats" in r, r
    assert [(x["numero"], x["solde"]) for x in r["candidats"]] == [("0412-000319-02", 3_000_000)]
    jours = r["candidats"][0]["joursRetard"]
    assert 31 <= jours <= 60
    r = compta.post("/api/credit/provisions/decouverts/classement", **H).json()
    g = degre_de(jours)[0]
    x = r["creances"][0]
    assert r["candidats"] == [] and (x["restant"], x["provision"], x["taux"]) == (3_000_000, 3_000_000 * taux(g) // 100, taux(g))
    assert solde_contrat(f"depot:{kid}", "CDF", "C") == 0 and solde_contrat(f"decouvert:{x['id']}", "CDF", "D") == 3_000_000
    route = f"/api/credit/provisions/decouverts/{x['id']}/recouvrement"
    assert "solde du compte" in compta.post(route, {"montant": 1_000_000}, **H).json()["message"]
    dc.ecrire(util, D(2026, 11, 5), "Versement d'essai", "provision_credit",
              [{"compte": "57000000", "contrat": "", "sens": "D", "devise": "CDF", "montant": 1_000_000},
               {"compte": compte_du_produit(k), "contrat": f"depot:{kid}", "sens": "C", "devise": "CDF", "montant": 1_000_000}])
    r = compta.post(route, {"montant": 1_000_000}, **H).json()
    y = r["creances"][0]
    assert (y["restant"], y["provision"]) == (2_000_000, 2_000_000 * taux(g) // 100)
    assert clients["caisse"].get("/api/credit/provisions/decouverts", **H).status_code == 403


def test_pertes_sur_prets(clients, journee):
    """PCCI 14.4.2, point 5 : état des pertes sur prêts et avances : dotation de la période (6902), provision à la clôture (38), prêts dont les
    intérêts ne sont pas comptabilisés (39)"""
    from noyau.bd import executer
    agent, compta = clients["agent"], clients["compta"]
    cid = credit_debloque(clients, journee, {**PRODUIT, "epargneValeur": 0})
    cap = lignes_bd("select montant from credit where id = %s", (cid,))[0][0]
    executer("update echeance set date_due = (date_due - 40 * interval '1 day')::date where credit_id = %s", (cid,))      # 10 jours de retard : 5 %
    agent.post("/api/credit/balance-agee", {"date": "2026-11-05"}, **H)
    assert agent.post("/api/credit/provisions/provisionner", {"date": "2026-11-05", "credits": [cid]}, **H).status_code == 200
    comptabiliser_journee(clients, journee)
    r = compta.get("/api/comptabilite/etats-financiers/annexe", {"exercice": 2026, "du": "2026-01-01", "au": "2026-11-05", "annexe": "pertes-prets"}, **H).json()
    assert (r["forme"], [c["titre"] for c in r["colonnes"]], r["totaux"]) == ("tableau", ["Exercice", "Exercice précédent"], [])
    assert [x["valeurs"] for x in r["lignes"]] == [[cap * 5 // 100, 0], [0, 0], [0, 0], [0, 0], [cap * 5 // 100, 0], [cap, 0]]
    assert r["lignes"][0]["libelle"].startswith("Montant comptabilisé en provision") and "compte 39" in r["lignes"][5]["libelle"]


def test_risques_financiers_generaux(clients, journee):
    """PCCI 14.4.2, point 6 : les montants réservés au titre des risques financiers généraux (compte 180) indiqués à part dans l'annexe (registre T341)"""
    from datetime import date as D
    from noyau import decouverts as dc
    from noyau.bd import une
    compta = clients["compta"]
    util = une("select u.id, u.login, u.nom, u.institution_id, u.agence_id from utilisateur u where u.login = 'plumbala'")
    util["roles"] = ["comptable"]
    dc.ecrire(util, D(2026, 11, 5), "Provision pour risques financiers généraux", "provision_credit",
              [{"compte": "6900", "sens": "D", "devise": "CDF", "montant": 750000}, {"compte": "180", "sens": "C", "devise": "CDF", "montant": 750000}])
    etat = lambda: compta.get("/api/comptabilite/etats-financiers/annexe", {"exercice": 2026, "du": "2026-01-01", "au": "2026-11-05", "annexe": "risques-generaux"}, **H).json()
    assert [x["valeurs"] for x in etat()["lignes"]] == [[0, 0]]                    # rien de définitif avant la comptabilisation (T13)
    comptabiliser_journee(clients, journee)
    r = etat()
    assert (r["forme"], r["titre"], [c["titre"] for c in r["colonnes"]]) == ("tableau", "RISQUES FINANCIERS GENERAUX (PCCI 14.4.2, point 6)", ["Exercice", "Exercice précédent"])
    assert [(x["libelle"].endswith("(compte 180)"), x["valeurs"]) for x in r["lignes"]] == [(True, [750000, 0])]


def test_parties_liees(clients, journee):
    """PCCI 14.4.2, point 8 : transactions avec les parties liées dans l'annexe ; montant des membres apparentés, total de l'institution et pourcentage
    (registre T342)"""
    from datetime import date as D
    from noyau import decouverts as dc
    from noyau.bd import executer, une
    from noyau.deblocage import compte_positionnement
    from noyau.services import compte_du_produit
    compta = clients["compta"]
    cid = credit_debloque(clients, journee)
    c = une("select * from credit where id = %s", (cid,))
    k = compte_positionnement(c)
    util = une("select u.id, u.login, u.nom, u.institution_id, u.agence_id from utilisateur u where u.login = 'plumbala'")
    util["roles"] = ["comptable"]
    dc.ecrire(util, D(2026, 11, 5), "Intérêts perçus et dépôt", "ecriture_manuelle",
              [{"compte": "570", "sens": "D", "devise": "CDF", "montant": 650000},
               {"compte": "7110", "contrat": f"credit:{cid}", "sens": "C", "devise": "CDF", "montant": 250000},
               {"compte": compte_du_produit(k), "contrat": f"depot:{k['id']}", "sens": "C", "devise": "CDF", "montant": 400000}])
    comptabiliser_journee(clients, journee)
    etat = lambda: compta.get("/api/comptabilite/etats-financiers/annexe", {"exercice": 2026, "du": "2026-01-01", "au": "2026-11-05", "annexe": "parties-liees"}, **H).json()
    avant = etat()                                                                            # aucun apparenté : rien aux parties liées
    assert (avant["forme"], avant["titre"], [(x["titre"], x["type"]) for x in avant["colonnes"]], len(avant["lignes"])) == (
        "tableau", "TRANSACTIONS AVEC DES PARTIES LIEES (PCCI 14.4.2, point 8)", [("Parties liées", "montant"), ("Total de l'institution", "montant"), ("Pourcentage", "taux")], 6)
    assert all(x["valeurs"][0] == 0 and x["valeurs"][2] == 0 for x in avant["lignes"]) and avant["lignes"][0]["valeurs"][1] == c["montant"]
    executer("update tiers set apparente = 'administrateur' where id = %s", (c["tiers_id"],))
    r = etat()
    prets, depots, produits, pertes, provision, engagements = [x["valeurs"] for x in r["lignes"]]
    assert (prets, depots[0] >= 400000, produits[0], [pertes[0], provision[0], engagements[0]]) == ([c["montant"], c["montant"], 100], True, 250000, [0, 0, 0])
    assert all(a <= b and p == ((a * 20000 + b) // (2 * b) / 100 if b > 0 else 0) for a, b, p in (x["valeurs"] for x in r["lignes"]))


def test_agents_economiques(clients, journee):
    """PCCI § 10.2 : crédits, dépôts et engagements par signature ventilés par catégorie d'agents économiques du client, en CDF au cours de la date
    (registre T346)"""
    from datetime import date as D
    from noyau.bd import executer, une
    from noyau.services import cours
    compta, agent = clients["compta"], clients["agent"]
    cid = credit_debloque(clients, journee)
    c = une("select * from credit where id = %s", (cid,))
    arreter_fonds_propres("2026-10-31", 100000000000)
    mw = T("0412-000319")
    ce = next(x for x in agent.get(f"/api/credit/engagements/beneficiaire/{mw}", **H).json()["comptes"] if x["devise"] == "USD")
    r = agent.post("/api/credit/engagements", {"tiersId": mw, "reference": "ES-AE", "type": "aval", "description": "Aval", "montant": 100000, "duree": 6,
                                               "compteEpargneId": ce["id"], "compteGarantiId": ce["id"], "consultationCrLe": "2026-11-04", "consultationCrRef": "CR-AE",
                                               "consentementLe": "2026-11-03", "consentementRef": "CS-AE"}, **H)
    assert r.status_code == 200, r.content
    executer("update tiers set agent_economique = 'Administration centrale' where id = %s", (mw,))
    executer("update tiers set agent_economique = 'Entreprises privées' where numero = '0412-000320'")
    etat = lambda: compta.get("/api/comptabilite/etats-financiers/annexe", {"exercice": 2026, "du": "2026-01-01", "au": "2026-11-05", "annexe": "agents-economiques"}, **H).json()
    a = etat()
    usd = cours("USD", D(2026, 11, 5))
    assert (a["forme"], a["titre"], [(x["titre"], x["type"]) for x in a["colonnes"]], [x["libelle"] for x in a["lignes"]]) == (
        "tableau", "VENTILATION PAR AGENTS ECONOMIQUES (PCCI § 10.2)", [("Crédits", "montant"), ("Dépôts", "montant"), ("Engagements par signature", "montant")],
        ["Banques commerciales et autres intermédiaires financiers", "Organes faîtiers et autres institutions de microfinance", "Autres COOPEC et IMF",
         "Institutions financières non bancaires", "Administration centrale", "Administrations provinciales ou locales", "Entreprises publiques", "Entreprises privées",
         "Institutions sans but lucratif", "Ménages"])
    v = {x["libelle"]: x["valeurs"] for x in a["lignes"] if any(x["valeurs"])}
    assert v == {"Administration centrale": [0, 125000000 + round(52000 * usd), round(100000 * usd)], "Entreprises privées": [0, 8500000, 0],
                 "Ménages": [c["montant"], 341250000 + round(1428600 * usd), 0]}, v
    assert a["totaux"] == [sum(x["valeurs"][k] for x in a["lignes"]) for k in (0, 1, 2)]
    executer("update tiers set agent_economique = null where numero = '0412-000320'")         # catégorie non renseignée : ligne « Non renseigné »
    assert etat()["lignes"][-1] == {"libelle": "Non renseigné", "valeurs": [0, 8500000, 0]}


def test_etats_par_duree(clients, journee):
    """B27 : emplois, ressources et hors bilan à échéance contractuelle, par durée initiale et par durée résiduelle (PCCI § 10.6 et 10.7)"""
    from noyau.bd import executer
    compta = clients["compta"]
    cid = credit_debloque(clients, journee)                                                       # crédit sur 12 mois
    montant = lignes_bd("select montant from credit where id = %s", (cid,))[0][0]
    etat = lambda code: compta.get("/api/comptabilite/etats-financiers/annexe", {"exercice": 2026, "du": "2026-01-01", "au": "2026-11-05", "annexe": code}, **H).json()
    ini = etat("durees-initiales")
    assert [c["titre"] for c in ini["colonnes"]] == ["1 mois au plus", "Plus de 1 mois à 3 mois", "Plus de 3 mois à 6 mois", "Plus de 6 mois", "Total"]
    assert (ini["forme"], ini["totaux"], ini["lignes"][0]["libelle"]) == ("tableau", [], "Emplois : crédits à la clientèle ou aux membres")
    assert ini["lignes"][0]["valeurs"] == [0, 0, 0, montant, montant] and all(x["valeurs"] == [0] * 5 for x in ini["lignes"][1:])
    assert etat("durees-residuelles")["lignes"][0]["valeurs"] == [0, 0, 0, montant, montant]
    executer("update echeance set date_due = '2027-01-05' where credit_id = %s and date_due > '2027-01-05'", (cid,))   # dernière échéance à deux mois
    assert etat("durees-residuelles")["lignes"][0]["valeurs"] == [0, montant, 0, 0, montant]
    executer("update echeance set date_due = '2026-11-01' where credit_id = %s", (cid,))            # échéance dépassée : première tranche
    assert etat("durees-residuelles")["lignes"][0]["valeurs"] == [montant, 0, 0, 0, montant]
    assert etat("durees-initiales")["lignes"][0]["valeurs"] == [0, 0, 0, montant, montant]


def test_rapport_activites(clients, journee):
    """B13 : rapport d'activités annuel au modèle de l'annexe de l'Instr. BCC 009 (art. 3) : sections dans l'ordre du modèle, bilan résumé équilibré,
    compte de résultat, ratios et indicateurs ; les rubriques à rédiger sortent vides"""
    compta = clients["compta"]
    credit_debloque(clients, journee)
    comptabiliser_journee(clients, journee)
    q = {"exercice": 2026, "du": "2026-01-01", "au": "2026-11-05"}
    r = compta.get("/api/comptabilite/etats-financiers/annexe", {**q, "annexe": "rapport-activites"}, **H).json()
    assert "message" not in r, r
    assert r["forme"] == "rapport" and [x["titre"] for x in r["sections"]] == [
        "1. ENVIRONNEMENT ECONOMIQUE", "2. PRESENTATION DE L'INSTITUTION", "", "AUTRES INFORMATIONS (à spécifier)", "BILAN",
        "5. COMPTE DE GESTION OU COMPTE DE RESULTAT", "RATIOS PRUDENTIELS", "INDICATEURS DE PERFORMANCE", "8. CONCLUSION ET PERSPECTIVES D'AVENIR"]
    assert len(r["sections"][1]["rubriques"]) == 7 and "colonnes" not in r["sections"][0] and "colonnes" not in r["sections"][-1]
    ident = {x["libelle"]: x["valeurs"] for x in r["sections"][2]["lignes"]}
    assert ident["Dénomination de la COOPEC/ IMF"][0] == "COOPEC Tujenge" and ident["- Agences"][0] >= 1 and ident["Date du début des activités"] == [None, None]
    assert all(x["valeurs"] == [None, None] for x in r["sections"][3]["lignes"]) and len(r["sections"][3]["lignes"]) == 5
    b = {x["libelle"]: x["valeurs"] for x in r["sections"][4]["lignes"]}
    bilan = compta.get("/api/comptabilite/etats-financiers/bilan", q, **H).json()
    assert b["TOTAL ACTIF"][0] == b["TOTAL PASSIF"][0] == sum(x["n"] for x in bilan["actif"]) and b["TOTAL ACTIF"][1] == 100
    assert b["- Crédits à court terme"][0] + b["- Crédits à moyen terme"][0] > 0 and b["Immobilisations"][0] >= 0
    res = compta.get("/api/comptabilite/etats-financiers/resultat", {**q, "sansVidage": "true"}, **H).json()
    net = next(x["n"] for x in res["lignes"] if x["libelle"] == "Résultat net de l'exercice")
    cr = {x["libelle"]: x["valeurs"] for x in r["sections"][5]["lignes"]}
    assert cr["RESULTAT NET DE L'EXERCICE"][0] == net and cr["RESULTAT AVANT IMPOT"][0] >= net and b["- Résultat net"][0] == net
    ratios = {x["libelle"]: x["valeurs"] for x in r["sections"][6]["lignes"]}
    assert ratios["Capitalisation"] == ["", None, None] and ratios["Solvabilité"][0] == "≥ 10 %" and ratios["Fonds Propres Prudentiels"][1] is not None
    assert r["sections"][7]["lignes"][3]["valeurs"][0] == "Portefeuille à Risque (PAR)" and r["sections"][7]["lignes"][0]["libelle"] == "I. INDICATEUR DE RENTABILITE"
    assert clients["caisse"].get("/api/comptabilite/etats-financiers/annexe", {**q, "annexe": "rapport-activites"}, **H).status_code == 403


def test_pilier3(clients, journee):
    """Conformité C3 (V027-4, V027-5, V027-6) : Rapport Pilier III, tableaux VI à VIII de l'annexe de l'Instr. BCC 55 (art. 11), arrêté au 30 juin ou au
    31 décembre (art. 15 et 21), sur toute l'institution (art. 3, al. 2), en millions de CDF ; colonnes N-1 à N-3 aux fins de trimestre ; registre T337"""
    import math
    from datetime import date
    from noyau.bd import executer
    from noyau.pilier3 import fins
    agent, compta = clients["agent"], clients["compta"]
    cdf = lambda n: int(ident("select coalesce(sum(case when l.sens = 'D' then l.montant_cdf else -l.montant_cdf end), 0) from ligne_ecriture l join compte c on c.id = l.compte_id where c.numero like %s", (n + '%',)))
    M = lambda v: math.floor(int(v) / 1_000_000 + 0.5) / 100                                          # centimes en millions de CDF, au centième
    pe = credit_debloque(clients, journee, {**PRODUIT, "epargneValeur": 0})                    # irrécupérable au 31 décembre : passé en perte
    pr = credit_debloque(clients, journee, {**PRODUIT, "numero": "L009", "epargneValeur": 0})  # prorogé, en retard sur l'échéancier initial
    executer("update institution set profil = 'societe_microfinance'")
    assert agent.post(f"/api/credit/litigieux/{pr}/prorogation", {"mois": 2, "motif": "Marché incendié", "demandeLe": "2026-11-04"}, **H).status_code == 200
    executer("update journee_comptable set date_comptable = '2026-12-31' where id = %s", (journee[0]["id"],))
    executer("update echeance set date_due = (date_due - interval '400 days')::date where credit_id = %s", (pe,))
    agent.post("/api/credit/balance-agee", {"date": "2026-12-31"}, **H)
    assert agent.post("/api/credit/provisions/provisionner", {"date": "2026-12-31", "credits": [pr]}, **H).status_code == 200
    assert agent.post("/api/credit/provisions/radiation", {"date": "2026-12-31", "credits": [pe]}, **H).status_code == 200
    q = {"exercice": 2026, "du": "2026-01-01", "au": "2026-12-31", "annexe": "pilier-3"}
    lire = lambda c, **x: c.get("/api/comptabilite/etats-financiers/annexe", {**q, **x}, **H).json()
    lind = lambda: {x["v"][1]: x["v"] for x in agent.get("/api/credit/rapports/indicateurs", {"du": "2026-01-01", "au": "2026-12-31"}, **H).json()["lignes"]}
    # Reprise C3 : déblocages, radiation et provision du 31/12 dans une journée encore ouverte : la colonne n'en tient compte nulle part, ni aux soldes,
    # ni au portefeuille, ni aux pertes (une seule règle, écritures définitives ; Instr. BCC 55, art. 8, al. 2 ; T336)
    io, vo = lind(), {x["libelle"]: x["valeurs"] for x in lire(compta)["sections"][1]["lignes"]}
    assert (io["Ratio d'abandon des créances"][2], io["Taux d'encours de crédit"][2], io["Portefeuille à Risque"][3]) == (0, 0, 0)
    assert (vo["Total crédits sortis du bilan"][0], vo["Volume des crédits prorogés"][0], vo["Total crédits bruts (11)"][0]) == (0, 0, 0)
    executer("update journee_comptable set statut = 'fermee' where id = %s", (journee[0]["id"],))   # écritures définitives seulement
    io = lind()
    assert io["Ratio d'abandon des créances"][2] > 0 and io["Taux d'encours de crédit"][2] > 0 and io["Portefeuille à Risque"][3] > 0
    assert lire(compta, au="2026-11-05")["message"] == (
        "Rapport Pilier III : arrêté au 30 juin (premier semestre) ou au 31 décembre (fin d'exercice) (Instr. BCC 55, art. 15 et 21).")
    r = lire(compta)
    assert "message" not in r, r
    # Unité propre à chaque tableau, recopiée de l'annexe (VI : montants ; VII et VIII : « Sauf indication contraire », ils portent des ratios)
    assert r["forme"] == "rapport" and "unite" not in r
    assert [x.get("unite") for x in r["sections"]] == ["Montant en millions de Francs Congolais", "Sauf indication contraire, montant en millions de Francs Congolais",
                                                       "Sauf indication contraire, montant en millions de Francs Congolais", None]
    assert [x["titre"][:13] for x in r["sections"]] == ["TABLEAU VI : ", "TABLEAU VII :", "TABLEAU VIII ", ""]
    assert [x["entete"] for x in r["sections"]] == ["LIBELLE", "LIBELLE", "Ratios prudentiels", "Indicateurs de performance"]
    vi, vii, ratios, ind = ({x["libelle"]: x["valeurs"] for x in s["lignes"]} for s in r["sections"])
    # Tableau VI : fonds propres de base, complémentaires retenus (Instr. BCC 002, art. 11), réglementaires ; colonne des notes vide
    n = compta.get("/api/comptabilite/normes-prudentielles?date=2026-12-31", **H).json()
    fp = n["fondsPropres"]
    assert vi["Fonds Propres de base (1)"][:2] == [None, M(fp["base"])] and vi["Fonds Propres complémentaires (2)"][1] == M(fp["retenus"])
    assert vi["Fonds propres réglementaires (3) = (1)+(2)"][1] == M(fp["prudentiels"]) and fp["prudentiels"] == fp["base"] + fp["retenus"]
    assert abs(vi["Fonds Propres de base (1)"][1] + vi["Fonds Propres complémentaires (2)"][1] - vi["Fonds propres réglementaires (3) = (1)+(2)"][1]) < 0.011
    # Tableau VII : crédits litigieux par tranche (PCCI 3900 à 3904), provisions (3800 à 3804), encours brut et net, crédits prorogés, sortis du bilan (0612)
    tranches = [cdf(k) for k in ("3900", "3901", "3902", "3903", "3904")]
    assert sum(tranches) > 0 and tranches[4] == 0                                                 # le crédit passé en perte n'est plus au bilan
    for k, l in enumerate(("( ≤ à 30 jours de retard) (1)", "( de 31 à 60 jours de retard) (2)", "( de 61 à 90 jours de retard) (3)",
                           "( de 91 à 180 jours de retard) (4)", "( de plus de 180 jours de retard) (5)")):
        assert vii[f"crédits litigieux {l}"][0] == M(tranches[k])
    # Encours brut : le principal, sans les intérêts courus des créances rattachées ; net : sans les provisions sur créances rattachées (PCCI, terminologie)
    bruts = sum(cdf(k) for k in ("30", "31", "32", "39")) - sum(cdf(k) for k in ("308", "318", "328", "398"))
    assert vii["provisions pour crédits litigieux (5)"][0] == M(-cdf("380")) > 0
    assert vii["Crédits litigieux bruts (7) = (1)+(2)+(3)+(4)+(5)"][0] == M(sum(tranches))
    assert (vii["Total crédits bruts (11)"][0], vii["Total crédits nets (10)"][0]) == (M(bruts), M(bruts + cdf("38") - cdf("388")))
    assert vii["Fonds propres de base (12)"][0] == vi["Fonds Propres de base (1)"][1]
    assert vii["Part des crédits litigieux bruts/Total crédits bruts (13)=(7)/(11) en %"][0] == round(sum(tranches) * 10000 / bruts) / 100
    cap = ident("select montant from credit where id = %s", (pr,))
    assert vii["Volume des crédits prorogés"][0] == M(cap) and vii["Total crédits sortis du bilan"][0] == M(cdf("0612")) > 0
    # Choix du porteur (04/12/2026, q16) : (8) = (7) moins les provisions, au sens du PCCI ; (9), (14) et (15) en découlent ; q17 : seconde colonne
    # « VALEUR DE LA PERIODE CONCERNEE » vide
    prov, nets = -cdf("380"), bruts + cdf("38") - cdf("388")
    assert vii["Crédits litigieux nets (8) = (1)+(2)+(3)+(4)+(5)"][0] == M(sum(tranches) - prov)
    assert vii["Taux de provisionnement des crédits litigieux (9)=(6)/(7) en %"][0] == round(prov * 10000 / sum(tranches)) / 100
    assert vii["Part des crédits litigieux nets/Total crédits nets (14)=(8)/(10) en %"][0] == round((sum(tranches) - prov) * 10000 / nets) / 100
    assert vii["Part des crédits litigieux nets/Fonds propres de base (15)=(8)/(12) en %"][0] == round((sum(tranches) - prov) * 10000 / fp["base"]) / 100
    assert all(v[1] is None for v in vii.values())
    # Tableau VIII : ratios prudentiels des normes (Instr. BCC 002) ; indicateurs de performance (Instr. BCC 004) sous les libellés de l'annexe
    code = {x["code"]: x["ratio"] for x in n["normes"]}
    assert ratios["Ratio de Solvabilité"][0] == code["solvabilite"] and ratios["Ratio de Solvabilité"][4] == "≥10%"
    assert (ratios["Couverture des imobilisations"][0], ratios["Couverture des imobilisations"][4]) == (code["immobilisations"], "≤50 %")
    i = {x["v"][1]: x["v"][4] for x in agent.get("/api/credit/rapports/indicateurs", {"du": "2026-01-01", "au": "2026-12-31"}, **H).json()["lignes"]}
    assert ind["Rendement sur actif"][0] == i["Rendement sur actif"] and ind["Ratio d'abondon des créances"][0] == i["Ratio d'abandon des créances"] > 0
    assert ind["Taux des immoblisations"][0] == i["Taux des immobilisations"] and ind["Taux d'encaisses oisives"][4] == "< 20 %"
    # Choix du porteur (04/12/2026) : q15, PAR30 = lignes (2) à (5) du tableau VII sur les crédits bruts (11) ; q13 et q14, sans formule, vides avec leur norme
    assert ind["PAR30"][0] == round(sum(tranches[1:]) * 10000 / bruts) / 100 and ind["PAR30"][4] == "< 5 %"
    assert all(ind[l][:4] == [None] * 4 for l in ("Taux de capitalisation", "Coefficient d'exploitation"))
    assert (ind["Taux de capitalisation"][4], ind["Coefficient d'exploitation"][4]) == ("> 15 %", "<60 %")
    # Colonnes N-1 à N-3 : fins des trois trimestres précédents
    assert fins(date(2026, 12, 31))[1:] == [date(2026, 9, 30), date(2026, 6, 30), date(2026, 3, 31)]
    assert fins(date(2026, 6, 30))[1:] == [date(2026, 3, 31), date(2025, 12, 31), date(2025, 9, 30)]
    for k, d in enumerate(("2026-09-30", "2026-06-30", "2026-03-31"), start=2):
        x = compta.get(f"/api/comptabilite/normes-prudentielles?date={d}", **H).json()
        assert vi["Fonds propres réglementaires (3) = (1)+(2)"][k] == (None if "message" in x else M(x["fondsPropres"]["prudentiels"]))
        assert vii["crédits litigieux ( ≤ à 30 jours de retard) (1)"][k] == 0 and vii["Volume des crédits prorogés"][k] == 0   # pas encore en retard
    # Un intérêt couru passé en créance rattachée (328) ne change ni le total brut (11), ni le net (10), ni la part (13)
    from noyau.bd import une
    from noyau.fin_periode import ecrire
    util = une("select u.id, u.login, u.nom, u.institution_id, u.agence_id from utilisateur u where u.login = 'plumbala'")
    avant = cdf("328")
    ecrire(util, journee[0]["id"], date(2026, 12, 31), "Intérêt couru d'essai", "normale", "reevaluation",
           [{"compte": "328", "contrat": f"credit:{pr}", "sens": "D", "devise": "CDF", "montant": 50_000_000, "cdf": 50_000_000},
            {"compte": "723", "sens": "C", "devise": "CDF", "montant": 50_000_000, "cdf": 50_000_000}])
    assert cdf("328") == avant + 50_000_000
    v2 = {x["libelle"]: x["valeurs"] for x in lire(compta)["sections"][1]["lignes"]}
    for l in ("Total crédits bruts (11)", "Total crédits nets (10)", "Part des crédits litigieux bruts/Total crédits bruts (13)=(7)/(11) en %"):
        assert v2[l] == vii[l], l
    # Toute l'institution : le chef d'une autre agence, ou le critère Agence, ne change rien
    r = lire(compta)
    ag2, chef2, _, _ = agence_temoin()
    executer("insert into profil_droit (profil_id, droit_code) select id, 'S122' from profil where code = 'chef_agence' on conflict do nothing")
    assert lire(chef2, agenceId=ag2)["sections"] == r["sections"]
    assert clients["caisse"].get("/api/comptabilite/etats-financiers/annexe", q, **H).status_code == 403


def test_interets_courus_credits(clients, journee):
    """B8 (confrontation du 21/11/2026) : intérêts courus non échus d'un crédit sain aux créances rattachées (PCCI § 4.1.3, § 6.4, classe 3) ;
    repris quand le crédit n'est plus sain"""
    from noyau.bd import executer
    compta = clients["compta"]
    cid = credit_debloque(clients, journee)
    executer("update credit set debloque_le = '2026-10-16' where id = %s", (cid,))                 # crédit débloqué 20 jours avant la journée
    executer("update echeance set date_due = (date_due - interval '20 days')::date where credit_id = %s", (cid,))
    e1 = lignes_bd("select interet, date_due from echeance where credit_id = %s order by rang limit 1", (cid,))[0]
    a = compta.get("/api/autres/calculs/interets-credits?date=2026-11-05", **H).json()
    x = next(l for l in a["lignes"] if l["id"] == cid)
    duree = (e1[1] - __import__("datetime").date(2026, 10, 16)).days
    assert x["couru"] == round(e1[0] * 20 / duree) and x["aPasser"] == x["couru"] and x["compteRattache"] in ("328", "318", "308")
    r = compta.post("/api/autres/calculs/interets-credits", {"date": "2026-11-05"}, **H)
    assert r.status_code == 200, r.content
    assert next(l for l in r.json()["lignes"] if l["id"] == cid)["aPasser"] == 0
    assert "Aucun intérêt couru" in compta.post("/api/autres/calculs/interets-credits", {"date": "2026-11-05"}, **H).json()["message"]
    executer("update echeance set date_due = (date_due - interval '2 months')::date where credit_id = %s", (cid,))      # le crédit passe en retard
    a = compta.get("/api/autres/calculs/interets-credits?date=2026-11-05", **H).json()
    y = next(l for l in a["lignes"] if l["id"] == cid)
    assert (y["couru"], y["aPasser"]) == (0, -x["couru"])                                  # reprise entière
    assert compta.post("/api/autres/calculs/interets-credits", {"date": "2026-11-05"}, **H).status_code == 200
    assert ident("select interets_courus from credit where id = %s", (cid,)) == 0


def test_interets_courus_litigieux(clients, journee):
    """V033-5 : pas d'intérêt couru en produits sur un crédit prorogé, contentieux ou sain assimilé, même à jour de ses échéances ; la part déjà passée
    est reprise et le contrôle de clôture ne la réclame plus (Instr. BCC 003, art. 4, art. 6, al. 2, et art. 11, al. 2)"""
    from noyau.bd import executer, valeur
    from noyau.fin_periode import controles
    compta = clients["compta"]
    cid = credit_debloque(clients, journee)
    inst, uid = ident("select institution_id from credit where id = %s", (cid,)), valeur("select id from utilisateur limit 1")
    executer("update credit set debloque_le = '2026-10-16' where id = %s", (cid,))                 # crédit débloqué 20 jours avant la journée
    executer("update echeance set date_due = (date_due - interval '20 days')::date where credit_id = %s", (cid,))
    apercu = lambda: next((l for l in compta.get("/api/autres/calculs/interets-credits?date=2026-11-05", **H).json()["lignes"] if l["id"] == cid), None)
    passer = lambda: compta.post("/api/autres/calculs/interets-credits", {"date": "2026-11-05"}, **H)
    controle = lambda: next(x for x in controles({"institution_id": inst}, 2026, 11) if x["libelle"] == "Intérêts courus des crédits sains")["ok"]
    couru = apercu()["couru"]
    assert couru > 0 and passer().status_code == 200
    ini = [{"rang": 1, "date": "2026-09-01", "capital": 1000000, "interet": 25000}]
    executer("""insert into credit_prorogation (credit_id, date_prorogation, demande_le, mois, motif, echeancier_initial, par)
                values (%s, '2026-11-01', '2026-10-31', 2, 'Essai', %s, %s)""", (cid, json.dumps(ini), uid))
    assert (apercu()["couru"], apercu()["aPasser"]) == (0, -couru) and not controle()   # prorogé, à jour de son nouvel échéancier : reprise
    assert passer().status_code == 200
    assert lignes_bd("""select l.sens, left(c.numero, 1) from ligne_ecriture l join compte c on c.id = l.compte_id join ecriture e on e.id = l.ecriture_id
                        where e.libelle like 'Intérêts courus au%%' and l.montant_devise = %s order by e.id desc, l.sens limit 2""", (couru,)) == [("C", "3"), ("D", "7")]
    assert ident("select interets_courus from credit where id = %s", (cid,)) == 0 and controle()
    executer("delete from credit_prorogation where credit_id = %s", (cid,))
    assert apercu()["couru"] == couru                                                      # sain : l'intérêt couru revient
    executer("insert into credit_contentieux (credit_id, type, ouvert_le, reference, ouvert_par) values (%s, 'judiciaire', '2026-11-01', 'RC 1', %s)", (cid, uid))
    assert apercu() is None                                                                # contentieux à jour : rien
    executer("delete from credit_contentieux where credit_id = %s", (cid,))
    c2 = credit_debloque(clients, journee, {**PRODUIT, "numero": "L009"})
    executer("update echeance set date_due = (date_due - interval '2 months')::date where credit_id = %s", (c2,))   # autre crédit du client en retard
    assert apercu() is None                                                                # sain assimilé impayé : rien


def test_position_de_change(clients, journee):
    """B9 (confrontation du 21/11/2026) : PCCI § 7.1, position de change (472), contre-valeur (473) et résultat de change net de la devise"""
    from datetime import date as D
    from noyau.bd import une
    from noyau.fin_periode import lignes_reevaluation, vue_reevaluation
    util = une("select u.id, u.institution_id, u.agence_id from utilisateur u where u.login = 'plumbala'")
    pos = [{"compte": "5701", "contrat": "", "devise": "USD", "soldeDevise": 10000, "valeurLivre": 28_000_000, "valeurCours": 29_000_000, "ecart": 1_000_000},
           {"compte": "3300", "contrat": "", "devise": "USD", "soldeDevise": -6000, "valeurLivre": -16_800_000, "valeurCours": -17_400_000, "ecart": -600_000}]
    lg = lignes_reevaluation(util, pos, D(2026, 11, 5))
    somme = lambda compte, sens: sum(x["cdf"] for x in lg if x["compte"] == compte and x["sens"] == sens)
    assert sum(x["cdf"] if x["sens"] == "D" else -x["cdf"] for x in lg) == 0                      # écriture équilibrée
    assert somme("472", "C") - somme("472", "D") == 11_600_000 and somme("473", "D") == 11_600_000   # position de 40 USD à sa valeur, et sa contre-valeur
    assert [x["montant"] for x in lg if x["compte"] == "472" and x["montant"]] == [4000]
    assert (somme("723", "C"), somme("623", "D")) == (400_000, 0)                                 # résultat net de la devise
    assert (vue_reevaluation(pos, D(2026, 11, 5))["profit"], vue_reevaluation(pos, D(2026, 11, 5), 50)["perte"]) == (400_000, 50)


def test_incidents_et_depassements(clients, journee):
    """B17 (confrontation du 21/11/2026) : registre des incidents (Instr. BCC 008, art. 43), dépassement noté par le logiciel et traitement tracé (art. 49)"""
    from noyau.bd import une
    from noyau.incidents import noter
    chef = clients["chef"]
    util = une("select u.id, u.institution_id, u.agence_id from utilisateur u where u.login = 'jpmukendi'")
    avant = len(chef.get("/api/conformite/incidents", **H).json()["incidents"])
    noter(util, "Plafond par emprunteur dépassé, client d'essai", 5_000_000, "CDF")
    noter(util, "Plafond par emprunteur dépassé, client d'essai", 5_000_000, "CDF")          # le même dépassement encore ouvert ne se note qu'une fois
    l = chef.get("/api/conformite/incidents", **H).json()["incidents"]
    assert len(l) == avant + 1 and (l[0]["origine"], l[0]["typeLibelle"]) == ("automatique", "Dépassement de limite")
    assert "Description" in chef.post("/api/conformite/incidents", {"type": "incident_operationnel", "description": " "}, **H).json()["message"]
    r = chef.post("/api/conformite/incidents", {"type": "incident_operationnel", "description": "Coupure du réseau de l'agence", "montant": None}, **H)
    assert r.status_code == 200, r.content
    x = next(y for y in r.json()["incidents"] if y["description"].startswith("Plafond"))
    route = f"/api/conformite/incidents/{x['id']}/traitement"
    assert "Traitement" in chef.post(route, {"traitement": ""}, **H).json()["message"]
    r = chef.post(route, {"traitement": "Encours ramené sous le plafond", "regularise": True}, **H).json()
    y = next(z for z in r["incidents"] if z["id"] == x["id"])
    assert (y["traitement"], y["regulariseLe"]) == ("Encours ramené sous le plafond", "2026-11-05")
    # V038-3 : le traitement va au journal d'audit, avant et après (Instr. BCC 008, art. 49 : « en assurant leur traçabilité »)
    au = lignes_bd("""select avant->>'traitement' as a, apres->>'traitement' as t, apres->>'regularise_le' as r from journal_audit
                      where objet = 'incident' and objet_id = %s and action = 'modification'""", (str(x["id"]),))
    assert au == [(None, "Encours ramené sous le plafond", "2026-11-05")]
    assert "déjà régularisé" in chef.post(route, {"traitement": "x"}, **H).json()["message"]
    assert clients["caisse"].get("/api/conformite/incidents", **H).status_code == 403
    # Incident de paiement (loi 18/019, art. 79, 1° ; Instr. BCC 52, art. 11 et 18) : client, compte, instrument, motif ; donneur d'ordre informé sous deux jours ouvrables
    ip = {"type": "incident_paiement", "description": "Ordre de virement signé par une personne sans pouvoir"}
    assert chef.post("/api/conformite/incidents", ip, **H).json()["message"] == "À remplir : Compte, Instrument, Référence de l'instrument, Motif, Constaté le."
    ip = {**ip, "compteId": C("0412-000318-01"), "instrument": "ordre_virement", "instrumentReference": "OV-2026-014", "motif": "utilisation_frauduleuse"}
    assert chef.post("/api/conformite/incidents", {**ip, "motif": "provision", "constateLe": "2026-11-05"}, **H).json()["message"] == "À remplir : Motif."    # pas de provision : chèque et effet seulement (E13-1)
    assert chef.post("/api/conformite/incidents", {**ip, "constateLe": "2026-11-06"}, **H).json()["message"] == "La date de constatation ne peut pas dépasser la journée ouverte."
    assert chef.post("/api/jours/feries", {"institutionId": util["institution_id"], "feries": [{"date": "2026-11-06", "description": "Essai", "exercice": 2026}]}, **H).status_code == 200
    chef.post("/api/conformite/incidents", {**ip, "constateLe": "2026-11-02", "instrumentReference": "OV-2026-011"}, **H)
    l = chef.post("/api/conformite/incidents", {**ip, "constateLe": "2026-11-04"}, **H).json()["incidents"]
    ancien, p = (next(y for y in l if y["instrumentReference"] == r) for r in ("OV-2026-011", "OV-2026-014"))
    assert (p["typeLibelle"], p["membre"], p["compte"], p["instrument"], p["motif"], p["constateLe"], p["echeance"], p["enRetard"]) == \
        ("Incident de paiement", "0412-000318", "0412-000318-01", "Ordre de virement", "Utilisation frauduleuse ou abusive d'un instrument de paiement", "2026-11-04", "2026-11-09", False)
    assert (ancien["echeance"], ancien["enRetard"]) == ("2026-11-04", True)          # mercredi 4 passé sans information du donneur d'ordre
    # Le montant d'un incident de paiement est dans la devise du compte (Instr. BCC 52, art. 14 : le code de devise), ici des dollars ; un montant négatif est refusé
    assert chef.post("/api/conformite/incidents", {**ip, "constateLe": "2026-11-04", "instrumentReference": "OV-2026-015", "montant": -1}, **H).json()["message"] == "Montant : un montant positif."
    l = chef.post("/api/conformite/incidents", {**ip, "constateLe": "2026-11-04", "instrumentReference": "OV-2026-015", "montant": 125050}, **H).json()["incidents"]
    u = next(y for y in l if y["instrumentReference"] == "OV-2026-015")
    assert (u["montant"], u["devise"]) == (125050, "USD")
    route = f"/api/conformite/incidents/{p['id']}/traitement"
    assert chef.post(route, {"traitement": "Lettre au client", "donneurInformeLe": "2026-11-05"}, **H).json()["message"] == "À remplir : Donneur d'ordre informé le, Moyen."
    assert "précède la constatation" in chef.post(route, {"traitement": "x", "donneurInformeLe": "2026-11-03", "donneurInformeMoyen": "Lettre"}, **H).json()["message"]
    chef.post(route, {"traitement": "Lettre remise au client", "donneurInformeLe": "2026-11-05", "donneurInformeMoyen": "Lettre recommandée"}, **H)
    r = chef.post(route, {"traitement": "Ordre annulé", "regularise": True}, **H).json()
    y = next(z for z in r["incidents"] if z["id"] == p["id"])
    assert (y["donneurInformeLe"], y["donneurInformeMoyen"], y["regulariseLe"], y["enRetard"]) == ("2026-11-05", "Lettre recommandée", "2026-11-05", False)


def test_surveillance_des_limites(clients, journee, monkeypatch):
    """V038-3 : les limites se surveillent de manière automatisée et leurs dépassements donnent une alerte (Instr. BCC 008, art. 43 et 49 ; T272) :
    le plafond des personnes apparentées dépassé se note, refusé ou couvert par la BCC ; à la fermeture de chaque journée, chaque norme prudentielle
    applicable non respectée se note une fois tant qu'elle reste ouverte ; un calcul impossible ne bloque pas la fermeture"""
    from noyau import normes
    from noyau.bd import ErreurMetier, executer
    chef = clients["chef"]
    _, did, k = demande_verifiee(clients)
    executer("update tiers set apparente = 'administrateur' where id = %s", (k,))
    arreter_fonds_propres("2026-10-31", 400000000)            # 20 % = 800 000 CDF, sous le crédit de 1 000 000 CDF
    a = {"montantApprouve": 100000000, **DECISION, "accordConseilRef": "CA/2026/9", "accordBccRef": "BCC/2026/77"}
    assert "art. 25" in chef.post(f"/api/credit/dossiers/{did}/approbation", a, **H).json()["message"]
    note = lignes_bd("select description, montant, devise from incident where description like %s", ("Plafond des personnes apparentées dépassé, client 0412-000318 :%BCC/2026/77",))
    assert len(note) == 1 and note[0][0].startswith("Plafond des personnes apparentées dépassé, client 0412-000318 : 20 % des fonds propres prudentiels "
                                                    "(Instr. BCC 002, art. 25)") and note[0][0].endswith(". Référence BCC : BCC/2026/77")
    assert note[0][1] >= 100000000 and note[0][2].strip() == "CDF"
    # fermeture de la journée : les normes non respectées à sa date se notent. Société de microfinance : son capital libéré (compte 100) est loin
    # des 700 000 USD (Instr. BCC 0010, art. 4)
    executer("update institution set profil = 'societe_microfinance'")
    comptabiliser_journee(clients, journee)
    ko = [f"Norme prudentielle non respectée : {n['libelle']} ({n['reference']})" for n in
          clients["compta"].get("/api/comptabilite/normes-prudentielles?date=2026-11-05", **H).json()["normes"] if n["applicable"] and n["respect"] is False]
    ouverts = lambda: [r[0] for r in lignes_bd("select description from incident where description like %s and regularise_le is null", ("Norme prudentielle non respectée : %",))]
    assert "Norme prudentielle non respectée : Capital social libéré / capital minimum (Instr. BCC 0010, art. 2 et 4 ; Instr. BCC 002, art. 3)" in ko
    assert all(ouverts().count(x) == 1 for x in ko)
    # seconde fermeture : pas de doublon tant que l'incident reste ouvert
    j2 = chef.post("/api/journees", {"date": "2026-11-06"}, **H).json()
    assert chef.post(f"/api/journees/{j2['id']}/fermeture", **H).json()["statut"] == "fermee"
    assert all(ouverts().count(x) == 1 for x in ko)
    # un calcul impossible ne bloque pas la fermeture
    def impossible(u, p):
        raise ErreurMetier("Cours du jour manquant.")
    monkeypatch.setattr(normes, "etat", impossible)
    j3 = chef.post("/api/journees", {"date": "2026-11-09"}, **H).json()
    assert chef.post(f"/api/journees/{j3['id']}/fermeture", **H).json()["statut"] == "fermee"


# ---------- Plan d'allègement, lot 10 : les comptes de l'institution reçoivent les écritures ----------
def test_comptes_utilisation(clients, journee):
    """Registre T167 à T172 : un compte du PCCI passe sur le compte d'utilisation de l'institution ; produit et catégorie du membre pour les dépôts
    et les crédits (T169), guichet et devise pour la caisse (T170), compte proposé sinon (T167) ; la base refuse une ligne sur un compte du PCCI ;
    un compte bloqué ne reçoit pas de saisie à la main (T171) ; un paramétrage n'accepte qu'un compte de l'institution (T172)"""
    from django.db import transaction
    from noyau.bd import executer
    compta = clients["compta"]
    num = lambda contrat: ident("select c.numero from ligne_ecriture l join compte c on c.id = l.compte_id where l.contrat_ref = %s order by l.ecriture_id, l.rang limit 1", (contrat,))
    assert num(f"depot:{C('0412-000318-01')}") == "33000100"       # 330, personnes physiques, premier produit (EAV-USD)
    assert num(f"depot:{C('0412-000318-02')}") == "33000200"       # 330, personnes physiques, deuxième produit (EAV-CDF)
    assert num(f"parts:{T('0412-000318')}") == "10300000"          # 1030 : le compte proposé
    assert {x[0] for x in lignes_bd("select c.numero from ligne_ecriture l join compte c on c.id = l.compte_id where l.contrat_ref = %s", (f"guichet:{G2()}",))} >= {"57001000", "57001100"}
    assert ident("select libelle || ' | ' || bloque from compte where numero = '33000100'") == "Épargne à vue EAV-USD, personnes physiques | True".replace("True", "true")
    assert ident("select libelle from compte where numero = '57001100'") == "Caisse Caisse 2 USD"
    assert ident("select count(*) from ligne_ecriture l join compte c on c.id = l.compte_id where c.institution_id is null") == 0
    assert ident("select count(*) from compte where institution_id is null and saisissable") == 0     # le PCCI sert de cadre
    pcci = ident("select id from compte where numero = '727' and institution_id is null")
    with pytest.raises(Exception, match="comptes de l'institution"), transaction.atomic():
        executer("insert into ligne_ecriture (ecriture_id, rang, compte_id, sens, devise, montant_devise, montant_cdf) select min(id), 99, %s, 'D', 'CDF', 1, 1 from ecriture", (pcci,))
    # T172 : un compte du PCCI est refusé au paramétrage ; le compte proposé s'ouvre à l'enregistrement
    od = next(j["id"] for j in compta.get(f"{OC}/contexte", **H).json()["journaux"] if j["code"] == "OD")
    base = {"journalId": od, "periode": "11/2026", "jour": 5, "libelle": "Essai", "credit": 1000}
    r = compta.post("/api/comptabilite/ecritures/lignes", {**base, "compte": "6405"}, **H)
    assert r.status_code == 422 and "compte du PCCI" in r.json()["message"] and "64050000" in r.json()["message"], r.content
    assert compta.post("/api/comptabilite/ecritures/lignes", {**base, "compte": "64050000"}, **H).status_code == 200
    assert ident("select bloque from compte where numero = '64050000'") is False
    # T171 : un compte bloqué ne reçoit que les écritures du logiciel
    assert compta.post("/api/plan-comptes/64050000", {"parent": "6405", "suite": "0000", "libelle": "Essai", "ouvert": True, "bloque": True, "saisissable": True}, **H).status_code == 200
    r = compta.post("/api/comptabilite/ecritures/lignes", {**base, "compte": "64050000", "debit": 1000, "credit": None}, **H)
    assert r.status_code == 422 and "tenu par la gestion" in r.json()["message"], r.content
    assert next(c for c in compta.get("/api/plan-comptes", **H).json()["comptes"] if c["numero"] == "64050000")["bloque"] is True


def test_fonds_solidarite_commun(clients, journee):
    """Plan d'allègement, point 10.4 (registre T143) : le fonds de solidarité, au choix du produit de crédit ; mis en commun, il va au compte 172
    « Fonds de garantie mutuels » de l'institution (PCCI, compte 17), sans compte du membre ni blocage"""
    chef, compta = clients["chef"], clients["compta"]
    P = {**PRODUIT, "solidariteNature": "Taux", "solidariteValeur": 1, "solidariteDestination": "commun"}
    r = chef.post("/api/produits-credit", {**P, "numero": "L091"}, **H)
    assert r.status_code == 422 and "172" in r.json()["message"], r.content
    assert compta.post("/api/plan-comptes", {"parent": "172", "suite": "90000", "libelle": "Fonds de solidarité commun", "ouvert": True, "saisissable": True}, **H).status_code == 200
    # V021-8 : ni frais ni commission de l'Instr. BCC 40, art. 8, le fonds mis en commun exige l'autorisation préalable de la BCC (art. 12 ; registre T356)
    r = chef.post("/api/produits-credit", {**P, "numero": "L091", "solidariteCompte": "17290000"}, **H)
    assert r.status_code == 422 and r.json()["message"] == "Fonds mis en commun : référence de l'autorisation préalable de la BCC obligatoire (Instr. BCC 40, art. 12)."
    m = chef.post("/api/produits-credit", {**P, "numero": "L092", "solidariteDestination": "membre", "solidariteAutorisationBcc": "BCC/X"}, **H).json()["produit"]
    assert m["solidariteAutorisationBcc"] is None                          # rendu au membre : aucune autorisation demandée
    from django.db import transaction
    from noyau.bd import executer
    with pytest.raises(Exception, match="produit_credit_solidarite_autorisation"), transaction.atomic():
        executer("update produit_credit set solidarite_destination = 'commun', solidarite_compte = '17290000' where id = %s", (m["id"],))
    cid = credit_debloque(clients, journee, {**P, "solidariteCompte": "17290000", "solidariteAutorisationBcc": "BCC/DSIF/2026/77"})
    assert ident("select solidarite_autorisation_bcc from produit_credit p join credit c on c.produit_id = p.id where c.id = %s", (cid,)) == "BCC/DSIF/2026/77"
    fonds, cs = lignes_bd("select fonds_solidarite, compte_solidarite_id from credit where id = %s", (cid,))[0]
    assert fonds > 0 and cs is None
    assert ident("""select sum(l.montant_devise) from ligne_ecriture l join compte c on c.id = l.compte_id join credit k on k.ecriture_deblocage_id = l.ecriture_id
                    where k.id = %s and c.numero = '17290000' and l.sens = 'C'""", (cid,)) == fonds
    assert ident("select count(*) from blocage where garantie_de = %s and motif like 'Fonds%%'", (cid,)) == 0
    # V021-11 : mis en commun, le fonds est retenu et ne revient pas ; le contrat le compte au coût total (Instr. BCC 40, art. 14 ; registre T355)
    r = chef.get(f"/api/credit/credits/{cid}/contrat", **H).json()["retenues"]
    assert (r["fondsCommun"], r["fondsSolidarite"], r["total"]) == (True, fonds, 1000000 + fonds)


def test_securite_navigateur(clients):
    """Plan d'allègement, point 11.6 : l'API refuse une requête qu'un navigateur dit venir d'un autre site (Fetch Metadata), avant la session ;
    la déconnexion demande au navigateur d'effacer les données du site (Clear-Site-Data) ; les rapports de la politique de contenu sont reçus"""
    chef = clients["chef"]
    r = chef.get("/api/session", HTTP_SEC_FETCH_SITE="cross-site")
    assert r.status_code == 403 and "Sec-Fetch-Site" in r["Vary"]
    assert chef.get("/api/session", HTTP_SEC_FETCH_SITE="same-origin").status_code == 200
    assert chef.get("/api/session").status_code == 200                       # navigateur ancien, sans l'en-tête
    assert chef.post("/api/rapports-csp", "{}", content_type="application/reports+json").status_code == 204
    r = chef.delete("/api/session", **H)
    assert r.status_code == 200 and r["Clear-Site-Data"] == '"cache", "cookies", "storage"'
    assert chef.get("/api/session").json() is None                          # la session est close


def test_verrouillage_inactivite(clients):
    """Registre T211 : sans activité pendant la durée fixée par l'institution (15 minutes par défaut, de 5 à 60), la session se ferme ;
    la durée se règle par la gestion des accès (droit S05 ; Instr. BCC 008, art. 16)"""
    from django.db import connection
    admin, agent = clients["compta"], clients["agent"]
    connecter(admin, "gmbuyi"); connecter(agent, "bkasongo")
    assert agent.get("/api/session").json()["inactiviteMinutes"] == 15
    n = ident("select count(*) from journal_audit where objet = 'utilisateur'")
    connection.cursor().execute("update utilisateur set derniere_activite = now() - interval '20 minutes' where login = 'bkasongo'")
    assert ident("select count(*) from journal_audit where objet = 'utilisateur'") == n     # l'activité ne va pas au journal d'audit
    assert agent.get("/api/session").json() is None                          # session fermée faute d'activité
    assert agent.get("/api/journees", **H).status_code == 401
    # La durée passe à 30 minutes : la même session reprend
    for m in (4, 61, "20", None):
        r = admin.post("/api/securite/inactivite", {"minutes": m}, **H)
        assert r.status_code == 422 and "de 5 à 60 minutes" in r.json()["message"], r.content
    assert admin.post("/api/securite/inactivite", {"minutes": 30}, **H).json() == {"inactiviteMinutes": 30}
    assert agent.get("/api/session").json()["inactiviteMinutes"] == 30
    assert ident("select count(*) from journal_audit where objet = 'institution' and apres ->> 'inactivite_minutes' = '30'") == 1   # registre T208
    # Sans le droit S05, pas de réglage
    assert agent.post("/api/securite/inactivite", {"minutes": 60}, **H).status_code == 403
    connection.cursor().execute("update utilisateur set derniere_activite = now() - interval '33 minutes' where login = 'bkasongo'")
    assert agent.get("/api/session").json() is None                          # 30 minutes, plus la marge de deux minutes


def test_lectures_rattachees(clients):
    """Audit du 21/11/2026, point B8 (registre T212) : chaque lecture rattachée à des écrans se refuse à qui n'a aucun de leurs droits,
    et passe pour qui en tient un (loi 002/2002, art. 79 ; loi 11/020, art. 60, 4° ; Instr. BCC 008, art. 16)"""
    import re as _re
    from noyau import droits as dr
    from noyau.bd import ErreurMetier
    logins = {"chef": "jpmukendi", "caisse": "engalula", "agent": "bkasongo", "compta": "plumbala", "resp": "gmbuyi"}
    util = {k: {"id": ident("select id from utilisateur where login = %s", (l,))} for k, l in logins.items()}
    tient = {k: dr.droits_utilisateur(u["id"]) for k, u in util.items()}
    refus = passe = 0
    for motif, ecrans in dr.LECTURES_ADMIN:                               # la fonction que chaque lecture du serveur appelle (api.u)
        if not _re.fullmatch(r"[/\w-]*(\\d\+[/\w-]*)*", motif.pattern):
            continue                                                       # motif à alternatives : essayé par les essais de son écran
        chemin = "/api" + motif.pattern.replace(r"\d+", "1")
        for k, u in util.items():
            if tient[k] & set(ecrans):
                dr.verifier_route(u, "GET", chemin); passe += 1
            else:
                with pytest.raises(ErreurMetier, match="Droit manquant"):
                    dr.verifier_route(u, "GET", chemin)
                refus += 1
    assert refus > 200 and passe > 100, (refus, passe)
    # Par le serveur : l'administrateur de la sécurité ne lit plus les membres ni les reçus ; le guichet, si
    for k, l in logins.items():
        connecter(clients[k], l)
    r = clients["resp"].get("/api/tiers", **H)
    assert r.status_code == 403 and "Droit manquant" in r.json()["message"]
    assert clients["resp"].get("/api/operations/1/recu", **H).status_code == 403
    assert clients["caisse"].get("/api/tiers", **H).status_code == 200
    assert ident("select count(*) from journal_securite where evenement = 'acces_refuse'") >= 2      # Instr. BCC 008, art. 16


def test_cloisonnement_agences(clients, journee):
    """Décision du porteur du 26/11/2026 (registre T213) : chaque agence ne voit que ses membres, et n'agit que sur eux. L'utilisateur laissé
    « Toutes les agences » (audit interne, conformité) voit toute l'institution (Instr. BCC 008, art. 33, 52 et 54 ; Instr. BCC 15, art. 85)"""
    from django.db import connection
    caisse, chef, agent, admin = clients["caisse"], clients["chef"], clients["agent"], clients["compta"]
    k = T("0412-000318")
    with connection.cursor() as cur:
        cur.execute("""insert into agence (institution_id, zone_id, code, nom, fuseau) select institution_id, zone_id, '0413', 'Témoin', fuseau from agence
                       where id = (select agence_id from tiers where id = %s) returning id""", (k,))
        b = cur.fetchone()[0]
        cur.execute("update tiers set agence_id = %s where id = %s", (b, k))
        cur.execute("update compte_depot set agence_id = %s where tiers_id = %s", (b, k))
    # Lire : la recherche, la fiche, les comptes, le rapport des clients
    assert agent.get("/api/tiers?q=0412-000318", **H).json() == []
    r = agent.get(f"/api/tiers/{k}", **H)
    assert r.status_code == 403 and r.json()["message"] == "Ce membre relève d'une autre agence."
    assert agent.get(f"/api/tiers/{k}/comptes", **H).status_code == 403
    assert "0412-000318" not in chef.get("/api/rapports/clients", **H).content.decode()
    # Point B13 (registre T226) : le rapport des comptes d'épargne ne rend que les comptes de ses membres (il rendait ceux de toute l'institution)
    connecter(chef, "jpmukendi")
    comptes = chef.get("/api/epargne/rapports/comptes?du=2026-01-01&au=2026-11-05", **H).json()
    assert comptes and "0412-000318-02" not in [x["compte"] for x in comptes] and "0412-000319-02" in [x["compte"] for x in comptes]
    assert T("0412-000319") in [x["id"] for x in agent.get("/api/tiers?q=0412-000319", **H).json()]          # ses membres, toujours
    # Agir : un dépôt au guichet sur le compte d'un membre d'une autre agence
    r = caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H)
    assert r.status_code == 403 and "autre agence" in r.json()["message"]
    for chemin in (f"/api/tiers/{k}/modification", f"/api/tiers/{k}/visa"):   # agir sur sa fiche, par l'adresse
        assert chef.post(chemin, {}, **H).status_code == 403
    # « Toutes les agences » : choisi par l'administrateur sécurité, pour l'audit interne et la conformité
    connecter(admin, "gmbuyi")
    corps = {"nom": "Audit Interne", "agenceId": "toutes", "login": "audit1", "motDePasse": "Audit-2026-x", "confirmation": "Audit-2026-x", "portable": "+243 810 000 999"}
    assert admin.post("/api/gestion-utilisateurs", corps, **H).status_code == 200, "création sans agence"
    assert ident("select agence_id from utilisateur where login = 'audit1'") is None
    assert admin.post("/api/gestion-utilisateurs", {**corps, "login": "audit2", "agenceId": None}, **H).json()["message"] == "À remplir : Agence."
    with connection.cursor() as cur:
        cur.execute("""insert into utilisateur_profil select u.id, p.profil_id from utilisateur u, utilisateur_profil p
                       where u.login = 'audit1' and p.utilisateur_id = (select id from utilisateur where login = 'jpmukendi')""")
        cur.execute("update utilisateur set mot_de_passe_a_changer = false where login = 'audit1'")
    audit = Client()
    connecter(audit, "audit1")
    assert [x["id"] for x in audit.get("/api/tiers?q=0412-000318", **H).json()] == [k]
    assert audit.get(f"/api/tiers/{k}", **H).status_code == 200
    c = audit.get("/api/referentiel", **H).json()["agence"]                 # registre T257 : sans agence, le fuseau du siège (l'écran s'arrêtait)
    assert c["id"] is None and c["fuseau"].startswith("Africa/")


def test_mots_de_passe_expiration_historique_second_facteur(clients, settings):
    """Point bloquant B9, fin (registre T218) : le mot de passe expire après la durée fixée par l'institution, les derniers sont refusés,
    et les profils désignés se connectent avec un second facteur (code à six chiffres, RFC 6238). Instr. BCC 008, art. 16"""
    import time
    from noyau import second_facteur as sf
    from noyau.bd import executer
    admin, autre = clients["chef"], Client()
    connecter(admin, "gmbuyi")
    ag = admin.get("/api/referentiel").json()["agence"]["id"]
    assert admin.post("/api/gestion-utilisateurs", {"nom": "Essai Deux", "agenceId": ag, "login": "etest2", "motDePasse": "secret-1", "confirmation": "secret-1",
                                                    "portable": "+243 810 000 998"}, **H).status_code == 200
    regler = lambda corps: admin.post("/api/securite/mots-de-passe", corps, **H)
    assert "0 (jamais), ou de 30 à 365" in regler({"jours": 10, "historique": 3, "profils": []}).json()["message"]
    assert "de 0 à 12" in regler({"jours": 30, "historique": 13, "profils": []}).json()["message"]
    assert regler({"jours": 30, "historique": 3, "profils": [999999]}).json()["message"] == "Profil inconnu."
    r = regler({"jours": 30, "historique": 3, "profils": []}).json()
    assert (r["motDePasseJours"], r["motDePasseHistorique"]) == (30, 3) and admin.get("/api/securite/regles").json()["profils"]
    connecter(clients["caisse"], "engalula")
    assert clients["caisse"].get("/api/securite/regles").status_code == 403         # réservé à la gestion des accès (S05)
    settings.SANS_MOT_DE_PASSE = False
    ouvrir = lambda mdp, code=None: autre.post("/api/session", {"login": "etest2", "motDePasse": mdp, **({"code": code} if code else {})}, **H)
    changer = lambda a, n: autre.post("/api/session/mot-de-passe", {"ancien": a, "nouveau": n, "confirmation": n}, **H)
    assert ouvrir("secret-1").status_code == 200
    assert changer("secret-1", "secret-2a").status_code == 200 and changer("secret-2a", "secret-3a").status_code == 200
    assert "déjà utilisé (les 3 derniers" in changer("secret-3a", "secret-1").json()["message"]      # un des trois derniers
    assert changer("secret-3a", "secret-4a").status_code == 200 and changer("secret-4a", "secret-1").status_code == 200   # sorti de l'historique
    # Expiration : 31 jours après le dernier changement, toute écriture attend le nouveau mot de passe
    executer("update utilisateur set mot_de_passe_change_le = now() - interval '31 days' where login = 'etest2'")
    v = autre.get("/api/session").json()
    assert v["motDePasseExpire"] is True and v["motDePasseAChanger"] is True
    r = autre.post("/api/credit-referentiels/demarches", {"libelle": "Essai"}, **H)
    assert r.status_code == 403 and "a expiré" in r.json()["message"]
    assert changer("secret-1", "secret-5a").json()["motDePasseExpire"] is False
    # Second facteur : le profil du guichet l'exige ; l'utilisateur le met en place avant toute écriture
    pid = ident("select id from profil where code = 'caissier'")
    executer("insert into utilisateur_profil (utilisateur_id, profil_id) select id, %s from utilisateur where login = 'etest2'", (pid,))
    assert next(x for x in regler({"jours": 30, "historique": 3, "profils": [pid]}).json()["profils"] if x["id"] == pid)["secondFacteur"] is True
    assert autre.get("/api/session").json()["secondFacteurAEnroler"] is True
    r = autre.post("/api/credit-referentiels/demarches", {"libelle": "Essai"}, **H)
    assert r.status_code == 403 and "second facteur" in r.json()["message"]
    cle = autre.post("/api/session/second-facteur", {}, **H).json()
    assert cle["uri"].startswith("otpauth://totp/") and f"secret={cle['cle']}" in cle["uri"]
    pas = int(time.time() // 30)
    confirmer = lambda c: autre.post("/api/session/second-facteur/confirmation", {"code": c}, **H)
    faux = "000000" if sf.code(cle["cle"], pas) != "000000" else "111111"
    assert confirmer(faux).json()["message"] == "Code du second facteur incorrect."
    assert confirmer(sf.code(cle["cle"], pas)).json()["secondFacteurAEnroler"] is False
    assert "déjà en place" in autre.post("/api/session/second-facteur", {}, **H).json()["message"]
    autre.delete("/api/session", **H)
    assert ouvrir("secret-5a").json() == {"secondFacteurRequis": True} and autre.get("/api/session").json() is None
    assert ouvrir("secret-5a", faux).json()["message"] == "Code du second facteur incorrect."
    assert ouvrir("secret-5a", sf.code(cle["cle"], pas)).status_code == 422                # un code ne sert qu'une fois
    assert ouvrir("secret-5a", sf.code(cle["cle"], pas + 1)).json()["login"] == "etest2"
    assert any(x["login"] == "etest2" and x["secondFacteur"] for x in admin.get("/api/gestion-utilisateurs").json()["utilisateurs"])
    # Téléphone perdu : la gestion des accès retire le second facteur, l'utilisateur le remet en place à sa prochaine connexion
    uid = ident("select id from utilisateur where login = 'etest2'")
    assert admin.post(f"/api/gestion-utilisateurs/{uid}/second-facteur", {}, **H).status_code == 200
    autre.delete("/api/session", **H)
    assert ouvrir("secret-5a").json()["secondFacteurAEnroler"] is True
    assert ident("select count(*) from journal_securite where evenement in ('second_facteur_active', 'second_facteur_retire')") == 2
    assert ident("select count(*) from journal_securite where evenement = 'connexion_refusee' and detail = 'Code du second facteur incorrect.'") == 2
    # RFC 6238, annexe B : vecteur d'essai SHA-1 (clé « 12345678901234567890 », 59 secondes : 94287082, soit 287082 sur six chiffres)
    import base64
    assert sf.code(base64.b32encode(b"12345678901234567890").decode(), 59 // 30) == "287082"


def test_alerte_courriel_sans_donnee_de_membre():
    """Point bloquant B2, fin (registre T219) : une erreur du serveur part par courriel, sans rien de ce que la requête contient
    (secret professionnel : loi 002/2002, art. 79), et au plus une fois par quart d'heure pour la même erreur"""
    import logging
    import sys
    from django.core import mail
    from django.test import RequestFactory
    from noyau.alertes import AlerteCourriel
    h = AlerteCourriel(["exploitation@exemple.cd"], attendre=True)
    req = RequestFactory().post("/api/guichet/depots?compteId=0412-000318-02", {"montant": "1000000", "mandataire": "Kabila Jean"})
    def erreur():
        try:
            raise ValueError("solde de Kabila Jean : 1 000 000")
        except ValueError:
            r = logging.LogRecord("django.request", logging.ERROR, __file__, 1, "Internal Server Error: %s", (req.path,), sys.exc_info())
            r.request = req
            return r
    avant = len(mail.outbox)
    h.emit(erreur()); h.emit(erreur())
    assert len(mail.outbox) == avant + 1                              # la même erreur ne repart pas tout de suite
    m = mail.outbox[-1]
    assert m.to == ["exploitation@exemple.cd"] and "ValueError" in m.subject and "POST /api/guichet/depots" in m.body
    assert "Kabila" not in m.subject + m.body and "0412-000318" not in m.subject + m.body and "1000000" not in m.body
    AlerteCourriel([], attendre=True).emit(erreur())
    assert len(mail.outbox) == avant + 1                              # sans destinataire : rien


def test_registre_des_sauvegardes(clients, settings):
    """Point bloquant B7 (registre T220) : le registre des sauvegardes et des essais de restauration se lit dans le Journal de sécurité (SA01),
    ne se modifie pas, et le contrôle du matin échoue quand la dernière sauvegarde a plus de 26 heures (Instr. BCC 36, art. 34)"""
    from django.core.management import call_command
    from django.core.management.base import CommandError
    from django.db import connection, transaction
    from noyau.bd import executer
    admin, caisse = clients["chef"], clients["caisse"]
    connecter(admin, "gmbuyi"); connecter(caisse, "engalula")
    assert caisse.get("/api/securite/sauvegardes").status_code == 403
    assert admin.get("/api/securite/sauvegardes").json() == {"derniereHeures": None, "lignes": []}
    with pytest.raises(CommandError, match="Aucune sauvegarde au registre"):
        call_command("controler_sauvegarde")
    executer("""insert into sauvegarde (le, nature, fichier, taille, empreinte, chiffree, hors_site, resultat, par)
                values (now() - interval '30 hours', 'sauvegarde', 'base-1.dump.gpg', 1000, 'abc', true, 'rclone', '218 tables', 'tâche du soir')""")
    with pytest.raises(CommandError, match="il y a 30 heures"):
        call_command("controler_sauvegarde")
    executer("insert into sauvegarde (nature, fichier, taille, empreinte, chiffree, resultat, par) values ('sauvegarde', 'base-2.dump.gpg', 1200, 'def', true, '218 tables', 'tâche du soir')")
    executer("insert into sauvegarde (nature, fichier, resultat, par) values ('restauration', 'base-2.dump.gpg', '217 tables restaurées, écritures équilibrées', 'essai')")
    call_command("controler_sauvegarde")
    r = admin.get("/api/securite/sauvegardes").json()
    assert r["derniereHeures"] == 0 and [x["natureLibelle"] for x in r["lignes"]] == ["Essai de restauration", "Sauvegarde", "Sauvegarde"]
    assert r["lignes"][1]["chiffree"] is True and r["lignes"][2]["horsSite"] == "rclone"
    with pytest.raises(Exception, match="se lit seulement"):
        with transaction.atomic():
            connection.cursor().execute("update sauvegarde set resultat = 'autre'")
    # L'alerte d'exploitation : refusée sans adresse ni relais, envoyée sinon
    from django.core import mail
    with pytest.raises(CommandError, match="Alerte non envoyée"):
        call_command("alerter", "essai")
    settings.ALERTE_COURRIELS, settings.EMAIL_HOST = ["exploitation@exemple.cd"], "smtp.exemple.cd"
    call_command("alerter", "Sauvegarde : ÉCHEC. pg_dump a échoué.")
    assert mail.outbox[-1].to == ["exploitation@exemple.cd"] and "pg_dump" in mail.outbox[-1].body


def test_lectures_a_volume_et_doublon(clients, journee, monkeypatch):
    """Point bloquant B13 (constats F22 et F23 ; registre T226) : les grandes lectures ne lisent plus membre par membre, le grand livre borne son détail,
    et la même opération envoyée deux fois au même instant reçoit une réponse 409, pas une erreur du serveur"""
    from django.db import connection
    from noyau import etats_compta
    from noyau.bd import executer
    chef, caisse, compta = clients["chef"], clients["caisse"], clients["compta"]
    caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000319-02"), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H)
    # Rapport des clients : la fiche réduite aux champs des rapports, en une requête ; registre des membres : deux requêtes
    def requetes(client, chemin):
        n = [0]
        def compter(execute, sql, params, many, context):
            n[0] += 1
            return execute(sql, params, many, context)
        with connection.execute_wrapper(compter):
            r = client.get(chemin, **H)
        assert r.status_code == 200, r.content
        return n[0], r.json()
    n, l = requetes(chef, "/api/rapports/clients")
    assert n < 20 and {"id", "numero", "statut", "nom", "dateVisa", "gestionnaireId"} <= set(l[0]) and "beneficiaires" not in l[0] and len(l) >= 3
    n, r = requetes(chef, "/api/clients/registre-membres")
    assert n < 25 and [m["numero"] for m in r["membres"]][:1] and all(m["partsLiberees"] >= 0 for m in r["membres"])
    n, _ = requetes(chef, "/api/conformite/cip?du=2026-01-01&au=2026-12-31")
    assert n < 30
    n, _ = requetes(chef, "/api/epargne/rapports/inactivite?date=2026-11-05&tous=true")
    assert n < 25
    # Rapport des comptes d'épargne : les soldes sans le détail, ou le détail borné
    sans = chef.get("/api/epargne/rapports/comptes?du=2026-01-01&au=2026-11-05&operations=false", **H).json()
    avec = chef.get("/api/epargne/rapports/comptes?du=2026-01-01&au=2026-11-05", **H).json()
    c = next(x for x in avec if x["compte"] == "0412-000319-02")
    assert c["operations"] and c["credits"] >= 1000000 and next(x for x in sans if x["compte"] == "0412-000319-02")["operations"] == []
    assert [(x["compte"], x["solde"]) for x in sans] == [(x["compte"], x["solde"]) for x in avec]
    monkeypatch.setattr(etats_compta, "LIGNES_MAX", 0)
    r = chef.get("/api/epargne/rapports/comptes?du=2026-01-01&au=2026-11-05", **H)
    assert r.status_code == 422 and "lignes au plus par édition" in r.json()["message"]
    # Grand livre : au-delà de la borne, il demande une période plus courte ou un compte ; la balance, elle, reste entière
    connecter(compta, "plumbala")                                       # les écritures de la reprise des soldes sont définitives (journée du 04/11 fermée)
    r = compta.get("/api/comptabilite/grand-livre?du=2026-01-01&au=2026-12-31&exercice=2026&type=global", **H)
    assert r.status_code == 422 and "Grand livre :" in r.json()["message"] and "0 lignes au plus par édition" in r.json()["message"]
    monkeypatch.undo()
    assert compta.get("/api/comptabilite/grand-livre?du=2026-01-01&au=2026-12-31&exercice=2026&type=global", **H).status_code == 200
    b = compta.get("/api/comptabilite/balance?du=2026-01-01&au=2026-12-31&exercice=2026&type=8", **H).json()
    assert b["equilibree"] and b["lignes"]
    # Doublon : une opération de même clé déjà en cours (ici posée à la main, non validée) : réponse 409 avec un message, et rien n'est écrit
    k = cle()
    executer("""insert into operation (institution_id, agence_id, journee_id, type, montant, devise, statut, cle_idempotence, saisi_par)
                select o.institution_id, o.agence_id, o.journee_id, 'depot', 1000000, 'CDF', 'saisie', %s, o.saisi_par from operation o order by o.id desc limit 1""", (k,))
    avant = ident("select count(*) from ecriture")
    r = caisse.post("/api/guichet/depots", {"cle": k, "compteId": C("0412-000319-02"), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H)
    assert r.status_code == 409 and "ne passe qu'une fois" in r.json()["message"] and ident("select count(*) from ecriture") == avant


def test_impressions_original_duplicata(clients, journee):
    """Point bloquant B12 (registre T215) : la première impression d'un reçu est l'original, les suivantes des duplicatas numérotés ; le journal
    garde qui a imprimé et quand, et se lit seulement (Instr. BCC 008, art. 16) ; imprimer demande le droit de lire le reçu"""
    from django.db import connection, transaction
    caisse, admin = clients["caisse"], clients["compta"]
    o = caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 1000000, "coupures": {"10000": 1}, "mandataire": ""}, **H).json()
    r = caisse.get(f"/api/operations/{o['id']}/recu", **H).json()
    assert r["entete"]["nom"] and r["agence"] == "Matete"
    # Le guichet de l'opération, comme le poste d'un reçu bancaire (registre T436)
    from noyau.bd import valeur
    assert r["guichet"] and r["guichet"] == valeur("select g.nom from session_caisse s join guichet g on g.id = s.guichet_id where s.id = %s", (o["sessionId"],))
    x1 = caisse.post("/api/impressions", {"document": "recu", "objet": o["id"]}, **H).json()
    x2 = caisse.post("/api/impressions", {"document": "recu", "objet": o["id"]}, **H).json()
    assert (x1["exemplaire"], x1["duplicata"], x2["exemplaire"], x2["duplicata"]) == (1, 0, 2, 1) and x2["par"] == "Esther Ngalula"
    assert caisse.post("/api/impressions", {"document": "inconnu", "objet": o["id"]}, **H).json()["message"] == "Document inconnu."
    assert caisse.post("/api/impressions", {"document": "recu", "objet": 999999}, **H).json()["message"] == "Document inconnu."
    connecter(admin, "gmbuyi")                                        # l'administrateur sécurité ne lit pas les reçus
    assert admin.post("/api/impressions", {"document": "recu", "objet": o["id"]}, **H).status_code == 403
    with pytest.raises(Exception, match="se lit seulement"):
        with transaction.atomic():
            connection.cursor().execute("delete from impression")
    assert ident("select count(*) from impression where document = 'recu' and objet = %s", (o["id"],)) == 2


def test_impressions_autres_documents(clients, journee):
    """Point bloquant B12, suite (registre T217) : relevé, accusé de réception d'une plainte, demande d'adhésion et lettre d'inactivité
    passent au journal des impressions comme le reçu ; l'en-tête des documents porte le numéro d'agrément (loi 22/069, art. 31, al. 3)"""
    caisse, chef, agent = clients["caisse"], clients["chef"], clients["agent"]
    e = caisse.get("/api/impressions/entete").json()
    assert e["nom"] and "agrement" in e and "plaintes" in e
    cid = C("0412-000318-02")
    r = agent.post("/api/epargne/releve/edition", {"compteId": cid, "du": "2020-01-01", "au": "2026-11-05"}, **H).json()
    assert [agent.post("/api/impressions", {"document": "releve", "objet": r["releveId"]}, **H).json()["exemplaire"] for _ in range(2)] == [1, 2]
    p = caisse.post("/api/plaintes", {"cle": cle(), "tiersId": T("0412-000318"), "canal": "personne", "provenance": "guichet", "nature": "retrait",
                                      "objet": "Attente au guichet"}, **H).json()
    assert caisse.post("/api/impressions", {"document": "accuse_plainte", "objet": p["id"]}, **H).json()["exemplaire"] == 1
    tid = T("0412-000318")
    assert chef.post("/api/impressions", {"document": "demande_adhesion", "objet": tid}, **H).json()["exemplaire"] == 1
    assert caisse.post("/api/impressions", {"document": "demande_adhesion", "objet": tid}, **H).status_code == 403   # le caissier ne vise pas les membres
    assert chef.post("/api/impressions", {"document": "lettre_inactivite", "objet": cid}, **H).json()["exemplaire"] == 1
    assert agent.post("/api/impressions", {"document": "releve", "objet": 999999}, **H).json()["message"] == "Document inconnu."


def test_bordereaux_cheque_virement(clients, journee):
    """Instr. BCC 40, art. 13 (registre T361) : le dépôt et l'encaissement du chèque, le virement et le prélèvement, le virement entre comptes
    donnent un bordereau au client, noté au journal des impressions comme le reçu ; refusé sans le droit et pour le membre d'une autre agence (registre T213)"""
    from django.db import connection
    chef, compta, agent = clients["chef"], clients["compta"], clients["agent"]
    ids = banque_usd(chef)
    cusd = C("0412-000318-01")
    noter = lambda c, doc, oid: c.post("/api/impressions", {"document": doc, "objet": oid}, **H)
    x = compta.post("/api/banque/cheques", {"cle": cle(), "date": "2026-11-05", "compteDepotId": cusd, "compteBancaireId": ids["R-USD-1"], "numeroCheque": "0007001",
                                            "tireur": "Kabeya Jean", "banqueTireur": "Equity", "montant": 40000, "deposant": "Kabeya Jean"}, **H).json()
    assert (x["compte"], x["traitePar"]) == ("0412-000318-01", "")
    e = chef.post(f"/api/banque/cheques/{x['id']}/encaisser", {"dateEncaissement": "2026-11-05"}, **H).json()
    assert e["traitePar"] and e["traitePar"] != e["saisiPar"]
    assert [noter(compta, "bordereau_cheque", x["id"]).json()["exemplaire"] for _ in range(2)] == [1, 2]
    assert noter(chef, "bordereau_encaissement", x["id"]).json()["exemplaire"] == 1      # l'encaissement a son propre original
    v = compta.post("/api/banque/virements", {"cle": cle(), "type": "virement_client", "date": "2026-11-05", "compteBancaireId": ids["R-USD-1"], "compteDepotId": cusd,
                                              "libelle": "Salaire", "montant": 30000,
                                              "donneurOrdre": {"nom": "Entreprise Lukaku SARL", "compte": "RAW-0001-USD", "identification": "Gombe, avenue du Port 4", "institution": "Rawbank"},
                                              "beneficiaire": {"nom": "Kalala Mbuyi Josée", "compte": "TMB-778-USD"}}, **H).json()
    assert noter(compta, "bordereau_banque", v["id"]).json()["exemplaire"] == 1
    comptes = lambda tid: compta.get(f"{OC}/comptes/{tid}", **H).json()
    k = next(c for c in comptes(T("0412-000318")) if c["devise"] == "CDF" and c["famille"] == "EPARGNE")
    r = next(c for c in comptes(T("0412-000319")) if c["devise"] == "CDF")
    w = compta.post(f"{OC}/compte-a-compte", {"cle": cle(), "onglet": "dav", "emetteurId": k["id"], "recepteurId": r["id"], "montant": 2000,
                                              "ordreClient": "Ordre de virement du 05/11/2026"}, **H).json()
    assert noter(compta, "bordereau_virement", w["id"]).json()["exemplaire"] == 1
    # Refus : sans le droit (l'agent de crédit n'a ni S59, ni S53, ni SE03, ni S116), puis le membre passé dans une autre agence
    for doc, oid in (("bordereau_cheque", x["id"]), ("bordereau_banque", v["id"]), ("bordereau_virement", w["id"])):
        assert "Droit manquant" in noter(agent, doc, oid).json()["message"]
    assert noter(compta, "bordereau_virement", 999999).json()["message"] == "Document inconnu."
    with connection.cursor() as cur:
        cur.execute("""insert into agence (institution_id, zone_id, code, nom, fuseau) select institution_id, zone_id, '0413', 'Témoin', fuseau from agence
                       where id = (select agence_id from tiers where id = %s) returning id""", (T("0412-000318"),))
        cur.execute("update tiers set agence_id = %s where id = %s", (cur.fetchone()[0], T("0412-000318")))
    for doc, oid in (("bordereau_cheque", x["id"]), ("bordereau_encaissement", x["id"]), ("bordereau_banque", v["id"]), ("bordereau_virement", w["id"])):
        rep = noter(compta, doc, oid)
        assert rep.status_code == 403 and rep.json()["message"] == "Ce membre relève d'une autre agence.", doc


def test_contrat_deux_originaux_puis_copies(clients, journee):
    """Code civil, livre III, art. 207 : le contrat de prêt se fait en deux originaux ; au-delà, chaque impression est une copie, notée au journal.
    Instr. BCC 40, art. 14 : le contrat donne les coordonnées de l'Unité de traitement des plaintes (Information société ; registres T215, T216)"""
    from noyau.bd import executer
    chef = clients["chef"]
    cid = credit_vise(clients)
    executer("update institution set plaintes_contact = 'Unité centrale des plaintes, tél. +243 810 000 111'")
    assert chef.get(f"/api/credit/credits/{cid}/contrat", **H).json()["entete"]["plaintes"].startswith("Unité centrale")
    n = [chef.post("/api/impressions", {"document": "contrat_pret", "objet": cid}, **H).json()["exemplaire"] for _ in range(3)]
    assert n == [1, 2, 3]                                             # l'écran écrit ORIGINAL 1 sur 2, ORIGINAL 2 sur 2, COPIE n° 1
    assert chef.post("/api/impressions", {"document": "reconnaissance_dette", "objet": cid}, **H).json()["exemplaire"] == 1
    s = chef.get("/api/societe", **H).json()
    assert s["institution"]["plaintesContact"].startswith("Unité centrale")


def test_numero_ecriture_sans_trou(clients, journee):
    """Audit du 21/11/2026, constat F9 (registre T228) : le numéro d'écriture suit un compteur par journal et par exercice, avancé dans la transaction
    de l'écriture ; une opération refusée après la prise du numéro ne laisse pas de trou (PCCI § 3.3 et 3.4)"""
    from noyau.bd import executer
    caisse = clients["caisse"]
    suffixes = lambda code: [int(n.rsplit("-", 1)[1]) for (n,) in lignes_bd("""select e.numero from ecriture e join journal j on j.id = e.journal_id
                                                                              where j.code = %s and e.numero like %s order by e.id""", (code, f"{code}-2026-%"))]
    depot = lambda: caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 500000, "coupures": {"5000": 1}, "mandataire": ""}, **H)
    assert depot().status_code == 200
    avant = suffixes("CA")
    executer("update schema_comptable set valide_par = null where type_evenement = 'depot'")     # refus après la prise du numéro
    r = depot(); assert r.status_code == 422 and "non validé" in r.json()["message"]
    executer("update schema_comptable set valide_par = (select id from utilisateur where login = 'jpmukendi') where type_evenement = 'depot'")
    assert depot().status_code == 200 and depot().status_code == 200
    apres = suffixes("CA")
    assert apres == avant + [avant[-1] + 1, avant[-1] + 2]                              # pas de trou après le refus
    assert suffixes("AN") == [1]                                                        # chaque journal a sa suite
    assert ident("""select d.compteur_ecriture from journal_detail d join journal j on j.id = d.journal_id where j.code = 'CA' and d.annee = 2026""") == apres[-1]


def test_adresse_du_poste(settings, rf):
    """Audit du 21/11/2026, constat F19 (registre T229) : l'adresse du poste se lit du côté des relais de confiance, pas du côté que le poste écrit"""
    from noyau.securite import adresse
    r = rf.get("/api/session", HTTP_X_FORWARDED_FOR="1.2.3.4, 41.243.0.7, 35.191.0.1", REMOTE_ADDR="169.254.1.1")
    settings.RELAIS_DE_CONFIANCE = None; assert adresse(r) == "1.2.3.4"            # non réglé : comme avant
    settings.RELAIS_DE_CONFIANCE = 2; assert adresse(r) == "41.243.0.7"            # deux relais : l'adresse vue par le premier
    settings.RELAIS_DE_CONFIANCE = 1; assert adresse(r) == "35.191.0.1"
    settings.RELAIS_DE_CONFIANCE = 5; assert adresse(r) == "1.2.3.4"               # plus de relais que d'adresses : la plus ancienne
    settings.RELAIS_DE_CONFIANCE = 0; assert adresse(r) == "169.254.1.1"           # aucun relais : l'adresse de la connexion
    settings.RELAIS_DE_CONFIANCE = 2; assert adresse(rf.get("/api/session", REMOTE_ADDR="10.0.0.9")) == "10.0.0.9"


def deplacer_dans_une_autre_agence(k: int) -> None:
    """Le membre et ses comptes passent dans une agence témoin : les utilisateurs de la première agence ne doivent plus rien voir de lui"""
    from django.db import connection
    with connection.cursor() as cur:
        cur.execute("""insert into agence (institution_id, zone_id, code, nom, fuseau) select institution_id, zone_id, '0413', 'Témoin', fuseau from agence
                       where id = (select agence_id from tiers where id = %s) returning id""", (k,))
        b = cur.fetchone()[0]
        cur.execute("update tiers set agence_id = %s where id = %s", (b, k))
        cur.execute("update compte_depot set agence_id = %s where tiers_id = %s", (b, k))


def test_cloisonnement_du_credit(clients, journee):
    """Essai en charge du 26/11/2026 (registres T213 et T230) : le portefeuille, l'état des crédits, les crédits en retard et la liste des demandes
    montraient les crédits de toutes les agences ; chacun ne rend plus que les crédits des membres de l'agence de l'utilisateur"""
    from django.db import connection
    chef, agent = clients["chef"], clients["agent"]
    cid = credit_debloque(clients, journee)
    k = T("0412-000318")
    with connection.cursor() as cur:                                     # une échéance déjà passée : le crédit est en retard
        cur.execute("update echeance set date_due = (date_due - interval '2 months')::date where credit_id = %s", (cid,))
    lectures = {"portefeuille": lambda: chef.get("/api/credit/portefeuille?mode=periode&du=2026-01-01&au=2026-11-05", **H),
                "état": lambda: chef.get("/api/credit/etat?mode=periode&du=2026-01-01&au=2026-11-05", **H),
                "retards": lambda: agent.get("/api/credit/litigieux/retards", **H),
                "demandes": lambda: agent.get("/api/credit/dossiers?statut=mise_en_place", **H)}
    for nom, lire in lectures.items():                                   # son agence : le crédit de Kalala y est
        r = lire(); assert r.status_code == 200 and "0412-000318" in r.content.decode() or "Kalala" in r.content.decode(), (nom, r.content[:200])
    deplacer_dans_une_autre_agence(k)
    for nom, lire in lectures.items():                                   # une autre agence : plus rien de lui
        r = lire(); assert r.status_code == 200, (nom, r.content[:200])
        assert "0412-000318" not in r.content.decode() and "Kalala" not in r.content.decode(), nom


def test_cloisonnement_des_credits_a_debloquer(clients, journee):
    """La liste des crédits à débloquer (S75) ne rend que les crédits des membres de son agence (registres T213 et T230)"""
    caisse = clients["caisse"]
    cid = credit_vise(clients)
    assert [x["id"] for x in caisse.get("/api/credit/deblocage", **H).json()] == [cid]
    deplacer_dans_une_autre_agence(T("0412-000318"))
    assert caisse.get("/api/credit/deblocage", **H).json() == []


def test_journal_des_ecritures_en_une_lecture(clients, journee):
    """Essai en charge (registre T230) : le journal d'une journée rend ses écritures avec leurs lignes, équilibrées, sans une requête par écriture"""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    caisse, compta = clients["caisse"], clients["compta"]            # le droit des journaux comptables (S115)
    for _ in range(3):
        assert caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": C("0412-000318-02"), "montant": 500000, "coupures": {"5000": 1}, "mandataire": ""}, **H).status_code == 200
    with CaptureQueriesContext(connection) as q:
        r = compta.get(f"/api/etats/journal?journee={journee[0]['id']}", **H)
    j = r.json()
    assert r.status_code == 200 and len(j) == 3 and all(len(e["lignes"]) == 2 for e in j)
    assert all(sum(l["montantCdf"] if l["sens"] == "D" else -l["montantCdf"] for l in e["lignes"]) == 0 for e in j)
    assert len(q) < 25, len(q)                                            # ne grandit pas avec le nombre d'écritures


def test_consolidation_du_reseau(clients, journee):
    """Consolidation d'un réseau par sa faîtière (loi 002/2002, art. 65 ; Instr. BCC 0011, art. 47 ; PCCI § 10.3 ; registre T235). Chaque institution
    marque « Réseau » les comptes de ses opérations avec le réseau et exporte sa balance ; la faîtière importe les balances, les additionne compte du
    PCCI par compte du PCCI et retire les comptes marqués. Les comptes réciproques doivent s'accorder : sinon l'écart est montré, sans états consolidés."""
    from noyau.bd import executer
    compta, caisse = clients["compta"], clients["caisse"]
    CO, EF, jour = "/api/comptabilite/consolidation", "/api/comptabilite/etats-financiers", {"au": "2026-11-05"}
    def refus(r):
        assert r.status_code == 422, r.content; return r.json()["message"]
    # 1. Sans faîtière déclarée, pas d'onglet « Réseau » ; une affiliée exporte sa balance, elle ne consolide pas
    assert compta.get(f"{EF}/contexte", **H).json()["reseau"] is False
    executer("update institution set faitiere_affiliation = 'COOCEC Kinshasa'")
    assert compta.get(f"{EF}/contexte", **H).json()["reseau"] is True
    assert compta.get(CO, jour, **H).json() == {"faitiere": False, "sigle": "CTJ", "affiliation": "COOCEC Kinshasa"}
    assert "faîtière du réseau" in refus(compta.post(f"{CO}/import", {**jour, "contenu": "x"}, **H))
    assert caisse.post(f"{CO}/import", {**jour, "contenu": "x"}, **H).status_code == 403
    # 2. L'attribut « Appartenance au réseau » (PCCI § 10.3) sur les comptes de l'institution qui tiennent ces opérations
    for parent, suite, lib in (("5622", "0001", "COOPEC Bolingo, compte à vue"), ("704", "00001", "Intérêts reçus de la COOPEC Bolingo")):
        l = compta.post("/api/plan-comptes", {"parent": parent, "suite": suite, "libelle": lib, "ouvert": True, "saisissable": True, "reseau": True}, **H)
        assert l.status_code == 200, l.content
    plan = {c["numero"]: c for c in l.json()["comptes"]}
    assert (plan["56220001"]["reseau"], plan["70400001"]["reseau"], plan["5622"]["reseau"]) == (True, True, False)
    od = next(j["id"] for j in compta.get(f"{OC}/contexte", **H).json()["journaux"] if j["code"] == "OD")
    e = None
    for compte, sens, m in (("46100000", "debit", 13_000_000), ("56220001", "credit", 10_000_000), ("70400001", "credit", 3_000_000)):
        e = compta.post("/api/comptabilite/ecritures/lignes", {"journalId": od, "periode": "11/2026", "jour": 5, "libelle": "Dépôt et intérêts, COOPEC Bolingo", "compte": compte, sens: m}, **H).json()
    viser_valider(clients, e["id"])
    comptabiliser_journee(clients, journee)
    # 3. Le fichier de balance : en-tête, une ligne par compte, la colonne Réseau, les totaux
    assert "Date d'arrêté" in refus(compta.get(f"{CO}/export", **H))
    x = compta.get(f"{CO}/export", jour, **H).json()
    lg = x["contenu"].split("\r\n")
    assert x["nom"] == "balance-consolidation-CTJ-2026-11-05.csv" and lg[:3] == ["Exofina;balance pour consolidation;4", "Institution;CTJ;COOPEC Tujenge;", "Arrêté;2026-11-05"]
    # ce que la balance ne dit pas (normes sur une base consolidée, Instr. BCC 002, art. 2 ; cotisation sur l'actif productif, Instr. BCC 0011, art. 37)
    # version 3 : dépôts de garantie sous convention de fusion de compte, avoirs non congolais, plus gros avoir chez un correspondant (Instr. BCC 002, art. 15, 28, 29 ; T318) ;
    # version 4 : crédits sur ressources affectées, plus gros risque sans eux (loi 002/2002, art. 60, al. 2)
    assert [l.split(";")[0] for l in lg[5:15]] == ["Crédits et engagements aux apparentés", "Plus gros risque sur un seul membre", "Décote des dettes subordonnées",
                                                   "Encaisse couverte par une assurance", "Actif productif moyen", "Dépôts de garantie sous convention de fusion de compte",
                                                   "Avoirs chez des correspondants non congolais", "Plus gros avoir chez un correspondant hors réseau",
                                                   "Crédits sur ressources affectées", "Plus gros risque sur un seul membre, hors ressources affectées"]
    assert lg[9] == "Actif productif moyen;0.00"                                    # il ne se calcule qu'à la fin de l'exercice
    tete = lg.index("Compte;PCCI;Libellé;Débit;Crédit;Réseau")
    assert all(l.startswith("Position de change;") for l in lg[15:tete]) and any(l.startswith("Position de change;USD;") for l in lg[15:tete])
    assert lg[-2].startswith("Total;;;") and lg[-1] == ""
    assert "56220001;5622;COOPEC Bolingo, compte à vue;0.00;100000.00;O" in lg and "70400001;7040;Intérêts reçus de la COOPEC Bolingo;0.00;30000.00;O" in lg
    assert all(l.endswith(";N") for l in lg[tete + 1:-2] if not l.startswith(("56220001", "70400001")))
    # 4. La faîtière : sa balance se lit dans ses livres ; elle importe celle de chaque affiliée
    executer("update institution set profil = 'faitiere'")
    dec = lambda v: f"{v // 100}.{v % 100:02d}"
    def fichier(sigle, nom, lignes, resultat=0, arrete="2026-11-05", version="4", apparentes=0, plus_gros=0, couverte=0, productif=0, change=(), fusion=0, etrangers=0, corresp=0,
                affectees=0, plus_gros_hors=None):
        corps = [f"{c};{p};{l};{dec(d)};{k and dec(k) or '0.00'};{r}" for c, p, l, d, k, r in lignes]
        return "\r\n".join([f"Exofina;balance pour consolidation;{version}", f"Institution;{sigle};{nom};A-{sigle}", f"Arrêté;{arrete}", f"Résultat en formation;{dec(resultat)}",
                            "Résultats antérieurs non clôturés;0.00", f"Crédits et engagements aux apparentés;{dec(apparentes)}", f"Plus gros risque sur un seul membre;{dec(plus_gros)}",
                            "Décote des dettes subordonnées;0.00", f"Encaisse couverte par une assurance;{dec(couverte)}", f"Actif productif moyen;{dec(productif)}",
                            f"Dépôts de garantie sous convention de fusion de compte;{dec(fusion)}", f"Avoirs chez des correspondants non congolais;{dec(etrangers)}",
                            f"Plus gros avoir chez un correspondant hors réseau;{dec(corresp)}", f"Crédits sur ressources affectées;{dec(affectees)}",
                            f"Plus gros risque sur un seul membre, hors ressources affectées;{dec(plus_gros if plus_gros_hors is None else plus_gros_hors)}",
                            *[f"Position de change;{dv};{pos};{vol}" for dv, pos, vol in change], "Compte;PCCI;Libellé;Débit;Crédit;Réseau", *corps,
                            f"Total;;;{dec(sum(z[3] for z in lignes))};{dec(sum(z[4] for z in lignes))};{len(lignes)}", ""])
    bolingo = [("57000001", "570", "Caisse", 25_000_000, 0, "N"), ("56000001", "5600", "COOCEC, compte à vue", 10_000_000, 0, "O"),
               ("33000001", "330", "Épargne des membres", 0, 30_000_000, "N"), ("71000001", "710", "Intérêts sur crédits", 0, 8_000_000, "N"),
               ("60410001", "6041", "Intérêts payés à la COOCEC", 3_000_000, 0, "O"),
               ("00120001", "0012", "Cautions données", 2_000_000, 0, "N"), ("09000001", "090", "Compte général des engagements donnés", 0, 2_000_000, "N")]
    bol = fichier("BOL", "COOPEC Bolingo", bolingo, 5_000_000, apparentes=400_000, plus_gros=900_000_000, change=(("USD", "-1500.00", "9000.00"), ("EUR", "250.00", "250.00")))
    imp = lambda contenu, q=jour: compta.post(f"{CO}/import", {**q, "contenu": contenu}, **H)
    assert "faîtière elle-même" in refus(imp(x["contenu"]))
    assert "pas une balance pour consolidation" in refus(imp("Compte;Débit;Crédit\r\n570;1;1\r\n" * 4))
    assert "ligne des totaux manque" in refus(imp("\r\n".join(bol.split("\r\n")[:-2])))                              # fichier coupé
    assert "totaux ne correspondent pas" in refus(imp(bol.replace("250000.00", "260000.00", 1)))                     # ligne modifiée
    assert "n'est pas équilibrée" in refus(imp(fichier("BOL", "COOPEC Bolingo", bolingo, 4_000_000)))
    assert "pas à la date demandée" in refus(imp(fichier("BOL", "COOPEC Bolingo", bolingo, 5_000_000, "2026-10-31")))
    assert "aucun compte du PCCI" in refus(imp(fichier("BOL", "COOPEC Bolingo", [("49000001", "4900", "x", 1, 0, "N"), ("57000001", "570", "Caisse", 0, 1, "N")])))
    assert "en double" in refus(imp(fichier("BOL", "COOPEC Bolingo", [("57000001", "570", "Caisse", 1, 0, "N"), ("57000001", "570", "Caisse", 0, 1, "N")])))
    assert "montant illisible" in refus(imp(bol.replace("250000.00", "=1+1", 1)))
    assert "autre version du logiciel" in refus(imp(fichier("BOL", "COOPEC Bolingo", bolingo, 5_000_000, version="3")))
    assert "pas une balance pour consolidation" in refus(imp(bol.replace("Actif productif moyen", "Actif moyen")))
    assert "position de change illisible" in refus(imp(bol.replace("Position de change;EUR", "Position de change;USD")))       # devise en double
    assert "position de change illisible" in refus(imp(bol.replace("Position de change;EUR", "Position de change;CDF")))
    r = imp(bol)
    assert r.status_code == 200, r.content
    r = r.json()
    assert [(b["sigle"], b["propre"], b["reseauDebit"], b["reseauCredit"]) for b in r["balances"]] == [("CTJ", True, 0, 13_000_000), ("BOL", False, 13_000_000, 0)]
    assert (r["balances"][1]["debit"], r["balances"][1]["credit"], r["balances"][1]["agrement"], r["balances"][1]["importePar"]) == (40_000_000, 40_000_000, "A-BOL", "Patrick Lumbala")
    assert [(z["compte"], z["debit"], z["credit"]) for z in r["retire"]] == [("5600", 10_000_000, 0), ("5622", 0, 10_000_000), ("6041", 3_000_000, 0), ("7040", 0, 3_000_000)]
    assert (r["ecart"], r["accord"]) == ({"bilan": 0, "gestion": 0, "horsBilan": 0}, True)
    # 5. Les états consolidés : la somme des deux institutions, moins ce qu'elles se doivent et se facturent
    q = {"du": "2026-01-01", "au": "2026-11-05", "exercice": 2026}
    seul, res = compta.get(f"{EF}/bilan", q, **H).json(), compta.get(f"{EF}/resultat", {**q, "sansVidage": True}, **H).json()
    b, cr = r["etats"]["bilan"], r["etats"]["resultat"]
    assert b["equilibre"] and b["totalActif"]["n"] == b["totalPassif"]["n"] == seul["totalActif"]["n"] + 25_000_000          # la caisse de l'affiliée ; son dépôt à la faîtière est retiré
    poste = lambda etat, cote, lib: next(z for z in etat[cote] if z["libelle"].startswith(lib))
    assert poste(b, "passif", "Dettes envers la clientèle")["n"] == poste(seul, "passif", "Dettes envers la clientèle")["n"] + 30_000_000
    assert poste(b, "passif", "Banques, organe faîtier")["n"] == poste(seul, "passif", "Banques, organe faîtier")["n"] - 10_000_000   # le compte de l'affiliée chez la faîtière
    comptes = [c["compte"] for cote in ("actif", "passif") for z in b[cote] for c in z["comptes"]]
    assert "5600" not in comptes and "5622" not in comptes and "570" in comptes                                              # au niveau des comptes du PCCI
    ligne = lambda etat, lib: next(z for z in etat["lignes"] if z["libelle"].startswith(lib))
    assert ligne(cr, "Résultat net")["n"] == ligne(res, "Résultat net")["n"] + 5_000_000
    assert ligne(cr, "Produits sur Opérations avec l'organe")["n"] == ligne(res, "Produits sur Opérations avec l'organe")["n"] - 3_000_000
    assert ligne(cr, "Charges sur Opérations avec l'organe")["n"] == ligne(res, "Charges sur Opérations avec l'organe")["n"]   # la charge de l'affiliée est retirée
    assert ligne(cr, "Produits sur Opérations avec la clientèle")["n"] == ligne(res, "Produits sur Opérations avec la clientèle")["n"] + 8_000_000
    # une nouvelle balance de la même affiliée remplace la précédente
    assert len(imp(bol).json()["balances"]) == 2
    # 6. Des comptes réciproques qui ne s'accordent pas : l'écart est montré, les états consolidés ne s'établissent pas
    kin = fichier("KIN", "COOPEC Kintambo", [("57000001", "570", "Caisse", 4_000_000, 0, "N"), ("56000001", "5600", "COOCEC, compte à vue", 4_000_000, 0, "O"),
                                              ("33000001", "330", "Épargne des membres", 0, 8_000_000, "N")])
    r = imp(kin).json()
    assert (len(r["balances"]), r["ecart"], r["accord"], r["etats"], r["normes"]) == (3, {"bilan": 4_000_000, "gestion": 0, "horsBilan": 0}, False, None, None)
    kid = next(z["id"] for z in r["balances"] if z["sigle"] == "KIN")
    assert "introuvable" in refus(compta.post(f"{CO}/0/retrait", jour, **H))
    r = compta.post(f"{CO}/{kid}/retrait", jour, **H).json()
    assert (len(r["balances"]), r["accord"], r["etats"] is not None) == (2, True, True)
    # la faîtière seule, sans balance d'affiliée : rien à consolider
    r = compta.get(CO, {"au": "2026-10-31"}, **H).json()
    assert (len(r["balances"]), r["etats"]) == (1, None)
    # 6 bis. Hors bilan consolidé, normes sur une base consolidée (Instr. BCC 002, art. 2), états du rapport annuel (Instr. BCC 0011, art. 47) ; registre T237
    import math
    r = compta.get(CO, jour, **H).json()
    donnes = lambda e: next(z for z in e["postes"] if z["code"] == "00")["n"]
    assert donnes(r["etats"]["horsBilan"]) == donnes(compta.get(f"{EF}/hors-bilan", q, **H).json()) + 2_000_000
    seules = compta.get("/api/comptabilite/normes-prudentielles", {"date": "2026-11-05"}, **H).json()
    nc, ns = {z["code"]: z for z in r["normes"]["normes"]}, {z["code"]: z for z in seules["normes"]}
    # ressources stables et immobilisations : sur les livres de chaque institution, pas sur la base consolidée (Instr. BCC 002, art. 31 et 36 ;
    # Instr. BCC 005, art. 4, al. 3 ; registre T322)
    assert ("ressources" in nc, "immobilisations" in nc, "ressources" in ns, "immobilisations" in ns) == (False, False, True, True)
    assert "capital" not in nc and r["normes"]["depots"] == seules["depots"] + 30_000_000
    # liquidité : la caisse de l'affiliée s'ajoute ; les comptes que les deux institutions tiennent l'une chez l'autre sont retirés ; le compte LORI créditeur
    # de la faîtière (5622) ne vient pas en moins de ses disponibilités (Instr. BCC 002, art. 17 ; registre T319)
    assert (nc["liquidite"]["numerateur"], nc["liquidite"]["denominateur"]) == (ns["liquidite"]["numerateur"] + 25_000_000, ns["liquidite"]["denominateur"] + 30_000_000)
    # ce que la balance ne dit pas vient des fichiers : les apparentés s'additionnent, le plus gros risque est le plus gros de ceux déclarés, les positions de change s'additionnent
    assert nc["apparentes"]["numerateur"] == ns["apparentes"]["numerateur"] + 400_000 and nc["division"]["numerateur"] == 900_000_000
    assert nc["change_USD"]["numerateur"] == ns["change_USD"]["numerateur"] - 150_000 and nc["change_EUR"]["numerateur"] == 25_000
    assert nc["correspondants"]["numerateur"] == ns["correspondants"]["numerateur"] and nc["connexes"]["ratio"] is None
    # l'encaisse d'une affiliée assurée pèse 0 % au lieu de 20 % (art. 15)
    avant = nc["solvabilite"]["denominateur"]
    r = imp(fichier("BOL", "COOPEC Bolingo", bolingo, 5_000_000, couverte=25_000_000)).json()
    assert next(z for z in r["normes"]["normes"] if z["code"] == "solvabilite")["denominateur"] == avant - 5_000_000
    # art. 15 : dépôts de garantie sous convention de fusion déduits, avoirs chez une banque non congolaise à 100 % ; art. 29, al. 2 : le plus gros avoir déclaré (T318)
    r2 = imp(fichier("BOL", "COOPEC Bolingo", bolingo, 5_000_000, couverte=25_000_000, fusion=2_000_000, etrangers=4_000_000, corresp=900_000_000)).json()
    n2 = {z["code"]: z for z in r2["normes"]["normes"]}
    assert n2["solvabilite"]["denominateur"] == avant - 5_000_000 - 2_000_000 + 3_000_000 and n2["correspondants"]["numerateur"] == 900_000_000
    # Conformité F3 (V044-6) : les crédits sur ressources affectées s'additionnent et sortent des risques du 5° ; le plus gros risque du 6° est celui
    # que chaque institution déclare sans eux ; l'art. 29 garde le plus gros risque entier (loi 002/2002, art. 60, al. 2)
    assert nc["division_depots"]["numerateur"] == 900_000_000
    n3 = {z["code"]: z for z in imp(fichier("BOL", "COOPEC Bolingo", bolingo, 5_000_000, apparentes=400_000, plus_gros=900_000_000, affectees=5_000_000,
                                           plus_gros_hors=1_000_000)).json()["normes"]["normes"]}
    assert (n3["risques"]["numerateur"], n3["division"]["numerateur"]) == (nc["risques"]["numerateur"] - 5_000_000, 900_000_000)
    assert n3["division_depots"]["numerateur"] == max(1_000_000, ns["division_depots"]["numerateur"])
    executer("update consolidation_balance set memo = memo - 'affectees' - 'plusGrosHorsAffectees'")      # balance enregistrée avant la version 4
    n4 = {z["code"]: z for z in compta.get(CO, jour, **H).json()["normes"]["normes"]}
    assert (n4["risques"]["numerateur"], n4["division_depots"]["numerateur"]) == (nc["risques"]["numerateur"], 900_000_000)
    # Reprise C1 (T392) : une balance enregistrée avant la version 3 n'a pas le plus gros avoir chez un correspondant ; il se lit sur ses lignes 53 et 56 hors réseau
    executer("""update consolidation_balance set lignes = lignes || '[{"compte": "56010001", "pcci": "5601", "libelle": "Rawbank", "debit": 950000000, "credit": 0, "reseau": false}]'::jsonb""")
    assert {z["code"]: z for z in compta.get(CO, jour, **H).json()["normes"]["normes"]}["correspondants"]["numerateur"] == nc["correspondants"]["numerateur"]   # version 3 : le memo déclaré
    executer("update consolidation_balance set memo = memo - 'correspondant' - 'depotsFusion' - 'avoirsEtrangers'")       # version 2
    assert {z["code"]: z for z in compta.get(CO, jour, **H).json()["normes"]["normes"]}["correspondants"]["numerateur"] == 950_000_000
    ra = r["rapport"]
    assert [z["libelle"] for z in ra["depots"]] == ["Epargnes et comptes ordinaires", "Comptes sur livrets", "Dépôts à terme", "Dépôts à régime spécial",
                                                    "Autres comptes de la clientèle ou des membres", "TOTAL"]
    assert [z["libelle"] for z in ra["credits"]] == ["Crédits à long terme", "Crédits à moyen terme", "Crédits à court terme", "Créances litigieuses ou en retard", "TOTAL"]
    assert [z["libelle"] for z in ra["placements"]] == ["Comptes NOSTRI et prêts à terme", "Titres à court terme", "Titres de participation", "TOTAL"]
    for nom in ("depots", "credits", "placements"):
        assert all(ra[nom][-1][k] == sum(z[k] for z in ra[nom][:-1]) for k in ("debut", "fin", "interets"))
        for z in ra[nom]:
            den = z["debut"] + z["fin"]
            assert z["moyen"] == den // 2 and z["taux"] == (math.floor(z["interets"] / den * 20000 + 0.5) / 100 if den > 0 else None)
    assert (ra["depots"][-1]["fin"], ra["placements"][0]["interets"]) == (seules["depots"], 3_000_000)     # les dépôts des membres ; les intérêts reçus de l'affiliée (compte 704)
    # 6 ter. Cotisations des assujettis (Instr. BCC 0011, art. 29, 31 et 37) : à la fin de l'exercice seulement
    assert r["cotisations"] is None
    fin = {"au": "2026-12-31"}
    bol31 = fichier("BOL", "COOPEC Bolingo", [("57000001", "570", "Caisse", 6_000_000, 0, "N"), ("32000001", "320", "Crédits de trésorerie", 20_000_000, 0, "N"),
                                               ("38000001", "380", "Provisions sur créances en retard", 0, 1_000_000, "N"), ("56000001", "5600", "COOCEC, compte à vue", 10_000_000, 0, "O"),
                                               ("33000001", "330", "Épargne des membres", 0, 38_000_000, "N"), ("60410001", "6041", "Intérêts payés à la COOCEC", 3_000_000, 0, "O")],
                    -3_000_000, "2026-12-31", productif=12_000_000)
    r = imp(bol31, fin)
    assert r.status_code == 200, r.content
    r = r.json()
    co, actif = r["cotisations"], r["etats"]["bilan"]["totalActif"]["n"]
    assert (co["exercice"], co["echeance"], co["securite"], co["generale"]) == (2026, "2027-06-30", 190_000, 720_000)
    # 1 % de l'encours de crédit net (20 000 000 moins 1 000 000 de provisions) ; 6 % de l'actif productif moyen
    assert co["lignes"] == [{"sigle": "BOL", "denomination": "COOPEC Bolingo", "encoursNet": 19_000_000, "securite": 190_000, "actifProductif": 12_000_000, "generale": 720_000}]
    assert co["fonds"] == {"dotation": 0, "actifReseau": actif, "plafond": (actif + 5) // 10, "obligatoire": True}
    from noyau import consolidation as conso
    from datetime import date as jour_
    vide = {"apparentes": 0, "plusGros": 0, "decote": 0, "caisseCouverte": 0, "actifProductif": 0, "positions": {}}
    # V030-3 : le 1720, fonds de garantie « Décès », n'est pas le fonds de sécurité ; un autre sous-compte du 172 en est (PCCI, compte 172 ; T369)
    bs = [{"propre": True, "sigle": "F", "denomination": "F", "memo": vide, "lignes": [{"pcci": "1720", "debit": 0, "credit": 400, "reseau": False},
                                                                                      {"pcci": "172", "debit": 0, "credit": 150, "reseau": False}]},
          {"propre": False, "sigle": "A", "denomination": "A", "memo": {**vide, "actifProductif": 1_049}, "lignes": [{"pcci": "320", "debit": 1_050, "credit": 0, "reseau": False}]}]
    x = conso.cotisations(bs, 1_000, jour_(2026, 12, 31))
    assert x["fonds"] == {"dotation": 150, "actifReseau": 1_000, "plafond": 100, "obligatoire": False}          # art. 31 : au-delà de 10 % de l'actif du réseau
    assert (x["lignes"][0]["securite"], x["lignes"][0]["generale"]) == (11, 63) and conso.cotisations(bs, 1_000, jour_(2026, 11, 30)) is None
    # l'actif productif moyen de l'institution : moyenne des douze fins de mois de l'exercice (art. 37)
    lg = compta.get(f"{CO}/export", fin, **H).json()["contenu"].split("\r\n")
    tete = lg.index("Compte;PCCI;Libellé;Débit;Crédit;Réseau")
    cent = lambda t: round(float(t) * 100)
    productif = sum(max(cent(c[3]) - cent(c[4]), 0) for c in (l.split(";") for l in lg[tete + 1:-2]) if c[0].startswith(("30", "31", "32", "530", "560")))
    assert lg[9] == f"Actif productif moyen;{dec((2 * productif + 6) // 12)}"          # ici, deux fins de mois portent les soldes de novembre
    vraies, appels = conso.ef.soldes, []
    def fausses(u_, au_, ex_, vidage):
        appels.append(au_.isoformat())
        return {"32000001": 1_200 * au_.month, "38000001": -50, "56010001": 100, "56220001": -900, "39000001": 77}, 0, 0
    conso.ef.soldes = fausses
    try:
        assert conso.actif_productif({}, jour_(2026, 11, 30)) == 0 and appels == []
        assert conso.actif_productif({}, jour_(2026, 12, 31)) == 7_900                # crédits sains et dépôts placés ; ni provisions, ni créances en retard, ni comptes créditeurs
        assert appels == ["2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30", "2026-05-31", "2026-06-30", "2026-07-31", "2026-08-31", "2026-09-30", "2026-10-31", "2026-11-30", "2026-12-31"]
    finally:
        conso.ef.soldes = vraies
    # 7. L'auditeur, en lecture seule, lit la consolidation ; importer et retirer demandent le droit des Clôtures (registres T209 et T235)
    executer("update utilisateur_profil set profil_id = (select id from profil where code = 'auditeur') where utilisateur_id = (select id from utilisateur where login = 'bkasongo')")
    audit = Client(); connecter(audit, "bkasongo")
    r = audit.get(CO, jour, **H)
    assert r.status_code == 200 and r.json()["accord"] is True and r.json()["etats"] is not None
    assert audit.get(f"{CO}/export", jour, **H).status_code == 200
    assert (audit.post(f"{CO}/import", {**jour, "contenu": bol}, **H).status_code, audit.post(f"{CO}/{kid}/retrait", jour, **H).status_code) == (403, 403)


def test_porte_entree(clients, settings):
    """Demande du porteur du 27/11/2026 (registre T241) : la page de connexion, porte d'entrée, face aux cinq façons de l'ouvrir.
    1. Essayer encore et encore : blocage après cinq refus pour un identifiant (vingt pour une adresse), et 300 requêtes par minute au plus.
    2. Écouter ce que la page répond : une seule phrase pour toutes les erreurs, même blocage pour un identifiant qui n'existe pas.
    3. Contourner le contrôle : le serveur vérifie la session à chaque demande ; sans elle, aucune adresse de l'API ne rend de donnée.
    4. Voler la base : les mots de passe n'y sont que des empreintes salées, jamais le mot de passe.
    5. Garder la porte ouverte : la connexion expire (8 heures, inactivité, déconnexion), et un compte désactivé perd sa session à l'instant."""
    import re
    from noyau.api import api
    from noyau.bd import executer, valeur
    chef = clients["chef"]; connecter(chef, "gmbuyi")
    ag = chef.get("/api/gestion-utilisateurs", **H).json()["agences"][0]["id"]
    for login, port in (("pessai", "777"), ("pdouble", "778")):
        r = chef.post("/api/gestion-utilisateurs", {"nom": f"Essai {login}", "agenceId": ag, "login": login, "motDePasse": "secret-1", "confirmation": "secret-1",
                                                    "portable": f"+243 810 000 {port}"}, **H)
        assert r.status_code == 200, r.content
    settings.SANS_MOT_DE_PASSE = False
    poste = lambda ip: Client(REMOTE_ADDR=ip)
    ouvrir = lambda c, login, mdp=None: c.post("/api/session", {"login": login, **({"motDePasse": mdp} if mdp is not None else {})}, **H)
    MESSAGE = "Nom d'utilisateur ou mot de passe incorrect."

    # 4. Empreintes : ni le mot de passe, ni deux fois la même empreinte pour le même mot de passe (sel)
    h1, h2 = valeur("select mot_de_passe_hash from utilisateur where login = 'pessai'"), valeur("select mot_de_passe_hash from utilisateur where login = 'pdouble'")
    assert h1.startswith(("pbkdf2_sha256$", "argon2")) and "secret-1" not in h1 and h1 != h2
    assert int(h1.split("$")[1]) >= 600_000 if h1.startswith("pbkdf2") else True          # coût du calcul : des centaines de milliers de tours

    # 2. Une seule phrase : identifiant inconnu, mauvais mot de passe, mot de passe vide, compte désactivé
    executer("update utilisateur set actif = false where login = 'pdouble'")
    c = poste("10.1.0.1")
    rs = [ouvrir(c, "personne", "secret-1"), ouvrir(c, "pessai", "mauvais-9"), ouvrir(c, "pessai"), ouvrir(c, "pdouble", "secret-1")]
    assert {(r.status_code, r.json()["message"]) for r in rs} == {(422, MESSAGE)}
    assert poste("10.1.0.2").get("/api/utilisateurs").json() == []                             # aucune liste d'identifiants avant connexion

    # 1. Blocage : cinq refus, puis plus rien pendant quinze minutes, même avec le bon mot de passe ; un identifiant inexistant est bloqué pareil
    vider_journal_securite()                                                                     # les refus du point 2 ne comptent pas ici
    for login, ip in (("pessai", "10.1.1.1"), ("fantome", "10.1.1.2")):
        c = poste(ip)
        for _ in range(5):
            assert ouvrir(c, login, "faux-mot-1").status_code == 422
        r = ouvrir(c, login, "secret-1")
        assert r.status_code == 429 and r.json()["message"].startswith("Trop d'essais de connexion")
    vider_journal_securite()
    assert ouvrir(poste("10.1.1.3"), "pessai", "secret-1").status_code == 200                  # le blocage levé, le bon mot de passe ouvre

    # 3. Le serveur vérifie chaque demande : sans session, seules les adresses publiques répondent, et elles ne rendent rien de l'institution
    PUBLIQUES = {("POST", "/api/session"), ("GET", "/api/session"), ("DELETE", "/api/session"), ("GET", "/api/session/mode"), ("GET", "/api/utilisateurs"),
                 ("GET", "/api/journees/courante"), ("POST", "/api/rapports-csp")}
    chemins = api.get_openapi_schema(path_prefix="/api")["paths"]
    n = 0
    for chemin, ops in chemins.items():
        url = re.sub(r"\{[^}]+\}", "1", chemin)
        for m in [x for x in ops if x in ("get", "post", "put", "patch", "delete")]:
            n += 1
            c = poste(f"10.2.{n // 200}.{n % 200 + 1}")                                          # une adresse par lot : la limite de requêtes ne fausse pas l'essai
            r = c.get(url, **H) if m == "get" else getattr(c, m)(url, {}, **H)
            if (m.upper(), chemin) in PUBLIQUES:
                assert r.status_code < 500 and (not r.content or r.json() in (None, [], {"motDePasseRequis": True}) or "message" in r.json()), (m, chemin, r.content[:200])
                continue
            assert r.status_code in (401, 404, 422), (m, chemin, r.status_code)
            assert r.status_code == 401 or set(r.json()) <= {"message", "detail"}, (m, chemin, r.content[:200])   # refus de forme : aucune donnée
    assert n > 500
    anonyme = poste("10.3.0.1")                                                                  # les refus de forme, avec des valeurs justes : session exigée
    assert anonyme.get("/api/comptabilite/etats-financiers/bilan", **H).status_code == 401
    assert anonyme.post("/api/banque/cheques/1/encaisser", {}, **H).status_code == 401

    # 5. Expiration : inactivité, huit heures, déconnexion (le témoin rejoué ne vaut plus), compte désactivé
    def session(login, ip):
        c = poste(ip); assert ouvrir(c, login, "secret-1").status_code == 200; return c
    c = session("pessai", "10.4.0.1")
    executer("update utilisateur set derniere_activite = now() - interval '20 minutes' where login = 'pessai'")      # 15 minutes par défaut
    assert c.get("/api/session").json() is None and c.get("/api/referentiel").status_code == 401
    executer("update utilisateur set jeton_session = null where login = 'pessai'")
    c = session("pessai", "10.4.0.2")
    executer("update utilisateur set connecte_le = now() - interval '9 hours', derniere_activite = now() where login = 'pessai'")
    assert c.get("/api/referentiel").status_code == 401
    executer("update utilisateur set jeton_session = null where login = 'pessai'")
    c = session("pessai", "10.4.0.3")
    temoin = c.cookies.get(settings.SESSION_COOKIE_NAME).value
    assert c.delete("/api/session", **H).status_code == 200
    rejoue = poste("10.4.0.4"); rejoue.cookies[settings.SESSION_COOKIE_NAME] = temoin
    assert rejoue.get("/api/referentiel").status_code == 401
    c = session("pessai", "10.4.0.5")
    assert c.get("/api/referentiel").status_code == 200
    uid = valeur("select id from utilisateur where login = 'pessai'")
    assert chef.post(f"/api/gestion-utilisateurs/{uid}/activation", {"actif": False, "motif": "Départ"}, **H).status_code == 200
    assert c.get("/api/referentiel").status_code == 401 and c.get("/api/session").json() is None


def test_especes_art24(clients, journee):
    """Loi 22/068, art. 24 : rémunérations et indemnités du personnel et des prestataires, impôts et taxes dus à l'État, quel qu'en soit le montant,
    ne se paient pas en espèces : ED divers (S78), opération diverse (S116) et règlement de facture (S107, S141). Registre T305."""
    sans_donnees_demo()
    chef, compta, caisse, agent = clients["chef"], clients["compta"], clients["caisse"], clients["agent"]
    connecter(chef, "jpmukendi")
    def refus(c, chemin, corps):
        x = c.post(chemin, corps, **H); assert x.status_code in (403, 422), x.content; return x.json()["message"]
    # ED divers au guichet : une prime au personnel (65) est refusée en espèces, même pour 1 000 CDF ; des fournitures (640) passent
    ref = lambda compte, libelle: next(x for x in chef.post("/api/operations-diverses", {"sens": "CHARGE", "compte": compte, "statut": "ACTIF", "libelle": libelle}, **H)
                                       .json()["operations"] if x["libelle"] == libelle)
    prime, fourn = ref("65000000", "Prime de fin d'année"), ref("64000000", "Fournitures de bureau")
    ed = lambda oid: caisse.post("/api/guichet/ed-divers", {"cle": cle(), "typeOperation": "DECAISSEMENT", "operationId": oid, "montants": {"CDF": 100000},
                                                            "coupures": {"CDF": {"1000": 1}}, "libelle": ""}, **H)
    r = ed(prime["id"])
    assert r.status_code == 422 and "art. 24" in r.json()["message"], r.content
    assert ed(fourn["id"]).json()["type"] == "ed_decaissement"
    # Opération diverse payée en caisse : impôt retenu (433) et impôt foncier (66) refusés ; un encaissement au 433 et un décaissement au 640 passent
    d = {"cle": cle(), "sens": "DECAISSEMENT", "date": "2026-11-05", "lignes": [{"compte": "43300000", "libelle": "IPR de novembre", "montant": 50000}]}
    assert "art. 24" in refus(compta, f"{OC}/diverse", d)
    assert "art. 24" in refus(compta, f"{OC}/diverse", {**d, "lignes": [{"compte": "66000000", "libelle": "Impôt foncier", "montant": 50000}]})
    assert compta.post(f"{OC}/diverse", {**d, "cle": cle(), "sens": "ENCAISSEMENT"}, **H).status_code == 200
    o = compta.post(f"{OC}/diverse", {**d, "cle": cle(), "lignes": [{"compte": "64000000", "libelle": "Fournitures", "montant": 50000}]}, **H).json()
    assert chef.post(f"{OC}/{o['id']}/visa", **H).json()["statut"] == "visee"
    # le paiement en caisse revérifie : une opération dont la ligne porte sur 421 (rémunérations dues) ne sort pas en espèces
    from noyau.bd import executer
    executer("""update operation_comptable set lignes = jsonb_set(lignes::jsonb, '{0,compte}', '"42100000"') where id = %s""", (o["id"],))
    stock = caisse.get(f"/api/caisses/{journee[1]['id']}/theorique?devise=CDF").json()
    cp, _ = billets(stock, 50000)
    assert "art. 24" in refus(caisse, f"/api/caisse/operations-compta/{o['id']}/validation", {"cle": cle(), "coupures": cp})
    executer("""update operation_comptable set lignes = jsonb_set(lignes::jsonb, '{0,compte}', '"64000000"') where id = %s""", (o["id"],))
    assert caisse.post(f"/api/caisse/operations-compta/{o['id']}/validation", {"cle": cle(), "coupures": cp}, **H).json()["statut"] == "payee"
    # Règlement de facture : honoraires (642) refusés en espèces, acceptés par virement ; fournitures (640) acceptées en espèces
    ctx, four, tc, tx = socle_factures(clients)
    def facture(compte, ref_f):
        f = compta.post(f"{FF}/enregistrement", {"cle": cle(), "fournisseurId": four, "directe": True, "compte": compte, "montantHt": 300000, "reference": ref_f,
                                                 "libelle": ref_f}, **H).json()
        chef.post(f"{FF}/facture/{f['id']}/visa", **H); agent.post(f"{FF}/facture/{f['id']}/validation", {}, **H)
        return f
    fh, ff = facture("64250000", "HON-11"), facture("64000000", "FOU-11")
    rg = lambda f, mode: compta.post(f"{FF}/reglements", {"cle": cle(), "factureId": f["id"], "montant": 100000, "mode": mode}, **H)
    r = rg(fh, "ESPECE")
    assert r.status_code == 422 and "art. 24" in r.json()["message"], r.content
    assert rg(fh, "VIREMENT").json()["statut"] == "saisie"
    assert rg(ff, "ESPECE").json()["statut"] == "saisie"


def test_pays_obstacle_lbc(clients, journee):
    """Loi 22/068, art. 52, 4° : le pays dont la législation ou les pratiques font obstacle à la LBC/FT se marque dans Localisation ; le client domicilié
    dans ce pays porte le signal au profil de risque (fiche et liste) ; son domicile se saisit avec le seul pays, sans découpage. Registre T306."""
    chef, agent, conf = clients["chef"], clients["agent"], clients["conf"]; connecter(chef, "jpmukendi"); connecter(agent, "bkasongo")
    L = "/api/localisation"
    mm = next(x for x in chef.get(f"{L}/pays", **H).json()["lignes"] if x["nom"] == "Myanmar")
    assert mm["obstacleLbc"] is False
    # la case ne vaut que sur un pays
    matete = next(x for x in chef.get(f"{L}/commune", **H).json()["lignes"] if x["nom"] == "Matete")
    r = chef.post(f"{L}/quartier", {"parentId": matete["id"], "nom": "Essai", "obstacleLbc": True}, **H)
    assert r.status_code == 422 and "pays seulement" in r.json()["message"], r.content
    # Modifier un pays du monde : nationalité, code et zone se remplissent, puis la case
    assert "Nationalite, Code, Zone" in chef.post(f"{L}/pays/{mm['id']}", {"nom": "Myanmar", "obstacleLbc": True}, **H).json()["message"]
    pays = {"nom": "Myanmar", "nationalite": "Birmane", "code": "MM", "zone": "Asie"}
    r = chef.post(f"{L}/pays/{mm['id']}", {**pays, "obstacleLbc": True}, **H)
    assert r.status_code == 200 and next(x for x in r.json()["lignes"] if x["id"] == mm["id"])["obstacleLbc"] is True, r.content
    # client domicilié au Myanmar : le signal figure au profil (fiche et liste) ; les autres clients ne l'ont pas
    # le domicile dans un pays sans découpage : le seul pays, sans province ni ville ; un pays hors de la Localisation, ou une province inventée, sont refusés
    domicile = {**FICHE, "nom": "Obstacle", "pieceType": "Passeport", "pieceNumero": "OB-1", "pays": "Myanmar", "rue": "Bogyoke", "numeroRue": "5",
                "adresse": "N° 5, avenue Bogyoke, Myanmar"}
    for x in ({"pays": "Atlantide"}, {"province": "Kinshasa", "ville": "Kinshasa", "commune": "Matete", "quartier": "Kinsaku"}):
        r = agent.post("/api/tiers", {**domicile, **x}, **H)
        assert r.status_code == 422 and "inconnu (Paramétrage > Localisation)" in r.json()["message"], r.content
    t = agent.post("/api/tiers", domicile, **H).json()
    assert ident("select pays from tiers_personne where tiers_id = %s", (t["id"],)) == "Myanmar", t
    S = "Domicilié ou établi dans un État dont la législation ou les pratiques font obstacle à la lutte contre le blanchiment (loi 22/068, art. 52, 4°)"
    v = conf.post(f"/api/conformite/profils/{t['id']}", {"niveau": "eleve", "motif": "Pays", "donneesRevues": True}, **H).json()
    assert S in v["signaux"], v
    signaux = lambda: {x["tiersId"]: x["signaux"] for x in conf.get("/api/conformite/profils?filtre=tous", **H).json()}
    s = signaux()
    assert S in s[t["id"]] and not any(S in x for k, x in s.items() if k != t["id"])
    # la marque retirée : plus de signal
    assert chef.post(f"{L}/pays/{mm['id']}", {**pays, "obstacleLbc": False}, **H).status_code == 200
    assert S not in signaux()[t["id"]]


def test_gel_echeances_art164(clients, journee):
    """Loi 22/068, art. 164 : à l'échéance d'un DAT et à la fin d'un plan d'épargne, contrats nés avant le gel, les sommes dues sont versées sur les
    comptes gelés du client et deviennent elles-mêmes gelées ; tout autre débit reste refusé (art. 158 bis). Registre T307."""
    from noyau.bd import une
    from noyau.depots_terme import traiter_echeances
    from noyau.plans_epargne import traiter_fins
    from noyau.gel import controler_lignes
    from noyau.bd import ErreurMetier
    j, _ = journee
    chef, agent, caisse, conf = clients["chef"], clients["agent"], clients["caisse"], clients["conf"]
    base_p = {"famille": "EPARGNE", "devise": "CDF", "soldeMinimum": 0, "operer": True, "depotCheque": False, "caution": False, "nantissement": False,
              "calculerInteret": True, "soldeNegatif": False, "repartitionGroupe": False, "actif": True}
    assert chef.post("/api/produits-epargne", {**base_p, "numero": 6, "code": "DAT", "libelle": "Dépôt à terme", "nbMaxComptes": 2, "tauxNegociable": True}, **H).status_code == 200
    for numero, code in ((7, "PE"), (8, "PE2")):
        assert chef.post("/api/produits-epargne", {**base_p, "numero": numero, "code": code, "libelle": f"Plan épargne {code}", "nbMaxComptes": 1, "tauxInteret": "6"},
                         **H).status_code == 200
    pr = {x["code"]: x["id"] for x in chef.get("/api/produits-epargne").json()["produits"]}
    assert chef.post("/api/parametrage-epargne", {"onglet": "DAT", "produitId": pr["DAT"], "compteLie": "340"}, **H).status_code == 200
    for code in ("PE", "PE2"):
        assert chef.post("/api/parametrage-epargne", {"onglet": "Epargne", "produitId": pr[code], "compteLie": "354"}, **H).status_code == 200
    kalala = T("0412-000318"); em = C("0412-000318-02")
    solde = lambda c: ident("select coalesce(sum(case sens when 'C' then montant_devise else -montant_devise end), 0) from ligne_ecriture where contrat_ref = %s", (f"depot:{c}",))
    # avant le gel : un DAT d'un an non reconduit, échu le 05/11/2026 ; un plan d'un an cotisé, fini le 05/11/2026 ; un plan en cours
    cdat = agent.post("/api/epargne/comptes", {"cle": cle(), "tiersId": kalala, "produitId": pr["DAT"]}, **H).json()["id"]
    x = agent.post("/api/epargne/dat", {"cle": cle(), "produitId": pr["DAT"], "tiersId": kalala, "compteEmetteurId": em, "compteDatId": cdat, "montant": 1000000,
                                        "duree": 12, "tauxInteret": "7,5", "tauxPenalite": "2", "aEcheance": True, "dateDepot": "2025-11-05", "observation": "",
                                        "reconduction": False}, **H).json()
    assert chef.post(f"/api/epargne/dat/{x['id']}/validation", **H).status_code == 200
    cpl, cpl2 = (agent.post("/api/epargne/comptes", {"cle": cle(), "tiersId": kalala, "produitId": pr[code]}, **H).json()["id"] for code in ("PE", "PE2"))
    plan = {"tiersId": kalala, "produitId": pr["PE"], "compteEpargneId": em, "duree": 12, "periodicite": "M", "montant": 100000, "modeReglement": "CHEQUE"}
    y = agent.post("/api/epargne/plans", {"cle": cle(), **plan, "comptePlanId": cpl, "dateDebut": "2025-11-05"}, **H).json()
    tous = [l["id"] for l in agent.get(f"/api/epargne/plans/{y['id']}/tableau", **H).json()["lignes"]]
    assert agent.post(f"/api/epargne/plans/{y['id']}/cotisations", {"echeances": tous}, **H).status_code == 200
    z = agent.post("/api/epargne/plans", {"cle": cle(), **plan, "produitId": pr["PE2"], "comptePlanId": cpl2}, **H).json()
    assert agent.post(f"/api/epargne/plans/{z['id']}/cotisations", {"echeances": [agent.get(f"/api/epargne/plans/{z['id']}/tableau", **H).json()["lignes"][0]["id"]]},
                      **H).status_code == 200
    g = conf.post("/api/conformite/gels", {"membre": "0412-000318", "source": "conasafic", "decisionReference": "CONASAFIC/2026/031", "decisionLe": "2026-11-05",
                                           "motif": "Inscription sur la liste nationale"}, **H).json()
    avant = solde(em)
    u = une("select * from utilisateur where login = 'jpmukendi'")
    # Échéance du DAT : capital et intérêt net (75 000 - 15 000 de retenue) au compte émetteur, qui reste gelé
    assert traiter_echeances(u, {"id": j["id"], "date": j["date"]}) == 1
    d = une("select * from depot_terme where id = %s", (x["id"],))
    assert (d["statut"], d["irc"], d["montant_verse"], solde(cdat)) == ("echu", 15000, 1060000, 0)
    assert solde(em) - avant == 1060000
    # Fin du plan : versé et intérêts nets au compte épargne
    assert traiter_fins(u, {"id": j["id"], "date": j["date"]}) == 1
    assert (une("select statut from plan_epargne where id = %s", (y["id"],))["statut"], solde(cpl)) == ("termine", 0)
    assert solde(em) - avant == 1060000 + 1231200
    # les sommes versées sont gelées : retrait refusé, rupture du plan en cours refusée, virement entre ses comptes refusé
    r = caisse.post("/api/guichet/retraits", {"cle": cle(), "compteId": em, "montant": 1000000, "coupures": {"10000": 1}}, **H)
    assert r.status_code == 422 and "Avoirs gelés" in r.json()["message"], r.content
    r = agent.post(f"/api/epargne/plans/{z['id']}/rupture", {}, **H)
    assert r.status_code == 422 and "Avoirs gelés" in r.json()["message"], r.content
    entre = [{"compte": "330", "contrat": f"depot:{em}", "sens": "D", "devise": "CDF", "montant": 1000}, {"compte": "354", "contrat": f"depot:{cpl}", "sens": "C", "devise": "CDF", "montant": 1000}]
    with pytest.raises(ErreurMetier, match="Avoirs gelés"):
        controler_lignes(entre, u, "compte_a_compte")
    controler_lignes(entre, u, "dat_echeance")                                  # la même écriture, à l'échéance : les sommes restent au client
    # à l'échéance, un débit que la même écriture ne rend pas aux comptes du client reste refusé
    with pytest.raises(ErreurMetier, match="Avoirs gelés"):
        controler_lignes([{**entre[0]}, {"compte": "433", "sens": "C", "devise": "CDF", "montant": 1000}], u, "dat_echeance")
    assert balance_equilibree(clients["compta"]) and g["id"]


def test_gel_autorisations_art169_170(clients, journee):
    """Loi 22/068, art. 169 (réécrit par la loi 25/048) et art. 170 : paiements autorisés pendant le gel, qui reste en vigueur (art. 160).
    Art. 170 : somme mensuelle, par mois civil ; art. 169 : montant unique, au bénéficiaire nommé. Registre T308."""
    import uuid
    from datetime import date
    from noyau.bd import ErreurMetier, valeur
    from noyau.gel import controler_gel
    from noyau.services import charger_utilisateur, nouvelle_piece, poster
    j, _ = journee
    caisse, conf, agent = clients["caisse"], clients["conf"], clients["agent"]
    usd, mwamba, kalala = C("0412-000318-01"), C("0412-000319-01"), T("0412-000318")
    assert caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": usd, "montant": 200000, "coupures": {"100": 20}, "mandataire": ""}, **H).status_code == 200
    g = conf.post("/api/conformite/gels", {"membre": "0412-000318", "source": "conasafic", "decisionReference": "CONASAFIC/2026/033", "decisionLe": "2026-11-05",
                                           "motif": "Inscription sur la liste nationale"}, **H).json()
    retrait = lambda m, coupures: caisse.post("/api/guichet/retraits", {"cle": cle(), "compteId": usd, "montant": m, "coupures": coupures}, **H)
    # sans autorisation : rien ne sort
    r = retrait(10000, {"100": 1})
    assert r.status_code == 422 and "aucune somme ne sort" in r.json()["message"], r.content
    url = f"/api/conformite/gels/{g['id']}/autorisations"
    a170 = {"fondement": "art170", "reference": "CONASAFIC/2026/040", "decideLe": "2026-11-05", "montant": 20000, "devise": "USD"}
    assert agent.post(url, a170, **H).status_code == 403
    assert "Montant" in conf.post(url, {**a170, "montant": 0}, **H).json()["message"]
    assert "Bénéficiaire" in conf.post(url, {**a170, "fondement": "art169_al1"}, **H).json()["message"]
    v = conf.post(url, a170, **H).json()
    assert v["leveLe"] == "" and [(a["fondementLibelle"], a["reste"]) for a in v["autorisations"]] == [("Art. 170 : somme mensuelle", 20000)]
    # art. 170 : 200 USD par mois ; 150 passent, puis 100 sont refusés (reste 50)
    assert retrait(15000, {"100": 1, "50": 1}).status_code == 200
    r = retrait(10000, {"100": 1})
    assert r.status_code == 422 and "dépasse le reste autorisé (50 USD)" in r.json()["message"], r.content
    # le mois civil suivant, la somme mensuelle est de nouveau entière
    u = charger_utilisateur(valeur("select id from utilisateur where login = 'engalula'"))
    assert controler_gel(kalala, u, 15000, "USD", "2026-12-01")["fondement"] == "art170"
    with pytest.raises(ErreurMetier, match="dépasse le reste autorisé"):
        controler_gel(kalala, u, 25000, "USD", "2026-12-01")
    # art. 169, al. 2 : un paiement de 500 USD dû par un contrat antérieur, au bénéficiaire nommé ; puis plus rien au-delà des restes
    v = conf.post(url, {"fondement": "art169_al2", "reference": "MINFIN/2026/007", "decideLe": "2026-11-05", "montant": 50000, "devise": "USD",
                        "beneficiaire": "Mwamba Ilunga Grâce"}, **H).json()
    compta = charger_utilisateur(valeur("select id from utilisateur where login = 'plumbala'"))

    def virer(m, vers=f"depot:{mwamba}", compte="330"):
        return poster(compta, journal="OD", journee_id=j["id"], libelle="Paiement autorisé", piece=nouvelle_piece(compta, "OD", date.fromisoformat(j["date"])),
                      evenement="operation_comptable", cle=str(uuid.uuid4()), valide_par=compta["id"],
                      lignes_ecr=[{"compte": "330", "contrat": f"depot:{usd}", "sens": "D", "devise": "USD", "montant": m},
                                  {"compte": compte, "contrat": vers, "sens": "C", "devise": "USD", "montant": m}])
    # art. 169, al. 2, 2° : le paiement n'est pas reçu par la personne gelée ; les espèces remises au client gelé restent dans la seule somme de l'art. 170
    r = retrait(10000, {"100": 1})
    assert r.status_code == 422 and "dépasse le reste autorisé (50 USD)" in r.json()["message"] and "art. 170" in r.json()["message"], r.content
    with pytest.raises(ErreurMetier, match="art. 170"):
        virer(10000, None, "570")
    eid = virer(50000)
    assert ident("select count(*) from autorisation_gel_usage u join autorisation_gel a on a.id = u.autorisation_id where u.ecriture_id = %s and a.fondement = 'art169_al2'",
                 (eid,)) == 1
    with pytest.raises(ErreurMetier, match="dépasse le reste autorisé"):
        virer(6000)
    # art. 169, al. 1 : l'autorisation nomme un autre bénéficiaire ; le virement vers Mwamba n'est pas couvert
    conf.post(url, {"fondement": "art169_al1", "reference": "MINFIN/2026/008", "decideLe": "2026-11-05", "montant": 10000, "devise": "USD",
                    "beneficiaire": "Lukusa Mbuyi"}, **H)
    with pytest.raises(ErreurMetier, match="dépasse le reste autorisé \\(50 USD\\)"):
        virer(10000)
    # le gel reste en vigueur ; chaque autorisation montre son reste
    v = conf.get("/api/conformite/gels", **H).json()[0]
    assert v["leveLe"] == "" and [(a["fondement"], a["reste"]) for a in v["autorisations"]] == [("art170", 5000), ("art169_al2", 0), ("art169_al1", 10000)]
    assert balance_equilibree(clients["compta"])


def test_gel_virement_suspendu_art163(clients, journee):
    """Loi 22/068, art. 163 : l'ordre de virement au profit d'une personne gelée est suspendu, les fonds sont gelés et le CONASAFIC informé (al. 1 et 2) ;
    l'ordre reçu d'une personne gelée de même, avec le requérant et la CENAREF (al. 3) ; seul l'ordre reçu s'exécute sur décision de l'autorité judiciaire (al. 4).
    La file des opérations en attente est celle de son agence. Registre T309."""
    compta, chef, conf, caisse, agent = clients["compta"], clients["chef"], clients["conf"], clients["caisse"], clients["agent"]
    kalala, mwamba = T("0412-000318"), T("0412-000319")
    comptes = lambda tid: compta.get(f"{OC}/comptes/{tid}", **H).json()
    k = next(x for x in comptes(kalala) if x["devise"] == "CDF" and x["famille"] == "EPARGNE")
    r = next(x for x in comptes(mwamba) if x["devise"] == "CDF")
    guichet = lambda: next(x for x in caisse.get(f"/api/tiers/{kalala}/comptes", **H).json() if x["id"] == k["id"])
    c = {"onglet": "dav", "emetteurId": k["id"], "recepteurId": r["id"], "montant": 20000, "ordreClient": "Ordre de virement du 05/11/2026"}
    # (4) sans correspondance : la chaîne habituelle
    avant = compta.post(f"{OC}/compte-a-compte", {"cle": cle(), **c}, **H).json()
    assert avant["statut"] == "saisie" and not avant.get("avertissement")
    # (1) le récepteur est gelé : l'ordre saisi est suspendu, le montant bloqué sur l'émetteur
    conf.post("/api/conformite/gels", {"membre": "0412-000319", "source": "conasafic", "decisionReference": "CONASAFIC/2026/050", "decisionLe": "2026-11-05",
                                       "motif": "Inscription sur la liste nationale"}, **H)
    d0 = guichet()["disponible"]
    o = compta.post(f"{OC}/compte-a-compte", {"cle": cle(), **c}, **H).json()
    assert o["statut"] == "suspendue" and o["avertissement"].startswith("Virement suspendu : récepteur 0412-000319"), o
    assert o["avertissement"].endswith("(loi 22/068, art. 163). Informer sans délai le CONASAFIC.")
    assert guichet()["disponible"] == d0 - 20000 and guichet()["bloque"] == 20000
    r_ = caisse.post("/api/guichet/retraits", {"cle": cle(), "compteId": k["id"], "montant": d0, "coupures": {}}, **H)
    assert r_.status_code == 422, r_.content
    # l'ordre saisi avant le gel est suspendu au visa ; un ordre suspendu n'est ni visé ni validé
    assert chef.post(f"{OC}/{avant['id']}/visa", **H).json()["statut"] == "suspendue"
    assert "Rien à viser" in chef.post(f"{OC}/{o['id']}/visa", **H).json()["message"]
    assert [x["id"] for x in chef.get("/api/attente/suspendues", **H).json()] == [avant["id"], o["id"]]
    assert {x["raison"] for x in chef.get("/api/attente/suspendues", **H).json()} == {""}
    # la file est celle de son agence (registre T213) : l'utilisateur d'une autre agence ne voit pas ces ordres
    from django.db import connection
    with connection.cursor() as cur:
        cur.execute("""insert into agence (institution_id, zone_id, code, nom, fuseau) select institution_id, zone_id, '0413', 'Témoin', fuseau from agence
                       where id = (select agence_id from utilisateur where login = 'jpmukendi') returning id""")
        b = cur.fetchone()[0]
        cur.execute("update utilisateur set agence_id = %s where login = 'jpmukendi'", (b,))
    assert chef.get("/api/attente/suspendues", **H).json() == []
    with connection.cursor() as cur:
        cur.execute("update utilisateur set agence_id = (select agence_id from tiers where id = %s) where login = 'jpmukendi'", (kalala,))
    assert [x["id"] for x in chef.get("/api/attente/suspendues", **H).json()] == [avant["id"], o["id"]]
    # information du CONASAFIC ; l'ordre d'un client au profit d'une personne gelée ne s'exécute pas tant qu'elle reste gelée
    url = f"/api/conformite/virements-suspendus/compta/{o['id']}"
    assert agent.post(f"{url}/information", {"date": "2026-11-05", "reference": "X"}, **H).status_code == 403
    assert "À remplir" in conf.post(f"{url}/information", {"date": "2026-11-05", "reference": ""}, **H).json()["message"]
    v = conf.post(f"{url}/information", {"date": "2026-11-05", "reference": "CONASAFIC/INFO/2026/011"}, **H).json()
    assert (v["informeLe"], v["informer"], v["operation"]) == ("2026-11-05", "le CONASAFIC", "Compte DAV vers un Autre Compte") and v["raison"].startswith("récepteur 0412-000319")
    assert "déjà notée" in conf.post(f"{url}/information", {"date": "2026-11-05", "reference": "Y"}, **H).json()["message"]
    assert "art. 163, al. 2" in conf.post(f"{url}/execution", {"decisionJudiciaire": ""}, **H).json()["message"]
    # al. 2 : ses fonds sont gelés, sans exception ; la décision judiciaire de l'al. 4 ne vise que l'ordre reçu d'une personne gelée (al. 3)
    r_ = conf.post(f"{url}/execution", {"decisionJudiciaire": "Tripaix Gombe, ordonnance RR 412/2026"}, **H)
    assert r_.status_code == 422 and "ordre reçu d'une personne gelée (loi 22/068, art. 163, al. 4)" in r_.json()["message"], r_.content
    # le gel levé : plus rien ne correspond, l'ordre reprend la chaîne habituelle
    gm = next(x for x in conf.get("/api/conformite/gels", **H).json() if x["membre"] == "0412-000319")
    assert conf.post(f"/api/conformite/gels/{gm['id']}/levee", {"date": "2026-11-05", "reference": "CONASAFIC/RAD/2026/003"}, **H).status_code == 200
    v = conf.post(f"{url}/execution", {"decisionJudiciaire": ""}, **H).json()
    assert (v["statut"], v["executePar"], v["decisionJudiciaire"]) == ("saisie", "Ruth Ngoy", "")
    assert guichet()["bloque"] == 20000 and ident("select count(*) from blocage where compte_id = %s and fin is null", (k["id"],)) == 1   # reste l'ordre « avant »
    assert chef.post(f"{OC}/{o['id']}/visa", **H).json()["statut"] == "visee"
    # (2) et (3) : liste de gel importée ; prélèvement vers une banque au profit d'une personne désignée, virement reçu d'une personne désignée
    entete = "Nom;Autres noms;Date de naissance;N° de pièce;Référence de désignation;Date de désignation"
    conf.post("/api/conformite/listes-gel", {"source": "conasafic", "reference": "CONASAFIC/LN/2026/05", "publieLe": "2026-11-02",
                                             "contenu": entete + "\nLUKAKU Mbala Pierre;;;;CDi.021;01/11/2026\nEntreprise Ngoma SARL;;;;CDi.022;01/11/2026\n"}, **H)
    bid = chef.post("/api/banques", {"code": "RAW", "libelle": "Rawbank", "compteLiaison": "56010000", "adresse": ""}, **H).json()["banques"][0]["id"]
    j = chef.get("/api/banques").json()["journaux"][0]["id"]
    usd = next(x["id"] for x in chef.post("/api/banques/comptes", {"banqueId": bid, "compte": "56010001", "numeroBancaire": "R-USD-1", "devise": "USD", "journalId": j,
                                                                 "contactNom": "Mutombo"}, **H).json()["comptes"])
    cusd = C("0412-000318-01")
    base = {"date": "2026-11-05", "compteBancaireId": usd, "compteDepotId": cusd, "libelle": "Ordre", "montant": 30000, "ordreClient": "Ordre écrit du 05/11/2026",
            "donneurOrdre": {"nom": "Entreprise Lukaku SARL", "compte": "RAW-0001-USD", "identification": "Gombe, avenue du Port 4", "institution": "Rawbank"},
            "beneficiaire": {"nom": "Tshibangu Ilunga Marc", "compte": "TMB-778-USD"}}
    p = compta.post("/api/banque/virements", {"cle": cle(), **base, "type": "prelevement_client"}, **H).json()
    assert p["statut"] == "saisie" and p["avertissement"] == ""                                  # (4) bénéficiaire hors de la liste
    p = compta.post("/api/banque/virements", {"cle": cle(), **base, "type": "prelevement_client", "beneficiaire": {"nom": "Pierre Lukaku Mbala", "compte": "BIC-9"}},
                    **H).json()
    assert p["statut"] == "suspendue" and "bénéficiaire Pierre Lukaku Mbala, personne désignée LUKAKU Mbala Pierre" in p["avertissement"], p
    assert ident("select montant from blocage where compte_id = %s and fin is null", (cusd,)) == 30000
    from noyau.services import solde_contrat
    solde = solde_contrat(f"depot:{cusd}", "USD", "C")
    v = compta.post("/api/banque/virements", {"cle": cle(), **base, "type": "virement_client", "donneurOrdre": {**base["donneurOrdre"], "nom": "Entreprise Ngoma SARL"}},
                    **H).json()
    assert v["statut"] == "suspendue" and v["avertissement"].endswith("Informer sans délai le requérant et la CENAREF."), v
    assert ident("select count(*) from blocage where compte_id = %s and fin is null", (cusd,)) == 1        # l'ordre reçu ne bloque rien chez le client
    assert "Rien à valider" in chef.post(f"/api/banque/visas/{v['id']}/validation", {}, **H).json()["message"]
    assert solde_contrat(f"depot:{cusd}", "USD", "C") == solde                                          # le compte du client n'est pas crédité
    # al. 4 : l'ordre reçu s'exécute sur la décision de l'autorité judiciaire compétente, et sur elle seule tant que la personne reste désignée
    url = f"/api/conformite/virements-suspendus/banque/{v['id']}"
    assert "art. 163, al. 4" in conf.post(f"{url}/execution", {"decisionJudiciaire": ""}, **H).json()["message"]
    x = conf.post(f"{url}/execution", {"decisionJudiciaire": "Tripaix Gombe, ordonnance RR 412/2026"}, **H).json()
    assert (x["statut"], x["decisionJudiciaire"]) == ("saisie", "Tripaix Gombe, ordonnance RR 412/2026"), x
    l = conf.get("/api/conformite/virements-suspendus", **H).json()
    assert [(x["source"], x["id"], x["statut"]) for x in l] == [("banque", p["id"], "suspendue"), ("compta", avant["id"], "suspendue"),
                                                                ("banque", v["id"], "saisie"), ("compta", o["id"], "visee")]
    assert [x["informer"] for x in l if x["source"] == "banque"] == ["le CONASAFIC", "le requérant et la CENAREF"]


def test_declarations_systematiques_virements(clients, journee):
    """Loi 22/068, art. 92 bis, al. 3 (loi 25/048) : toute opération, virements entre comptes compris (registre T310). Un compte à compte de 12 000 USD :
    sortie de l'émetteur, entrée du récepteur, mode « Virement entre comptes » ; un intérêt crédité seul sur un compte n'en est pas une."""
    import uuid
    from datetime import date
    from noyau.bd import valeur
    from noyau.declarations_systematiques import _mouvements
    from noyau.services import charger_utilisateur, nouvelle_piece, poster
    j, _ = journee
    compta, conf = clients["compta"], clients["conf"]
    kalala, mwamba, k, r = T("0412-000318"), T("0412-000319"), C("0412-000318-01"), C("0412-000319-01")
    u = charger_utilisateur(valeur("select id from utilisateur where login = 'plumbala'"))
    total = lambda tid, sens: _mouvements(u, date(2026, 11, 1), date(2026, 12, 1)).get((tid, sens), {"total": 0.0})["total"]
    avant = total(kalala, "entree")
    poster(u, journal="OD", journee_id=j["id"], libelle="Intérêts du mois", piece=nouvelle_piece(u, "OD", date.fromisoformat(j["date"])), evenement="operation_comptable",
           cle=str(uuid.uuid4()), valide_par=u["id"], lignes_ecr=[{"compte": "610", "sens": "D", "devise": "USD", "montant": 1300000},
                                                                {"compte": "330", "contrat": f"depot:{k}", "sens": "C", "devise": "USD", "montant": 1300000}])
    assert total(kalala, "entree") == avant                       # un intérêt crédité seul sur un compte : aucune ligne
    sortie, entree = total(kalala, "sortie"), total(mwamba, "entree")
    o = compta.post(f"{OC}/compte-a-compte", {"cle": cle(), "onglet": "dav", "emetteurId": k, "recepteurId": r, "montant": 1200000,
                                              "ordreClient": "Ordre de virement du 05/11/2026"}, **H).json()
    assert o.get("statut") == "saisie", o
    viser_valider(clients, o["id"])
    comptabiliser_journee(clients, journee)
    assert (total(kalala, "sortie") - sortie, total(mwamba, "entree") - entree) == (pytest.approx(12000), pytest.approx(12000))
    l = {(x["tiersId"], x["sens"]): x for x in conf.get("/api/conformite/systematiques?annee=2026&mois=11", **H).json()["lignes"]}
    assert ("Virement entre comptes" in l[(kalala, "sortie")]["modes"], l[(kalala, "sortie")]["statut"]) == (True, "a_declarer")
    assert "Virement entre comptes" in l[(mwamba, "entree")]["modes"]


def test_reporting_lcb_entete(clients, journee):
    """Annexe DSIF de l'Instr. BCC 15, Reporting LCB-FT mensuel (p. 128 à 132) : chaque tableau porte Institution, Exercice Comptable, Date de Début,
    Date de Fin (registre T311)"""
    conf = clients["conf"]
    r = conf.get("/api/conformite/reporting-mensuel?annee=2026&mois=11", **H).json()
    assert (r["institution"], r["annee"], r["du"], r["au"]) == (ident("select nom from institution where id = (select institution_id from utilisateur where login = 'rngoy')"),
                                                                2026, "2026-11-01", "2026-11-30")
    r = conf.get("/api/conformite/reporting-mensuel?annee=2028&mois=2", **H).json()
    assert (r["du"], r["au"]) == ("2028-02-01", "2028-02-29")
    r = conf.get("/api/conformite/reporting-mensuel?annee=2026&mois=13", **H)
    assert r.status_code == 422 and "Mois invalide" in r.json()["message"]


def test_reporting_lcb_clients_admis(clients, journee):
    """Annexe DSIF de l'Instr. BCC 15, Reporting LCB-FT mensuel (Dispositif LAB7 à LAB9 et LAB15 ; Portefeuille LAB1 à LAB14) : les clients sont les
    membres admis au plus tard le dernier jour du mois ; une demande à viser ou refusée n'en est pas (registre T312)"""
    agent, chef, conf = clients["agent"], clients["chef"], clients["conf"]
    def lire(mois=11):
        r = conf.get(f"/api/conformite/reporting-mensuel?annee=2026&mois={mois}", **H).json()
        t = {x["cle"]: {l["code"]: l["valeur"] for l in x["lignes"]} for x in r["tableaux"]}
        return int(t["portefeuille"]["LAB6"]), sum(int(t["dispositif"][c]) for c in ("LAB7", "LAB8", "LAB9"))
    avant, octobre = lire(), lire(10)
    assert avant[0] >= 2                                            # les personnes physiques admises de la graine
    a = agent.post("/api/tiers", {**FICHE, "nom": "Demande", "pieceType": "Passeport", "pieceNumero": "LCB-1"}, **H).json()
    profiler(a["id"])
    assert lire() == avant                                          # demande à viser : pas encore un client
    assert chef.post(f"/api/tiers/{a['id']}/refus", {"motif": "Dossier incomplet"}, **H).json()["statut"] == "refuse"
    assert lire() == avant                                          # demande refusée : comptée à part (Portefeuille LAB1, saisi)
    b = agent.post("/api/tiers", {**FICHE, "nom": "Admis", "pieceType": "Passeport", "pieceNumero": "LCB-2"}, **H).json()
    r = chef.post(f"/api/tiers/{b['id']}/visa", {}, **H)
    assert r.status_code == 200, r.content
    assert lire() == (avant[0] + 1, avant[1] + 1)
    assert lire(10) == octobre                                      # admis le 05/11/2026 : pas un client d'octobre


def test_reporting_lcb_non_residents(clients, journee):
    """Annexe DSIF de l'Instr. BCC 15, Reporting LCB-FT mensuel, Localisation (p. 129) : LAB8 à LAB14 comptent les clients en RDC ; un non-résident
    n'en est pas, il compte au Portefeuille LAB4 (registre T313)"""
    from noyau.bd import executer
    def lire():
        r = clients["conf"].get("/api/conformite/reporting-mensuel?annee=2026&mois=11", **H).json()
        t = {x["cle"]: {l["code"]: l["valeur"] for l in x["lignes"]} for x in r["tableaux"]}
        return sum(int(t["localisation"][f"LAB{i}"]) for i in range(8, 15)), int(t["portefeuille"]["LAB4"])
    rdc, non_residents = lire()
    assert rdc >= 2                                                 # les membres résidents admis de la graine
    executer("update tiers set residence = 'non_resident' where numero = '0412-000319'")
    assert lire() == (rdc - 1, non_residents + 1)


def test_reporting_lcb_toutes_operations(clients, journee):
    """Annexe DSIF de l'Instr. BCC 15, Reporting LCB-FT mensuel : « Montant total des opérations de la clientèle (ce mois) » (Dispositif LAB13) et ses
    répartitions par niveau de risque (Dispositif LAB10 à LAB12 ; Produits LAB16 à LAB18) comptent toutes les opérations, pas seulement la caisse ;
    les lignes en espèces (Dispositif LAB5, LAB6 ; Produits LAB7 à LAB10) restent celles du guichet (registre T314)"""
    import uuid
    from datetime import date
    from noyau.bd import executer, valeur
    from noyau.services import charger_utilisateur, cours, nouvelle_piece, poster
    j, _ = journee
    caisse, compta, conf = clients["caisse"], clients["compta"], clients["conf"]
    kalala, mwamba, k, r = T("0412-000318"), T("0412-000319"), C("0412-000318-01"), C("0412-000319-01")
    for tid, niveau in ((kalala, "eleve"), (mwamba, "moyen")):
        executer("""insert into profil_risque (tiers_id, niveau, motif, donnees_revues, evalue_le, evalue_par)
                    select %s, %s, 'Essai', true, '2026-11-05', id from utilisateur where login = 'rngoy'""", (tid, niveau))
    usd = cours("USD", date(2026, 11, 5))
    def lire():
        x = conf.get("/api/conformite/reporting-mensuel?annee=2026&mois=11", **H).json()
        t = {y["cle"]: {l["code"]: l["valeur"] for l in y["lignes"]} for y in x["tableaux"]}
        f = lambda v: float(v.replace(",", ".")) if v else 0.0
        return {**{c: f(t["dispositif"][c]) for c in ("LAB5", "LAB6", "LAB10", "LAB11", "LAB12", "LAB13")},
                **{f"P{c}": f(t["produits"][c]) for c in ("LAB7", "LAB8", "LAB9", "LAB10", "LAB16", "LAB17", "LAB18")}}
    ecart = lambda a, b: {c: round(b[c] - a[c], 2) for c in a if round(b[c] - a[c], 2)}
    m0 = lire()
    # un dépôt en espèces au guichet compte une fois (son écriture passe par la caisse)
    assert caisse.post("/api/guichet/depots", {"cle": cle(), "compteId": k, "montant": 50000, "coupures": {"100": 5}, "mandataire": ""}, **H).status_code == 200
    m1 = lire()
    assert ecart(m0, m1) == {"LAB10": pytest.approx(500 * usd, abs=0.01), "LAB13": pytest.approx(500 * usd, abs=0.01), "PLAB10": 1,
                             "PLAB18": pytest.approx(500 * usd, abs=0.01)}, ecart(m0, m1)
    # un intérêt crédité seul sur un compte n'est pas une opération de la clientèle
    u = charger_utilisateur(valeur("select id from utilisateur where login = 'plumbala'"))
    poster(u, journal="OD", journee_id=j["id"], libelle="Intérêts du mois", piece=nouvelle_piece(u, "OD", date.fromisoformat(j["date"])), evenement="operation_comptable",
           cle=str(uuid.uuid4()), valide_par=u["id"], lignes_ecr=[{"compte": "610", "sens": "D", "devise": "USD", "montant": 100000},
                                                                {"compte": "330", "contrat": f"depot:{k}", "sens": "C", "devise": "USD", "montant": 100000}])
    assert lire() == m1
    # un virement de compte à compte (S116) de 1 000 USD : sortie de l'émetteur, entrée du récepteur ; aucune ligne en espèces ne bouge
    o = compta.post(f"{OC}/compte-a-compte", {"cle": cle(), "onglet": "dav", "emetteurId": k, "recepteurId": r, "montant": 100000,
                                              "ordreClient": "Ordre de virement du 05/11/2026"}, **H).json()
    assert o.get("statut") == "saisie", o
    viser_valider(clients, o["id"])
    comptabiliser_journee(clients, journee)
    v = 1000 * usd
    assert ecart(m1, lire()) == {"LAB10": pytest.approx(v, abs=0.01), "LAB11": pytest.approx(v, abs=0.01), "LAB13": pytest.approx(2 * v, abs=0.01),
                                 "PLAB17": pytest.approx(v, abs=0.01), "PLAB18": pytest.approx(v, abs=0.01)}, ecart(m1, lire())



def test_reporting_lcb_hors_guichet(clients, journee):
    """Annexe DSIF de l'Instr. BCC 15, Reporting LCB-FT mensuel, Dispositif LAB13 (« Montant total des opérations de la clientèle (ce mois) ») et ses
    répartitions par niveau de risque (registre T314) : l'opération déplacée payée en caisse (S82) compte une fois, son reflet non ; le remboursement par
    la banque (S55) compte pour son seul montant, sans les intérêts sortis du hors bilan (PCCI § 12.2, compte 0630) ; le remboursement par l'épargne
    (S106) compte ; le salaire du personnel (S117) versé à un seul compte compte ; le virement client par la banque (S53, S57) compte une fois"""
    import uuid
    from datetime import date
    from django.db import connection
    from noyau.bd import executer, valeur
    from noyau.services import charger_utilisateur, cours, nouvelle_piece, poster
    j, _ = journee
    chef, caisse, compta, agent, conf = clients["chef"], clients["caisse"], clients["compta"], clients["agent"], clients["conf"]
    kalala, mwamba = T("0412-000318"), T("0412-000319")
    for tid, niveau in ((kalala, "eleve"), (mwamba, "moyen")):
        executer("""insert into profil_risque (tiers_id, niveau, motif, donnees_revues, evalue_le, evalue_par)
                    select %s, %s, 'Essai', true, '2026-11-05', id from utilisateur where login = 'rngoy'""", (tid, niveau))
    def lire():
        x = conf.get("/api/conformite/reporting-mensuel?annee=2026&mois=11", **H).json()
        t = {y["cle"]: {l["code"]: l["valeur"] for l in y["lignes"]} for y in x["tableaux"]}
        f = lambda v: float(v.replace(",", ".")) if v else 0.0
        return {**{c: f(t["dispositif"][c]) for c in ("LAB10", "LAB11", "LAB12", "LAB13")}, **{f"P{c}": f(t["produits"][c]) for c in ("LAB16", "LAB17", "LAB18")}}
    ecart = lambda a, b: {c: round(b[c] - a[c], 2) for c in a if round(b[c] - a[c], 2)}
    m0 = lire()
    # Opération déplacée (S82) : dépôt d'un client de l'agence de Limete payé ici en caisse ; le reflet passe tout de suite dans son agence
    ag2 = valeur("insert into agence (institution_id, code, nom) select institution_id, '0413', 'Limete' from agence limit 1 returning id")
    lukusa = T("0412-000320")
    executer("update tiers set agence_id = %s where id = %s", (ag2, lukusa))
    executer("insert into journee_comptable (agence_id, date_comptable, statut, ouverte_par) select %s, '2026-11-05', 'ouverte', id from utilisateur where login = 'jpmukendi'", (ag2,))
    dep = compta.post(f"{OC}/deplacee", {"cle": cle(), "agenceId": ag2, "sens": "DEPOT", "reference": "AV-8", "numeroClient": "0412-000320", "nom": "Lukusa Marie",
                                         "numeroCompte": "0412-000320-02", "montant": 3000000}, **H).json()
    assert dep.get("statut") == "saisie", dep
    chef.post(f"{OC}/{dep['id']}/visa", **H)
    assert caisse.post(f"/api/caisse/operations-compta/{dep['id']}/validation", {"cle": cle(), "coupures": {"10000": 3}}, **H).json()["statut"] == "payee"
    assert ident("select reflet_ecriture_id is not null from operation_comptable where id = %s", (dep["id"],)) is True
    m1 = lire()
    assert ecart(m0, m1) == {"LAB13": 30000}, ecart(m0, m1)                          # une fois, au guichet ; le reflet (451 contre le compte) non
    # Remboursement par la banque (S55) d'un crédit dont une part des intérêts est suivie en hors bilan (0630 contre 096)
    ids = banque_usd(chef)
    cid = credit_debloque(clients, journee)
    with connection.cursor() as cur:
        cur.execute("update echeance set date_due = (date_due - 40 * interval '1 day')::date where credit_id = %s", (cid,))
    du = caisse.get(f"/api/credit/remboursement/{cid}", **H).json()["du"]
    tout, hb = sum(du.values()), du["interet"] // 2
    assert hb > 0, du
    mb = lire()                                                                      # le déblocage en caisse compte au guichet, comme avant
    u = charger_utilisateur(valeur("select id from utilisateur where login = 'plumbala'"))
    poster(u, journal="OD", journee_id=j["id"], libelle="Intérêts en hors bilan", piece=nouvelle_piece(u, "OD", date.fromisoformat(j["date"])), evenement="operation_comptable",
           cle=str(uuid.uuid4()), valide_par=u["id"], lignes_ecr=[{"compte": "0630", "contrat": f"credit:{cid}", "sens": "D", "devise": "CDF", "montant": hb},
                                                                {"compte": "096", "contrat": f"credit:{cid}", "sens": "C", "devise": "CDF", "montant": hb}])
    executer("update credit set interets_hors_bilan = %s where id = %s", (hb, cid))
    m2 = lire()
    assert m2 == mb                                                                  # l'inscription en hors bilan n'est pas une opération de la clientèle
    x = par_la_file(clients, compta.post(f"/api/banque/remboursement/{cid}", {"compteBancaireId": ids["R-CDF-1"], "montant": tout}, **H))
    assert x["mode"] == "banque" and ident("select interets_hors_bilan from credit where id = %s", (cid,)) == 0
    m3 = lire()
    assert ecart(m2, m3) == {"LAB10": tout / 100, "LAB13": tout / 100, "PLAB18": tout / 100}, (ecart(m2, m3), tout, hb)
    # Remboursement par l'épargne (S106) : compté pour son montant
    k = next(c for c in compta.get(f"/api/credit/remboursement/comptes/{kalala}", **H).json() if c["devise"] == "CDF" and c["disponible"] >= 1000000)
    x = par_la_file(clients, compta.post(f"/api/comptabilite/remboursement/{cid}", {"mandataire": "Moi-même", "compteId": k["id"], "montant": 1000000,
                                                                                     "ordreClient": "Ordre écrit du 05/11/2026"}, **H))
    assert x["mode"] == "epargne"
    m4 = lire()
    assert ecart(m3, m4) == {"LAB10": 10000, "LAB13": 10000, "PLAB18": 10000}, ecart(m3, m4)
    # Salaire du personnel (S117) versé à un seul employé, puis virement client reçu par la banque (S53), visé et validé (S57)
    emp = next(c for c in compta.get(f"{OC}/comptes/{mwamba}", **H).json() if c["devise"] == "CDF")
    ps = compta.post(f"{OC}/mensuel", {"cle": cle(), "mode": "personnel", "devise": "CDF", "total": 40000, "lignes": [{"compteDepotId": emp["id"], "montant": 40000}]}, **H).json()
    assert ps.get("type") == "salaire_personnel", ps
    viser_valider(clients, ps["id"])
    executer("insert into profil_droit (profil_id, droit_code) select id, 'S57' from profil where code = 'agent_credit' on conflict do nothing")
    v = compta.post("/api/banque/virements", {"cle": cle(), "type": "virement_client", "date": "2026-11-05", "compteBancaireId": ids["R-USD-1"],
                                              "compteDepotId": C("0412-000318-01"), "libelle": "Ordre", "montant": 30000, "ordreClient": "Ordre écrit du 05/11/2026",
                                              "donneurOrdre": {"nom": "Entreprise Lukaku SARL", "compte": "RAW-0001-USD", "identification": "Gombe, avenue du Port 4",
                                                               "institution": "Rawbank"},
                                              "beneficiaire": {"nom": "Kalala Mbuyi Josée", "compte": "TMB-778-USD"}}, **H).json()
    assert v.get("statut") == "saisie", v
    assert chef.post(f"/api/banque/visas/{v['id']}/visa", {}, **H).json()["statut"] == "visee"
    assert agent.post(f"/api/banque/visas/{v['id']}/validation", {}, **H).json()["statut"] == "validee"
    comptabiliser_journee(clients, journee)
    usd = 300 * cours("USD", date(2026, 11, 5))
    assert ecart(m4, lire()) == {"LAB10": pytest.approx(usd, abs=0.01), "LAB11": 400, "LAB13": pytest.approx(usd + 400, abs=0.01),
                                 "PLAB17": 400, "PLAB18": pytest.approx(usd, abs=0.01)}, ecart(m4, lire())


def test_reporting_lcb_case_grisee(clients, journee):
    """Annexe DSIF de l'Instr. BCC 15, Reporting LCB-FT mensuel, Produit, service et opérations : « la case VALEUR de LAB1 est grisée » ; elle ne se
    remplit pas, les autres cases à saisir du tableau, oui (registre T315)"""
    conf = clients["conf"]
    r = conf.get("/api/conformite/reporting-mensuel?annee=2026&mois=11", **H).json()
    p = {l["code"]: l for l in next(x for x in r["tableaux"] if x["cle"] == "produits")["lignes"]}
    assert (p["LAB1"]["grisee"], p["LAB1"]["rubrique"], p["LAB1"]["valeur"]) == (True, False, "") and not p["LAB2"]["grisee"]
    r = conf.post("/api/conformite/reporting-mensuel", {"annee": 2026, "mois": 11, "saisies": {"produits:LAB1": "12"}}, **H)
    assert r.status_code == 422 and "Cellule inconnue : produits:LAB1." in r.json()["message"], r.content
    r = conf.post("/api/conformite/reporting-mensuel", {"annee": 2026, "mois": 11, "saisies": {"produits:LAB2": "1"}}, **H).json()
    p = {l["code"]: l["valeur"] for l in next(x for x in r["tableaux"] if x["cle"] == "produits")["lignes"]}
    assert (p["LAB1"], p["LAB2"]) == ("", "1")
