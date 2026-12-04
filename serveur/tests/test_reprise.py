"""Reprise des données de Microfina++ sur une institution installée (audit du 21/11/2026, point B4 ; registre T437). Noms inventés."""
import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client

from tests.test_installation import INSTALLATION, val
from tests.test_tranche import H, PRODUIT, vider_journal_securite

pytestmark = pytest.mark.django_db(transaction=False)

FICHIERS = {
    "membres": ["numero;type;nom;postnom;prenom;sexe;piece_type;piece_numero;piece_validite;adresse;date_adhesion",
                "0001;physique;Essai;Un;Ana;F;Passeport;RP-1;2030-12-31;Matete;2024-03-01",
                "0002;physique;Essai;Deux;Ben;M;Carte d'électeur;RP-2;;Matete;2025-06-10",
                "0003;morale;Atelier d'essai;;;;;;;;2025-01-15"],
    "comptes": ["numero;membre;produit;devise;ouvert_le;solde", "0001-01;0001;EAV-CDF;CDF;2024-03-01;250 000,00", "0002-01;0002;EAV-CDF;CDF;2025-06-10;0",
                "0003-01;0003;EAV-USD;USD;2025-01-15;100"],
    "parts": ["membre;nombre", "0001;2"],
    "credits": ["numero;membre;produit;capital_restant;date_deblocage;duree_mois;degre;provision;interets_hors_bilan",
                "MF/1;0001;L001;1000000;2026-06-01;12;1;0;0", "MF/2;0002;L001;400000;2026-02-01;6;2;100000;20000"],
    "echeances": ["credit;rang;date_due;capital;interet", "MF/1;6;2026-12-01;500000;25000", "MF/1;7;2027-01-01;500000;12500", "MF/2;5;2026-07-01;400000;10000"],
    "balance": ["compte;devise;debit;credit", "570;CDF;500000;0", "329;CDF;1000000;0", "3900;CDF;400000;0", "0630;CDF;20000;0", "330;CDF;0;250000",
                "1030;CDF;0;10000", "3800;CDF;0;100000", "096;CDF;0;20000", "1110;CDF;0;1540000", "570;USD;100;0", "330;USD;0;100"],
}


def ecrire(dossier, **remplace):
    for nom, l in {**FICHIERS, **remplace}.items():
        (dossier / f"{nom}.csv").write_text("\n".join(l) + "\n", encoding="utf-8")
    return str(dossier)


@pytest.fixture
def installee(monkeypatch):
    vider_journal_securite()
    call_command("installer", **INSTALLATION)
    monkeypatch.setenv("LIKELEMBA_MOT_DE_PASSE", "Depart-2026")
    call_command("definir_mot_de_passe", "admin.essai")
    admin = Client()
    assert admin.post("/api/session", {"login": "admin.essai", "motDePasse": "Depart-2026"}, **H).status_code == 200
    admin.post("/api/session/mot-de-passe", {"ancien": "Depart-2026", "nouveau": "Essai-admin-1", "confirmation": "Essai-admin-1"}, **H)
    ag = admin.get("/api/referentiel").json()["agence"]["id"]
    profils = {p["nom"]: p["id"] for p in admin.get("/api/profils-utilisateurs", **H).json()["profils"]}
    for login, nom, profil in (("c.essai", "Chef Essai", "CHEF D'AGENCE"), ("m.essai", "Comptable Essai", "COMPTABLE")):
        r = admin.post("/api/gestion-utilisateurs", {"nom": nom, "agenceId": ag, "login": login, "motDePasse": "Depart-2026", "confirmation": "Depart-2026",
                                                     "portable": "+243 810 000 001"}, **H)
        assert r.status_code == 200, r.content
        assert admin.post("/api/profils-utilisateurs", {"utilisateurId": val("select id from utilisateur where login = %s", (login,)),
                                                        "profilId": profils[profil]}, **H).status_code == 200
    chef = Client()
    assert chef.post("/api/session", {"login": "c.essai", "motDePasse": "Depart-2026"}, **H).status_code == 200
    chef.post("/api/session/mot-de-passe", {"ancien": "Depart-2026", "nouveau": "Essai-chef-1", "confirmation": "Essai-chef-1"}, **H)
    matete = next(c for c in chef.get("/api/localisation/commune", **H).json()["lignes"] if c["nom"] == "Matete")
    assert chef.post("/api/localisation/quartier", {"parentId": matete["id"], "nom": "Quartier d'essai"}, **H).status_code == 200
    soc = chef.get("/api/societe").json()["institution"]
    r = chef.post("/api/societe", {**soc, "province": "Kinshasa", "ville": "Kinshasa", "commune": "Matete", "quartier": "Quartier d'essai",
                                   "valeurPart": 500000, "partEffet": "2026-01-01"}, **H)
    assert r.status_code == 200, r.content
    for code, d in (("EAV-CDF", "CDF"), ("EAV-USD", "USD")):
        r = chef.post("/api/produits-epargne", {"numero": 2 if d == "CDF" else 3, "code": code, "famille": "EPARGNE", "libelle": f"Épargne à vue {d}", "devise": d,
                                                "soldeMinimum": 0, "nbMaxComptes": 1, "operer": True, "depotCheque": False, "caution": False, "nantissement": False,
                                                "calculerInteret": False, "soldeNegatif": False, "repartitionGroupe": False, "actif": True}, **H)
        assert r.status_code == 200, r.content
    for url, corps in (("/api/produits-credit", PRODUIT), ("/api/journees", {"date": "2026-11-05"}), ("/api/cours", {"devise": "USD", "jour": "2026-11-05", "cours": 2850})):
        r = chef.post(url, corps, **H)
        assert r.status_code == 200, r.content


def test_reprise_essai_puis_application(installee, tmp_path):
    d = ecrire(tmp_path)
    with pytest.raises(CommandError, match="une autre"):
        call_command("reprendre", d, saisi_par="m.essai", valide_par="m.essai")
    call_command("reprendre", d, saisi_par="m.essai", valide_par="c.essai")                     # essai à blanc : rien n'est gardé
    assert val("select count(*) from tiers") == 0 and val("select count(*) from ecriture") == 0
    call_command("reprendre", d, saisi_par="m.essai", valide_par="c.essai", appliquer=True)
    assert val("select count(*) from tiers") == 3 and val("select count(*) from compte_depot") == 3
    assert val("select count(*) from ecriture e join journal j on j.id = e.journal_id where j.code = 'AN'") == 1
    assert val("select coalesce(sum(case when sens = 'D' then montant_cdf else -montant_cdf end), 0) from ligne_ecriture") == 0
    from noyau.services import parts_du_tiers, solde_contrat
    t1 = val("select id from tiers where numero = '0001'")
    assert parts_du_tiers(t1) == 2
    assert solde_contrat(f"depot:{val("select id from compte_depot where numero = '0001-01'")}", "CDF", "C") == 25_000_000
    assert solde_contrat(f"depot:{val("select id from compte_depot where numero = '0003-01'")}", "USD", "C") == 10_000
    c2 = val("select id from credit where numero = 'MF/2'")
    assert solde_contrat(f"credit:{c2}", "CDF", "D") == 40_000_000 - 10_000_000     # capital au débit, provision au crédit, hors bilan qui s'annule
    assert val("select degre_comptable || '|' || provision || '|' || interets_hors_bilan || '|' || statut from credit where id = %s", (c2,)) == "2|10000000|2000000|debloque"
    assert val("select sum(capital) from echeance e join credit c on c.id = e.credit_id where c.numero = 'MF/1'") == 100_000_000
    with pytest.raises(CommandError, match="qu'une fois"):
        call_command("reprendre", d, saisi_par="m.essai", valide_par="c.essai", appliquer=True)


def test_reprise_refuse_les_incoherences(installee, tmp_path):
    bal = FICHIERS["balance"]
    with pytest.raises(CommandError, match="ne s'équilibrent pas en CDF"):
        call_command("reprendre", ecrire(tmp_path, balance=bal[:-3] + bal[-2:]), saisi_par="m.essai", valide_par="c.essai")
    with pytest.raises(CommandError, match=r"Compte 330 en CDF : balance -250000.00, détail -240000.00"):
        call_command("reprendre", ecrire(tmp_path, comptes=FICHIERS["comptes"][:1] + ["0001-01;0001;EAV-CDF;CDF;2024-03-01;240000"] + FICHIERS["comptes"][2:]),
                     saisi_par="m.essai", valide_par="c.essai")
    with pytest.raises(CommandError, match="échéances n'égale pas"):
        call_command("reprendre", ecrire(tmp_path, echeances=FICHIERS["echeances"][:-1] + ["MF/2;5;2026-07-01;300000;10000"]), saisi_par="m.essai", valide_par="c.essai")
    with pytest.raises(CommandError, match="Type de pièce non admis"):
        call_command("reprendre", ecrire(tmp_path, membres=FICHIERS["membres"][:2] + ["0002;physique;Essai;Deux;Ben;M;Badge;RP-2;;Matete;2025-06-10"] + FICHIERS["membres"][3:]),
                     saisi_par="m.essai", valide_par="c.essai")
    assert val("select count(*) from tiers") == 0 and val("select count(*) from ecriture") == 0
