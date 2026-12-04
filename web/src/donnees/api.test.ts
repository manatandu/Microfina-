import { beforeEach, describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { composerNumeroCompte, composerPiece, api, _remplacer, _etat, _poster, compteParts, enrolementVide, calculRuptureDat, exemplesDemo, rib, numeroRib, echeanceCip } from "./api";

/** Mentions de l'identité et de la pièce exigées à l'enrôlement (Instr. BCC 15, art. 12 et 13 ; registre S37-1) */
const IDENTITE = { prenom: "Marie", naissance: "1990-01-15", lieuNaissance: "Kinshasa", adresse: "Matete, avenue Kinsaku 12", pieceDelivreeLe: "2024-01-10",
  pieceLieu: "Kinshasa", pieceAutorite: "DGM", pieceExpire: "2030-01-10", objetRelation: "Épargne et crédit", origineFonds: "Revenus du commerce" };   // A8
const PNG = "data:image/png;base64,iVBORw0KGgo=";
const ADRESSE_KIN = { province: "Kinshasa", ville: "Kinshasa", commune: "Matete", quartier: "Kinsaku" };   // adresse d'une agence de la graine (registre T375)
// mentions d'un représentant, comme pour le client (loi 22/068, art. 33 ; Instr. BCC 15, art. 13 et 16 ; confrontation du 21/11/2026, E1),
// avec la copie de sa pièce et de son pouvoir (Instr. BCC 15, art. 12, al. 2 et 29 ; loi 22/068, art. 33, al. 2)
const REP = { naissance: "1980-05-02", lieuNaissance: "Kinshasa", pieceDelivreeLe: "2024-01-10", pieceLieu: "Kinshasa", pieceAutorite: "DGM", pieceExpire: "2030-01-10",
  province: "Kinshasa", ville: "Kinshasa", commune: "Matete", quartier: "Kinsaku", qualite: "Gérant", copiePiece: PNG, copiePouvoir: PNG };
// activité d'une personne morale ou d'un groupe doté de la personnalité juridique (Instr. BCC 15, art. 17 ; loi 22/068, art. 34, al. 3)
const ACTIVITE = { secteurActivite: "Tertiaire", typeActivite: "Commerce, vente et grande distribution" };
const ASBL = "Association sans but lucratif à caractère culturel, social, éducatif ou économique";
// A12 : donneur d'ordre et bénéficiaire d'un virement (loi 22/068, art. 57 et 61)
const PARTIES = { donneurOrdre: { nom: "Entreprise Lukaku SARL", compte: "RAW-0001-USD", identification: "Gombe, avenue du Port 4", institution: "Rawbank" },
  beneficiaire: { nom: "Kalala Mbuyi Josée", compte: "TMB-778-USD" } };
import { aujourdhui } from "../lib/dates";
import { liasseClasseur } from "../lib/liasse";
import { graine } from "./graine";
import { fraisDuCout } from "../ecrans/ContratPret";
import { mentionAgrement } from "../composants/Documents";
import { enClair } from "../lib/enclair";
import type { DepotTerme, Representant, Tiers } from "./types";
import { totalComptage, type Comptage, type Devise } from "@design/montant.js";

const connecter = (login: string) => api.session.ouvrir(login);
/** Instr. BCC 008, art. 16 (registre T29) : les droits se donnent par l'administrateur sécurité ; la session d'avant revient ensuite */
const adm = new Proxy(api, { get: (o, k) => new Proxy((o as unknown as Record<string, Record<string, (...a: unknown[]) => Promise<unknown>>>)[k as string]!, {
  get: (m, f) => async (...a: unknown[]) => { const avant = _etat().session; await connecter("gmbuyi"); try { return await m[f as string]!(...a); } finally { _etat().session = avant; } } }) }) as typeof api;
let n = 0;
const cle = () => `cle-${++n}`;
/** Profil de risque évalué avant le visa (Instr. BCC 15, art. 33, al. 2 ; loi 22/068, art. 47, al. 1), posé s'il manque, comme la conformité l'aurait fait.
 *  Les essais de la règle elle-même appellent api.tiers.viser. Comme serveur/tests/test_tranche.py (profiler). */
function viserClient(id: number, v?: Parameters<typeof api.tiers.viser>[1]) {
  const e = _etat(), t = e.tiers.find((x) => x.id === id);
  if (t && !e.profilsRisque.some((x) => x.tiersId === id))
    e.profilsRisque.push({ id: Math.max(0, ...e.profilsRisque.map((x) => x.id)) + 1, tiersId: id, niveau: "faible", motif: "Essai", evalueLe: t.dateDemande || "2026-11-05", evaluePar: t.creePar });
  return api.tiers.viser(id, v);
}
/** Plan d'allègement, point 7.2 (registre T138) : la saisie attend dans « Opérations en attente » ; visée par le chef, validée par une troisième personne
 *  (le droit S114 donné au profil de l'agent de crédit par l'administrateur sécurité) ; rend ce que l'opération a produit, la session d'avant revenue */
async function parLaFile<T>(o: { id: number; differee: true; statut: string }): Promise<T> {
  expect([o.differee, o.statut]).toEqual([true, "saisie"]);
  const avant = _etat().session;
  await connecter("jpmukendi"); await api.attente.suivre(o.id, "visa");
  await connecter("lkabeya");   // le chef comptable valide (Instr. BCC 008, art. 66 ; registre T271)
  try { return ((await api.attente.suivre(o.id, "validation")) as { resultat?: unknown }).resultat as T; } finally { _etat().session = avant; }
}

async function journeeOuverte() {
  await connecter("jpmukendi");
  const j = await api.journees.ouvrir("2026-11-05");
  await connecter("engalula");
  const s = await api.caisses.ouvrir(2);
  return { j, s };
}

const PRODUIT_CREDIT = { typeProduit: "CNO", numero: "L001", nom: "Crédit commerce", devise: "CDF", modeCalcul: "Dégressif", typeInteret: "Fixe", tauxInteret: "2,5", tauxDiffere: 2,
  montantMin: 100000, montantMax: 5000000, dureeMin: 3, dureeMax: 12, differeMin: 0, differeMax: 2, interetMin: 1, interetMax: 4, clientPhysique: true, periodicite: "M",
  modeDiffere: "Réparti", paiementInteret: "Normal", interetAnticipation: false, ageMax: 65, epargneNature: "Taux", epargneValeur: 10, categorie: "Prêt commercial",
  penaliteAnticipation: 50, frais: [{ typeFrais: "Frais de dossier", nature: "Taux", valeur: 1, compte: "71520000" }] };
// Plan d'allègement, point 6.1 : vérification (montant ressaisi sans le voir, Centrale des risques, avis) et décision (commission de crédit d'une COOPEC)
const VERIF = { avis: "accepte", montant: 100000000, consultationCrLe: "2026-11-05", consultationCrRef: "CR-1" };
const DECISION = { membres: ["Mbala", "Ilunga", "Kabeya"].map((nom) => ({ nom, avis: "accepte" })), referencePv: "PV-1" };
/** Ce que la mise en place demandait se saisit à la demande : objet, compte d'épargne obligatoire du membre (comme le serveur) */
async function infosCredit(objet: number) {
  return { objetId: objet, compteEpargneId: (await api.tiers.comptes(1)).filter((c) => c.devise === "CDF").sort((a, b) => a.numero.localeCompare(b.numero))[0]!.id };
}
/** Autorisation préalable de la BCC d'un changement de catégorie, des statuts ou de l'affiliation (Instr. BCC 41, art. 4, 5 et 31 ; registre T273) */
const autorisationBcc = (n: number) => ({ autorisationModifReference: `BCC/DSIF/2026/${n}`, autorisationModifLe: "2026-11-05" });
/** Un arrêté des fonds propres posé pour éprouver les plafonds ; à l'écran, le montant se calcule sur la balance (registre T272) */
function arreterFondsPropres(dateArrete: string, montant: number) {
  _etat().fondsPropres = [..._etat().fondsPropres.filter((f) => f.dateArrete !== dateArrete), { dateArrete, montant, saisiPar: 2 }];
}
/** Journée ouverte, demande complète de Kalala (1 000 000 CDF sur 12 mois), vérifiée par la responsable crédit */
async function demandeVerifiee(produit: Record<string, unknown> = PRODUIT_CREDIT, infos: Record<string, unknown> = {}) {
  await journeeOuverte();
  await connecter("jpmukendi");
  const pid = (await api.produitsCredit.enregistrer(produit)).produits[0]!.id;
  const objet = (await api.credit.enregistrer("objets", { libelle: "Achat de marchandises" })).lignes.find((x) => x.libelle === "Achat de marchandises")!.id;
  await api.tiers.creerConsentement(1, { code: "CR", dateDebut: "2026-01-01", dateFin: "", commentaire: "" });
  arreterFondsPropres("2026-10-31", 100000000000);
  await connecter("bkasongo");
  const ctx = await api.dossiers.contexte();
  const pr = ctx.provinces.find((x) => x.nom === "Kinshasa")!.id, vi = ctx.villes.find((x) => x.provinceId === pr)!.id;
  const e = { nbHommes: 0, nbFemmes: 1, montantHommes: 0, montantFemmes: 100000000, nbGroupes: 0 };
  const x = await api.dossiers.demander({ produitId: pid, tiersId: 1, duree: 12, provinceId: pr, villeId: vi, ...e, ressaisie: e, consentementLe: "2026-11-01", consentementRef: "CR-1", consentementBic: true, ...(await infosCredit(objet)), ...infos });
  await connecter("stshibanda");   // la responsable crédit vérifie, le chef décide (Instr. BCC 008, art. 66 ; registre CR-28)
  await api.dossiers.controler(x.id, VERIF);
  return x.id;
}
/** Demande vérifiée puis décidée : le crédit naît à la décision et attend le visa du service financier (plan 6.1) */
async function creditMisEnPlace(produit: Record<string, unknown> = PRODUIT_CREDIT, infos: Record<string, unknown> = {}) {
  const did = await demandeVerifiee(produit, infos);
  await connecter("jpmukendi");
  return (await api.dossiers.approuver(did, { montantApprouve: 100000000, ...DECISION })).creditId!;
}
async function soldeCdfGrandLivre() {
  return (await api.etats.journal()).flatMap((e) => e.lignes).reduce((s, l) => s + (l.sens === "D" ? l.montantCdf : -l.montantCdf), 0);
}

// Chef comptable : valide (S114) et vise pour le service financier (S90), distinct de celui qui saisit ou débloque (Instr. BCC 008, art. 66 ; registre T271)
beforeEach(() => { _remplacer(graine()); _etat().utilisateurs.push({ id: 8, login: "lkabeya", profilId: 6, nom: "Lucie Kabeya", roles: ["chef_comptable"], agenceId: 1 }); });
// Écart E03 (décision du porteur, 15/11/2026) : pas de visa d'une personne physique sans copie de sa pièce. Les enrôlements des tests la déposent par défaut.
const COPIE_PIECE = "data:image/png;base64,iVBORw0KGgo=";
const creerOrigine = api.tiers.creer;
api.tiers.creer = ((d, images = {}, prospectId) => creerOrigine(d, { copiePiece: COPIE_PIECE, justificatifAdresse: COPIE_PIECE, ...images }, prospectId)) as typeof api.tiers.creer;

/** Les essais des référentiels partent de pages vides : on retire les données de démonstration de la graine (replica/demonstration.json), comme le serveur */
function sansDonneesDemo() { _etat().referentiels = {}; }

describe("graine", () => {
  it("la caisse contient exactement l'épargne et les parts reprises", async () => {
    await connecter("plumbala");                     // la balance se lit avec son droit (registre T212)
    const b = await api.etats.balance();
    const s = (c: string, d: string) => b.filter((x) => x.compte.startsWith(c) && x.devise === d).reduce((t, x) => t + x.debit - x.credit, 0);
    expect(s("570", "USD")).toBe(-(s("330", "USD")));
    expect(s("570", "CDF")).toBe(-(s("330", "CDF") + s("1030", "CDF")));
    expect(await soldeCdfGrandLivre()).toBe(0);
  });
});

describe("journée de guichet", () => {
  it("reçu : en-tête de l'institution, original puis duplicatas numérotés (point B12, registre T215)", async () => {
    await journeeOuverte();
    const o = await api.guichet.depot({ cle: cle(), compteId: 2, montant: 5000000, coupures: { 20000: 2, 10000: 1 } });
    const r = await api.operations.recu(o.id);
    expect([r.entete.nom.length > 0, r.agence.length > 0]).toEqual([true, true]);
    const x1 = await api.impressions.noter({ document: "recu", objet: o.id }), x2 = await api.impressions.noter({ document: "recu", objet: o.id });
    expect([x1.exemplaire, x1.duplicata, x2.exemplaire, x2.duplicata]).toEqual([1, 0, 2, 1]);
    await expect(api.impressions.noter({ document: "recu", objet: 99999 })).rejects.toThrow("Document inconnu");
    await connecter("gmbuyi");
    await expect(api.impressions.noter({ document: "recu", objet: o.id })).rejects.toThrow("Droit manquant");
  });
  it("relevé et demande d'adhésion : au journal comme le reçu ; en-tête avec l'agrément (point B12, registre T217)", async () => {
    await journeeOuverte();
    const e = await api.impressions.entete();
    expect([e.nom.length > 0, "agrement" in e]).toEqual([true, true]);
    const r = await api.releves.editer(2, "2020-01-01", "2026-11-05");                 // le caissier tient le relevé (S64)
    const n = [await api.impressions.noter({ document: "releve", objet: r.releveId }), await api.impressions.noter({ document: "releve", objet: r.releveId })];
    expect(n.map((x) => x.exemplaire)).toEqual([1, 2]);
    await expect(api.impressions.noter({ document: "demande_adhesion", objet: 1 })).rejects.toThrow("Droit manquant");   // le visa des membres (S40) n'est pas au guichet
    await connecter("jpmukendi");
    expect((await api.impressions.noter({ document: "demande_adhesion", objet: 1 })).exemplaire).toBe(1);
  });
  it("règles de connexion : expiration, historique et profils au second facteur, tenus par la gestion des accès (registre T218)", async () => {
    await connecter("gmbuyi");
    const r = await api.securite.regles();
    expect([r.motDePasseJours, r.motDePasseHistorique, r.profils.some((p) => p.secondFacteur)]).toEqual([0, 5, false]);
    await expect(api.securite.definirMotsDePasse({ jours: 10, historique: 5, profils: [] })).rejects.toThrow("de 30 à 365 jours");
    await expect(api.securite.definirMotsDePasse({ jours: 0, historique: 13, profils: [] })).rejects.toThrow("de 0 à 12");
    await expect(api.securite.definirMotsDePasse({ jours: 0, historique: 3, profils: [99999] })).rejects.toThrow("Profil inconnu");
    const apres = await api.securite.definirMotsDePasse({ jours: 90, historique: 3, profils: [r.profils[0]!.id] });
    expect([apres.motDePasseJours, apres.motDePasseHistorique, apres.profils[0]!.secondFacteur]).toEqual([90, 3, true]);
    await connecter("engalula");
    await expect(api.securite.regles()).rejects.toThrow("Droit manquant");
  });
  it("dépôt puis retrait : grand livre équilibré, caisse et compte à jour", async () => {
    const { s } = await journeeOuverte();
    await api.guichet.depot({ cle: cle(), compteId: 2, montant: 5000000, coupures: { 20000: 2, 10000: 1 } });
    const c = (await api.tiers.comptes(1)).find((x) => x.id === 2)!;
    expect(c.solde).toBe(341250000 + 5000000);
    await api.guichet.retrait({ cle: cle(), compteId: 1, montant: 45000, coupures: { 100: 4, 50: 1 } });
    expect((await api.tiers.comptes(1)).find((x) => x.id === 1)!.solde).toBe(1428600 - 45000);
    expect((await api.caisses.theorique(s.id, "USD"))[100]).toBe(136);
    expect(await soldeCdfGrandLivre()).toBe(0);
  });

  it("validation (S80-2) : la case Compte Comptable suit le solde du compte du guichet", async () => {
    const { s } = await journeeOuverte();
    const avant = await api.caisses.soldeComptable(s.id, "CDF");
    await api.guichet.depot({ cle: cle(), compteId: 2, montant: 5000000, coupures: { 20000: 2, 10000: 1 } });
    expect(await api.caisses.soldeComptable(s.id, "CDF")).toBe(avant + 5000000);
  });

  it("guichet (S08) : retrait au-delà du plafond en attente du visa puis payé (S08-5), avertissement au-delà du maximum (S08-4)", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const g = (await api.guichets.lire()).guichets.find((x) => x.id === 2)!;
    const plafonds = Object.fromEntries(Object.entries({ CDF: { maximum: 0, retrait: 0 }, USD: { maximum: 0, retrait: 0 }, ...g.plafonds }).map(([d, v]) => [d, { maximum: v.maximum ?? 0, retrait: v.retrait ?? 0 }]));
    await api.guichets.enregistrer({ ...g, designation: g.nom, plafonds: { ...plafonds, USD: { maximum: 100000, retrait: 30000 } } }, 2);
    await connecter("engalula");
    const p = { cle: cle(), compteId: 1, montant: 45000, coupures: { 100: 4, 50: 1 } };
    const r = await api.guichet.retrait(p);
    expect([r.statut, r.ecritureId]).toEqual(["visa_requis", undefined]);
    expect((await api.guichet.retrait(p)).id).toBe(r.id);
    await expect(api.guichet.retrait({ ...p, cle: cle() })).rejects.toThrow("déjà en attente");
    await connecter("lkabeya");
    expect((await api.operations.retraitsPlafond()).map((x) => [x.montant, x.devise])).toEqual([[45000, "USD"]]);
    await connecter("jpmukendi");
    await api.operations.viser(r.id);
    await connecter("engalula");
    const paye = await api.guichet.retrait({ ...p, cle: cle() });
    expect([paye.id, paye.statut, !!paye.ecritureId]).toEqual([r.id, "validee", true]);
    const v = await api.guichet.depot({ cle: cle(), compteId: 1, montant: 10000, coupures: { 100: 1 } });
    expect(v.avertissement).toContain("maximum autorisé (1 000 USD)");
    expect(await soldeCdfGrandLivre()).toBe(0);
  });

  it("Voir solde client (S10) : soldes masqués au guichet sans la case (registre S10-1), visibles pour le chef", async () => {
    await journeeOuverte();
    expect((await api.tiers.comptes(1)).every((c) => !c.masque && c.solde > 0)).toBe(true);
    await connecter("jpmukendi");
    const a = (await api.guichets.affectations()).utilisateurs.find((x) => x.login === "engalula")!;
    await api.guichets.retirer(a.id);
    await api.guichets.affecter({ utilisateurId: a.id, guichetId: 2, voirSolde: false, voirSoldeVip: false });
    expect((await api.tiers.comptes(1)).every((c) => !c.masque)).toBe(true);
    await connecter("engalula");
    expect((await api.tiers.comptes(1)).every((c) => c.masque)).toBe(true);
  });

  it("journées en attente de comptabilisation (S12, T14) : au plus « Journée Maxi ouvert », comptabilisées dans l'ordre des dates", async () => {
    await connecter("jpmukendi");
    const j1 = await api.journees.ouvrir("2026-11-05");
    await expect(api.journees.ouvrir("2026-11-06")).rejects.toThrow("Journée Maxi ouvert atteinte (1)");
    const i = await api.societe.lire();
    await api.societe.enregistrer({ ...i.institution, journeeMax: 2 });
    const j2 = await api.journees.ouvrir("2026-11-06");
    await expect(api.journees.ouvrir("2026-11-09")).rejects.toThrow("Journée Maxi ouvert atteinte (2)");
    await connecter("engalula");
    expect((await api.caisses.ouvrir(2)).journeeId).toBe(j2.id);
    await connecter("jpmukendi");
    await expect(api.journees.fermer(j2.id)).rejects.toThrow("Comptabiliser d'abord la journée du 05/11/2026");
    expect((await api.journees.fermer(j1.id)).statut).toBe("fermee");
  });

  it("compte de la part selon la nature juridique (registre S16-13 ; PCCI, compte 103)", () => {
    const t = (type: "physique" | "morale" | "groupe", typeClient: string) => ({ type, typeClient }) as Parameters<typeof compteParts>[0];
    expect([t("physique", "Client"), t("groupe", "Groupement solidaire"), t("groupe", "Association"), t("groupe", "ONG"), t("morale", "Administration centrale")].map(compteParts))
      .toEqual(["1030", "1031", "1032", "1032", "1032"]);
  });

  it("part sociale (S16, registre S16-11) : ligne des frais d'adhésion au compte 103 du membre, une seule valeur (loi 002/2002, art. 20)", async () => {
    await connecter("jpmukendi");
    const p = api.parametrage;
    expect((await p.lireFrais()).adhesion.some((x) => x.compte?.startsWith("103"))).toBe(false);   // la part suit la fiche Société (plan 2.18 ; T134)
    expect((await api.referentiel.contexte()).valeurPart).toBe(400000);
    await expect(p.modifierParametrage("adhesion", 1, { nature: "Montant", valeur: 500000, compte: "10300000" })).rejects.toThrow("Info société");
    await expect(p.creerFrais({ typeOperation: "ADHESION", libelle: "Autre part", fondement: "part_sociale" })).rejects.toThrow("Info société");
    const s = (await api.societe.lire()).institution;
    await expect(api.societe.enregistrer({ ...s, valeurPart: 500000, partEffet: "" })).rejects.toThrow("date d'effet");
    await expect(api.societe.enregistrer({ ...s, valeurPart: 500000, partEffet: "2026-11-01" })).rejects.toThrow("Modification des statuts");   // Instr. BCC 41, art. 31 (T273)
    await api.societe.enregistrer({ ...s, valeurPart: 500000, partEffet: "2026-11-01", ...autorisationBcc(90) });
    expect([(await api.referentiel.contexte()).valeurPart, (await api.societe.lire()).institution.partEffet]).toEqual([500000, "2026-11-01"]);
  });

  it("la même clé ne paie pas deux fois", async () => {
    await journeeOuverte();
    const k = cle(), p = { cle: k, compteId: 1, montant: 10000, coupures: { 100: 1 } };
    const a = await api.guichet.retrait(p), b = await api.guichet.retrait(p);
    expect(a.id).toBe(b.id);
    expect((await api.etats.journal()).length).toBe(2);
  });

  it("examen renforcé (écart E01) : 10 000 USD en espèces attendent la conformité, quatre yeux, autorisation, opération faite, déclaration", async () => {
    await journeeOuverte();
    const op = { compteId: 1, montant: 1000000, coupures: { 100: 100 } };   // 10 000 USD
    await expect(api.guichet.depot({ cle: cle(), ...op })).rejects.toThrow("Examen renforcé requis");
    const d = { type: "depot" as const, tiersId: 1, compteId: 1, montant: 1000000, devise: "USD" };
    await expect(api.conformite.demander({ ...d, cle: cle(), montant: 500000 })).rejects.toThrow("Sous le seuil");
    const e = await api.conformite.demander({ ...d, cle: cle() });
    expect([e.numero, e.statut, e.cumulUsd]).toEqual([1, "a_examiner", 10000]);
    await expect(api.guichet.depot({ cle: cle(), ...op })).rejects.toThrow("attend la conformité");
    await expect(api.conformite.lister()).rejects.toThrow("Droit manquant");          // confidentiel : la caissière ne lit pas les examens
    await expect(api.conformite.examiner(e.id, { decision: "autorise" })).rejects.toThrow("Droit manquant");
    await connecter("rngoy");
    await expect(api.conformite.examiner(e.id, { decision: "autorise", origineFonds: "Vente de stock" })).rejects.toThrow("Destination des fonds, Objet");
    await expect(api.conformite.declarer(e.id, { date: "2026-11-05", reference: "X" })).rejects.toThrow("Examiner d'abord");
    const a = await api.conformite.examiner(e.id, { decision: "autorise", origineFonds: "Vente de stock", destinationFonds: "Épargne", objet: "Dépôt de la recette" });
    expect([a.statut, a.examinePar]).toEqual(["autorise", "Ruth Ngoy"]);
    expect((await api.conformite.lister("a_declarer")).map((x) => x.numero)).toEqual([1]);
    await connecter("engalula");
    const o = await api.guichet.depot({ cle: cle(), ...op });
    expect(o.statut).toBe("validee");
    await expect(api.guichet.depot({ cle: cle(), ...op })).rejects.toThrow("Examen renforcé requis");   // l'autorisation sert une fois
    await connecter("rngoy");
    expect((await api.conformite.lister("autorise"))[0]!.operationFaite).toBe(true);
    const dc = await api.conformite.declarer(e.id, { date: "2026-11-05", reference: "CENAREF-2026-118" });
    expect([dc.declareLe, (await api.conformite.lister("a_declarer")).length]).toEqual(["2026-11-05", 0]);
    expect((await api.conformite.rapport(e.id)).examen.objet).toBe("Dépôt de la recette");
    // un examen refusé est une tentative : il entre dans la liste à déclarer (loi 22/068, art. 92 ; confrontation du 21/11/2026, E6)
    await connecter("engalula");
    const e3 = await api.conformite.demander({ ...d, cle: cle(), montant: 1200000 });
    await connecter("rngoy");
    const rf = await api.conformite.examiner(e3.id, { decision: "refuse", origineFonds: "Non justifiée", destinationFonds: "Épargne", objet: "Dépôt", observations: "Origine des fonds non justifiée" });
    expect(rf.statut).toBe("refuse");
    expect((await api.conformite.lister("a_declarer")).map((x) => x.id)).toEqual([e3.id]);
    await api.conformite.declarer(e3.id, { date: "2026-11-05", reference: "CENAREF-2026-119" });
    expect((await api.conformite.lister("a_declarer")).length).toBe(0);
  });

  it("examen renforcé : le rapport porte le donneur d'ordre, vide quand le titulaire opère (loi 22/068, art. 54, al. 3 ; Instr. BCC 15 bis, art. 7)", async () => {
    await journeeOuverte();
    const d = { type: "depot" as const, tiersId: 1, compteId: 1, montant: 1000000, devise: "USD" };
    const e = await api.conformite.demander({ ...d, cle: cle(), donneurOrdre: "  Kabongo   Paul " });
    expect(e.donneurOrdre).toBe("Kabongo Paul");
    expect((await api.conformite.demander({ ...d, cle: cle(), montant: 1100000 })).donneurOrdre).toBe("");   // le titulaire verse lui-même
    await connecter("rngoy");
    expect((await api.conformite.lister("a_examiner")).map((x) => x.donneurOrdre)).toEqual(["", "Kabongo Paul"]);
    expect((await api.conformite.rapport(e.id)).examen.donneurOrdre).toBe("Kabongo Paul");
  });

  it("examen renforcé : les espèces du client se cumulent dans toutes les agences, à la même date comptable (Instr. BCC 15 bis, art. 1er ; registre E01-1)", async () => {
    const { s } = await journeeOuverte();
    const depot = (m: number) => api.guichet.depot({ cle: cle(), compteId: 1, montant: m, coupures: { 100: m / 10000 } });
    const o = await depot(600000);                                                     // 6 000 USD
    // ce versement est passé dans une autre agence, à la même date comptable
    const E = _etat(), j2 = { id: Math.max(...E.journees.map((x) => x.id)) + 1, date: "2026-11-05", statut: "fermee" as const };
    const s2 = { ...E.sessions.find((x) => x.id === s.id)!, id: Math.max(...E.sessions.map((x) => x.id)) + 1, journeeId: j2.id, statut: "fermee" as const };
    E.journees.unshift(j2); E.sessions.push(s2); E.operations.find((x) => x.id === o.id)!.sessionId = s2.id;
    await expect(depot(500000)).rejects.toThrow("Examen renforcé requis");          // 6 000 + 5 000 USD
    await depot(300000);                                                               // 6 000 + 3 000 USD : sous le seuil
    j2.date = "2026-11-04";                                                            // une autre date comptable : hors du cumul
    expect((await depot(500000)).statut).toBe("validee");
  });

  it("déclarations systématiques (loi 22/068, art. 92 bis ; registre T38) : cumul du mois par client et par sens, déclaration notée, complément", async () => {
    await journeeOuverte(); await connecter("engalula");
    const depot = (m: number) => api.guichet.depot({ cle: cle(), compteId: 5, montant: m, coupures: { 10000: m / 1000000 } });
    await depot(2000000); await depot(1000000);   // 20 000 et 10 000 CDF
    const tid = _etat().comptes.find((c) => c.id === 5)!.tiersId;
    await expect(api.conformite.systematiques(2026, 11)).rejects.toThrow("Droit manquant");   // confidentiel
    await connecter("rngoy");
    const ligne = async () => (await api.conformite.systematiques(2026, 11)).lignes.find((x) => x.tiersId === tid && x.sens === "entree");
    expect(await ligne()).toBeUndefined();   // très loin de 10 000 USD
    // essai : avec un dollar à 0,30 CDF, 30 000 CDF valent 100 000 USD
    const Ec = _etat(), coursAvant = Ec.coursListe, bas = () => { Ec.coursListe = coursAvant.map((x) => (x.devise === "USD" ? { ...x, cours: 0.3 } : x)); }, haut = () => { Ec.coursListe = coursAvant; };
    bas();
    const l = (await ligne())!;
    // le client avait déjà une entrée de 89 000 CDF dans le mois (graine) : trois opérations, 119 000 CDF
    expect([l.operations, l.totalUsd, l.plusGrosseUsd, l.modes, l.statut, l.declarations]).toEqual([3, 396666.67, 296666.67, "Espèces", "a_declarer", []]);
    const d = { tiersId: tid, annee: 2026, mois: 11, sens: "entree", date: "2026-11-05", reference: "CENAREF-S-1" };
    await expect(api.conformite.declarerSystematique({ ...d, reference: "" })).rejects.toThrow("référence");
    await expect(api.conformite.declarerSystematique({ ...d, sens: "autre" })).rejects.toThrow("Ligne inconnue");
    await expect(api.conformite.declarerSystematique({ ...d, sens: "sortie" })).rejects.toThrow("Sous le seuil");
    await api.conformite.declarerSystematique(d);
    expect([(await ligne())!.statut, (await ligne())!.declarations[0]!.reference]).toEqual(["declaree", "CENAREF-S-1"]);
    await expect(api.conformite.declarerSystematique(d)).rejects.toThrow("déjà notée");
    // un nouveau versement dans le même mois : la déclaration est à compléter
    haut(); await connecter("engalula"); await depot(1000000); await connecter("rngoy"); bas();
    expect([(await ligne())!.operations, (await ligne())!.statut]).toEqual([4, "a_completer"]);
    await api.conformite.declarerSystematique({ ...d, reference: "CENAREF-S-2" });
    expect([(await ligne())!.declarations.map((x) => x.reference), (await ligne())!.statut]).toEqual([["CENAREF-S-1", "CENAREF-S-2"], "declaree"]);
    haut();
  });

  it("déclarations de soupçon (loi 22/068, art. 92 à 94) : registre, rubriques de l'art. 94, confirmation écrite, accusé de réception, confidentiel", async () => {
    await journeeOuverte(); await connecter("bkasongo");
    await expect(api.conformite.soupcons()).rejects.toThrow("Droit manquant");
    await connecter("rngoy");
    expect(await api.conformite.soupcons()).toEqual([]);
    const d = { membre: "0412-000318", nature: "tentative", description: "Retrait de 9 500 USD demandé trois jours de suite", personnes: "Le titulaire, seul",
      raisons: "Montants juste sous le seuil, sans rapport avec l'activité connue", delai: "", transmiseLe: "2026-11-05", moyen: "telephone" };
    await expect(api.conformite.declarerSoupcon({ ...d, nature: "" })).rejects.toThrow("nature");
    await expect(api.conformite.declarerSoupcon({ ...d, description: "", raisons: "" })).rejects.toThrow("Description de l'opération, Raisons");
    await expect(api.conformite.declarerSoupcon({ ...d, membre: "9999-999999" })).rejects.toThrow("N° client inconnu");
    await expect(api.conformite.declarerSoupcon({ ...d, transmiseLe: "2026-12-01" })).rejects.toThrow("journée ouverte");
    await expect(api.conformite.declarerSoupcon({ ...d, moyen: "fax" })).rejects.toThrow("moyen");
    // Loi 22/068, art. 94 ; Instr. BCC 15, art. 94 : opération déjà exécutée ou à exécuter ; pour celle-ci, le délai dans lequel elle doit l'être
    await expect(api.conformite.declarerSoupcon({ ...d, nature: "inconnue" })).rejects.toThrow("À remplir : nature (opération exécutée, opération à exécuter ou tentative).");
    await expect(api.conformite.declarerSoupcon({ ...d, nature: "a_executer" })).rejects.toThrow("À remplir (loi 22/068, art. 94 ; Instr. BCC 15, art. 94) : délai d'exécution.");
    const x = await api.conformite.declarerSoupcon(d);
    expect([x.numero, x.origine, x.natureLibelle, x.client !== "", x.moyenLibelle, x.accuseLe]).toEqual([1, "Registre", "Tentative", true, "Téléphone", ""]);
    const sansClient = await api.conformite.declarerSoupcon({ ...d, membre: "", nature: "operation", moyen: "ecrit" });   // une personne qui n'est pas cliente
    expect([sansClient.numero, sansClient.client]).toEqual([2, ""]);
    await expect(api.conformite.suivreSoupcon(x.id!, {})).rejects.toThrow("Rien à noter");
    await expect(api.conformite.suivreSoupcon(sansClient.id!, { confirmeeLe: "2026-11-05" })).rejects.toThrow("par téléphone");
    expect((await api.conformite.suivreSoupcon(x.id!, { confirmeeLe: "2026-11-05" })).confirmeeLe).toBe("2026-11-05");
    await expect(api.conformite.suivreSoupcon(x.id!, { confirmeeLe: "2026-11-05" })).rejects.toThrow("déjà notée");
    await expect(api.conformite.suivreSoupcon(x.id!, { accuseLe: "2026-11-05" })).rejects.toThrow("référence");
    await expect(api.conformite.suivreSoupcon(x.id!, { accuseLe: "2026-11-01", accuseReference: "AR-1" })).rejects.toThrow("pas avant la transmission");
    const a = await api.conformite.suivreSoupcon(x.id!, { accuseLe: "2026-11-05", accuseReference: "AR-2026-17" });
    expect([a.accuseReference, a.accuseLe]).toEqual(["AR-2026-17", "2026-11-05"]);
    await expect(api.conformite.suivreSoupcon(x.id!, { accuseLe: "2026-11-05", accuseReference: "AR-2" })).rejects.toThrow("déjà noté");
    expect((await api.conformite.soupcons()).map((r) => r.numero)).toEqual([2, 1]);
    const e = await api.conformite.declarerSoupcon({ ...d, nature: "a_executer", delai: "Retrait annoncé pour le 10/11/2026", moyen: "ecrit" });
    expect([e.numero, e.natureLibelle, e.delai]).toEqual([3, "Opération à exécuter", "Retrait annoncé pour le 10/11/2026"]);
  });

  it("personne politiquement exposée (écart E02) : dossier, autorisation de la conformité avant le visa, quatre yeux, information de la CENAREF", async () => {
    await connecter("bkasongo");
    const t = await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Mbala", postnom: "Kanku", prenom: "Pierre", naissance: "1970-04-02",
      pieceType: "Passeport", pieceNumero: "OP-778899", pieceExpire: "2031-01-01", adresse: "Gombe", personneExposee: true });
    await connecter("jpmukendi");
    await expect(viserClient(t.id)).rejects.toThrow("autorisation de la conformité");
    await connecter("rngoy");
    expect((await api.conformite.ppe()).map((x) => [x.client, x.fonction])).toEqual([["Mbala Kanku Pierre", ""]]);
    await expect(api.conformite.enregistrerPpe(t.id, { fonction: "Député provincial" })).rejects.toThrow("Origine du patrimoine");
    await expect(api.conformite.enregistrerPpe(t.id, { fonction: "Député provincial", originePatrimoine: "Indemnités" })).rejects.toThrow("catégorie et qualité");   // P6
    await api.conformite.enregistrerPpe(t.id, { fonction: "Député provincial", originePatrimoine: "Indemnités parlementaires, ferme à Kasangulu", categorie: "nationale",
      qualite: "Membre du Parlement national ou Assemblée provinciale" });
    await expect(api.conformite.enregistrerPpe(t.id, { autoriser: true })).rejects.toThrow("Quatre yeux");
    await connecter("bkasongo");
    await expect(api.conformite.ppe()).rejects.toThrow("Droit manquant");
    await connecter("plumbala");
    await expect(api.conformite.enregistrerPpe(t.id, { autoriser: true })).rejects.toThrow("Droit manquant");
    // une seconde personne de la conformité autorise (Instr. BCC 008, art. 17 et 22 ; registre T271)
    _etat().utilisateurs.push({ id: 9, login: "cilunga", profilId: 12, nom: "Claire Ilunga", roles: ["conformite"], agenceId: 1 });
    await connecter("cilunga");
    expect((await api.conformite.enregistrerPpe(t.id, { autoriser: true })).autorisePar).toBe("Claire Ilunga");
    expect((await api.conformite.informerPpe(t.id, { date: "2026-11-05", reference: "CENAREF-PPE-07" })).informeLe).toBe("2026-11-05");
    await connecter("jpmukendi");
    expect((await viserClient(t.id)).statut).toBe("actif");
    // Instr. BCC 52, art. 26 : la liste des clients PPE déclarée à la CIP (sous-registre LBC/FT), datée de l'autorisation du dossier, sans délai fixé, comme le serveur
    _etat().dossiersPpe.find((x) => x.tiersId === t.id)!.autoriseLe = "2026-11-05";
    await journeeOuverte(); await connecter("jpmukendi");
    const cip = async (statut = "") => (await api.conformite.cip("2026-11-01", "2026-11-30", statut)).filter((x) => x.type === "personne_exposee");
    expect((await cip()).map((x) => [x.tiersId, x.typeLibelle, x.date, x.echeance, x.enRetard])).toEqual([[t.id, "Personne politiquement exposée", "2026-11-05", "", false]]);
    const dec = (objetId: number, date: string) => api.conformite.declarerCip({ evenements: [{ type: "personne_exposee", objetId }], date, reference: "SRLBC-1" });
    await expect(dec(1, "2026-11-05")).rejects.toThrow("Événement inconnu.");   // client non exposé
    await expect(dec(t.id, "2026-11-04")).rejects.toThrow("La déclaration précède l'événement.");
    await dec(t.id, "2026-11-05");
    expect([(await cip("declare")).map((x) => [x.declareLe, x.reference]), await cip("a_declarer")]).toEqual([[["2026-11-05", "SRLBC-1"]], []]);
    await connecter("cilunga");   // l'information de la CENAREF reste à part (registre E02-2)
    expect((await api.conformite.ppe()).map((x) => [x.informeLe, x.referenceCenaref])).toEqual([["2026-11-05", "CENAREF-PPE-07"]]);
  });

  it("profil de risque (écart E08) : chaque client visé, revu chaque semestre, données revues, PPE en niveau Élevé", async () => {
    await journeeOuverte(); await connecter("rngoy");
    const k = (await api.conformite.profils()).find((x) => x.membre === "0412-000318")!;
    expect([k.niveau, k.echue]).toEqual(["", true]);
    await expect(api.conformite.evaluerProfil(k.tiersId, { niveau: "faible" })).rejects.toThrow("Motif");
    await expect(api.conformite.evaluerProfil(k.tiersId, { niveau: "faible", motif: "Commerçante, opérations régulières" })).rejects.toThrow("données d'identification");
    const v = await api.conformite.evaluerProfil(k.tiersId, { niveau: "moyen", motif: "Commerçante, opérations régulières", donneesRevues: true });
    expect([v.niveauLibelle, v.evalueLe, v.prochaineRevue, v.echue]).toEqual(["Moyen", "2026-11-05", "2027-05-05", false]);
    expect((await api.conformite.profils()).some((x) => x.membre === "0412-000318")).toBe(false);
    expect((await api.conformite.profils("tous")).some((x) => x.membre === "0412-000318")).toBe(true);
    // Instr. BCC 15, art. 39 : courrier domicilié chez un tiers, puis aux guichets d'un établissement de crédit ; une autre valeur est refusée
    await connecter("bkasongo");
    const fiche = { ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Courrier", pieceType: "Passeport", pieceNumero: "CD-1" };
    await expect(api.tiers.creer({ ...fiche, courrierDomicilie: "boite" })).rejects.toThrow("Courrier domicilié : valeur inconnue");
    const c = await api.tiers.creer({ ...fiche, courrierDomicilie: "chez_tiers" });
    await connecter("rngoy");
    expect((await api.conformite.profils()).find((x) => x.tiersId === c.id)?.signaux).toEqual(["Courrier domicilié chez un tiers (Instr. BCC 15, art. 39)"]);
    _etat().tiers.find((x) => x.id === c.id)!.courrierDomicilie = "guichet_etablissement";
    expect((await api.conformite.evaluerProfil(c.id, { niveau: "moyen", motif: "Courrier aux guichets", donneesRevues: true })).signaux)
      .toEqual(["Courrier domicilié aux guichets d'un établissement de crédit (Instr. BCC 15, art. 39)"]);
    await connecter("bkasongo");
    await expect(api.conformite.profils()).rejects.toThrow("Droit manquant");
    await expect(api.conformite.evaluerProfil(k.tiersId, { niveau: "faible", motif: "x", donneesRevues: true })).rejects.toThrow("Droit manquant");
  });

  it("pays dont la législation fait obstacle à la LBC/FT (loi 22/068, art. 52, 4° ; registre T306) : marque sur le pays, domicile au seul pays, signal au profil de risque, comme le serveur", async () => {
    await journeeOuverte(); await connecter("jpmukendi");
    const mm = (await api.localisation.lire("pays")).lignes.find((x) => x.nom === "Myanmar")!;
    expect(mm.obstacleLbc ?? false).toBe(false);
    // la case ne vaut que sur un pays ; un pays du monde se complète (nationalité, code, zone) avant d'être marqué
    const matete = (await api.localisation.lire("commune")).lignes.find((x) => x.nom === "Matete")!;
    await expect(api.localisation.enregistrer("quartier", { parentId: matete.id, nom: "Essai", obstacleLbc: true })).rejects.toThrow("pays seulement");
    await expect(api.localisation.enregistrer("pays", { nom: "Myanmar", obstacleLbc: true }, mm.id)).rejects.toThrow("Nationalite, Code, Zone");
    const pays = { nom: "Myanmar", nationalite: "Birmane", code: "MM", zone: "Asie" };
    expect((await api.localisation.enregistrer("pays", { ...pays, obstacleLbc: true }, mm.id)).lignes.find((x) => x.id === mm.id)!.obstacleLbc).toBe(true);
    // le domicile dans un pays sans découpage : le seul pays, sans province ni ville ; un pays hors de la Localisation, ou un découpage inventé, sont refusés
    await connecter("bkasongo");
    const domicile = { ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Obstacle", pieceType: "Passeport", pieceNumero: "OB-1", pays: "Myanmar",
      rue: "Bogyoke", numeroRue: "5", adresse: "N° 5, avenue Bogyoke, Myanmar" };
    for (const x of [{ pays: "Atlantide" }, ADRESSE_KIN]) await expect(api.tiers.creer({ ...domicile, ...x })).rejects.toThrow("inconnu (Paramétrage > Localisation)");
    const cree = await api.tiers.creer(domicile), t = _etat().tiers.find((x) => x.id === cree.id)!;
    expect(t.pays).toBe("Myanmar");
    // client domicilié au Myanmar : le signal figure au profil (fiche et liste) ; les autres clients ne l'ont pas
    const S = "Domicilié ou établi dans un État dont la législation ou les pratiques font obstacle à la lutte contre le blanchiment (loi 22/068, art. 52, 4°)";
    await connecter("rngoy");
    const liste = await api.conformite.profils("tous");
    expect(liste.find((x) => x.tiersId === t.id)!.signaux).toContain(S);
    expect(liste.filter((x) => x.tiersId !== t.id && x.signaux.includes(S))).toEqual([]);
    expect((await api.conformite.evaluerProfil(t.id, { niveau: "eleve", motif: "Pays", donneesRevues: true })).signaux).toContain(S);
    // la marque retirée : plus de signal
    await connecter("jpmukendi");
    await api.localisation.enregistrer("pays", { ...pays, obstacleLbc: false }, mm.id);
    await connecter("rngoy");
    expect((await api.conformite.profils("tous")).find((x) => x.tiersId === t.id)!.signaux).not.toContain(S);
  });

  it("profil de risque avant le visa ; client à risque élevé admis sur approbation (Instr. BCC 15, art. 33, al. 2 ; loi 22/068, art. 47, al. 1)", async () => {
    await journeeOuverte(); await connecter("bkasongo");
    const nouveau = async (nom: string, numero: string, x = {}) => (await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom,
      pieceType: "Passeport", pieceNumero: numero, ...x })).id;
    const evaluer = (id: number, niveau: string) => api.conformite.evaluerProfil(id, { niveau, motif: "Essai", donneesRevues: true });
    const a = await nouveau("Faible", "PR-1"), b = await nouveau("Eleve", "PR-2"), c = await nouveau("Expose", "PR-3", { personneExposee: true });
    // sans profil : refusé ; le client à viser figure dans les revues échues, à évaluer
    await connecter("jpmukendi");
    await expect(api.tiers.viser(a)).rejects.toThrow("Profil de risque : à évaluer avant le visa");
    await connecter("rngoy");
    expect((await api.conformite.profils()).filter((x) => x.tiersId === a).map((x) => [x.niveau, x.statutClient, x.echue])).toEqual([["", "a_viser", true]]);
    // Faible : visa accepté ; l'approbation ne vaut que pour un profil Élevé
    await evaluer(a, "faible");
    await expect(api.conformite.approuverAdmission(a)).rejects.toThrow("niveau Élevé");
    await connecter("jpmukendi");
    expect((await api.tiers.viser(a)).statut).toBe("actif");
    // Élevé : visa refusé ; l'évaluateur n'approuve pas lui-même ; sans le droit SC01, refusé ; une seconde personne de la conformité approuve ; le visa passe
    await connecter("rngoy"); await evaluer(b, "eleve");
    await connecter("jpmukendi");
    await expect(api.tiers.viser(b)).rejects.toThrow("Risque élevé : l'admission attend l'approbation");
    await connecter("rngoy");
    await expect(api.conformite.approuverAdmission(b)).rejects.toThrow("Quatre yeux");
    await connecter("plumbala");
    await expect(api.conformite.approuverAdmission(b)).rejects.toThrow("Droit manquant");
    _etat().utilisateurs.push({ id: 9, login: "cilunga", profilId: 12, nom: "Claire Ilunga", roles: ["conformite"], agenceId: 1 });
    await connecter("cilunga");
    const v = await api.conformite.approuverAdmission(b);
    expect([v.niveauLibelle, v.admissionApprouveePar, v.admissionApprouveeLe]).toEqual(["Élevé", "Claire Ilunga", "2026-11-05"]);
    await expect(api.conformite.approuverAdmission(b)).rejects.toThrow("déjà approuvée");
    await connecter("jpmukendi");
    expect((await api.tiers.viser(b)).statut).toBe("actif");
    await connecter("cilunga");
    await expect(api.conformite.approuverAdmission(b)).rejects.toThrow("pas en attente de visa");
    // personne exposée autorisée par la conformité (art. 64) : profil Élevé, visa sans autre approbation
    await connecter("rngoy"); await evaluer(c, "eleve");
    await api.conformite.enregistrerPpe(c, { fonction: "Député provincial", originePatrimoine: "Indemnités", categorie: "nationale", qualite: "Membre du Parlement national ou Assemblée provinciale" });
    await connecter("cilunga"); await api.conformite.enregistrerPpe(c, { autoriser: true });
    await connecter("jpmukendi");
    expect((await api.tiers.viser(c)).statut).toBe("actif");
  });

  it("opérations atypiques (écart E09) : critères de l'institution, analyse, déclaration à la CENAREF, rapport", async () => {
    await journeeOuverte(); await connecter("rngoy");
    expect(await api.conformite.atypiques("2026-01-01", "2026-11-05")).toEqual([]);   // aucun critère : rien n'est surveillé
    await expect(api.conformite.fixerCriteresAtypiques({ nombreJour: 1 })).rejects.toThrow("au moins 2");
    expect(await api.conformite.fixerCriteresAtypiques({ montantUsd: "300", nombreJour: 2 })).toEqual({ montantUsd: 300, montantEleveUsd: null, nombreJour: 2, reveilMois: null, fractionnementUsd: null });
    await connecter("engalula");
    for (let i = 0; i < 2; i++) await api.guichet.depot({ cle: cle(), compteId: 2, montant: 1000000, coupures: { 10000: 1 } });
    await connecter("rngoy");
    const al = (await api.conformite.atypiques("2026-01-01", "2026-11-05")).filter((x) => x.compte === "0412-000318-02" && x.date === "2026-11-05");
    expect(al.length).toBe(2); expect(al.every((x) => x.criteres.join(" ").includes("2 mouvements ou plus"))).toBe(true);
    await expect(api.conformite.analyserAtypique({ cle: al[0]!.cle, conclusion: "atypique" })).rejects.toThrow("Analyse");
    await expect(api.conformite.declarerAtypique({ cle: al[0]!.cle, date: "2026-11-05", reference: "R" })).rejects.toThrow("Seule une opération conclue atypique");
    // Instr. BCC 15, art. 61, al. 3, et art. 63 : l'opération conclue atypique passe à l'examen renforcé (origine, destination, objet ; acteurs facultatifs)
    await expect(api.conformite.analyserAtypique({ cle: al[0]!.cle, conclusion: "atypique", analyse: "Dépôts fractionnés sans motif", objet: "Épargne" }))
      .rejects.toThrow("À remplir (Instr. BCC 15, art. 61 et 63) : Origine des fonds, Destination des fonds.");
    const examen = { origineFonds: "Vente de marchandises, non justifiée", destinationFonds: "Retrait annoncé en espèces", objet: "Épargne" };
    const v = await api.conformite.analyserAtypique({ cle: al[0]!.cle, conclusion: "atypique", analyse: "Dépôts fractionnés sans motif", ...examen });
    expect([v.statut, v.analysePar, v.origineFonds, v.acteurs]).toEqual(["atypique", "Ruth Ngoy", "Vente de marchandises, non justifiée", ""]);
    await expect(api.conformite.analyserAtypique({ cle: al[0]!.cle, conclusion: "justifiee", analyse: "x" })).rejects.toThrow("déjà analysée");
    expect((await api.conformite.declarerAtypique({ cle: al[0]!.cle, date: "2026-11-05", reference: "CENAREF-DOS-03" })).declareLe).toBe("2026-11-05");
    const r = await api.conformite.rapportAtypiques("2026-01-01", "2026-11-05");
    expect(r.operations.map((x) => x.reference)).toEqual(["CENAREF-DOS-03"]);
    const o = r.operations[0]!;                                                        // art. 62 : modalités de l'opération et examen renforcé
    expect([o.origineFonds, o.destinationFonds, o.objet, !!o.libelle, o.sens]).toEqual([examen.origineFonds, examen.destinationFonds, examen.objet, true, "C"]);
    // conclusion « justifiée » : pas d'examen renforcé
    const j = await api.conformite.analyserAtypique({ cle: al[1]!.cle, conclusion: "justifiee", analyse: "Recettes de la boutique", origineFonds: "x" });
    expect([j.statut, j.origineFonds, j.objet]).toEqual(["justifiee", "", ""]);
    await connecter("bkasongo");
    await expect(api.conformite.atypiques("2026-01-01", "2026-11-05")).rejects.toThrow("Droit manquant");
    await expect(api.conformite.fixerCriteresAtypiques({ montantUsd: 1 })).rejects.toThrow("Droit manquant");
  });

  it("opérations atypiques : donneur d'ordre au rapport (Instr. BCC 15, art. 62) ; analyse enregistrée avant l'examen renforcé, encore déclarable (art. 36), comme le serveur", async () => {
    await journeeOuverte(); await connecter("rngoy");
    await api.conformite.fixerCriteresAtypiques({ montantUsd: "0.01" });
    await connecter("engalula");
    await api.guichet.depot({ cle: cle(), compteId: 2, montant: 1000000, coupures: { 10000: 1 }, mandataire: "Ilunga Paul" });
    await api.guichet.depot({ cle: cle(), compteId: 2, montant: 2000000, coupures: { 10000: 2 } });
    await connecter("rngoy");
    const al = new Map((await api.conformite.atypiques("2026-01-01", "2026-11-05")).filter((x) => x.compte === "0412-000318-02" && x.date === "2026-11-05").map((x) => [x.montant, x]));
    expect([al.get(1000000)!.donneurOrdre, al.get(2000000)!.donneurOrdre]).toEqual(["Ilunga Paul", al.get(2000000)!.client]);   // versé par un tiers ; par le titulaire
    // une analyse conclue atypique avant l'examen renforcé, sans origine, destination ni objet, se déclare encore à la CENAREF
    _etat().analysesAtypiques.push({ cle: al.get(1000000)!.cle, criteres: ["Montant"], conclusion: "atypique", analyse: "Versement par un tiers", analysePar: 1,
      analyseLe: "2026-11-05", declareLe: "", reference: "", origineFonds: "", destinationFonds: "", objet: "", acteurs: "" });
    const d = await api.conformite.declarerAtypique({ cle: al.get(1000000)!.cle, date: "2026-11-05", reference: "CENAREF-DOS-07" });
    expect([d.declareLe, d.origineFonds, d.donneurOrdre]).toEqual(["2026-11-05", "", "Ilunga Paul"]);
    expect((await api.conformite.rapportAtypiques("2026-01-01", "2026-11-05")).operations.map((x) => [x.reference, x.donneurOrdre])).toEqual([["CENAREF-DOS-07", "Ilunga Paul"]]);
    // une nouvelle conclusion atypique sans examen renforcé reste refusée
    await expect(api.conformite.analyserAtypique({ cle: al.get(2000000)!.cle, conclusion: "atypique", analyse: "x" })).rejects.toThrow("À remplir (Instr. BCC 15, art. 61 et 63)");
  });

  it("gel des avoirs (écart E10) : rien ne sort des comptes d'un client gelé, les dépôts passent, levée sur décision", async () => {
    await journeeOuverte(); await connecter("rngoy");
    const d = { membre: "0412-000318", source: "conasafic", decisionReference: "CONASAFIC/2026/014", decisionLe: "2026-11-05", motif: "Inscription sur la liste nationale" };
    await expect(api.conformite.geler({ ...d, decisionReference: "" })).rejects.toThrow("Référence de la décision");
    const g = await api.conformite.geler(d);
    expect([g.client, g.sourceLibelle]).toEqual(["Kalala Mbuyi Josée", "Liste nationale (CONASAFIC)"]);
    await expect(api.conformite.geler(d)).rejects.toThrow("déjà gelés");
    await connecter("engalula");
    await expect(api.guichet.retrait({ cle: cle(), compteId: 2, montant: 1000000, coupures: { 10000: 1 } })).rejects.toThrow("Avoirs gelés");
    await api.guichet.depot({ cle: cle(), compteId: 2, montant: 1000000, coupures: { 10000: 1 } });
    await connecter("bkasongo");
    await expect(api.conformite.geler(d)).rejects.toThrow("Droit manquant");
    await connecter("rngoy");
    expect((await api.conformite.informerGel(g.id, { date: "2026-11-05", reference: "CENAREF-GEL-02" })).informeLe).toBe("2026-11-05");
    expect((await api.conformite.leverGel(g.id, { date: "2026-11-05", reference: "CONASAFIC/2026/020" })).levePar).toBe("Ruth Ngoy");
    expect(await api.conformite.gels()).toEqual([]);
    await connecter("engalula");
    expect((await api.guichet.retrait({ cle: cle(), compteId: 2, montant: 1000000, coupures: { 10000: 1 } })).statut).toBe("validee");
  });

  it("listes de gel (A13) : import, rapprochement, visa retenu, correspondance écartée ou confirmée ; tentative au journal (A14)", async () => {
    await journeeOuverte(); await connecter("rngoy");
    const csv = "Nom;Autres noms;Date de naissance;N° de pièce;Référence de désignation;Date de désignation\nKALALA Josée Mbuyi;;15/01/1970;;CDi.001;01/11/2026\nPersonne Inconnue;;;;CDi.002;01/11/2026\n";
    const d = { source: "conasafic", reference: "CONASAFIC/LN/2026/03", publieLe: "2026-11-02", contenu: csv };
    await expect(api.conformite.importerListeGel({ ...d, contenu: "Nom,Prénom\nA,B" })).rejects.toThrow("Colonnes attendues");
    expect(await api.conformite.importerListeGel(d)).toMatchObject({ lignes: 2, correspondances: 1 });
    const c = (await api.conformite.listesGel()).correspondances[0]!;
    expect([c.membre, c.statut]).toEqual(["0412-000318", "a_examiner"]);
    await connecter("bkasongo");
    const t = await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Personne", prenom: "Inconnue", pieceType: "Passeport", pieceNumero: "ZZ1" },
      { copiePiece: PNG, justificatifAdresse: PNG });
    await connecter("jpmukendi");
    await expect(viserClient(t.id)).rejects.toThrow("liste de gel");
    await connecter("rngoy");
    const autre = (await api.conformite.listesGel()).correspondances.find((x) => x.tiersId === t.id)!;
    await expect(api.conformite.examinerCorrespondance(autre.id, { decision: "ecartee" })).rejects.toThrow("Observation");
    expect((await api.conformite.examinerCorrespondance(autre.id, { decision: "ecartee", observation: "Homonyme" })).statut).toBe("ecartee");
    expect((await api.conformite.examinerCorrespondance(c.id, { decision: "confirmee" })).statut).toBe("confirmee");
    expect((await api.conformite.gels()).map((g) => [g.membre, g.decisionReference])).toEqual([["0412-000318", "CDi.001"]]);
    await connecter("engalula");
    await expect(api.guichet.retrait({ cle: cle(), compteId: 2, montant: 1000000, coupures: { 10000: 1 } })).rejects.toThrow("Avoirs gelés");
    expect(_etat().journalSecurite?.some((x) => x.evenement === "fonds_geles")).toBe(true);
  });

  it("arrondi des contre-valeurs : le centime d'écart d'une écriture en devise va au compte 474 (PCCI § 7.1 ; registre T37)", async () => {
    await journeeOuverte();
    const j = _etat().journees.at(-1)!;
    // au cours de 2 847,35 : 1,00 USD vaut 2 847,35 CDF, mais deux fois 0,50 USD valent deux fois 1 423,68 CDF, soit un centime de plus
    const ligne = (compte: string, sens: "D" | "C", montant: number, montantCdf: number) => ({ compte, sens, devise: "USD" as const, montant, montantCdf });
    const e = _poster({ journal: "OD", journeeId: j.id, libelle: "Essai d'arrondi", piece: "ESSAI-1", saisiPar: 1, validePar: 2,
      lignes: [ligne("570", "D", 100, 284735), ligne("330", "C", 50, 142368), ligne("330", "C", 50, 142368)] });
    expect(e.lignes.map((x) => x.sens)).toEqual(["D", "D", "C", "C"]);                        // débits d'abord, puis crédits (registre T242)
    expect(e.lignes[1]).toEqual({ compte: "47400000", sens: "D", devise: "USD", montant: 0, montantCdf: 1 });
    expect(e.lignes.reduce((t, x) => t + (x.sens === "D" ? x.montantCdf : -x.montantCdf), 0)).toBe(0);
    // un vrai déséquilibre n'est pas un arrondi : il reste refusé
    expect(() => _poster({ journal: "OD", journeeId: j.id, libelle: "Essai", piece: "ESSAI-2", saisiPar: 1, validePar: 2,
      lignes: [ligne("570", "D", 100, 284735), ligne("330", "C", 100, 284000)] })).toThrow("déséquilibrée en CDF");
  });

  it("comptes inactifs (écart E11) : dix ans sans opération, lettre six mois avant", async () => {
    await journeeOuverte(); await connecter("jpmukendi");
    expect(await api.inactifs.comptes()).toEqual([]);
    const g = graine(); _remplacer({ ...g, comptes: g.comptes.map((c) => c.numero === "0412-000320-02" ? { ...c, ouvertLe: "2016-12-01" } : c) });
    await journeeOuverte(); await connecter("jpmukendi");
    const k = (await api.inactifs.comptes()).find((x) => x.compte === "0412-000320-02")!;
    expect([k.derniereOperation, k.lettreDue, k.echeance, k.statut]).toEqual(["2016-12-01", "2026-06-01", "2026-12-01", "lettre"]);
    await expect(api.inactifs.noterLettre(k.compteId, { date: "2026-11-05", reference: "" })).rejects.toThrow("accusé de réception");
    const v = await api.inactifs.noterLettre(k.compteId, { date: "2026-11-05", reference: "AR-0001" });
    expect([v.statut, v.referenceLettre]).toEqual(["lettre_envoyee", "AR-0001"]);
    expect((await api.inactifs.lettre(k.compteId)).compte.echeance).toBe("2026-12-01");
    await connecter("engalula");
    await api.guichet.depot({ cle: cle(), compteId: 5, montant: 1000000, coupures: { 10000: 1 } });
    await connecter("jpmukendi");
    expect((await api.inactifs.comptes()).some((x) => x.compte === "0412-000320-02")).toBe(false);
    // une écriture passée par l'institution (intérêts, frais de tenue : S128) n'est pas une opération du titulaire : elle ne repousse pas les dix ans
    // (loi 22/069, titre III, chap. Ier ; confrontation du 21/11/2026, E7)
    const e = _etat();
    e.ecritures.filter((x) => x.journal !== "AN" && x.lignes.some((l) => l.contrat === "depot:5")).forEach((x, i) =>
      e.calculsPeriodiques.push({ type: "interet_dav", exercice: 2026, mois: i + 1, compteId: 5, base: 0, montant: 100, retenue: 0, devise: "CDF", ecritureId: x.id, par: 1 }));
    expect((await api.inactifs.comptes()).some((x) => x.compte === "0412-000320-02")).toBe(true);
    await connecter("bkasongo");
    await expect(api.inactifs.comptes()).rejects.toThrow("Droit manquant");
  });

  it("registre des membres (écart E12) : ordre chronologique, pièce, profession, parts souscrites et libérées", async () => {
    await connecter("jpmukendi");
    const m = (await api.registreMembres.membres()).membres;
    expect(m.slice(0, 3).map((x) => [x.rang, x.numero])).toEqual([[1, "0412-000318"], [2, "0412-000319"], [3, "0412-000320"]]);
    expect([m[0]!.nom, m[0]!.prenom, m[0]!.partsSouscrites, m[0]!.partsLiberees]).toEqual(["Kalala Mbuyi", "Josée", 2, 2]);
    await connecter("bkasongo"); expect((await api.registreMembres.membres()).membres.length).toBe(m.length);
    await connecter("engalula"); await expect(api.registreMembres.membres()).rejects.toThrow("Droit manquant");
  });

  it("conditions de banque (écart E15) : produits, frais avec leur fondement, retenue sur les intérêts", async () => {
    await journeeOuverte(); await connecter("jpmukendi");
    const e = await api.conditionsBanque.etat();
    expect([e.date, e.retenueInterets]).toEqual(["2026-11-05", 20]);
    expect(e.epargne.map((p) => p.code)).toContain("EAV-CDF");
    const f = e.frais.find((x) => x.libelle === "Part sociale standard")!;
    expect([f.operation, f.nature, f.fondement]).toEqual(["ADHESION", "Montant", "Part sociale (loi 002/2002, art. 22, 2°)"]);
    expect([f.part, e.frais.filter((x) => x.part).length]).toEqual([true, e.frais.filter((x) => x.libelle === "Part sociale standard").length]);   // publiée à part (SP01-4)
    expect(e.epargne.every((p) => "tauxInteret" in p)).toBe(true);   // le taux, pas « Oui » ou « Non » (Instr. BCC 40, art. 2)
    // V021-1, V021-4 : taux du DAT, du produit, négociable ou non ; taux différé et fonds de solidarité (Instr. BCC 40, art. 2 et 6 ; registre T358), comme le serveur
    for (const [numero, code, tauxNegociable] of [[6, "DAT6", true], [7, "DAT7", false]] as const)
      await api.produitsEpargne.enregistrer({ numero, code, famille: "EPARGNE", libelle: code, devise: "CDF", soldeMinimum: 0, nbMaxComptes: 1, tauxInteret: "6",
        operer: true, depotCheque: false, caution: false, nantissement: false, calculerInteret: true, soldeNegatif: false, repartitionGroupe: false, actif: true, tauxNegociable });
    await api.produitsCredit.enregistrer(PRODUIT_CREDIT);
    Object.assign(_etat().produitsCredit[0]!, { solidariteNature: "Taux", solidariteValeur: 1, solidariteDestination: "commun" });
    const e2 = await api.conditionsBanque.etat();
    expect(["DAT6", "DAT7"].map((c) => e2.epargne.find((p) => p.code === c)!.tauxNegociable)).toEqual([true, false]);
    const p0 = e2.credit.find((p) => p.numero === String(_etat().produitsCredit[0]!.numero))!;
    expect(p0.solidarite).toEqual({ nature: "Taux", valeur: 1, destination: "Mis en commun" });
    expect("tauxDiffere" in p0).toBe(true);
    // V021-2 : l'opération des frais s'imprime en clair, plus aucun code en capitales (Instr. BCC 40, art. 4, al. 2 ; registre T359)
    expect(e2.frais.length).toBeGreaterThan(0);
    expect(e2.frais.every((f) => !/^[A-Z_]+$/.test(String(enClair(f.operation))))).toBe(true);
    expect((["ADHESION", "PART_SOCIALE", "TENUE_COMPTE"] as const).map((c) => enClair(c))).toEqual(["Adhésion", "Part sociale", "Tenue de compte"]);
  });

  it("V021-3 : à l'impression, les échéanciers des contrats et des feuilles A4 sont en 12 points ; le relevé reste compact (Instr. BCC 40, art. 5 ; registre T360)", () => {
    const css = readFileSync(new URL("../app.css", import.meta.url), "utf8");
    const impression = css.slice(css.indexOf("@media print {\n  .releve-std"));
    expect(impression).toContain(".contrat-dat .grille, .contrat-dat .grille th, .contrat-dat .grille td { font-size: 12pt; }");
    expect(impression).toContain(".releve-std { padding: 0; font-size: 8.5pt;");   // le relevé, hors contrat, n'est pas touché (registre S64-7)
    expect(impression).not.toMatch(/(^|[\s,])\.grille \{ font-size: 12pt/);       // pas les grilles des autres écrans
  });

  it("V019-6 : barème des taux créditeurs et TEG du mois ; TEG moyen par catégorie, TEG individuels sans le client (Instr. BCC 38, art. 16 ; registre T357), comme le serveur", async () => {
    const cid = await creditMisEnPlace();
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!;
    c.tegR = 30;
    const copie = (id: number, tegR: number, misEnPlaceLe: string, statut: typeof c.statut = "mis_en_place") => E.credits.push({ ...c, id, numero: `X/${id}`, tegR, misEnPlaceLe, statut });
    copie(901, 40, "2026-11-20"); copie(902, 90, "2026-10-31"); copie(903, 99, "2026-11-10", "refuse");
    await api.produitsEpargne.enregistrer({ numero: 6, code: "DAT", famille: "EPARGNE", libelle: "Dépôt à terme", devise: "CDF", soldeMinimum: 0, nbMaxComptes: 1, tauxInteret: "6",
      operer: true, depotCheque: false, caution: false, nantissement: false, calculerInteret: true, soldeNegatif: false, repartitionGroupe: false, actif: true, tauxNegociable: true });
    const pdat = (await api.produitsEpargne.lire()).produits.find((x) => x.code === "DAT")!;
    await api.parametrageEpargne.enregistrer({ onglet: "DAT", produitId: pdat.id, compteLie: "340" });
    E.depotsTerme.push({ ...({} as DepotTerme), id: 990, produitId: pdat.id, duree: 12, dateDepot: "2026-11-05", statut: "valide" });
    const e = await api.conditionsBanque.tegDuMois("2026-11");
    const k = e.tegCategories.find((x) => x.categorie === "Prêt commercial")!;
    expect([k.nombre, k.tegMoyen]).toEqual([2, 35]);
    expect(e.tegIndividuels.map((x) => [x.teg, x.date])).toEqual([[30, "2026-11-05"], [40, "2026-11-20"]]);
    expect(JSON.stringify(e.tegIndividuels)).not.toMatch(/Kalala|0412-000318/);   // loi 002/2002, art. 79
    const dat = e.bareme.find((b) => b.code === "DAT")!;
    expect([dat.aTerme, dat.durees, dat.taux, dat.negociable]).toEqual([true, [12], 6, true]);
    expect(e.bareme.filter((b) => b.code !== "DAT").every((b) => !b.aTerme && !b.negociable)).toBe(true);
    expect((await api.conditionsBanque.tegDuMois("2026-10")).tegCategories[1]!.nombre).toBe(1);
    await expect(api.conditionsBanque.tegDuMois("")).rejects.toThrow("À remplir : mois et année.");
    await expect(api.conditionsBanque.tegDuMois("2026-13")).rejects.toThrow("Mois ou année invalide.");
  });

  it("retenues à reverser (écart E16) : état du mois, échéance du 15 du mois suivant, reversement noté", async () => {
    await journeeOuverte(); await connecter("jpmukendi");
    await api.produitsEpargne.enregistrer({ numero: 6, code: "DAT", famille: "EPARGNE", libelle: "Dépôt à terme", devise: "CDF", soldeMinimum: 0, nbMaxComptes: 1,
      operer: true, depotCheque: false, caution: false, nantissement: false, calculerInteret: true, soldeNegatif: false, repartitionGroupe: false, actif: true, tauxNegociable: true });
    const pdat = (await api.produitsEpargne.lire()).produits.find((x) => x.code === "DAT")!;
    await api.parametrageEpargne.enregistrer({ onglet: "DAT", produitId: pdat.id, compteLie: "340" });
    await connecter("bkasongo");
    const g = (await api.depotsTerme.produits())[0]!;
    const cdat = await api.comptesEpargne.ouvrir({ cle: cle(), tiersId: 1, produitId: g.id });
    const em = (await api.tiers.comptes(1)).find((c) => c.devise === "CDF" && c.intitule !== "Dépôt à terme")!;
    const x = await api.depotsTerme.mettreEnPlace({ cle: cle(), produitId: g.id, tiersId: 1, compteEmetteurId: em.id, compteDatId: cdat.id, montant: 1000000, duree: 12, tauxInteret: "7,5",
      tauxPenalite: "2", aEcheance: true, dateDepot: "2026-08-07", observation: "", reconduction: false });
    await connecter("jpmukendi"); await api.depotsTerme.valider(x.id); await api.depotsTerme.rompre(x.id, {});
    await expect(api.retenues.etat(2026, 11)).rejects.toThrow("Droit manquant");
    await connecter("plumbala");
    const e = await api.retenues.etat(2026, 11);
    expect([e.echeance, e.statut, e.totaux]).toEqual(["2026-12-15", "a_reverser", [{ devise: "CDF", montant: 3699 }]]);
    expect([e.retenues[0]!.client, e.retenues[0]!.base, e.retenues[0]!.taux, e.retenues[0]!.retenue]).toEqual(["Kalala Mbuyi Josée", 18493, 20, 3699]);
    expect((await api.retenues.etat(2026, 10)).statut).toBe("aucune");
    await expect(api.retenues.reverser({ annee: 2026, mois: 11, date: "2026-11-05", reference: "" })).rejects.toThrow("quittance");
    const v = await api.retenues.reverser({ annee: 2026, mois: 11, date: "2026-11-05", reference: "DGI-Q-0042" });
    expect([v.statut, v.reference]).toEqual(["reverse", "DGI-Q-0042"]);
    await expect(api.retenues.reverser({ annee: 2026, mois: 11, date: "2026-11-05", reference: "X" })).rejects.toThrow("déjà noté");
  });

  it("journal de sécurité (écart E17) : connexions, identifiant inconnu, accès refusés ; droit à attribuer", async () => {
    const jour = aujourdhui();   // le jour de l'agence, jamais le jour UTC (le journal range les événements au jour de l'agence ; point 11.4)
    await expect(api.session.ouvrir("inconnu")).rejects.toThrow("Identifiant inconnu");
    await connecter("jpmukendi");
    await expect(api.journalSecurite.consulter(jour, jour)).rejects.toThrow("Droit manquant");   // aucun profil de départ n'a SA01
    const profils = Object.fromEntries((await adm.droits.lire()).profils.map((p) => [p.nom, p.id]));
    const id = Object.entries(profils).find(([n]) => n === "COMPTABLE")![1]!;
    await adm.droits.enregistrer(id, { droits: [...(await adm.droits.lire(id)).octroyes, "SA01"] });
    await connecter("plumbala");
    const ev = await api.journalSecurite.consulter(jour, jour);
    expect(new Set(ev.map((x) => x.evenement))).toEqual(new Set(["connexion", "connexion_impossible", "acces_refuse"]));
    expect(ev.some((x) => x.login === "inconnu" && x.evenementLibelle === "Connexion impossible")).toBe(true);
    expect((await api.journalSecurite.consulter(jour, jour, "acces_refuse")).every((x) => x.evenement === "acces_refuse")).toBe(true);
    await expect(api.journalSecurite.consulter(jour, jour, "x")).rejects.toThrow("Événement inconnu");
  });

  it("client mineur (écart E18) : COOPEC, seulement émancipé ; IMF, avec son représentant légal", async () => {
    await journeeOuverte();
    const enroler = async (nom: string, naissance: string, piece: string) => { await connecter("bkasongo");
      const t = await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom, prenom: "Junior", naissance, pieceType: "Passeport", pieceNumero: piece, pieceExpire: "2031-01-01", adresse: "Matete" });
      await connecter("jpmukendi"); return t; };
    const m = await enroler("Ilunga", "2010-03-01", "OP-100001");
    await expect(viserClient(m.id)).rejects.toThrow("ne peut être admis comme membre");
    const v = await viserClient(m.id, { emancipationReference: "TPE Matete RC 112/2026" });
    expect([v.statut, v.emancipationReference]).toEqual(["actif", "TPE Matete RC 112/2026"]);
    const d = await enroler("Kabeya", "2008-11-05", "OP-100002");
    expect((await viserClient(d.id)).statut).toBe("actif");
    const g = graine(); _remplacer({ ...g, institution: { ...g.institution, profil: "societe_microfinance" } });
    await journeeOuverte();
    const k = await enroler("Mbuyi", "2012-06-01", "OP-100003");
    await expect(viserClient(k.id)).rejects.toThrow("représentant légal");
    // le représentant légal, identifié comme un client, avec les copies de sa pièce et de l'acte qui fonde son pouvoir (Instr. BCC 15, art. 12, al. 2, 16 et 29)
    const pere = { ...REP, nom: "Mbuyi", postnom: "", prenom: "Jean", qualite: "Père", pieceType: "Passeport", pieceNumero: "OP-200300" };
    await expect(viserClient(k.id, { representantLegal: { ...pere, copiePouvoir: "" } })).rejects.toThrow("Représentant légal : copie du pouvoir de représentation à charger");
    await expect(viserClient(k.id, { representantLegal: { ...pere, copiePiece: undefined } })).rejects.toThrow("Représentant légal : copie de la pièce d'identité à charger");
    await expect(viserClient(k.id, { representantLegal: { ...pere, qualite: "" } })).rejects.toThrow("qualité ou pouvoir");
    // le représentant légal passe aussi au rapprochement des listes de gel, sous son rôle (loi 22/068, art. 158 bis, 4° ; registre T295), comme le serveur
    await connecter("rngoy");
    await api.conformite.importerListeGel({ source: "conasafic", reference: "CONASAFIC/LN/2026/09", publieLe: "2026-11-02",
      contenu: "Nom;Autres noms;Date de naissance;N° de pièce;Référence de désignation;Date de désignation\nMBUYI Jean;;;;CDi.009;01/11/2026\n" });
    await connecter("jpmukendi");
    const w = await viserClient(k.id, { representantLegal: pere });
    expect([w.statut, w.representantLegal]).toEqual(["actif", "Mbuyi Jean, Père"]);
    await connecter("rngoy");
    expect((await api.conformite.listesGel()).correspondances.filter((x) => x.tiersId === k.id).map((x) => x.personne))
      .toEqual(["Représentant légal : Mbuyi Jean"]);   // le mineur lui-même (Mbuyi Junior) ne correspond pas
  });

  it("parts à rembourser (écart E19) et membres auxiliaires (écart E20)", async () => {
    const g = graine(); _remplacer({ ...g, tiers: g.tiers.map((t) => t.numero === "0412-000320" ? { ...t, statut: "resilie" as const, resilieLe: "2025-10-01" } : t) });
    await journeeOuverte(); await connecter("jpmukendi");
    const k = (await api.registreMembres.membres()).aRembourser.find((x) => x.numero === "0412-000320")!;
    expect([k.parts, k.sortieLe, "echeance" in k]).toEqual([1, "2025-10-01", false]);
    await connecter("bkasongo");
    const m = await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Tshibola", prenom: "Junior", naissance: "2011-05-01", pieceType: "Passeport", pieceNumero: "OP-100009", pieceExpire: "2031-01-01", adresse: "Matete" });
    await connecter("jpmukendi");
    await expect(viserClient(m.id, { auxiliaire: true })).rejects.toThrow("statuts le prévoient");
    const s = await api.societe.lire();
    await api.societe.enregistrer({ ...s.institution, membresAuxiliaires: "Statuts, art. 12" });
    await expect(viserClient(m.id, { auxiliaire: true })).rejects.toThrow("représentant légal");
    const v = await viserClient(m.id, { auxiliaire: true, representantLegal: { ...REP, nom: "Tshibola", postnom: "", prenom: "Marie", qualite: "Mère", pieceType: "Carte d'électeur", pieceNumero: "1-0412-0555" } });
    expect([v.statut, v.auxiliaire]).toEqual(["actif", true]);
    expect((await api.registreMembres.membres()).membres.find((x) => x.numero === v.numero)!.categorie).toBe("Auxiliaire");
  });

  it("options du produit au guichet (registre S74-5) : solde minimum, retrait maximum par jour, Opérer sur compte", async () => {
    const avec = (o: Partial<ReturnType<typeof graine>["produits"][number]>) => { const g = graine(); _remplacer({ ...g, produits: g.produits.map((p) => p.code === "EAV-CDF" ? { ...p, ...o } : p) }); };
    const dep = () => api.guichet.depot({ cle: cle(), compteId: 2, montant: 1000000, coupures: { 10000: 1 } });
    const ret = () => api.guichet.retrait({ cle: cle(), compteId: 2, montant: 1000000, coupures: { 10000: 1 } });
    avec({ retraitMaxJour: 1500000 }); await journeeOuverte();
    for (let i = 0; i < 3; i++) await dep();
    await ret();
    await expect(ret()).rejects.toThrow("Retrait maximum par jour du produit : 15 000 CDF ; déjà retiré ce jour : 10 000 CDF");
    const solde = (await api.tiers.comptes(1)).find((c) => c.id === 2)!.solde;
    avec({ soldeMinimum: solde - 500000 }); await journeeOuverte();
    await expect(ret()).rejects.toThrow("solde minimum du produit compris");
    avec({ operer: false }); await journeeOuverte();
    await expect(dep()).rejects.toThrow("Opérer sur compte = Non");
    await expect(ret()).rejects.toThrow("Opérer sur compte = Non");
  });

  it("adhésion avec un compte en USD (registre S73-1) : frais et parts en CDF, premier dépôt en USD, un billetage par devise", async () => {
    await journeeOuverte(); await connecter("bkasongo");
    const t = await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-USD", nom: "Kabongo", prenom: "Ruth", pieceType: "Passeport", pieceNumero: "OP-300001", pieceExpire: "2031-01-01", adresse: "Matete" });
    await connecter("jpmukendi"); await viserClient(t.id);
    await connecter("engalula");
    const prevu = await api.tiers.compteAdhesion(t.id);   // le numéro affiché avant l'adhésion : celui du compte USD, pas « -02 » (registre S73-6)
    const corps = { cle: cle(), tiersId: t.id, parts: 1, depot: 10000, coupures: { 1000: 4 } };
    await expect(api.guichet.adhesion(corps)).rejects.toThrow("billetage");
    const o = await api.guichet.adhesion({ ...corps, coupuresDepot: { 100: 1 } });
    expect([o.devise, o.montant]).toEqual(["CDF", 400000]);
    expect((await api.tiers.comptes(t.id)).map((c) => [c.devise, c.solde, c.numero])).toEqual([["USD", 10000, prevu.numero]]);
    expect([prevu.devise, prevu.numero.endsWith("-02")]).toEqual(["USD", false]);
    expect(await api.tiers.parts(t.id)).toBe(1);
  });

  it("solde négatif seulement sur un compte courant (registre S27-4, S74-6)", async () => {
    await connecter("jpmukendi");
    const P = { numero: 7, code: "CC", famille: "EPARGNE", libelle: "Compte courant", devise: "CDF", soldeMinimum: 0, nbMaxComptes: 1, operer: true, depotCheque: true,
      caution: false, nantissement: false, calculerInteret: false, soldeNegatif: false, repartitionGroupe: false, actif: true };
    await expect(api.produitsEpargne.enregistrer({ ...P, soldeNegatif: true })).rejects.toThrow("seulement pour un compte courant");
    await api.produitsEpargne.enregistrer(P);
    const pid = (await api.produitsEpargne.lire()).produits.find((x) => x.code === "CC")!.id;
    await api.parametrageEpargne.enregistrer({ onglet: "Courant", produitId: pid, compteLie: "331" });
    await api.produitsEpargne.enregistrer({ ...P, soldeNegatif: true }, pid);
    await expect(api.parametrageEpargne.enregistrer({ onglet: "Epargne", produitId: pid, compteLie: "330" })).rejects.toThrow("il se range seulement en Courant");
  });

  it("convention de compte (écart E04) et admission par le Conseil d'Administration (écart E05)", async () => {
    await connecter("bkasongo");
    const cv = await api.comptesEpargne.convention(2);
    expect([cv.compte.numero, cv.client.numero, cv.entete.nom, cv.coopec]).toEqual(["0412-000318-02", "0412-000318", "COOPEC Tujenge", true]);
    const t = await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Ngoy", postnom: "Mwamba", prenom: "Anne", naissance: "1988-06-01",
      pieceType: "Carte d'électeur", pieceNumero: "1-0412-0777", pieceExpire: "2031-01-01", adresse: "Matete" });
    await connecter("jpmukendi");
    const i = await api.societe.lire();
    await api.societe.enregistrer({ ...i.institution, delegationAdmission: "" });
    await expect(viserClient(t.id)).rejects.toThrow("décision du Conseil d'Administration");
    const v = await viserClient(t.id, { admissionLe: "2026-11-04", admissionReference: "PV CA n° 12/2026" });
    expect([v.statut, v.admissionLe, v.admissionReference]).toEqual(["actif", "2026-11-04", "PV CA n° 12/2026"]);
  });

  it("centrale des incidents de paiement (écart E06) : ouvertures et nouveaux clients à déclarer sous deux jours ouvrables, déclaration, ICU", async () => {
    await journeeOuverte();
    await connecter("bkasongo");
    const t = await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Kasa", postnom: "Lufu", prenom: "Rita", naissance: "1993-07-01",
      pieceType: "Carte d'électeur", pieceNumero: "1-0412-0666", pieceExpire: "2031-01-01", adresse: "Matete" });
    await connecter("engalula");   // la caissière n'a pas les Centrales de la BCC
    await expect(api.conformite.cip("2026-01-01", "2026-12-31")).rejects.toThrow("Droit manquant");
    await connecter("jpmukendi");
    await viserClient(t.id);
    const l = await api.conformite.cip("2026-11-01", "2026-11-30", "a_declarer");
    const nc = l.find((e) => e.type === "nouveau_client" && e.tiersId === t.id)!;
    expect([nc.date, nc.echeance, nc.icu]).toEqual(["2026-11-05", "2026-11-09", ""]);   // jeudi 5 novembre : échéance le lundi 9
    await expect(api.conformite.declarerCip({ evenements: [{ type: nc.type, objetId: nc.objetId }], date: "2026-11-04", reference: "CIP-1" })).rejects.toThrow("précède");
    await api.conformite.declarerCip({ evenements: [{ type: nc.type, objetId: nc.objetId }], date: "2026-11-05", reference: "CIP-1" });
    await expect(api.conformite.declarerCip({ evenements: [{ type: nc.type, objetId: nc.objetId }], date: "2026-11-05", reference: "CIP-2" })).rejects.toThrow("déjà déclaré");
    expect((await api.conformite.cip("2026-11-01", "2026-11-30", "declare")).map((e) => [e.membre, e.reference])).toEqual([[t.numero, "CIP-1"]]);
    await connecter("bkasongo");   // l'ICU se note dans la fiche du membre (S46), par l'agent (registre T271)
    await api.conformite.noterIcu(t.id, { icu: "ICU-0001" });
    await expect(api.conformite.noterIcu(1, { icu: "ICU-0001" })).rejects.toThrow("déjà noté");
    // Registre E06-2 (Instr. BCC 52, art. 13) : consultation préalable du SRCC notée pour une ouverture de compte ; jours fériés hors de l'échéance
    const oc = (await api.conformite.cip("2000-01-01", "2026-11-30")).find((e) => e.type === "ouverture_compte")!;
    expect([oc.consulteLe, oc.reponseSrcc]).toEqual(["", ""]);
    await expect(api.conformite.noterConsultationCip({ compteId: oc.objetId, date: "2026-11-30", reference: "SRCC-77" })).rejects.toThrow("précède l'ouverture");
    await api.conformite.noterConsultationCip({ compteId: oc.objetId, date: oc.date, reference: "SRCC-77" });
    await expect(api.conformite.noterConsultationCip({ compteId: oc.objetId, date: oc.date, reference: "SRCC-78" })).rejects.toThrow("déjà notée");
    expect((await api.conformite.cip("2000-01-01", "2026-11-30")).find((e) => e.type === "ouverture_compte" && e.objetId === oc.objetId)!.reponseSrcc).toBe("SRCC-77");
    _etat().feries.push({ date: "2026-11-06", description: "Essai", exercice: 2026 });
    expect((await api.conformite.cip("2026-11-01", "2026-11-30")).find((e) => e.type === "nouveau_client" && e.tiersId === t.id)!.echeance).toBe("2026-11-10");
    // Incident de paiement et sa régularisation (Instr. BCC 52, art. 10, 11 et 17) ; le compte d'abord au SRCC (art. 20)
    await connecter("jpmukendi");
    const usd = _etat().comptes.find((c) => c.numero === "0412-000318-01")!;
    const i = (await api.incidents.declarer({ type: "incident_paiement", description: "Avis de prélèvement falsifié", compteId: usd.id, instrument: "avis_prelevement",
      instrumentReference: "AP-2026-090", motif: "instrument_irregulier", constateLe: "2026-11-05" })).incidents.find((x) => x.instrumentReference === "AP-2026-090")!;
    await api.incidents.traiter(i.id, { traitement: "Prélèvement rejeté", regularise: true });
    const li = (await api.conformite.cip("2026-11-01", "2026-11-30")).filter((x) => x.objetId === i.id && ["incident_paiement", "regularisation_incident"].includes(x.type));
    expect(li.map((x) => [x.type, x.typeLibelle, x.date, x.echeance, x.compte])).toEqual([
      ["incident_paiement", "Incident de paiement", "2026-11-05", "2026-11-10", "0412-000318-01"],
      ["regularisation_incident", "Régularisation d'un incident de paiement", "2026-11-05", "2026-11-10", "0412-000318-01"]]);
    const ev = [{ type: "incident_paiement", objetId: i.id }];
    await expect(api.conformite.declarerCip({ evenements: ev, date: "2026-11-05", reference: "CIP-I1" })).rejects.toThrow("Compte 0412-000318-01 : déclarer d'abord son ouverture au SRCC (Instr. BCC 52, art. 20).");
    // Art. 14 : la déclaration d'ouverture contient le RIB du compte ; refusée tant qu'il est incomplet (registre T363), comme le serveur
    const declarerOuv = () => api.conformite.declarerCip({ evenements: [{ type: "ouverture_compte", objetId: usd.id }], date: "2026-11-05", reference: "SRCC-1" });
    const RIB_INCOMPLET = "Compte 0412-000318-01 : RIB incomplet, remplir le Code établissement (BCC) dans Info société et le Code agence (RIB) de l'agence (Instr. BCC 52, art. 14 ; Instr. BCC 28, annexe).";
    await expect(declarerOuv()).rejects.toThrow(RIB_INCOMPLET);
    // Art. 14 : identité du titulaire, type, nature, RIB (Instr. BCC 28, annexe), devise et statut du compte, comme le serveur
    const lu = async () => (await api.conformite.cip("2000-01-01", "2026-11-30")).find((x) => x.type === "ouverture_compte" && x.objetId === usd.id)!;
    const soc = (await api.societe.lire()).institution;
    expect([soc.codeEtablissement, (await lu()).rib]).toEqual(["", ""]);   // code établissement absent : pas de RIB
    await expect(api.societe.enregistrer({ ...soc, codeEtablissement: "123456" })).rejects.toThrow("Code établissement (BCC) : cinq chiffres au plus (Instr. BCC 28, annexe).");
    await api.societe.enregistrer({ ...soc, codeEtablissement: "123" });
    const x = await lu();
    expect([x.genre, x.dateNaissance, x.lieuNaissance, x.adresse, x.formeJuridique, x.typeCompte, x.natureCompte, x.devise, x.statutCompte]).toEqual(
      ["Féminin", "", "", "Matete, quartier Kinsaku", "", "Compte d'épargne", "Compte individuel", "USD", "Ouvert"]);
    expect(x.rib).toBe("");   // code agence du RIB pas encore attribué (registre T362)
    const nk = (await api.conformite.cip("2026-11-01", "2026-11-30")).find((e) => e.type === "nouveau_client" && e.tiersId === t.id)!;
    expect([nk.dateNaissance, nk.lieuNaissance, nk.typeCompte, nk.natureCompte, nk.rib, nk.statutCompte]).toEqual(["1993-07-01", "Kinshasa", "", "", "", ""]);
    await expect(declarerOuv()).rejects.toThrow(RIB_INCOMPLET);   // le code agence manque encore
    const a = (await api.societe.lire()).agences[0]!;
    await api.societe.enregistrerAgence({ ...a, codeRib: "00412" }, a.id);
    await declarerOuv();
    expect((await lu()).rib).toHaveLength(23);
    await api.conformite.declarerCip({ evenements: [...ev, { type: "regularisation_incident", objetId: i.id }], date: "2026-11-05", reference: "CIP-I1" });
  });

  it("RIB (Instr. BCC 28, annexe) : 00123 00412 00000000318, clé 97 - (100 x N modulo 97) = 58, comme le serveur", () => {
    expect(rib("123", "00412", "00000000318")).toBe("00123004120000000031858");
    expect(Number(BigInt("00123004120000000031858") % 97n)).toBe(0);   // § 4 : reste nul
    expect([rib("", "00412", "00000000318"), rib("123456", "00412", "00000000318"), rib("123", "412", "00000000318"), rib("123", "00412", "0412-000318")]).toEqual(["", "", "", ""]);
  });

  it("coordonnées bancaires (Instr. BCC 28, annexe ; registres T362 et T363) : code agence du RIB sur la page Agence, numéro de compte de onze chiffres, RIB déclaré au SRCC", async () => {
    await connecter("jpmukendi");
    const usd = _etat().comptes.find((c) => c.numero === "0412-000318-01")!;
    expect(numeroRib(usd)).toBe(String(usd.id).padStart(11, "0"));
    const soc = await api.societe.lire();
    const a = soc.agences[0]!;
    expect(a.codeRib).toBe("");
    await expect(api.societe.enregistrerAgence({ ...a, codeRib: "412" }, a.id)).rejects.toThrow("Code agence (RIB) : cinq chiffres (Instr. BCC 28, annexe).");
    expect((await api.societe.enregistrerAgence({ ...a, codeRib: "00412" }, a.id)).agences.find((x) => x.id === a.id)!.codeRib).toBe("00412");
    const lemba = { code: "0413", nom: "Lemba", autorisationReference: "BCC/DSIF/2026/41", autorisationLe: "2026-10-01", fuseau: "Africa/Kinshasa", ...ADRESSE_KIN };
    await expect(api.societe.enregistrerAgence({ ...lemba, codeRib: "00412" })).rejects.toThrow("Ce Code agence (RIB) existe déjà.");
    await api.societe.enregistrerAgence({ ...lemba, codeRib: "" });
    const lu = async (type: string) => (await api.conformite.cip("2000-01-01", "2026-11-30")).filter((e) => e.type === type);
    expect((await lu("ouverture_compte")).find((e) => e.objetId === usd.id)!.rib).toBe("");   // code établissement absent
    await api.societe.enregistrer({ ...soc.institution, codeEtablissement: "123" });
    const x = (await lu("ouverture_compte")).find((e) => e.objetId === usd.id)!.rib;
    expect([x, x.length, x.slice(0, 10), Number(BigInt(x) % 97n)]).toEqual([rib("123", "00412", String(usd.id).padStart(11, "0")), 23, "0012300412", 0]);
    expect([...new Set((await lu("nouveau_client")).map((e) => e.rib))]).toEqual([""]);
    // Instr. BCC 52, art. 16 : avant toute déclaration d'ouverture au SRCC, les deux codes se changent ; ensuite ils ne changent plus (registres T292 et T362)
    const a2 = (await api.societe.lire()).agences.find((y) => y.id === a.id)!;
    const agence = (codeRib: string) => api.societe.enregistrerAgence({ ...a2, codeRib }, a.id);
    const etablissement = async (codeEtablissement: string) => api.societe.enregistrer({ ...(await api.societe.lire()).institution, codeEtablissement });
    await agence("00414"); await agence("00412");
    await etablissement("124"); await etablissement("123");
    const ouv = (await lu("ouverture_compte")).find((e) => e.objetId === usd.id)!;
    await api.conformite.declarerCip({ evenements: [{ type: "ouverture_compte", objetId: usd.id }], date: ouv.date, reference: "SRCC-1" });
    await expect(agence("00414")).rejects.toThrow("Des comptes de cette agence sont déclarés au SRCC : leur RIB porte ce code agence, il ne change plus (Instr. BCC 52, art. 16).");
    await expect(etablissement("124")).rejects.toThrow("Des comptes sont déclarés au SRCC : leur RIB porte ce code établissement, il ne change plus (Instr. BCC 52, art. 16).");
    await agence("00412"); await etablissement("123");   // inchangés : permis
    const l = (await api.societe.lire()).agences.find((y) => y.code === "0413")!;   // Lemba : aucun compte déclaré
    await api.societe.enregistrerAgence({ ...l, codeRib: "00415" }, l.id);
    await api.societe.enregistrerAgence({ ...l, codeRib: "00416" }, l.id);
  });

  it("visa refusé sans copie de la pièce d'identité (écart E03, décision du porteur ; Instr. BCC 15, art. 12 et 29)", async () => {
    await connecter("bkasongo");
    const t = await creerOrigine({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Lusamba", postnom: "Kitenge", prenom: "Paul", naissance: "1985-02-03",
      pieceType: "Carte d'électeur", pieceNumero: "1-0412-0555", pieceExpire: "2031-01-01", adresse: "Matete" });
    await connecter("jpmukendi");
    await expect(viserClient(t.id)).rejects.toThrow("copie de la pièce d'identité, justificatif d'adresse");
    await api.tiers.changerSpecimen(t.id, { copiePiece: COPIE_PIECE });
    await expect(viserClient(t.id)).rejects.toThrow("Manquant : justificatif d'adresse");
    await api.tiers.changerSpecimen(t.id, { justificatifAdresse: COPIE_PIECE });
    expect((await viserClient(t.id)).statut).toBe("actif");
  });

  it("plaintes (écart E07 ; Instr. BCC 39) : référence unique, réponse sous 45 jours, réparation si fondée, rapport trimestriel", async () => {
    await journeeOuverte();
    const p = await api.plaintes.enregistrer({ cle: cle(), tiersId: 1, canal: "personne", provenance: "guichet", nature: "retrait", objet: "Attente de deux heures au guichet" });
    expect([p.reference, p.recueLe, p.echeance, p.plaignant]).toEqual(["PL-2026-000001", "2026-11-05", "2026-12-20", "Kalala Mbuyi Josée"]);
    await expect(api.plaintes.enregistrer({ cle: cle(), canal: "fax", provenance: "agence", nature: "frais", objet: "" })).rejects.toThrow("Plaignant, Objet");
    await expect(api.plaintes.repondre(p.id, { fondee: true, reponse: "Excuses" })).rejects.toThrow("Réservé");   // la caissière enregistre, le chef répond
    await connecter("jpmukendi");
    await expect(api.plaintes.repondre(p.id, { fondee: true, reponse: "Excuses" })).rejects.toThrow("réparation");
    const rp = await api.plaintes.repondre(p.id, { fondee: true, reponse: "Excuses ; un second guichet ouvre aux heures de pointe", reparation: "Frais de la journée remboursés", operationExterieur: false });
    expect([rp.statut, rp.fondee]).toEqual(["repondue", true]);
    const r = await api.plaintes.rapport("2026-10-01", "2026-12-31");
    expect([r.total, r.suites.fondee, r.provenances.find((x) => x.cle === "guichet")!.nombre]).toEqual([1, 1, 1]);
    // Loi 18/019, art. 45, al. 2 et art. 46 : opération de paiement non autorisée ou mal exécutée, trente jours calendaires à compter de la réception
    const pl = (recueLe: string, nature: string) => api.plaintes.enregistrer({ cle: cle(), recueLe, tiersId: 1, canal: "lettre", provenance: "agence", nature, objet: "Prélèvement non autorisé" });
    let q = await pl("2026-10-06", "paiement");
    expect([q.echeance, q.enRetard, q.natureLibelle]).toEqual(["2026-11-05", false, "Opération de paiement non autorisée ou mal exécutée"]);
    q = await pl("2026-10-05", "paiement"); expect([q.echeance, q.enRetard]).toEqual(["2026-11-04", true]);
    q = await pl("2026-10-05", "autre"); expect([q.echeance, q.enRetard]).toEqual(["2026-11-19", false]);
    await expect(pl("2026-10-05", "virement")).rejects.toThrow("nature de l'opération");
    await connecter("plumbala");
    await expect(api.plaintes.lister()).rejects.toThrow("Droit manquant");
  });

  it("réclamation sur un rapport de bureau d'information sur le crédit (Instr. BCC 65, art. 21 et 22 ; registre T388) : bureau, cinq jours ouvrables, transmission et trace écrite, comme le serveur", async () => {
    await journeeOuverte();
    expect([echeanceCip("2026-12-04", 5)]).toEqual(["2026-12-11"]);   // reçue un vendredi
    const corps = { recueLe: "2026-10-30", tiersId: 1, canal: "personne", provenance: "guichet", nature: "bic", objet: "Crédit soldé déclaré impayé", bureau: "BIC Kinshasa" };
    await expect(api.plaintes.enregistrer({ cle: cle(), ...corps, bureau: " " })).rejects.toThrow("À remplir : bureau d'information sur le crédit concerné (Instr. BCC 65, art. 22).");
    const p = await api.plaintes.enregistrer({ cle: cle(), ...corps });
    expect([p.natureLibelle, p.bureau, p.echeance, p.enRetard]).toEqual(["Rapport d'un bureau d'information sur le crédit", "BIC Kinshasa", "2026-11-06", false]);
    _etat().feries.push({ date: "2026-11-04", description: "Essai", exercice: 2026 });
    expect((await api.plaintes.lister("recue")).find((x) => x.id === p.id)!.echeance).toBe("2026-11-09");   // un jour férié ne compte pas
    await connecter("jpmukendi");
    for (const d of [{ reponse: "LR-2026-41" }, { repondueLe: "2026-11-05" }, { repondueLe: "2026-10-32", reponse: "LR-2026-41" }])
      await expect(api.plaintes.repondre(p.id, d)).rejects.toThrow("À remplir : date de transmission au bureau et référence de la trace écrite (Instr. BCC 65, art. 22).");
    for (const le of ["2026-10-29", "2026-11-06"])
      await expect(api.plaintes.repondre(p.id, { repondueLe: le, reponse: "LR-2026-41" })).rejects.toThrow("La date de transmission ne peut pas précéder la réception ni dépasser la journée ouverte.");
    const r = await api.plaintes.repondre(p.id, { repondueLe: "2026-11-05", reponse: "LR-2026-41" });
    expect([r.statut, r.fondee, r.reponse, r.repondueLe, r.reparation, r.echeanceReparation]).toEqual(["repondue", null, "LR-2026-41", "2026-11-05", "", ""]);
    const q = await api.plaintes.enregistrer({ cle: cle(), ...corps, nature: "autre", bureau: "" });
    expect([q.echeance, q.bureau]).toEqual(["2026-12-14", ""]);   // les autres natures gardent leurs délais calendaires
  });

  it("plainte reçue par l'Unité Centrale (Instr. BCC 39, art. 4 ; registre T364) : rattachée à l'agence cochée Siège, comme le serveur", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const corps = { recueLe: "2026-11-05", plaignant: "Mbala Jean", canal: "lettre", provenance: "siege", nature: "credit", objet: "Retard de déblocage" };
    const e = _etat(), p0 = await api.plaintes.enregistrer({ cle: cle(), ...corps });
    expect(e.plaintes.find((x) => x.id === p0.id)!.agenceId).toBe(e.utilisateurs.find((x) => x.login === "jpmukendi")!.agenceId);   // utilisateur d'une agence : son agence
    delete e.utilisateurs.find((x) => x.login === "jpmukendi")!.agenceId;   // utilisateur de « Toutes les agences », comme le serveur (agence de l'utilisateur)
    for (const a of e.agences) a.siege = false;
    await expect(api.plaintes.enregistrer({ cle: cle(), ...corps })).rejects.toThrow("Cocher l'agence Siège");
    e.agences[0]!.siege = true;
    const p = await api.plaintes.enregistrer({ cle: cle(), ...corps });
    expect(e.plaintes.find((x) => x.id === p.id)!.agenceId).toBe(e.agences[0]!.id);
  });

  it("réparation d'une plainte fondée (Instr. BCC 39, art. 15, al. 1 et 2 ; registre T365) : immédiate, ou 45 jours ouvrables pour une opération avec l'extérieur, comme le serveur", async () => {
    await journeeOuverte();
    expect(echeanceCip("2026-09-07", 45)).toBe("2026-11-09");
    const pl = (recueLe: string) => api.plaintes.enregistrer({ cle: cle(), recueLe, plaignant: "Kanku Marie", canal: "lettre", provenance: "agence", nature: "autre", objet: "Transfert reçu de l'étranger non crédité" });
    const p = await pl("2026-08-31"), q = await pl("2026-11-02"), n = await pl("2026-11-02");
    await expect(api.plaintes.reparer(p.id, {})).rejects.toThrow("Réservé");
    await connecter("jpmukendi");
    const rep = (id: number, d: object) => api.plaintes.repondre(id, { fondee: true, reponse: "Erreur reconnue", reparation: "Montant crédité", ...d });
    await expect(rep(p.id, { repondueLe: "2026-08-31" })).rejects.toThrow("opération avec l'extérieur (Instr. BCC 39, art. 15)");
    let r = await rep(p.id, { repondueLe: "2026-08-31", operationExterieur: true });
    expect([r.operationExterieur, r.repareeLe, r.echeanceReparation, r.reparationEnRetard]).toEqual([true, "", "2026-11-02", true]);   // 45 jours ouvrables, dépassés le 05/11
    for (const le of ["2026-08-30", "2026-11-06", "05/11/2026"]) await expect(api.plaintes.reparer(p.id, { repareeLe: le })).rejects.toThrow("Date de réparation invalide.");
    r = await api.plaintes.reparer(p.id, { repareeLe: "2026-11-04" });
    expect([r.repareeLe, r.reparationEnRetard]).toEqual(["2026-11-04", false]);
    await expect(api.plaintes.reparer(p.id, {})).rejects.toThrow("Cette plainte n'attend pas de réparation.");
    _etat().feries.push({ date: "2026-10-01", description: "Essai", exercice: 2026 });
    expect((await api.plaintes.lister("repondue")).find((x) => x.id === p.id)!.echeanceReparation).toBe("2026-11-03");   // un jour férié de l'institution ne compte pas
    r = await rep(q.id, { operationExterieur: false });   // al. 1 : réparation immédiate, à la date de la réponse
    expect([r.repareeLe, r.echeanceReparation, r.reparationEnRetard]).toEqual([r.repondueLe, "", false]);
    await expect(api.plaintes.reparer(q.id, {})).rejects.toThrow("Cette plainte n'attend pas de réparation.");
    r = await api.plaintes.repondre(n.id, { fondee: false, reponse: "Transfert crédité le jour de sa réception", operationExterieur: true });
    expect([r.operationExterieur, r.repareeLe, r.echeanceReparation]).toEqual([null, "", ""]);
    await expect(api.plaintes.reparer(n.id, {})).rejects.toThrow("Cette plainte n'attend pas de réparation.");
  });

  it("refuse ce qui doit l'être", async () => {
    await journeeOuverte();
    await expect(api.guichet.retrait({ cle: cle(), compteId: 3, montant: 60000, coupures: { 100: 6 } })).rejects.toThrow("solde disponible");
    await expect(api.guichet.depot({ cle: cle(), compteId: 2, montant: 30000, coupures: { 20000: 1 } })).rejects.toThrow("billetage ne fait pas");
  });

  it("exercices (S11, p. 20 et 21) : année obligatoire et unique, cases Actif, Ouvert, Validé, ouverture avec les journaux", async () => {
    await connecter("jpmukendi");
    let l = await api.exercices.lire();
    expect([l.exercices.map((e) => [e.annee, e.ouvert, e.valide]), l.enCours]).toEqual([[[2025, true, true], [2026, true, false]], 2026]);
    await expect(api.exercices.enregistrer({ annee: "", lignes: [] })).rejects.toThrow("année");
    await expect(api.exercices.enregistrer({ annee: "20x7", lignes: [] })).rejects.toThrow("invalide");
    await expect(api.exercices.enregistrer({ annee: "2026", lignes: [] })).rejects.toThrow("existe déjà");
    l = await api.exercices.enregistrer({ annee: "2027", lignes: [] });
    expect(l.exercices).toContainEqual({ annee: 2027, actif: false, ouvert: false, valide: false, clotureLe: "" });
    await expect(api.exercices.enregistrer({ annee: "", lignes: [{ annee: 2027, actif: true, ouvert: false, valide: false }] })).rejects.toThrow("Un seul exercice actif");
    await expect(api.exercices.enregistrer({ annee: "", lignes: [{ annee: 2025, actif: false, ouvert: true, valide: false }] })).rejects.toThrow("ne se rouvre pas");
    await expect(api.journees.ouvrir("2027-01-04")).rejects.toThrow("pas ouvert");   // registre S11-2
    l = await api.exercices.enregistrer({ annee: "", lignes: [{ annee: 2026, actif: false, ouvert: true, valide: false }, { annee: 2027, actif: true, ouvert: false, valide: false }] });
    expect([l.exercices.find((e) => e.annee === 2027)?.actif, l.enCours]).toEqual([true, 2027]);
    l = await api.exercices.ouvrir(2027);
    expect([l.details.filter((d) => d.annee === 2027).length, l.enCours]).toEqual([l.journaux.length, 2027]);
    await expect(api.exercices.ouvrir(2027)).rejects.toThrow("déjà ouvert");
    // Compléter journal détail (registre S11-8)
    // Plan d'allègement, point 8.6 : sans exercice en cours, le plus ancien exercice ouvert et non clôturé le devient
    l = await api.exercices.enregistrer({ annee: "2028", lignes: [{ annee: 2027, actif: false, ouvert: true, valide: false }] });
    expect(l.enCours).toBe(2026);
    l = await api.exercices.enregistrer({ annee: "", lignes: [{ annee: 2026, actif: false, ouvert: true, valide: false }, { annee: 2028, actif: true, ouvert: true, valide: false }] });
    l = await api.exercices.completer([1]);
    expect(l.details.filter((d) => d.annee === 2028).map((d) => d.journalId)).toEqual([1]);
    await connecter("bkasongo");
    await expect(api.exercices.enregistrer({ annee: "2029", lignes: [] })).rejects.toThrow("Droit manquant");
  });

  it("guichets (S08 p. 18, S09 p. 19) : champs obligatoires, code unique, ouverture d'un guichet actif, fermeture", async () => {
    await connecter("jpmukendi"); await api.journees.ouvrir("2026-11-05");
    const d = { agenceId: 1, code: "G3", designation: "Caisse 3", typeGuichet: "SECONDAIRE", journalId: 1,
      plafonds: { CDF: { maximum: 0, retrait: 0 }, USD: { maximum: 0, retrait: 0 } } as Record<string, { maximum: number | null; retrait: number | null }>, compteGuichet: "57000000", compteLiaison: "57900000", compteSurplus: "", compteManquant: "", actif: false };
    await expect(api.guichets.enregistrer({ ...d, designation: "" })).rejects.toThrow("désignation");
    await expect(api.guichets.enregistrer({ ...d, compteSurplus: "57A" })).rejects.toThrow("chiffres");
    await expect(api.guichets.enregistrer({ ...d, compteSurplus: "5799" })).rejects.toThrow("plan de comptes");   // règle T16
    await expect(api.guichets.enregistrer({ ...d, plafonds: { CDF: { maximum: 0, retrait: 0 } } })).rejects.toThrow("(USD)");   // registre S08-3 : une valeur par devise tenue
    await expect(api.guichets.enregistrer({ ...d, journalId: 3 })).rejects.toThrow("Journal inconnu");          // registre S08-2
    const g3 = (await api.guichets.enregistrer(d)).guichets.find((g) => g.code === "G3")!;
    expect([g3.typeGuichet, g3.actif, g3.ouvert, g3.billetage]).toEqual(["SECONDAIRE", false, false, true]);
    // Un type de plus s'ajoute depuis la fiche du guichet (registre T234) : en capitales, sans doublon, puis il se choisit
    expect((await api.guichets.lire()).types).toEqual(["PRINCIPALE", "SECONDAIRE"]);
    await expect(api.guichets.ajouterType({ libelle: "  " })).rejects.toThrow("Nouveau type");
    await expect(api.guichets.ajouterType({ libelle: "x".repeat(31) })).rejects.toThrow("30 caractères");
    await expect(api.guichets.ajouterType({ libelle: "secondaire" })).rejects.toThrow("existe déjà");
    await expect(api.guichets.enregistrer({ ...d, code: "G5", typeGuichet: "MOBILE" })).rejects.toThrow("Type de guichet inconnu");
    expect(await api.guichets.ajouterType({ libelle: " point  mobile " })).toEqual({ types: ["PRINCIPALE", "SECONDAIRE", "POINT MOBILE"], type: "POINT MOBILE" });
    expect((await api.guichets.enregistrer({ ...d, code: "G5", designation: "Caisse 5", typeGuichet: "POINT MOBILE" })).guichets.find((g) => g.code === "G5")!.typeGuichet).toBe("POINT MOBILE");
    await expect(api.guichets.enregistrer(d)).rejects.toThrow("existe déjà");
    // Modifier (p. 12, registre S08-8) : même code accepté pour le même guichet
    const m = (await api.guichets.enregistrer({ ...d, designation: "Caisse trois", plafonds: { ...d.plafonds, USD: { maximum: 500000, retrait: 0 } } }, g3.id)).guichets.find((g) => g.id === g3.id)!;
    expect([m.nom, m.plafonds.USD?.maximum]).toEqual(["Caisse trois", 500000]);
    await connecter("engalula");
    await expect(api.guichets.ouvrir(g3.id)).rejects.toThrow("inactif");
    const g2 = (await api.guichets.ouvrir(2)).guichets.find((g) => g.id === 2)!;
    expect([g2.ouvert, g2.dateOuverture]).toEqual([true, "2026-11-05"]);
    await expect(api.guichets.fermer(2)).rejects.toThrow("billetage");                 // registre S09-5
    const sid = (await api.caisses.duCaissier())!.id;
    for (const dv of ["CDF", "USD"] as const) await api.caisses.saisirBilletage(sid, dv, await api.caisses.theorique(sid, dv));
    await api.guichets.fermer(2);
    expect((await api.caisses.duCaissier())?.statut).toBe("fermee");
    expect((await api.guichets.ouvrir(2)).guichets.find((g) => g.id === 2)!.ouvert).toBe(true);   // registre S09-6 : réouverture
    await api.guichets.fermer(2);
    await expect(api.guichet.depot({ cle: cle(), compteId: 2, montant: 1000000, coupures: { 10000: 1 } })).rejects.toThrow("Aucune caisse ouverte");
  });

  it("arrêté de caisse (S79, p. 90 et 91) : sans comptage d'ouverture, Solde Caisse, saisie refaite tant que non validée (sans Bon de Caisse, T130)", async () => {
    const { s } = await journeeOuverte();
    const avant = await api.caisses.theorique(s.id, "CDF");
    await api.guichet.depot({ cle: cle(), compteId: 2, montant: 1000000, coupures: { 10000: 1 } });
    expect((await api.caisses.theorique(s.id, "CDF"))[10000]).toBe((avant[10000] ?? 0) + 1);
    const b = await api.caisses.saisirBilletage(s.id, "CDF", { 10000: 1 });
    const b2 = await api.caisses.saisirBilletage(s.id, "CDF", await api.caisses.theorique(s.id, "CDF"));
    expect(b2.id).toBe(b.id);
  });

  it("dépôt et retrait (S74, p. 86) : Mandataire et Motif, sans visa ni cases à cocher que Microfina++ ne montre pas", async () => {
    await journeeOuverte();
    const d = await api.guichet.depot({ cle: cle(), compteId: 2, montant: 500000, coupures: { 5000: 1 }, mandataire: "Moi même", motif: "ECOLAGE" });
    expect([d.statut, d.remisPar, d.motif]).toEqual(["validee", "Moi même", "ECOLAGE"]);
    const r = await api.guichet.retrait({ cle: cle(), compteId: 1, montant: 150000, coupures: { 100: 15 }, motif: "Loyer" });
    expect([r.statut, r.motif]).toEqual(["validee", "Loyer"]);
  });

  it("V054-8 : le retrait d'un titulaire mineur non émancipé se paie à son représentant légal (Code civil, livre III, art. 139 ; Code de la famille, art. 221 ; registre T382), comme le serveur", async () => {
    await journeeOuverte();
    const retrait = () => api.guichet.retrait({ cle: cle(), compteId: 1, montant: 100000, coupures: { 100: 10 } });
    const titulaire = (await retrait()).remisPar;                       // majeur : le titulaire, comme avant
    expect(titulaire).not.toContain("représentant");
    const k = _etat().tiers.find((t) => t.id === 1)!;
    k.naissance = "2012-06-01";
    await expect(retrait()).rejects.toThrow("représentant légal");     // mineur sans représentant enregistré : refusé
    k.representantLegal = "Mbuyi Jean, Père";
    expect((await retrait()).remisPar).toBe("Mbuyi Jean, Père (représentant légal)");
    const p = await api.guichet.parts({ cle: cle(), tiersId: 1, sens: "retrait", nombre: 1, coupures: { 1000: 4 } });   // COOPEC : retrait de parts
    expect(p.remisPar).toBe("Mbuyi Jean, Père (représentant légal)");
    k.emancipationReference = "TPE Matete RC 112/2026";
    expect((await retrait()).remisPar).toBe(titulaire);                 // émancipé : le titulaire
  });

  it("V054-8 : le retrait déplacé (S116, payé en caisse S82) d'un titulaire mineur se paie à son représentant légal ; sans représentant, refusé (registre T382), comme le serveur", async () => {
    await journeeOuverte();
    const E0 = _etat(), j = E0.journees.at(-1)!, k = E0.tiers.find((t) => t.id === 1)!, cpt = E0.comptes.find((x) => x.id === 1)!;
    E0.agences.push({ ...E0.agences[0]!, id: 2, code: "0413", nom: "Limete" });
    const retrait = () => {
      E0.operationsCompta.push({ id: Math.max(0, ...E0.operationsCompta.map((x) => x.id)) + 1, cle: cle(), type: "deplacee", statut: "visee", date: j.date, journalId: null, periode: "",
        reference: "AV-9", libelle: "Retrait déplacé", montant: 100000, devise: cpt.devise, sens: "RETRAIT", lignes: [], compteDepotId: cpt.id, compteDepotDestId: null, agenceClientId: 2,
        numeroClient: k.numero, nomClient: "Mbuyi Paul", typeBudgetId: null, ligneBudgetId: null, saisiPar: 3, visePar: 2, piece: "" });
      return E0.operationsCompta.at(-1)!;
    };
    await connecter("engalula");
    const payer = (o: { id: number }) => api.operationsCompta.payer(o.id, { cle: cle(), coupures: { 100: 10 } });
    const remis = (o: { operationId?: number | null }) => E0.operations.find((x) => x.id === o.operationId)!.remisPar;
    const o1 = retrait();
    expect((await payer(o1)).statut).toBe("payee");
    expect(remis(o1)).toBe("Mbuyi Paul");                               // majeur : la personne saisie, comme avant
    k.naissance = "2012-06-01";
    const o2 = retrait();
    await expect(payer(o2)).rejects.toThrow("représentant légal");     // mineur sans représentant enregistré : refusé
    expect(o2.statut).toBe("visee");
    k.representantLegal = "Mbuyi Jean, Père";
    expect((await payer(o2)).statut).toBe("payee");
    expect(remis(o2)).toBe("Mbuyi Jean, Père (représentant légal)");
  });

  it("enrôlement (S37) : champs obligatoires de la p. 49, personnes liées, photo et specimen", async () => {
    await connecter("bkasongo");
    const base = { ...enrolementVide("2026-11-05"), ...IDENTITE, nom: "Tshala", pieceType: "Passeport", pieceNumero: "OP1" };
    await expect(api.tiers.creer(base)).rejects.toThrow("type de compte à créer");
    await expect(api.tiers.creer({ ...base, produitCode: "EAV-CDF", liees: [999] })).rejects.toThrow("Personne liée");
    await expect(api.tiers.creer({ ...base, produitCode: "EAV-CDF" }, { photo: "data:text/html;base64,AA==" })).rejects.toThrow("PNG ou JPEG");
    await expect(api.tiers.creer({ ...base, produitCode: "EAV-CDF", sexe: "X" as "F" })).rejects.toThrow("Sexe");
    const t = await api.tiers.creer({ ...base, produitCode: "EAV-USD", premierDepot: 2000, resident: false, liees: [1], sexe: "F", telephone: "+243 810 000 000" }, { signature: "data:image/png;base64,iVBORw0KGgo=" });
    expect(t).toMatchObject({ sexe: "F", telephone: "+243 810 000 000", statut: "a_viser", produitCode: "EAV-USD", premierDepot: 2000, resident: false, liees: [1], specimen: true, photo: false });
  });

  it("données signalétiques (Instr. BCC 65, art. 3 et 5 ; registre T386) : numéro national d'une personne physique, identification nationale et impôt d'une personne morale", async () => {
    await connecter("bkasongo");
    const p = await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Mbala", pieceType: "Passeport", pieceNumero: "NIN-1", pieceExpire: "2031-01-01",
      adresse: "Gombe", identificationNational: " 1-0412-55 ", idNat: "X" });
    expect([p.identificationNational, p.idNat]).toEqual(["1-0412-55", ""]);
    const sans = await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Sans", pieceType: "Passeport", pieceNumero: "NIN-2", pieceExpire: "2031-01-01", adresse: "Gombe" });
    expect(sans.identificationNational).toBe("");   // « lorsqu'il existe »
    const sig = { ...REP, nom: "Ilunga", postnom: "", prenom: "Paul", pieceType: "Passeport", pieceNumero: "OP9", signature: "data:image/png;base64,iVBORw0KGgo=" };
    const e = await api.tiers.creerEntreprise({ ...enrolementVide("2026-11-05"), ...IDENTITE, ...ACTIVITE, typeClient: "Entreprises privées", zone: "Matete", produitCode: "EAV-CDF",
      nom: "Boulangerie Kinsaku SARL", formeJuridique: "Société à responsabilité limitée", registre: "CD/KNG/RCCM/24-B-00001", adresse: "Matete, avenue Kinsaku",
      idNat: "01-83-N12345A", numeroImpot: "A1234567B" }, { ...sig, signature: undefined }, [sig]);
    expect([e.idNat, e.numeroImpot, e.identificationNational]).toEqual(["01-83-N12345A", "A1234567B", ""]);
    // groupement sans personnalité juridique : pas de numéro de personne morale ; celui de chaque membre se note avec lui
    const mb = { ...REP, nom: "Mbuyi", postnom: "", prenom: "Anne", pieceType: "Carte d'électeur", pieceNumero: "1-0412-7777", qualite: "", copiePiece: PNG, identificationNational: "1-0412-99" };
    const g = await api.tiers.creerGroupe({ ...enrolementVide("2026-11-05"), ...IDENTITE, origineFonds: "", typeClient: "", formeJuridique: "Groupement sans personnalité juridique",
      produitCode: "EAV-CDF", nom: "Grp Kinsaku 9", adresse: "Matete", nbFemmes: 1, idNat: "X", numeroImpot: "Y" }, [mb]);
    expect([g.idNat, g.numeroImpot, g.membres[0]!.identificationNational]).toEqual(["", "", "1-0412-99"]);
  });

  it("enrôlement d'une entreprise (S38) : zone obligatoire (p. 50), mentions de l'art. 17, dirigeant et signataires", async () => {
    await connecter("bkasongo");
    const sig = { ...REP, nom: "Ilunga", postnom: "", prenom: "Paul", pieceType: "Passeport", pieceNumero: "OP9", signature: "data:image/png;base64,iVBORw0KGgo=" };
    const base = { ...enrolementVide("2026-11-05"), ...IDENTITE, ...ACTIVITE, typeClient: "Entreprises privées", zone: "Matete", produitCode: "EAV-CDF", nom: "Boulangerie Kinsaku SARL",
      formeJuridique: "Société à responsabilité limitée", registre: "CD/KNG/RCCM/24-B-00001", adresse: "Matete, avenue Kinsaku" };
    await expect(api.tiers.creerEntreprise({ ...base, zone: "" }, null, [sig])).rejects.toThrow("zone");
    await expect(api.tiers.creerEntreprise({ ...base, secteurActivite: "", typeActivite: "" }, sig, [sig])).rejects.toThrow("À remplir : activité");   // Instr. BCC 15, art. 17 ; loi 22/068, art. 34, al. 3
    await expect(api.tiers.creerEntreprise({ ...base, typeClient: "Client" }, null, [sig])).rejects.toThrow("Type inconnu");
    await expect(api.tiers.creerEntreprise(base, { ...sig, pieceType: "Badge" }, [sig])).rejects.toThrow("Dirigeant : Type de pièce non admis");
    await expect(api.tiers.creerEntreprise(base, sig, [{ ...sig, nom: "" }])).rejects.toThrow("Signataire 1 : à remplir : nom");
    // mentions complètes (loi 22/068, art. 31 et 33 ; Instr. BCC 15, art. 13 et 16 ; confrontation du 21/11/2026, E1)
    await expect(api.tiers.creerEntreprise(base, { ...sig, naissance: "" }, [sig])).rejects.toThrow("date de naissance");
    await expect(api.tiers.creerEntreprise(base, sig, [{ ...sig, qualite: "" }])).rejects.toThrow("qualité ou pouvoir");
    await expect(api.tiers.creerEntreprise(base, { ...sig, quartier: "" }, [sig])).rejects.toThrow("adresse");
    // copies de la pièce et du pouvoir (Instr. BCC 15, art. 12, al. 2 et 29 ; loi 22/068, art. 33, al. 2)
    await expect(api.tiers.creerEntreprise(base, sig, [{ ...sig, copiePiece: "" }])).rejects.toThrow("Signataire 1 : copie de la pièce d'identité à charger");
    await expect(api.tiers.creerEntreprise(base, { ...sig, copiePouvoir: undefined }, [sig])).rejects.toThrow("Dirigeant : copie du pouvoir de représentation à charger");
    const t = await api.tiers.creerEntreprise(base, { ...sig, signature: undefined }, [sig]);
    expect(t).toMatchObject({ type: "morale", nom: "Boulangerie Kinsaku SARL", zone: "Matete", specimen: true, signataires: [{ nom: "Ilunga", specimen: true, copiePiece: true }],
      dirigeant: { specimen: false, copiePiece: true, copiePouvoir: true } });
    expect((await api.tiers.rechercher("boulangerie")).map((x) => x.id)).toContain(t.id);
  });

  it("mise à jour d'une entreprise et d'un groupe (S46, registre S46-2) : onglets de l'enrôlement, signataires et membres gardés, retirés, ajoutés", async () => {
    await journeeOuverte();
    await connecter("bkasongo");
    const sig = { ...REP, nom: "Ilunga", postnom: "", prenom: "Paul", pieceType: "Passeport", pieceNumero: "OP9", signature: "data:image/png;base64,iVBORw0KGgo=" };
    const base = { ...enrolementVide("2026-11-05"), ...IDENTITE, ...ACTIVITE, typeClient: "Entreprises privées", zone: "Matete", produitCode: "EAV-CDF", nom: "Boulangerie Kinsaku SARL",
      formeJuridique: "Société à responsabilité limitée", registre: "CD/KNG/RCCM/24-B-00001", adresse: "Matete, avenue Kinsaku" };
    const e = await api.tiers.creerEntreprise(base, { ...sig, pieceNumero: "OP1", signature: undefined }, [sig]);
    const g = await api.tiers.creerGroupe({ ...enrolementVide("2026-11-05"), ...IDENTITE, ...ACTIVITE, formeJuridique: ASBL, registre: "F.92/0412/2020", produitCode: "EAV-CDF",
      nom: "Mamans de Kinsaku", adresse: "Matete", nbFemmes: 12, objetRelation: "Épargne du groupe" },
      [{ ...sig, pieceNumero: "OP8" }, { ...sig, nom: "Mbuyi", pieceNumero: "OP7" }], {}, { ...sig, nom: "Kalala", pieceNumero: "DG1" });
    await api.tiers.changerSpecimen(e.id, { copiePiece: PNG, justificatifAdresse: PNG });   // statuts et registre (loi 22/068, art. 34)
    await api.tiers.changerSpecimen(g.id, { copiePiece: PNG, justificatifAdresse: PNG });
    await connecter("jpmukendi"); await viserClient(e.id); await viserClient(g.id); await connecter("bkasongo");
    const garde = (r: Representant) => ({ ...r, photo: undefined, signature: undefined, copiePiece: undefined, copiePouvoir: undefined,
      existant: { photo: r.photo, specimen: r.specimen, copiePiece: r.copiePiece, copiePouvoir: r.copiePouvoir } });
    const nouveau = { ...REP, nom: "Kabila", postnom: "", prenom: "Rose", pieceType: "Carte d'électeur", pieceNumero: "9-0412-0001", pieceExpire: "2031-01-01" };
    const te = (await api.tiers.lire(e.id))!;
    const dirigeant = garde(te.dirigeant!);
    await expect(api.tiers.modifier(e.id, te, { dirigeant, signataires: [...te.signataires.map(garde), garde({ ...nouveau, photo: false, specimen: false, copiePiece: false, copiePouvoir: false })] })).rejects.toThrow("Signataire 2 : inconnu");
    await expect(api.tiers.modifier(e.id, { ...te, registre: "" }, { dirigeant, signataires: te.signataires.map(garde) })).rejects.toThrow("registre");
    await expect(api.tiers.modifier(e.id, te, { signataires: te.signataires.map(garde) })).rejects.toThrow("Dirigeant : à remplir");   // loi 22/068, art. 34 (E1)
    const m = await api.tiers.modifier(e.id, { ...te, centreActivite: "Lemba" }, { dirigeant, signataires: [...te.signataires.map(garde), nouveau] });
    expect(m).toMatchObject({ statut: "modifie_a_revalider", centreActivite: "Lemba", signataires: [{ nom: "Ilunga", specimen: true }, { nom: "Kabila", specimen: false }] });
    const tg = (await api.tiers.lire(g.id))!;
    // groupe doté de la personnalité juridique : dirigeant et acte gardés à la mise à jour (Instr. BCC 15, art. 10, 17 et 21). Comme le serveur.
    await expect(api.tiers.modifier(g.id, tg, { membres: tg.membres.map(garde) })).rejects.toThrow("Dirigeant : à remplir");
    await expect(api.tiers.modifier(g.id, { ...tg, registre: "" }, { membres: tg.membres.map(garde), dirigeant: garde(tg.dirigeant!) })).rejects.toThrow("registre ou de l'acte");
    const mg = await api.tiers.modifier(g.id, { ...tg, nbFemmes: 20 }, { membres: tg.membres.slice(1).map(garde), dirigeant: garde(tg.dirigeant!) });
    expect(mg.dirigeant).toMatchObject({ nom: "Kalala", copiePiece: true });
    expect([mg.nbFemmes, mg.membres.map((x) => x.nom), mg.statut]).toEqual([20, ["Mbuyi"], "modifie_a_revalider"]);
    // E8 : retiré, gardé avec sa signature (loi 22/068, art. 48) ; le dirigeant mis à jour garde sa fiche précédente
    expect(mg.representantsRetires?.map((x) => [x.nom, x.specimen])).toEqual([["Kalala", true], ["Ilunga", true]]);
    // registre T45 : un dirigeant enregistré sans copie (avant la règle) est gardé tel quel ; une autre pièce exige les copies
    _etat().tiers.find((x) => x.id === e.id)!.dirigeant = { ...te.dirigeant!, copiePiece: false, copiePouvoir: false };
    const ancien = (await api.tiers.lire(e.id))!;
    expect((await api.tiers.modifier(e.id, ancien, { dirigeant: garde(ancien.dirigeant!), signataires: ancien.signataires.map(garde) })).statut).toBe("modifie_a_revalider");
    await expect(api.tiers.modifier(e.id, ancien, { dirigeant: { ...garde(ancien.dirigeant!), pieceNumero: "OP10" }, signataires: ancien.signataires.map(garde) }))
      .rejects.toThrow("Dirigeant : copie de la pièce d'identité à charger");
  });

  it("fiche de l'entreprise (S38) : forme juridique et listes de S14, bénéficiaire effectif personne physique (Instr. BCC 15, art. 18)", async () => {
    await connecter("bkasongo");
    const base = { ...enrolementVide("2026-11-05"), ...IDENTITE, typeClient: "Entreprises privées", zone: "Matete", produitCode: "EAV-CDF", nom: "Kinsaku Pain SARL",
      formeJuridique: "Société à responsabilité limitée", registre: "R2", adresse: "Matete", ...ACTIVITE, email: "contact@exemple.cd" };
    const dir = { ...REP, nom: "Ilunga", postnom: "", prenom: "Paul", pieceType: "Passeport", pieceNumero: "OP9" };
    await expect(api.tiers.creerEntreprise(base, null, [])).rejects.toThrow("Dirigeant : à remplir");   // loi 22/068, art. 34, al. 4 (confrontation du 21/11/2026, E1)
    const morale = (await api.tiers.creerEntreprise({ ...base, nom: "Témoin SA", formeJuridique: "Société anonyme" }, dir, [])).id;
    await expect(api.tiers.creerEntreprise({ ...base, formeJuridique: "SARLU" }, null, [])).rejects.toThrow("Forme juridique : valeur inconnue");
    await expect(api.tiers.creerEntreprise({ ...base, secteurActivite: "Pêche industrielle" }, null, [])).rejects.toThrow("Secteur d'activité : valeur inconnue");
    await expect(api.tiers.creerEntreprise({ ...base, email: "contact" }, null, [])).rejects.toThrow("Email invalide");
    await expect(api.tiers.creerEntreprise({ ...base, beneficiairesEffectifs: [morale] }, null, [])).rejects.toThrow("Bénéficiaire effectif");
    await expect(api.tiers.creerEntreprise({ ...base, liees: [1], beneficiairesEffectifs: [1] }, null, [])).rejects.toThrow("Bénéficiaire effectif");
    // un prospect n'a pas de pièce relevée : il ne peut être bénéficiaire effectif (Instr. BCC 15, art. 18, al. 2). Comme le serveur.
    const prospect = (await api.tiers.creerProspect({ nom: "Tshibangu", prenom: "Anne", naissance: "1995-03-01", lieuNaissance: "Kinshasa", sexe: "F", profession: "Commerçant",
      pays: "République démocratique du Congo", ville: "Kinshasa", quartier: "Kinsaku", rue: "", email: "", bp: "", telephoneFixe: "", telephone: "+243 810 000 111" })).id;
    await expect(api.tiers.creerEntreprise({ ...base, beneficiairesEffectifs: [prospect], controleEffectifs: [{ nature: "Dirigeant principal", part: "" }] }, dir, []))
      .rejects.toThrow("sans pièce relevée (prospect)");
    // nature du contrôle (loi 22/068, art. 34 bis) ; participation de contrôle au-delà de 25 % (art. 39, al. 2)
    await expect(api.tiers.creerEntreprise({ ...base, beneficiairesEffectifs: [1] }, dir, [])).rejects.toThrow("nature du contrôle");
    await expect(api.tiers.creerEntreprise({ ...base, beneficiairesEffectifs: [1], controleEffectifs: [{ nature: "Participation de contrôle", part: "20" }] }, dir, [])).rejects.toThrow("25 %");
    const t = await api.tiers.creerEntreprise({ ...base, beneficiairesEffectifs: [1], controleEffectifs: [{ nature: "Participation de contrôle", part: "40,5" }] }, dir, []);
    expect(t).toMatchObject({ formeJuridique: "Société à responsabilité limitée", secteurActivite: "Tertiaire", email: "contact@exemple.cd", beneficiairesEffectifs: [1], liees: [],
      controleEffectifs: [{ nature: "Participation de contrôle", part: "40,50" }] });
    // Loi 22/068, art. 53 : « le client ou un bénéficiaire effectif du client » ; une personne exposée parmi les bénéficiaires effectifs
    // d'une entreprise exige l'autorisation de la conformité avant le visa (confrontation du 21/11/2026, E3)
    await journeeOuverte(); await connecter("jpmukendi");
    await expect(viserClient(t.id)).rejects.toThrow("copie des statuts");   // loi 22/068, art. 34 (E1)
    await api.tiers.changerSpecimen(t.id, { copiePiece: PNG, justificatifAdresse: PNG });
    _etat().tiers.find((x) => x.id === 1)!.personneExposee = true;
    await expect(viserClient(t.id)).rejects.toThrow("bénéficiaires effectifs");
    await connecter("rngoy");
    expect((await api.conformite.ppe()).some((x) => x.tiersId === t.id && x.exposee)).toBe(true);
    await connecter("jpmukendi");
    _etat().tiers.find((x) => x.id === 1)!.personneExposee = false;
    _etat().tiers.find((x) => x.id === t.id)!.dirigeant!.personneExposee = true;   // E3 : le dirigeant exposé (art. 34 bis, 3° et art. 53)
    await expect(viserClient(t.id)).rejects.toThrow("conformité");
    _etat().tiers.find((x) => x.id === t.id)!.dirigeant!.personneExposee = false;
    expect((await viserClient(t.id)).statut).not.toBe("a_viser");
  });

  it("enrôlement d'un groupe (S39) : type de groupe de la p. 47, nombres d'hommes et de femmes, membres", async () => {
    await connecter("bkasongo");
    const mb = { ...REP, nom: "Mbuyi", postnom: "", prenom: "Anne", pieceType: "Carte d'électeur", pieceNumero: "1-0412-7777", signature: "data:image/png;base64,iVBORw0KGgo=" };
    const base = { ...enrolementVide("2026-11-05"), ...IDENTITE, ...ACTIVITE, typeClient: "", formeJuridique: ASBL, registre: "F.92/0412/2020", produitCode: "EAV-CDF",
      nom: "Mamans de Kinsaku", adresse: "Matete", nbFemmes: 12 };
    const dir = { ...REP, nom: "Kalala", postnom: "", prenom: "Didier", pieceType: "Passeport", pieceNumero: "DG1" };
    // la forme juridique, toujours remplie, dit si le groupe a la personnalité juridique (Instr. BCC 15, art. 17 et 21)
    await expect(api.tiers.creerGroupe({ ...base, formeJuridique: "" }, [mb], {}, dir)).rejects.toThrow("forme juridique");
    await expect(api.tiers.creerGroupe({ ...base, typeClient: "Association", formeJuridique: "" }, [mb], {}, dir)).rejects.toThrow("forme juridique");
    await expect(api.tiers.creerGroupe({ ...base, nbFemmes: -1 }, [mb], {}, dir)).rejects.toThrow("Nombre");
    await expect(api.tiers.creerGroupe({ ...base, formeJuridique: "Société anonyme" }, [mb], {}, dir)).rejects.toThrow("Forme juridique du groupe");   // S39-5 : forme de société refusée
    expect((await api.referentiel.contexte()).listesFiche.formeJuridiqueGroupe?.[2]).toBe("Organisation non gouvernementale (ONG)");   // comme le serveur
    await expect(api.tiers.creerGroupe(base, [{ ...mb, pieceType: "Badge" }], {}, dir)).rejects.toThrow("Membre 1 : Type de pièce non admis");
    // groupe doté de la personnalité juridique : acte, activité, dirigeant, provenance des fonds, pouvoir des membres
    // (Instr. BCC 15, art. 11, 16, 17 a et b, 21 ; loi 22/068, art. 34, al. 1, 3 et 4 ; art. 34 bis, 3°). Comme le serveur.
    await expect(api.tiers.creerGroupe({ ...base, registre: "" }, [mb], {}, dir)).rejects.toThrow("n° du registre ou de l'acte");
    await expect(api.tiers.creerGroupe({ ...base, secteurActivite: "", typeActivite: "" }, [mb], {}, dir)).rejects.toThrow("À remplir : activité");
    await expect(api.tiers.creerGroupe(base, [mb])).rejects.toThrow("Dirigeant : à remplir");
    await expect(api.tiers.creerGroupe(base, [mb], {}, { ...dir, copiePouvoir: undefined })).rejects.toThrow("Dirigeant : copie du pouvoir");
    await expect(api.tiers.creerGroupe({ ...base, origineFonds: "" }, [mb], {}, dir)).rejects.toThrow("origine des fonds");
    await expect(api.tiers.creerGroupe(base, [{ ...mb, qualite: "" }], {}, dir)).rejects.toThrow("Membre 1 : à remplir : qualité ou pouvoir");
    await expect(api.tiers.creerGroupe(base, [{ ...mb, copiePouvoir: undefined }], {}, dir)).rejects.toThrow("Membre 1 : copie du pouvoir");
    const t = await api.tiers.creerGroupe(base, [mb], {}, dir);
    expect(t).toMatchObject({ type: "groupe", typeClient: "Association", nom: "Mamans de Kinsaku", nbFemmes: 12, statut: "a_viser", membres: [{ nom: "Mbuyi", specimen: true }],
      dirigeant: { nom: "Kalala", copiePouvoir: true } });
    // copie des statuts et de l'acte avant le visa, comme une personne morale (loi 22/068, art. 34, al. 1 ; Instr. BCC 15, art. 17 a et 29)
    await journeeOuverte(); await connecter("jpmukendi");
    await expect(viserClient(t.id)).rejects.toThrow("copie des statuts");
    await api.tiers.changerSpecimen(t.id, { copiePiece: PNG, justificatifAdresse: PNG });
    _etat().tiers.find((x) => x.id === t.id)!.dirigeant!.personneExposee = true;   // dirigeant exposé : la conformité d'abord (art. 34 bis, 3° et 53 ; Instr. BCC 15, art. 64)
    await expect(viserClient(t.id)).rejects.toThrow("conformité");
    _etat().tiers.find((x) => x.id === t.id)!.dirigeant!.personneExposee = false;
    expect((await viserClient(t.id)).statut).not.toBe("a_viser");
    // groupement sans personnalité juridique : rien de cela n'est exigé
    await connecter("bkasongo");
    const g = await api.tiers.creerGroupe({ ...enrolementVide("2026-11-05"), ...IDENTITE, origineFonds: "", typeClient: "", formeJuridique: "Groupement sans personnalité juridique",
      produitCode: "EAV-CDF", nom: "Grp Kinsaku", adresse: "Matete", nbFemmes: 3 }, [{ ...mb, qualite: "", copiePouvoir: undefined }]);
    expect(g).toMatchObject({ typeClient: "Groupement solidaire", dirigeant: null });
    await connecter("jpmukendi");
    expect((await viserClient(g.id)).statut).not.toBe("a_viser");
  });

  it("fiche du groupe (S39) : type de groupe de S14f, forme juridique et listes de S14, catégorie de groupe de S14j", async () => {
    await connecter("bkasongo");
    const base = { ...enrolementVide("2026-11-05"), ...IDENTITE, ...ACTIVITE, typeClient: "ONG", formeJuridique: "Organisation non gouvernementale (ONG)", registre: "F.92/0412/2021",
      produitCode: "EAV-CDF", nom: "ONG Kinsaku", adresse: "Matete", email: "ong@exemple.cd" };
    const dir = { ...REP, nom: "Kalala", postnom: "", prenom: "Didier", pieceType: "Passeport", pieceNumero: "DG1" };
    expect((await api.referentiel.contexte()).typesGroupe).toEqual(["Groupement solidaire", "Association", "ONG"]);
    await expect(api.tiers.creerGroupe({ ...base, formeJuridique: "ASBL de fait" }, [], {}, dir)).rejects.toThrow("Forme juridique : valeur inconnue");
    await expect(api.tiers.creerGroupe({ ...base, email: "ong" }, [], {}, dir)).rejects.toThrow("Email invalide");
    const t = await api.tiers.creerGroupe(base, [], {}, dir);
    expect(t).toMatchObject({ typeClient: "ONG", secteurActivite: "Tertiaire", email: "ong@exemple.cd" });
  });

  it("visa du client (S40) : date de visa, intitulé, premier dépôt, une seule fois", async () => {
    await connecter("bkasongo");
    await journeeOuverte(); await connecter("bkasongo");
    const t = await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Tshala", pieceType: "Passeport", pieceNumero: "OP2", premierDepot: 200000 });
    await expect(viserClient(t.id)).rejects.toThrow("Droit manquant");
    await connecter("jpmukendi");
    await expect(viserClient(t.id, { dateVisa: "2026-11-01" })).rejects.toThrow("précède");
    await expect(viserClient(t.id, { dateVisa: "2026-11-06" })).rejects.toThrow("dépasser");
    await expect(viserClient(t.id, { intitule: " " })).rejects.toThrow("intitulé");
    expect(await viserClient(t.id, { dateVisa: "2026-11-05", intitule: "TSHALA", premierDepot: 300000 })).toMatchObject({ statut: "actif", dateVisa: "2026-11-05", intitule: "TSHALA", premierDepot: 300000 });
    await expect(viserClient(t.id)).rejects.toThrow("pas en attente");
  });

  it("paramétrage des frais (S16) : Instr. BCC 37, doublons, modification, suppression, frais liés au visa", async () => {
    await connecter("jpmukendi");
    const p = api.parametrage;
    await expect(p.creerFrais({ typeOperation: "DEPOT", libelle: "FRAIS VERSEMENT" })).rejects.toThrow("Instr. BCC 37");
    const f = await p.creerFrais({ typeOperation: "ADHESION", libelle: "Droit d'entrée", fondement: "droit_adhesion" });
    await expect(p.creerFrais({ typeOperation: "ADHESION", libelle: "Droit d'entrée", fondement: "droit_adhesion" })).rejects.toThrow("existe déjà");
    await expect(p.parametrerOperation({ fraisId: f.id, nature: "Montant", valeur: null, compte: "", sousTypes: ["Personne physique"] })).rejects.toThrow("Paramétrage frais Adhésion");
    await expect(p.parametrerAdhesion({ fraisId: f.id, nature: "Montant", valeur: 500000, compte: "70A", typesMembre: ["Physique"] })).rejects.toThrow("Compte");
    // Règle T16 : 70291 (exemple du manuel) n'est pas dans le plan de comptes ; S16-2 : un frais d'adhésion est un Montant
    await expect(p.parametrerAdhesion({ fraisId: f.id, nature: "Montant", valeur: 500000, compte: "70291", typesMembre: ["Physique"] })).rejects.toThrow("plan de comptes");
    await expect(p.parametrerAdhesion({ fraisId: f.id, nature: "Taux", valeur: 500, compte: "72700000", typesMembre: ["Physique"] })).rejects.toThrow("Montant");
    const pid = (await p.parametrerAdhesion({ fraisId: f.id, nature: "Montant", valeur: 500000, compte: "72700000", typesMembre: ["Physique"] }))[0]!;
    await expect(p.parametrerAdhesion({ fraisId: f.id, nature: "Montant", valeur: null, compte: "", typesMembre: ["Physique"] })).rejects.toThrow("Déjà paramétré");
    await expect(p.supprimerFrais(f.id)).rejects.toThrow("paramétré");
    await p.modifierParametrage("adhesion", pid, { nature: "Montant", valeur: 200000, compte: "72700000" });
    expect(await p.fraisLies(1)).toEqual([{ fraisId: 1, libelle: "Part sociale standard", compte: "1030", montant: 400000, part: true },
      { fraisId: f.id, libelle: "Droit d'entrée", compte: "72700000", montant: 200000, part: false }]);
    const lu = await p.lireFrais();
    expect([lu.compteAdhesion, lu.sousTypes.includes("Personne physique"), lu.natures]).toEqual(["72700000", true, ["Montant", "Taux"]]);   // S16-4, S16-8, S16-2
    await p.modifierCategorie(pid, "Personne morale");                                                                         // S16-6
    expect((await p.lireFrais()).adhesion.find((x) => x.id === pid)!.typeMembre).toBe("Personne morale");
    await p.modifierCategorie(pid, "Physique");
    await expect(p.creerFrais({ typeOperation: "PART_SOCIALE", libelle: "Frais de part" })).rejects.toThrow("À remplir : fondement");          // écart E14
    await expect(p.creerFrais({ typeOperation: "PART_SOCIALE", libelle: "Frais de part", fondement: "autorisation_bcc" })).rejects.toThrow("autorisation préalable de la BCC");
    await expect(p.creerFrais({ typeOperation: "PART_SOCIALE", libelle: "Frais de part", fondement: "droit_adhesion" })).rejects.toThrow("droit d'adhésion se perçoit");
    const fp = await p.creerFrais({ typeOperation: "PART_SOCIALE", libelle: "Frais de part", fondement: "autorisation_bcc", autorisationBcc: "BCC/DSIF/2026/031" });   // S16-1
    expect((await p.lireFrais()).frais.find((x) => x.id === fp.id)!.autorisationBcc).toBe("BCC/DSIF/2026/031");
    await expect(p.parametrerOperation({ fraisId: fp.id, nature: "Taux", valeur: 20000, compte: "72700000", sousTypes: ["Personne physique"] })).rejects.toThrow("Taux invalide");
    const [po] = await p.parametrerOperation({ fraisId: fp.id, nature: "Taux", valeur: 150, compte: "72700000", sousTypes: ["Personne physique"] });
    expect((await p.lireFrais()).operations[0]!.nature).toBe("Taux");
    await p.supprimerParametrage("operation", po!); await p.supprimerFrais(fp.id);
    // S41 : montant propre au client
    await expect(p.modifierFraisClient(1, [{ fraisId: f.id, montant: -1 }])).rejects.toThrow("Montant");
    await expect(p.modifierFraisClient(1, [{ fraisId: 999, montant: 0 }])).rejects.toThrow("pas lié");
    expect((await p.modifierFraisClient(1, [{ fraisId: f.id, montant: 100000 }])).find((x) => x.fraisId === f.id)!.montant).toBe(100000);
    expect((await p.fraisLies(2)).find((x) => x.fraisId === f.id)!.montant).toBe(200000);
    await expect(p.modifierFraisClient(1, [{ fraisId: 1, montant: 1 }])).rejects.toThrow("ne se modifie pas pour un client");   // registre S16-11
    await connecter("bkasongo");
    await expect(p.creerFrais({ typeOperation: "ADHESION", libelle: "Frais de livret" })).rejects.toThrow("Droit manquant");
    await connecter("jpmukendi");
    await p.supprimerParametrage("adhesion", pid); await p.supprimerFrais(f.id);
    expect((await p.lireFrais()).frais.map((x) => x.libelle)).toEqual([]);   // la part se règle dans la fiche Société (T134)
  });

  it("mise à jour d'un client (S46) : contrôles de l'enrôlement, client à revalider, bloqué au guichet", async () => {
    await journeeOuverte();
    await connecter("bkasongo");
    const complet = (x: Tiers) => ({ ...x, ...Object.fromEntries(Object.entries(IDENTITE).filter(([k]) => !x[k as keyof Tiers])) });
    const t0 = (await api.tiers.lire(1))!, t = complet(t0);
    if ((Object.keys(IDENTITE) as (keyof Tiers)[]).some((k) => !t0[k])) await expect(api.tiers.modifier(1, t0)).rejects.toThrow("art. 12 et 13");   // registre S46-3
    await expect(api.tiers.modifier(1, { ...t, lieuNaissance: "" })).rejects.toThrow("art. 12 et 13");
    await expect(api.tiers.modifier(1, { ...t, nom: "" })).rejects.toThrow("nom");
    await expect(api.tiers.modifier(1, { ...t, pieceType: "Badge" })).rejects.toThrow("art. 14");
    await expect(api.tiers.modifier(1, { ...t, liees: [1] })).rejects.toThrow("propre personne liée");
    const m = await api.tiers.modifier(1, { ...t, telephone: "+243 990 000 001", liees: [2] });
    expect(m).toMatchObject({ statut: "modifie_a_revalider", telephone: "+243 990 000 001", liees: [2] });
    await connecter("engalula");
    const depot = () => api.guichet.depot({ cle: cle(), compteId: 2, montant: 1000000, coupures: { 10000: 1 } });
    await expect(depot()).rejects.toThrow("à valider");
    // S42 : validation par le chef, autre que celui qui a modifié
    await connecter("jpmukendi");
    expect((await api.tiers.aRevalider()).map((x) => x.id)).toEqual([1]);
    await expect(api.tiers.modifier(2, { ...complet((await api.tiers.lire(2))!), telephone: "1" })).rejects.toThrow("Droit manquant");   // celui qui valide ne modifie pas (registre T271)
    expect((await api.tiers.activer(1)).statut).toBe("actif");
    await expect(api.tiers.activer(1)).rejects.toThrow("n'attend pas");
    await connecter("bkasongo"); await expect(api.tiers.activer(2)).rejects.toThrow("Droit manquant");
    await connecter("engalula"); expect((await depot()).statut).toBe("validee");
    // S43 : informations initiales et actuelles
    const h = await api.tiers.modifications(1);
    expect([h[0]!.avant.telephone, h[0]!.apres.telephone, h[0]!.validePar !== null]).toEqual(["", "+243 990 000 001", true]);
    expect(await api.tiers.images(1)).toEqual({ photo: null, signature: null, copiePiece: null, justificatifAdresse: null, copieHabilitation: null });
  });

  it("groupe solidaire (S44) : code et nom obligatoires, affectation de clients actifs, retrait, suppression", async () => {
    await connecter("bkasongo");
    const g0 = api.groupes;
    const lu = await g0.lire();
    expect(lu.codeSuivant).toMatch(/^0412-\d{6}$/);   // règle S15 en place (registre S44-2)
    await expect(g0.creer({ code: lu.codeSuivant, nom: "" })).rejects.toThrow("nom groupe");
    const g = await g0.creer({ code: lu.codeSuivant, nom: "Grp Kinsaku" });
    expect(g.code).toBe(lu.codeSuivant); expect((await g0.lire()).codeSuivant > g.code).toBe(true);   // le compteur a avancé
    await expect(g0.creer({ code: lu.codeSuivant, nom: "Autre" })).rejects.toThrow("existe déjà");
    expect((await g0.affecter(g.id, [1, 2])).membres.map((m) => m.tiersId)).toEqual([1, 2]);
    await expect(g0.affecter(g.id, [1])).rejects.toThrow("déjà membre");
    const g2 = await g0.creer({ code: "GS-2", nom: "Grp Matete" });
    await expect(g0.affecter(g2.id, [1])).rejects.toThrow("déjà membre du groupe « Grp Kinsaku »");   // registre S44-1
    await g0.supprimer(g2.id);
    await expect(g0.supprimer(g.id)).rejects.toThrow("membres");
    await g0.retirer(g.id, [1, 2]);
    expect((await g0.modifier(g.id, { code: "GS/0412/000009", nom: "Grp Kinsaku 2" })).nom).toBe("Grp Kinsaku 2");
    await g0.supprimer(g.id);
    expect((await g0.lire()).groupes).toEqual([]);
  });

  it("prospect (S45) : champs obligatoires de la p. 55, localisation, profession, modification", async () => {
    await connecter("bkasongo");
    const p = { nom: "Tshibangu", prenom: "Anne", naissance: "1995-03-01", lieuNaissance: "Kinshasa", sexe: "F" as const, profession: "Commerçant",
      pays: "République démocratique du Congo", ville: "Kinshasa", quartier: "Kinsaku", rue: "", email: "", bp: "", telephoneFixe: "", telephone: "+243 810 000 111" };
    await expect(api.tiers.creerProspect({ ...p, prenom: "" })).rejects.toThrow("prénoms");
    await expect(api.tiers.creerProspect({ ...p, quartier: "Gombe" })).rejects.toThrow("quartier inconnu");
    await expect(api.tiers.creerProspect({ ...p, email: "pas-un-email" })).rejects.toThrow("Email");
    // profession : champ libre (registre T42)
    const t = await api.tiers.creerProspect(p);
    expect(t).toMatchObject({ statut: "prospect", quartier: "Kinsaku", profession: "Commerçant" });
    await connecter("jpmukendi");                                     // un quartier ajouté dans Localisation (S20) est proposé aussitôt
    const lemba = (await api.localisation.lire("commune")).lignes.find((x) => x.nom === "Lemba")!;
    await api.localisation.enregistrer("quartier", { parentId: lemba.id, nom: "Quartier d'essai" });
    await connecter("bkasongo");
    expect((await api.tiers.modifierProspect(t.id, { ...p, quartier: "Quartier d'essai" })).quartier).toBe("Quartier d'essai");
    expect((await api.tiers.prospects()).map((x) => x.id)).toEqual([t.id]);
    await expect(api.tiers.modifierProspect(1, p)).rejects.toThrow("introuvable");
    // « Choisir prospect » à l'enrôlement (S37, p. 49) : le prospect devient le client, même numéro
    const fiche = { ...enrolementVide("2026-11-07"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Tshibangu", prenom: "Anne", sexe: "F" as const, pieceType: "Passeport", pieceNumero: "OP7" };
    await expect(api.tiers.creer(fiche, {}, 1)).rejects.toThrow("Prospect introuvable");
    const c = await api.tiers.creer(fiche, {}, t.id);
    expect([c.id, c.numero, c.statut, c.quartier, c.profession]).toEqual([t.id, t.numero, "a_viser", "Quartier d'essai", "Commerçant"]);
    expect(await api.tiers.prospects()).toEqual([]);
  });

  it("types de procuration (S47) : libellé obligatoire, sans doublon, suppression", async () => {
    await connecter("bkasongo");
    await expect(api.procurations.creer({ libelle: " " })).rejects.toThrow("libellé");
    const t = await api.procurations.creer({ libelle: "Procuration générale" });
    await expect(api.procurations.creer({ libelle: "procuration générale" })).rejects.toThrow("existe déjà");
    await api.procurations.supprimer(t.id);
    expect((await api.procurations.lire()).map((x) => x.libelle)).toEqual(["Mandat général (actes d'administration)", "Mandat spécial"]);   // valeurs de départ (registre T132)
    // Registre T02 (manuel p. 12) : suppression logique ; la ligne reste, datée et signée ; le libellé se reprend sous un autre numéro
    const s = _etat().supprimes.find((x) => x.table === "type_procuration");
    expect(s && s.par !== null && (s.ligne as { id: number }).id === t.id).toBe(true);
    const t2 = await api.procurations.creer({ libelle: "Procuration générale" });
    expect(t2.id).not.toBe(t.id);
  });

  it("procuration (E2) : mandataire identifié, copies, fin du mandat ; au retrait, la procuration en cours (loi 22/068, art. 31, 33 et 44 ; Code civil, art. 544)", async () => {
    await journeeOuverte(); await connecter("bkasongo");
    const tp = await api.procurations.creer({ libelle: "Retraits" });
    const fiche = { ...REP, mandantId: 1, typeId: tp.id, nom: "Kasongo", postnom: "", prenom: "Albert", pieceType: "Passeport", pieceNumero: "OB77", dateDebut: "2026-11-01",
      copieActe: PNG, copiePiece: PNG };
    await expect(api.procurations.enregistrer({ ...fiche, copieActe: undefined })).rejects.toThrow("copie de la procuration");
    await expect(api.procurations.enregistrer({ ...fiche, naissance: "" })).rejects.toThrow("Mandataire : à remplir");
    const pr = await api.procurations.enregistrer(fiche);
    expect([pr.enCours, pr.type]).toEqual([true, "Retraits"]);
    await connecter("engalula");
    await expect(api.guichet.retrait({ cle: cle(), compteId: 1, montant: 45000, coupures: { 100: 4, 50: 1 }, mandataire: "Kasongo Albert" })).rejects.toThrow("procuration");
    const o = await api.guichet.retrait({ cle: cle(), compteId: 1, montant: 45000, coupures: { 100: 4, 50: 1 }, procurationId: pr.id });
    expect([o.remisPar, o.procurationId]).toEqual(["Kasongo Albert (mandataire)", pr.id]);
    await connecter("bkasongo");
    await expect(api.procurations.mettreFin(pr.id, { motif: "Lassitude", date: "2026-11-05" })).rejects.toThrow("Motif");
    expect((await api.procurations.mettreFin(pr.id, { motif: "Révocation par le mandant", date: "2026-11-05" })).enCours).toBe(false);
    await connecter("engalula");
    await expect(api.guichet.retrait({ cle: cle(), compteId: 1, montant: 45000, coupures: { 100: 4, 50: 1 }, procurationId: pr.id })).rejects.toThrow("terminée");
    // Instr. BCC 52, art. 10 et 15 : le nouveau mandataire, à son jour d'enregistrement, et la fin du mandat, à déclarer à la CIP/SRCC sous deux jours ouvrables
    await connecter("jpmukendi");
    const l = (await api.conformite.cip("2026-11-01", "2026-11-30")).filter((e) => e.objetId === pr.id && ["nouveau_mandataire", "fin_mandat"].includes(e.type));
    expect(l.map((e) => [e.type, e.typeLibelle, e.membre, e.date, e.echeance, e.mandataire])).toEqual([
      ["fin_mandat", "Fin de mandat", "0412-000318", "2026-11-05", "2026-11-09", `Kasongo Albert, 02/05/1980, Kinshasa, ${pr.adresse}`],
      ["nouveau_mandataire", "Nouveau mandataire", "0412-000318", "2026-11-05", "2026-11-09", `Kasongo Albert, 02/05/1980, Kinshasa, ${pr.adresse}`]]);
    await api.conformite.declarerCip({ evenements: [{ type: "fin_mandat", objetId: pr.id }], date: "2026-11-05", reference: "SRCC-M1" });
  });

  /** Apurement avant la résiliation (registre S48-1) : retrait du solde de chaque compte au guichet (S74), par la caissière */
  async function viderComptes(id: number) {
    await connecter("jpmukendi");
    const comptes = (await api.tiers.comptes(id)).filter((c) => c.solde);
    await connecter("engalula");
    for (const c of comptes) {
      let reste = c.solde / 100; const coupures: Comptage = {};
      for (const v of c.devise === "USD" ? [100, 50, 20, 10, 5, 1] : [20000, 10000, 5000, 1000, 500, 200, 100, 50]) if (reste >= v) { coupures[v] = Math.floor(reste / v); reste %= v; }
      expect((await api.guichet.retrait({ cle: cle(), compteId: c.id, montant: c.solde, coupures })).statut).toBe("validee");
    }
    await connecter("jpmukendi");
  }

  it("résiliation (S48) : chef d'agence, motif de la liste, client bloqué au guichet", async () => {
    await journeeOuverte();
    await connecter("bkasongo");
    await expect(api.tiers.resilier(3, { motif: "Autres" })).rejects.toThrow("Droit manquant");
    await connecter("jpmukendi");
    await expect(api.tiers.resilier(3, { motif: "" })).rejects.toThrow("motif");
    await expect(api.tiers.resilier(3, { motif: "Fâché" })).rejects.toThrow("Motif inconnu");
    await expect(api.tiers.resilier(3, { motif: "Exclusion par le Conseil d'administration" })).rejects.toThrow("Exclusion");   // plan 3.13
    await expect(api.tiers.resilier(3, { motif: "Décès" })).rejects.toThrow("Décès");
    await expect(api.tiers.resilier(3, { motif: "Décision du client" })).rejects.toThrow("compte à solder");   // registre S48-1 ; loi 002/2002, art. 27
    await viderComptes(3);
    expect(await api.tiers.resilier(3, { motif: "Décision du client" })).toMatchObject({ statut: "resilie", motifDepart: "Décision du client", resilieLe: "2026-11-05" });
    await expect(api.tiers.resilier(3, { motif: "Autres" })).rejects.toThrow("déjà résilié");
    await connecter("engalula");
    await expect(api.guichet.depot({ cle: cle(), compteId: 5, montant: 1000000, coupures: { 10000: 1 } })).rejects.toThrow("résilié");
  });

  it("décès, cessation d'activité ou liquidation (Instr. BCC 52, art. 15) : déclarés sur l'acte, datés du jour de la saisie, à la CIP/SRCC", async () => {
    await journeeOuverte(); await connecter("bkasongo");
    const tp = await api.procurations.creer({ libelle: "Générale" });
    const fiche = { ...REP, mandantId: 1, typeId: tp.id, nom: "Kasongo", postnom: "", prenom: "Albert", pieceType: "Passeport", pieceNumero: "OB78", dateDebut: "2026-11-01",
      copieActe: PNG, copiePiece: PNG };
    const pr = await api.procurations.enregistrer(fiche);
    await connecter("jpmukendi");
    await api.tiers.declarerDeces(1, { date: "2026-11-04", reference: "Acte n° 112/2026, Matete" });
    await connecter("bkasongo");
    const ad = await api.procurations.enregistrer({ ...fiche, ayantDroit: true, nom: "Kalala", prenom: "Pierre", pieceNumero: "OB79" });
    await connecter("jpmukendi");
    const l = (await api.conformite.cip("2026-11-01", "2026-11-30")).filter((e) => e.tiersId === 1 && ["deces_client", "nouveau_mandataire", "fin_mandat"].includes(e.type));
    expect(l.map((e) => [e.type, e.objetId, e.date, e.echeance]).sort()).toEqual([["deces_client", 1, "2026-11-05", "2026-11-09"], ["fin_mandat", pr.id, "2026-11-04", "2026-11-06"],
      ["nouveau_mandataire", pr.id, "2026-11-05", "2026-11-09"]]);
    await expect(api.conformite.declarerCip({ evenements: [{ type: "nouveau_mandataire", objetId: ad.id }], date: "2026-11-05", reference: "SRCC-D0" })).rejects.toThrow("Événement inconnu");
    await api.conformite.declarerCip({ evenements: [{ type: "deces_client", objetId: 1 }], date: "2026-11-05", reference: "SRCC-D1" });
    // Cessation d'activité ou liquidation d'une personne morale, avant la résiliation pour ce motif (S48)
    await connecter("bkasongo");
    const base = { ...enrolementVide("2026-11-05"), ...IDENTITE, ...ACTIVITE, typeClient: "Entreprises privées", zone: "Matete", produitCode: "EAV-CDF", nom: "Boulangerie Kinsaku SARL",
      formeJuridique: "Société à responsabilité limitée", registre: "CD/KNG/RCCM/24-B-00001", adresse: "Matete, avenue Kinsaku" };
    const e = await api.tiers.creerEntreprise(base, { ...REP, nom: "Ilunga", postnom: "", prenom: "Paul", pieceType: "Passeport", pieceNumero: "OP9" }, []);
    await api.tiers.changerSpecimen(e.id, { copiePiece: PNG, justificatifAdresse: PNG });
    await expect(api.tiers.declarerCessation(e.id, { date: "2026-11-04", reference: "J 45" })).rejects.toThrow("Droit manquant");
    await connecter("jpmukendi"); await viserClient(e.id);
    const motif = "Cessation d'activité ou liquidation", msg = "Cessation d'activité ou liquidation : une personne morale dont la cessation est déclarée (date et référence de l'acte).";
    expect((await api.referentiel.contexte()).motifsDepart).toContain(motif);
    await expect(api.tiers.resilier(e.id, { motif })).rejects.toThrow(msg);
    await expect(api.tiers.resilier(2, { motif })).rejects.toThrow(msg);
    await expect(api.tiers.declarerCessation(2, { date: "2026-11-04", reference: "J 45" })).rejects.toThrow("Personne morale introuvable.");
    await expect(api.tiers.declarerCessation(e.id, { date: "2026-11-04", reference: "" })).rejects.toThrow("À remplir : date de la cessation (pas dans le futur) et référence de l'acte.");
    await expect(api.tiers.declarerCessation(e.id, { date: "2099-01-01", reference: "J 45" })).rejects.toThrow("pas dans le futur");
    expect(await api.tiers.declarerCessation(e.id, { date: "2026-11-04", reference: "Jugement de liquidation n° 45/2026" }))
      .toMatchObject({ cessationLe: "2026-11-04", cessationReference: "Jugement de liquidation n° 45/2026" });
    await expect(api.tiers.declarerCessation(e.id, { date: "2026-11-04", reference: "J 45" })).rejects.toThrow("Cessation déjà déclarée.");
    expect(await api.tiers.resilier(e.id, { motif })).toMatchObject({ statut: "resilie", motifDepart: motif, cessationLe: "2026-11-04" });
    const c = (await api.conformite.cip("2026-11-01", "2026-11-30")).filter((x) => x.tiersId === e.id && x.type === "cessation_personne_morale");
    expect(c.map((x) => [x.typeLibelle, x.categorie, x.date, x.echeance])).toEqual([["Cessation d'activité ou liquidation", "Personne morale", "2026-11-05", "2026-11-09"]]);
    // Art. 14 : identité d'une personne morale (forme juridique, RCCM, identification nationale, siège social), comme le serveur
    _etat().tiers.find((x) => x.id === e.id)!.idNat = "01-83-N12345A";
    const m = (await api.conformite.cip("2026-11-01", "2026-11-30")).find((x) => x.tiersId === e.id && x.type === "cessation_personne_morale")!;
    expect([m.formeJuridique, m.rccm, m.idNat, m.siege, m.genre, m.adresse, m.typeCompte]).toEqual(
      ["Société à responsabilité limitée", "CD/KNG/RCCM/24-B-00001", "01-83-N12345A", "Matete, avenue Kinsaku", "", "", ""]);
    await api.conformite.declarerCip({ evenements: [{ type: "cessation_personne_morale", objetId: e.id }], date: "2026-11-05", reference: "SRCC-C1" });
  });

  it("photos et signatures (S49) : nouveau dépôt, contrôle de l'image", async () => {
    await connecter("bkasongo");
    const png = "data:image/png;base64,iVBORw0KGgo=";
    await expect(api.tiers.changerSpecimen(3, {})).rejects.toThrow("Aucune");
    await expect(api.tiers.changerSpecimen(3, { signature: "data:text/html;base64,AA==" })).rejects.toThrow("PNG ou JPEG");
    expect(await api.tiers.changerSpecimen(3, { signature: png })).toMatchObject({ specimen: true, photo: false });
    await api.tiers.changerSpecimen(3, { photo: png });
    expect(await api.tiers.images(3)).toEqual({ photo: png, signature: png, copiePiece: null, justificatifAdresse: null, copieHabilitation: null });
    // écart E03 : copie de la pièce et justificatif d'adresse (Instr. BCC 15, art. 12 et 29)
    await expect(api.tiers.changerSpecimen(3, { copiePiece: "data:text/html;base64,AA==" })).rejects.toThrow("PNG ou JPEG");
    await api.tiers.changerSpecimen(3, { copiePiece: png, justificatifAdresse: png });
    expect(await api.tiers.images(3)).toEqual({ photo: png, signature: png, copiePiece: png, justificatifAdresse: png, copieHabilitation: null });
  });

  it("consentement (S50) : date début obligatoire, dates cohérentes ; plus de case Code (T130)", async () => {
    await connecter("bkasongo");
    const c = { code: "CR-1", dateDebut: "2026-11-07", dateFin: "", commentaire: "Signé à la demande de crédit" };
    await expect(api.tiers.creerConsentement(1, { ...c, dateDebut: "" })).rejects.toThrow("date début");
    await expect(api.tiers.creerConsentement(1, { ...c, dateFin: "2026-11-01" })).rejects.toThrow("précède");
    const l = await api.tiers.creerConsentement(1, c);
    expect(l.map((x) => [x.code, x.dateDebut, x.dateFin, x.commentaire])).toEqual([["CR-1", "2026-11-07", "", "Signé à la demande de crédit"]]);
  });

  it("parts sociales (S77) : achat, retrait en gardant une part, apurement du résilié, compte selon le type", async () => {
    await journeeOuverte();
    const g = api.guichet;
    const op = (tiersId: number, sens: "achat" | "retrait", nombre: number, coupures: Comptage) => g.parts({ cle: cle(), tiersId, sens, nombre, coupures });
    await expect(op(1, "achat", 0, {})).rejects.toThrow("art. 21");
    await expect(op(1, "achat", 1, { 1000: 3 })).rejects.toThrow("billetage");
    expect((await op(1, "achat", 1, { 1000: 4 })).statut).toBe("validee");
    expect(await api.tiers.parts(1)).toBe(3);
    await expect(op(2, "retrait", 1, { 1000: 4 })).rejects.toThrow("art. 22");
    await expect(op(1, "retrait", 5, { 1000: 20 })).rejects.toThrow("ne détient que");
    expect((await op(1, "retrait", 2, { 5000: 1, 1000: 3 })).statut).toBe("validee");
    expect(await api.tiers.parts(1)).toBe(1);
    await viderComptes(2); await api.tiers.resilier(2, { motif: "Autres" }); await connecter("engalula");   // les parts restent, remboursées après (art. 22 et 27)
    expect((await op(2, "retrait", 1, { 1000: 4 })).statut).toBe("validee");
    await expect(op(2, "achat", 1, { 1000: 4 })).rejects.toThrow("résilié");
    expect(compteParts({ ...(await api.tiers.lire(1))!, type: "morale" })).toBe("1032");
    expect(compteParts({ ...(await api.tiers.lire(1))!, type: "groupe", typeClient: "Groupement solidaire" })).toBe("1031");
  });

  it("ED Divers (S78, p. 89 et 90) : opération du référentiel selon le sens, montant par devise avec billetage, écriture 570 contre le compte", async () => {
    await connecter("jpmukendi");
    const p = (await api.edDivers.enregistrer({ sens: "PRODUIT", compte: "77900000", statut: "ACTIF", libelle: "Vente de livret d'épargne" })).operations[0]!;
    const c = (await api.edDivers.enregistrer({ sens: "CHARGE", compte: "67100000", statut: "ACTIF", libelle: "Frais de transport" })).operations.find((x) => x.sens === "CHARGE")!;
    await journeeOuverte();
    const ed = (typeOperation: "ENCAISSEMENT" | "DECAISSEMENT", operationId: number, montants: Partial<Record<Devise, number>>, coupures: Partial<Record<Devise, Comptage>>, libelle = "") =>
      api.guichet.edDivers({ cle: cle(), typeOperation, operationId, montants, coupures, libelle });
    await expect(ed("ENCAISSEMENT", c.id, { CDF: 100000 }, { CDF: { 1000: 1 } })).rejects.toThrow("pas proposée en encaissement");
    await expect(ed("ENCAISSEMENT", p.id, {}, {})).rejects.toThrow("Montant");
    await expect(ed("ENCAISSEMENT", p.id, { CDF: 200000 }, { CDF: { 1000: 1 } })).rejects.toThrow("billetage");
    // Loi 22/068, art. 23 : 10 000 USD ou plus ne se règle pas en espèces ; hors clientèle, l'Instr. BCC 15 bis ne déroge pas (confrontation du 21/11/2026, E4)
    await expect(ed("ENCAISSEMENT", p.id, { USD: 1000000 }, { USD: { 100: 100 } })).rejects.toThrow("art. 23");
    const o = await ed("ENCAISSEMENT", p.id, { CDF: 200000 }, { CDF: { 1000: 2 } }, "Livret Kalala");
    expect([o.type, o.tiersId, o.statut]).toEqual(["ed_encaissement", null, "validee"]);
    const r = await api.operations.recu(o.id);
    expect(r.lignes.map((l) => [l.compte, l.sens, l.montant])).toEqual([["57001000", "D", 200000], ["77900000", "C", 200000]]);
    const avant = (await api.caisses.theorique(o.sessionId, "CDF"))[1000] ?? 0;
    expect((await ed("DECAISSEMENT", c.id, { CDF: 100000 }, { CDF: { 1000: 1 } })).type).toBe("ed_decaissement");
    expect((await api.caisses.theorique(o.sessionId, "CDF"))[1000]).toBe(avant - 1);
    await expect(ed("DECAISSEMENT", c.id, { USD: 990000 }, { USD: { 1: 9900 } })).rejects.toThrow("coupures en caisse");
  });

  it("transferts (S81, p. 92 et 93) : caisse vers caisse par 579, caisse vers banque par 591, coupures déplacées", async () => {
    const { s } = await journeeOuverte();
    await connecter("jpmukendi");
    await api.guichets.affecter({ utilisateurId: 2, guichetId: 1, voirSolde: true, voirSoldeVip: false });
    const s1 = await api.caisses.ouvrir(1);
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    const cb = (await api.banques.enregistrerCompte({ banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "",
      compte: "56010003", numeroBancaire: "R-CDF-1", devise: "CDF" })).comptes.find((c) => c.compte === "56010003")!;
    await connecter("engalula");
    const t = api.transferts;
    const n = async (sid: number) => (await api.caisses.theorique(sid, "CDF"))[1000] ?? 0;
    const [a2, a1] = [await n(s.id), await n(s1.id)];
    await expect(t.caisseVersCaisse({ cle: cle(), origineSessionId: s.id, destinationSessionId: s.id, montants: { CDF: 200000 }, coupures: { CDF: { 1000: 2 } } })).rejects.toThrow("une autre caisse");
    await expect(t.caisseVersCaisse({ cle: cle(), origineSessionId: s.id, destinationSessionId: s1.id, montants: { CDF: 200000 }, coupures: { CDF: { 1000: 1 } } })).rejects.toThrow("billetage");
    await expect(t.caisseVersCaisse({ cle: cle(), origineSessionId: s.id, destinationSessionId: s1.id, montants: { CDF: 10000000000 }, coupures: { CDF: { 1000: 100000 } } })).rejects.toThrow("Pas assez de coupures");
    const o = await t.caisseVersCaisse({ cle: cle(), origineSessionId: s.id, destinationSessionId: s1.id, montants: { CDF: 200000 }, coupures: { CDF: { 1000: 2 } } });
    expect(o.type).toBe("transfert_sortie");
    // Plan d'allègement, point 7.5 : l'entrée attend le billetage du caissier qui reçoit (« Fonds à recevoir »)
    expect([await n(s.id), await n(s1.id)]).toEqual([a2 - 2, a1]);
    expect(await t.aRecevoir()).toEqual([]);
    await connecter("jpmukendi");
    const f = await t.aRecevoir();
    expect(f.map((x) => [x.source, x.montant, x.devise])).toEqual([["caisse", 200000, "CDF"]]);
    await expect(t.recevoir({ cle: cle(), source: "caisse", id: f[0]!.id, coupures: { 1000: 1 } })).rejects.toThrow("billetage");
    const rc = await t.recevoir({ cle: cle(), source: "caisse", id: f[0]!.id, coupures: { 1000: 2 } });
    expect([rc.statut, await n(s1.id), (await t.aRecevoir()).length]).toEqual(["validee", a1 + 2, 0]);
    const [r, r2] = [await api.operations.recu(o.id), await api.operations.recu(rc.id)];
    const net = (c: string) => [...r.lignes, ...r2.lignes].filter((x) => x.compte.startsWith(c)).reduce((v, x) => v + (x.sens === "D" ? x.montant : -x.montant), 0);
    expect([net("579"), net("570")]).toEqual([0, 0]);
    await connecter("engalula");
    await expect(t.caisseVersBanque({ cle: cle(), sessionId: s.id, compteBancaireId: cb.id, montant: 100000, cheque: "", coupures: { 1000: 1 } })).rejects.toThrow("bordereau");
    const avant = (await t.contexte()).comptes.find((c) => c.id === cb.id)!.solde;
    const v = await t.caisseVersBanque({ cle: cle(), sessionId: s.id, compteBancaireId: cb.id, montant: 100000, cheque: "0001234", coupures: { 1000: 1 } });
    expect(v.type).toBe("versement_banque");
    expect((await t.contexte()).comptes.find((c) => c.id === cb.id)!.solde).toBe(avant + 100000);
    expect(await n(s.id)).toBe(a2 - 3);
    expect(await soldeCdfGrandLivre()).toBe(0);
  });

  it("fonds entre agences (PCCI, compte 45 ; registre T233) : envoi par 451, reprise, puis 450 avec le siège", async () => {
    const { s } = await journeeOuverte();
    await connecter("jpmukendi");
    const soc = await api.societe.enregistrerAgence({ code: "0413", nom: "Limete", autorisationReference: "BCC/D.143/2", autorisationLe: "2026-10-01", fuseau: "Africa/Kinshasa", ...ADRESSE_KIN });
    const [ici, la] = [soc.agences.find((a) => a.code === "0412")!, soc.agences.find((a) => a.code === "0413")!];
    expect(soc.agences.map((a) => a.siege)).toEqual([false, false]);
    await connecter("engalula");
    const t = api.transferts;
    expect((await t.contexte()).agences).toEqual([{ id: la.id, code: "0413", nom: "Limete", siege: false }]);      // jamais la sienne
    const n = async () => (await api.caisses.theorique(s.id, "CDF"))[1000] ?? 0;
    const a = await n();
    const va = (x: object) => t.caisseVersAgence({ cle: cle(), origineSessionId: s.id, agenceId: la.id, montants: { CDF: 200000 }, coupures: { CDF: { 1000: 2 } }, ...x });
    await expect(va({ agenceId: null })).rejects.toThrow("Agence destinataire");
    await expect(va({ agenceId: ici.id })).rejects.toThrow("une autre agence que la vôtre");
    await expect(va({ montants: {}, coupures: {} })).rejects.toThrow("À remplir : Montant");
    await expect(va({ coupures: { CDF: { 1000: 1 } } })).rejects.toThrow("billetage");
    await expect(va({ montants: { CDF: 10000000000 }, coupures: { CDF: { 1000: 100000 } } })).rejects.toThrow("Pas assez de coupures");
    const k = cle();
    const o = await va({ cle: k });
    expect([o.type, o.statut, await n()]).toEqual(["transfert_sortie", "validee", a - 2]);
    expect((await va({ cle: k })).id).toBe(o.id);                                             // la même clé ne sort pas les billets deux fois
    expect(await n()).toBe(a - 2);
    const lignes = (await api.operations.recu(o.id)).lignes;
    expect(lignes.map((x) => [x.compte.slice(0, 3), x.sens, x.montant])).toEqual([["451", "D", 200000], ["570", "C", 200000]]);
    let e = await t.envois();
    expect(e.map((x) => [x.vers, x.montant, x.devise, x.compte, x.statut, x.etat])).toEqual([["0413 Limete", 200000, "CDF", "451", "envoye", "En route"]]);
    expect((await t.aRecevoir()).filter((x) => x.source === "agence")).toEqual([]);          // pas dans l'agence qui envoie
    // la clôture du mois le signale : le compte 45 se solde par agrégation (PCCI, fiche du compte 45)
    const liaison = async () => { await connecter("plumbala"); const c = (await api.finPeriode.apercuCloture({ exercice: 2026, mois: 11 })).mois!.controles; await connecter("engalula");
      return c.find((x) => x.libelle.startsWith("Comptes de liaison (45)"))!; };
    expect(await liaison()).toMatchObject({ ok: false, bloquant: false, detail: "Fonds en route ou reflet en attente : 45100000" });
    await expect(t.recevoir({ cle: cle(), source: "agence", id: e[0]!.id, coupures: { 1000: 2 } })).rejects.toThrow("pas à recevoir dans votre agence");
    // Une agence qui a des fonds en route ne se supprime pas
    await connecter("jpmukendi");
    await expect(api.societe.supprimerAgence(la.id)).rejects.toThrow("fonds en route");
    await connecter("engalula");
    // Reprise : tant que l'autre agence ne les a pas reçus
    await expect(t.reprendreEnvoi(999, { cle: cle(), coupures: { 1000: 2 } })).rejects.toThrow("Envoi inconnu");
    await expect(t.reprendreEnvoi(e[0]!.id, { cle: cle(), coupures: { 1000: 1 } })).rejects.toThrow("billetage");
    const rp = await t.reprendreEnvoi(e[0]!.id, { cle: cle(), coupures: { 1000: 2 } });
    expect([rp.type, rp.statut, await n()]).toEqual(["transfert_entree", "validee", a]);
    expect((await api.operations.recu(rp.id)).lignes.map((x) => [x.compte.slice(0, 3), x.sens, x.montant])).toEqual([["570", "D", 200000], ["451", "C", 200000]]);
    await expect(t.reprendreEnvoi(e[0]!.id, { cle: cle(), coupures: { 1000: 2 } })).rejects.toThrow("plus en route");
    e = await t.envois();
    expect(e.map((x) => [x.statut, x.etat, x.reprisLe])).toEqual([["annule", "Repris", "2026-11-05"]]);
    expect((await liaison()).ok).toBe(true);
    // Avec le siège : 450 ; la case se coche sur la page Agence et se déplace
    await connecter("jpmukendi");
    const { id: _i, ...corps } = ici;
    expect((await api.societe.enregistrerAgence({ ...corps, siege: true }, ici.id)).agences.map((x) => x.siege)).toEqual([true, false]);
    await connecter("engalula");
    const o2 = await va({ montants: { CDF: 100000, USD: 2000 }, coupures: { CDF: { 1000: 1 }, USD: { 20: 1 } } });
    expect((await api.operations.recu(o2.id)).lignes.map((x) => [x.compte.slice(0, 3), x.sens, x.devise])).toEqual([["450", "D", "CDF"], ["450", "D", "USD"], ["570", "C", "CDF"], ["570", "C", "USD"]]);   // débits d'abord (registre T242)
    expect((await t.envois()).filter((x) => x.statut === "envoye").map((x) => [x.devise, x.montant, x.compte]).sort()).toEqual([["CDF", 100000, "450"], ["USD", 2000, "450"]]);
    await connecter("jpmukendi");
    const { id: _j, ...autre } = la;
    expect((await api.societe.enregistrerAgence({ ...autre, siege: true }, la.id)).agences.map((x) => x.siege)).toEqual([false, true]);
    expect(await soldeCdfGrandLivre()).toBe(0);
  });

  it("journal de caisse (S83, p. 95) : lignes du compte du guichet, débit à l'entrée, crédit à la sortie, N° Client, période", async () => {
    await journeeOuverte();
    const d = await api.guichet.depot({ cle: cle(), compteId: 1, montant: 10000, coupures: { 100: 1 } });
    const c = await api.journalCaisse.contexte();
    expect(c.guichetId).toBe(2);
    const l = await api.journalCaisse.journal(2, "2026-11-05", "2026-11-05");
    const r = await api.operations.recu(d.id);
    expect(l.find((x) => x.piece === r.piece)).toMatchObject({ date: "2026-11-05", client: "0412-000318", debit: 10000, credit: 0, devise: "USD" });
    expect(await api.journalCaisse.journal(2, "2026-11-06", "2026-11-06")).toEqual([]);
    await expect(api.journalCaisse.journal(2, "2026-11-06", "2026-11-05")).rejects.toThrow("avant Au");
  });

  it("opérations de banque (S52) : saisie en attente du visa, contrôles des trois onglets (registre S52-2 à S52-6)", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    const c = { banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "" };
    await api.banques.enregistrerCompte({ ...c, compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    await api.banques.enregistrerCompte({ ...c, compte: "56010002", numeroBancaire: "R-USD-2", devise: "USD" });
    await api.banques.enregistrerCompte({ ...c, compte: "56010003", numeroBancaire: "R-CDF-1", devise: "CDF" });
    await connecter("plumbala");
    const lu = await api.banqueOperations.lire();
    const id = (n: string) => lu.comptes.find((x) => x.numero === n)!.id;
    expect([lu.date, lu.comptes.map((x) => x.solde)]).toEqual(["2026-11-05", [0, 0, 0]]);
    const enc = { type: "encaissement" as const, date: "2026-11-05", compteBancaireId: id("R-USD-1"), compte: "72700000", libelle: "Commission reçue", montant: 50000 };
    await expect(api.banqueOperations.enregistrer({ ...enc, cle: cle(), compte: "7" })).rejects.toThrow("n'est pas un compte du plan");
    await expect(api.banqueOperations.enregistrer({ ...enc, cle: cle(), compte: "56010000" })).rejects.toThrow("onglets de virement");
    await expect(api.banqueOperations.enregistrer({ ...enc, cle: cle(), montant: 0 })).rejects.toThrow("Montant");
    await expect(api.banqueOperations.enregistrer({ ...enc, cle: cle(), date: "2026-11-06" })).rejects.toThrow("dépasser la journée");
    const k = cle(), o = await api.banqueOperations.enregistrer({ ...enc, cle: k });
    expect([o.statut, o.piece, o.devise]).toEqual(["saisie", "", "USD"]);
    expect((await api.banqueOperations.enregistrer({ ...enc, cle: k })).id).toBe(o.id);
    await expect(api.banqueOperations.enregistrer({ cle: cle(), type: "banque_caisse", date: "2026-11-05", compteBancaireId: id("R-CDF-1"), montant: 100000 })).rejects.toThrow("caisse");
    const vir = { type: "banque_banque" as const, date: "2026-11-05", compteBancaireId: id("R-USD-1"), montant: 20000 };
    await expect(api.banqueOperations.enregistrer({ ...vir, cle: cle(), compteBancaireDestId: id("R-USD-1") })).rejects.toThrow("autre compte");
    await expect(api.banqueOperations.enregistrer({ ...vir, cle: cle(), compteBancaireDestId: id("R-CDF-1") })).rejects.toThrow("deux devises");
    expect((await api.banqueOperations.enregistrer({ ...vir, cle: cle(), compteBancaireDestId: id("R-USD-2") })).libelle).toBe("Virement banque vers banque");
    await connecter("bkasongo");
    await expect(api.banqueOperations.enregistrer({ ...enc, cle: cle() })).rejects.toThrow("Droit manquant");
  });

  it("virement et prélèvement (S53) : compte du client et compte bancaire, disponible, même devise (registre S53-1 à S53-4)", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    await api.banques.enregistrerCompte({ banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "",
      compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    await connecter("plumbala");
    const usd = (await api.banqueOperations.lire()).comptes[0]!.id;
    const comptes = await api.tiers.comptes(1);
    const cusd = comptes.find((c) => c.devise === "USD")!, ccdf = comptes.find((c) => c.devise === "CDF")!;
    const base = { date: "2026-11-05", compteBancaireId: usd, compteDepotId: cusd.id, libelle: "Salaire", montant: 30000, ...PARTIES };
    await expect(api.banqueOperations.enregistrer({ ...base, cle: cle(), type: "virement_client" })).rejects.toThrow("Type d'opération inconnu");
    await expect(api.banqueOperations.enregistrerVirement({ ...base, cle: cle(), type: "virement_client", donneurOrdre: { ...PARTIES.donneurOrdre, institution: "" } }))
      .rejects.toThrow("Donneur d'ordre : à remplir : institution");   // A12 : loi 22/068, art. 57
    await expect(api.banqueOperations.enregistrerVirement({ ...base, cle: cle(), type: "virement_client", libelle: "" })).rejects.toThrow("libellé opération");
    await expect(api.banqueOperations.enregistrerVirement({ ...base, cle: cle(), type: "virement_client", compteDepotId: ccdf.id })).rejects.toThrow("même devise");
    await expect(api.banqueOperations.enregistrerVirement({ ...base, cle: cle(), type: "prelevement_client", montant: cusd.disponible + 1 })).rejects.toThrow("disponible insuffisant");
    // plan d'allègement, point 7.3 : pas de prélèvement sans l'ordre du client (Code civil, livre III, art. 185, 2°)
    await expect(api.banqueOperations.enregistrerVirement({ ...base, cle: cle(), type: "prelevement_client", montant: 1 })).rejects.toThrow("Ordre du client");
    expect((await api.banqueOperations.enregistrerVirement({ ...base, cle: cle(), type: "virement_client" })).statut).toBe("saisie");
    const pb = await api.banqueOperations.enregistrerVirement({ ...base, cle: cle(), type: "prelevement_client", montant: cusd.disponible, ordreClient: "Ordre écrit" });
    expect(pb.ordreClient).toBe("Ordre écrit");
    await expect(api.banqueOperations.enregistrerVirement({ ...base, cle: cle(), type: "prelevement_client", montant: 1, ordreClient: "Ordre écrit" })).rejects.toThrow("disponible insuffisant");
  });

  it("visa puis validation des opérations de banque (S57) : quatre yeux, quatre listes (registre S57-1 à S57-3)", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    await api.banques.enregistrerCompte({ banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "",
      compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    // trois personnes distinctes : le comptable saisit, le chef d'agence vise, le chef comptable valide (Instr. BCC 008, art. 66 ; registre T271)
    await connecter("plumbala");
    const usd = (await api.banqueOperations.lire()).comptes[0]!.id;
    const comptes = await api.tiers.comptes(1);
    const cusd = comptes.find((c) => c.devise === "USD")!;
    const enc = await api.banqueOperations.enregistrer({ cle: cle(), type: "encaissement", date: "2026-11-05", compteBancaireId: usd, compte: "72700000", libelle: "Commission", montant: 50000 });
    const vir = await api.banqueOperations.enregistrerVirement({ cle: cle(), type: "virement_client", date: "2026-11-05", compteBancaireId: usd, compteDepotId: cusd.id, libelle: "Salaire", montant: 30000, ...PARTIES });
    await expect(api.banqueOperations.suivre(enc.id, "visa")).rejects.toThrow("Droit manquant");   // celui qui saisit n'a pas le visa
    await connecter("jpmukendi");
    expect((await api.banqueOperations.visas("visa", "enc_dec")).map((x) => x.id)).toEqual([enc.id]);
    const v = (await api.banqueOperations.visas("visa", "virement"))[0]!;
    expect([v.id, v.compteEpargne, v.numeroComptable, v.debit, v.credit]).toEqual([vir.id, cusd.numero, cusd.pcci, 0, 30000]);
    expect(await api.banqueOperations.visas("visa", "banque_banque")).toEqual([]);
    // rien à valider tant que ce n'est pas visé
    await expect(api.banqueOperations.suivre(enc.id, "validation")).rejects.toThrow("Rien à valider");
    expect((await api.banqueOperations.suivre(enc.id, "visa")).statut).toBe("visee");
    await expect(api.banqueOperations.suivre(enc.id, "visa")).rejects.toThrow("Rien à viser");
    // celui qui a visé ne valide pas
    expect((await api.banqueOperations.visas("validation", "enc_dec")).map((x) => x.id)).toEqual([enc.id]);
    await expect(api.banqueOperations.suivre(enc.id, "validation")).rejects.toThrow("autre personne que celle qui a visé");
    await connecter("lkabeya");
    await expect(api.banqueOperations.suivre(enc.id, "validation", { date: "2026-11-04" })).rejects.toThrow("précède");
    await expect(api.banqueOperations.suivre(enc.id, "validation", { date: "2026-11-06" })).rejects.toThrow("dépasser la journée");
    const ok = await api.banqueOperations.suivre(enc.id, "validation");
    expect([ok.statut, ok.piece]).toEqual(["validee", ""]);   // le numéro de pièce vient à la comptabilisation (S111)
    expect(await api.banqueOperations.visas("validation", "enc_dec")).toEqual([]);
    // Plan d'allègement 7.1 : Refuser avec motif, par une autre personne que celle qui a saisi ; le nombre en attente pour le menu
    await connecter("jpmukendi");
    const avant = (await api.attente.nombre()).nombre;
    await expect(api.attente.refuser({ source: "banque", id: vir.id, motif: " " })).rejects.toThrow("motif");
    expect((await api.attente.refuser({ source: "banque", id: vir.id, motif: "Pièce absente" })).statut).toBe("refusee");
    expect((await api.attente.nombre()).nombre).toBe(avant - 1);
    await expect(api.attente.refuser({ source: "banque", id: vir.id, motif: "encore" })).rejects.toThrow("Rien à refuser");
    expect(await api.banqueOperations.visas("visa", "virement")).toEqual([]);
  });

  it("chèques clients (S59) : dépôt, encaissement, retour, historique (registre S59-1 à S59-4)", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    const c = { banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "" };
    await api.banques.enregistrerCompte({ ...c, compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    await api.banques.enregistrerCompte({ ...c, compte: "56010003", numeroBancaire: "R-CDF-1", devise: "CDF" });
    await connecter("plumbala");
    const cbs = (await api.banqueOperations.lire()).comptes, usd = cbs.find((x) => x.devise === "USD")!.id, cdf = cbs.find((x) => x.devise === "CDF")!.id;
    const comptes = await api.tiers.comptes(1), cusd = comptes.find((x) => x.devise === "USD")!;
    const base = { date: "2026-11-05", compteDepotId: cusd.id, compteBancaireId: usd, numeroCheque: "0001234", tireur: "Kabeya Jean", banqueTireur: "Equity", montant: 40000,
      deposant: "Kabeya Jean", pieceType: "", pieceNumero: "", etabliA: "", dateExpiration: "" };
    await connecter("jpmukendi");   // registre S74-5 : produit sans « Dépôt de chèque »
    const pusd = (await api.produitsEpargne.lire()).produits.find((p) => p.code === "EAV-USD")!;
    await api.produitsEpargne.enregistrer({ ...pusd, depotCheque: false }, pusd.id);
    await connecter("plumbala");
    await expect(api.chequesClients.deposer({ ...base, cle: cle() })).rejects.toThrow("Dépôt de chèque = Non");
    await connecter("jpmukendi"); await api.produitsEpargne.enregistrer({ ...pusd, depotCheque: true }, pusd.id); await connecter("plumbala");
    await expect(api.chequesClients.deposer({ ...base, cle: cle(), numeroCheque: "" })).rejects.toThrow("N° chèque");
    await expect(api.chequesClients.deposer({ ...base, cle: cle(), montant: 0 })).rejects.toThrow("Montant");
    await expect(api.chequesClients.deposer({ ...base, cle: cle(), compteBancaireId: cdf })).rejects.toThrow("même devise");
    await expect(api.chequesClients.deposer({ ...base, cle: cle(), deposant: "" })).rejects.toThrow("déposant");
    await expect(api.chequesClients.deposer({ ...base, cle: cle(), date: "2026-11-06" })).rejects.toThrow("dépasser la journée");
    const k = cle(), x = await api.chequesClients.deposer({ ...base, cle: k });
    expect([x.statut, x.statutLibelle]).toEqual(["depose", "Déposé"]);
    expect((await api.chequesClients.deposer({ ...base, cle: k })).id).toBe(x.id);
    await expect(api.chequesClients.deposer({ ...base, cle: cle(), tireur: "KABEYA J." })).rejects.toThrow("déjà enregistré");   // même numéro, même banque
    expect((await api.chequesClients.deposer({ ...base, cle: cle(), banqueTireur: "Rawbank" })).statut).toBe("depose");   // même numéro, autre banque
    const y = await api.chequesClients.deposer({ ...base, cle: cle(), numeroCheque: "0001235" });
    expect((await api.chequesClients.lister(usd, "depose")).map((z) => z.id)).toHaveLength(3);
    await expect(api.chequesClients.traiter(x.id, "encaisser", { dateEncaissement: "2026-11-05" })).rejects.toThrow("Quatre yeux");
    await connecter("jpmukendi");   // le chef d'agence a S59 au départ (registre S59-5)
    await expect(api.chequesClients.traiter(x.id, "encaisser", { dateEncaissement: "2026-11-04" })).rejects.toThrow("précède");
    await expect(api.chequesClients.traiter(x.id, "encaisser", { dateEncaissement: "2026-11-06" })).rejects.toThrow("dépasser la journée");
    await expect(api.chequesClients.traiter(x.id, "encaisser")).rejects.toThrow("date encaissement");
    expect((await api.chequesClients.traiter(x.id, "encaisser", { dateEncaissement: "2026-11-05" })).statut).toBe("encaisse");
    expect((await api.chequesClients.traiter(y.id, "retourner")).statut).toBe("retourne");
    await expect(api.chequesClients.traiter(x.id, "retourner")).rejects.toThrow("pas en attente");
    expect((await api.chequesClients.lister(usd, "depose"))).toHaveLength(1);
    expect((await api.chequesClients.lister(usd)).map((z) => z.statut)).toEqual(["encaisse", "depose", "retourne"]);
    expect(await api.chequesClients.lister(cdf)).toEqual([]);
    await connecter("bkasongo");
    await expect(api.chequesClients.deposer({ ...base, cle: cle(), numeroCheque: "9" })).rejects.toThrow("Droit manquant");
  });

  it("V021-9 : bordereau du chèque et du virement, au journal des impressions comme le reçu (Instr. BCC 40, art. 13 ; registre T361)", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    await api.banques.enregistrerCompte({ banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "",
      compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    await connecter("plumbala");
    const usd = (await api.banqueOperations.lire()).comptes[0]!.id;
    const cusd = (await api.tiers.comptes(1)).find((c) => c.devise === "USD")!;
    const noter = (document: string, objet: number) => api.impressions.noter({ document, objet });
    const x = await api.chequesClients.deposer({ cle: cle(), date: "2026-11-05", compteDepotId: cusd.id, compteBancaireId: usd, numeroCheque: "0007001", tireur: "Kabeya Jean",
      banqueTireur: "Equity", montant: 40000, deposant: "Kabeya Jean", pieceType: "", pieceNumero: "", etabliA: "", dateExpiration: "" });
    expect([x.compte, x.traitePar]).toEqual([cusd.numero, ""]);
    expect([(await noter("bordereau_cheque", x.id)).exemplaire, (await noter("bordereau_cheque", x.id)).exemplaire]).toEqual([1, 2]);
    const v = await api.banqueOperations.enregistrerVirement({ cle: cle(), type: "virement_client", date: "2026-11-05", compteBancaireId: usd, compteDepotId: cusd.id,
      libelle: "Salaire", montant: 30000, ...PARTIES });
    expect((await noter("bordereau_banque", v.id)).exemplaire).toBe(1);
    const k = (await api.operationsCompta.comptesDuClient(1)).find((c) => c.devise === "CDF" && c.famille === "EPARGNE")!;
    const r = (await api.operationsCompta.comptesDuClient(2)).find((c) => c.devise === "CDF")!;
    const w = await api.operationsCompta.enregistrerCompteACompte({ cle: cle(), onglet: "dav", emetteurId: k.id, recepteurId: r.id, montant: 2000, ordreClient: "Ordre de virement du 05/11/2026" });
    expect((await noter("bordereau_virement", w.id)).exemplaire).toBe(1);
    await expect(noter("bordereau_virement", 99999)).rejects.toThrow("Document inconnu");
    await connecter("jpmukendi");
    const e = await api.chequesClients.traiter(x.id, "encaisser", { dateEncaissement: "2026-11-05" });
    expect([e.traitePar.length > 0, e.traitePar !== e.saisiPar]).toEqual([true, true]);
    expect((await noter("bordereau_encaissement", x.id)).exemplaire).toBe(1);      // l'encaissement a son propre original
    await connecter("bkasongo");                                                     // l'agent de crédit n'a ni S59, ni S53, ni SE03, ni S116
    for (const [d, o] of [["bordereau_cheque", x.id], ["bordereau_banque", v.id], ["bordereau_virement", w.id]] as const) await expect(noter(d, o)).rejects.toThrow("Droit manquant");
  });

  it("chéquier de l'institution (S60) : génération, numéros sur 8 chiffres, chèque utilisé une fois dans S52 (registre S60-1 à S60-4)", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    const c = { banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "" };
    await api.banques.enregistrerCompte({ ...c, compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    await api.banques.enregistrerCompte({ ...c, compte: "56010002", numeroBancaire: "R-USD-2", devise: "USD" });
    await connecter("plumbala");
    const cbs = (await api.banqueOperations.lire()).comptes, b1 = cbs[0]!.id, b2 = cbs[1]!.id;
    const base = { compteBancaireId: b1, nbFeuillets: 25, debut: "0001001", barre: true };
    await expect(api.chequiers.generer({ ...base, cle: cle(), nbFeuillets: 30 })).rejects.toThrow("Nb.Feuillet");
    await expect(api.chequiers.generer({ ...base, cle: cle(), debut: "123456789" })).rejects.toThrow("1 à 8 chiffres");
    await expect(api.chequiers.generer({ ...base, cle: cle(), debut: "99" })).rejects.toThrow("dépasse 2 chiffres");
    await expect(api.chequiers.generer({ ...base, cle: cle(), barre: undefined })).rejects.toThrow("Barré");
    const k = cle(), ch = await api.chequiers.generer({ ...base, cle: k });
    expect([ch.debut, ch.fin]).toEqual(["0001001", "0001025"]);
    expect((await api.chequiers.generer({ ...base, cle: k })).id).toBe(ch.id);
    await expect(api.chequiers.generer({ ...base, cle: cle(), debut: "0001020" })).rejects.toThrow("existent déjà");
    // Registre T139 (Instr. BCC 25, zone 4) : le type est marqué sur chaque chèque généré ; ordinaire par défaut
    await expect(api.chequiers.generer({ ...base, cle: cle(), compteBancaireId: b2, type: "vise" })).rejects.toThrow("Type de chèque");
    await api.chequiers.generer({ ...base, cle: cle(), compteBancaireId: b2, type: "certifie" });          // mêmes numéros, autre compte : permis
    const lu = await api.banqueOperations.lire();
    expect(lu.cheques.filter((q) => q.compteBancaireId === b1)).toHaveLength(25);
    expect([...new Set(lu.cheques.filter((q) => q.compteBancaireId === b1).map((q) => q.type))]).toEqual(["ordinaire"]);
    expect([...new Set(lu.cheques.filter((q) => q.compteBancaireId === b2).map((q) => q.type))]).toEqual(["certifie"]);
    const dec = { type: "decaissement" as const, date: "2026-11-05", compteBancaireId: b1, compte: "67100000", libelle: "Frais", montant: 1000 };
    await expect(api.banqueOperations.enregistrer({ ...dec, cle: cle(), cheque: "0009999" })).rejects.toThrow("aucun chéquier");
    expect((await api.banqueOperations.enregistrer({ ...dec, cle: cle(), cheque: "0001001" })).cheque).toBe("0001001");
    await expect(api.banqueOperations.enregistrer({ ...dec, cle: cle(), cheque: "0001001" })).rejects.toThrow("déjà servi");
    expect((await api.banqueOperations.lire()).cheques.filter((q) => q.compteBancaireId === b1)).toHaveLength(24);
    await connecter("bkasongo");
    await expect(api.chequiers.generer({ ...base, cle: cle(), debut: "5000" })).rejects.toThrow("Droit manquant");
  });

  it("emprunts bancaires (S61) : mise en place au compte 533, remboursement plafonné au capital restant (registre S61-1 à S61-7)", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    await api.banques.enregistrerCompte({ banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "",
      compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    await connecter("plumbala");
    const cb = (await api.banqueOperations.lire()).comptes[0]!.id;
    const base = { compteBancaireId: cb, reference: "RAW-2026-01", montant: 1000000, duree: 24, dateEmprunt: "2026-11-05", taux: "12,5", totalInteret: 125000,
      totalCommission: 5000, totalFrais: 0, commentaire: "", compteEmprunt: "53300000", decisionConseil: "CA du 30/10/2026, résolution 3" };
    await expect(api.emprunts.mettreEnPlace({ ...base, cle: cle(), compteEmprunt: "16190000" })).rejects.toThrow("compte 533");
    await expect(api.emprunts.mettreEnPlace({ ...base, cle: cle(), taux: "1e2" })).rejects.toThrow("Taux annuel");
    await expect(api.emprunts.mettreEnPlace({ ...base, cle: cle(), decisionConseil: " " })).rejects.toThrow("Décision du Conseil");
    await expect(api.emprunts.mettreEnPlace({ ...base, cle: cle(), compteEmprunt: "16220000" })).rejects.toThrow("au moins cinq ans");
    await expect(api.emprunts.mettreEnPlace({ ...base, cle: cle(), duree: 0 })).rejects.toThrow("Durée");
    await expect(api.emprunts.mettreEnPlace({ ...base, cle: cle(), dateEmprunt: "2026-11-06" })).rejects.toThrow("dépasser la journée");
    const k = cle(), e = await api.emprunts.mettreEnPlace({ ...base, cle: k });
    expect([e.numero, e.devise, e.taux, e.compteInteret, e.capitalRestant, e.piece]).toEqual([1, "USD", "12,5", "6020", 1000000, ""]);
    expect((await api.emprunts.mettreEnPlace({ ...base, cle: k })).id).toBe(e.id);
    expect((await api.emprunts.mettreEnPlace({ ...base, cle: cle(), duree: 6 })).compteInteret).toBe("6021");
    expect((await api.emprunts.lire(1)).reference).toBe("RAW-2026-01");
    await expect(api.emprunts.lire(9)).rejects.toThrow("introuvable");
    const r = { date: "2026-11-05", amortissement: 400000, interet: 10000, commission: 0 };
    await expect(api.emprunts.rembourser(e.id, { ...r, cle: cle(), amortissement: 0, interet: 0 })).rejects.toThrow("Rien à rembourser");
    await expect(api.emprunts.rembourser(e.id, { ...r, cle: cle(), date: "2026-11-04" })).rejects.toThrow("précède");
    expect((await api.emprunts.rembourser(e.id, { ...r, cle: cle() })).capitalRestant).toBe(600000);
    expect((await api.emprunts.enCours()).map((x) => [x.numero, x.capitalRestant])).toEqual([[1, 600000], [2, 1000000]]);   // 7.16 : liste des emprunts en cours
    await api.emprunts.rembourser(e.id, { ...r, cle: cle(), amortissement: 600000, interet: 0 });
    expect((await api.emprunts.enCours()).map((x) => x.numero)).toEqual([2]);
    await expect(api.emprunts.rembourser(e.id, { ...r, cle: cle(), amortissement: 1 })).rejects.toThrow("capital restant");
    await connecter("bkasongo");
    await expect(api.emprunts.mettreEnPlace({ ...base, cle: cle() })).rejects.toThrow("Droit manquant");
  });

  it("emprunt subordonné : remboursement anticipé sur accord préalable de la BCC (Conformité C1, V031-4 ; Instr. BCC 002, art. 10), comme le serveur", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    await api.banques.enregistrerCompte({ banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "",
      compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    await connecter("plumbala");
    const cb = (await api.banqueOperations.lire()).comptes[0]!.id;
    const base = { compteBancaireId: cb, reference: "SUB-2026-01", montant: 1000000, duree: 72, dateEmprunt: "2026-11-05", taux: "8", totalInteret: 0,
      totalCommission: 0, totalFrais: 0, commentaire: "", compteEmprunt: "16220000", decisionConseil: "CA du 30/10/2026, résolution 4", autorisationBcc: "BCC/DSIF/2026/77" };
    const e = await api.emprunts.mettreEnPlace({ ...base, cle: cle() });
    const r = { date: "2026-11-05", amortissement: 100000, interet: 0, commission: 0 };
    await expect(api.emprunts.rembourser(e.id, { ...r, cle: cle() })).rejects.toThrow("Accord BCC (Instr. BCC 002, art. 10");
    expect((await api.emprunts.rembourser(e.id, { ...r, cle: cle(), amortissement: 0, interet: 20000 })).capitalRestant).toBe(1000000);   // intérêt seul
    expect((await api.emprunts.rembourser(e.id, { ...r, cle: cle(), accordBcc: " BCC/DSIF/2026/90 " })).capitalRestant).toBe(900000);
    expect(_etat().remboursementsEmprunt.find((x) => x.empruntId === e.id && x.amortissement === 100000)!.accordBcc).toBe("BCC/DSIF/2026/90");
    const o = await api.emprunts.mettreEnPlace({ ...base, cle: cle(), compteEmprunt: "53300000", autorisationBcc: "", reference: "RAW-2026-09" });
    expect((await api.emprunts.rembourser(o.id, { ...r, cle: cle() })).capitalRestant).toBe(900000);   // emprunt 533 : comme avant
  });

  it("rapport banque (S62) : journal des opérations de la banque sur la période, hors refusées (registre S62-1 à S62-3)", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    const c = { banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "" };
    await api.banques.enregistrerCompte({ ...c, compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    await api.banques.enregistrerCompte({ ...c, compte: "56010002", numeroBancaire: "R-USD-2", devise: "USD" });
    await connecter("plumbala");
    const lu = await api.banqueOperations.lire(), b = lu.banques[0]!.id, [c1, c2] = lu.comptes.map((x) => x.id) as [number, number];
    await api.banqueOperations.enregistrer({ cle: cle(), type: "encaissement", date: "2026-11-05", compteBancaireId: c1, compte: "72700000", libelle: "Commission", montant: 50000 });
    await api.banqueOperations.enregistrer({ cle: cle(), type: "banque_banque", date: "2026-11-05", compteBancaireId: c1, compteBancaireDestId: c2, montant: 20000 });
    const cx = await api.banqueOperations.rapportContexte();
    expect(cx.agences.length).toBeGreaterThan(0);
    const r = await api.banqueOperations.rapport("2026-01-01", "2026-11-05", b);
    expect(r.map((x) => [x.operation, x.numeroComptable, x.agence])).toEqual([["Encaissement divers", "72700000", "Matete"], ["Virement banque vers banque", "", "Matete"]]);
    expect((await api.banqueOperations.rapport("2026-01-01", "2026-11-05", b, c2)).map((x) => x.operation)).toEqual(["Virement banque vers banque"]);
    expect(await api.banqueOperations.rapport("2026-11-06", "2026-11-30", b)).toEqual([]);
    await expect(api.banqueOperations.rapport("2026-11-06", "2026-11-01", b)).rejects.toThrow("début dépasse");
  });

  it("banques (S58) : compte de liaison et compte de pénalité contrôlés sur le plan, adresse du gestionnaire (registre S58-1, S58-3)", async () => {
    await connecter("jpmukendi");
    await expect(api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "99999", adresse: "" })).rejects.toThrow("n'existe pas au plan de comptes");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    const c = { banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "", compte: "56010001", numeroBancaire: "R-1", devise: "USD" };
    await expect(api.banques.enregistrerCompte({ ...c, comptePenalite: "60888" })).rejects.toThrow("n'existe pas au plan");
    await expect(api.banques.enregistrerCompte({ ...c, comptePenalite: "77910000" })).rejects.toThrow("compte de charges du compte 60");
    await expect(api.banques.enregistrerCompte({ ...c, comptePenalite: "67000000" })).rejects.toThrow("compte de charges du compte 60");
    const r = await api.banques.enregistrerCompte({ ...c, comptePenalite: "60720000", contactAdresse: "Boulevard du 30 Juin, Gombe" });
    expect([r.comptes[0]!.comptePenalite, r.comptes[0]!.contactAdresse]).toEqual(["60720000", "Boulevard du 30 Juin, Gombe"]);
  });

  it("nouveau compte (S63) : un compte de plus pour un membre, Max compte à créer, N° selon la numérotation (registre S63-1 à S63-5)", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    await api.produitsEpargne.enregistrer({ numero: 5, code: "G", famille: "BLOQUE", libelle: "Epargne De Garantie", devise: "CDF", soldeMinimum: 0, nbMaxComptes: 1,
      operer: true, depotCheque: false, caution: false, nantissement: true, calculerInteret: false, soldeNegatif: false, repartitionGroupe: false, actif: true });
    await connecter("bkasongo");
    const t = await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Tshala", prenom: "Marie", naissance: "1990-02-01", pieceType: "Passeport", pieceNumero: "OC1", pieceExpire: "2031-01-01", adresse: "Matete" });
    await connecter("bkasongo");
    await viserClient(t.id).catch(() => undefined);
    const g = (await api.comptesEpargne.produits()).find((x) => x.code === "G")!;
    await expect(api.comptesEpargne.ouvrir({ cle: cle(), tiersId: 1 })).rejects.toThrow("Produit Epargne");
    await expect(api.comptesEpargne.apercu(t.id, g.id)).rejects.toThrow(/visé|adhéré/);
    expect((await api.comptesEpargne.apercu(1, g.id)).numero).toBe("0412-000318-05");
    await expect(api.comptesEpargne.ouvrir({ cle: cle(), tiersId: 1, produitId: g.id, date: "2026-11-06" })).rejects.toThrow("dépasser la journée");
    const k = cle(), c = await api.comptesEpargne.ouvrir({ cle: k, tiersId: 1, produitId: g.id });
    expect([c.numero, c.devise, c.ouvertLe]).toEqual(["0412-000318-05", "CDF", "2026-11-05"]);
    expect((await api.comptesEpargne.ouvrir({ cle: k, tiersId: 1, produitId: g.id })).id).toBe(c.id);
    await expect(api.comptesEpargne.ouvrir({ cle: cle(), tiersId: 1, produitId: g.id })).rejects.toThrow("Max compte à créer");
    const eav = (await api.comptesEpargne.produits()).find((x) => x.code === "EAV-CDF")!;
    await expect(api.comptesEpargne.ouvrir({ cle: cle(), tiersId: 1, produitId: eav.id })).rejects.toThrow("Max compte à créer");
    expect((await api.tiers.comptes(1)).map((x) => x.numero)).toContain("0412-000318-05");
    await connecter("engalula");
    await expect(api.comptesEpargne.ouvrir({ cle: cle(), tiersId: 2, produitId: g.id })).rejects.toThrow("Droit manquant");
  });

  it("relevé de compte et situation du client (S64) : report, mouvements, totaux, solde comptable, soldes par compte (registre S64-1 à S64-6)", async () => {
    await journeeOuverte();
    await connecter("bkasongo");
    const c = (await api.tiers.comptes(1)).find((x) => x.devise === "CDF")!;
    const r = await api.releves.releve(c.id, "2020-01-01", "2026-11-05");
    expect(r.report).toBe(0);
    expect(r.lignes.length).toBeGreaterThan(0);
    expect(r.report + r.totalCredit - r.totalDebit).toBe(r.soldeFin);
    expect(r.soldeFin).toBe(r.soldeComptable);
    expect(r.soldeIndicatif).toBe(r.soldeComptable);   // aucune opération de banque en attente sur ce compte
    expect([r.compte.numero, r.client.numero, r.entete.nom]).toEqual([c.numero, "0412-000318", "COOPEC Tujenge"]);
    const tard = await api.releves.releve(c.id, "2026-11-06", "2026-11-30");
    expect([tard.report, tard.lignes.length, tard.soldeFin]).toEqual([r.soldeFin, 0, r.soldeFin]);
    await expect(api.releves.releve(c.id, "2026-11-06", "2026-11-01")).rejects.toThrow("début dépasse");
    // modèle standard (registre S64-7) : numéro d'édition, solde disponible, effets en instance (chèques déposés pas encore encaissés)
    const e1 = await api.releves.editer(c.id, "2020-01-01", "2026-11-05"), e2 = await api.releves.editer(c.id, "2020-01-01", "2026-11-05");
    expect([e1.numeroReleve, e2.numeroReleve, e1.soldeDisponible, e1.effetsEnInstance]).toEqual([1, 2, r.soldeFin - r.montantBloque, 0]);
    const s = await api.releves.situation(1, "2026-11-05");
    expect(s.comptes.map((x) => x.compte)).toEqual(expect.arrayContaining([c.numero]));
    expect(s.comptes.find((x) => x.compte === c.numero)!.credit).toBe(r.soldeComptable);
    expect((await api.releves.situation(1, "2020-01-01")).comptes.every((x) => x.debit === 0 && x.credit === 0)).toBe(true);
  });

  it("sécurité (registre T24) : règle minimale des mots de passe", async () => {
    await connecter("gmbuyi");
    const U = { nom: "Essai Mot", agenceId: 1, login: "emot", portable: "1" };
    await expect(api.comptesUtilisateurs.enregistrer({ ...U, motDePasse: "court1", confirmation: "court1" })).rejects.toThrow("8 caractères");
    await expect(api.comptesUtilisateurs.enregistrer({ ...U, motDePasse: "sanschiffre", confirmation: "sanschiffre" })).rejects.toThrow("un chiffre");
    await expect(api.comptesUtilisateurs.enregistrer({ ...U, login: "emot12345", motDePasse: "emot12345", confirmation: "emot12345" })).rejects.toThrow("différent du nom");
    expect((await api.comptesUtilisateurs.enregistrer({ ...U, motDePasse: "Kinshasa2026", confirmation: "Kinshasa2026" })).utilisateurs.some((v) => v.login === "emot")).toBe(true);
    // Désactiver l'utilisateur qui quitte l'institution (Instr. BCC 008, art. 16 ; registre S05-4) : motif, pas soi-même ; plus de connexion ; réactiver
    const l = (await api.comptesUtilisateurs.lire()).utilisateurs, x = l.find((v) => v.login === "emot")!, moi = l.find((v) => v.login === "gmbuyi")!;
    await expect(api.comptesUtilisateurs.activer(x.id, { actif: false, motif: " " })).rejects.toThrow("Motif");
    await expect(api.comptesUtilisateurs.activer(moi.id, { actif: false, motif: "Essai" })).rejects.toThrow("soi-même");
    const d = (await api.comptesUtilisateurs.activer(x.id, { actif: false, motif: "Départ de l'institution" })).utilisateurs.find((v) => v.login === "emot")!;
    expect([d.actif, d.derniereActivation.startsWith("Départ de l'institution (")]).toEqual([false, true]);
    await expect(api.comptesUtilisateurs.enregistrer({ ...U, motDePasse: "", confirmation: "" }, x.id)).rejects.toThrow("introuvable");
    await expect(api.comptesUtilisateurs.activer(x.id, { actif: false, motif: "Encore" })).rejects.toThrow("déjà désactivé");
    await expect(connecter("emot")).rejects.toThrow("Identifiant inconnu");
    await connecter("gmbuyi");
    await api.comptesUtilisateurs.activer(x.id, { actif: true, motif: "Retour" });
    await connecter("emot");
    // registre T27 : les lectures d'administration demandent le droit de l'écran
    await connecter("bkasongo");
    await expect(api.comptesUtilisateurs.lire()).rejects.toThrow("Droit manquant");
    await expect(api.connexions.lire()).rejects.toThrow("Droit manquant");
  });

  it("rapports épargne (S72, p. 82 à 84) : virements, comptes de la période, indicateurs, comptes inactifs et dormants", async () => {
    await journeeOuverte();
    await connecter("engalula");
    await expect(api.rapportsEpargne.virements("2026-01-01", "2026-11-05")).rejects.toThrow("Droit");
    await connecter("bkasongo");
    expect(await api.rapportsEpargne.virements("2026-01-01", "2026-11-05")).toEqual([]);   // la reprise des soldes n'est pas un virement
    expect(await api.rapportsEpargne.garanties("2026-01-01", "2026-11-05")).toEqual([]);
    const cs = await api.rapportsEpargne.comptes("2026-01-01", "2026-11-05");
    expect(cs.find((c) => c.compte === "0412-000318-02")!.solde).toBeGreaterThan(0);
    await connecter("jpmukendi");
    _etat().comptes.find((c) => c.numero === "0412-000320-02")!.ouvertLe = "2016-04-01";
    expect((await api.rapportsEpargne.inactivite("2026-11-05", null, false)).map((c) => c.compte)).toEqual(["0412-000320-02"]);
    const tous = await api.rapportsEpargne.inactivite("2026-11-05", 0, true);
    expect(tous.find((c) => c.compte === "0412-000320-02")!.jours).toBe(3870);
    const ind = await api.rapportsEpargne.indicateurs("2026-11-05", false);
    expect([ind.annee, ind.comptesParSexe.reduce((s, x) => s + x.total, 0) >= 5, ind.regroupementParSexe.length > 0, ind.creditsEncours]).toEqual([2026, true, true, []]);
    expect(ind.partsSociales.reduce((s, x) => s + x.parts, 0)).toBeGreaterThan(0);
  });

  it("blocage (S71, p. 81) : un montant ou tout le compte, avec motif ; déblocage avec motif ; le disponible suit", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const usd = _etat().comptes.find((c) => c.numero === "0412-000318-01")!;
    let e = await api.blocages.etat(usd.id);
    const solde = e.solde;
    expect([e.montantBloque, e.compteBloque, e.historique]).toEqual([0, false, []]);
    await expect(api.blocages.bloquer({ compteId: usd.id, bloquerMontant: true, montant: 1000 })).rejects.toThrow("Motif");
    await expect(api.blocages.bloquer({ compteId: usd.id, motif: "x" })).rejects.toThrow("Choisir");
    await expect(api.blocages.bloquer({ compteId: usd.id, bloquerMontant: true, montant: solde + 1, motif: "Saisie" })).rejects.toThrow("épargne libre");
    e = await api.blocages.bloquer({ compteId: usd.id, bloquerMontant: true, montant: 100000, motif: "Litige" });
    expect([e.montantBloque, e.epargneLibre]).toEqual([100000, solde - 100000]);
    expect((await api.tiers.comptes(1)).find((c) => c.id === usd.id)!.disponible).toBe(solde - 100000);
    e = await api.blocages.bloquer({ compteId: usd.id, bloquerCompte: true, motif: "Décision de justice" });
    expect([e.compteBloque, e.montantBloque, e.epargneLibre]).toEqual([true, solde, 0]);
    // Loi 18/019, art. 78, al. 3, 2° : les blocages se déclarent immédiatement à la BCC (CIP) ; en retard dès le lendemain sans déclaration
    const ids = Object.fromEntries(e.historique.map((b) => [b.action, b.id]));
    _etat().blocages.find((b) => b.id === ids["Bloqué Montant"])!.debut = "2026-11-04";
    const cipB = (await api.conformite.cip("2026-11-01", "2026-11-30")).filter((x) => x.type === "saisie_blocage");
    expect([ids["Bloqué Montant"], ids["Bloquer compte"]].map((i) => { const x = cipB.find((y) => y.objetId === i)!; return [x.date, x.echeance, x.enRetard, x.mesure, x.compte]; }))
      .toEqual([["2026-11-04", "2026-11-04", true, "Litige", "0412-000318-01"], ["2026-11-05", "2026-11-05", false, "Décision de justice", "0412-000318-01"]]);
    await connecter("engalula");
    await expect(api.guichet.retrait({ cle: cle(), compteId: usd.id, montant: 100, coupures: { 1: 1 } })).rejects.toThrow("disponible");
    await connecter("jpmukendi");
    const tout = e.historique.find((b) => b.action === "Bloquer compte")!;
    await expect(api.blocages.debloquer(tout.id, {})).rejects.toThrow("Motif");
    e = await api.blocages.debloquer(tout.id, { motif: "Mainlevée" });
    expect([e.compteBloque, e.montantBloque]).toEqual([false, 100000]);
    e = await api.blocages.debloquer(e.historique.find((b) => b.action === "Bloqué Montant")!.id, { motif: "Litige réglé" });
    expect([e.montantBloque, e.montantDebloque, e.epargneLibre]).toEqual([0, 100000, solde]);
  });

  it("saisie-arrêt (PCCI, compte 36 ; 361 Comptes bloqués (Saisie arrêt) ; registre T245) : la somme passe au 361 avec la référence ; la mainlevée la rend", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const usd = _etat().comptes.find((c) => c.numero === "0412-000318-01")!;
    const au361 = () => _etat().ecritures.flatMap((x) => x.lignes).filter((l) => l.compte.startsWith("361")).reduce((t, l) => t + (l.sens === "C" ? l.montant : -l.montant), 0);
    const solde = (await api.blocages.etat(usd.id)).solde;
    await expect(api.blocages.bloquer({ compteId: usd.id, saisieArret: true, montant: 50000, motif: "Créance civile" })).rejects.toThrow("Référence de la décision");
    let e = await api.blocages.bloquer({ compteId: usd.id, saisieArret: true, reference: "RC 1234", montant: 50000, motif: "Créance civile" });
    expect([e.solde, e.montantBloque, e.epargneLibre, au361()]).toEqual([solde - 50000, 0, solde - 50000, 50000]);
    const s = e.historique.find((b) => b.action === "Saisie-arrêt")!;
    expect([s.reference, s.saisie, s.enCours]).toEqual(["RC 1234", true, true]);
    // Loi 18/019, art. 78, al. 3, 2° et 3° : saisie ou avis à tiers détenteur déclaré immédiatement à la BCC (CIP)
    const x = (await api.conformite.cip("2026-11-01", "2026-11-30")).find((y) => y.type === "saisie_blocage" && y.objetId === s.id)!;
    expect([x.typeLibelle, x.date, x.echeance, x.enRetard, x.mesure]).toEqual(["Saisie, blocage ou avis à tiers détenteur", "2026-11-05", "2026-11-05", false, "RC 1234 : Créance civile"]);
    const ev = [{ type: "saisie_blocage", objetId: s.id }];
    await expect(api.conformite.declarerCip({ evenements: ev, date: "2026-11-04", reference: "CIP-S1" })).rejects.toThrow("précède");
    await api.conformite.declarerCip({ evenements: ev, date: "2026-11-05", reference: "CIP-S1" });
    expect((await api.conformite.cip("2026-11-01", "2026-11-30", "declare")).filter((y) => y.type === "saisie_blocage").map((y) => y.reference)).toEqual(["CIP-S1"]);
    await expect(api.blocages.bloquer({ compteId: usd.id, motif: "x" })).rejects.toThrow("Choisir Tout le compte, Un montant ou Saisie-arrêt ou avis à tiers détenteur.");
    e = await api.blocages.debloquer(s.id, { motif: "Mainlevée du tribunal" });
    expect([e.solde, e.epargneLibre, au361()]).toEqual([solde, solde, 0]);
  });

  it("clôture d'un compte (S70) : à la demande, solde nul ; inactif depuis dix ans, lettre notée, solde au 369 puis versé à la BCC (loi 22/069, titre III, chap. Ier)", async () => {
    const { s } = await journeeOuverte();
    await connecter("jpmukendi");
    const kalala = _etat().comptes.find((c) => c.numero === "0412-000318-02")!;
    await expect(api.clotures.cloturer({ compteId: kalala.id })).rejects.toThrow("encore un solde");
    const luk = _etat().comptes.find((c) => c.numero === "0412-000320-02")!;
    luk.ouvertLe = "2016-04-01";
    await expect(api.clotures.cloturerInactif({ compteId: luk.id })).rejects.toThrow("lettre");
    await api.inactifs.noterLettre(luk.id, { date: "2026-05-01", reference: "AR-0007" });
    const solde = (ref: string) => _etat().ecritures.flatMap((e) => e.lignes).filter((l) => l.contrat === ref).reduce((x, l) => x + (l.sens === "C" ? l.montant : -l.montant), 0);
    const s0 = solde(`depot:${luk.id}`);
    expect(s0).toBeGreaterThan(0);
    const v = await api.clotures.cloturerInactif({ compteId: luk.id });
    expect([v.motif, v.solde]).toEqual(["inactivite", s0]);
    expect([solde(`depot:${luk.id}`), solde(`prescription:${luk.id}`)]).toEqual([0, s0]);
    await connecter("engalula");
    await expect(api.guichet.depot({ cle: cle(), compteId: luk.id, montant: 1000000, coupures: { 10000: 1 } })).rejects.toThrow("clôturé");
    await connecter("jpmukendi");
    await api.banques.enregistrerBanque({ code: "BCC", libelle: "Banque Centrale du Congo", compteLiaison: "56010000", adresse: "" });
    const b = (await api.banques.lire()).banques.find((x) => x.code === "BCC")!;
    await api.banques.enregistrerCompte({ banqueId: b.id, compte: "56010003", numeroBancaire: "BCC-CDF", devise: "CDF", journalId: (await api.banques.lire()).journaux[0]!.id, contactNom: "Service", contactNomComplet: "", contactTelephone: "", contactAdresse: "", comptePenalite: "" } as never);
    const cb = (await api.banques.lire()).comptes.find((c) => c.numeroBancaire === "BCC-CDF")!;
    const a = await api.clotures.avoirs();
    await expect(api.clotures.verserBcc({ ids: [a[0]!.id], compteBancaireId: cb.id })).rejects.toThrow("Référence");
    const w = await api.clotures.verserBcc({ ids: [a[0]!.id], compteBancaireId: cb.id, reference: "BCC-2026-114" });
    expect([w.total, w.avoirs[0]!.verseeBccLe, solde(`prescription:${luk.id}`)]).toEqual([s0, "2026-11-05", 0]);
    expect(await soldeCdfGrandLivre()).toBe(0);
    void s;
  });

  it("plan d'épargne (S69, p. 78 à 80) : taux du produit, intérêt par échéance sur le cumul, cotisations sur le compte épargne, rupture sans pénalité, fin à l'ouverture", async () => {
    await connecter("jpmukendi");
    await api.journees.ouvrir("2026-11-05");
    const P = { numero: 7, code: "PE", famille: "EPARGNE", libelle: "Plan épargne scolaire", devise: "CDF", soldeMinimum: 0, nbMaxComptes: 1, tauxInteret: "6",
      operer: true, depotCheque: false, caution: false, nantissement: false, calculerInteret: true, soldeNegatif: false, repartitionGroupe: false, actif: true };
    await expect(api.produitsEpargne.enregistrer({ ...P, tauxInteret: "abc" })).rejects.toThrow("pourcentage");
    await api.produitsEpargne.enregistrer(P);
    const pe = (await api.produitsEpargne.lire()).produits.find((x) => x.code === "PE")!;
    await api.parametrageEpargne.enregistrer({ onglet: "Epargne", produitId: pe.id, compteLie: "354" });
    await connecter("bkasongo");
    expect((await api.plansEpargne.contexte()).produits.map((p) => p.taux)).toEqual(["6"]);
    expect(await api.plansEpargne.simuler({ duree: 12, periodicite: "M", montantTerme: 1200000 })).toEqual({ echeances: 12, montantTerme: 1200000, montantPeriodique: 100000 });
    await expect(api.plansEpargne.simuler({ duree: 1, periodicite: "Trim", montantPeriodique: 1 })).rejects.toThrow("ne se découpe pas");
    const cpl = await api.comptesEpargne.ouvrir({ cle: cle(), tiersId: 1, produitId: pe.id });
    const em = (await api.tiers.comptes(1)).find((c) => c.devise === "CDF" && c.id !== cpl.id && c.intitule !== "Dépôt à terme")!;
    const base = { tiersId: 1, produitId: pe.id, compteEpargneId: em.id, comptePlanId: cpl.id, duree: 12, periodicite: "M", montant: 100000, modeReglement: "CHEQUE" };
    await expect(api.plansEpargne.creer({ cle: cle(), ...base, compteEpargneId: cpl.id })).rejects.toThrow("autre compte");
    const x = await api.plansEpargne.creer({ cle: cle(), ...base });
    expect([x.numero, x.statut, x.dateDebut, x.dateFin, x.taux]).toEqual([1, "en_cours", "2026-11-05", "2027-11-05", "6"]);
    const tb = await api.plansEpargne.tableau(x.id);
    expect(tb.lignes.slice(0, 2).map((l) => [l.rang, l.datePrevue, l.interetPrevu])).toEqual([[1, "2026-11-05", 500], [2, "2026-12-05", 1000]]);
    expect([tb.total.capital, tb.total.interetPrevu]).toEqual([1200000, 39000]);
    const c = await api.plansEpargne.cotiser(x.id, { echeances: tb.lignes.slice(0, 2).map((l) => l.id) });
    expect(c.lignes.slice(0, 3).map((l) => l.interetReel)).toEqual([500, 1000, 0]);
    const solde = async (id: number) => (await api.tiers.comptes(1)).find((y) => y.id === id)!.solde;
    expect([em.solde - await solde(em.id), await solde(cpl.id)]).toEqual([200000, 200000]);
    const a = await api.plansEpargne.apercuRupture(x.id);
    expect([a.verse, a.interet, a.irc, a.montantAVerser]).toEqual([200000, 500, 100, 200400]);
    expect((await api.plansEpargne.rompre(x.id)).statut).toBe("rompu");
    expect([await solde(cpl.id), em.solde - await solde(em.id)]).toEqual([0, -400]);
    // Fin à l'ouverture de journée : un plan échu le 06/11/2026, toutes ses échéances cotisées
    const y = await api.plansEpargne.creer({ cle: cle(), ...base, dateDebut: "2025-11-06" });
    await api.plansEpargne.cotiser(y.id, { echeances: (await api.plansEpargne.tableau(y.id)).lignes.map((l) => l.id) });
    const avant = await solde(em.id);
    await connecter("jpmukendi");
    _etat().institution.journeeMax = 2;
    await api.journees.ouvrir("2026-11-06");
    const fin = _etat().plansEpargne.find((p) => p.id === y.id)!;
    expect([fin.statut, fin.interetVerse, fin.irc, fin.montantVerse]).toEqual(["termine", 39000, 7800, 1231200]);
    expect(await solde(em.id) - avant).toBe(1231200);
    expect(await soldeCdfGrandLivre()).toBe(0);
  });

  it("DAT à l'échéance (S65, reconduction automatique, p. 75) : à l'ouverture de journée, versé au compte émetteur ou reconduit, intérêt net au compte émetteur", async () => {
    await connecter("jpmukendi");
    await api.journees.ouvrir("2026-11-05");
    await api.produitsEpargne.enregistrer({ numero: 6, code: "DAT", famille: "EPARGNE", libelle: "Dépôt à terme", devise: "CDF", soldeMinimum: 0, nbMaxComptes: 1,
      operer: true, depotCheque: false, caution: false, nantissement: false, calculerInteret: true, soldeNegatif: false, repartitionGroupe: false, actif: true, tauxNegociable: true });
    const pdat = (await api.produitsEpargne.lire()).produits.find((x) => x.code === "DAT")!;
    await api.parametrageEpargne.enregistrer({ onglet: "DAT", produitId: pdat.id, compteLie: "340" });
    await connecter("bkasongo");
    const g = (await api.depotsTerme.produits())[0]!;
    const cdat = await api.comptesEpargne.ouvrir({ cle: cle(), tiersId: 1, produitId: g.id });
    const em = (await api.tiers.comptes(1)).find((c) => c.devise === "CDF" && c.intitule !== "Dépôt à terme")!;
    const base = { produitId: g.id, tiersId: 1, compteEmetteurId: em.id, compteDatId: cdat.id, montant: 1000000, duree: 12, tauxInteret: "7,5", tauxPenalite: "2",
      aEcheance: true, dateDepot: "2025-11-06", observation: "" };
    const r = await api.depotsTerme.mettreEnPlace({ ...base, cle: cle(), reconduction: true });
    const s = await api.depotsTerme.mettreEnPlace({ ...base, cle: cle(), reconduction: false });
    await connecter("jpmukendi");
    await api.depotsTerme.valider(r.id); await api.depotsTerme.valider(s.id);
    const avant = (await api.tiers.comptes(1)).find((c) => c.id === em.id)!.solde;
    _etat().institution.journeeMax = 2;
    await api.journees.ouvrir("2026-11-06");
    // Intérêt 75 000 ; retenue 20 % = 15 000 ; net 60 000 pour chacun ; le DAT non reconduit rend aussi son capital
    expect((await api.tiers.comptes(1)).find((c) => c.id === em.id)!.solde - avant).toBe(60000 + 1060000);
    expect((await api.tiers.comptes(1)).find((c) => c.id === cdat.id)!.solde).toBe(1000000);
    const tous = _etat().depotsTerme;
    expect([tous.find((x) => x.id === r.id)!.statut, tous.find((x) => x.id === s.id)!.statut]).toEqual(["reconduit", "echu"]);
    const neuf = tous.find((x) => x.reconduitDe === r.id)!;
    expect([neuf.statut, neuf.montant, neuf.duree, neuf.tauxInteret, neuf.dateDepot, neuf.dateEcheance]).toEqual(["valide", 1000000, 12, "7,5", "2026-11-06", "2027-11-06"]);
    expect(await soldeCdfGrandLivre()).toBe(0);
  });

  it("gel et contrats antérieurs (loi 22/068, art. 164 ; registre T307) : échéance du DAT et fin du plan versées sur les comptes gelés ; tout autre débit refusé, comme le serveur", async () => {
    await connecter("jpmukendi");
    await api.journees.ouvrir("2026-11-05");
    const base = { famille: "EPARGNE", devise: "CDF", soldeMinimum: 0, nbMaxComptes: 1, operer: true, depotCheque: false, caution: false, nantissement: false,
      calculerInteret: true, soldeNegatif: false, repartitionGroupe: false, actif: true };
    await api.produitsEpargne.enregistrer({ ...base, numero: 6, code: "DAT", libelle: "Dépôt à terme", tauxNegociable: true });
    for (const [numero, code] of [[7, "PE"], [8, "PE2"]] as const) await api.produitsEpargne.enregistrer({ ...base, numero, code, libelle: `Plan épargne ${code}`, tauxInteret: "6" });
    const pr = Object.fromEntries((await api.produitsEpargne.lire()).produits.map((x) => [x.code, x.id]));
    await api.parametrageEpargne.enregistrer({ onglet: "DAT", produitId: pr.DAT!, compteLie: "340" });
    for (const code of ["PE", "PE2"]) await api.parametrageEpargne.enregistrer({ onglet: "Epargne", produitId: pr[code]!, compteLie: "354" });
    // avant le gel : un DAT non reconduit échu le 06/11/2026, un plan fini le 06/11/2026, un plan en cours
    await connecter("bkasongo");
    const g = (await api.depotsTerme.produits())[0]!;
    const cdat = await api.comptesEpargne.ouvrir({ cle: cle(), tiersId: 1, produitId: g.id });
    const em = (await api.tiers.comptes(1)).find((c) => c.devise === "CDF" && c.intitule !== "Dépôt à terme")!;
    const d = await api.depotsTerme.mettreEnPlace({ cle: cle(), produitId: g.id, tiersId: 1, compteEmetteurId: em.id, compteDatId: cdat.id, montant: 1000000, duree: 12,
      tauxInteret: "7,5", tauxPenalite: "2", aEcheance: true, dateDepot: "2025-11-06", observation: "", reconduction: false });
    const cpl = await api.comptesEpargne.ouvrir({ cle: cle(), tiersId: 1, produitId: pr.PE! }), cpl2 = await api.comptesEpargne.ouvrir({ cle: cle(), tiersId: 1, produitId: pr.PE2! });
    const plan = { tiersId: 1, compteEpargneId: em.id, duree: 12, periodicite: "M", montant: 100000, modeReglement: "CHEQUE" };
    const y = await api.plansEpargne.creer({ cle: cle(), ...plan, produitId: pr.PE!, comptePlanId: cpl.id, dateDebut: "2025-11-06" });
    await api.plansEpargne.cotiser(y.id, { echeances: (await api.plansEpargne.tableau(y.id)).lignes.map((l) => l.id) });
    const z = await api.plansEpargne.creer({ cle: cle(), ...plan, produitId: pr.PE2!, comptePlanId: cpl2.id });
    await api.plansEpargne.cotiser(z.id, { echeances: [(await api.plansEpargne.tableau(z.id)).lignes[0]!.id] });
    await connecter("jpmukendi"); await api.depotsTerme.valider(d.id);
    await connecter("rngoy");
    await api.conformite.geler({ membre: "0412-000318", source: "conasafic", decisionReference: "CONASAFIC/2026/031", decisionLe: "2026-11-05", motif: "Inscription sur la liste nationale" });
    const solde = async (id: number) => (await api.tiers.comptes(1)).find((c) => c.id === id)!.solde;
    const avant = await solde(em.id);
    await connecter("jpmukendi");
    _etat().institution.journeeMax = 2;
    await api.journees.ouvrir("2026-11-06");
    // capital et intérêt net du DAT (1 000 000 + 75 000 - 15 000), versé et intérêts nets du plan (1 231 200), au compte épargne qui reste gelé
    const E = _etat();
    expect([E.depotsTerme.find((x) => x.id === d.id)!.statut, E.plansEpargne.find((x) => x.id === y.id)!.statut]).toEqual(["echu", "termine"]);
    expect([await solde(em.id) - avant, await solde(cdat.id), await solde(cpl.id)]).toEqual([1060000 + 1231200, 0, 0]);
    // les sommes versées sont gelées : rupture du plan en cours refusée ; une écriture entre ses propres comptes refusée
    await connecter("bkasongo");
    await expect(api.plansEpargne.rompre(z.id)).rejects.toThrow("Avoirs gelés");
    const j = E.journees.at(-1)!, ligne = (compte: string, sens: "D" | "C", contrat: string) => ({ compte, sens, devise: "CDF" as const, montant: 1000, montantCdf: 1000, contrat });
    expect(() => _poster({ journal: "OD", journeeId: j.id, libelle: "Essai", piece: "ESSAI-164", saisiPar: 1, validePar: 2,
      lignes: [ligne("330", "D", `depot:${em.id}`), ligne("354", "C", `depot:${cpl.id}`)] })).toThrow("Avoirs gelés");
    expect(await soldeCdfGrandLivre()).toBe(0);
  });

  it("gel et autorisations (loi 22/068, art. 169 et 170 ; registre T308) : somme mensuelle par mois civil, paiement autorisé au bénéficiaire, le gel reste en vigueur, comme le serveur", async () => {
    await journeeOuverte();
    const E = _etat(), usd = E.comptes.find((c) => c.tiersId === 1 && c.devise === "USD")!, autre = E.comptes.find((c) => c.tiersId !== 1 && c.devise === "USD")!;
    await connecter("engalula");
    await api.guichet.depot({ cle: cle(), compteId: usd.id, montant: 200000, coupures: { 100: 20 } });
    await connecter("rngoy");
    const g = await api.conformite.geler({ membre: "0412-000318", source: "conasafic", decisionReference: "CONASAFIC/2026/033", decisionLe: "2026-11-05", motif: "Inscription sur la liste nationale" });
    const retrait = (montant: number, coupures: Record<number, number>) => api.guichet.retrait({ cle: cle(), compteId: usd.id, montant, coupures });
    await connecter("engalula");
    await expect(retrait(10000, { 100: 1 })).rejects.toThrow("aucune somme ne sort");
    const a170 = { fondement: "art170", reference: "CONASAFIC/2026/040", decideLe: "2026-11-05", montant: 20000, devise: "USD" };
    await connecter("bkasongo");
    await expect(api.conformite.autoriserGel(g.id, a170)).rejects.toThrow("Droit manquant");
    await connecter("rngoy");
    await expect(api.conformite.autoriserGel(g.id, { ...a170, montant: 0 })).rejects.toThrow("Montant");
    await expect(api.conformite.autoriserGel(g.id, { ...a170, fondement: "art169_al1" })).rejects.toThrow("Bénéficiaire");
    const v = await api.conformite.autoriserGel(g.id, a170);
    expect([v.leveLe, v.autorisations.map((a) => [a.fondementLibelle, a.reste])]).toEqual(["", [["Art. 170 : somme mensuelle", 20000]]]);
    // 200 USD par mois : 150 passent, puis 100 sont refusés (reste 50)
    await connecter("engalula");
    expect((await retrait(15000, { 100: 1, 50: 1 })).statut).toBe("validee");
    await expect(retrait(10000, { 100: 1 })).rejects.toThrow("dépasse le reste autorisé (50 USD)");
    // le mois civil suivant, la somme est de nouveau entière : l'usage déjà fait est rangé au mois précédent
    E.gels.find((x) => x.id === g.id)!.autorisations![0]!.usages[0]!.jour = "2026-10-31";
    expect((await retrait(15000, { 100: 1, 50: 1 })).statut).toBe("validee");
    // art. 169, al. 2 : 500 USD au bénéficiaire nommé, puis rien au-delà des restes
    await connecter("rngoy");
    await api.conformite.autoriserGel(g.id, { fondement: "art169_al2", reference: "MINFIN/2026/007", decideLe: "2026-11-05", montant: 50000, devise: "USD", beneficiaire: "Mwamba Ilunga Grâce" });
    const j = E.journees.at(-1)!, virer = (m: number, vers: string | null = `depot:${autre.id}`, compte = "330") => _poster({ journal: "OD", journeeId: j.id, libelle: "Paiement autorisé",
      piece: `ESSAI-169-${m}-${compte}`, saisiPar: 1, validePar: 2,
      lignes: [{ compte: "330", sens: "D", devise: "USD", montant: m, montantCdf: m * 28, contrat: `depot:${usd.id}` }, { compte, sens: "C", devise: "USD", montant: m, montantCdf: m * 28, contrat: vers ?? undefined }] });
    // art. 169, al. 2, 2° : le paiement n'est pas reçu par la personne gelée ; les espèces remises au client gelé restent dans la seule somme de l'art. 170
    await connecter("engalula");
    await expect(retrait(10000, { 100: 1 })).rejects.toThrow(/dépasse le reste autorisé \(50 USD\).*art\. 170/);
    expect(() => virer(10000, null, "570")).toThrow("art. 170");
    const e = virer(50000);
    expect(E.gels.find((x) => x.id === g.id)!.autorisations![1]!.usages.map((u) => u.ecritureId)).toEqual([e.id]);
    expect(() => virer(6000)).toThrow("dépasse le reste autorisé");
    // art. 169, al. 1 : l'autorisation nomme un autre bénéficiaire ; le virement vers Mwamba n'est pas couvert
    await connecter("rngoy");
    await api.conformite.autoriserGel(g.id, { fondement: "art169_al1", reference: "MINFIN/2026/008", decideLe: "2026-11-05", montant: 10000, devise: "USD", beneficiaire: "Lukusa Mbuyi" });
    expect(() => virer(10000)).toThrow("dépasse le reste autorisé (50 USD)");
    const fin = (await api.conformite.gels()).find((x) => x.id === g.id)!;
    expect([fin.leveLe, fin.autorisations.map((a) => [a.fondement, a.reste])]).toEqual(["", [["art170", 5000], ["art169_al2", 0], ["art169_al1", 10000]]]);
    expect(await soldeCdfGrandLivre()).toBe(0);
  });

  it("virement suspendu (loi 22/068, art. 163 ; registre T309) : au profit d'une personne gelée ou reçu d'elle, fonds bloqués, information, exécution de l'ordre reçu sur décision judiciaire, file par agence, comme le serveur", async () => {
    await journeeOuverte();
    const E = _etat(), compte = (num: string, dev: string) => E.comptes.filter((x) => x.tiersId === E.tiers.find((t) => t.numero === num)!.id && x.devise === dev && !x.closLe)
      .sort((a, b) => a.numero.localeCompare(b.numero))[0]!;
    const k = compte("0412-000318", "CDF"), r = compte("0412-000319", "CDF"), cusd = compte("0412-000318", "USD");
    const guichet = async () => (await api.tiers.comptes(k.tiersId)).find((x) => x.id === k.id)!;
    const c = { onglet: "dav", emetteurId: k.id, recepteurId: r.id, montant: 20000, ordreClient: "Ordre de virement du 05/11/2026" };
    // (4) sans correspondance : la chaîne habituelle
    await connecter("plumbala");
    const avant = await api.operationsCompta.enregistrerCompteACompte({ cle: cle(), ...c });
    expect([avant.statut, "avertissement" in avant]).toEqual(["saisie", false]);
    // (1) le récepteur est gelé : l'ordre saisi est suspendu, le montant bloqué sur l'émetteur
    await connecter("rngoy");
    await api.conformite.geler({ membre: "0412-000319", source: "conasafic", decisionReference: "CONASAFIC/2026/050", decisionLe: "2026-11-05", motif: "Inscription sur la liste nationale" });
    await connecter("plumbala");
    const d0 = (await guichet()).disponible;
    const o = await api.operationsCompta.enregistrerCompteACompte({ cle: cle(), ...c });
    expect(o.statut).toBe("suspendue");
    expect(o.avertissement).toMatch(/^Virement suspendu : récepteur 0412-000319 .*\(loi 22\/068, art\. 163\)\. Informer sans délai le CONASAFIC\.$/);
    expect([(await guichet()).disponible, (await guichet()).bloque]).toEqual([d0 - 20000, 20000]);
    // l'ordre saisi avant le gel est suspendu au visa ; un ordre suspendu n'est ni visé ni validé
    await connecter("jpmukendi");
    expect((await api.operationsCompta.viser(avant.id)).statut).toBe("suspendue");
    await expect(api.operationsCompta.viser(o.id)).rejects.toThrow("Rien à viser");
    expect((await api.attente.suspendues()).map((x) => [x.id, x.raison])).toEqual([[avant.id, ""], [o.id, ""]]);
    // la file est celle de son agence (registre T213) : l'utilisateur d'une autre agence ne voit pas ces ordres
    const chef = E.utilisateurs.find((x) => x.login === "jpmukendi")!;
    chef.agenceId = 2;
    expect(await api.attente.suspendues()).toEqual([]);
    chef.agenceId = 1;
    // information du CONASAFIC ; l'ordre d'un client au profit d'une personne gelée ne s'exécute pas tant qu'elle reste gelée
    await connecter("bkasongo");
    await expect(api.conformite.informerSuspension("compta", o.id, { date: "2026-11-05", reference: "X" })).rejects.toThrow("Droit manquant");
    await connecter("rngoy");
    await expect(api.conformite.informerSuspension("compta", o.id, { date: "2026-11-05", reference: "" })).rejects.toThrow("À remplir");
    const v = await api.conformite.informerSuspension("compta", o.id, { date: "2026-11-05", reference: "CONASAFIC/INFO/2026/011" });
    expect([v.informeLe, v.informer, v.operation, v.raison.startsWith("récepteur 0412-000319")]).toEqual(["2026-11-05", "le CONASAFIC", "Compte DAV vers un Autre Compte", true]);
    await expect(api.conformite.informerSuspension("compta", o.id, { date: "2026-11-05", reference: "Y" })).rejects.toThrow("déjà notée");
    await expect(api.conformite.executerSuspension("compta", o.id, { decisionJudiciaire: "" })).rejects.toThrow("art. 163, al. 2");
    // al. 2 : ses fonds sont gelés, sans exception ; la décision judiciaire de l'al. 4 ne vise que l'ordre reçu d'une personne gelée (al. 3)
    await expect(api.conformite.executerSuspension("compta", o.id, { decisionJudiciaire: "Tripaix Gombe, ordonnance RR 412/2026" }))
      .rejects.toThrow("ordre reçu d'une personne gelée (loi 22/068, art. 163, al. 4)");
    // le gel levé : plus rien ne correspond, l'ordre reprend la chaîne habituelle
    const gm = (await api.conformite.gels()).find((y) => y.membre === "0412-000319")!;
    await api.conformite.leverGel(gm.id, { date: "2026-11-05", reference: "CONASAFIC/RAD/2026/003" });
    const x = await api.conformite.executerSuspension("compta", o.id, { decisionJudiciaire: "" });
    expect([x.statut, x.executePar, x.decisionJudiciaire]).toEqual(["saisie", "Ruth Ngoy", ""]);
    expect(E.blocages.filter((b) => b.compteId === k.id && !b.fin).length).toBe(1);   // reste l'ordre « avant »
    await connecter("jpmukendi");
    expect((await api.operationsCompta.viser(o.id)).statut).toBe("visee");
    // (2) et (3) : liste de gel importée ; prélèvement vers une banque au profit d'une personne désignée, virement reçu d'une personne désignée
    await connecter("rngoy");
    await api.conformite.importerListeGel({ source: "conasafic", reference: "CONASAFIC/LN/2026/05", publieLe: "2026-11-02",
      contenu: "Nom;Autres noms;Date de naissance;N° de pièce;Référence de désignation;Date de désignation\nLUKAKU Mbala Pierre;;;;CDi.021;01/11/2026\nEntreprise Ngoma SARL;;;;CDi.022;01/11/2026\n" });
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    await api.banques.enregistrerCompte({ banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "",
      compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    await connecter("plumbala");
    const usd = (await api.banqueOperations.lire()).comptes[0]!.id;
    const base = { date: "2026-11-05", compteBancaireId: usd, compteDepotId: cusd.id, libelle: "Ordre", montant: 30000, ordreClient: "Ordre écrit du 05/11/2026", ...PARTIES,
      beneficiaire: { nom: "Tshibangu Ilunga Marc", compte: "TMB-778-USD" } };
    expect((await api.banqueOperations.enregistrerVirement({ ...base, cle: cle(), type: "prelevement_client" })).statut).toBe("saisie");
    const p = await api.banqueOperations.enregistrerVirement({ ...base, cle: cle(), type: "prelevement_client", beneficiaire: { nom: "Pierre Lukaku Mbala", compte: "BIC-9" } });
    expect([p.statut, p.avertissement?.includes("bénéficiaire Pierre Lukaku Mbala, personne désignée LUKAKU Mbala Pierre")]).toEqual(["suspendue", true]);
    expect(E.blocages.filter((b) => b.compteId === cusd.id && !b.fin).map((b) => b.montant)).toEqual([30000]);
    const soldeDe = (id: number) => E.ecritures.flatMap((e) => e.lignes).filter((y) => y.contrat === `depot:${id}`).reduce((s, y) => s + (y.sens === "C" ? y.montant : -y.montant), 0);
    const solde = soldeDe(cusd.id);
    const recu = await api.banqueOperations.enregistrerVirement({ ...base, cle: cle(), type: "virement_client", donneurOrdre: { ...PARTIES.donneurOrdre, nom: "Entreprise Ngoma SARL" } });
    expect([recu.statut, recu.avertissement?.endsWith("Informer sans délai le requérant et la CENAREF.")]).toEqual(["suspendue", true]);
    expect(E.blocages.filter((b) => b.compteId === cusd.id && !b.fin).length).toBe(1);   // l'ordre reçu ne bloque rien chez le client
    await connecter("jpmukendi");
    await expect(api.banqueOperations.suivre(recu.id, "validation")).rejects.toThrow("Rien à valider");
    expect(soldeDe(cusd.id)).toBe(solde);   // le compte du client n'est pas crédité
    // al. 4 : l'ordre reçu s'exécute sur la décision de l'autorité judiciaire compétente, et sur elle seule tant que la personne reste désignée
    await connecter("rngoy");
    await expect(api.conformite.executerSuspension("banque", recu.id, { decisionJudiciaire: "" })).rejects.toThrow("art. 163, al. 4");
    const xr = await api.conformite.executerSuspension("banque", recu.id, { decisionJudiciaire: "Tripaix Gombe, ordonnance RR 412/2026" });
    expect([xr.statut, xr.decisionJudiciaire]).toEqual(["saisie", "Tripaix Gombe, ordonnance RR 412/2026"]);
    expect((await api.conformite.virementsSuspendus()).map((y) => [y.source, y.id, y.statut, y.informer])).toEqual([["banque", p.id, "suspendue", "le CONASAFIC"],
      ["compta", avant.id, "suspendue", "le CONASAFIC"], ["banque", recu.id, "saisie", "le requérant et la CENAREF"], ["compta", o.id, "visee", "le CONASAFIC"]]);
  });

  it("dépôt à terme (S65, S66) : mise en place, calculs, validation par une autre personne, écriture du compte émetteur au compte DAT (registre S65-1 à S65-8)", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    await api.produitsEpargne.enregistrer({ numero: 6, code: "DAT", famille: "EPARGNE", libelle: "Dépôt à terme", devise: "CDF", soldeMinimum: 0, nbMaxComptes: 1,
      operer: true, depotCheque: false, caution: false, nantissement: false, calculerInteret: true, soldeNegatif: false, repartitionGroupe: false, actif: true, tauxInteret: "7,5" });
    const pdat = (await api.produitsEpargne.lire()).produits.find((x) => x.code === "DAT")!;
    await connecter("bkasongo");
    await expect(api.depotsTerme.produits()).resolves.toEqual([]);   // pas encore rangé dans l'onglet DAT
    await connecter("jpmukendi");
    await api.parametrageEpargne.enregistrer({ onglet: "DAT", produitId: pdat.id, compteLie: "340" });
    await connecter("bkasongo");
    const g = (await api.depotsTerme.produits())[0]!;
    const cdat = await api.comptesEpargne.ouvrir({ cle: cle(), tiersId: 1, produitId: g.id });
    const em = (await api.tiers.comptes(1)).find((c) => c.devise === "CDF" && c.intitule !== "Dépôt à terme")!;
    const base = { produitId: g.id, tiersId: 1, compteEmetteurId: em.id, compteDatId: cdat.id, montant: 1000000, duree: 12, tauxInteret: "7,5", tauxPenalite: "2",
      aEcheance: true, dateDepot: "2026-11-05", observation: "", reconduction: false };
    await expect(api.depotsTerme.mettreEnPlace({ ...base, cle: cle(), compteDatId: em.id })).rejects.toThrow("Compte DAT");
    await expect(api.depotsTerme.mettreEnPlace({ ...base, cle: cle(), duree: 0 })).rejects.toThrow("Durée");
    await expect(api.depotsTerme.mettreEnPlace({ ...base, cle: cle(), tauxInteret: "abc" })).rejects.toThrow("Taux intérêt");
    await expect(api.depotsTerme.mettreEnPlace({ ...base, cle: cle(), tauxInteret: "8" })).rejects.toThrow("non négociable");   // registre T142
    await expect(api.depotsTerme.mettreEnPlace({ ...base, cle: cle(), montant: em.solde + 1 })).rejects.toThrow("disponible insuffisant");
    const k = cle(), x = await api.depotsTerme.mettreEnPlace({ ...base, cle: k });
    expect([x.certificat, x.statut, x.montantInteret, x.montantAVerser, x.dateEcheance, x.compteInteret]).toEqual([1, "saisie", 75000, 1075000, "2027-11-05", "6122"]);
    expect((await api.depotsTerme.mettreEnPlace({ ...base, cle: k })).id).toBe(x.id);
    expect((await api.depotsTerme.liste("saisie")).map((y) => y.id)).toEqual([x.id]);
    await expect(api.depotsTerme.valider(x.id)).rejects.toThrow("Droit manquant");   // l'agent n'a pas S66
    await connecter("jpmukendi");
    const v = await api.depotsTerme.valider(x.id);
    expect([v.statut, v.piece !== ""]).toEqual(["valide", true]);
    await expect(api.depotsTerme.valider(x.id)).rejects.toThrow("pas en attente");
    const apres = await api.tiers.comptes(1);
    expect(apres.find((c) => c.id === em.id)!.solde).toBe(em.solde - 1000000);
    expect(apres.find((c) => c.id === cdat.id)!.solde).toBe(1000000);
    const ct = await api.depotsTerme.contrat(x.id);
    expect([ct.dat.certificat, ct.client.numero, ct.entete.nom]).toEqual([1, "0412-000318", "COOPEC Tujenge"]);
    // Annuler (S65-6) : seul un DAT en attente de validation s'annule
    await connecter("bkasongo");
    const cdat2 = (await api.tiers.comptes(1)).find((c) => c.id === cdat.id)!;
    const y = await api.depotsTerme.mettreEnPlace({ ...base, cle: cle(), montant: 50000, compteDatId: cdat2.id });
    expect((await api.releves.releve(em.id, "2026-01-01", "2026-11-05")).soldeIndicatif).toBe(em.solde - 1000000 - 50000);   // S64-2 : DAT en attente compris
    expect((await api.depotsTerme.annuler(y.id)).statut).toBe("annule");
    await expect(api.depotsTerme.annuler(x.id)).rejects.toThrow("se rompt");
    await connecter("jpmukendi");
    // S68 : recherche multicritères (registre S68-1)
    const rch = async (c: string) => (await api.depotsTerme.recherche(c, "2026-01-01", "2026-11-05")).map((y) => [y.certificat, y.terme, y.agent]);
    expect([await rch("mise_en_place"), await rch("encours"), await rch("echus")]).toEqual([[[1, "Court terme", "Bijou Kasongo"]], [[1, "Court terme", "Bijou Kasongo"]], []]);
    await expect(api.depotsTerme.recherche("autre", "2026-01-01", "2026-11-05")).rejects.toThrow("Choix");
    // S67 : 90 jours sur 1 000 000 à 7,5 % = 18 493 ; pénalité 2 % du montant ; retenue de 20 % sur l'intérêt brut (loi 23/053, art. 120)
    const dat = { montant: 1000000, tauxInteret: "7,5", tauxPenalite: "2", dateDepot: "2026-08-07", dateEcheance: "2027-08-07" };
    expect(calculRuptureDat(dat, "2026-11-05", true)).toEqual({ jours: 90, interet: 18493, penalite: 20000, tauxIrc: "20", irc: 3699, montantAVerser: 994794 });
    expect(calculRuptureDat(dat, "2026-11-05", false).irc).toBe(0);
    expect(() => calculRuptureDat(dat, "2027-08-07", true)).toThrow("échu");
    expect(() => calculRuptureDat(dat, "2026-08-06", true)).toThrow("date de dépôt");
    await connecter("bkasongo");
    await expect(api.depotsTerme.rompre(x.id, {})).rejects.toThrow("Droit manquant");   // la rupture est au chef d'agence (S67-5)
    await connecter("jpmukendi");
    expect((await api.depotsTerme.apercuRupture(x.id, "")).tauxIrc).toBe("20");
    await expect(api.depotsTerme.rompre(x.id, { dateRupture: "2026-11-06" })).rejects.toThrow("journée ouverte");
    const rp = await api.depotsTerme.rompre(x.id, {});
    expect([rp.statut, rp.rupture!.interet, rp.rupture!.penalite, rp.rupture!.montantAVerser, rp.rupture!.piece !== ""]).toEqual(["rompu", 0, 20000, 980000, true]);
    const fin = await api.tiers.comptes(1);
    expect([fin.find((c) => c.id === em.id)!.solde, fin.find((c) => c.id === cdat.id)!.solde]).toEqual([em.solde - 20000, 0]);
    await expect(api.depotsTerme.rompre(x.id, {})).rejects.toThrow("pas en cours");
    expect(await api.depotsTerme.recherche("encours", "2026-01-01", "2026-11-05")).toEqual([]);   // rompu : plus en cours
  });

  it("adhésion par banque (S56) : payée sur un compte bancaire en CDF, saisie en attente du visa (registre S56-1 à S56-3)", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    const c = { banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "" };
    await api.banques.enregistrerCompte({ ...c, compte: "56010001", numeroBancaire: "R-CDF-1", devise: "CDF" });
    await api.banques.enregistrerCompte({ ...c, compte: "56010002", numeroBancaire: "R-USD-1", devise: "USD" });
    await connecter("bkasongo");
    const t = await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Tshala", prenom: "Marie", naissance: "1990-02-01", pieceType: "Passeport", pieceNumero: "OP2", pieceExpire: "2031-01-01", adresse: "Matete" });
    await connecter("plumbala");
    const comptes = (await api.banqueOperations.lire()).comptes, cdf = comptes.find((x) => x.devise === "CDF")!.id, usd = comptes.find((x) => x.devise === "USD")!.id;
    const base = { date: "2026-11-05", tiersId: t.id, parts: 2, depot: 50000, compteBancaireId: cdf };
    await expect(api.banqueOperations.enregistrerAdhesion({ ...base, cle: cle() })).rejects.toThrow("visa");
    await connecter("jpmukendi"); await viserClient(t.id); await connecter("plumbala");
    await expect(api.banqueOperations.enregistrerAdhesion({ ...base, cle: cle(), parts: 0 })).rejects.toThrow("Au moins une part");
    await expect(api.banqueOperations.enregistrerAdhesion({ ...base, cle: cle(), depot: -1 })).rejects.toThrow("Premier dépôt invalide");
    await expect(api.banqueOperations.enregistrerAdhesion({ ...base, cle: cle(), compteBancaireId: usd })).rejects.toThrow("en CDF");
    const ap = await api.banqueOperations.apercuAdhesion(t.id, 2, 50000);
    expect(ap.numeroCompte.startsWith(t.numero)).toBe(true);
    expect(ap.total).toBe(2 * ap.valeurPart + 50000 + ap.frais.reduce((x, f) => x + f.montant, 0));
    const o = await api.banqueOperations.enregistrerAdhesion({ ...base, cle: cle() });
    expect([o.type, o.statut, o.montant, o.parts, o.premierDepot]).toEqual(["adhesion_banque", "saisie", ap.total, 2, 50000]);
    await expect(api.banqueOperations.enregistrerAdhesion({ ...base, cle: cle() })).rejects.toThrow("déjà en cours");
    expect((await api.tiers.comptes(t.id)).length).toBe(0);            // le compte s'ouvre à la validation, pas à la saisie
    await connecter("engalula");
    await expect(api.banqueOperations.enregistrerAdhesion({ ...base, cle: cle() })).rejects.toThrow("Droit manquant");
  });

  it("banques (S58) : banque client, compte de l'institution en 560 (PCCI), suppression contrôlée", async () => {
    await connecter("bkasongo");
    const b = { code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "Kinshasa, Gombe" };
    await expect(api.banques.enregistrerBanque(b)).rejects.toThrow("Droit manquant");
    await connecter("jpmukendi");
    await expect(api.banques.enregistrerBanque({ ...b, compteLiaison: "" })).rejects.toThrow("compte liaison");
    let l = await api.banques.enregistrerBanque(b);
    await expect(api.banques.enregistrerBanque(b)).rejects.toThrow("existe déjà");
    const bid = l.banques[0]!.id;
    const c = { banqueId: bid, compte: "56010001", numeroBancaire: "05100-01234567-89", devise: "USD", journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "" };
    await expect(api.banques.enregistrerCompte({ ...c, compte: "5701" })).rejects.toThrow("NOSTRI");
    l = await api.banques.enregistrerCompte(c);
    expect([l.comptes[0]!.libelle, l.comptes[0]!.intitule]).toEqual(["Rawbank USD", "Banque et autres intermédiaires financiers"]);
    await expect(api.banques.enregistrerCompte({ ...c, numeroBancaire: "AUTRE" })).rejects.toThrow("déjà attribué");
    await expect(api.banques.supprimerBanque(bid)).rejects.toThrow("comptes de l'institution");
    expect((await api.banques.supprimerCompte(l.comptes[0]!.id)).comptes).toEqual([]);
    expect((await api.banques.supprimerBanque(bid)).banques).toEqual([]);
  });

  it("adhésion : parts en 1030, premier dépôt en 330, après visa seulement", async () => {
    await connecter("bkasongo");
    const t = await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Tshala", postnom: "Muana", prenom: "Marie", naissance: "1990-02-01", pieceType: "Carte d'électeur", pieceNumero: "1-0412-0999", pieceExpire: "2031-01-01", adresse: "Matete" });
    const { j } = await journeeOuverte();
    const coupures: Comptage = { 5000: 2, 1000: 2 };
    await expect(api.guichet.adhesion({ cle: cle(), tiersId: t.id, parts: 1, depot: 800000, coupures })).rejects.toThrow("visa");
    await connecter("jpmukendi"); await viserClient(t.id); await connecter("engalula");
    // Frais d'adhésion (S16) : compte absent du plan, puis compte du plan
    await connecter("jpmukendi");
    const f = await api.parametrage.creerFrais({ typeOperation: "ADHESION", libelle: "Droit d'entrée", fondement: "droit_adhesion" });
    await api.parametrage.parametrerAdhesion({ fraisId: f.id, nature: "Montant", valeur: 200000, compte: "72890000", typesMembre: ["Physique"] });   // compte contrôlé dès le paramétrage (T16)
    await connecter("engalula");
    await expect(api.guichet.adhesion({ cle: cle(), tiersId: t.id, parts: 3, depot: 0, coupures: { 5000: 2, 1000: 2 } })).rejects.toThrow("billetage");
    await api.guichet.adhesion({ cle: cle(), tiersId: t.id, parts: 3, depot: 0, coupures: { 5000: 2, 1000: 4 } });
    expect(await api.tiers.parts(t.id)).toBe(3);
    expect((await api.tiers.comptes(t.id)).map((c) => c.devise)).toEqual(["CDF"]);
    expect(totalComptage(coupures)).toBe(1200000);
    expect(await api.tiers.adhesion(t.id)).toBe(j.date);   // S43 : date de l'adhésion encaissée (registre S43-2)
    await connecter("jpmukendi");   // S41 : frais figés après l'encaissement (registre S41-1, PCCI § 3.4)
    await expect(api.parametrage.modifierFraisClient(t.id, [{ fraisId: f.id, montant: 100000 }])).rejects.toThrow("déjà encaissée");
  });

  it("V018-1 : ouverture de compte gratuite ; à l'adhésion, seuls la part sociale et le droit d'adhésion d'une coopérative (Instr. BCC 37, art. 3 ; loi 002/2002, art. 22 ; registre T350), comme le serveur", async () => {
    await connecter("bkasongo");
    const t = await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Tshala", postnom: "Muana", prenom: "Marie", naissance: "1990-02-01", pieceType: "Carte d'électeur", pieceNumero: "1-0412-0998", pieceExpire: "2031-01-01", adresse: "Matete" });
    await journeeOuverte();
    await connecter("jpmukendi"); await viserClient(t.id);
    await expect(api.parametrage.creerFrais({ typeOperation: "ADHESION", libelle: "Frais d'ouverture", fondement: "autorisation_bcc", autorisationBcc: "BCC/DSIF/2026/040" }))
      .rejects.toThrow("Aucun frais à l'ouverture de compte : service gratuit sans condition (Instr. BCC 37, art. 3 ; annexe, point 1).");
    const f = await api.parametrage.creerFrais({ typeOperation: "ADHESION", libelle: "Droit d'entrée", fondement: "droit_adhesion" });
    await api.parametrage.parametrerAdhesion({ fraisId: f.id, nature: "Montant", valeur: 200000, compte: "72890000", typesMembre: ["Physique"] });
    // Un frais d'adhésion ancien, sans fondement, n'est plus encaissé
    const e = _etat(), ancien = Math.max(...e.frais.map((x) => x.id)) + 1;
    e.frais.push({ id: ancien, typeOperation: "ADHESION", libelle: "Carnet" });
    e.paramAdhesion.push({ id: Math.max(...e.paramAdhesion.map((x) => x.id)) + 1, fraisId: ancien, typeMembre: "Physique", nature: "Montant", valeur: 300000, compte: "72890000" });
    // Un frais d'adhésion ancien au fondement de la BCC, d'avant la règle : ni encaissé ni publié aux conditions de banque (Instr. BCC 40, art. 6)
    e.frais.push({ id: ancien + 1, typeOperation: "ADHESION", libelle: "Frais d'ouverture", fondement: "autorisation_bcc", autorisationBcc: "BCC/DSIF/2026/040" });
    e.paramAdhesion.push({ id: Math.max(...e.paramAdhesion.map((x) => x.id)) + 1, fraisId: ancien + 1, typeMembre: "Physique", nature: "Montant", valeur: 100000, compte: "72890000" });
    const publies = async () => new Set((await api.conditionsBanque.etat()).frais.filter((x) => x.operation === "ADHESION").map((x) => x.libelle));
    const p0 = await publies();
    expect([p0.has("Droit d'entrée"), p0.has("Carnet"), p0.has("Frais d'ouverture")]).toEqual([true, false, false]);
    expect((await api.parametrage.fraisLies(t.id)).map((x) => x.libelle)).toEqual(["Part sociale standard", "Droit d'entrée"]);
    await connecter("engalula");
    await api.guichet.adhesion({ cle: cle(), tiersId: t.id, parts: 3, depot: 0, coupures: { 5000: 2, 1000: 4 } });   // 12 000 de parts + 2 000 de droit d'adhésion
    // Dans une institution de microfinance, aucun frais ne se perçoit à l'adhésion
    _etat().institution.profil = "societe_microfinance";
    expect((await api.parametrage.fraisLies(1)).map((x) => x.libelle)).toEqual(["Part sociale standard"]);
    expect((await publies()).has("Droit d'entrée")).toBe(false);
  });

  it("profil IMF (S32) : pas de parts sociales (loi 11/020, art. 14 et 15) ; entreprise de micro-crédit sans épargne (art. 12)", async () => {
    await connecter("jpmukendi");
    const i = await api.societe.lire();
    await api.societe.enregistrer({ ...i.institution, typeBase: "societe_microfinance", ...autorisationBcc(91) });
    await connecter("bkasongo");
    const t = await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom: "Ilunga", postnom: "Kasa", prenom: "Rose", naissance: "1991-03-01", pieceType: "Carte d'électeur", pieceNumero: "1-0412-0888", pieceExpire: "2031-01-01", adresse: "Matete" });
    await journeeOuverte();
    await connecter("jpmukendi"); await viserClient(t.id); await connecter("engalula");
    await expect(api.guichet.adhesion({ cle: cle(), tiersId: t.id, parts: 2, depot: 0, coupures: {} })).rejects.toThrow("Pas de parts sociales");
    await api.guichet.adhesion({ cle: cle(), tiersId: t.id, parts: 0, depot: 500000, coupures: { 5000: 1 } });
    expect(await api.tiers.parts(t.id)).toBe(0);
    await expect(api.guichet.parts({ cle: cle(), tiersId: t.id, sens: "achat", nombre: 1, coupures: {} })).rejects.toThrow("Pas de parts sociales");
    await connecter("jpmukendi");
    await api.societe.enregistrer({ ...(await api.societe.lire()).institution, typeBase: "entreprise_microcredit", ...autorisationBcc(92) });
    const P = { numero: 7, code: "EPX", famille: "EPARGNE", libelle: "Epargne X", devise: "CDF", soldeMinimum: 0, nbMaxComptes: 1, operer: true, depotCheque: false, caution: false,
      nantissement: false, calculerInteret: false, soldeNegatif: false, repartitionGroupe: false, actif: true };
    await expect(api.produitsEpargne.enregistrer(P)).rejects.toThrow("micro-crédit ne collecte pas");
    await api.produitsEpargne.enregistrer({ ...P, famille: "BLOQUE", libelle: "Garantie" });
    await connecter("engalula");
    const cpt = (await api.tiers.comptes(1)).find((c) => c.devise === "CDF")!;
    await expect(api.guichet.depot({ cle: cle(), compteId: cpt.id, montant: 500000, coupures: { 5000: 1 } })).rejects.toThrow("micro-crédit ne collecte pas");
  });

  it("fermeture : bloquée tant qu'une caisse est ouverte, possible après l'arrêté validé", async () => {
    const { j, s } = await journeeOuverte();
    await api.guichet.depot({ cle: cle(), compteId: 4, montant: 2000000, coupures: { 20000: 1 } });
    await connecter("jpmukendi");
    await expect(api.journees.fermer(j.id)).rejects.toThrow("caisses arrêtées");
    await connecter("engalula");
    for (const d of ["CDF", "USD"] as const) await api.caisses.saisirBilletage(s.id, d, await api.caisses.theorique(s.id, d));
    await connecter("jpmukendi");
    for (const b of await api.caisses.aValider()) await api.caisses.validerBilletage(b.id);
    expect((await api.journees.fermer(j.id)).statut).toBe("fermee");
    await expect(api.guichet.depot({ cle: cle(), compteId: 4, montant: 2000000, coupures: { 20000: 1 } })).rejects.toThrow();
  });

  it("rapport des transactions (S13, p. 22) : par utilisateur sur la période", async () => {
    await journeeOuverte();
    for (let i = 0; i < 2; i++) await api.guichet.depot({ cle: cle(), compteId: 4, montant: 2000000, coupures: { 20000: 1 } });
    await connecter("jpmukendi");
    expect(await api.rapports.transactions("2026-11-05", "2026-11-05")).toEqual([{ utilisateur: "Esther Ngalula", operations: 2, annulations: 0, transactions: 2 }]);
    expect(await api.rapports.transactions("2026-11-06", "2026-11-30")).toEqual([]);
    await expect(api.rapports.transactions("", "2026-11-05")).rejects.toThrow("DU et AU");
  });

  it("Profession : champ libre, sans liste au paramétrage (décision du porteur, registre T140)", async () => {
    await connecter("jpmukendi");
    await expect(api.listes.lire("profession")).rejects.toThrow("Liste inconnue");
    await connecter("bkasongo");
    const p = { nom: "Lukaku", prenom: "Rose", naissance: "1992-02-02", lieuNaissance: "Kinshasa", sexe: "F" as const, profession: "Vulcanisateur",
      pays: "République démocratique du Congo", ville: "Kinshasa", quartier: "Kinsaku", rue: "", email: "", bp: "", telephoneFixe: "", telephone: "+243 810 000 222" };
    expect((await api.tiers.creerProspect(p)).profession).toBe("Vulcanisateur");
  });

  it("listes de Général (S14, S14a à S14n, p. 23 et 12) : obligatoires, code unique, Modifier, Supprimer logique, parent", async () => {
    await connecter("jpmukendi");
    let l = await api.listes.lire("secteur_activite");
    expect(l.lignes.map((x) => x.code).slice(0, 3)).toEqual(["S1", "S2", "S3"]);
    await expect(api.listes.enregistrer("secteur_activite", { code: "", libelle: "Pêche" })).rejects.toThrow("N° secteur");
    await expect(api.listes.enregistrer("secteur_activite", { code: "S1", libelle: "Pêche" })).rejects.toThrow("existe déjà");
    await connecter("bkasongo");
    await expect(api.listes.enregistrer("secteur_activite", { code: "S9", libelle: "Pêche" })).rejects.toThrow();
    await connecter("jpmukendi");
    l = await api.listes.enregistrer("secteur_activite", { code: "S9", libelle: "Peche" });
    const s9 = l.lignes.find((x) => x.code === "S9")!;
    l = await api.listes.enregistrer("secteur_activite", { code: "S9", libelle: "Pêche" }, s9.id);                 // Modifier (T01)
    expect(l.lignes.find((x) => x.id === s9.id)!.libelle).toBe("Pêche");
    // Type d'activité : le secteur est obligatoire ; un secteur utilisé ne se supprime pas (T02)
    await expect(api.listes.enregistrer("type_activite", { code: "A1", libelle: "Pisciculture" })).rejects.toThrow("Secteur d'activité");
    l = await api.listes.enregistrer("type_activite", { code: "A1", libelle: "Pisciculture", parentId: s9.id });
    expect(l.lignes[0]).toMatchObject({ code: "A1", parent: "Pêche" });
    await expect(api.listes.supprimer("secteur_activite", s9.id)).rejects.toThrow("Activité");
    await api.listes.supprimer("type_activite", l.lignes[0]!.id);
    l = await api.listes.supprimer("secteur_activite", s9.id);
    expect(l.lignes.some((x) => x.code === "S9")).toBe(false);
    await expect(api.listes.enregistrer("secteur_activite", { code: "S9", libelle: "Pêche" })).rejects.toThrow("existe déjà");   // supprimé logiquement
    // Type de guichet : deux valeurs, choisies dans l'écran Guichets, sans page de liste (plan d'allègement, point 2.10)
    expect((await api.guichets.lire()).types).toHaveLength(2);
  });

  it("référentiels du budget (S19, p. 27 à 30) : obligatoires, code unique, JJ/MM, Param Compte au plan, parents sans boucle, Supprimer", async () => {
    await connecter("jpmukendi");
    const tc = Object.fromEntries((await api.budget.lire("types_centre")).lignes.map((x) => [x.code as string, x]));
    expect(tc.DIR!.affichage.parentId).toBe("Direction Générale");
    await expect(api.budget.enregistrer("types_centre", { code: "", libelle: "" })).rejects.toThrow("Code, Libellé");
    await expect(api.budget.enregistrer("types_centre", { code: "AG", libelle: "Autre" })).rejects.toThrow("existe déjà");
    await expect(api.budget.enregistrer("types_centre", { code: "INST", libelle: "Institution", parentId: tc.SER!.id }, tc.INST!.id)).rejects.toThrow("ne peut pas");
    await expect(api.budget.enregistrer("centres", { code: "AGM", libelle: "Agence de Matete" })).rejects.toThrow("Type");
    const agm = (await api.budget.enregistrer("centres", { code: "AGM", libelle: "Agence de Matete", typeId: tc.SER!.id })).lignes.find((x) => x.code === "AGM")!;
    expect(agm.affichage.typeId).toBe("Service");
    await expect(api.budget.supprimer("types_centre", tc.SER!.id)).rejects.toThrow("Centres de coût");
    await expect(api.budget.enregistrer("types_budget", { code: "BX", libelle: "X", paramCompte: "6x" })).rejects.toThrow("Param Compte");
    await expect(api.budget.enregistrer("types_budget", { code: "BX", libelle: "X", paramCompte: "6*,99999*" })).rejects.toThrow("aucun compte");
    const tb = (await api.budget.enregistrer("types_budget", { code: "BX", libelle: "BUDGET X", paramCompte: " 6* , 70* " })).lignes;
    expect(tb.find((x) => x.code === "BX")!.paramCompte).toBe("6*,70*");
    await expect(api.budget.enregistrer("types_periode", { code: "BIM", libelle: "Bimestriel", dureeMois: "-2" })).rejects.toThrow("nombre entier");
    const bim = (await api.budget.enregistrer("types_periode", { code: "BIM", libelle: "Bimestriel", dureeMois: 2 })).lignes.find((x) => x.code === "BIM")!;
    expect([bim.dureeMois, bim.dureeJours]).toEqual([2, 0]);
    await expect(api.budget.enregistrer("periodes", { code: "B1", libelle: "1er bimestre", typeId: bim.id })).rejects.toThrow("Date Début, Date Fin");
    await expect(api.budget.enregistrer("periodes", { code: "B1", libelle: "1er bimestre", typeId: bim.id, debut: "30/02", fin: "28/02" })).rejects.toThrow("JJ/MM");
    await expect(api.budget.enregistrer("periodes", { code: "B1", libelle: "1er bimestre", typeId: bim.id, debut: "01/03", fin: "28/02" })).rejects.toThrow("précède");
    await api.budget.enregistrer("periodes", { code: "B1", libelle: "1er bimestre", typeId: bim.id, debut: "01/01", fin: "28/02" });
    await expect(api.budget.enregistrer("plans", { annee: 1990, code: "1990-PL", libelle: "Plan 1990" })).rejects.toThrow("Année inconnu");
    const p = (await api.budget.enregistrer("plans", { annee: 2026, code: "2026-PL", libelle: "PLAN BUDGETAIRE ANNEE 2026" })).lignes[0]!;
    expect(p.affichage.annee).toBe("2026");
    await expect(api.budget.enregistrer("lignes", { numero: "1", libelle: "Salaires", planId: p.id })).rejects.toThrow("Centre de coût");
    const li = (await api.budget.enregistrer("lignes", { numero: "1", libelle: "Salaires", planId: p.id, centreId: agm.id })).lignes[0]!;
    expect(li.affichage).toEqual({ numero: "1", libelle: "Salaires", planId: "PLAN BUDGETAIRE ANNEE 2026", centreId: "Agence de Matete", bailleurId: "" });
    await expect(api.budget.enregistrer("lignes", { numero: "1", libelle: "Autre", planId: p.id, centreId: agm.id })).rejects.toThrow("existe déjà");
    const bo = tb.find((x) => x.code === "BO")!.id;
    const o = (await api.budget.enregistrer("operations", { typeOperation: "DEPOT", typeBudgetId: bo })).lignes[0]!;
    expect([o.affichage.typeOperation, o.affichage.typeBudgetId]).toEqual(["DEPOT", "Budget des opérations"]);
    await expect(api.budget.enregistrer("operations", { typeOperation: "DEPOT", typeBudgetId: bo })).rejects.toThrow("existe déjà");
    await expect(api.budget.enregistrer("operations", { typeOperation: "PRET", typeBudgetId: bo })).rejects.toThrow("inconnu");
    await api.budget.supprimer("lignes", li.id);
    await api.budget.enregistrer("lignes", { numero: "1", libelle: "Salaires", planId: p.id, centreId: agm.id });   // numéro d'une ligne retirée : réutilisable
    expect((await api.budget.enregistrer("plans", { annee: 2026, code: "2026-PL", libelle: "PLAN 2026" }, p.id)).lignes[0]!.libelle).toBe("PLAN 2026");
  });

  it("référentiel crédit (S21, p. 32 à 36) : Degré selon l'Instr. BCC 003, Terme selon le PCCI, listes, zones de la fiche client", async () => {
    await connecter("jpmukendi");
    const l = await api.credit.lire("objets");
    expect(l.catalogue).toHaveLength(11);   // + Démarche de recouvrement (6.17)
    expect(l.lignes.map((x) => x.libelle)).toEqual(expect.arrayContaining(["Prêt à la consommation", "Prêt commercial", "Crédit de trésorerie", "Prêt d'investissement"]));   // Instr. BCC 38, art. 6
    expect((await api.credit.lire("degres")).lignes.map((x) => [x.debut, x.fin, x.taux])).toEqual([[0, 0, 0], [1, 30, 5], [31, 60, 25], [61, 90, 50], [91, 180, 75], [181, 365, 100], [366, 999999, 100]]);
    await expect(api.credit.enregistrer("degres", { libelle: "X" })).rejects.toThrow("ne se modifie pas");
    expect((await api.credit.lire("termes")).lignes.map((x) => [x.libelle, x.debut, x.fin])).toEqual([["Court terme", 1, 12], ["Moyen terme", 13, 60], ["Long terme", 61, 9999]]);
    expect((await api.credit.lire("periodicites")).lignes).toHaveLength(8);
    await api.credit.enregistrer("objets", { libelle: "Achat de filets" });
    await expect(api.credit.enregistrer("objets", { libelle: "achat de FILETS" })).rejects.toThrow("existe déjà");
    await expect(api.credit.enregistrer("cycles", { code: "C01", libelle: "X" })).rejects.toThrow("existe déjà");
    const ag = (await api.credit.lire("zones")).options.agenceId![0]!.id;
    await expect(api.credit.enregistrer("zones", { code: "Z02", nom: "Lemba", agenceId: ag })).rejects.toThrow("Description");
    await expect(api.credit.enregistrer("zones", { code: "Z02", nom: "matete", description: "x", agenceId: ag })).rejects.toThrow("existe déjà");
    await api.credit.enregistrer("zones", { code: "Z02", nom: "Lemba", description: "Commune de Lemba", agenceId: ag });
    expect((await api.referentiel.contexte()).zones).toContain("Lemba");                 // la zone de la fiche client (registre S21-4)
    const ta = (await api.credit.lire("types_assurance")).lignes[0]!;
    await expect(api.credit.enregistrer("assureurs", { nom: "Assureur A", typeAssuranceId: ta.id, compte: "99999" })).rejects.toThrow("n'existe pas");
    await expect(api.credit.enregistrer("assureurs", { nom: "Assureur A", typeAssuranceId: ta.id, email: "x" })).rejects.toThrow("email invalide");
    await api.credit.enregistrer("assureurs", { nom: "Assureur A", typeAssuranceId: ta.id, portable: "+243 810 000 222" });
    const us = (await api.credit.lire("gestionnaires")).options.utilisateurId!;
    await expect(api.credit.enregistrer("gestionnaires", { code: "1-AA", nom: "Agent A", montantDe: 500, montantA: 100 })).rejects.toThrow("borne haute");
    const g = (await api.credit.enregistrer("gestionnaires", { code: "1-AA", nom: "Agent A", utilisateurId: us[0]!.id, montantDe: 100, montantA: 500, enActivite: true })).lignes[0]!;
    expect(g.affichage.enActivite).toBe("OUI");
    expect(await api.credit.portefeuille(g.id)).toEqual([]);
  });

  it("agents d'agence (S33, p. 43) : une liste, rôles cochés, utilisateur lié (plan 2.20) ; choisis par le prospect (S45)", async () => {
    await connecter("jpmukendi");
    expect((await api.agents.lire()).agents).toEqual([]);
    const P = { nom: "Kabeya", prenom: "Sarah", sexe: "F" as const, portable: "+243 810 000 111" };
    await expect(api.agents.enregistrer({})).rejects.toThrow("Nom, Prénom, Sexe, Rôles");
    await expect(api.agents.enregistrer(P)).rejects.toThrow("Rôles");
    const us = (await api.agents.lire()).utilisateurs[0]!.id;
    await api.agents.enregistrer({ ...P, gestionnaire: true, agenceId: 1, utilisateurId: us });
    await expect(api.agents.enregistrer({ ...P, nom: "Autre", commercial: true, utilisateurId: us })).rejects.toThrow("déjà lié");
    const s = (await api.agents.enregistrer({ ...P, nom: "Mbuyi", sensibilisateur: true, commercial: true })).agents.find((x) => x.nom === "Mbuyi")!;
    const c = (await api.agents.enregistrer({ ...P, nom: "Tshala", commercial: true })).agents.find((x) => x.nom === "Tshala")!;
    const ctx = await api.referentiel.contexte();
    expect([ctx.sensibilisateurs.map((x) => x.nom), ctx.commerciaux.map((x) => x.nom)]).toEqual([["Mbuyi Sarah"], ["Mbuyi Sarah", "Tshala Sarah"]]);
    await connecter("bkasongo");
    const pr = { nom: "Ilunga", prenom: "Marc", naissance: "1988-01-01", lieuNaissance: "Kinshasa", sexe: "M" as const, profession: "", pays: "République démocratique du Congo",
      ville: "Kinshasa", quartier: "Kinsaku", rue: "", email: "", bp: "", telephoneFixe: "", telephone: "+243 810 000 333" };
    await expect(api.tiers.creerProspect({ ...pr, sensibilisateurId: c.id })).rejects.toThrow("Sensibilisateur inconnu");
    const t = await api.tiers.creerProspect({ ...pr, sensibilisateurId: s.id, commercialId: c.id });
    expect([t.sensibilisateurId, t.commercialId]).toEqual([s.id, c.id]);
    await connecter("jpmukendi");
    await expect(api.agents.enregistrer({ ...P, nom: "Tshala", gestionnaire: true }, c.id)).rejects.toThrow("comme commercial");
    await expect(api.agents.supprimer(c.id)).rejects.toThrow("Des clients");
  });

  it("journées de travail et jours fériés (S34, p. 44) : cases par agence ; jours fériés variables dans leur exercice", async () => {
    await connecter("bkasongo");
    await expect(api.jours.enregistrerJournees({ agenceId: 1, jours: Array(7).fill(true) })).rejects.toThrow();
    await connecter("jpmukendi");
    const l = await api.jours.lire();
    expect([l.agences[0]!.jours, l.feries.length, l.exercices.includes(2026)]).toEqual([Array(7).fill(true), 20, true]);   // jours fériés légaux de 2025 et 2026 (ordonnance 23-042, art. 1)
    expect(l.feries.find((f) => f.description === "Journée des Martyrs de l'indépendance" && f.exercice === 2026)!.date).toBe("2026-01-03");   // dimanche 4 janvier : pris le jour précédent (art. 2)
    const S = [false, true, true, true, true, true, true];
    await expect(api.jours.enregistrerJournees({ jours: S })).rejects.toThrow("Agence");
    expect((await api.jours.enregistrerJournees({ agenceId: 1, jours: S })).agences[0]!.jours).toEqual(S);
    const F = { date: "2026-06-30", description: "Fête de l'indépendance", exercice: 2026 };
    await expect(api.jours.enregistrerFeries({ feries: [F] })).rejects.toThrow("Institution");
    await expect(api.jours.enregistrerFeries({ institutionId: 1, feries: [{ ...F, date: "2025-06-30" }] })).rejects.toThrow("pas dans l'exercice 2026");
    await expect(api.jours.enregistrerFeries({ institutionId: 1, feries: [F, F] })).rejects.toThrow("deux fois");
    expect((await api.jours.enregistrerFeries({ institutionId: 1, feries: [F] })).feries).toEqual([F]);
    await api.jours.enregistrerFeries({ institutionId: 1, feries: [F, { date: "2026-12-25", description: "Noël", exercice: 2026 }] });
    await expect(api.journees.ouvrir("2026-12-25")).rejects.toThrow("férié : Noël");
    await expect(api.journees.ouvrir("2026-11-08")).rejects.toThrow("dimanche");
  });

  it("devises, types de monnaie, monnaies (S35, p. 45 et 46) : franc congolais FC et cent centimes ; code de trois lettres ; valeur dans la subdivision", async () => {
    await connecter("jpmukendi");
    const l = await api.devises.lire();
    expect(l.devises.find((d) => d.code === "CDF")).toEqual({ code: "CDF", libelle: "Franc congolais", unite: "FC", subdivision: 100 });
    expect(l.monnaies.some((m) => m.devise === "CDF" && m.valeur === 500 && m.libelle === "Billet de 500")).toBe(true);
    const E = { libelle: "Euro", code: "eur", unite: "€", subdivision: 100 };
    await expect(api.devises.enregistrerDevise({})).rejects.toThrow("Devise, Code");
    await expect(api.devises.enregistrerDevise({ ...E, code: "E" })).rejects.toThrow("trois lettres");
    await expect(api.devises.enregistrerDevise({ ...E, subdivision: 3 })).rejects.toThrow("divise 100");
    await expect(api.devises.enregistrerDevise({ libelle: "Franc congolais", code: "CDF", unite: "F", subdivision: 100 }, "CDF")).rejects.toThrow("D.-L. 080/1998");
    expect((await api.devises.enregistrerDevise(E)).devises.map((d) => d.code)).toContain("EUR");
    await expect(api.devises.enregistrerDevise({ ...E, code: "EUA" }, "EUR")).rejects.toThrow("ne se modifie pas");
    await expect(api.devises.enregistrerType({ libelle: "billet de 500" })).rejects.toThrow("existe déjà");
    const t = (await api.devises.enregistrerType({ libelle: "Pièce de 50 centimes" })).types.at(-1)!;
    await expect(api.devises.enregistrerMonnaie({})).rejects.toThrow("Valeur fiduciaire, Billet ou pièce, Devise");
    await expect(api.devises.enregistrerMonnaie({ valeur: "0.505", typeId: t.id, devise: "CDF" })).rejects.toThrow("deux décimales");
    await expect(api.devises.enregistrerMonnaie({ valeur: 500, typeId: t.id, devise: "CDF" })).rejects.toThrow("existe déjà");
    expect((await api.devises.enregistrerMonnaie({ valeur: "0,50", typeId: t.id, devise: "CDF" })).monnaies).toContainEqual({ devise: "CDF", valeur: 0.5, typeId: t.id, libelle: "Pièce de 50 centimes" });
  });

  it("une devise créée sert partout (S35, demande du porteur) : guichets, comptes bancaires, cours du jour (PCCI § 7.1)", async () => {
    await connecter("jpmukendi");
    await api.devises.enregistrerDevise({ libelle: "Euro", code: "EUR", unite: "€", subdivision: 100 });
    const t = (await api.devises.enregistrerType({ libelle: "Billet de 50 euros" })).types.at(-1)!;
    await api.devises.enregistrerMonnaie({ valeur: 50, typeId: t.id, devise: "EUR" });
    await expect(api.devises.enregistrerCours({})).rejects.toThrow("Devise, Date, Cours");
    await expect(api.devises.enregistrerCours({ devise: "CDF", jour: "2026-11-05", cours: 1 })).rejects.toThrow("monnaie de tenue");
    expect((await api.devises.enregistrerCours({ devise: "EUR", jour: "2026-11-04", cours: "3100,5" })).cours).toContainEqual({ devise: "EUR", jour: "2026-11-04", cours: 3100.5 });
    const ctx = await api.referentiel.contexte();
    expect([ctx.cours.EUR, ctx.monnaies.EUR]).toEqual([3100.5, [{ valeur: 50, libelle: "Billet de 50 euros" }]]);
    const g = await api.guichets.lire();
    expect(g.devises).toEqual(["CDF", "EUR", "USD"]);
    expect((await api.banques.lire()).devises).toContain("EUR");
  });

  it("facture (S36, p. 46) : éléments (compte au plan, taux de 0 à 100, Désactiver, Supprimer) ; types de commande", async () => {
    await connecter("jpmukendi");
    const E = { libelle: "TVA", compte: "43200000", taux: "16", tauxA: "", tauxNA: "", retenue: false };
    await expect(api.facture.enregistrerElement({})).rejects.toThrow("Libellé, Compte");
    await expect(api.facture.enregistrerElement({ ...E, compte: "4329999" })).rejects.toThrow("plan de comptes");
    await expect(api.facture.enregistrerElement({ ...E, taux: "120" })).rejects.toThrow("0 à 100");
    const e = (await api.facture.enregistrerElement(E)).elements[0]!;
    expect([e.libelle, e.taux, e.tauxA, e.retenue, e.actif]).toEqual(["TVA", 16, 0, false, true]);
    await expect(api.facture.enregistrerElement({ ...E, libelle: "tva" })).rejects.toThrow("existe déjà");
    expect((await api.facture.activerElement(e.id, false)).elements[0]!.actif).toBe(false);
    expect((await api.facture.supprimerElement(e.id)).elements).toEqual([]);
    const t = (await api.facture.enregistrerType({ code: "acha_m", libelle: "Achat de matériel" })).types[0]!;
    expect([t.code, t.libelle]).toEqual(["ACHA_M", "Achat de matériel"]);
    await expect(api.facture.enregistrerType({ code: "ACHA_M", libelle: "Autre" })).rejects.toThrow("existe déjà");
  });

  it("profils (S03, p. 15) : Nom Droit obligatoire, unique ; Modifier, Supprimer refusé tant qu'un utilisateur le porte", async () => {
    await connecter("gmbuyi");
    const l = (await api.profils.lire()).profils;
    expect(l.map((p) => p.nom)).toEqual(["ADMINISTRATEUR SÉCURITÉ", "AGENT DE CRÉDIT", "AGENT DE RECOUVREMENT", "AUDITEUR", "CAISSIER", "CHEF COMPTABLE", "CHEF D'AGENCE", "COMPTABLE", "CONFORMITÉ", "CONTRÔLE PERMANENT", "GESTION DES RISQUES",
      "RESPONSABLE ADMINISTRATIF ET FINANCIER", "RESPONSABLE DES OPÉRATIONS"]);   // registre T203 ; plan 8.9
    await expect(api.profils.enregistrer({ nom: " " })).rejects.toThrow("Nom Droit");
    await expect(api.profils.enregistrer({ nom: "caissier" })).rejects.toThrow("existe déjà");
    await expect(api.profils.enregistrer({ nom: "auditeur" })).rejects.toThrow("existe déjà");   // profil de départ en lecture seule (registre T209)
    const a = (await api.profils.enregistrer({ nom: "CONTRÔLE INTERNE", description: "PROFIL DU CONTRÔLE INTERNE" })).profils.find((p) => p.nom === "CONTRÔLE INTERNE")!;
    await expect(api.profils.supprimer(l.find((p) => p.nom === "CAISSIER")!.id)).rejects.toThrow("Des utilisateurs");
    expect((await api.profils.enregistrer({ nom: "CONTRÔLES INTERNES", description: "" }, a.id)).profils.some((p) => p.nom === "CONTRÔLES INTERNES")).toBe(true);
    expect((await api.profils.supprimer(a.id)).profils.some((p) => p.id === a.id)).toBe(false);
  });

  it("droits (S04, p. 15 et 16) : droits du profil, une tâche par écran ; chaque écriture exige le droit de sa tâche", async () => {
    await connecter("gmbuyi");
    const pr = Object.fromEntries((await api.droits.lire()).profils.map((p) => [p.nom, p.id]));
    const chef = pr["CHEF D'AGENCE"]!;
    const l = await api.droits.lire(chef);
    expect([l.octroyes.includes("S16"), l.octroyes.includes("S04"), l.octroyes.includes("S102")]).toEqual([true, false, false]);
    expect((await api.session.courante())!.droits).toEqual(["S03", "S04", "S05", "S06", "S07", "SA01", "SA02"]);
    await expect(api.droits.enregistrer(chef, { droits: ["S99X"] })).rejects.toThrow("Droit inconnu");
    await expect(api.droits.enregistrer(chef, { droits: [...l.octroyes, "S04"] })).rejects.toThrow("Instr. BCC 008, art. 16");   // registre T29
    await api.droits.enregistrer(chef, { droits: l.octroyes.filter((c) => c !== "S16") });
    await connecter("jpmukendi");
    await expect(api.parametrage.creerFrais({ typeOperation: "DEPOT", libelle: "X" })).rejects.toThrow("Frais et opérations");
    await connecter("gmbuyi");
    await api.droits.enregistrer(chef, { droits: l.octroyes });
    await connecter("bkasongo");
    await expect(api.droits.enregistrer(chef, { droits: [] })).rejects.toThrow("Droit manquant");
  });

  it("utilisateurs (S05, p. 16 et 17) : champs marqués *, confirmation, nom utilisateur unique, modification sans mot de passe", async () => {
    await connecter("gmbuyi");
    const U = { nom: "Mbala Joseph", agenceId: 1, login: "jmbala", motDePasse: "secret-1", confirmation: "secret-1", portable: "+243 810 000 444" };
    await expect(api.comptesUtilisateurs.enregistrer({})).rejects.toThrow("Nom et prénoms, Agence, Identifiant de connexion, Mot de passe, Confirmation, Portable");
    await expect(api.comptesUtilisateurs.enregistrer({ ...U, confirmation: "x" })).rejects.toThrow("différente");
    await expect(api.comptesUtilisateurs.enregistrer({ ...U, login: "JPMUKENDI" })).rejects.toThrow("existe déjà");
    const x = (await api.comptesUtilisateurs.enregistrer(U)).utilisateurs.find((v) => v.login === "jmbala")!;
    expect([x.nom, x.agence, x.portable]).toEqual(["Mbala Joseph", "Matete", "+243 810 000 444"]);
    expect((await api.comptesUtilisateurs.enregistrer({ ...U, motDePasse: "", confirmation: "", portable: "1" }, x.id)).utilisateurs.find((v) => v.id === x.id)!.portable).toBe("1");
    await connecter("bkasongo");
    await expect(api.comptesUtilisateurs.enregistrer(U)).rejects.toThrow("Droit manquant");
  });

  it("profils des utilisateurs (S06, p. 17) : un profil par utilisateur, modules liés, historique, pas pour soi-même ; droits du profil", async () => {
    await connecter("gmbuyi");
    await api.comptesUtilisateurs.enregistrer({ nom: "Mbala Joseph", agenceId: 1, login: "jmbala", motDePasse: "secret-1", confirmation: "secret-1", portable: "1" });
    const l = await api.profilsUtilisateurs.lire();
    const x = l.utilisateurs.find((v) => v.login === "jmbala")!, moi = l.utilisateurs.find((v) => v.login === "gmbuyi")!;
    const caissier = l.profils.find((p) => p.nom === "CAISSIER")!;
    expect(caissier.modules).toEqual(["Exofina"]);
    await expect(api.profilsUtilisateurs.enregistrer({})).rejects.toThrow("Nom et prénoms, Choix du profil");
    await expect(api.profilsUtilisateurs.enregistrer({ utilisateurId: moi.id, profilId: caissier.id })).rejects.toThrow("propre profil");
    const r = await api.profilsUtilisateurs.enregistrer({ utilisateurId: x.id, profilId: caissier.id });
    expect([r.profilId, r.historique[0]!.profil, r.historique[0]!.attribuePar]).toEqual([caissier.id, "CAISSIER", "Grâce Mbuyi"]);
    await expect(api.profilsUtilisateurs.enregistrer({ utilisateurId: x.id, profilId: caissier.id })).rejects.toThrow("déjà ce profil");
    await expect(api.profils.supprimer(caissier.id)).rejects.toThrow("Des utilisateurs");
    await connecter("jmbala");
    const s = (await api.session.courante())!;
    expect([s.roles, s.droits.includes("S74")]).toEqual([["caissier"], true]);
  });

  it("connexions (S07, p. 18) : connecté et machine, déconnexion d'un autre utilisateur seulement", async () => {
    await connecter("gmbuyi");
    const l = (await api.connexions.lire()).utilisateurs;
    const moi = l.find((x) => x.login === "gmbuyi")!, e = l.find((x) => x.login === "engalula")!;
    expect([moi.connecte, moi.machine, e.connecte]).toEqual([true, "ce navigateur", false]);
    await expect(api.connexions.deconnecter(moi.id)).rejects.toThrow("bouton de sortie");
    await expect(api.connexions.deconnecter(e.id)).rejects.toThrow("pas connecté");
    await connecter("engalula");
    await expect(api.connexions.deconnecter(moi.id)).rejects.toThrow("Droit manquant");
  });

  it("info société (S32, p. 42) : obligatoires, Type base, localisation, hors bilan classe 0, logo ; agences", async () => {
    await connecter("jpmukendi");
    const l = await api.societe.lire();
    const i = l.institution;
    expect([i.code, i.denomination, i.typeBase, i.journeeMax, i.commune, i.quartier]).toEqual(["CTJ", "COOPEC Tujenge", "coopec", 1, "Matete", "Kinsaku"]);
    await expect(api.societe.enregistrer({ ...i, commune: "Lemba" })).rejects.toThrow("commune");   // Kinsaku est un quartier de Matete
    await expect(api.societe.enregistrer({ ...i, code: "", denomination: "" })).rejects.toThrow("Code Institution, Dénomination");
    await expect(api.societe.enregistrer({ ...i, quartier: "Gombe" })).rejects.toThrow("inconnu");
    await expect(api.societe.enregistrer({ ...i, compteHorsBilan1: "57000000" })).rejects.toThrow("classe 0");
    await expect(api.societe.enregistrer({ ...i, logo: "data:text/html;base64,AAAA" })).rejects.toThrow("PNG ou JPEG");
    const r = await api.societe.enregistrer({ ...i, directeur: "J.-P. Mukendi", journeeMax: 2, logo: "data:image/png;base64,iVBORw0KGgo=", nrc: "KIN/1234", agrement: "A-77" });
    expect([r.institution.directeur, r.institution.journeeMax, r.institution.nrc]).toEqual(["J.-P. Mukendi", 2, "KIN/1234"]);
    // En-tête des états financiers (PCCI 14.1) : le contexte porte la dénomination, le sigle, le n° d'agrément et le NRC
    const ci = (await api.referentiel.contexte()).institution;
    expect([ci.nom, ci.sigle, ci.numeroAgrement, ci.nrc]).toEqual([i.denomination, i.code, "A-77", "KIN/1234"]);
    await expect(api.societe.enregistrerAgence({ code: "0412", nom: "Autre" })).rejects.toThrow("existe déjà");
    await expect(api.societe.enregistrerAgence({ code: "0413", nom: "Lemba", ...ADRESSE_KIN })).rejects.toThrow("Autorisation préalable");   // A3 : Instr. BCC 41, art. 35
    // Fuseau horaire de l'agence (plan d'allègement, point 11.4 ; registre T153) : Kinshasa ou Lubumbashi
    const lemba = { code: "0413", nom: "Lemba", autorisationReference: "BCC/DSIF/2026/41", autorisationLe: "2026-10-01", ...ADRESSE_KIN };
    await expect(api.societe.enregistrerAgence({ ...lemba, fuseau: "Europe/Paris" })).rejects.toThrow("fuseau horaire");
    const n = (await api.societe.enregistrerAgence({ ...lemba, fuseau: "Africa/Lubumbashi" })).agences.find((a) => a.code === "0413")!;
    expect(n.fuseau).toBe("Africa/Lubumbashi");
    await expect(api.societe.supprimerAgence(1)).rejects.toThrow("clients");
    await expect(api.societe.supprimerAgence(n.id)).rejects.toThrow("Fermeture de l'agence");   // Instr. BCC 41, art. 35 (T273)
    expect((await api.societe.supprimerAgence(n.id, { autorisationReference: "BCC/D.150/0413", autorisationLe: "2026-11-05" })).agences.some((a) => a.code === "0413")).toBe(false);
  });

  it("COOPEC : province du siège et adresse de l'agence jusqu'au quartier ; une société de microfinance n'y est pas tenue (Instr. BCC 41, art. 66 ; registre T375), comme le serveur", async () => {
    await connecter("jpmukendi");
    const i = (await api.societe.lire()).institution;
    expect(i.province).toBe("Kinshasa");
    await expect(api.societe.enregistrer({ ...i, province: "" })).rejects.toThrow("À remplir : Province.");
    const agence = { code: "0414", nom: "Limete", autorisationReference: "BCC/DSIF/2026/42", autorisationLe: "2026-10-01", fuseau: "Africa/Kinshasa" };
    await expect(api.societe.enregistrerAgence(agence)).rejects.toThrow("Adresse de l'agence : à remplir : province, ville ou territoire, commune, secteur ou chefferie, quartier ou groupement.");
    await expect(api.societe.enregistrerAgence({ ...agence, province: "Kinshasa", ville: "Kinshasa" })).rejects.toThrow("Adresse de l'agence : à remplir : commune, secteur ou chefferie, quartier ou groupement.");
    expect((await api.societe.enregistrerAgence({ ...agence, ...ADRESSE_KIN })).agences.find((a) => a.code === "0414")!.province).toBe("Kinshasa");
    _etat().institution.profil = "societe_microfinance";
    expect((await api.societe.enregistrerAgence({ ...agence, code: "0415", nom: "Ngaba" })).agences.find((a) => a.code === "0415")!.province).toBe("");
  });

  it("dissolution volontaire : autorisation préalable de la BCC, puis la mention « en phase de dissolution » suit l'agrément (Instr. BCC 41, art. 5, 60 et 61 ; registre T376), comme le serveur", async () => {
    await connecter("jpmukendi");
    let i = (await api.societe.lire()).institution;
    expect([i.enDissolution, (await api.impressions.entete()).dissolution]).toEqual([false, false]);
    // Sans N° Agrément, la mention figure seule sur les documents (Instr. BCC 41, art. 61, al. 2)
    i = (await api.societe.enregistrer({ ...i, agrement: "", enDissolution: true, ...autorisationBcc(92) })).institution;
    const sans = await api.impressions.entete();
    expect([sans.agrement, sans.dissolution, mentionAgrement(sans)]).toEqual(["", true, "En phase de dissolution"]);
    expect([mentionAgrement({ agrement: "A-77", dissolution: true }), mentionAgrement({ agrement: "A-77" }), mentionAgrement({ agrement: "" })])
      .toEqual(["Agrément BCC n° A-77, en phase de dissolution", "Agrément BCC n° A-77", ""]);
    _etat().institution.enDissolution = false;
    i = (await api.societe.enregistrer({ ...i, enDissolution: false, agrement: "A-77" })).institution;
    await expect(api.societe.enregistrer({ ...i, enDissolution: true })).rejects.toThrow("Dissolution volontaire : autorisation préalable de la BCC, référence et date (Instr. BCC 41, art. 4, 5, 31 et 61).");
    expect((await api.societe.lire()).institution.enDissolution).toBe(false);
    expect((await api.societe.enregistrer({ ...i, enDissolution: true, ...autorisationBcc(93) })).institution.enDissolution).toBe(true);
    // La mention : en-tête des documents, contexte des écrans (états financiers), balance remise à la faîtière
    expect((await api.impressions.entete()).dissolution).toBe(true);
    expect((await api.referentiel.contexte()).institution.enDissolution).toBe(true);
    await connecter("plumbala");
    expect((await api.consolidation.exporter({ au: "2026-11-05" })).contenu.split("\r\n")[1]).toBe("Institution;CTJ;COOPEC Tujenge;A-77 (en phase de dissolution)");
  });

  it("opérations diverses (S31, p. 42) : obligatoires, compte du plan ouvert et saisissable hors caisse, INACTIF au lieu de supprimer", async () => {
    await connecter("jpmukendi");
    expect((await api.edDivers.lire()).operations).toEqual([]);
    const O = { sens: "PRODUIT", compte: "77900000", statut: "ACTIF", libelle: "Vente de livret d'épargne" };
    await expect(api.edDivers.enregistrer({})).rejects.toThrow("Type Opération, Compte, Statut, Libellé opération");
    await expect(api.edDivers.enregistrer({ ...O, compte: "6" })).rejects.toThrow("classe");
    await expect(api.edDivers.enregistrer({ ...O, compte: "57000000" })).rejects.toThrow("caisse");
    const o = (await api.edDivers.enregistrer(O)).operations[0]!;
    await expect(api.edDivers.enregistrer({ ...O, libelle: "vente de livret d'épargne" })).rejects.toThrow("existe déjà");
    await api.edDivers.enregistrer({ ...O, sens: "CHARGE", compte: "67100000" });
    expect((await api.edDivers.enregistrer({ ...O, statut: "INACTIF" }, o.id)).operations[0]!.statut).toBe("INACTIF");
  });

  it("journaux (S30, p. 41 et 42) : obligatoires, Détail journal dans l'exercice, journal qui a servi figé, journal inactif sans écriture", async () => {
    await connecter("jpmukendi");
    const l = await api.journaux.lire();
    expect([l.exercice, l.journaux.map((j) => j.code)]).toEqual([2026, ["AN", "BQ", "CA", "OD"]]);
    const ca = l.journaux.find((j) => j.code === "CA")!;
    expect([ca.typeLibelle, ca.actif, ca.detail]).toEqual(["Journal de Caisse", true, true]);
    await expect(api.journaux.enregistrer({})).rejects.toThrow("Type Journal, Libellé, Code");
    await expect(api.journaux.enregistrer({ type: "caisse", libelle: "Autre", code: "ca" })).rejects.toThrow("existe déjà");
    const od = (await api.journaux.enregistrer({ type: "operations_diverses", libelle: "Opérations diverses 2", code: "O2", actif: true, detail: true })).journaux.find((j) => j.code === "O2")!;
    expect([od.detail, od.typeLibelle]).toEqual([true, "Journal des Opérations diverses"]);
    await api.journaux.supprimer(od.id);
    await expect(api.journaux.enregistrer({ type: "banque", libelle: "Caisse", code: "CA", actif: true, detail: true }, ca.id)).rejects.toThrow("ne se changent plus");
    await expect(api.journaux.supprimer(ca.id)).rejects.toThrow("ne se supprime pas");
  });

  it("numéro de pièce (S29, p. 41) : exercice puis positions, Institution si cochée, compteur du journal dans l'exercice sans trou", async () => {
    await connecter("jpmukendi");
    const l = await api.numerotation.lirePiece();
    expect([l.regle, l.exercice, l.exemple.JOURNAL]).toEqual([null, 2026, "CA"]);
    expect(composerPiece(null, { EXERCICE: 2026, INSTITUTION: "CTJ", AGENCE: "0412", JOURNAL: "CA", COMPTEUR: 1 })).toBe("2026-0412-CA-000001");
    await expect(api.numerotation.enregistrerPiece({ positions: {} })).rejects.toThrow("Institution");
    await expect(api.numerotation.enregistrerPiece({ institutionId: 1, institution: false, positions: { AGENCE: 1, JOURNAL: 1, COMPTEUR: 2 } })).rejects.toThrow("même position");
    await expect(api.numerotation.enregistrerPiece({ institutionId: 1, institution: false, positions: { AGENCE: 1, JOURNAL: 2 } })).rejects.toThrow("Position compteur");
    const r = await api.numerotation.enregistrerPiece({ institutionId: 1, institution: true, positions: { INSTITUTION: 1, AGENCE: 2, JOURNAL: 4, COMPTEUR: 3 } });
    expect(composerPiece(r.regle, { ...r.exemple, COMPTEUR: 2 })).toBe("2026-CTJ-0412-000002-CA");
  });

  it("paramétrage des produits épargne (S28, p. 41) : compte lié de dépôts, types clients de S14g, compte figé quand des comptes sont ouverts", async () => {
    await connecter("jpmukendi");
    const l = await api.parametrageEpargne.lire();
    expect(l.onglets.map((o) => [o.onglet, o.compte])).toEqual([["Epargne", "330"], ["Courant", "331"], ["DAT", "340"], ["Bloqué", "334"]]);
    expect(l.typesClient.map((x) => x.libelle)).toEqual(["Client"]);   // S14g de la démonstration (registre S37-2)
    const tc = l.typesClient[0]!;   // le type client n'a qu'une valeur et n'a plus de page (plan d'allègement, point 2.3)
    const eav = l.produits.find((p) => p.code === "EAV-CDF")!;
    await expect(api.parametrageEpargne.enregistrer({ onglet: "Epargne" })).rejects.toThrow("Produit");
    await expect(api.parametrageEpargne.enregistrer({ onglet: "Epargne", produitId: eav.id, compteLie: "570" })).rejects.toThrow("comptes 33 à 35");
    await expect(api.parametrageEpargne.enregistrer({ onglet: "Epargne", produitId: eav.id, compteLie: "330", typesClient: [999] })).rejects.toThrow("Type client inconnu");
    const p = (await api.parametrageEpargne.enregistrer({ onglet: "Epargne", produitId: eav.id, compteLie: "330", typesClient: [tc.id] })).produits.find((x) => x.code === "EAV-CDF")!;
    expect([p.categorie, p.compteLie, p.typesClient]).toEqual(["Epargne", "330", [tc.id]]);
  });

  it("produit épargne (S27, p. 40) : champs et options de la capture, codes et numéros uniques, produit avec comptes figé", async () => {
    await connecter("jpmukendi");
    const l = await api.produitsEpargne.lire();
    expect([l.familles, l.produits.map((p) => p.code).sort()]).toEqual([["EPARGNE", "BLOQUE", "TONTINE"], ["EAV-CDF", "EAV-USD"]]);
    const P = { numero: 5, code: "G", famille: "BLOQUE", libelle: "Epargne De Garantie", devise: "CDF", soldeMinimum: 0, nbMaxComptes: 1, operer: true, depotCheque: false,
      caution: false, nantissement: true, calculerInteret: false, soldeNegatif: false, repartitionGroupe: false };
    await expect(api.produitsEpargne.enregistrer({ ...P, depotCheque: null })).rejects.toThrow("Dépôt de chèque");
    await expect(api.produitsEpargne.enregistrer({ ...P, famille: "DAT" })).rejects.toThrow("Famille produit inconnue");
    await expect(api.produitsEpargne.enregistrer({ ...P, numero: 120 })).rejects.toThrow("de 1 à 99");
    await expect(api.produitsEpargne.enregistrer({ ...P, code: "eav-cdf" })).rejects.toThrow("Code produit existe");
    await expect(api.produitsEpargne.enregistrer({ ...P, numero: 2 })).rejects.toThrow("N° Produit existe");
    const g = (await api.produitsEpargne.enregistrer(P)).produits.find((p) => p.code === "G")!;
    expect([g.famille, g.nantissement, g.tenueCompte, g.actif]).toEqual(["BLOQUE", true, null, false]);
    expect((await api.referentiel.contexte()).produits.some((p) => p.code === "G")).toBe(false);          // pas actif : pas proposé
    await api.produitsEpargne.enregistrer({ ...P, actif: true }, g.id);
    expect((await api.referentiel.contexte()).produits.some((p) => p.code === "G")).toBe(true);
    await api.produitsEpargne.supprimer(g.id);
  });

  it("modèle pour crédit (S26, p. 40) : libellé, comptes capital et intérêt par degré et terme, au plan (T16) ; comptes proposés par le PCCI", async () => {
    await connecter("jpmukendi");
    const l = await api.modeles.lire();
    expect([l.degres.length, l.termes.length, l.modeles.map((m) => m.libelle)]).toEqual([7, 3, ["Model normal"]]);
    const d = new Map(l.defauts.map((c) => [`${c.degre}-${c.terme}`, c]));
    expect([d.get("1-1")!.compteCapital, d.get("1-1")!.compteInteret, d.get("2-3")!.compteCapital, d.get("6-2")!.compteInteret]).toEqual(["329", "7129", "3900", "7174"]);
    await expect(api.modeles.enregistrer({ libelle: "", comptes: l.defauts })).rejects.toThrow("Libellé");
    await expect(api.modeles.enregistrer({ libelle: "Modèle ressources affectées", comptes: l.defauts.slice(1) })).rejects.toThrow("à remplir");
    await expect(api.modeles.enregistrer({ libelle: "Modèle ressources affectées", comptes: l.defauts.map((c) => (c.degre === 3 && c.terme === 1 ? { ...c, compteInterne: "99999" } : c)) })).rejects.toThrow("n'existe pas");
    await expect(api.modeles.enregistrer({ libelle: "model NORMAL", comptes: l.defauts })).rejects.toThrow("existe déjà");
    const m = (await api.modeles.enregistrer({ libelle: "Modèle ressources affectées", comptes: l.defauts.map((c) => (c.degre === 2 ? { ...c, compteInterne: "3800" } : c)) })).modele;
    expect(m.comptes.find((c) => c.degre === 2 && c.terme === 1)!.compteInterne).toBe("3800");
    await api.produitsCredit.enregistrer({ typeProduit: "CNO", numero: "L009", nom: "Crédit test", devise: "CDF", modeCalcul: "Dégressif", typeInteret: "Fixe", tauxInteret: 2, tauxDiffere: 2,
      montantMin: 1, montantMax: 10, dureeMin: 1, dureeMax: 6, differeMin: 0, differeMax: 0, clientPhysique: true, periodicite: "M", modeDiffere: "Réparti", paiementInteret: "Normal",
      interetAnticipation: false, ageMax: 65, categorie: "Prêt commercial", modeleId: m.id });
    await expect(api.modeles.supprimer(m.id)).rejects.toThrow("produit crédit");
  });

  it("simulation d'échéancier (S84, p. 111) : échéance constante, taux mensuel, différé réparti, TEG avec frais et épargne (Instr. BCC 38)", async () => {
    await connecter("jpmukendi");
    const P = { typeProduit: "CNO", numero: "L001", nom: "Crédit commerce", devise: "CDF", modeCalcul: "Dégressif", typeInteret: "Fixe", tauxInteret: "2,5", tauxDiffere: 2,
      montantMin: 100000, montantMax: 5000000, dureeMin: 3, dureeMax: 12, differeMin: 0, differeMax: 2, interetMin: 1, interetMax: 4, clientPhysique: true, periodicite: "M",
      modeDiffere: "Réparti", paiementInteret: "Normal", interetAnticipation: false, ageMax: 65, epargneNature: "Taux", epargneValeur: 10, categorie: "Prêt commercial",
      penaliteAnticipation: 50, frais: [{ typeFrais: "Frais de dossier", nature: "Taux", valeur: 1, compte: "71520000" }] };
    const pid = (await api.produitsCredit.enregistrer(P)).produits[0]!.id;
    await connecter("bkasongo");
    const sim = (x: Partial<{ montant: number; duree: number; differe: number }> = {}) => api.simulationCredit.simuler({ produitId: pid, montant: 100000000, duree: 12, ...x });
    await expect(sim({ duree: 24 })).rejects.toThrow("entre 3 et 12 mois");
    await expect(sim({ montant: 100 })).rejects.toThrow("Montant du prêt");
    const r = await sim();
    expect([r.nombreTraites, r.echeanceConstante, r.tegR, r.tegA]).toEqual([12, 9748713, 38.49, 46.07]);   // mêmes chiffres que le serveur
    expect(r.echeancier.reduce((s, l) => s + l.capital, 0)).toBe(100000000);
    expect([r.echeancier[0]!.interet, r.frais, r.epargneObligatoire]).toEqual([2500000, 1000000, 10000000]);
    const d = await sim({ differe: 2 });
    expect([d.interetDiffere, d.totalInteret]).toEqual([4000000, r.totalInteret + 4000000]);
    expect((await api.simulationCredit.simuler({ produitId: pid, montant: 100000000, duree: 12, periodicite: "S" })).nombreTraites).toBe(12);   // celle du produit (S84-10)
    // 52 semaines par an (registre S21-3) : 12 mois, 52 échéances ; 4 mois, 17 ; taux de la semaine : taux mensuel × 12 / 52 (comme le serveur)
    await connecter("jpmukendi");
    const hid = (await api.produitsCredit.enregistrer({ ...P, numero: "L002", nom: "Crédit hebdomadaire", periodicite: "S", differeMax: 0 })).produits.find((x) => x.nom === "Crédit hebdomadaire")!.id;
    await connecter("bkasongo");
    const w = await api.simulationCredit.simuler({ produitId: hid, montant: 100000000, duree: 12 });
    expect([w.nombreTraites, w.echeancier[0]!.interet]).toEqual([52, 576923]);
    expect((await api.simulationCredit.simuler({ produitId: hid, montant: 100000000, duree: 4 })).nombreTraites).toBe(17);
  });

  it("analyse financière (S85, p. 112) : revenu net, capacité, bilan, ratios, garanties ; avis obligatoire (registre CR-11)", async () => {
    await connecter("jpmukendi");
    const P = { typeProduit: "CNO", numero: "L001", nom: "Crédit commerce", devise: "CDF", modeCalcul: "Dégressif", typeInteret: "Fixe", tauxInteret: "2,5", tauxDiffere: 2,
      montantMin: 100000, montantMax: 5000000, dureeMin: 3, dureeMax: 12, differeMin: 0, differeMax: 2, interetMin: 1, interetMax: 4, clientPhysique: true, periodicite: "M",
      modeDiffere: "Réparti", paiementInteret: "Normal", interetAnticipation: false, ageMax: 65, epargneNature: "Taux", epargneValeur: 10, categorie: "Prêt commercial",
      penaliteAnticipation: 50, frais: [{ typeFrais: "Frais de dossier", nature: "Taux", valeur: 1, compte: "71520000" }] };
    const pid = (await api.produitsCredit.enregistrer(P)).produits[0]!.id;
    await connecter("bkasongo");
    const D = { revenus: 300000000, achats: 150000000, chargesExploitation: 50000000, chargesFamiliales: 30000000, autresEcheances: 0, tresorerie: 20000000, stocks: 80000000,
      creances: 0, immobilisations: 100000000, dettesCourtTerme: 40000000, dettesLongTerme: 0, garanties: [{ type: "Gage", description: "Moto", valeur: 150000000 }] };
    const a = { type: "developpee" as const, tiersId: 1, produitId: pid, montant: 100000000, duree: 12, donnees: D, avis: "favorable" as const };
    await expect(api.analyses.enregistrer({ ...a, avis: "" as "favorable" })).rejects.toThrow("Avis");
    await expect(api.analyses.enregistrer({ ...a, duree: 24 })).rejects.toThrow("entre 3 et 12 mois");
    const v = await api.analyses.enregistrer(a);
    expect([v.numero, v.resultats.echeanceMensuelle, v.resultats.revenuNet]).toEqual(["AF000001", 9748713, 70000000]);
    expect([v.resultats.capacite, v.resultats.endettement, v.resultats.liquidite, v.resultats.couverture]).toEqual([13.93, 25, 250, 150]);   // mêmes chiffres que le serveur
    expect((await api.analyses.historique(1)).analyses[0]!.numero).toBe("AF000001");
  });

  it("consentement à la Centrale des risques lié à la demande, vérifié à la décision ; celui aux bureaux d'information sur le crédit, case à part (Instr. BCC 05, art. 13 ; Instr. BCC 65, art. 16 à 18 ; q32)", async () => {
    const did = await demandeVerifiee();
    expect(_etat().consentements.filter((c) => c.demandeId === did).map((c) => [c.bic, c.commentaire])).toEqual([[true, "Demande de crédit DC000001"]]);
    expect((await api.dossiers.lister("controlee"))[0]).toMatchObject({ consentementLe: "2026-11-01", consentementRef: "CR-1", consentementBic: true });
    await connecter("jpmukendi");
    const a = { montantApprouve: 100000000, ...DECISION };
    // le consentement d'une autre demande, ou celui de l'ancienne route (posé par demandeVerifiee), ne vaut pas pour celle-ci
    const c = _etat().consentements.find((y) => y.demandeId === did)!;
    delete c.demandeId;
    await expect(api.dossiers.approuver(did, a)).rejects.toThrow("Pas de consentement écrit à la Centrale des risques pour cette demande (Instr. BCC 05, art. 13 ; Instr. BCC 65, art. 18).");
    // q32 : la Centrale des risques seule suffit au crédit ; le refus des bureaux ne l'empêche pas
    Object.assign(c, { demandeId: did, bic: false });
    expect((await api.dossiers.lister("controlee"))[0]!.consentementBic).toBe(false);
    expect((await api.dossiers.approuver(did, a)).creditId).toBeTruthy();
    expect(_etat().consentements.filter((y) => y.demandeId === did).map((y) => [y.bic, y.code])).toEqual([[false, "CR-1"]]);
  });

  it("dossier de crédit (S86 à S88) : double saisie, contrôle par un autre, approbation avec Centrale des risques, fonds propres, plafond, apparenté", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const P = { typeProduit: "CNO", numero: "L001", nom: "Crédit commerce", devise: "CDF", modeCalcul: "Dégressif", typeInteret: "Fixe", tauxInteret: "2,5", tauxDiffere: 2,
      montantMin: 100000, montantMax: 5000000, dureeMin: 3, dureeMax: 12, differeMin: 0, differeMax: 2, interetMin: 1, interetMax: 4, clientPhysique: true, periodicite: "M",
      modeDiffere: "Réparti", paiementInteret: "Normal", interetAnticipation: false, ageMax: 65, epargneNature: "Taux", epargneValeur: 10, categorie: "Prêt commercial",
      penaliteAnticipation: 50, frais: [{ typeFrais: "Frais de dossier", nature: "Taux", valeur: 1, compte: "71520000" }] };
    const pid = (await api.produitsCredit.enregistrer(P)).produits[0]!.id;
    await connecter("bkasongo");
    const ctx = await api.dossiers.contexte();
    const pr = ctx.provinces.find((x) => x.nom === "Kinshasa")!.id, vi = ctx.villes.find((x) => x.provinceId === pr)!.id;
    const e = { nbHommes: 0, nbFemmes: 1, montantHommes: 0, montantFemmes: 100000000, nbGroupes: 0 };
    await connecter("jpmukendi");
    const objet = (await api.credit.enregistrer("objets", { libelle: "Achat de marchandises" })).lignes.find((x) => x.libelle === "Achat de marchandises")!.id;
    await connecter("bkasongo");
    const d = { produitId: pid, tiersId: 1, duree: 12, provinceId: pr, villeId: vi, ...e, ressaisie: e, consentementLe: "2026-11-01", consentementRef: "CR-1", ...(await infosCredit(objet)) };
    await expect(api.dossiers.demander({ ...d, consentementRef: "" })).rejects.toThrow("pièce signée");   // Instr. BCC 05, art. 13 (plan 3.14)
    await expect(api.dossiers.demander({ ...d, objetId: null })).rejects.toThrow("Objet de crédit");   // la demande porte ce que demandait la mise en place (plan 6.1)
    await expect(api.dossiers.demander({ ...d, compteEpargneId: null })).rejects.toThrow("épargne obligatoire");
    const x = await api.dossiers.demander(d);
    expect([x.numero, x.statut, x.montant]).toEqual(["DC000001", "saisie", 100000000]);
    await expect(api.dossiers.controler(x.id, VERIF)).rejects.toThrow("Droit manquant");
    await connecter("stshibanda");
    await expect(api.dossiers.controler(x.id, { ...VERIF, montant: 90000000 })).rejects.toThrow("ne correspond pas");   // ressaisi sans le voir
    await expect(api.dossiers.controler(x.id, { ...VERIF, consultationCrRef: "" })).rejects.toThrow("Centrale des risques");
    expect((await api.dossiers.controler(x.id, { ...VERIF, consultationCrRef: "CR-2026-0001" })).statut).toBe("controlee");
    const a = { montantApprouve: 100000000, ...DECISION };
    await expect(api.dossiers.approuver(x.id, a)).rejects.toThrow("Droit manquant");   // qui vérifie n'a pas la décision (Instr. BCC 008, art. 66)
    await connecter("jpmukendi");
    expect((await api.tiers.consentements(1)).at(-1)).toMatchObject({ code: "CR-1", dateDebut: "2026-11-01" });   // enregistré avec la demande (plan 3.14)
    await expect(api.dossiers.approuver(x.id, a)).rejects.toThrow("Fonds propres prudentiels non arrêtés");
    arreterFondsPropres("2026-10-31", 500000000);
    await expect(api.dossiers.approuver(x.id, a)).rejects.toThrow("Plafond par emprunteur");
    await connecter("bkasongo"); await api.dossiers.marquerApparente(1, { lien: "personnel" }); await connecter("jpmukendi");
    await expect(api.dossiers.approuver(x.id, { ...a, accordBccRef: "BCC/2026/12" })).rejects.toThrow("Conseil d'administration");
    // Registre T320 : aucune dérogation de la BCC aux 20 % des fonds propres prudentiels pour les apparentés (Instr. BCC 002, art. 25 ; loi 002/2002, art. 61)
    const ap = { ...a, accordConseilRef: "CA/2026/3", accordBccRef: "BCC/2026/12" };
    arreterFondsPropres("2026-10-31", 400000000);   // 20 % = 800 000 CDF, sous le crédit de 1 000 000 CDF
    await expect(api.dossiers.approuver(x.id, ap)).rejects.toThrow("art. 25");
    arreterFondsPropres("2026-11-01", 100000000000);
    const v = await api.dossiers.approuver(x.id, ap);
    await connecter("bkasongo"); await api.dossiers.marquerApparente(1, { lien: null }); await connecter("jpmukendi");
    expect([v.statut, v.montantApprouve, v.consultationCrRef]).toEqual(["mise_en_place", 100000000, "CR-2026-0001"]);   // le crédit naît à la décision (plan 6.1)
    const c = await api.miseEnPlace.lire(v.creditId!);
    expect([c.numero, c.statut, c.montant, c.nombreTraites, c.tegA]).toEqual(["0412/L001/00001", "mis_en_place", 100000000, 12, 46.07]);   // comme le serveur
    expect([c.echeancier.reduce((s, l) => s + l.capital, 0), c.epargneObligatoire, c.frais]).toEqual([100000000, 10000000, 1000000]);
  });

  it("visas du crédit (plan 6.1) : la vérification et la décision tiennent les deux premiers visas ; reste le service financier, quatre yeux, historique, validés non débloqués", async () => {
    const cid = await creditMisEnPlace();
    const file = async (n: string) => (await api.visasCredit.aViser(n)).map((x) => x.id);
    expect([await file("responsable_credit"), await file("comite"), await file("service_financier")]).toEqual([[], [], [cid]]);
    await connecter("bkasongo");   // ni l'agent, ni qui vérifie, ni qui décide ne vise pour le service financier (Instr. BCC 008, art. 66 ; registre T271)
    await expect(api.visasCredit.viser(cid, "service_financier", { avis: "accepte" })).rejects.toThrow("Droit manquant");
    await connecter("stshibanda");
    await expect(api.visasCredit.viser(cid, "service_financier", { avis: "accepte" })).rejects.toThrow("Droit manquant");
    await connecter("jpmukendi");
    await expect(api.visasCredit.viser(cid, "service_financier", { avis: "accepte" })).rejects.toThrow("Droit manquant");
    await connecter("lkabeya");
    expect((await api.visasCredit.viser(cid, "service_financier", { avis: "accepte" })).statut).toBe("vise");
    const h = await api.visasCredit.historique("comite", "accepte", "2026-01-01", "2026-12-31");
    expect([h[0]!.numero, h[0]!.referencePv, h[0]!.membres.length]).toEqual(["0412/L001/00001", "PV-1", 3]);
  });

  it("demande (plan 6.3) : un montant demandé ; l'effectif d'une personne se lit sur sa fiche ; plus de ressaisie (comme le serveur)", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    const pid = (await api.produitsCredit.enregistrer(PRODUIT_CREDIT)).produits[0]!.id;
    const objet = (await api.credit.enregistrer("objets", { libelle: "Achat de marchandises" })).lignes.find((x) => x.libelle === "Achat de marchandises")!.id;
    await connecter("bkasongo");
    const ctx = await api.dossiers.contexte();
    const pr = ctx.provinces.find((x) => x.nom === "Kinshasa")!.id, vi = ctx.villes.find((x) => x.provinceId === pr)!.id;
    const base = { produitId: pid, tiersId: 1, duree: 12, provinceId: pr, villeId: vi, consentementLe: "2026-11-01", consentementRef: "CR-1", ...(await infosCredit(objet)) };
    await expect(api.dossiers.demander({ ...base, montant: 0 })).rejects.toThrow("Montant demandé");
    const x = await api.dossiers.demander({ ...base, montant: 100000000 });
    expect([x.montant, x.nbFemmes, x.nbHommes, x.montantFemmes]).toEqual([100000000, 1, 0, 100000000]);
  });

  it("portefeuille de crédits (plan 6.4) : la demande puis le crédit selon son état ; historique du crédit (registre S93-5 à S93-7, comme le serveur)", async () => {
    const did = await demandeVerifiee();
    await connecter("jpmukendi");
    const q = (etat?: string) => api.etatCredits.portefeuille({ du: "2026-01-01", au: "2026-12-31", etat: etat ?? null });
    expect((await q()).map((x) => [x.type, x.id, x.etat, x.statut])).toEqual([["demande", did, "verifie", "Vérifié"]]);
    expect(await q("demande")).toEqual([]);
    const cid = (await api.dossiers.approuver(did, { montantApprouve: 100000000, ...DECISION })).creditId!;
    expect((await q()).map((x) => [x.type, x.id, x.etat])).toEqual([["credit", cid, "decide"]]);
    await connecter("lkabeya");
    await api.visasCredit.viser(cid, "service_financier", { avis: "accepte" });
    expect([(await q("vise")).map((x) => x.etat), await q("decide")]).toEqual([["vise"], []]);
    await expect(q("x")).rejects.toThrow("État inconnu");
    expect((await api.etatCredits.historique(cid)).map((x) => x.etape)).toEqual(["Demande", "Vérification", "Décision", "Visa du service financier"]);
  });

  it("vérification et décision (plan 6.1) : un refus arrête la demande, aucun crédit ; commission unanime ; appel au Conseil (B29 ; Instr. BCC 007, art. 18)", async () => {
    const did = await demandeVerifiee();
    await connecter("jpmukendi");
    await expect(api.dossiers.appel(did, { decision: "accorde", reference: "CA-7" })).rejects.toThrow("Seule une décision de la Commission");
    await expect(api.dossiers.approuver(did, { montantApprouve: 100000000, avis: "accepte" })).rejects.toThrow("trois membres");
    const m = [{ nom: "Mbala", avis: "accepte" }, { nom: "Ilunga", avis: "refuse" }, { nom: "Kabeya", avis: "accepte" }];
    const r = await api.dossiers.approuver(did, { membres: m, motif: "Capacité insuffisante" });
    expect([r.statut, r.refusNiveau, r.creditId]).toEqual(["rejetee", "comite", null]);
    await expect(api.dossiers.appel(did, { reference: "CA-7" })).rejects.toThrow("Décision du Conseil");
    await expect(api.dossiers.appel(did, { decision: "accorde", reference: " " })).rejects.toThrow("Référence de la décision");
    const a = await api.dossiers.appel(did, { decision: "accorde", reference: "CA-7" });
    expect([a.statut, a.appel]).toEqual(["mise_en_place", "accorde"]);   // comme le serveur
    await expect(api.dossiers.appel(did, { decision: "confirme", reference: "CA-8" })).rejects.toThrow("Seule une décision de la Commission");
    const h = await api.visasCredit.historique("comite", "refuse", "2026-01-01", "2026-12-31");
    expect([h[0]!.demandeId, h[0]!.appel]).toEqual([did, "Accordé (CA-7)"]);
    await connecter("lkabeya");
    expect((await api.visasCredit.aViser("service_financier")).map((x) => x.id)).toEqual([a.creditId]);
  });

  it("appel au Conseil contre un montant approuvé inférieur au montant demandé (V037-2 ; loi 002/2002, art. 43 ; Instr. BCC 007, art. 18 ; T370)", async () => {
    const did = await demandeVerifiee();
    await connecter("jpmukendi");
    const cid = (await api.dossiers.approuver(did, { montantApprouve: 60000000, ...DECISION })).creditId!;
    const E = _etat(), x = E.demandes.find((y) => y.id === did)!, c = E.credits.find((y) => y.id === cid)!;
    const montants = () => [x.montantApprouve, c.montant, c.echeancier.reduce((s, l) => s + l.capital, 0)];
    const hist = async () => (await api.visasCredit.historique("comite", "accepte", "2026-01-01", "2026-12-31")).map((h) => [h.demandeId, h.appelPossible, h.appel]);
    expect([montants(), await hist()]).toEqual([[60000000, 60000000, 60000000], [[did, true, ""]]]);
    E.institution.profil = "societe_microfinance";
    await expect(api.dossiers.appel(did, { decision: "accorde", reference: "CA-9", montantApprouve: 90000000 })).rejects.toThrow("propre aux coopératives");
    E.institution.profil = "coopec";
    await api.dossiers.appel(did, { decision: "confirme", reference: "CA-8" });   // confirmé : la décision de la Commission reste
    expect([montants(), await hist()]).toEqual([[60000000, 60000000, 60000000], [[did, false, "Décision confirmée (CA-8)"]]]);
    await expect(api.dossiers.appel(did, { decision: "accorde", reference: "CA-9", montantApprouve: 90000000 })).rejects.toThrow("Seule une décision de la Commission");
    Object.assign(x, { appelDecision: undefined, appelReference: undefined, appelLe: undefined });   // autre appel, pour la suite
    const borne = "Montant approuvé : plus que le montant approuvé par la Commission de crédit, au plus le montant demandé.";
    await expect(api.dossiers.appel(did, { decision: "accorde", reference: "CA-9", montantApprouve: 60000000 })).rejects.toThrow(borne);
    await expect(api.dossiers.appel(did, { decision: "accorde", reference: "CA-9", montantApprouve: 100000001 })).rejects.toThrow(borne);
    expect(await hist()).toEqual([[did, true, ""]]);   // refus : rien n'est écrit
    // la hausse passe le plafond par emprunteur : sans référence de la BCC, refusée, rien ne change (Instr. BCC 002, art. 29 ; registre T370)
    arreterFondsPropres("2026-10-31", 800000000);   // 10 % = 80 000 000, sous l'encours de 90 000 000 après la hausse
    await expect(api.dossiers.appel(did, { decision: "accorde", reference: "CA-9", montantApprouve: 90000000 })).rejects.toThrow("Plafond par emprunteur dépassé");
    expect([montants(), await hist()]).toEqual([[60000000, 60000000, 60000000], [[did, true, ""]]]);
    arreterFondsPropres("2026-10-31", 100000000000);
    // commissaire aux comptes client, dans les douze mois avant la prise d'effet du contrat : l'appel accordé est refusé (Instr. BCC 19, art. 23 ; T366)
    await connecter("rngoy"); await api.dossiers.marquerCommissaire(x.tiersId, { effet: "2027-10-05" });
    await connecter("jpmukendi");
    await expect(api.dossiers.appel(did, { decision: "accorde", reference: "CA-9", montantApprouve: 90000000 })).rejects.toThrow("Instr. BCC 19, art. 23");
    expect([montants(), await hist()]).toEqual([[60000000, 60000000, 60000000], [[did, true, ""]]]);
    await connecter("rngoy"); await api.dossiers.marquerCommissaire(x.tiersId, { effet: "" });
    await connecter("jpmukendi");
    const r = await api.dossiers.appel(did, { decision: "accorde", reference: "CA-9", montantApprouve: 90000000 });
    expect([r.montantApprouve, r.statut, r.creditId]).toEqual([90000000, "mise_en_place", cid]);
    expect([montants(), await hist()]).toEqual([[90000000, 90000000, 90000000], [[did, false, "Accordé (CA-9)"]]]);
    await expect(api.dossiers.appel(did, { decision: "accorde", reference: "CA-10", montantApprouve: 100000000 })).rejects.toThrow("Seule une décision de la Commission");
    Object.assign(x, { appelDecision: undefined, appelReference: undefined, appelLe: undefined });
    await connecter("lkabeya");
    await api.visasCredit.viser(cid, "service_financier", { avis: "accepte" });   // visé : son montant ne change plus
    await connecter("jpmukendi");
    expect(await hist()).toEqual([[did, false, ""]]);
    await expect(api.dossiers.appel(did, { decision: "accorde", reference: "CA-10", montantApprouve: 100000000 })).rejects.toThrow("Seule une décision de la Commission");
  });

  it("commissaire aux comptes client (V010-1 ; Instr. BCC 19, art. 23) : aucun crédit dès la signature du mandat ou douze mois avant la prise d'effet ; dépôts libres", async () => {
    const did = await demandeVerifiee();
    const msg = "Commissaire aux comptes de l'institution (ou son employeur, un associé, un membre de l'équipe de mission) : aucun nouveau crédit ni renouvellement à partir de la signature du mandat ou de douze mois avant la prise d'effet du contrat (Instr. BCC 19, art. 23).";
    await connecter("bkasongo");
    await expect(api.dossiers.marquerCommissaire(1, { effet: "2027-10-05" })).rejects.toThrow("Droit manquant");   // conformité (SC01)
    const ctx = await api.dossiers.contexte();
    const pr = ctx.provinces.find((x) => x.nom === "Kinshasa")!.id, vi = ctx.villes.find((x) => x.provinceId === pr)!.id;
    const objet = ctx.objets.find((o) => o.libelle === "Achat de marchandises")!.id;
    const d = { produitId: ctx.produits[0]!.id, tiersId: 1, duree: 12, provinceId: pr, villeId: vi, montant: 100000000, consentementLe: "2026-11-01", consentementRef: "CR-2", ...(await infosCredit(objet)) };
    await connecter("rngoy");
    await expect(api.dossiers.marquerCommissaire(1, { signature: "2026-11-01" })).rejects.toThrow("Prise d'effet");
    expect((await api.dossiers.marquerCommissaire(1, { effet: "2027-10-05" })).filter((x) => x.tiersId === 1).map((x) => [x.lien, x.signature, x.effet]))
      .toEqual([["commissaire", "", "2027-10-05"]]);   // dans 11 mois : déjà dans les douze mois
    await connecter("bkasongo");
    await expect(api.dossiers.demander(d)).rejects.toThrow(msg);
    await connecter("jpmukendi");
    await expect(api.dossiers.approuver(did, { montantApprouve: 100000000, ...DECISION })).rejects.toThrow(msg);   // marqué après la demande
    await connecter("rngoy"); await api.dossiers.marquerCommissaire(1, { effet: "2027-12-05" });   // dans 13 mois, sans signature : permis
    await connecter("bkasongo");
    expect((await api.dossiers.demander(d)).statut).toBe("saisie");
    await connecter("rngoy"); await api.dossiers.marquerCommissaire(1, { effet: "2027-12-05", signature: "2026-11-05" });   // mandat signé
    await connecter("bkasongo");
    await expect(api.dossiers.demander(d)).rejects.toThrow(msg);
    const ce = (await api.engagements.beneficiaire(1)).comptes.find((x) => x.devise === "CDF")!;
    await expect(api.engagements.enregistrer({ tiersId: 1, reference: "ES-CAC", type: "caution", description: "Caution", montant: 1000000, duree: 6, compteEpargneId: ce.id,
      compteGarantiId: ce.id, consultationCrLe: "2026-11-04", consultationCrRef: "CR-9", consentementLe: "2026-11-03", consentementRef: "CS-9" })).rejects.toThrow(msg);
    await connecter("engalula");
    expect((await api.guichet.depot({ cle: cle(), compteId: 2, montant: 5000000, coupures: { 20000: 2, 10000: 1 } })).statut).toBe("validee");   // dépôts permis
    await connecter("rngoy");
    expect((await api.dossiers.marquerCommissaire(1, { effet: "" })).filter((x) => x.lien === "commissaire")).toEqual([]);   // retrait
    await connecter("jpmukendi");
    expect((await api.dossiers.approuver(did, { montantApprouve: 100000000, ...DECISION })).statut).toBe("mise_en_place");
  });

  /** Crédit mis en place puis visé aux trois niveaux (S90) : prêt au déblocage */
  async function creditVise(produit: Record<string, unknown> = PRODUIT_CREDIT, infos: Record<string, unknown> = {}) {
    const cid = await creditMisEnPlace(produit, infos);
    await connecter("lkabeya");   // le service financier autorise, comme la décision ; le comptable, qui débloque, ne vise pas (Instr. BCC 008, art. 66)
    await api.visasCredit.viser(cid, "service_financier", { avis: "accepte" });
    _etat().credits.find((c) => c.id === cid)!.contratRemisLe = "2026-01-01";   // contrat remis quatre jours avant au moins (Instr. BCC 40, art. 14 ; q20)
    return cid;
  }

  it("déblocage au guichet (S75, p. 86 et 87) : Débloquer, frais notés au déblocage (plan 4.7), retenues sur le prêt sauf l'épargne obligatoire, déposée et bloquée (Instr. BCC 40, art. 10 ; 38, art. 9), octroi déclaré (CR-10)", async () => {
    const cid = await creditVise();
    await connecter("engalula");
    expect((await api.deblocage.aDebloquer()).map((x) => x.id)).toEqual([cid]);
    const d = await api.deblocage.detail(cid);
    expect([d.fraisEncaisses, d.retenues.net, d.retenues.epargneObligatoire]).toEqual([false, 99000000, 10000000]);   // comme le serveur
    expect(d.echeancierDeblocage[0]!.date > "2026-11-05").toBe(true);
    await expect(api.deblocage.debloquerCaisse(cid, { cle: cle(), coupures: {} })).rejects.toThrow("billetage");   // plus d'étape « Encaisser frais » (plan 4.7)
    // Mise à l'index après le visa, du client ou d'une société dont il est associé : pas de déblocage (Instr. BCC 13, art. 7 a et b ; CR-9), comme le serveur
    await connecter("bkasongo");
    await api.listeRouge.ajouter({ tiersId: 1, motif: "Mise à l'index", referenceBcc: "BCC/MI/2026/11", requerant: "Banque X" });
    await connecter("engalula");
    await expect(api.deblocage.debloquerCaisse(cid, { cle: cle(), coupures: { 500: 1 } })).rejects.toThrow("liste rouge");
    await expect(api.deblocage.detail(cid)).rejects.toThrow("liste rouge");
    await connecter("bkasongo");
    await api.listeRouge.retirer({ tiersId: 1, motif: "Levée", leveeReference: "BCC/LV/2026/01", leveeLe: "2026-11-05" });
    await api.listeRouge.ajouter({ tiersId: 3, motif: "Mise à l'index", referenceBcc: "BCC/MI/2026/12", requerant: "Banque X", personnesVisees: [{ nom: "Kalala", piece: _etat().tiers.find((t) => t.id === 1)!.pieceNumero! }] });
    await connecter("engalula");
    await expect(api.deblocage.debloquerCaisse(cid, { cle: cle(), coupures: { 500: 1 } })).rejects.toThrow("dirigeant ou associé");
    await connecter("bkasongo");
    await api.listeRouge.retirer({ tiersId: 3, motif: "Levée", leveeReference: "BCC/LV/2026/01", leveeLe: "2026-11-05" });
    await connecter("engalula");
    const s = (await api.caisses.duCaissier())!, stock = await api.caisses.theorique(s.id, "CDF");
    const cp: Comptage = {}; let reste = 990000;
    for (const v of Object.keys(stock).map(Number).sort((a, b) => b - a)) { const n = Math.min(stock[v] ?? 0, Math.floor(reste / v)); if (n) { cp[v] = n; reste -= n * v; } }
    expect(reste).toBe(0);
    const k = cle(), o = await api.deblocage.debloquerCaisse(cid, { cle: k, coupures: cp });
    expect([o.type, o.montant, o.statut]).toEqual(["deblocage_credit", 99000000, "validee"]);
    expect((await api.deblocage.debloquerCaisse(cid, { cle: k, coupures: cp })).id).toBe(o.id);
    await expect(api.deblocage.debloquerCaisse(cid, { cle: cle(), coupures: cp })).rejects.toThrow("pas prêt au déblocage");
    const c = await api.deblocage.contrat(cid);
    expect([c.credit.numero, c.credit.statut, c.retenues.net]).toEqual(["0412/L001/00001", "debloque", 99000000]);
  });

  it("V019-1 : frais du crédit figés à la mise en place, ceux du TEG ; une modification du produit ensuite ne les change pas (Instr. BCC 38, art. 3, al. 2 ; registre T351), comme le serveur", async () => {
    const cid = await creditVise();
    await connecter("jpmukendi");
    const pid = _etat().credits.find((x) => x.id === cid)!.produitId;
    await api.produitsCredit.enregistrer({ ...PRODUIT_CREDIT, frais: [{ typeFrais: "Frais de dossier", nature: "Taux", valeur: 3, compte: "71520000" }] }, pid);
    await connecter("bkasongo");
    expect((await api.simulationCredit.simuler({ produitId: pid, montant: 100000000, duree: 12 })).frais).toBe(3000000);   // nouveau tarif
    await connecter("engalula");
    const d = await api.deblocage.detail(cid);
    expect(d.retenues.frais).toEqual([{ libelle: "Frais de dossier", compte: "71520000", montant: 1000000 }]);   // pas 3 000 000
    expect(d.retenues.net).toBe(99000000);
  });
  it("V019-3 : frais d'hypothèque et d'inscription des gages retenus ; hors du TEG perçus pour un tiers (classe 4), dedans gardés en produits (Instr. BCC 38, art. 10 ; 40, art. 9 ; registre T352), comme le serveur", async () => {
    const ligne = (typeFrais: string, valeur: number, compte = "71520000") => ({ typeFrais, nature: "Taux", valeur, compte });
    const cid = await creditVise({ ...PRODUIT_CREDIT, frais: [ligne("Frais de dossier", 2), ligne("Frais d'hypothèque", 1, "46100000")] });
    const hyp = _etat().credits.find((x) => x.id === cid)!.produitId;
    await connecter("jpmukendi");
    const produit = async (numero: string, frais: unknown[]) => (await api.produitsCredit.enregistrer({ ...PRODUIT_CREDIT, numero, nom: numero, frais })).produits.find((x) => x.nom === numero)!.id;
    const p2 = await produit("L002", [ligne("Frais de dossier", 2)]), p3 = await produit("L003", [ligne("Frais de dossier", 3)]);
    const p4 = await produit("L004", [ligne("Frais de dossier", 2), ligne("Frais d'hypothèque", 1)]);   // gardés par l'institution (compte 7152)
    await connecter("bkasongo");
    const sim = (pid: number) => api.simulationCredit.simuler({ produitId: pid, montant: 100000000, duree: 12 });
    const a = await sim(hyp), b = await sim(p2), c = await sim(p3), d = await sim(p4);
    expect([a.tegR, a.tegA, a.frais, a.fraisHorsTeg, b.fraisHorsTeg]).toEqual([b.tegR, b.tegA, 3000000, 1000000, 0]);
    expect(c.tegR! > a.tegR!).toBe(true);   // les frais de dossier, eux, entrent dans le TEG
    expect([d.fraisHorsTeg, d.tegR, d.tegA]).toEqual([0, c.tegR, c.tegA]);
    const k = await api.deblocage.contrat(cid);
    expect([k.retenues.total, k.retenues.fraisHorsTeg, k.credit.tegR]).toEqual([3000000, 1000000, a.tegR]);
  });
  it("V021-6, V021-12 : fonds de solidarité rendu au membre déposé d'abord, non déduit, bloqué ; même compte que l'épargne : la somme (Instr. BCC 40, art. 10 et 19 ; registre T353), comme le serveur", async () => {
    const cpt = _etat().comptes.filter((c) => c.tiersId === 1 && !c.closLe && c.devise === "CDF").sort((a, b) => a.numero.localeCompare(b.numero))[0]!;
    const cid = await creditVise({ ...PRODUIT_CREDIT, solidariteNature: "Taux", solidariteValeur: 1, solidariteDestination: "membre" }, { compteSolidariteId: cpt.id });
    await connecter("engalula");
    const r = (await api.deblocage.detail(cid)).retenues;
    expect([r.fondsSolidarite, r.fondsCommun, r.compteFonds, r.total, r.net]).toEqual([1000000, false, cpt.numero, 1000000, 99000000]);   // frais seuls
    const dispo = (await api.tiers.comptes(1)).find((x) => x.id === cpt.id)!.disponible;
    expect(dispo).toBeGreaterThan(11000000);
    const essai = { id: 9999, compteId: cpt.id, montant: dispo - 10500000, motif: "Essai", debut: "2026-11-05", posePar: 2, fin: "", levePar: null, motifLevee: "", garantieDe: null };
    _etat().blocages.push(essai);   // 105 000 CDF disponibles : l'épargne (100 000) y tient, pas l'épargne et le fonds (110 000)
    const s = (await api.caisses.duCaissier())!, stock = await api.caisses.theorique(s.id, "CDF");
    const cp: Comptage = {}; let reste = 990000;
    for (const v of Object.keys(stock).map(Number).sort((a, b) => b - a)) { const n = Math.min(stock[v] ?? 0, Math.floor(reste / v)); if (n) { cp[v] = n; reste -= n * v; } }
    await expect(api.deblocage.debloquerCaisse(cid, { cle: cle(), coupures: cp })).rejects.toThrow(`Fonds de solidarité : l'emprunteur dépose d'abord 10 000 CDF sur le compte ${cpt.numero}, en plus de l'épargne obligatoire ; il n'est pas retenu sur le prêt (Instr. BCC 40, art. 10 et 19).`);
    essai.montant -= 500000;   // 110 000 disponibles
    const o = await api.deblocage.debloquerCaisse(cid, { cle: cle(), coupures: cp });
    expect(o.montant).toBe(99000000);
    expect(_etat().blocages.filter((b) => b.garantieDe === cid).map((b) => b.montant ?? 0).sort((a, b) => a - b)).toEqual([1000000, 10000000]);
    const c = _etat().credits.find((x) => x.id === cid)!, e = _etat().ecritures.find((x) => x.id === c.ecritureDeblocageId)!;
    expect(e.lignes.filter((l) => l.contrat === `depot:${cpt.id}`)).toEqual([]);   // rien n'est versé au compte du membre sur le prêt
    const kk = await api.deblocage.contrat(cid);
    expect([kk.retenues.fondsCommun, kk.retenues.compteFonds, kk.retenues.net]).toEqual([false, cpt.numero, 99000000]);
    expect(fraisDuCout(kk.retenues)).toBe(1000000);   // V021-11 : rendu au membre, le fonds n'entre pas au coût total (frais seuls)
  });
  it("V019-2 : fonds de solidarité compté dans le TEG ; rendu au membre, il revient à la dernière échéance ; mis en commun, non (Instr. BCC 38, art. 4 ; registre T354), comme le serveur", async () => {
    await connecter("plumbala");
    await api.comptes.enregistrer({ parent: "172", suite: "90000", libelle: "Fonds de solidarité commun", ouvert: true, saisissable: true });
    await connecter("jpmukendi");
    const produit = async (numero: string, k: Record<string, unknown> = {}) => (await api.produitsCredit.enregistrer({ ...PRODUIT_CREDIT, numero, nom: numero, ...k })).produits.find((x) => x.nom === numero)!.id;
    const fonds = { solidariteNature: "Taux", solidariteValeur: 1 };
    const p1 = await produit("L001"), p2 = await produit("L002", { ...fonds, solidariteDestination: "membre" }), p3 = await produit("L003", { ...fonds, solidariteDestination: "commun", solidariteCompte: "17290000", solidariteAutorisationBcc: "BCC/DSIF/2026/77" });
    await connecter("bkasongo");
    const sim = (pid: number) => api.simulationCredit.simuler({ produitId: pid, montant: 100000000, duree: 12 });
    const sans = await sim(p1), membre = await sim(p2), commun = await sim(p3);
    expect([sans.tegR, sans.tegA, sans.fondsSolidarite]).toEqual([38.49, 46.07, 0]);   // sans fonds : le TEG ne change pas
    expect([membre.fondsSolidarite, commun.fondsSolidarite]).toEqual([1000000, 1000000]);
    expect(sans.tegR! < membre.tegR! && membre.tegR! < commun.tegR! && sans.tegA! < membre.tegA! && membre.tegA! < commun.tegA!).toBe(true);
  });
  it("fonds de solidarité mis en commun (plan d'allègement, point 10.4 ; registre T143) : au compte 172 de l'institution, sans compte du membre ni blocage, comme le serveur", async () => {
    await connecter("jpmukendi");
    const P = { ...PRODUIT_CREDIT, solidariteNature: "Taux", solidariteValeur: 1, solidariteDestination: "commun" };
    await expect(api.produitsCredit.enregistrer({ ...P, numero: "L091" })).rejects.toThrow("172");
    await connecter("plumbala");
    await api.comptes.enregistrer({ parent: "172", suite: "90000", libelle: "Fonds de solidarité commun", ouvert: true, saisissable: true });
    // V021-8 : ni frais ni commission de l'Instr. BCC 40, art. 8, le fonds mis en commun exige l'autorisation préalable de la BCC (art. 12 ; registre T356), comme le serveur
    await connecter("jpmukendi");
    await expect(api.produitsCredit.enregistrer({ ...P, numero: "L091", solidariteCompte: "17290000" })).rejects.toThrow("Fonds mis en commun : référence de l'autorisation préalable de la BCC obligatoire (Instr. BCC 40, art. 12).");
    const m = (await api.produitsCredit.enregistrer({ ...P, numero: "L092", solidariteDestination: "membre", solidariteAutorisationBcc: "BCC/X" })).produit;
    expect(m.solidariteAutorisationBcc).toBeNull();   // rendu au membre : aucune autorisation demandée
    const cid = await creditVise({ ...P, solidariteCompte: "17290000", solidariteAutorisationBcc: "BCC/DSIF/2026/77" });
    await connecter("engalula");
    const d = await api.deblocage.detail(cid), net = d.retenues.net;
    expect(d.retenues.fondsSolidarite).toBeGreaterThan(0);
    const s = (await api.caisses.duCaissier())!, stock = await api.caisses.theorique(s.id, "CDF");
    const cp: Comptage = {}; let reste = net / 100;
    for (const v of Object.keys(stock).map(Number).sort((a, b) => b - a)) { const n = Math.min(stock[v] ?? 0, Math.floor(reste / v)); if (n) { cp[v] = n; reste -= n * v; } }
    await api.deblocage.debloquerCaisse(cid, { cle: cle(), coupures: cp });
    const c = _etat().credits.find((x) => x.id === cid)!, e = _etat().ecritures.find((x) => x.id === c.ecritureDeblocageId)!;
    expect(c.compteSolidariteId).toBeNull();
    expect(e.lignes.filter((l) => l.compte === "17290000" && l.sens === "C").reduce((t, l) => t + l.montant, 0)).toBe(d.retenues.fondsSolidarite);
    expect(_etat().blocages.filter((b) => b.garantieDe === cid && b.motif.startsWith("Fonds"))).toEqual([]);
    // V021-11 : mis en commun, le fonds ne revient pas ; il entre au coût total du contrat (Instr. BCC 40, art. 14 ; registre T355)
    const k = await api.deblocage.contrat(cid);
    expect([k.retenues.fondsCommun, fraisDuCout(k.retenues)]).toEqual([true, 1000000 + d.retenues.fondsSolidarite]);
  });
  it("déblocage par banque (S54, p. 62) : un seul Débloquer (plan 6.7), chèque du chéquier du compte bancaire (S54-2 à S54-5, S60-5)", async () => {
    const cid = await creditVise();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    const b = { banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "" };
    await api.banques.enregistrerCompte({ ...b, compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    await api.banques.enregistrerCompte({ ...b, compte: "56010003", numeroBancaire: "R-CDF-1", devise: "CDF" });
    await connecter("plumbala");
    const cbs = (await api.banqueOperations.lire()).comptes, usd = cbs.find((x) => x.devise === "USD")!.id, cdf = cbs.find((x) => x.devise === "CDF")!.id;
    await expect(api.deblocage.debloquerBanque(cid, { compteBancaireId: usd, cheque: "0000001" })).rejects.toThrow("devise du crédit");   // un seul Débloquer (plan 6.7)
    await expect(api.deblocage.debloquerBanque(cid, { compteBancaireId: cdf, cheque: " " })).rejects.toThrow("N° chèque");
    await expect(api.deblocage.debloquerBanque(cid, { compteBancaireId: cdf, cheque: "0000001" })).rejects.toThrow("aucun chéquier");
    await api.chequiers.generer({ cle: cle(), compteBancaireId: cdf, nbFeuillets: 25, debut: "0000001", barre: true });
    const o = await api.deblocage.debloquerBanque(cid, { compteBancaireId: cdf, cheque: "0000001" });
    expect(_etat().credits.find((x) => x.id === cid)!.statut).not.toBe("debloque");   // rien ne se passe avant la validation (point 7.2)
    await expect(api.deblocage.debloquerBanque(cid, { compteBancaireId: cdf, cheque: "0000001" })).rejects.toThrow("déjà une opération");
    await expect(api.attente.suivre(o.id, "visa")).rejects.toThrow("Droit manquant");
    expect((await parLaFile<{ statut: string }>(o)).statut).toBe("debloque");
  });

  /** Coupures (en unités) prises dans le stock pour un montant en centimes */
  function billets(stock: Comptage, montant: number) {
    const cp: Comptage = {}; let reste = Math.floor(montant / 100);
    for (const v of Object.keys(stock).map(Number).sort((a, b) => b - a)) { const n = Math.min(stock[v] ?? 0, Math.floor(reste / v)); if (n) { cp[v] = n; reste -= n * v; } }
    return cp;
  }
  async function creditDebloque(produit: Record<string, unknown> = PRODUIT_CREDIT) {
    const cid = await creditVise(produit);
    await connecter("engalula");
    await api.deblocage.encaisserFrais(cid);
    _etat().credits.find((c) => c.id === cid)!.contratRemisLe = "2026-01-01";   // Instr. BCC 40, art. 14 (q20)
    const net = (await api.deblocage.detail(cid)).retenues.net, s = (await api.caisses.duCaissier())!;
    await api.deblocage.debloquerCaisse(cid, { cle: cle(), coupures: billets(await api.caisses.theorique(s.id, "CDF"), net) });
    return cid;
  }

  it("rapport d'activités annuel (B13 ; Instr. BCC 009, art. 3 et annexe) : sections du modèle, bilan résumé équilibré, résultat, ratios, indicateurs", async () => {
    await creditDebloque();
    const j = _etat().journees.at(-1)!, ss = _etat().sessions.find((x) => x.journeeId === j.id && x.statut !== "fermee");
    await comptabiliserJournee(j.id, ss!.id);
    await connecter("plumbala");
    const q = { exercice: "2026", du: "2026-01-01", au: "2026-11-05" };
    const r = await api.etatsFinanciers.annexe({ ...q, annexe: "rapport-activites" });
    if (r.forme !== "rapport") throw new Error("forme");
    expect(r.sections.map((x) => x.titre)).toEqual(["1. ENVIRONNEMENT ECONOMIQUE", "2. PRESENTATION DE L'INSTITUTION", "", "AUTRES INFORMATIONS (à spécifier)", "BILAN",
      "5. COMPTE DE GESTION OU COMPTE DE RESULTAT", "RATIOS PRUDENTIELS", "INDICATEURS DE PERFORMANCE", "8. CONCLUSION ET PERSPECTIVES D'AVENIR"]);   // comme le serveur
    const table = (k: number) => new Map(r.sections[k]!.lignes!.map((x) => [x.libelle, x.valeurs]));
    expect([r.sections[1]!.rubriques!.length, r.sections[0]!.colonnes, table(2).get("Dénomination de la COOPEC/ IMF")![0], table(2).get("Date du début des activités")])
      .toEqual([7, undefined, "COOPEC Tujenge", [null, null]]);
    expect(r.sections[3]!.lignes!.every((x) => x.valeurs.every((v) => v === null))).toBe(true);
    const b = table(4), bilan = await api.etatsFinanciers.bilan(q);
    expect([b.get("TOTAL ACTIF")![0], b.get("TOTAL PASSIF")![0], b.get("TOTAL ACTIF")![1]]).toEqual([bilan.actif.reduce((t, x) => t + x.n, 0), bilan.actif.reduce((t, x) => t + x.n, 0), 100]);
    const net = (await api.etatsFinanciers.resultat({ ...q, sansVidage: true })).lignes.find((x) => x.libelle === "Résultat net de l'exercice")!.n;
    expect([table(5).get("RESULTAT NET DE L'EXERCICE")![0], b.get("- Résultat net")![0]]).toEqual([net, net]);
    expect([table(6).get("Capitalisation"), table(6).get("Solvabilité")![0], [r.sections[7]!.lignes![3]!.libelle, r.sections[7]!.lignes![3]!.valeurs[0]]]).toEqual([["", null, null], "≥ 10 %", ["II. INDICATEUR DE QUALITE DU PORTEFEUILLE", "Portefeuille à Risque (PAR)"]]);
  });

  it("Rapport Pilier III, tableaux VI à VIII (Conformité C3, V027-4, V027-5, V027-6 ; Instr. BCC 55, art. 3, 11, 15 et 21) : 30 juin ou 31 décembre, toute l'institution, millions de CDF, colonnes N-1 à N-3, comme le serveur", async () => {
    const pe = await creditDebloque({ ...PRODUIT_CREDIT, epargneValeur: 0 });                    // irrécupérable au 31 décembre : passé en perte
    // Second crédit, prorogé, la journée déjà ouverte (mêmes étapes que demandeVerifiee, creditVise et creditDebloque)
    await connecter("jpmukendi");
    const pid = (await api.produitsCredit.enregistrer({ ...PRODUIT_CREDIT, numero: "L009", epargneValeur: 0 })).produits.find((x) => x.numero === "L009")!.id;
    await connecter("bkasongo");
    const ctx = await api.dossiers.contexte(), prv = ctx.provinces.find((x) => x.nom === "Kinshasa")!.id, ville = ctx.villes.find((x) => x.provinceId === prv)!.id;
    const ef = { nbHommes: 0, nbFemmes: 1, montantHommes: 0, montantFemmes: 100000000, nbGroupes: 0 };
    const dm = await api.dossiers.demander({ produitId: pid, tiersId: 1, duree: 12, provinceId: prv, villeId: ville, ...ef, ressaisie: ef, consentementLe: "2026-11-01", consentementRef: "CR-1",
      ...(await infosCredit(ctx.objets.find((x) => x.libelle === "Achat de marchandises")!.id)) });
    await connecter("stshibanda"); await api.dossiers.controler(dm.id, VERIF);
    await connecter("jpmukendi");
    const pr = (await api.dossiers.approuver(dm.id, { montantApprouve: 100000000, ...DECISION })).creditId!;
    await connecter("lkabeya"); await api.visasCredit.viser(pr, "service_financier", { avis: "accepte" });
    await connecter("engalula"); await api.deblocage.encaisserFrais(pr);
    _etat().credits.find((c) => c.id === pr)!.contratRemisLe = "2026-01-01";   // Instr. BCC 40, art. 14 (q20)
    const net = (await api.deblocage.detail(pr)).retenues.net, ss = (await api.caisses.duCaissier())!;
    await api.deblocage.debloquerCaisse(pr, { cle: cle(), coupures: billets(await api.caisses.theorique(ss.id, "CDF"), net) });
    await connecter("bkasongo");
    await api.litigieux.proroger(pr, { mois: 2, motif: "Marché incendié", demandeLe: "2026-11-04" });
    const E = _etat(), jo = (await api.journees.courante())!, j = E.journees.find((x) => x.id === jo.id)!;
    E.institution.profil = "societe_microfinance";
    j.date = "2026-12-31";
    for (const e of E.credits.find((x) => x.id === pe)!.echeancier) e.date = new Date(Date.parse(`${e.date}T00:00:00Z`) - 400 * 86400000).toISOString().slice(0, 10);
    await api.balanceAgee.lancer({ date: "2026-12-31" });
    await api.provisions.provisionner({ date: "2026-12-31", credits: [pr] });
    await api.provisions.radier({ date: "2026-12-31", credits: [pe] });
    // Reprise C3 : déblocages, radiation et provision du 31/12 dans une journée encore ouverte : la colonne n'en tient compte nulle part, ni aux soldes,
    // ni au portefeuille, ni aux pertes (une seule règle, écritures définitives ; Instr. BCC 55, art. 8, al. 2 ; T336)
    const lind = async () => { await connecter("bkasongo"); return new Map((await api.rapportsCredit.rapport("indicateurs", { du: "2026-01-01", au: "2026-12-31" })).lignes.map((x) => [String(x.v[1]), x.v])); };
    let io = await lind();
    expect([io.get("Ratio d'abandon des créances")![2], io.get("Taux d'encours de crédit")![2], io.get("Portefeuille à Risque")![3]]).toEqual([0, 0, 0]);
    await connecter("plumbala");
    const ro = await api.etatsFinanciers.annexe({ exercice: "2026", du: "2026-01-01", au: "2026-12-31", annexe: "pilier-3" });
    if (ro.forme !== "rapport") throw new Error("forme");
    const vo = new Map(ro.sections[1]!.lignes!.map((x) => [x.libelle, x.valeurs]));
    expect([vo.get("Total crédits sortis du bilan")![0], vo.get("Volume des crédits prorogés")![0], vo.get("Total crédits bruts (11)")![0]]).toEqual([0, 0, 0]);
    j.statut = "fermee";                                                                          // écritures définitives seulement
    io = await lind();
    expect([io.get("Ratio d'abandon des créances")![2], io.get("Taux d'encours de crédit")![2], io.get("Portefeuille à Risque")![3]].every((v) => Number(v) > 0)).toBe(true);
    const cdf = (p: string) => E.ecritures.filter((e) => E.journees.find((x) => x.id === e.journeeId)?.statut === "fermee").flatMap((e) => e.lignes)
      .filter((l) => l.compte.startsWith(p)).reduce((t, l) => t + (l.sens === "D" ? l.montantCdf : -l.montantCdf), 0);
    const M = (v: number) => Math.round(v / 1e6) / 100;
    await connecter("plumbala");
    const q = { exercice: "2026", du: "2026-01-01", au: "2026-12-31", annexe: "pilier-3" };
    await expect(api.etatsFinanciers.annexe({ ...q, au: "2026-11-05" })).rejects
      .toThrow("Rapport Pilier III : arrêté au 30 juin (premier semestre) ou au 31 décembre (fin d'exercice) (Instr. BCC 55, art. 15 et 21).");
    const r = await api.etatsFinanciers.annexe(q);
    if (r.forme !== "rapport") throw new Error("forme");
    // Unité propre à chaque tableau, recopiée de l'annexe (VI : montants ; VII et VIII : « Sauf indication contraire », ils portent des ratios)
    expect([r.unite, r.sections.map((x) => x.unite), r.sections.map((x) => x.titre.slice(0, 13)), r.sections.map((x) => x.entete)]).toEqual([undefined,
      ["Montant en millions de Francs Congolais", "Sauf indication contraire, montant en millions de Francs Congolais", "Sauf indication contraire, montant en millions de Francs Congolais", undefined],
      ["TABLEAU VI : ", "TABLEAU VII :", "TABLEAU VIII ", ""], ["LIBELLE", "LIBELLE", "Ratios prudentiels", "Indicateurs de performance"]]);
    const [vi, vii, ratios, ind] = r.sections.map((s) => new Map(s.lignes!.map((x) => [x.libelle, x.valeurs])));
    // Tableau VI : fonds propres de base, complémentaires retenus (Instr. BCC 002, art. 11), réglementaires ; colonne des notes vide
    const n = await api.normes.etat({ date: "2026-12-31" }), fp = n.fondsPropres;
    expect([vi!.get("Fonds Propres de base (1)")!.slice(0, 2), vi!.get("Fonds Propres complémentaires (2)")![1], vi!.get("Fonds propres réglementaires (3) = (1)+(2)")![1], fp.base + fp.retenus])
      .toEqual([[null, M(fp.base)], M(fp.retenus), M(fp.prudentiels), fp.prudentiels]);
    // Tableau VII : crédits litigieux par tranche (PCCI 3900 à 3904), provisions (3800 à 3804), encours brut et net, crédits prorogés, sortis du bilan (0612)
    const tranches = ["3900", "3901", "3902", "3903", "3904"].map(cdf), total = tranches.reduce((t, v) => t + v, 0), bruts = ["30", "31", "32", "39"].reduce((t, p) => t + cdf(p), 0)
      - ["308", "318", "328", "398"].reduce((t, p) => t + cdf(p), 0);   // le principal, sans les intérêts courus des créances rattachées (PCCI, terminologie)
    expect([total > 0, tranches[4], cdf("380") < 0, cdf("0612") > 0]).toEqual([true, 0, true, true]);
    expect(["( ≤ à 30 jours de retard) (1)", "( de 31 à 60 jours de retard) (2)", "( de 61 à 90 jours de retard) (3)", "( de 91 à 180 jours de retard) (4)", "( de plus de 180 jours de retard) (5)"]
      .map((l) => vii!.get(`crédits litigieux ${l}`)![0])).toEqual(tranches.map(M));
    expect([vii!.get("provisions pour crédits litigieux (5)")![0], vii!.get("Crédits litigieux bruts (7) = (1)+(2)+(3)+(4)+(5)")![0], vii!.get("Total crédits bruts (11)")![0],
      vii!.get("Total crédits nets (10)")![0], vii!.get("Fonds propres de base (12)")![0], vii!.get("Part des crédits litigieux bruts/Total crédits bruts (13)=(7)/(11) en %")![0],
      vii!.get("Volume des crédits prorogés")![0], vii!.get("Total crédits sortis du bilan")![0]])
      .toEqual([M(-cdf("380")), M(total), M(bruts), M(bruts + cdf("38") - cdf("388")), M(fp.base), Math.round(total * 10000 / bruts) / 100, M(E.credits.find((x) => x.id === pr)!.montant), M(cdf("0612"))]);
    // Choix du porteur (04/12/2026, q16) : (8) = (7) moins les provisions, au sens du PCCI ; (9), (14) et (15) en découlent ; q17 : seconde colonne vide
    const prov = -cdf("380"), nets = bruts + cdf("38") - cdf("388"), pc = (a: number, b: number) => Math.round(a * 10000 / b) / 100;
    expect(["Crédits litigieux nets (8) = (1)+(2)+(3)+(4)+(5)", "Taux de provisionnement des crédits litigieux (9)=(6)/(7) en %", "Part des crédits litigieux nets/Total crédits nets (14)=(8)/(10) en %",
      "Part des crédits litigieux nets/Fonds propres de base (15)=(8)/(12) en %"].map((l) => vii!.get(l)![0]))
      .toEqual([M(total - prov), pc(prov, total), pc(total - prov, nets), pc(total - prov, fp.base)]);
    expect([...vii!.values()].every((v) => v[1] === null)).toBe(true);
    // Tableau VIII : ratios prudentiels des normes (Instr. BCC 002) ; indicateurs de performance (Instr. BCC 004) sous les libellés de l'annexe
    const code = new Map(n.normes.map((x) => [x.code, x.ratio]));
    expect([ratios!.get("Ratio de Solvabilité")![0], ratios!.get("Ratio de Solvabilité")![4], ratios!.get("Couverture des imobilisations")![0], ratios!.get("Couverture des imobilisations")![4]])
      .toEqual([code.get("solvabilite"), "≥10%", code.get("immobilisations"), "≤50 %"]);
    await connecter("bkasongo");
    const i = new Map((await api.rapportsCredit.rapport("indicateurs", { du: "2026-01-01", au: "2026-12-31" })).lignes.map((x) => [String(x.v[1]), x.v[4]]));
    expect([ind!.get("Rendement sur actif")![0], ind!.get("Ratio d'abondon des créances")![0], ind!.get("Taux des immoblisations")![0], ind!.get("Taux d'encaisses oisives")![4]])
      .toEqual([i.get("Rendement sur actif"), i.get("Ratio d'abandon des créances"), i.get("Taux des immobilisations"), "< 20 %"]);
    expect(i.get("Ratio d'abandon des créances")).toBeGreaterThan(0);
    // q15 : PAR30 = lignes (2) à (5) du tableau VII sur les crédits bruts (11) ; q13 et q14 : sans formule, vides avec leur norme
    expect([ind!.get("PAR30")![0], ind!.get("PAR30")![4]]).toEqual([pc(tranches.slice(1).reduce((t, v) => t + v, 0), bruts), "< 5 %"]);
    expect(["Taux de capitalisation", "Coefficient d'exploitation"].map((l) => ind!.get(l)!.slice(0, 4))).toEqual(Array(2).fill([null, null, null, null]));
    // Colonnes N-1 à N-3 : fins des trois trimestres précédents (30/09, 30/06, 31/03)
    await connecter("plumbala");
    for (const [k, d] of [[2, "2026-09-30"], [3, "2026-06-30"], [4, "2026-03-31"]] as const) {
      const x = await api.normes.etat({ date: d }).catch(() => null);
      expect(vi!.get("Fonds propres réglementaires (3) = (1)+(2)")![k]).toBe(x ? M(x.fondsPropres.prudentiels) : null);
      expect([vii!.get("crédits litigieux ( ≤ à 30 jours de retard) (1)")![k], vii!.get("Volume des crédits prorogés")![k]]).toEqual([0, 0]);   // pas encore en retard
    }
    await expect(api.etatsFinanciers.annexe({ ...q, au: "2026-06-30" })).resolves.toMatchObject({ forme: "rapport" });
    // Un intérêt couru passé en créance rattachée (328) ne change ni le total brut (11), ni le net (10), ni la part (13)
    const avant = cdf("328");
    E.ecritures.push({ ...E.ecritures[0]!, id: 9101, numero: "ESSAI-P3", journeeId: j.id, type: undefined, libelle: "Intérêt couru d'essai", piece: "ESSAI-P3",
      lignes: [{ compte: "328", contrat: `credit:${pr}`, sens: "D", devise: "CDF", montant: 500000000, montantCdf: 500000000 }, { compte: "723", sens: "C", devise: "CDF", montant: 500000000, montantCdf: 500000000 }] });
    expect(cdf("328")).toBe(avant + 500000000);
    const r3 = await api.etatsFinanciers.annexe(q);
    if (r3.forme !== "rapport") throw new Error("forme");
    const v3 = new Map(r3.sections[1]!.lignes!.map((x) => [x.libelle, x.valeurs]));
    for (const l of ["Total crédits bruts (11)", "Total crédits nets (10)", "Part des crédits litigieux bruts/Total crédits bruts (13)=(7)/(11) en %"]) expect(v3.get(l)).toEqual(vii!.get(l));
    // Toute l'institution : le critère Agence ne change rien
    const r2 = await api.etatsFinanciers.annexe({ ...q, agenceId: 99 });
    expect(r2.forme === "rapport" && r2.sections).toEqual(r3.sections);
  });

  it("pièce d'identité univoque (A9 ; Instr. BCC 15, art. 23 ; Code du numérique, art. 171) : une pièce ne sert qu'à une fiche de client en cours", async () => {
    await connecter("bkasongo");
    const fiche = (nom: string, pieceNumero: string, pieceType = "Passeport") => api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom, prenom: "Essai", pieceType, pieceNumero },
      { copiePiece: PNG, justificatifAdresse: PNG });
    const t = await fiche("Premier", "UN-1");
    await expect(fiche("Second", " un-1 ")).rejects.toThrow(`déjà celle du client n° ${t.numero}`);
    expect((await fiche("Second", "UN-1", "Carte d'électeur")).statut).toBe("a_viser");   // autre type de pièce
    await connecter("jpmukendi");
    await api.tiers.refuser(t.id, { motif: "Dossier incomplet" });
    await connecter("bkasongo");
    expect((await fiche("Troisième", "UN-1")).statut).toBe("a_viser");                      // la fiche refusée ne compte plus
  });

  it("pertes sur prêts et avances (PCCI 14.4.2, point 5) : dotation de la période, provision à la clôture, prêts dont les intérêts ne sont pas comptabilisés", async () => {
    const cid = await creditDebloque({ ...PRODUIT_CREDIT, epargneValeur: 0 });
    const j = _etat().journees.at(-1)!, c = _etat().credits.find((x) => x.id === cid)!, cap = c.montant;
    const ecart = Math.round((Date.parse(`${c.echeancier[0]!.date}T00:00:00Z`) - Date.parse(`${j.date}T00:00:00Z`)) / 86400000);
    for (const e of c.echeancier) e.date = new Date(Date.parse(`${e.date}T00:00:00Z`) - (ecart + 10) * 86400000).toISOString().slice(0, 10);   // 10 jours de retard : 5 %
    await connecter("bkasongo");
    await api.balanceAgee.lancer({ date: j.date });
    await api.provisions.provisionner({ date: j.date, credits: [cid] });
    await comptabiliserJournee(j.id, _etat().sessions.find((x) => x.journeeId === j.id && x.statut !== "fermee")!.id);
    await connecter("plumbala");
    const r = await api.etatsFinanciers.annexe({ exercice: "2026", du: "2026-01-01", au: "2026-11-05", annexe: "pertes-prets" });
    if (r.forme !== "tableau") throw new Error("forme");
    const p5 = Math.floor(cap * 5 / 100);
    expect([r.colonnes.map((x) => x.titre), r.totaux, r.lignes.map((x) => x.valeurs)]).toEqual([["Exercice", "Exercice précédent"], [], [[p5, 0], [0, 0], [0, 0], [0, 0], [p5, 0], [cap, 0]]]);   // comme le serveur
  });

  it("risques financiers généraux (PCCI 14.4.2, point 6 ; registre T341) : le compte 180 indiqué à part dans l'annexe, comme le serveur", async () => {
    const { j, s } = await journeeOuverte();
    const ln = (compte: string, sens: "D" | "C") => ({ compte, sens, devise: "CDF" as const, montant: 750000, montantCdf: 750000 });
    _poster({ journal: "OD", journeeId: j.id, libelle: "Provision pour risques financiers généraux", piece: "ESSAI-180", saisiPar: 1, validePar: 2, lignes: [ln("6900", "D"), ln("180", "C")] });
    await connecter("plumbala");
    const etat = async () => { const r = await api.etatsFinanciers.annexe({ exercice: "2026", du: "2026-01-01", au: "2026-11-05", annexe: "risques-generaux" });
      if (r.forme !== "tableau") throw new Error("forme"); return r; };
    expect((await etat()).lignes.map((x) => x.valeurs)).toEqual([[0, 0]]);                // rien de définitif avant la comptabilisation (T13)
    await comptabiliserJournee(j.id, s.id);
    const r = await etat();
    expect([r.titre, r.colonnes.map((x) => x.titre), r.lignes.map((x) => [x.libelle.endsWith("(compte 180)"), x.valeurs])])
      .toEqual(["RISQUES FINANCIERS GENERAUX (PCCI 14.4.2, point 6)", ["Exercice", "Exercice précédent"], [[true, [750000, 0]]]]);
  });

  it("date d'arrêté avec la date de clôture dans la liasse (PCCI § 3.5, al. 3 ; registre T344) : page de garde et cartouche de chaque état ; sans date d'arrêté ou avant la clôture, refusée", () => {
    const e = { institution: "COOPEC Exemple", sigle: "CE", agrement: "A-1", adresse: "Kinshasa", du: "2026-01-01", au: "2026-12-31", exercice: 2026 };
    const d = { bilan: { actif: [], passif: [], totalActif: { n: 0, n1: 0 }, totalPassif: { n: 0, n1: 0 } }, horsBilan: { postes: [] }, resultat: { lignes: [] }, flux: { lignes: [] },
      annexes: [{ titre: "Crédits", sections: [] }] };
    expect(() => liasseClasseur(e, d)).toThrow("À remplir : Date d'arrêté.");
    expect(() => liasseClasseur({ ...e, arrete: "2026-12-30" }, d)).toThrow("Date d'arrêté : pas avant la date de clôture.");
    const f = liasseClasseur({ ...e, arrete: "2027-03-15" }, d), mention = "date de clôture : 31/12/2026 ; date d'arrêté : 15/03/2027";
    expect(f.map((x) => [x.nom, x.lignes.some((l) => l.cellules.some((c) => typeof c === "string" && c.includes(mention)))]))
      .toEqual(["Garde", "Bilan-Actif", "Bilan-Passif", "Hors-Bilan", "Résultat", "TFT", "Note 1"].map((nom) => [nom, true]));
  });

  it("transactions avec les parties liées (PCCI 14.4.2, point 8 ; registre T342) : montant des apparentés, total de l'institution et pourcentage, comme le serveur", async () => {
    const cid = await creditDebloque();
    const j = _etat().journees.at(-1)!, ss = _etat().sessions.find((x) => x.journeeId === j.id && x.statut !== "fermee");
    const c = _etat().credits.find((x) => x.id === cid)!, t = _etat().tiers.find((x) => x.id === c.tiersId)!, k = _etat().comptes.find((x) => x.tiersId === t.id && x.devise === "CDF")!;
    const ln = (compte: string, sens: "D" | "C", montant: number, contrat?: string) => ({ compte, sens, devise: "CDF" as const, montant, montantCdf: montant, contrat });
    _poster({ journal: "OD", journeeId: j.id, libelle: "Intérêts perçus et dépôt", piece: "ESSAI-PL", saisiPar: 1, validePar: 2,
      lignes: [ln("570", "D", 650000), ln("7110", "C", 250000, `credit:${cid}`), ln(k.pcci, "C", 400000, `depot:${k.id}`)] });
    await comptabiliserJournee(j.id, ss!.id);
    await connecter("plumbala");
    const etat = async () => { const r = await api.etatsFinanciers.annexe({ exercice: "2026", du: "2026-01-01", au: "2026-11-05", annexe: "parties-liees" });
      if (r.forme !== "tableau") throw new Error("forme"); return r; };
    const avant = await etat();                                                       // aucun apparenté : rien aux parties liées
    expect([avant.titre, avant.colonnes.map((x) => [x.titre, x.type]), avant.lignes.length, avant.lignes.every((x) => x.valeurs[0] === 0 && x.valeurs[2] === 0),
      avant.lignes[0]!.valeurs[1]]).toEqual(["TRANSACTIONS AVEC DES PARTIES LIEES (PCCI 14.4.2, point 8)",
      [["Parties liées", "montant"], ["Total de l'institution", "montant"], ["Pourcentage", "taux"]], 6, true, c.montant]);
    t.apparente = "administrateur";
    const r = await etat(), [prets, depots, produits, pertes, provision, engagements] = r.lignes.map((x) => x.valeurs);
    expect([prets, depots![0]! >= 400000, produits![0], [pertes![0], provision![0], engagements![0]],
      r.lignes.every(({ valeurs: [a, b, p] }) => a! <= b! && p === (b! > 0 ? Math.floor((a! * 20000 + b!) / (2 * b!)) / 100 : 0))])
      .toEqual([[c.montant, c.montant, 100], true, 250000, [0, 0, 0], true]);
    expect(produits![2]).toBe(Math.floor((250000 * 20000 + produits![1]!) / (2 * produits![1]!)) / 100);
  });

  it("ventilation par agents économiques (PCCI § 10.2 ; registre T346) : crédits, dépôts et engagements par signature dans la catégorie du client, en CDF au cours de la date", async () => {
    const cid = await creditDebloque();
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!, mw = E.tiers.find((t) => t.numero === "0412-000319")!, lu = E.tiers.find((t) => t.numero === "0412-000320")!;
    await connecter("bkasongo");
    const ce = (await api.engagements.beneficiaire(mw.id)).comptes.find((x) => x.devise === "USD")!;
    await api.engagements.enregistrer({ tiersId: mw.id, reference: "ES-AE", type: "aval", description: "Aval", montant: 100000, duree: 6, compteEpargneId: ce.id, compteGarantiId: ce.id,
      consultationCrLe: "2026-11-04", consultationCrRef: "CR-AE", consentementLe: "2026-11-03", consentementRef: "CS-AE" });
    Object.assign(mw, { type: "morale", typeClient: "Administration centrale" }); Object.assign(lu, { type: "morale", typeClient: "Entreprises privées" });
    await connecter("plumbala");
    const r = await api.etatsFinanciers.annexe({ exercice: "2026", du: "2026-01-01", au: "2026-11-05", annexe: "agents-economiques" });
    if (r.forme !== "tableau") throw new Error("forme");
    const usd = E.coursListe.filter((x) => x.devise === "USD" && x.jour <= "2026-11-05").sort((a, b) => b.jour.localeCompare(a.jour))[0]!.cours;
    expect([r.titre, r.colonnes.map((x) => [x.titre, x.type]), r.lignes.map((x) => x.libelle)]).toEqual(["VENTILATION PAR AGENTS ECONOMIQUES (PCCI § 10.2)",
      [["Crédits", "montant"], ["Dépôts", "montant"], ["Engagements par signature", "montant"]],
      ["Banques commerciales et autres intermédiaires financiers", "Organes faîtiers et autres institutions de microfinance", "Autres COOPEC et IMF",
        "Institutions financières non bancaires", "Administration centrale", "Administrations provinciales ou locales", "Entreprises publiques", "Entreprises privées",
        "Institutions sans but lucratif", "Ménages"]]);
    const v = Object.fromEntries(r.lignes.filter((x) => x.valeurs.some((y) => y)).map((x) => [x.libelle, x.valeurs]));
    expect(v).toEqual({ "Administration centrale": [0, 125000000 + Math.round(52000 * usd), Math.round(100000 * usd)], "Entreprises privées": [0, 8500000, 0],
      "Ménages": [c.montant, 341250000 + Math.round(1428600 * usd), 0] });
    expect(r.totaux).toEqual([0, 1, 2].map((k) => r.lignes.reduce((t, x) => t + x.valeurs[k]!, 0)));
    lu.typeClient = "Autre";                                                   // catégorie hors du § 10.2 : ligne « Non renseigné »
    const r2 = await api.etatsFinanciers.annexe({ exercice: "2026", du: "2026-01-01", au: "2026-11-05", annexe: "agents-economiques" });
    expect(r2.forme === "tableau" && r2.lignes.at(-1)).toEqual({ libelle: "Non renseigné", valeurs: [0, 8500000, 0] });
  });

  it("états par durée (B27 ; PCCI § 10.6 et 10.7) : crédit débloqué classé par durée initiale et par durée résiduelle", async () => {
    const cid = await creditDebloque();
    const c = _etat().credits.find((x) => x.id === cid)!, montant = c.montant;
    await connecter("plumbala");
    const etat = (annexe: string) => api.etatsFinanciers.annexe({ exercice: "2026", du: "2026-01-01", au: "2026-11-05", annexe });
    const ini = await etat("durees-initiales");
    if (ini.forme !== "tableau") throw new Error("forme");
    expect(ini.colonnes.map((x) => x.titre)).toEqual(["1 mois au plus", "Plus de 1 mois à 3 mois", "Plus de 3 mois à 6 mois", "Plus de 6 mois", "Total"]);
    expect([ini.totaux, ini.lignes[0]!.libelle, ini.lignes[0]!.valeurs, ini.lignes.slice(1).every((x) => x.valeurs.every((v) => v === 0))])
      .toEqual([[], "Emplois : crédits à la clientèle ou aux membres", [0, 0, 0, montant, montant], true]);   // comme le serveur
    const residuelle = async () => { const r = await etat("durees-residuelles"); if (r.forme !== "tableau") throw new Error("forme"); return r.lignes[0]!.valeurs; };
    expect(await residuelle()).toEqual([0, 0, 0, montant, montant]);
    for (const e of c.echeancier) if (e.date > "2027-01-05") e.date = "2027-01-05";   // dernière échéance à deux mois
    expect(await residuelle()).toEqual([0, montant, 0, 0, montant]);
    for (const e of c.echeancier) e.date = "2026-11-01";                               // échéance dépassée : première tranche
    expect(await residuelle()).toEqual([montant, 0, 0, 0, montant]);
  });

  it("remboursement au guichet (S76, p. 87 et 88) : retard, pénalité (CR-7), ordre (CR-20), anticipation (Instr. BCC 38, art. 11 et 14), appoint (S76-8), crédit soldé", async () => {
    const cid = await creditDebloque({ ...PRODUIT_CREDIT, penaliteRetard: 3, interetAnticipation: true });
    const c = _etat().credits.find((x) => x.id === cid)!;
    for (const e of c.echeancier) { const [a, m, j] = e.date.split("-").map(Number) as [number, number, number]; e.date = new Date(Date.UTC(a, m - 3, j)).toISOString().slice(0, 10); }
    expect((await api.remboursementsCredit.creditsDuClient(1)).map((x) => x.id)).toEqual([cid]);
    let d = await api.remboursementsCredit.detail(cid);
    const e1 = d.echeancier[0]!;
    expect([d.joursRetard, d.degre, e1.date]).toEqual([31, "Douteux", "2026-10-05"]);   // comme le serveur
    expect(d.du.penalite).toBe(Math.round(e1.capital * 0.03 * 31 / 30));
    expect(d.ordre[0]).toBe("capital");
    const base = { mandataire: "Moi-même", montant: 5000000, coupures: { 20000: 2, 10000: 1 } as Comptage };
    await expect(api.remboursementsCredit.rembourserCaisse(cid, { ...base, cle: cle(), mandataire: " " })).rejects.toThrow("Mandataire");
    await expect(api.remboursementsCredit.rembourserCaisse(cid, { ...base, cle: cle(), coupures: { 20000: 2 } })).rejects.toThrow("billetage");
    await expect(api.remboursementsCredit.rembourserCaisse(cid, { ...base, cle: cle(), repartition: { penalite: 5000000 } })).rejects.toThrow("dû échu");
    const p = await api.remboursementsCredit.proposer(cid, { montant: 5000000 });
    expect([p.capital, p.interet, p.capitalAnticipe]).toEqual([5000000, 0, 0]);
    const o = await api.remboursementsCredit.rembourserCaisse(cid, { ...base, cle: cle(), repartition: { interet: 2500000, capital: 2500000 } });
    expect([o.type, o.montant]).toEqual(["remboursement_credit", 5000000]);
    d = await api.remboursementsCredit.detail(cid);
    expect([d.capitalRestant, d.dernierPaiement]).toEqual([97500000, "2026-11-05"]);
    const tout = d.toutSurLeCredit;
    const cp = billets(Object.fromEntries([20000, 10000, 5000, 1000, 500, 200, 100, 50].map((v) => [v, 1e6])), tout);   // le client apporte ses billets
    if (tout % 5000) cp[50] = (cp[50] ?? 0) + 1;
    await expect(api.remboursementsCredit.proposer(cid, { montant: tout + 1 })).rejects.toThrow("au plus le reste dû");
    await api.remboursementsCredit.rembourserCaisse(cid, { cle: cle(), mandataire: "Moi-même", montant: tout, coupures: cp });
    expect(c.statut).toBe("solde");
    expect(_etat().blocages.filter((b) => b.garantieDe === cid && !b.fin)).toHaveLength(0);
    await connecter("jpmukendi");
    expect((await api.centraleRisques.evenements("2026-01-01", "2026-12-31", "a_declarer")).filter((x) => x.typeLibelle === "Remboursement total")).toHaveLength(1);   // CR-10
    await connecter("engalula");
    const st = await api.remboursementsCredit.situation(cid);
    expect([st.reel.length, st.reel[1]!.repartition.anticipation! > 0, st.reel[1]!.capitalRestant]).toEqual([2, true, 0]);
    expect(await soldeCdfGrandLivre()).toBe(0);
    await expect(api.remboursementsCredit.rembourserCaisse(cid, { ...base, cle: cle() })).rejects.toThrow("pas en cours");
    expect((await api.remboursementsCredit.ajouterMemo(cid, { texte: "Client prévenu" }))[0]!.texte).toBe("Client prévenu");
  });

  it("V054-1, V054-4 : conditions de pénalité figées sur le crédit à la mise en place ; la modification du produit vaut pour les crédits établis après (Code civil, livre III, art. 33 et 50 ; registre T380), comme le serveur", async () => {
    const cid = await creditDebloque({ ...PRODUIT_CREDIT, penaliteRetard: 3, penaliteAnticipation: 10, interetAnticipation: true });
    const c = _etat().credits.find((x) => x.id === cid)!, pid = c.produitId;
    await connecter("jpmukendi");
    await api.produitsCredit.enregistrer({ ...PRODUIT_CREDIT, penaliteRetard: 5, penaliteAnticipation: 20, interetAnticipation: false }, pid);
    // un crédit établi après la modification prend les nouvelles conditions
    const objet = c.objetId;
    await connecter("bkasongo");
    const ctx = await api.dossiers.contexte();
    const pr = ctx.provinces.find((x) => x.nom === "Kinshasa")!.id, vi = ctx.villes.find((x) => x.provinceId === pr)!.id;
    const e = { nbHommes: 0, nbFemmes: 1, montantHommes: 0, montantFemmes: 100000000, nbGroupes: 0 };
    const x = await api.dossiers.demander({ produitId: pid, tiersId: 1, duree: 12, provinceId: pr, villeId: vi, ...e, ressaisie: e, consentementLe: "2026-11-01", consentementRef: "CR-1", ...(await infosCredit(objet)) });
    await connecter("stshibanda");
    await api.dossiers.controler(x.id, VERIF);
    await connecter("jpmukendi");
    const n = (await api.dossiers.approuver(x.id, { montantApprouve: 100000000, ...DECISION })).creditId!;
    const nc = _etat().credits.find((y) => y.id === n)!;
    expect([nc.penaliteRetard, nc.penaliteAnticipation, nc.interetAnticipation]).toEqual([5, 20, false]);
    expect((await api.deblocage.contrat(n)).penaliteAnticipation).toBe(0);   // case NON : 0, comme le calcul
    for (const e of c.echeancier) { const [a, m, j] = e.date.split("-").map(Number) as [number, number, number]; e.date = new Date(Date.UTC(a, m - 3, j)).toISOString().slice(0, 10); }
    await connecter("engalula");
    const d = await api.remboursementsCredit.detail(cid);
    expect(d.du.penalite).toBe(Math.round(d.echeancier[0]!.capital * 0.03 * 31 / 30));   // 3 %, pas 5 %
    const r = await api.remboursementsCredit.proposer(cid, { montant: d.toutSurLeCredit });
    expect(r.anticipation).toBe(Math.round((d.interetRestant - d.du.interet!) * 0.1));    // 10 % des intérêts restant dus, pas 0
    expect(r.anticipation).toBeGreaterThan(0);
    const k = await api.deblocage.contrat(cid);
    expect([k.penaliteRetard, k.penaliteAnticipation]).toEqual([3, 10]);
    await connecter("bkasongo");
    expect((await api.remboursementsCredit.consultation(cid)).interetAnticipation).toBe(true);
  });

  it("V055-2 : capital soldé, intérêts encore dus : l'avis de remboursement porte la réserve des intérêts (Code civil, livre III, art. 481 ; registre T384)", async () => {
    const cid = await creditDebloque();
    const c = _etat().credits.find((x) => x.id === cid)!;
    for (const e of c.echeancier) e.date = "2026-10-05";   // tout est échu
    let d = await api.remboursementsCredit.detail(cid);
    const cap = d.du.capital!, moitie = Math.round(cap / 2);
    const payer = (capital: number) => api.remboursementsCredit.rembourserCaisse(cid, { cle: cle(), mandataire: "Moi-même", montant: capital,
      coupures: billets(Object.fromEntries([20000, 10000, 5000, 1000, 500, 200, 100, 50].map((v) => [v, 1e6])), capital), repartition: { capital } });
    await payer(moitie);
    let st = await api.remboursementsCredit.situation(cid);
    expect(st.reel.at(-1)!.capitalRestant).toBeGreaterThan(0);   // capital encore dû : pas de réserve sur l'avis
    await payer(cap - moitie);
    st = await api.remboursementsCredit.situation(cid);
    d = await api.remboursementsCredit.detail(cid);
    expect([st.reel.at(-1)!.capitalRestant, d.interetRestant > 0, c.statut]).toEqual([0, true, "debloque"]);   // l'avis porte « Réserve des intérêts restant dus »
  });

  it("déblocage en espèces au seuil (Instr. BCC 15 bis, art. 4, 6 et 7 ; registre E01-5) : transmis à l'examen renforcé, autorisé, puis débloqué", async () => {
    const cid = await creditVise();
    await connecter("engalula");
    await api.deblocage.encaisserFrais(cid);
    const net = (await api.deblocage.detail(cid)).retenues.net, s = (await api.caisses.duCaissier())!, cp = billets(await api.caisses.theorique(s.id, "CDF"), net);
    const Ec = _etat(); Ec.coursListe = Ec.coursListe.map((x) => (x.devise === "USD" ? { ...x, cours: 0.3 } : x));   // essai : le net remis dépasse 10 000 USD
    await expect(api.deblocage.debloquerCaisse(cid, { cle: cle(), coupures: cp })).rejects.toThrow("Examen renforcé requis");
    const e = await api.conformite.demander({ cle: cle(), type: "deblocage_credit", tiersId: 1, compteId: null, montant: net, devise: "CDF", motif: "" });
    expect([e.statut, e.typeLibelle]).toEqual(["a_examiner", "Déblocage de crédit"]);
    await expect(api.deblocage.debloquerCaisse(cid, { cle: cle(), coupures: cp })).rejects.toThrow("attend la conformité");
    await connecter("rngoy");
    await api.conformite.examiner(e.id, { decision: "autorise", origineFonds: "Crédit octroyé", destinationFonds: "Fonds de commerce", objet: "Déblocage du crédit" });
    await connecter("engalula");
    expect((await api.deblocage.debloquerCaisse(cid, { cle: cle(), coupures: cp })).type).toBe("deblocage_credit");
    await connecter("rngoy");
    expect((await api.conformite.lister("autorise"))[0]!.operationFaite).toBe(true);
  });

  it("remettant (Instr. BCC 15, art. 9, 12, 29 et 61 ; loi 22/068, art. 32) : celui qui verse pour le titulaire au seuil de l'examen est identifié, copie de sa pièce", async () => {
    const cid = await creditDebloque();
    const c = _etat().credits.find((x) => x.id === cid)!;
    for (const e of c.echeancier) { const [a, m, j] = e.date.split("-").map(Number) as [number, number, number]; e.date = new Date(Date.UTC(a, m - 3, j)).toISOString().slice(0, 10); }
    const autoriser = async (d: { type: "depot" | "remboursement_credit"; montant: number; devise: string; compteId?: number }) => {
      const e = await api.conformite.demander({ tiersId: 1, ...d, cle: cle() });
      await connecter("rngoy");
      await api.conformite.examiner(e.id, { decision: "autorise", origineFonds: "Vente de stock", destinationFonds: "Épargne", objet: "Versement" });
      await connecter("engalula");
    };
    const remettant = { ...REP, qualite: "", nom: "Kabongo", postnom: "", prenom: "Paul", pieceType: "Passeport", pieceNumero: "OP77", copiePiece: PNG };
    const op = { compteId: 1, montant: 1000000, coupures: { 100: 100 }, mandataire: "Kabongo Paul" };
    await autoriser({ type: "depot", compteId: 1, montant: 1000000, devise: "USD" });
    await expect(api.guichet.depot({ cle: cle(), ...op })).rejects.toThrow("Remettant : identité et copie de la pièce");
    await expect(api.guichet.depot({ cle: cle(), ...op, remettant: { ...remettant, copiePiece: undefined } })).rejects.toThrow("Remettant : copie de la pièce d'identité à charger");
    await expect(api.guichet.depot({ cle: cle(), ...op, remettant: { ...remettant, naissance: "" } })).rejects.toThrow("Remettant : à remplir : date de naissance");
    const o = await api.guichet.depot({ cle: cle(), ...op, remettant });
    expect(_etat().remettants!.filter((x) => x.operationId === o.id).map((x) => [x.nom, x.pieceNumero, !!x.copiePiece])).toEqual([["Kabongo", "OP77", true]]);
    await autoriser({ type: "depot", compteId: 1, montant: 1000000, devise: "USD" });
    expect((await api.guichet.depot({ cle: cle(), ...op, mandataire: "" })).statut).toBe("validee");   // versé par le titulaire
    const cdf = (await api.tiers.comptes(1)).find((x) => x.devise === "CDF")!.id;
    await expect(api.guichet.depot({ cle: cle(), compteId: cdf, montant: 500000, coupures: { 5000: 1 }, mandataire: "Kabongo Paul", remettant: { ...remettant, copiePiece: undefined } }))
      .rejects.toThrow("copie de la pièce");   // sous le seuil, un remettant fourni est contrôlé
    await api.guichet.depot({ cle: cle(), compteId: 1, montant: 999000, coupures: { 100: 99, 50: 1, 20: 2 }, mandataire: "" });   // 9 990 USD : le remboursement passe le seuil
    const rb = { montant: 5000000, coupures: { 20000: 2, 10000: 1 } as Comptage };
    await autoriser({ type: "remboursement_credit", montant: 5000000, devise: "CDF" });
    await expect(api.remboursementsCredit.rembourserCaisse(cid, { cle: cle(), ...rb, mandataire: "Kabongo Paul" })).rejects.toThrow("Remettant : identité");
    expect((await api.remboursementsCredit.rembourserCaisse(cid, { cle: cle(), ...rb, mandataire: "Le titulaire" })).statut).toBe("validee");
  });

  it("remboursement par banque (S55, p. 63) : compte bancaire dans la devise, date de règlement au plus la journée", async () => {
    const cid = await creditDebloque();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    const b = { banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "" };
    await api.banques.enregistrerCompte({ ...b, compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    await api.banques.enregistrerCompte({ ...b, compte: "56010003", numeroBancaire: "R-CDF-1", devise: "CDF" });
    await connecter("plumbala");
    const cbs = (await api.banqueOperations.lire()).comptes, usd = cbs.find((x) => x.devise === "USD")!.id, cdf = cbs.find((x) => x.devise === "CDF")!.id;
    const p = { mandataire: "Moi-même", compteBancaireId: cdf, montant: 1000000 };
    await expect(api.remboursementsCredit.rembourserBanque(cid, { ...p, compteBancaireId: usd })).rejects.toThrow("devise du crédit");
    await expect(api.remboursementsCredit.rembourserBanque(cid, { ...p, dateReglement: "2026-11-06" })).rejects.toThrow("pas après");
    const r = await parLaFile<{ mode: string; repartition: Record<string, number> }>(await api.remboursementsCredit.rembourserBanque(cid, p));
    expect([r.mode, r.repartition.capitalAnticipe]).toEqual(["banque", 1000000]);
    expect(await soldeCdfGrandLivre()).toBe(0);
  });

  it("déblocage sur compte d'épargne (S105, p. 124 et 157) et remboursement par prélèvement (S106, p. 125 et 157)", async () => {
    const cid = await creditVise();
    await connecter("plumbala");
    const d = await api.deblocage.detail(cid);
    const tid = d.tiersId, compteDe = async () => (await api.remboursementsCredit.comptesClient(tid)).find((x) => x.numero === d.comptePositionnement)!;
    const avant = (await compteDe()).solde;
    const x = await parLaFile<{ statut: string; compteCredite: string; piece: string }>(await api.deblocage.debloquerEpargne(cid));   // un seul Débloquer (plan 6.7)
    expect([x.statut, x.compteCredite, x.piece.includes("OD")]).toEqual(["debloque", d.comptePositionnement, true]);
    const k = await compteDe();
    expect(k.solde - avant).toBeGreaterThanOrEqual(d.retenues.net);
    const p = { mandataire: "Moi-même", compteId: k.id, montant: 1000000, ordreClient: "Ordre écrit du 14/11/2026" };
    await expect(api.remboursementsCredit.rembourserEpargne(cid, { ...p, compteId: 0 })).rejects.toThrow("Compte Client");
    await expect(api.remboursementsCredit.rembourserEpargne(cid, { ...p, ordreClient: " " })).rejects.toThrow("Ordre du client");
    await expect(api.remboursementsCredit.rembourserEpargne(cid, { ...p, montant: k.disponible + 100 })).rejects.toThrow("solde disponible");
    await expect(api.remboursementsCredit.rembourserEpargne(cid, { ...p, dateReglement: "2026-11-06" })).rejects.toThrow("pas après");
    const r = await parLaFile<{ mode: string; piece: string; montant: number }>(await api.remboursementsCredit.rembourserEpargne(cid, p));
    expect([r.mode, r.piece.includes("OD"), r.montant]).toEqual(["epargne", true, 1000000]);
    expect(k.solde - (await compteDe()).solde).toBe(1000000);
    expect(await soldeCdfGrandLivre()).toBe(0);
    await connecter("engalula");
    await expect(api.deblocage.debloquerEpargne(cid)).rejects.toThrow();
  });

  it("état de crédit (S93, p. 115 et 116) : période sur la date d'approbation, date fixe, filtres, situation du remboursement (S93-1 à S93-4)", async () => {
    const cid = await creditDebloque();
    await connecter("bkasongo");
    const x = (await api.etatCredits.situation({ du: "2026-11-01", au: "2026-11-05" }))[0]!;
    expect([x.id, x.dateApprobation, x.statut, x.capitalRestant, x.joursRetard, x.degre]).toEqual([cid, "2026-11-05", "Débloqué", 100000000, 0, "Sains"]);   // comme le serveur
    expect(await api.etatCredits.situation({ du: "2026-11-06", au: "2026-11-30" })).toEqual([]);
    expect((await api.etatCredits.situation({ mode: "date", date: "2026-11-05", niveau: "comite" }))[0]!.id).toBe(cid);
    expect(await api.etatCredits.situation({ du: "2026-11-01", au: "2026-11-05", operateur: ">", montant: 100000000 })).toEqual([]);
    await expect(api.etatCredits.situation({ du: "2026-11-06", au: "2026-11-05" })).rejects.toThrow("Date début");
  });

  it("nantissement du matériel professionnel (A4, P3 ; loi 11/020, art. 49 à 51) : mentions, inscription cinq ans, renouvellement, libération", async () => {
    const cid = await creditDebloque();
    await connecter("bkasongo");
    const c = _etat().credits.find((x) => x.id === cid)!, t = _etat().tiers.find((x) => x.id === c.tiersId)!;
    Object.assign(t, { adresse: "N° 12, avenue Kasa-Vubu, Matete", profession: "Menuisier" });
    const j = (await api.journees.courante())!.date;
    const b = { acte: "sous_seing_prive", nonGreve: true, description: "Raboteuse électrique", emplacement: "Atelier", deplacable: false, montant: 50000000,
      exigibilite: "Échéances mensuelles", registre: "Registre du commerce, Kinshasa", inscriptionNumero: "NM-0042", inscriptionLe: j };
    await expect(api.garanties.ajouterMateriel(cid, { ...b, nonGreve: false })).rejects.toThrow("non grevé");
    await expect(api.garanties.ajouterMateriel(cid, { ...b, description: " " })).rejects.toThrow("Description");
    await expect(api.garanties.ajouterMateriel(cid, { ...b, inscriptionLe: "" })).rejects.toThrow("Date d'inscription");
    const s = await api.garanties.ajouterMateriel(cid, b);
    const n = s.nantissements[0]!;
    expect([n.echeance, n.perimee, s.constituant.profession]).toEqual([`${Number(j.slice(0, 4)) + 5}${j.slice(4)}`, false, "Menuisier"]);
    await expect(api.garanties.renouvelerMateriel(n.id, { inscriptionNumero: "NM-0043", inscriptionLe: j })).rejects.toThrow("après la dernière inscription");
    await api.garanties.libererMateriel(n.id, {});
    await expect(api.garanties.renouvelerMateriel(n.id, { inscriptionNumero: "NM-0043", inscriptionLe: j })).rejects.toThrow("déjà libéré");
  });
  it("hypothèque sur le crédit qu'elle couvre (PCCI § 10.8 ; Instr. BCC 34, tableau, V.7 ; registre T347) : inscription, hors bilan, rapport, libération", async () => {
    const cid = await creditDebloque();
    await connecter("bkasongo");
    const E = _etat(), j = (await api.journees.courante())!.date;
    const hb = () => E.ecritures.flatMap((e) => e.lignes).filter((l) => l.compte.startsWith("0112")).reduce((t, l) => t + (l.sens === "C" ? l.montant : -l.montant), 0), avant = hb();
    const b = { description: "Parcelle, avenue Kasa-Vubu", montant: 30000000, inscriptionNumero: "HY-0012", inscritLe: j };
    await expect(api.garanties.ajouterHypotheque(cid, { ...b, inscriptionNumero: " " })).rejects.toThrow("N° d'inscription");
    await expect(api.garanties.ajouterHypotheque(cid, { ...b, inscritLe: "" })).rejects.toThrow("Date d'inscription");
    await expect(api.garanties.ajouterHypotheque(cid, { ...b, inscritLe: "2099-01-01" })).rejects.toThrow("pas après la journée ouverte");
    await expect(api.garanties.ajouterHypotheque(cid, { ...b, montant: 0 })).rejects.toThrow("Montant garanti");
    await expect(api.garanties.ajouterHypotheque(cid, { ...b, description: "" })).rejects.toThrow("Description du bien");
    const s = await api.garanties.ajouterHypotheque(cid, b);
    expect([s.total, s.piece !== "", hb() - avant]).toEqual([30000000, true, 30000000]);   // comme le serveur
    const h = (await api.garanties.ensemble(cid)).garanties.find((x) => x.nature === "hypotheque")!;
    expect([h.libelle, h.compte, h.ajoute, h.reste, h.inscriptionNumero]).toEqual(["Hypothèque", "Parcelle, avenue Kasa-Vubu", 30000000, 30000000, "HY-0012"]);
    expect((await api.garanties.rapport("hypotheque", j, j)).map((x) => [x.compte, x.ajoute])).toEqual([["HY-0012", 30000000]]);
    await api.garanties.liberer(h.id!, { montant: 30000000 });
    expect([(await api.garanties.ensemble(cid)).garanties.find((x) => x.nature === "hypotheque")!.reste, hb() - avant]).toEqual([0, 0]);
  });
  it("caution et nantissement (S94, p. 116 à 118) : blocage chez la caution, hors bilan 0112/091, dépôt de garantie, libération partielle et totale, rapport", async () => {
    const cid = await creditDebloque();
    await connecter("bkasongo");
    const E = _etat(), mw = E.tiers.find((t) => t.numero === "0412-000319")!.id, num = (n: string) => E.comptes.find((k) => k.numero === n)!.id;
    const k2 = num("0412-000319-02"), dispo = async () => (await api.tiers.comptes(mw)).find((x) => x.id === k2)!.disponible;
    const disp = await dispo(), base = { type: "caution", cautionId: mw, compteId: k2, montant: 1000000 };
    await expect(api.garanties.ajouter(cid, { ...base, cautionId: 1, compteId: num("0412-000318-02") })).rejects.toThrow("autre client");
    await expect(api.garanties.ajouter(cid, { ...base, compteId: num("0412-000319-01") })).rejects.toThrow("devise du crédit");
    await expect(api.garanties.ajouter(cid, { ...base, montant: disp + 1 })).rejects.toThrow("disponible");
    let s = await api.garanties.ajouter(cid, base);
    expect([s.total, s.garanties[0]!.reste, s.piece !== ""]).toEqual([1000000, 1000000, true]);   // comme le serveur
    expect(await dispo()).toBe(disp - 1000000);
    const hb = () => E.ecritures.flatMap((e) => e.lignes).filter((l) => l.compte.startsWith("0112")).reduce((t, l) => t + (l.sens === "C" ? l.montant : -l.montant), 0);
    expect(hb()).toBe(1000000);
    const gid = s.garanties[0]!.id;
    await expect(api.garanties.liberer(gid, { montant: 1000001 })).rejects.toThrow("au plus ce qui reste");
    const r = await api.garanties.liberer(gid, { montant: 400000 });
    expect(["totalLibere" in r ? r.totalLibere : 0, await dispo()]).toEqual([400000, disp - 600000]);
    await api.garanties.liberer(gid, { montant: 600000 });
    expect([E.blocages.filter((b) => b.garantieDe === cid && b.compteId === k2 && !b.fin).length, hb()]).toEqual([0, 0]);
    s = await api.garanties.ajouter(cid, { type: "depot_garantie", compteId: num("0412-000318-02"), montant: 500000 });
    expect([s.total, s.piece]).toEqual([500000, ""]);
    const e = await api.garanties.ensemble(cid);   // plan 6.12, comme le serveur
    expect([e.garanties.map((x) => [x.libelle, x.ajoute, x.reste]), e.total]).toEqual([[["Épargne obligatoire", 10000000, 10000000], ["Caution", 1000000, 0], ["Dépôt complémentaire", 500000, 500000]], 10500000]);
    const l = await api.garanties.rapport("caution", "2026-11-01", "2026-11-05");
    expect([l[0]!.numeroMembre, l[0]!.numeroCredit, l[0]!.ajoute, l[0]!.libere, l[0]!.reste]).toEqual(["0412-000319", "0412/L001/00001", 1000000, 1000000, 0]);
    expect(await soldeCdfGrandLivre()).toBe(0);
  });

  it("Centrale des risques : sûretés dès l'autorisation, épargne bloquée en garantie, échéance impayée le lendemain, date initiale d'un crédit prorogé (registre T274 ; Instr. BCC 05, art. 1er ; Instr. BCC 003, art. 6), comme le serveur", async () => {
    const cid = await creditMisEnPlace();
    await connecter("bkasongo");
    const E = _etat(), mw = E.tiers.find((t) => t.numero === "0412-000319")!.id, k2 = E.comptes.find((k) => k.numero === "0412-000319-02")!.id;
    await api.garanties.ajouter(cid, { type: "caution", cautionId: mw, compteId: k2, montant: 1000000, dateOperation: "2026-11-03" });
    const cr = async (t: string) => { await connecter("jpmukendi"); return (await api.centraleRisques.evenements("2026-01-01", "2026-11-05")).filter((x) => x.type === t).map((x) => [x.typeLibelle, x.date, x.montant]); };
    expect([await cr("garantie"), await cr("autorisation")]).toEqual([[], []]);   // crédit pas encore autorisé
    await connecter("lkabeya");
    await api.visasCredit.viser(cid, "service_financier", { avis: "accepte" });
    expect(await cr("garantie")).toEqual([["Garantie constituée", "2026-11-05", 1000000]]);   // datée de l'autorisation, après son ajout
    // Crédit autorisé dès le visa du service financier (Instr. BCC 05, annexe I, art. 3, 6° et art. 4, 2° ; registre T276)
    expect(await cr("autorisation")).toEqual([["Crédit autorisé", "2026-11-05", E.credits.find((x) => x.id === cid)!.montant]]);
    await api.centraleRisques.declarer({ evenements: [{ type: "autorisation", objetId: cid }], date: "2026-11-05", reference: "CR-AUT-1" });
    expect((await api.centraleRisques.evenements("2026-11-05", "2026-11-05", "declare")).map((x) => x.referenceDeclaration)).toEqual(["CR-AUT-1"]);
    await connecter("engalula");
    await api.deblocage.encaisserFrais(cid);
    _etat().credits.find((c) => c.id === cid)!.contratRemisLe = "2026-01-01";   // Instr. BCC 40, art. 14 (q20)
    const net = (await api.deblocage.detail(cid)).retenues.net, s = (await api.caisses.duCaissier())!;
    await api.deblocage.debloquerCaisse(cid, { cle: cle(), coupures: billets(await api.caisses.theorique(s.id, "CDF"), net) });
    expect(await cr("blocage_garantie")).toEqual([["Épargne bloquée en garantie", "2026-11-05", 10000000]]);
    await connecter("jpmukendi");   // une sûreté n'est pas une mesure conservatoire (loi 18/019, art. 78) : pas de déclaration à la CIP
    expect((await api.conformite.cip("2000-01-01", "2099-12-31")).filter((x) => x.type === "saisie_blocage")).toEqual([]);
    const gar = E.blocages.find((b) => b.garantieDe === cid)!;
    await expect(api.conformite.declarerCip({ evenements: [{ type: "saisie_blocage", objetId: gar.id }], date: "2026-11-05", reference: "X" })).rejects.toThrow("Événement inconnu.");
    await connecter("bkasongo");
    await api.garanties.liberer(E.garanties[0]!.id, { montant: 400000 });
    expect(await cr("liberation_garantie")).toEqual([["Garantie libérée", "2026-11-05", 400000]]);
    // Première échéance payée à sa date, la deuxième non : impayée le lendemain de sa date
    const c = E.credits.find((x) => x.id === cid)!, [e1, e2] = c.echeancier;
    Object.assign(e1!, { date: "2026-09-26" }); Object.assign(e2!, { date: "2026-10-27" });
    E.remboursementsCredit.push({ id: 900, creditId: cid, ecritureId: 0, operationId: null, date: "2026-09-26", montant: e1!.capital + e1!.interet,
      repartition: { capital: e1!.capital, interet: e1!.interet }, modifie: false, mandataire: "Moi-même", mode: "caisse", compteBancaireId: null, saisiPar: 3 });
    expect(await cr("impaye")).toEqual([["Échéance impayée", "2026-10-28", e2!.capital + e2!.interet]]);
    const l = (await api.centraleRisques.evenements("2026-01-01", "2026-11-05", "a_declarer")).find((x) => x.type === "impaye")!;
    expect([l.objetId, l.enRetard]).toEqual([cid * 10000 + 2, true]);
    await connecter("bkasongo");
    await api.litigieux.proroger(cid, { mois: 2, motif: "Marché incendié", demandeLe: "2026-11-04" });
    expect((await cr("impaye"))[0]![1]).toBe("2026-10-28");   // date de l'échéancier initial
    await api.centraleRisques.declarer({ evenements: [{ type: "impaye", objetId: cid * 10000 + 2 }], date: "2026-11-05", reference: "CR-IMP-1" });
    await expect(api.centraleRisques.declarer({ evenements: [{ type: "impaye", objetId: cid * 10000 + 1 }], date: "2026-11-05", reference: "CR-IMP-2" })).rejects.toThrow("Événement inconnu");
  });

  it("bureaux d'information sur le crédit (Instr. BCC 65, art. 3, 5, 8 et 10 ; registre T387) : extraction du mois, membres d'un groupe, signature, transmission, comme le serveur", async () => {
    const cid = await creditDebloque();
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!;
    const plus = (d: string, n: number) => { const x = new Date(`${d}T00:00:00Z`); x.setUTCDate(x.getUTCDate() + n); return x.toISOString().slice(0, 10); };
    const ecart = Math.round((Date.parse("2026-10-20") - Date.parse(c.echeancier[0]!.date)) / 86400000);
    c.debloqueLe = "2026-10-10"; for (const e of c.echeancier) e.date = plus(e.date, ecart);   // première échéance le 20/10, impayée
    const e1 = c.echeancier[0]!;
    await connecter("jpmukendi");
    const o = await api.bureauxCredit.extraction("2026-10");
    expect([o.echeance, o.enRetard, o.transmissions]).toEqual(["2026-11-15", false, []]);   // quinze jours après la fin du mois (art. 8)
    const x = o.lignes.find((y) => y.reference === c.numero)!;
    expect([x.nature, x.personne, x.misEnPlaceLe, x.encours, x.impayesMois, x.joursRetard, x.consentement])
      .toEqual(["Mise à disposition des fonds", "Personne physique", "2026-10-10", c.montant, e1.capital + e1.interet, 11, "Oui"]);
    const s = await api.bureauxCredit.extraction("2026-09");
    expect([s.lignes, s.enRetard]).toEqual([[], true]);
    c.radieLe = "2026-10-31";   // passé en perte avant le mois : absent
    expect((await api.bureauxCredit.extraction("2026-10")).lignes[0]!.perteLe).toBe("2026-10-31");
    expect((await api.bureauxCredit.extraction("2026-11")).lignes.filter((y) => y.nature === "Mise à disposition des fonds")).toEqual([]);
    delete c.radieLe;
    // groupe sans personnalité juridique : une ligne par membre, avec sa part (art. 3, « client »)
    const t = E.tiers.find((y) => y.id === c.tiersId)!, avant = { ...t };
    const mb = { ...t.membres[0], nom: "Mbuyi", postnom: "", prenom: "Anne", pieceType: "Carte d'électeur", pieceNumero: "1-0412-7777", pieceExpire: "", photo: true, specimen: true, naissance: "1980-05-02", lieuNaissance: "Kinshasa" } as Representant;
    Object.assign(t, { type: "groupe", formeJuridique: "Groupement sans personnalité juridique", membres: [mb, { ...mb, nom: "Kabila", prenom: "Rose", pieceNumero: "1-0412-8888" }] });
    c.parts = [{ membre: "Mbuyi Anne", montant: c.montant - 1000000 }, { membre: "Kabila Rose", montant: 1000000 }];
    const gl = (await api.bureauxCredit.extraction("2026-10")).lignes.filter((y) => y.tiersId === t.id && y.nature === "Mise à disposition des fonds");
    expect(gl.map((y) => [y.nom, y.pieceNumero, y.part])).toEqual([["Mbuyi", "1-0412-7777", c.montant - 1000000], ["Kabila", "1-0412-8888", 1000000]]);
    Object.assign(t, avant); c.parts = [];
    // groupement solidaire (plan 3.12) : ses membres sont des fiches, aucun membre noté sur la fiche du groupe, crédit sans parts ; une ligne par membre,
    // sinon une ligne à compléter, jamais rien (art. 5 et 9 : tout crédit, informations exhaustives)
    const [p1, p2] = E.tiers.filter((y) => y.id !== t.id && y.type === "physique");
    Object.assign(t, { type: "groupe", formeJuridique: "Groupement sans personnalité juridique", membres: [] });
    E.groupesSolidaires.push({ id: 990, code: "GS-BIC", nom: "Grp Solidaire BIC", tiersId: t.id });
    E.membresGroupes.push({ groupeId: 990, tiersId: p1!.id }, { groupeId: 990, tiersId: p2!.id });
    const gs = (await api.bureauxCredit.extraction("2026-10")).lignes.filter((y) => y.tiersId === t.id && y.nature === "Mise à disposition des fonds");
    expect(gs.map((y) => [y.personne, y.nom, y.pieceNumero, y.part])).toEqual([["Personne physique", p1!.nom, p1!.pieceNumero, null], ["Personne physique", p2!.nom, p2!.pieceNumero, null]]);
    E.membresGroupes = E.membresGroupes.filter((y) => y.groupeId !== 990);
    const vide = (await api.bureauxCredit.extraction("2026-10")).lignes.filter((y) => y.tiersId === t.id && y.nature === "Mise à disposition des fonds");
    expect(vide.map((y) => [y.nom, y.aCompleter])).toEqual([["", "Nom, Post-nom, Prénom, Date de naissance, Lieu de naissance, Type de pièce, Numéro de pièce"]]);
    E.groupesSolidaires = E.groupesSolidaires.filter((y) => y.id !== 990); Object.assign(t, avant);
    // crédit par signature en cours, d'une personne morale sans numéro d'impôt : « À compléter » le cite
    const m = E.tiers.find((y) => y.id !== t.id && y.type === "physique")!, mAvant = { ...m };
    Object.assign(m, { type: "morale", nom: "Boulangerie Kinsaku SARL", registre: "CD/KNG/RCCM/24-B-00001", idNat: "01-83-N12345A", numeroImpot: "", formeJuridique: "Société à responsabilité limitée" });
    E.engagementsSignature.push({ id: 900, reference: "ES-BIC", tiersId: m.id, type: "caution", description: "Caution", dateDebut: "2026-10-01", dateFin: "2027-03-31", duree: 6, montant: 50000000, devise: "CDF" } as never);
    const es = (await api.bureauxCredit.extraction("2026-10")).lignes.find((y) => y.reference === "ES-BIC")!;
    expect([es.nature, es.personne, es.denomination, es.encours, es.finLe, es.consentement, es.aCompleter])
      .toEqual(["Signature", "Personne morale", "Boulangerie Kinsaku SARL", 50000000, "2027-03-31", "Non", "Numéro d'impôt"]);
    Object.assign(m, mAvant);
    // transmission : mois fini, bureau, date et référence ; plusieurs par mois et par bureau (art. 10)
    const base = { mois: "2026-10", bureau: "BIC Kinshasa", transmisLe: "2026-11-05", reference: "BIC-2026-10" };
    await expect(api.bureauxCredit.transmettre({ ...base, mois: "2026-13" })).rejects.toThrow("Mois invalide (AAAA-MM).");
    await expect(api.bureauxCredit.transmettre({ ...base, mois: "2026-11" })).rejects.toThrow("Le mois n'est pas fini : sa transmission suit la fin du mois (Instr. BCC 65, art. 8).");
    await expect(api.bureauxCredit.transmettre({ ...base, bureau: " " })).rejects.toThrow("À remplir : bureau, date et référence de la transmission (Instr. BCC 65, art. 8).");
    await expect(api.bureauxCredit.transmettre({ ...base, transmisLe: "2026-11-06" })).rejects.toThrow("La date de la transmission ne peut pas dépasser la journée ouverte.");
    await expect(api.bureauxCredit.transmettre({ ...base, transmisLe: "2026-10-31" })).rejects.toThrow("La date de la transmission suit la fin du mois transmis (Instr. BCC 65, art. 8).");
    for (const le of ["2026-11-31", "2026-02-30"])   // bien formée mais qui n'existe pas : refusée, comme le serveur
      await expect(api.bureauxCredit.transmettre({ ...base, transmisLe: le })).rejects.toThrow("À remplir : bureau, date et référence de la transmission (Instr. BCC 65, art. 8).");
    await api.bureauxCredit.transmettre(base);
    const r = await api.bureauxCredit.transmettre({ ...base, reference: "BIC-2026-10-B" });
    expect(r.transmissions.map((y) => y.reference)).toEqual(["BIC-2026-10", "BIC-2026-10-B"]);
  });

  it("Centrale des risques : crédit douteux au 31e jour de retard, une fois, jamais en retard ; prorogé : échéancier initial (registre T281 ; Instr. BCC 13, art. 2 a ; Instr. BCC 003, art. 7), comme le serveur", async () => {
    const cid = await creditDebloque();
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!, [e1, e2] = c.echeancier;
    const plus = (d: string, n: number) => { const x = new Date(`${d}T00:00:00Z`); x.setUTCDate(x.getUTCDate() + n); return x.toISOString().slice(0, 10); };
    const pose = (d1: string, d2: string, paye = d1) => { Object.assign(e1!, { date: d1 }); Object.assign(e2!, { date: d2 }); E.remboursementsCredit.find((r) => r.id === 903)!.date = paye; };
    E.remboursementsCredit.push({ id: 903, creditId: cid, ecritureId: 0, operationId: null, date: "2026-11-05", montant: e1!.capital + e1!.interet,
      repartition: { capital: e1!.capital, interet: e1!.interet }, modifie: false, mandataire: "Moi-même", mode: "caisse", compteBancaireId: null, saisiPar: 3 });
    const dt = async () => { await connecter("jpmukendi"); return (await api.centraleRisques.evenements("2026-01-01", "2026-11-05")).filter((x) => x.type === "douteux").map((x) => [x.typeLibelle, x.date, x.enRetard, x.objetId]); };
    pose("2026-09-06", "2026-10-06");                                     // deuxième échéance impayée depuis 30 jours : rien
    expect(await dt()).toEqual([]);
    pose("2026-09-05", "2026-10-05");                                     // 31e jour : crédit douteux
    expect(await dt()).toEqual([["Crédit douteux", "2026-11-05", false, cid]]);
    pose("2026-08-31", "2026-09-30");
    expect(await dt()).toEqual([["Crédit douteux", "2026-10-31", false, cid]]);   // une seule fois, jamais en retard
    pose("2026-08-31", "2026-09-30", plus("2026-08-31", 20));             // la première payée 20 jours après sa date, avant son 31e jour : rien pour elle
    expect(await dt()).toEqual([["Crédit douteux", "2026-10-31", false, cid]]);
    await connecter("bkasongo");
    await api.litigieux.proroger(cid, { mois: 2, motif: "Marché incendié", demandeLe: "2026-11-04" });
    expect(e2!.date > "2026-11-05").toBe(true);
    expect(await dt()).toEqual([["Crédit douteux", "2026-10-31", false, cid]]);   // retard compté sur l'échéancier initial
    await api.centraleRisques.declarer({ evenements: [{ type: "douteux", objetId: cid }], date: "2026-11-05", reference: "BCC-D1" });
    await expect(api.centraleRisques.declarer({ evenements: [{ type: "douteux", objetId: cid + 1 }], date: "2026-11-05", reference: "BCC-D2" })).rejects.toThrow("Événement inconnu");
  });

  it("Centrale des risques : crédit reçu en faveur d'une personne mise à l'index à la demande d'un autre organisme, à porter le jour même (Instr. BCC 13, art. 8 ; registre T283), comme le serveur", async () => {
    await journeeOuverte();
    await connecter("bkasongo");
    await expect(api.listeRouge.ajouter({ tiersId: 1, motif: "Mise à l'index", referenceBcc: "BCC/MI/2026/20" })).rejects.toThrow("Organisme requérant");
    const l = await api.listeRouge.ajouter({ tiersId: 1, motif: "Mise à l'index", referenceBcc: "BCC/MI/2026/20", requerant: "Banque X" });
    expect([l[0]!.requerant, l[0]!.requerantInstitution]).toEqual(["Banque X", false]);
    const depot = async (compteId: number) => { await connecter("engalula"); await api.guichet.depot({ cle: cle(), compteId, montant: 1000000, coupures: { 10000: 1 } }); await connecter("bkasongo"); };
    const recus = async (au: string) => { await connecter("jpmukendi"); const r = (await api.centraleRisques.evenements("2026-11-01", au)).filter((x) => x.type === "credit_recu_index")
      .map((x) => [x.typeLibelle, x.reference, x.montant, x.enRetard]); await connecter("bkasongo"); return r; };
    await depot(2);
    expect(await recus("2026-11-05")).toEqual([["Crédit reçu, personne mise à l'index", "0412-000318-02", 1000000, false]]);
    const piece = _etat().tiers.find((t) => t.id === 2)!.pieceNumero!;   // associé d'une société mise à l'index, reconnu par sa pièce
    await api.listeRouge.ajouter({ tiersId: 3, motif: "Mise à l'index", referenceBcc: "BCC/MI/2026/21", requerant: "Banque Y", personnesVisees: [{ nom: "Mwamba", piece }] });
    await depot(4);
    expect((await recus("2026-11-05")).map((x) => x[1])).toEqual(["0412-000318-02", "0412-000319-02"]);
    // la veille : inscriptions et dépôts du 04/11, retrait le 04/11 ; le 05/11, les deux lignes non notées sont en retard
    const j = _etat().journees.find((x) => x.date === "2026-11-05")!, veille = { ...j, id: 9999, date: "2026-11-04", statut: "fermee" as const };
    _etat().journees.splice(_etat().journees.indexOf(j), 0, veille);       // la journée courante reste la dernière
    const ecr = _etat().ecritures;
    ecr.forEach((e, k) => { if (e.journeeId === j.id && e.lignes.some((x) => x.contrat === "depot:2" || x.contrat === "depot:4")) ecr[k] = { ...e, journeeId: veille.id }; });
    for (const x of _etat().listeRouge) x.ajouteLe = "2026-11-04";
    await api.listeRouge.retirer({ tiersId: 1, motif: "Levée", leveeReference: "BCC/LV/2026/01", leveeLe: "2026-11-05" });
    _etat().listeRouge.find((x) => x.tiersId === 1)!.retireLe = "2026-11-04";
    await depot(2);                                                     // après le retrait : rien
    expect((await api.listeRouge.ajouter({ tiersId: 1, motif: "Mise à l'index", referenceBcc: "BCC/MI/2026/22", requerantInstitution: true }))[0]!.requerant).toBe("");
    await depot(2);                                                     // l'institution est le requérant : rien
    // la reprise de la graine est aussi du 04/11 : seuls les dépôts de 1 000 000 de cet essai sont lus
    expect((await recus("2026-11-05")).filter((x) => x[2] === 1000000).map((x) => [x[1], x[3]])).toEqual([["0412-000318-02", true], ["0412-000319-02", true]]);
  });

  it("Centrale des risques : modification du client pendant un crédit soldé depuis, toujours à déclarer (registre T279 ; Instr. BCC 05, annexe I, art. 7, al. 2), comme le serveur", async () => {
    const cid = await creditDebloque();
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!, t = E.tiers.find((x) => x.id === c.tiersId)!;
    E.remboursementsCredit.push({ id: 902, creditId: cid, ecritureId: 0, operationId: null, date: "2026-11-05", montant: 5000000, repartition: { capital: 5000000 }, modifie: false,
      mandataire: "Moi-même", mode: "caisse", compteBancaireId: null, saisiPar: 3 });
    for (const [id, le] of [[901, "2026-11-05T09:00:00Z"], [902, "2026-11-06T09:00:00Z"]] as const)   // le jour du dernier remboursement, le lendemain
      E.modifications.push({ id, tiersId: t.id, avant: t, apres: t, modifiePar: 3, modifieLe: le, validePar: 3, valideLe: le });
    c.statut = "solde";
    const mod = async () => { await connecter("jpmukendi"); return (await api.centraleRisques.evenements("2026-11-01", "2026-11-30")).filter((x) => x.type === "modification").map((x) => x.date); };
    expect(await mod()).toEqual(["2026-11-05"]);                          // pendant le crédit : reste à déclarer ; après le solde : rien
    Object.assign(c, { statut: "passe_en_perte", radieLe: "2026-11-06" });
    expect(await mod()).toEqual(["2026-11-05", "2026-11-06"]);            // passé en perte le 06/11 : en cours jusque-là
  });

  it("Centrale des risques : radiation à encours nul depuis trois ans, sans engagement en cours, jamais en retard (registre T277 ; Instr. BCC 05, annexe I, art. 6), comme le serveur", async () => {
    const cid = await creditDebloque();
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!;
    E.remboursementsCredit.push({ id: 901, creditId: cid, ecritureId: 0, operationId: null, date: "2022-06-01", montant: 1000, repartition: { capital: 1000 }, modifie: false,
      mandataire: "Moi-même", mode: "caisse", compteBancaireId: null, saisiPar: 3 });
    c.statut = "solde";                                                   // crédit soldé le 01/06/2022
    const rad = async (au: string) => { await connecter("jpmukendi"); return (await api.centraleRisques.evenements("2020-01-01", au)).filter((x) => x.type === "radiation").map((x) => [x.date, x.enRetard]); };
    expect(await rad("2026-11-05")).toEqual([["2025-06-01", false]]);    // trois ans après, jamais en retard
    // un nouveau crédit autorisé (visa du service financier), pas encore débloqué : nouvel engagement, pas de radiation (art. 3, 6° ; registre T391)
    const v = E.visasCredit.find((x) => x.creditId === cid && x.niveau === "service_financier")!;
    E.credits.push({ ...c, id: 9901, numero: `${c.numero}-B`, statut: "vise", debloqueLe: "" });
    E.visasCredit.push({ ...v, creditId: 9901 });
    expect(await rad("2030-12-31")).toEqual([]);
    E.visasCredit.at(-1)!.avis = "refuse";                                // refusé : plus d'engagement, la radiation revient
    expect(await rad("2026-11-05")).toEqual([["2025-06-01", false]]);
    E.credits.pop(); E.visasCredit.pop();
    arreterFondsPropres("2026-11-01", 100000000000);
    await connecter("bkasongo");
    const ce = (await api.engagements.beneficiaire(c.tiersId)).comptes.find((x) => x.devise === "CDF")!;
    const e = await api.engagements.enregistrer({ tiersId: c.tiersId, reference: "ES-R1", type: "caution", description: "Caution", montant: 1000000, duree: 6,
      compteEpargneId: ce.id, compteGarantiId: ce.id, consultationCrLe: "2026-11-05", consultationCrRef: "CR-R1", consentementLe: "2026-11-05", consentementRef: "CS-R1" });
    expect(await rad("2030-12-31")).toEqual([]);                          // engagement en cours : pas de radiation
    E.engagementsSignature.find((x) => x.id === e.id)!.clotureLe = "2023-06-01";
    expect(await rad("2026-11-05")).toEqual([["2026-06-01", false]]);    // engagement terminé un an après le solde : la radiation recule d'autant
    Object.assign(c, { statut: "passe_en_perte", radieLe: "2021-01-01" });
    expect(await rad("2031-12-31")).toEqual([]);                          // crédit passé en perte : encours non nul, jamais radié
  });

  it("Centrale des risques : un refus du service financier n'autorise rien, rien ne se déclare (registre T276), comme le serveur", async () => {
    const cid = await creditMisEnPlace();
    await connecter("bkasongo");
    const E = _etat(), mw = E.tiers.find((t) => t.numero === "0412-000319")!.id, k2 = E.comptes.find((k) => k.numero === "0412-000319-02")!.id;
    await api.garanties.ajouter(cid, { type: "caution", cautionId: mw, compteId: k2, montant: 1000000, dateOperation: "2026-11-03" });
    await connecter("lkabeya");
    await api.visasCredit.viser(cid, "service_financier", { avis: "refuse", motif: "Garanties insuffisantes" });
    expect(_etat().credits.find((x) => x.id === cid)!.statut).toBe("refuse");
    await connecter("jpmukendi");
    expect((await api.centraleRisques.evenements("2026-01-01", "2030-12-31")).filter((x) => ["autorisation", "garantie", "nantissement", "blocage_garantie"].includes(x.type))).toEqual([]);   // ni ses sûretés (T274)
    await expect(api.centraleRisques.declarer({ evenements: [{ type: "autorisation", objetId: cid }], date: "2026-11-05", reference: "CR-AUT-2" })).rejects.toThrow("Événement inconnu");
  });

  it("Centrale des risques : nantissement de matériel dès l'autorisation, sa libération, garantie bloquée d'un engagement par signature (registre T274), comme le serveur", async () => {
    const cid = await creditMisEnPlace();
    await connecter("bkasongo");
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!, t = E.tiers.find((x) => x.id === c.tiersId)!;
    Object.assign(t, { adresse: "N° 12, avenue Kasa-Vubu, Matete", profession: "Menuisier" });
    const cr = async (ty: string) => { await connecter("jpmukendi"); const r = (await api.centraleRisques.evenements("2026-01-01", "2026-11-05")).filter((x) => x.type === ty)
      .map((x) => [x.typeLibelle, x.date, x.montant, x.reference]); await connecter("bkasongo"); return r; };
    const n = (await api.garanties.ajouterMateriel(cid, { acte: "sous_seing_prive", nonGreve: true, description: "Raboteuse", emplacement: "Atelier", deplacable: false,
      montant: 50000000, exigibilite: "Échéances du contrat", registre: "Registre du commerce", inscriptionNumero: "NM-1", inscriptionLe: "2026-11-01" })).nantissements[0]!;
    expect(await cr("nantissement")).toEqual([]);                        // crédit pas encore autorisé
    await connecter("lkabeya");
    await api.visasCredit.viser(cid, "service_financier", { avis: "accepte" });
    expect(await cr("nantissement")).toEqual([["Nantissement de matériel", "2026-11-05", 50000000, c.numero]]);
    await api.garanties.libererMateriel(n.id, {});
    expect(await cr("liberation_nantissement")).toEqual([["Nantissement libéré", "2026-11-05", 50000000, c.numero]]);
    await connecter("jpmukendi");
    arreterFondsPropres("2026-11-01", 100000000000);
    await connecter("bkasongo");
    const ce = (await api.engagements.beneficiaire(c.tiersId)).comptes.find((x) => x.devise === "CDF")!;
    const base = { tiersId: c.tiersId, type: "caution", description: "Caution", montant: 1000000, duree: 6, pourcentage: "0", forfait: 0, compteEpargneId: ce.id, compteGarantiId: ce.id,
      consultationCrLe: "2026-11-05", consultationCrRef: "CR-G1", consentementLe: "2026-11-05", consentementRef: "CS-G1" };
    await api.engagements.enregistrer({ ...base, reference: "ES-G0", garantie: 0 });   // sans garantie bloquée : rien
    expect(await cr("blocage_garantie")).toEqual([]);
    await api.engagements.enregistrer({ ...base, reference: "ES-G1", garantie: 200000 });
    expect(await cr("blocage_garantie")).toEqual([["Épargne bloquée en garantie", "2026-11-05", 200000, "ES-G1"]]);
  });

  it("liste rouge : chaque plan garde son gel, un second plan n'efface pas le premier (registre T389 ; Instr. BCC 13, art. 11, al. 3), comme le serveur", async () => {
    await journeeOuverte();
    await connecter("bkasongo");
    await api.listeRouge.ajouter({ tiersId: 1, motif: "Mise à l'index", referenceBcc: "BCC/MI/2026/40", requerant: "Banque X" });
    const i = _etat().listeRouge.find((x) => x.tiersId === 1 && !x.retireLe)!;
    i.ajouteLe = "2026-08-01";
    await api.listeRouge.noterPlan({ tiersId: 1, planConcluLe: "2026-08-05" });   // premier gel : du 05/08 au 04/11
    const depot = async () => { await connecter("engalula"); await api.guichet.depot({ cle: cle(), compteId: 2, montant: 1000000, coupures: { 10000: 1 } }); await connecter("bkasongo"); };
    const recus = async () => { await connecter("jpmukendi"); const r = (await api.centraleRisques.evenements("2026-11-01", "2026-11-05")).filter((x) => x.type === "credit_recu_index" && x.montant === 1000000)
      .map((x) => x.date); await connecter("bkasongo"); return r; };
    await depot();                                                       // ce dépôt passe dans la journée de la veille, le 04/11 : premier gel
    const j = _etat().journees.find((x) => x.date === "2026-11-05")!, veille = { ...j, id: 9999, date: "2026-11-04", statut: "fermee" as const };
    _etat().journees.splice(_etat().journees.indexOf(j), 0, veille);
    const ecr = _etat().ecritures;
    ecr.forEach((e, k) => { if (e.journeeId === j.id && e.lignes.some((x) => x.contrat === "depot:2" && x.montant === 1000000)) ecr[k] = { ...e, journeeId: veille.id }; });
    await depot();                                                       // 05/11 : hors du premier gel
    expect(await recus()).toEqual(["2026-11-05"]);
    const x = (await api.listeRouge.noterPlan({ tiersId: 1, planConcluLe: "2026-11-05" })).find((y) => y.tiersId === 1)!;
    expect([x.planConcluLe, x.gelJusquau, i.plans]).toEqual(["2026-11-05", "2027-02-04", ["2026-08-05", "2026-11-05"]]);
    expect(await recus()).toEqual([]);                                   // 04/11 : toujours dans le premier gel ; 05/11 : dans le second
  });

  it("liste rouge : mise à l'index d'office par la BCC, sans requérant (registre T390 ; Instr. BCC 13, art. 1er, a et art. 8), comme le serveur", async () => {
    await journeeOuverte();
    await connecter("bkasongo");
    await expect(api.listeRouge.ajouter({ tiersId: 2, motif: "Mise à l'index", referenceBcc: "BCC/MI/2026/41" })).rejects.toThrow("À remplir : Organisme requérant (Instr. BCC 13, art. 8).");
    const x = (await api.listeRouge.ajouter({ tiersId: 1, motif: "Mise à l'index", referenceBcc: "BCC/MI/2026/42", bccOffice: true, requerant: "Banque X" })).find((y) => y.tiersId === 1)!;
    expect([x.bccOffice, x.requerantInstitution, x.requerant]).toEqual([true, false, ""]);
    await connecter("engalula");
    await api.guichet.depot({ cle: cle(), compteId: 2, montant: 1000000, coupures: { 10000: 1 } });
    await connecter("jpmukendi");
    expect((await api.centraleRisques.evenements("2026-11-01", "2026-11-05")).filter((y) => y.type === "credit_recu_index" && y.montant === 1000000).map((y) => y.reference)).toEqual(["0412-000318-02"]);
    await connecter("bkasongo");
    expect((await api.listeRouge.ajouter({ tiersId: 3, motif: "Fraude", bccOffice: true }))[0]!.bccOffice).toBe(false);   // sans décision BCC : pas d'office
  });

  it("consulter un prêt (S95, p. 118 et 119) : situation et champs de la capture (S95-1 à S95-3)", async () => {
    const cid = await creditDebloque();
    await connecter("bkasongo");
    expect((await api.remboursementsCredit.creditsConsultation(1)).map((x) => x.id)).toEqual([cid]);
    const d = await api.remboursementsCredit.consultation(cid);
    expect([d.rang, d.terme, d.tauxAnnuel, d.periodiciteLibelle, d.degre, d.capitalRestant, d.interetAnticipation]).toEqual([1, "Court terme", 30, "Mensuel", "Sains", 100000000, false]);   // comme le serveur
    expect((await api.remboursementsCredit.ajouterMemo(cid, { texte: "Visite du 05/11" }))[0]!.texte).toBe("Visite du 05/11");
  });

  it("affectation de dossier (S96, p. 119) : transfert de portefeuille entre gestionnaires, tracé (S96-1 à S96-3)", async () => {
    const cid = await creditDebloque();
    await connecter("bkasongo");
    const g = Object.fromEntries((await api.affectation.contexte()).gestionnaires.map((x) => [x.nom, x.id]));
    const bk = g["Bijou Kasongo"]!, jp = g["J.-P. Mukendi"]!;
    expect((await api.affectation.portefeuille(bk)).map((x) => x.id)).toEqual([cid]);   // comme le serveur
    await expect(api.affectation.affecter({ de: bk, vers: bk, credits: [cid] })).rejects.toThrow("différents");
    await expect(api.affectation.affecter({ de: bk, vers: jp, credits: [] })).rejects.toThrow("Cocher");
    await expect(api.affectation.affecter({ de: jp, vers: bk, credits: [cid] })).rejects.toThrow("plus dans le portefeuille");
    const r = await api.affectation.affecter({ de: bk, vers: jp, credits: [cid] });
    expect([r.de, r.vers.map((x) => x.id)]).toEqual([[], [cid]]);
    expect(_etat().affectationsCredit).toHaveLength(1);
  });

  it("liste rouge (S97, p. 119 et 120) : Ajouter et Retirer avec motif ; un inscrit n'obtient ni demande ni mise en place (CR-9 ; Instr. BCC 13, art. 7)", async () => {
    const cid = await creditMisEnPlace();
    expect(cid).toBeGreaterThan(0);
    await connecter("bkasongo");
    await expect(api.listeRouge.ajouter({ tiersId: 1, motif: " " })).rejects.toThrow("Motif");
    const l = await api.listeRouge.ajouter({ tiersId: 1, motif: "Impayés répétés", referenceBcc: "BCC/MI/2026/07", requerantInstitution: true });
    expect([l[0]!.membre, l[0]!.motif, l[0]!.referenceBcc]).toEqual(["0412-000318", "Impayés répétés", "BCC/MI/2026/07"]);   // comme le serveur
    await expect(api.listeRouge.ajouter({ tiersId: 1, motif: "x" })).rejects.toThrow("déjà");
    const ctx = await api.dossiers.contexte();
    const pr = ctx.provinces.find((x) => x.nom === "Kinshasa")!.id, vi = ctx.villes.find((x) => x.provinceId === pr)!.id;
    const e = { nbHommes: 0, nbFemmes: 1, montantHommes: 0, montantFemmes: 100000000, nbGroupes: 0 };
    const pid = _etat().produitsCredit[0]!.id;
    await expect(api.dossiers.demander({ produitId: pid, tiersId: 1, duree: 12, provinceId: pr, villeId: vi, ...e, ressaisie: e, consentementLe: "2026-11-01", consentementRef: "CR-1" })).rejects.toThrow("liste rouge");
    // retrait d'une mise à l'index de la BCC : décision de levée, référence et date (Instr. BCC 13, art. 11, al. 1 ; registre T284), comme le serveur
    await expect(api.listeRouge.retirer({ tiersId: 1, motif: "Régularisé" })).rejects.toThrow("décision de levée de la BCC");
    await expect(api.listeRouge.retirer({ tiersId: 1, motif: "Régularisé", leveeReference: "BCC/LV/2026/07", leveeLe: "2026-11-06" })).rejects.toThrow("décision de levée de la BCC");
    await expect(api.listeRouge.retirer({ tiersId: 1, motif: "Régularisé", leveeReference: "BCC/LV/2026/07", leveeLe: "2026-11-04" })).rejects.toThrow("décision de levée de la BCC");
    expect(await api.listeRouge.retirer({ tiersId: 1, motif: "Régularisé", leveeReference: "BCC/LV/2026/07", leveeLe: "2026-11-05" })).toEqual([]);
    const lv = _etat().listeRouge.find((x) => x.tiersId === 1)!;
    expect([lv.leveeReference, lv.leveeLe, lv.motifRetrait]).toEqual(["BCC/LV/2026/07", "2026-11-05", "Régularisé"]);
    await api.listeRouge.ajouter({ tiersId: 2, motif: "Fraude" });
    expect(await api.listeRouge.retirer({ tiersId: 2, motif: "Régularisé" })).toEqual([]);   // inscription de l'institution : le motif seul
    await expect(api.listeRouge.retirer({ tiersId: 1, motif: "x" })).rejects.toThrow("pas sur la liste");
  });

  it("balance âgée (S98, p. 120) : classement à la date (Instr. BCC 003, art. 3, 6, 7) ; sain d'un client qui a un crédit litigieux classé impayé (art. 6, al. 2)", async () => {
    const c1 = await creditDebloque();
    const j = (await api.journees.courante())!.date;
    await connecter("bkasongo");
    await expect(api.balanceAgee.lancer({ date: "" })).rejects.toThrow("obligatoire");
    await expect(api.balanceAgee.lancer({ date: "2099-01-01" })).rejects.toThrow("pas après");
    const r = await api.balanceAgee.lancer({ date: j });
    expect([r.credits, r.message.startsWith("Opération effectuée avec succès en ")]).toEqual([1, true]);
    const c = _etat().credits.find((x) => x.id === c1)!;
    const recule = (n: number) => { for (const e of c.echeancier) e.date = new Date(Date.parse(`${e.date}T00:00:00Z`) - n * 86400000).toISOString().slice(0, 10); };
    const premiere = c.echeancier[0]!.date, ecart = Math.round((Date.parse(`${premiere}T00:00:00Z`) - Date.parse(`${j}T00:00:00Z`)) / 86400000);
    recule(ecart + 10);                                                   // première échéance passée depuis 10 jours
    _etat().credits.push({ ...structuredClone(c), id: 999, echeancier: structuredClone(c.echeancier).map((e) => ({ ...e, date: "2099-01-01" })) });
    await api.balanceAgee.lancer({ date: j });
    const b = () => _etat().balancesAgees.filter((x) => x.date === j);
    expect(b().length).toBe(1);
    expect(b()[0]!.lignes.map((x) => [x.creditId, x.classe, x.joursRetard, x.assimile])).toEqual([[c1, "impaye", 10, false], [999, "impaye", 0, true]]);   // comme le serveur
    recule(21);
    await api.balanceAgee.lancer({ date: j });
    expect(b()[0]!.lignes.find((x) => x.creditId === c1)!.classe).toBe("douteux");
  });

  it("crédit sain d'un client dont le compte courant est douteux : assimilé impayé, sain une fois la créance recouvrée (V033-2 ; Instr. BCC 003, art. 6, al. 2, et art. 7, al. 2)", async () => {
    const c1 = await creditDebloque();
    const j = (await api.journees.courante())!.date;
    const E = _etat(), modele = E.comptes.find((k) => k.numero === "0412-000318-02")!;
    E.produits.find((x) => x.libelle === modele.intitule && x.devise === modele.devise)!.categorie = "Courant";
    const k = { ...modele, id: 9001, numero: "0412-000318-09" };   // un compte courant de Kalala, débiteur sans versement depuis plus de 30 jours
    E.comptes.push(k); E.journees.unshift({ id: 9001, date: "2026-09-01", statut: "fermee" });
    const ligne = (compte: string, contrat: string | undefined, sens: "D" | "C", montant: number) => ({ compte, contrat, sens, devise: "CDF" as const, montant, montantCdf: montant });
    E.ecritures.push({ ...E.ecritures[0]!, id: 9001, numero: "ESSAI-1", journeeId: 9001, libelle: "Découvert d'essai", piece: "ESSAI-1",
      lignes: [ligne(k.pcci, `depot:${k.id}`, "D", 3000000), ligne("570", undefined, "C", 3000000)] });
    await connecter("bkasongo");
    const classe = async () => { await api.balanceAgee.lancer({ date: j }); const x = E.balancesAgees.find((b) => b.date === j)!.lignes.find((y) => y.creditId === c1)!; return [x.classe, x.assimile]; };
    expect(await classe()).toEqual(["impaye", true]);   // comme le serveur
    const x = (await api.decouverts.classer()).creances[0]!;   // viré au 39 : la créance reste due
    expect(await classe()).toEqual(["impaye", true]);
    E.ecritures.push({ ...E.ecritures[0]!, id: 9002, numero: "ESSAI-2", journeeId: 9001, libelle: "Versement d'essai", piece: "ESSAI-2",
      lignes: [ligne("570", undefined, "D", 3000000), ligne(k.pcci, `depot:${k.id}`, "C", 3000000)] });
    expect((await api.decouverts.recouvrer(x.id, { montant: 3000000 })).creances).toEqual([]);
    expect(await classe()).toEqual(["sain", false]);
  });

  it("irrécupérable au-delà de 12 mois de retard, comptés de date à date (Conformité C2, V033-3 ; Instr. BCC 003, art. 9), comme le serveur", async () => {
    const cid = await creditDebloque();
    const c = _etat().credits.find((x) => x.id === cid)!, j = (await api.journees.courante())!;
    c.echeancier.forEach((e, i) => { e.date = i ? "2030-01-01" : "2027-12-31"; });   // la première échéance, du 31/12/2027, reste impayée
    _etat().journees.find((x) => x.id === j.id)!.date = "2029-01-01";
    await connecter("bkasongo");
    const classe = async (d: string) => { await api.balanceAgee.lancer({ date: d }); return _etat().balancesAgees.find((b) => b.date === d)!.lignes.find((x) => x.creditId === cid)!.classe; };
    expect(await classe("2028-12-31")).toBe("douteux");                    // 366 jours, 12 mois tout juste : 2028 a un 29 février
    expect(await classe("2029-01-01")).toBe("irrecuperable");
  });

  it("déclassement et provisions (S99, p. 121) : capital en 390, provision en 380 au taux de la tranche (Instr. BCC 003, art. 12), radiation au 31 décembre (art. 10)", async () => {
    const cid = await creditDebloque({ ...PRODUIT_CREDIT, epargneValeur: 0 });   // sans épargne obligatoire : pas de dépôt nanti à compenser (CR-21b)
    const j = (await api.journees.courante())!.date;
    const c = _etat().credits.find((x) => x.id === cid)!, cap = c.montant;
    const solde = (n: string) => _etat().ecritures.flatMap((e) => e.lignes).filter((x) => x.compte.startsWith(n)).reduce((t, x) => t + (x.sens === "D" ? x.montant : -x.montant), 0);
    const recule = (n: number) => { for (const e of c.echeancier) e.date = new Date(Date.parse(`${e.date}T00:00:00Z`) - n * 86400000).toISOString().slice(0, 10); };
    await connecter("bkasongo");
    await expect(api.provisions.charger(j)).rejects.toThrow("lancer d'abord");
    const ecart = Math.round((Date.parse(`${c.echeancier[0]!.date}T00:00:00Z`) - Date.parse(`${j}T00:00:00Z`)) / 86400000);
    recule(ecart + 10);
    await api.balanceAgee.lancer({ date: j });
    const x = (await api.provisions.charger(j))[0]!;
    expect([x.id, x.capitalRestant, x.joursRetard, x.degre, x.taux, x.provisionRequise, x.provision]).toEqual([cid, cap, 10, "Impayés", 5, Math.floor(cap * 5 / 100), 0]);   // comme le serveur
    await expect(api.provisions.provisionner({ date: j, credits: [] })).rejects.toThrow("Cocher");
    const sain = solde("329");
    await api.provisions.provisionner({ date: j, credits: [cid] });
    expect([solde("3900"), solde("329"), solde("6902"), solde("3800")]).toEqual([cap, sain - cap, Math.floor(cap * 5 / 100), -Math.floor(cap * 5 / 100)]);
    recule(21);
    await api.balanceAgee.lancer({ date: j });
    await api.provisions.tout({ date: j });
    expect([solde("3900"), solde("3901"), solde("3800"), solde("3801"), solde("6902")]).toEqual([0, cap, 0, -Math.floor(cap * 25 / 100), Math.floor(cap * 25 / 100)]);
    await expect(api.provisions.radier({ date: j, credits: [cid] })).rejects.toThrow("31 décembre");
  });

  it("prorogé ou contentieux de plus de 12 mois de retard : irrécupérable, signalé à la clôture annuelle et passé en perte au 31 décembre (Conformité C2, V033-4 ; Instr. BCC 003, art. 9 et 10), comme le serveur", async () => {
    const cid = await creditDebloque({ ...PRODUIT_CREDIT, epargneValeur: 0 });
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!, jo = (await api.journees.courante())!;
    E.journees.find((x) => x.id === jo.id)!.date = "2026-12-31";
    for (const e of c.echeancier) e.date = new Date(Date.parse(`${e.date}T00:00:00Z`) + 60 * 86400000).toISOString().slice(0, 10);   // échéancier en cours à jour
    E.contentieux.push({ id: 1, creditId: cid, type: "judiciaire", ouvertLe: "2026-12-01", reference: "RC 1", observation: "", closLe: "", issue: "", ouvertPar: 4 });
    await connecter("bkasongo");
    const charger = async () => { await api.balanceAgee.lancer({ date: "2026-12-31" }); return (await api.provisions.charger("2026-12-31")).find((x) => x.id === cid)!; };
    expect((await charger()).irrecuperable).toBe(false);
    await expect(api.provisions.radier({ date: "2026-12-31", credits: [cid] })).rejects.toThrow("seul un crédit irrécupérable");
    // prorogé : le retard se compte sur l'échéancier initial, impayé depuis le 01/12/2025
    E.prorogations.push({ id: 1, creditId: cid, date: "2026-11-05", demandeLe: "2026-11-04", mois: 2, motif: "Essai", par: 4,
      echeancierInitial: [{ rang: 1, date: "2025-12-01", capital: 1000000, interet: 25000 }, { rang: 2, date: "2026-01-01", capital: 1000000, interet: 25000 }] });
    expect((await charger()).irrecuperable).toBe(true);
    expect(E.balancesAgees.find((b) => b.date === "2026-12-31")!.lignes.find((x) => x.creditId === cid)!.classe).toBe("contentieux");
    await connecter("plumbala");
    expect((await api.finPeriode.apercuCloture({ exercice: 2026 })).controles.find((x) => x.libelle === "Crédits irrécupérables passés en perte")!.ok).toBe(false);
    await connecter("bkasongo");
    await api.provisions.radier({ date: "2026-12-31", credits: [cid] });
    expect([c.statut, c.radieLe]).toEqual(["passe_en_perte", "2026-12-31"]);
  });

  it("passage en perte du crédit d'une personne apparentée : autorisation préalable de la BCC, société de microfinance ; COOPEC non visée (Conformité C3, V024-9 ; Instr. BCC 51, art. 2 et 14), comme le serveur", async () => {
    const cid = await creditDebloque({ ...PRODUIT_CREDIT, epargneValeur: 0 });
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!, jo = (await api.journees.courante())!;
    E.journees.find((x) => x.id === jo.id)!.date = "2026-12-31";
    for (const e of c.echeancier) e.date = new Date(Date.parse(`${e.date}T00:00:00Z`) - 400 * 86400000).toISOString().slice(0, 10);   // plus de 12 mois de retard
    E.tiers.find((x) => x.id === c.tiersId)!.apparente = "dirigeant";
    await connecter("bkasongo");
    await api.balanceAgee.lancer({ date: "2026-12-31" });
    const lu = async () => (await api.provisions.charger("2026-12-31")).find((x) => x.id === cid)!;
    expect([(await lu()).irrecuperable, (await lu()).apparente]).toEqual([true, false]);   // COOPEC : pas visée
    E.institution.profil = "societe_microfinance";
    expect((await lu()).apparente).toBe(true);
    await expect(api.provisions.radier({ date: "2026-12-31", credits: [cid] })).rejects
      .toThrow(`Crédit ${c.numero} : personne apparentée, référence de l'autorisation préalable de la Banque Centrale du Congo pour la radiation (Instr. BCC 51, art. 14).`);
    expect([c.statut, E.provisionsCredit.some((x) => x.creditId === cid && x.nature === "radiation")]).toEqual(["debloque", false]);
    await api.provisions.radier({ date: "2026-12-31", credits: [cid], autorisationsBcc: { [String(cid)]: " BCC/2026/77 " } });
    expect([c.statut, E.provisionsCredit.find((x) => x.creditId === cid && x.nature === "radiation")!.autorisationBccRef]).toEqual(["passe_en_perte", "BCC/2026/77"]);
  });

  it("engagement par signature (S100, p. 121) : hors bilan 0012/090, frais au compte 715 du terme (registre T340), garantie bloquée, plafond par client (Instr. BCC 002, art. 23 et 28 ; CR-22)", async () => {
    await journeeOuverte();
    await connecter("bkasongo");
    const b = await api.engagements.beneficiaire(1);
    const ce = b.comptes.find((x) => x.devise === "CDF")!;
    const base = { tiersId: 1, reference: "ES-001", type: "caution", description: "Caution de marché", montant: 50000000, duree: 6, pourcentage: "1,5", forfait: 100000, garantie: 200000,
      compteEpargneId: ce.id, compteGarantiId: ce.id, consultationCrLe: "2026-11-04", consultationCrRef: "CR-2026-0101", consentementLe: "2026-11-03", consentementRef: "CS-2026-0101", consentementBic: true };
    await expect(api.engagements.enregistrer({ ...base, reference: " ", type: "x" })).rejects.toThrow("Référence, Type engagement");
    // Consultation préalable de la Centrale des risques (Instr. BCC 05, annexe I, art. 4 et 13 ; registre T275), comme le serveur
    await expect(api.engagements.enregistrer({ ...base, consultationCrLe: "" })).rejects.toThrow("À remplir : Date de consultation de la Centrale des risques (Instr. BCC 05, annexe I, art. 4).");
    await expect(api.engagements.enregistrer({ ...base, consultationCrLe: "2026-11-06" })).rejects.toThrow("date (pas après la journée)");
    await expect(api.engagements.enregistrer({ ...base, consultationCrRef: " " })).rejects.toThrow("référence du rapport");
    // Consentement écrit de l'emprunteur (Instr. BCC 05, annexe I, art. 13, al. 2 ; registre T280), comme le serveur
    await expect(api.engagements.enregistrer({ ...base, consentementLe: "" })).rejects.toThrow("À remplir : Consentement à la Centrale des risques, signé le (Instr. BCC 05, art. 13).");
    await expect(api.engagements.enregistrer({ ...base, consentementRef: "" })).rejects.toThrow("référence de la pièce signée");
    await expect(api.engagements.enregistrer({ ...base, consentementLe: "2026-11-06" })).rejects.toThrow("ne peut pas être après la journée");
    await connecter("jpmukendi");
    arreterFondsPropres("2026-10-31", 100000000);
    await connecter("bkasongo");
    await expect(api.engagements.enregistrer(base)).rejects.toThrow("Plafond par emprunteur");
    await connecter("jpmukendi");
    arreterFondsPropres("2026-11-01", 100000000000);
    await connecter("bkasongo");
    await expect(api.engagements.enregistrer({ ...base, garantie: ce.disponible })).rejects.toThrow("Garantie");
    const e = await api.engagements.enregistrer(base);
    expect([e.frais, e.typeLibelle, e.consultationCrLe, e.consultationCrRef]).toEqual([50000000 * 15 / 1000 + 100000, "Caution", "2026-11-04", "CR-2026-0101"]);   // comme le serveur
    expect(_etat().consentements.filter((c) => c.tiersId === 1 && c.commentaire.startsWith("Engagement")).map((c) => [c.code, c.dateDebut, c.dateFin, c.commentaire]))
      .toEqual([["CS-2026-0101", "2026-11-03", "", "Engagement par signature ES-001"]]);
    // Instr. BCC 65, art. 16 et 18 : la clause vise aussi les bureaux d'information sur le crédit et reste au dossier de l'engagement (registre T385)
    expect(_etat().consentements.filter((c) => c.commentaire === "Engagement par signature ES-001").map((c) => [c.bic, c.engagementId, c.demandeId])).toEqual([[true, e.id, undefined]]);
    const solde = (n: string) => _etat().ecritures.flatMap((x) => x.lignes).filter((x) => x.compte.startsWith(n)).reduce((t, x) => t + (x.sens === "D" ? x.montant : -x.montant), 0);
    expect([solde("0012"), solde("090"), solde("7152"), solde("727")]).toEqual([50000000, -50000000, -e.frais, 0]);   // PCCI, compte 715 : 6 mois, court terme
    expect((await api.engagements.beneficiaire(1)).comptes.find((x) => x.id === ce.id)!.disponible).toBe(ce.disponible - e.frais - 200000);
    await expect(api.engagements.enregistrer(base)).rejects.toThrow("déjà utilisée");
    // Au-delà du plafond, l'accord préalable de la BCC, sa référence notée (Instr. BCC 002, art. 28, al. 2 ; registres S100-5, T321), comme le serveur
    await connecter("jpmukendi");
    arreterFondsPropres("2026-11-01", 100000000);
    await connecter("bkasongo");
    const b2 = { ...base, reference: "ES-002", garantie: 0, consentementRef: "CS-2026-0102" };
    await expect(api.engagements.enregistrer(b2)).rejects.toThrow("Plafond par emprunteur");
    const e2 = await api.engagements.enregistrer({ ...b2, accordBccRef: " BCC/2026/40 " });
    expect(e2.accordBccRef).toBe("BCC/2026/40");
    expect((await api.engagements.lister()).map((x) => x.accordBccRef)).toEqual(["BCC/2026/40", ""]);
    expect((_etat().incidents ?? []).filter((x) => x.description.endsWith("Référence BCC : BCC/2026/40")).length).toBe(1);
    const e3 = await api.engagements.enregistrer({ ...b2, reference: "ES-003", consentementRef: "CS-2026-0103", duree: 24, accordBccRef: "BCC/2026/41" });
    expect([solde("7151"), solde("7152"), solde("727")]).toEqual([-e3.frais, -e.frais - e2.frais, 0]);   // 24 mois : moyen terme, au 7151
  });

  it("engagement par signature d'une personne apparentée : accord préalable du Conseil d'administration, société de microfinance (Conformité C3, V024-3 ; Instr. BCC 51, art. 2 et 8), comme le serveur", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    arreterFondsPropres("2026-10-31", 100000000000);
    await connecter("bkasongo");
    const ce = (await api.engagements.beneficiaire(1)).comptes.find((x) => x.devise === "CDF")!;
    const eng = (reference: string, x: Record<string, string> = {}) => api.engagements.enregistrer({ tiersId: 1, reference, type: "caution", description: "Caution de marché",
      montant: 50000000, duree: 6, pourcentage: "0", forfait: 0, garantie: 0, compteEpargneId: ce.id, compteGarantiId: ce.id, consultationCrLe: "2026-11-04",
      consultationCrRef: "CR-2026-0101", consentementLe: "2026-11-03", consentementRef: `CS-${reference}`, ...x });
    const t = _etat().tiers.find((x) => x.id === 1)!;
    t.apparente = "administrateur";
    expect((await eng("ES-C1")).accordConseilRef).toBe("");                     // COOPEC : comme avant
    _etat().institution.profil = "societe_microfinance";
    await expect(eng("ES-S1")).rejects.toThrow("Personne apparentée : référence de l'accord préalable du Conseil d'administration (Instr. BCC 51, art. 8).");
    expect(_etat().engagementsSignature.some((x) => x.reference === "ES-S1")).toBe(false);
    expect((await eng("ES-S1", { accordConseilRef: " CA/2026/7 " })).accordConseilRef).toBe("CA/2026/7");
    expect(_etat().engagementsSignature.find((x) => x.reference === "ES-S1")!.accordConseilRef).toBe("CA/2026/7");
    t.apparente = null;                                                          // client non apparenté : sans référence
    expect((await eng("ES-S2")).reference).toBe("ES-S2");
  });

  it("engagement par signature d'une COOPEC affiliée : autorisation de la faîtière pour un apparenté ou au-delà du plafond (Conformité F1, V030-1 ; Instr. BCC 0011, art. 8), comme le serveur", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    arreterFondsPropres("2026-10-31", 100000000000);
    await connecter("bkasongo");
    const ce = (await api.engagements.beneficiaire(1)).comptes.find((x) => x.devise === "CDF")!;
    const eng = (reference: string, x: Record<string, string> = {}) => api.engagements.enregistrer({ tiersId: 1, reference, type: "caution", description: "Caution de marché",
      montant: 50000000, duree: 6, pourcentage: "0", forfait: 0, garantie: 0, compteEpargneId: ce.id, compteGarantiId: ce.id, consultationCrLe: "2026-11-04",
      consultationCrRef: "CR-2026-0101", consentementLe: "2026-11-03", consentementRef: `CS-${reference}`, ...x });
    const t = _etat().tiers.find((x) => x.id === 1)!;
    t.apparente = "administrateur";
    expect((await api.engagements.contexte()).faitiere).toBe("");
    expect((await eng("ES-A1")).accordFaitiereRef).toBe("");                     // sans faîtière d'affiliation : aucune exigence
    _etat().institution.faitiereAffiliation = "COOCEC Kinshasa";
    expect((await api.engagements.contexte()).faitiere).toBe("COOCEC Kinshasa");
    await expect(eng("ES-A2")).rejects.toThrow("Personne apparentée : référence de l'autorisation de la faîtière (COOCEC Kinshasa) (Instr. BCC 0011, art. 8).");
    expect(_etat().engagementsSignature.some((x) => x.reference === "ES-A2")).toBe(false);
    expect((await eng("ES-A2", { accordFaitiereRef: " FAIT/2026/3 " })).accordFaitiereRef).toBe("FAIT/2026/3");
    expect(_etat().engagementsSignature.find((x) => x.reference === "ES-A2")!.accordFaitiereRef).toBe("FAIT/2026/3");
    t.apparente = null;
    expect((await eng("ES-A3")).reference).toBe("ES-A3");                       // ni apparenté ni au-delà du plafond : sans référence
    await connecter("jpmukendi");
    arreterFondsPropres("2026-10-31", 100000000);
    await connecter("bkasongo");
    await expect(eng("ES-A4", { accordBccRef: "BCC/2026/60" })).rejects.toThrow("Plafond par emprunteur dépassé : référence de l'autorisation de la faîtière (COOCEC Kinshasa) (Instr. BCC 0011, art. 8).");
    expect((await eng("ES-A4", { accordBccRef: "BCC/2026/60", accordFaitiereRef: "FAIT/2026/4" })).reference).toBe("ES-A4");
  });

  it("faîtière : crédit aux seuls assujettis, une COOPEC ou une COOCEC, selon la forme juridique de la fiche (Conformité F1, V030-2 ; Instr. BCC 0011, art. 1er, 1° et art. 18), comme le serveur", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    expect((await api.referentiel.contexte()).listesFiche.formeJuridique).toContain("Coopérative centrale d'épargne et de crédit (COOCEC)");
    const pid = (await api.produitsCredit.enregistrer({ ...PRODUIT_CREDIT, clientEntreprise: true })).produits[0]!.id;
    const objet = (await api.credit.enregistrer("objets", { libelle: "Achat de marchandises" })).lignes.find((x) => x.libelle === "Achat de marchandises")!.id;
    arreterFondsPropres("2026-10-31", 100000000000);
    await connecter("bkasongo");
    const ctx = await api.dossiers.contexte();
    const pr = ctx.provinces.find((x) => x.nom === "Kinshasa")!.id, vi = ctx.villes.find((x) => x.provinceId === pr)!.id;
    const e = { nbHommes: 0, nbFemmes: 1, montantHommes: 0, montantFemmes: 100000000, nbGroupes: 0 }, infos = await infosCredit(objet);
    const dem = () => api.dossiers.demander({ produitId: pid, tiersId: 1, duree: 12, provinceId: pr, villeId: vi, ...e, ressaisie: e, consentementLe: "2026-11-01", consentementRef: "CR-1", ...infos });
    const ce = (await api.engagements.beneficiaire(1)).comptes.find((x) => x.devise === "CDF")!;
    const eng = (reference: string) => api.engagements.enregistrer({ tiersId: 1, reference, type: "caution", description: "Caution de marché", montant: 1000000, duree: 6, pourcentage: "0",
      forfait: 0, garantie: 0, compteEpargneId: ce.id, compteGarantiId: ce.id, consultationCrLe: "2026-11-04", consultationCrRef: "CR-2026-0101", consentementLe: "2026-11-03",
      consentementRef: `CS-${reference}` });
    const msg = "Une faîtière ne consent du crédit qu'à ses assujettis, une COOPEC ou une COOCEC affiliée (Instr. BCC 0011, art. 1er, 1° et art. 18).";
    _etat().institution.profil = "faitiere";
    await expect(dem()).rejects.toThrow(msg);                                    // personne physique
    await expect(eng("ES-P1")).rejects.toThrow(msg);
    const t = _etat().tiers.find((x) => x.id === 1)!;
    Object.assign(t, { type: "morale", formeJuridique: "Société à responsabilité limitée" });
    await expect(dem()).rejects.toThrow(msg);                                    // société : pas un assujetti
    await expect(eng("ES-P1")).rejects.toThrow(msg);
    expect(_etat().engagementsSignature.some((x) => x.reference === "ES-P1")).toBe(false);
    t.formeJuridique = "Coopérative centrale d'épargne et de crédit (COOCEC)";
    expect((await eng("ES-P1")).reference).toBe("ES-P1");
    expect((await dem()).id).toBeGreaterThan(0);
    t.formeJuridique = "Coopérative d'épargne et de crédit (COOPEC)";
    expect((await eng("ES-P2")).reference).toBe("ES-P2");
    t.formeJuridique = "Société à responsabilité limitée";
    _etat().institution.profil = "coopec";                                       // une COOPEC prête à ses membres, sociétés comprises : rien ne change
    expect((await eng("ES-P3")).reference).toBe("ES-P3");
  });

  it("filiale ou participation établissement de crédit : hors du plafond de 20 % des apparentés, accord du Conseil exigé, société de microfinance ; une COOPEC la compte (Conformité C3, V024-7, V024-8 ; Instr. BCC 51, art. 2, 8 et 13), comme le serveur", async () => {
    await journeeOuverte();
    await connecter("bkasongo");
    await expect(api.dossiers.marquerApparente(1, { lien: "filiale" as never })).rejects
      .toThrow("Lien : actionnaire ou fondateur, administrateur, dirigeant, personnel, famille, société liée, contrat, ou filiale ou participation établissement de crédit.");
    await api.dossiers.marquerApparente(1, { lien: "filiale_ec" });
    const t = _etat().tiers.find((x) => x.id === 1)!;
    expect(t.apparente).toBe("filiale_ec");
    const ce = (await api.engagements.beneficiaire(1)).comptes.find((x) => x.devise === "CDF")!;
    const eng = (reference: string, x: Record<string, string> = {}) => api.engagements.enregistrer({ tiersId: 1, reference, type: "caution", description: "Caution de marché",
      montant: 50000000, duree: 6, pourcentage: "0", forfait: 0, garantie: 0, compteEpargneId: ce.id, compteGarantiId: ce.id, consultationCrLe: "2026-11-04",
      consultationCrRef: "CR-2026-0101", consentementLe: "2026-11-03", consentementRef: `CS-${reference}`, accordBccRef: "BCC/2026/51", ...x });
    await connecter("jpmukendi");
    arreterFondsPropres("2026-10-31", 200000000);                               // 20 % = 400 000 CDF, sous l'engagement de 500 000 CDF
    await connecter("bkasongo");
    await expect(eng("ES-F1")).rejects.toThrow("art. 25");                       // COOPEC : la filiale compte
    _etat().institution.profil = "societe_microfinance";
    await expect(eng("ES-F1")).rejects.toThrow("Conseil d'administration");
    expect((await eng("ES-F1", { accordConseilRef: "CA/2026/9" })).reference).toBe("ES-F1");   // hors du plafond de 20 % (art. 13, al. 2)
    t.apparente = "administrateur";
    await expect(eng("ES-F2", { accordConseilRef: "CA/2026/9" })).rejects.toThrow("art. 25");
  });

  it("rapports crédit (S101, p. 121) : huit rapports (CR-13) ; indicateur de gestion selon l'annexe de l'Instr. BCC 004 (CR-26)", async () => {
    const cid = await creditDebloque();
    const j = (await api.journees.courante())!.date;
    const c = _etat().credits.find((x) => x.id === cid)!, cap = c.montant;
    const ecart = Math.round((Date.parse(`${c.echeancier[0]!.date}T00:00:00Z`) - Date.parse(`${j}T00:00:00Z`)) / 86400000);
    for (const e of c.echeancier) e.date = new Date(Date.parse(`${e.date}T00:00:00Z`) - (ecart + 10) * 86400000).toISOString().slice(0, 10);
    const e1 = c.echeancier[0]!;
    await connecter("bkasongo");
    const r = (nom: string, p: Record<string, unknown>) => api.rapportsCredit.rapport(nom, p);
    expect((await r("journal", { du: "2026-11-01", au: j })).lignes.some((x) => x.v[2] === c.numero)).toBe(true);
    const b = (await r("base", { du: "2026-11-01", au: j })).lignes[0]!.v;
    expect([b[0], b[8], b[9], b[10]]).toEqual([c.numero, cap, cap, "Débloqué"]);   // comme le serveur
    expect((await r("multicritere", { date: j, mode: "groupe", ordre: "degre" })).lignes.map((x) => x.v.slice(0, 2))).toEqual([["Impayés", 1]]);
    await expect(r("synthese", { date: j })).rejects.toThrow("lancer d'abord");
    await api.balanceAgee.lancer({ date: j });
    const s = (await r("synthese", { date: j })).lignes[0]!.v;
    expect([s[1], s[2], s[5], s[6], s[7]]).toEqual([1, cap, 100, 5, Math.floor(cap * 5 / 100)]);
    const t = (await r("taux", { du: "2026-10-01", au: j })).lignes[0]!.v;
    expect([t[1], t[2], t[4]]).toEqual([e1.capital + e1.interet, 0, 0]);
    const x = (await r("exigibles", { du: "2026-10-01", au: j })).lignes[0]!.v;
    expect([x[5], x[8], x[9]]).toEqual([e1.date, e1.capital + e1.interet, 10]);
    const pv = (await r("previsionnel", { du: "2026-11-01", au: "2027-12-31" })).lignes;
    expect(pv.at(-1)!.v[3]).toBe(e1.capital);
    // Indicateur de gestion : écritures définitives seulement ; le crédit débloqué dans la journée ouverte n'y entre qu'à sa fermeture (T336)
    const lireInd = async () => Object.fromEntries((await r("indicateurs", { du: "2026-11-01", au: j })).lignes.map((y) => [String(y.v[1]), y.v]));
    let ind = await lireInd();
    expect([ind["Portefeuille à Risque"]![3], ind["Nombre d'emprunteurs par agent de crédit"]![2]]).toEqual([0, 0]);
    const jour = _etat().journees.find((x) => x.date === j)!;
    jour.statut = "fermee"; ind = await lireInd(); jour.statut = "ouverte";
    expect([ind["Portefeuille à Risque"]![4], ind["Portefeuille à Risque"]![6], ind["Nombre d'emprunteurs par agent de crédit"]![4]]).toEqual([100, "Non", 1]);
    // Registre T248 : dix plus importants débiteurs, prêts aux personnes apparentées (Instr. BCC 002, art. 25 à 29)
    const membre = _etat().tiers.find((t) => t.id === c.tiersId)!;
    const db = await r("debiteurs", { date: j });
    expect(db.colonnes.map((x) => x.titre)).toEqual(["Rang", "N°Membre", "Noms et postnoms", "Encours de prêts"]);
    expect(db.lignes.map((x) => [x.v[0], x.v[1], x.v[3]])).toEqual([[1, membre.numero, cap], [null, "", cap]]);
    expect((await r("apparentes", { date: j })).lignes).toEqual([]);
    membre.apparente = "dirigeant";
    expect((await r("apparentes", { date: j })).lignes.map((x) => [x.v[0], x.v[2], x.v[3]])).toEqual([[membre.numero, "Dirigeant", cap], ["", "", cap]]);
    await expect(r("debiteurs", {})).rejects.toThrow("Date");
    await expect(r("x", {})).rejects.toThrow("Rapport inconnu");
  });

  it("rapports épargne lus du module Crédit (S72-2, S72-4) : épargne obligatoire, caution libérée en partie, crédits en cours par produit et devise", async () => {
    const cid = await creditDebloque();
    const c = _etat().credits.find((x) => x.id === cid)!;
    await connecter("bkasongo");
    const k2 = _etat().comptes.find((x) => x.numero === "0412-000319-02")!;
    await api.garanties.ajouter(cid, { type: "caution", cautionId: k2.tiersId, compteId: k2.id, montant: 1000000 });
    expect((await api.rapportsEpargne.garanties("2026-11-01", "2026-11-05")).map((x) => [x.montantPret, x.epargneGarantie, x.garantieEncours, x.garantieLiberee]))
      .toEqual([[c.montant, c.epargneObligatoire, c.epargneObligatoire + 1000000, 0]]);   // comme le serveur
    const gid = _etat().garanties[0]!.id;
    await api.garanties.liberer(gid, { montant: 400000 });
    const g = (await api.rapportsEpargne.garanties("2026-11-01", "2026-11-05"))[0]!;
    expect([g.garantieEncours, g.garantieLiberee]).toEqual([c.epargneObligatoire + 600000, 400000]);
    const ind = await api.rapportsEpargne.indicateurs("2026-11-05", false);
    expect([ind.garantieEpargne, ind.caution, ind.creditsEncours.map((x) => [x.devise, x.prets, x.encours])]).toEqual([c.epargneObligatoire, 600000, [["CDF", 1, c.montant]]]);
  });

  it("refinancement d'un retard (CR-15) : pas de nouvelle demande pour un client dont un crédit est en retard (Instr. BCC 003, art. 5, al. 3)", async () => {
    const cid = await creditDebloque();
    const j = (await api.journees.courante())!.date;
    const c = _etat().credits.find((x) => x.id === cid)!;
    const ecart = Math.round((Date.parse(`${c.echeancier[0]!.date}T00:00:00Z`) - Date.parse(`${j}T00:00:00Z`)) / 86400000);
    for (const e of c.echeancier) e.date = new Date(Date.parse(`${e.date}T00:00:00Z`) - (ecart + 10) * 86400000).toISOString().slice(0, 10);
    await connecter("bkasongo");
    const ctx = await api.dossiers.contexte();
    const pr = ctx.provinces.find((x) => x.nom === "Kinshasa")!.id, vi = ctx.villes.find((x) => x.provinceId === pr)!.id;
    const e = { nbHommes: 0, nbFemmes: 1, montantHommes: 0, montantFemmes: 100000000, nbGroupes: 0 };
    await expect(api.dossiers.demander({ produitId: c.produitId, tiersId: 1, duree: 12, provinceId: pr, villeId: vi, ...e, ressaisie: e, consentementLe: "2026-11-01", consentementRef: "CR-1" })).rejects.toThrow("en retard de 10 jours");   // comme le serveur
  });

  it("refinancement d'un retard (V033-1) : le compte courant douteux du client compte comme un crédit en retard (Instr. BCC 003, art. 5, al. 3 ; art. 7, al. 2)", async () => {
    const cid = await creditDebloque();
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!, modele = E.comptes.find((k) => k.numero === "0412-000319-02")!;
    E.produits.find((x) => x.libelle === modele.intitule && x.devise === modele.devise)!.categorie = "Courant";
    const k = { ...modele, id: 9001, numero: "0412-000319-09" };   // un compte courant débiteur sans versement depuis plus de 30 jours
    E.comptes.push(k); E.journees.unshift({ id: 9001, date: "2026-09-01", statut: "fermee" });
    const ligne = (compte: string, contrat: string | undefined, sens: "D" | "C", montant: number) => ({ compte, contrat, sens, devise: "CDF" as const, montant, montantCdf: montant });
    E.ecritures.push({ ...E.ecritures[0]!, id: 9001, numero: "ESSAI-1", journeeId: 9001, libelle: "Découvert d'essai", piece: "ESSAI-1",
      lignes: [ligne(k.pcci, `depot:${k.id}`, "D", 3000000), ligne("570", undefined, "C", 3000000)] });
    await connecter("bkasongo");
    const ctx = await api.dossiers.contexte();
    const pr = ctx.provinces.find((x) => x.nom === "Kinshasa")!.id, vi = ctx.villes.find((x) => x.provinceId === pr)!.id;
    const e = { nbHommes: 0, nbFemmes: 1, montantHommes: 0, montantFemmes: 100000000, nbGroupes: 0 };
    const ce = E.comptes.filter((x) => x.tiersId === modele.tiersId && x.devise === "CDF" && x.id !== k.id).sort((a, b) => a.numero.localeCompare(b.numero))[0]!.id;
    const demander = () => api.dossiers.demander({ produitId: c.produitId, tiersId: modele.tiersId, duree: 12, provinceId: pr, villeId: vi, ...e, ressaisie: e, consentementLe: "2026-11-01", consentementRef: "CR-1",
      objetId: E.demandes.find((x) => x.tiersId === c.tiersId)!.objetId, compteEpargneId: ce });
    await expect(demander()).rejects.toThrow("Le compte courant 0412-000319-09 de ce client est un crédit douteux (débiteur sans versement");   // comme le serveur
    const x = (await api.decouverts.classer()).creances[0]!;   // viré au 39 : la créance reste due, le compte n'est plus débiteur
    await expect(demander()).rejects.toThrow("La créance du compte courant 0412-000319-09 de ce client, virée en créances douteuses (Instr. BCC 003, art. 7, al. 2), n'est pas recouvrée : aucun nouveau crédit ne peut servir à rembourser un crédit en retard (Instr. BCC 003, art. 5, al. 3).");
    E.ecritures.push({ ...E.ecritures[0]!, id: 9002, numero: "ESSAI-2", journeeId: 9001, libelle: "Versement d'essai", piece: "ESSAI-2",
      lignes: [ligne("570", undefined, "D", 3000000), ligne(k.pcci, `depot:${k.id}`, "C", 3000000)] });
    expect((await api.decouverts.recouvrer(x.id, { montant: 3000000 })).creances).toEqual([]);
    await expect(demander()).resolves.toBeTruthy();   // recouvrement total : la demande passe
  });

  it("suivi du recouvrement (plan d'allègement, point 6.17 ; Instr. BCC 007, art. 33) : démarches sur un crédit en retard, liste des crédits en retard", async () => {
    const cid = await creditDebloque();
    const j = (await api.journees.courante())!.date;
    const c = _etat().credits.find((x) => x.id === cid)!;
    await connecter("bkasongo");
    const s = await api.litigieux.situation(cid);
    const nat = Object.fromEntries(s.natures.map((n) => [n.libelle, n.id]));
    expect(Object.keys(nat)).toEqual(["Visite", "Lettre de rappel", "Convocation", "Mise en demeure", "Transfert à l'agent de recouvrement", "Saisine de l'avocat"]);
    await expect(api.litigieux.noterDemarche(cid, { natureId: nat.Visite, date: j })).rejects.toThrow("pas en retard");
    expect((await api.litigieux.retards()).some((r) => r.id === cid)).toBe(false);
    const ecart = Math.round((Date.parse(`${c.echeancier[0]!.date}T00:00:00Z`) - Date.parse(`${j}T00:00:00Z`)) / 86400000) + 10;
    for (const e of c.echeancier) e.date = new Date(Date.parse(`${e.date}T00:00:00Z`) - ecart * 86400000).toISOString().slice(0, 10);
    await expect(api.litigieux.noterDemarche(cid, { date: j })).rejects.toThrow("Démarche");
    await expect(api.litigieux.noterDemarche(cid, { natureId: nat.Visite, date: "" })).rejects.toThrow("Date de la démarche");
    await expect(api.litigieux.noterDemarche(cid, { natureId: nat.Visite, date: "2099-01-01" })).rejects.toThrow("pas après");
    const veille = new Date(Date.parse(`${j}T00:00:00Z`) - 86400000).toISOString().slice(0, 10);
    await api.litigieux.noterDemarche(cid, { natureId: nat.Visite, date: veille, issue: " Client absent " });
    const r = await api.litigieux.noterDemarche(cid, { natureId: nat["Lettre de rappel"], date: j });
    expect(r.demarches.map((d) => [d.date, d.nature, d.issue])).toEqual([[j, "Lettre de rappel", ""], [veille, "Visite", "Client absent"]]);
    expect(r.demarches[0]!.par).toBe("Bijou Kasongo");
    const l = (await api.litigieux.retards()).find((x) => x.id === cid)!;
    expect([l.joursRetard, l.derniereDemarche, l.derniereLe, l.joursDepuis]).toEqual([10, "Lettre de rappel", j, 0]);
  });

  it("V054-10 : à l'ouverture de la journée, le dépôt nanti se compense à la date de chaque échéance impayée ; pas de pénalité sur la part éteinte (Code civil, livre III, art. 182 ; loi 11/020, art. 48 ; registre T383), comme le serveur", async () => {
    const cid = await creditDebloque({ ...PRODUIT_CREDIT, penaliteRetard: 3 });
    const c = _etat().credits.find((x) => x.id === cid)!, oblig = c.epargneObligatoire;
    for (const e of c.echeancier) { const [a, m, j] = e.date.split("-").map(Number) as [number, number, number]; e.date = new Date(Date.UTC(a, m - 4, j)).toISOString().slice(0, 10); }
    const [e1, e2] = [c.echeancier[0]!, c.echeancier[1]!];
    expect([e1.date, e2.date]).toEqual(["2026-09-05", "2026-10-05"]);   // échéances impayées avant la journée
    expect(e1.capital + e1.interet < oblig && oblig < e1.capital + e1.interet + e2.capital + e2.interet).toBe(true);
    await connecter("rngoy");                                             // avoirs gelés : pas de compensation (loi 11/020, art. 46, 1°)
    const g = await api.conformite.geler({ membre: "0412-000318", source: "conasafic", decisionReference: "CONASAFIC/2026/014", decisionLe: "2026-11-05", motif: "Inscription sur la liste nationale" });
    await connecter("jpmukendi");
    _etat().institution.journeeMax = 3;
    for (const x of _etat().sessions) x.statut = "arretee";
    await api.journees.ouvrir("2026-11-06");
    expect(_etat().remboursementsCredit.filter((r) => r.creditId === cid)).toHaveLength(0);
    await connecter("rngoy");
    await api.conformite.informerGel(g.id, { date: "2026-11-06", reference: "CENAREF-GEL-02" });
    await api.conformite.leverGel(g.id, { date: "2026-11-06", reference: "CONASAFIC/2026/020" });
    await connecter("jpmukendi");
    await api.journees.ouvrir("2026-11-09");
    const rb = _etat().remboursementsCredit.filter((r) => r.creditId === cid);
    expect(rb.map((r) => [r.mode, r.date, r.montant, r.repartition.penalite])).toEqual([
      ["compensation", "2026-09-05", e1.capital + e1.interet, 0], ["compensation", "2026-10-05", oblig - e1.capital - e1.interet, 0]]);
    expect(_etat().blocages.filter((b) => b.garantieDe === cid && !b.fin).reduce((t, b) => t + (b.montant ?? 0), 0)).toBe(0);
    await connecter("engalula");
    const d = await api.remboursementsCredit.detail(cid, "2026-11-05");
    expect(d.du.penalite! > 0 && d.du.penalite! <= Math.round(e2.capital * 0.03 * 31 / 30)).toBe(true);   // pas de pénalité sur la première échéance
    expect(await soldeCdfGrandLivre()).toBe(0);
  });

  it("crédits litigieux : prorogation une seule fois, compensation du dépôt nanti (loi 11/020, art. 48), contentieux, intérêts en hors bilan (Instr. BCC 003, art. 5, 8, 11, 12)", async () => {
    const cid = await creditDebloque();
    const j = (await api.journees.courante())!.date;
    const c = _etat().credits.find((x) => x.id === cid)!, oblig = c.epargneObligatoire;
    const solde = (n: string) => _etat().ecritures.flatMap((e) => e.lignes).filter((x) => x.compte.startsWith(n)).reduce((t, x) => t + (x.sens === "D" ? x.montant : -x.montant), 0);
    const recule = (n: number) => { for (const e of c.echeancier) e.date = new Date(Date.parse(`${e.date}T00:00:00Z`) - n * 86400000).toISOString().slice(0, 10); };
    const ecart = () => Math.round((Date.parse(`${c.echeancier[0]!.date}T00:00:00Z`) - Date.parse(`${j}T00:00:00Z`)) / 86400000);
    await connecter("bkasongo");
    await expect(api.litigieux.proroger(cid, { mois: 2, motif: " ", demandeLe: j })).rejects.toThrow("Motif");
    await expect(api.litigieux.ouvrirContentieux(cid, { type: "amiable", reference: "REC-1" })).rejects.toThrow("pas d'impayé");
    const avant = c.echeancier[0]!.date;
    const p = await api.litigieux.proroger(cid, { mois: 2, motif: "Marché incendié", demandeLe: j });
    expect([p.prorogation!.mois, p.echeances[0]!.date === avant]).toEqual([2, false]);
    await expect(api.litigieux.proroger(cid, { mois: 1, motif: "x", demandeLe: j })).rejects.toThrow("une seule fois");
    await api.balanceAgee.lancer({ date: j });
    const ligne = () => _etat().balancesAgees.find((x) => x.date === j)!.lignes.find((x) => x.creditId === cid)!;
    expect([ligne().classe, ligne().degre, ligne().joursRetard]).toEqual(["proroge", 2, 0]);   // comme le serveur
    recule(ecart() + 10);
    await api.balanceAgee.lancer({ date: j });
    await connecter("engalula");
    const du = (await api.remboursementsCredit.detail(cid)).du, exigible = du.capital! + du.interet! + du.penalite! + du.tva!;
    await connecter("bkasongo");
    await api.provisions.provisionner({ date: j, credits: [cid] });
    const rb = _etat().remboursementsCredit.filter((x) => x.creditId === cid);
    expect(rb.map((x) => [x.mode, x.montant, x.repartition.penalite])).toEqual([["compensation", Math.min(oblig, exigible), du.penalite]]);
    expect(_etat().blocages.filter((b) => b.garantieDe === cid && !b.fin).reduce((t, b) => t + (b.montant ?? 0), 0)).toBe(oblig - Math.min(oblig, exigible));
    for (const b of _etat().blocages) if (b.garantieDe === cid && !b.fin) b.fin = j;   // plus de dépôt nanti pour la suite
    recule(40);
    await api.litigieux.ouvrirContentieux(cid, { type: "judiciaire", reference: "RC 1234", observation: "Tribunal de commerce" });
    await api.balanceAgee.lancer({ date: j });
    expect(ligne().classe).toBe("contentieux");
    const hb = ligne().interetImpaye;
    await api.provisions.provisionner({ date: j, credits: [cid] });
    expect([hb > 0, solde("0630"), solde("096"), c.interetsHorsBilan]).toEqual([true, hb, -hb, hb]);
    expect((await api.litigieux.cloreContentieux(cid, { issue: "Accord de paiement respecté" })).contentieux[0]!.closLe).toBe(j);
    await connecter("jpmukendi");
    const ev = (await api.centraleRisques.evenements("2026-11-01", j)).map((x) => x.type);
    expect([ev.includes("prorogation"), ev.includes("contentieux")]).toEqual([true, true]);
  });

  it("crise sécuritaire à l'Est : crédit en souffrance noté, pénalités annulées, prorogations non limitées ; sans la note, une seule (Instr. BCC 44, art. 3 à 5 et 14 ; Instr. BCC 003, art. 5 et 12 ; registre T373), comme le serveur", async () => {
    const cid = await creditDebloque({ ...PRODUIT_CREDIT, penaliteRetard: 3 });
    const j = (await api.journees.courante())!.date;
    const c = _etat().credits.find((x) => x.id === cid)!;
    await connecter("bkasongo");
    await expect(api.litigieux.noterCriseEst(cid)).rejects.toThrow("pas en souffrance");
    const ecart = Math.round((Date.parse(`${c.echeancier[0]!.date}T00:00:00Z`) - Date.parse(`${j}T00:00:00Z`)) / 86400000) + 40;   // première échéance en retard de 40 jours
    for (const e of c.echeancier) e.date = new Date(Date.parse(`${e.date}T00:00:00Z`) - ecart * 86400000).toISOString().slice(0, 10);
    const initiale = c.echeancier[0]!.date;
    await api.litigieux.proroger(cid, { mois: 1, motif: "Stock pillé", demandeLe: j });
    await expect(api.litigieux.proroger(cid, { mois: 1, motif: "x", demandeLe: j })).rejects.toThrow("une seule fois");
    await connecter("engalula");
    const avant = await api.remboursementsCredit.detail(cid);
    expect(avant.du.penalite! > 0).toBe(true);
    await connecter("bkasongo");
    expect((await api.litigieux.noterCriseEst(cid)).criseEstLe).toBe(j);
    await expect(api.litigieux.noterCriseEst(cid)).rejects.toThrow("déjà noté");
    await connecter("engalula");
    const apres = await api.remboursementsCredit.detail(cid);
    expect([apres.du.penalite, apres.resteAPayer]).toEqual([0, avant.resteAPayer - avant.du.penalite!]);
    await connecter("bkasongo");
    const s = await api.litigieux.proroger(cid, { mois: 2, motif: "Stock pillé", demandeLe: j });   // client touché : seconde prorogation acceptée
    expect([s.prorogations.map((x) => x.mois), s.prorogation!.mois]).toEqual([[1, 2], 2]);
    await api.balanceAgee.lancer({ date: j });
    const l = _etat().balancesAgees.find((x) => x.date === j)!.lignes.find((x) => x.creditId === cid)!;
    expect([l.classe, l.joursRetard, initiale < j]).toEqual(["proroge", 40, true]);   // retard compté sur l'échéancier d'avant la première prorogation
  });

  it("crise sécuritaire à l'Est : le crédit prorogé reste litigieux sans retard sur l'échéancier reporté, la note lui est permise puis une seconde prorogation (Instr. BCC 003, art. 4 ; Instr. BCC 44, art. 4 ; registre T373), comme le serveur", async () => {
    const cid = await creditDebloque();
    const j = (await api.journees.courante())!.date;
    const c = _etat().credits.find((x) => x.id === cid)!;
    const ecart = Math.round((Date.parse(`${c.echeancier[0]!.date}T00:00:00Z`) - Date.parse(`${j}T00:00:00Z`)) / 86400000) + 40;   // première échéance en retard de 40 jours
    for (const e of c.echeancier) e.date = new Date(Date.parse(`${e.date}T00:00:00Z`) - ecart * 86400000).toISOString().slice(0, 10);
    await connecter("bkasongo");
    const s = await api.litigieux.proroger(cid, { mois: 2, motif: "Stock pillé", demandeLe: j });   // le report solde le retard
    expect(s.joursRetard).toBe(0);
    await expect(api.litigieux.proroger(cid, { mois: 1, motif: "x", demandeLe: j })).rejects.toThrow("une seule fois");
    expect((await api.litigieux.noterCriseEst(cid)).criseEstLe).toBe(j);
    expect((await api.litigieux.proroger(cid, { mois: 1, motif: "Stock pillé", demandeLe: j })).prorogations.map((x) => x.mois)).toEqual([2, 1]);
  });

  it("créances restructurées (Instr. BCC 44, art. 6 ; registre S93-5) : Etat « Prorogé » à une date fixe, avec l'encours, même avec un contentieux ouvert ; ni prorogation postérieure ni crédit soldé, comme le serveur", async () => {
    const cid = await creditDebloque();
    const j = (await api.journees.courante())!.date;
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!;
    E.demandes.find((x) => x.id === c.demandeId)!.approuveLe = "2026-10-01"; c.debloqueLe = "2026-10-01";   // crédit accordé le 01/10, première échéance en retard de 40 jours
    const ecart = Math.round((Date.parse(`${c.echeancier[0]!.date}T00:00:00Z`) - Date.parse(`${j}T00:00:00Z`)) / 86400000) + 40;
    for (const e of c.echeancier) e.date = new Date(Date.parse(`${e.date}T00:00:00Z`) - ecart * 86400000).toISOString().slice(0, 10);
    await connecter("bkasongo");
    await api.litigieux.proroger(cid, { mois: 1, motif: "Marché incendié", demandeLe: j });
    await api.litigieux.ouvrirContentieux(cid, { type: "amiable", reference: "REC-9" });
    await connecter("jpmukendi");
    const pf = async (d: string, etat: string | null = "proroge") => (await api.etatCredits.portefeuille({ mode: "date", date: d, etat })).filter((x) => x.type === "credit")
      .map((x) => [x.id, x.etat, x.statut, x.capitalRestant]);
    expect(await pf(j)).toEqual([[cid, "proroge", "Prorogé", c.montant]]);
    expect(await pf(j, null)).toEqual([[cid, "contentieux", "Contentieux", c.montant]]);   // les autres choix d'Etat ne changent pas
    expect(await pf("2026-11-04")).toEqual([]);                                             // prorogé le jour ouvert
    E.remboursementsCredit.push({ id: 904, creditId: cid, ecritureId: 0, operationId: null, date: j, montant: c.montant,
      repartition: { capital: c.montant }, modifie: false, mandataire: "Moi-même", mode: "caisse", compteBancaireId: null, saisiPar: 3 });
    expect(await pf(j)).toEqual([]);                                                        // soldé à la date
  });

  it("liste rouge : plan de remboursement, exécution de la mise à l'index gelée trois mois (Instr. BCC 13, art. 11, al. 3 ; registre T285), comme le serveur", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    arreterFondsPropres("2026-11-01", 100000000000);
    await api.produitsEpargne.enregistrer({ numero: 5, code: "G", famille: "BLOQUE", libelle: "Epargne De Garantie", devise: "CDF", soldeMinimum: 0, nbMaxComptes: 1,
      operer: true, depotCheque: false, caution: false, nantissement: true, calculerInteret: false, soldeNegatif: false, repartitionGroupe: false, actif: true });
    await connecter("bkasongo");
    await api.listeRouge.ajouter({ tiersId: 3, motif: "Fraude" });
    await expect(api.listeRouge.noterPlan({ tiersId: 3, planConcluLe: "2026-11-05" })).rejects.toThrow("seulement pour une mise à l'index de la BCC");
    await api.listeRouge.ajouter({ tiersId: 1, motif: "Mise à l'index", referenceBcc: "BCC/MI/2026/30", requerant: "Banque X" });
    const ce = (await api.engagements.beneficiaire(1)).comptes.find((x) => x.devise === "CDF")!, g = (await api.comptesEpargne.produits()).find((x) => x.code === "G")!;
    const eng = (reference: string) => api.engagements.enregistrer({ reference, type: "caution", description: "Caution", montant: 1000000, duree: 6, pourcentage: "0", forfait: 0, garantie: 200000,
      consultationCrLe: "2026-11-05", consultationCrRef: "CR-2026-0130", consentementLe: "2026-11-05", consentementRef: "CS-2026-0130", tiersId: 1, compteEpargneId: ce.id, compteGarantiId: ce.id });
    await expect(eng("ES-030")).rejects.toThrow("liste rouge");
    await expect(api.comptesEpargne.ouvrir({ cle: cle(), tiersId: 1, produitId: g.id })).rejects.toThrow("pas d'ouverture de compte");
    await expect(api.listeRouge.noterPlan({ tiersId: 1, planConcluLe: "2026-11-06" })).rejects.toThrow("Plan ou arrangement conclu le");
    await expect(api.listeRouge.noterPlan({ tiersId: 1, planConcluLe: "2026-11-04" })).rejects.toThrow("Plan ou arrangement conclu le");
    const x = (await api.listeRouge.noterPlan({ tiersId: 1, planConcluLe: "2026-11-05" })).find((y) => y.tiersId === 1)!;
    expect([x.planConcluLe, x.gelJusquau]).toEqual(["2026-11-05", "2027-02-04"]);   // dernier jour gelé : la veille du même jour trois mois plus tard
    expect((await eng("ES-030")).reference).toBe("ES-030");
    await api.comptesEpargne.ouvrir({ cle: cle(), tiersId: 1, produitId: g.id });
    await connecter("engalula");
    await api.guichet.depot({ cle: cle(), compteId: 2, montant: 1000000, coupures: { 10000: 1 } });
    await connecter("jpmukendi");
    expect((await api.centraleRisques.evenements("2026-11-01", "2026-11-05")).filter((y) => y.type === "credit_recu_index")).toEqual([]);   // gel : rien à porter (T283)
    await connecter("bkasongo");
    // bornes du gel, vues depuis la journée du 05/11 : un plan du 06/08 la couvre encore (dernier jour), un plan du 05/08 ne la couvre plus
    const i = _etat().listeRouge.find((y) => y.tiersId === 1 && !y.retireLe)!;
    i.plans = ["2026-08-06"];
    expect((await eng("ES-031")).reference).toBe("ES-031");
    i.plans = ["2026-08-05"];
    await expect(eng("ES-032")).rejects.toThrow("liste rouge");
  });

  it("liste rouge : associé visé par la mise à l'index d'une société (S97-4 ; Instr. BCC 13, art. 7 b) ; fin d'un engagement par signature (S100-7)", async () => {
    await journeeOuverte();
    await connecter("bkasongo");
    const piece = _etat().tiers.find((t) => t.id === 2)!.pieceNumero!;
    await expect(api.listeRouge.ajouter({ tiersId: 3, motif: "Mise à l'index", personnesVisees: [{ nom: "Mwamba", piece }] })).rejects.toThrow("Réf. décision BCC");
    await api.listeRouge.ajouter({ tiersId: 3, motif: "Mise à l'index", referenceBcc: "BCC/MI/2026/09", requerant: "Banque X", personnesVisees: [{ nom: "Mwamba Ilunga", piece }] });
    await connecter("jpmukendi");
    arreterFondsPropres("2026-11-01", 100000000000);
    await connecter("bkasongo");
    const ce2 = (await api.engagements.beneficiaire(2)).comptes.find((x) => x.devise === "CDF")!;
    const base = { reference: "ES-010", type: "caution", description: "Caution", montant: 1000000, duree: 6, pourcentage: "0", forfait: 0, garantie: 200000,
      consultationCrLe: "2026-11-05", consultationCrRef: "CR-2026-0102", consentementLe: "2026-11-05", consentementRef: "CS-2026-0102" };
    await expect(api.engagements.enregistrer({ ...base, tiersId: 2, compteEpargneId: ce2.id, compteGarantiId: ce2.id })).rejects.toThrow("dirigeant ou associé");   // comme le serveur
    const ce = (await api.engagements.beneficiaire(1)).comptes.find((x) => x.devise === "CDF")!;
    const e = await api.engagements.enregistrer({ ...base, tiersId: 1, compteEpargneId: ce.id, compteGarantiId: ce.id });
    await expect(api.engagements.finir(e.id, { motif: "echeance" })).rejects.toThrow("pas encore atteinte");
    await expect(api.engagements.finir(e.id, { motif: "mise_en_jeu", montant: 100000 })).rejects.toThrow("Compte Banque");
    const f = await api.engagements.finir(e.id, { motif: "mainlevee" });
    expect([f.clotureLe, f.motifFin]).toEqual(["2026-11-05", "Mainlevée"]);
    const solde = (n: string) => _etat().ecritures.flatMap((x) => x.lignes).filter((x) => x.compte.startsWith(n)).reduce((t, x) => t + (x.sens === "D" ? x.montant : -x.montant), 0);
    expect([solde("0012"), solde("090")]).toEqual([0, 0]);
    expect((await api.engagements.beneficiaire(1)).comptes.find((x) => x.id === ce.id)!.disponible).toBe(ce.disponible);
    await expect(api.engagements.finir(e.id, { motif: "mainlevee" })).rejects.toThrow("déjà pris fin");
  });

  it("mise en jeu : la part non couverte devient une créance au compte 3900, remboursée sur un compte du client (PCCI, compte 39 ; registre T348)", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    arreterFondsPropres("2026-11-01", 100000000000);
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    await api.banques.enregistrerCompte({ banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "",
      compte: "56010003", numeroBancaire: "R-CDF-1", devise: "CDF" });
    await connecter("bkasongo");
    const cb = (await api.engagements.contexte()).banques.find((x) => x.numero === "R-CDF-1")!, ce = (await api.engagements.beneficiaire(1)).comptes.find((x) => x.devise === "CDF")!;
    const e = await api.engagements.enregistrer({ tiersId: 1, reference: "ES-090", type: "caution", description: "Caution de marché", montant: 1000000, duree: 6, pourcentage: "0",
      forfait: 0, garantie: 30000, compteEpargneId: ce.id, compteGarantiId: ce.id, compteBancaireId: cb.id, consultationCrLe: "2026-11-05", consultationCrRef: "CR-2026-0190",
      consentementLe: "2026-11-05", consentementRef: "CS-2026-0190" });
    const E = _etat(), j = (await api.journees.courante())!.date;
    const dispo = (await api.engagements.beneficiaire(1)).comptes.find((x) => x.id === ce.id)!.disponible;
    E.blocages.push({ id: Math.max(0, ...E.blocages.map((b) => b.id)) + 1, compteId: ce.id, montant: dispo - 20000, motif: "Essai", debut: j, posePar: 1, fin: "", levePar: null, motifLevee: "" });
    const solde = (n: string, c?: string) => E.ecritures.flatMap((x) => x.lignes).filter((x) => x.compte.startsWith(n) && (!c || x.contrat === c))
      .reduce((t, x) => t + (x.sens === "D" ? x.montant : -x.montant), 0);
    const f = await api.engagements.finir(e.id, { motif: "mise_en_jeu", montant: 100000 });   // 30 000 de garantie, 20 000 disponibles : 50 000 au 3900
    const ec = E.ecritures.at(-1)!;
    expect([f.creance, f.creanceRemboursee, f.utilise, solde("3900", "engagement:ES-090"), solde("56010003"),
      ec.lignes.filter((x) => x.contrat === `depot:${ce.id}`).reduce((t, x) => t + x.montant, 0)]).toEqual([50000, 0, 100000, 50000, -100000, 50000]);   // comme le serveur
    await expect(api.engagements.rembourserCreance(e.id, { montant: 50000, compteId: ce.id })).rejects.toThrow("solde disponible");
    E.blocages.find((b) => b.motif === "Essai")!.fin = j;
    await expect(api.engagements.rembourserCreance(e.id, { montant: 50001, compteId: ce.id })).rejects.toThrow("au plus la créance");
    await expect(api.engagements.rembourserCreance(e.id, { montant: 50000, compteId: null })).rejects.toThrow("Compte du client");
    const r = await api.engagements.rembourserCreance(e.id, { montant: 50000, compteId: ce.id });
    expect([r.creanceRemboursee, solde("3900", "engagement:ES-090")]).toEqual([50000, 0]);
    await expect(api.engagements.rembourserCreance(e.id, { montant: 1, compteId: ce.id })).rejects.toThrow("pas de créance");
  });

  it("taxes (S104, p. 123 et 124) et plan des tiers (S103, p. 123) : référentiels partagés ; type de suivi du plan (S102-7)", async () => {
    sansDonneesDemo();
    await connecter("plumbala");
    await expect(api.refTaxes.enregistrer("taxes", {})).rejects.toThrow("Code, Désignation, Taux, Compte");
    await expect(api.refTaxes.enregistrer("taxes", { code: "TVA", designation: "Taxe sur la valeur ajoutée", taux: "seize", compte: "43200000" })).rejects.toThrow("deux décimales");
    await expect(api.refTaxes.enregistrer("taxes", { code: "TVA", designation: "Taxe sur la valeur ajoutée", taux: "16", compte: "40000000" })).rejects.toThrow("432");   // plan 2.26
    const r = await api.refTaxes.enregistrer("taxes", { code: "TVA", designation: "Taxe sur la valeur ajoutée", taux: "16.00", compte: "43200000" });
    expect([r.lignes[0]!.affichage.designation, r.lignes[0]!.taux]).toEqual(["Taxe sur la valeur ajoutée", "16,00"]);   // comme le serveur
    await expect(api.refTaxes.enregistrer("taxes", { code: "tva", designation: "x", taux: "1", compte: "43200000" })).rejects.toThrow("existe déjà");
    const base = { typeTiers: "FOURNISSEUR", intitule: "Papeterie du Fleuve", qualite: "SARL", compte: "40000000", pays: "RDC", dateCreation: "05/11/2026", compteBanque: "00012-34567" };
    await expect(api.refTiers.enregistrer("tiers", { ...base, typeTiers: "AMI" })).rejects.toThrow("Type Tiers inconnu");
    await expect(api.refTiers.enregistrer("tiers", { ...base, compte: "999999" })).rejects.toThrow("n'existe pas au plan");
    await expect(api.refTiers.enregistrer("tiers", { ...base, dateCreation: "2026-11-05" })).rejects.toThrow("JJ/MM/AAAA");
    await expect(api.refTiers.enregistrer("tiers", { ...base, banqueId: 999 })).rejects.toThrow("Banque inconnu");   // liste des banques (plan 2.26)
    expect((await api.refTiers.enregistrer("tiers", base)).lignes).toHaveLength(1);
    expect((await api.comptes.lire()).typesSuivi[0]).toBe("FOURNISSEUR");
    await connecter("engalula");
    await expect(api.refTaxes.enregistrer("taxes", { code: "X", designation: "x", taux: "1", compte: "43300000" })).rejects.toThrow("Droit manquant");
  });

  it("comptabilisation (S111, p. 130 et 155) : la grille montre l'écriture en attente d'une opération de banque validée ; Comptabiliser la passe avec son N° de pièce et ferme la journée (S111-4)", async () => {
    const { j, s } = await journeeOuverte();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    await api.banques.enregistrerCompte({ banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "",
      compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    const profils = Object.fromEntries((await adm.droits.lire()).profils.map((p) => [p.nom, p.id]));
    for (const nom of ["CHEF D'AGENCE", "AGENT DE CRÉDIT"]) { const id = profils[nom]; if (id) await adm.droits.enregistrer(id, { droits: [...(await adm.droits.lire(id)).octroyes, "S57"] }); }
    await connecter("plumbala");
    const usd = (await api.banqueOperations.lire()).comptes[0]!.id;
    const enc = await api.banqueOperations.enregistrer({ cle: cle(), type: "encaissement", date: "2026-11-05", compteBancaireId: usd, compte: "72700000", libelle: "Commission", montant: 50000 });
    await connecter("jpmukendi"); await api.banqueOperations.suivre(enc.id, "visa");
    await connecter("bkasongo"); await api.banqueOperations.suivre(enc.id, "validation");
    await connecter("plumbala");
    const g = await api.comptabilisation.aComptabiliser(j.id);
    expect(g.lignes.filter((x) => !x.piece).map((x) => [x.compte, x.debit, x.credit]).sort()).toEqual([["56010001", 50000, 0], ["72700000", 0, 50000]]);   // comme le serveur
    await expect(api.comptabilisation.comptabiliser(j.id)).rejects.toThrow("caisses arrêtées");
    await connecter("engalula");
    for (const d of ["CDF", "USD"] as const) await api.caisses.saisirBilletage(s.id, d, await api.caisses.theorique(s.id, d));
    await connecter("jpmukendi");
    for (const b of await api.caisses.aValider()) await api.caisses.validerBilletage(b.id);
    await connecter("plumbala");
    expect((await api.comptabilisation.comptabiliser(j.id)).statut).toBe("fermee");
    const o = _etat().operationsBanque.find((x) => x.id === enc.id)!;
    expect([o.statut, o.piece !== ""]).toEqual(["comptabilisee", true]);
    expect(_etat().ecritures.flatMap((e) => e.lignes).filter((x) => x.compte.startsWith("727")).reduce((t, x) => t + (x.sens === "C" ? x.montant : -x.montant), 0)).toBe(50000);
  });

  it("virement banque vers banque (PCCI, compte 59 ; registre T338) : par le compte 592, soldé dans la même écriture", async () => {
    const { j } = await journeeOuverte();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    const c = { banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "" };
    await api.banques.enregistrerCompte({ ...c, compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    await api.banques.enregistrerCompte({ ...c, compte: "56010002", numeroBancaire: "R-USD-2", devise: "USD" });
    const profils = Object.fromEntries((await adm.droits.lire()).profils.map((p) => [p.nom, p.id]));
    for (const nom of ["CHEF D'AGENCE", "AGENT DE CRÉDIT"]) { const id = profils[nom]; if (id) await adm.droits.enregistrer(id, { droits: [...(await adm.droits.lire(id)).octroyes, "S57"] }); }
    await connecter("plumbala");
    const [c1, c2] = (await api.banqueOperations.lire()).comptes.map((x) => x.id) as [number, number];
    const vir = { type: "banque_banque" as const, date: "2026-11-05", compteBancaireId: c1, montant: 20000 };
    await expect(api.banqueOperations.enregistrer({ ...vir, cle: cle(), compteBancaireDestId: c1 })).rejects.toThrow("autre compte");
    const o = await api.banqueOperations.enregistrer({ ...vir, cle: cle(), compteBancaireDestId: c2 });
    await connecter("jpmukendi"); await api.banqueOperations.suivre(o.id, "visa");
    await connecter("bkasongo"); await api.banqueOperations.suivre(o.id, "validation");
    await connecter("plumbala");
    const g = (await api.comptabilisation.aComptabiliser(j.id)).lignes.filter((x) => !x.piece);
    expect(g.map((x) => [x.compte, x.debit, x.credit])).toEqual([["592", 20000, 0], ["56010001", 0, 20000], ["56010002", 20000, 0], ["592", 0, 20000]]);
    expect(g.filter((x) => x.compte === "592").reduce((t, x) => t + x.debit - x.credit, 0)).toBe(0);
  });

  it("produit crédit (S23, p. 37 et 38) : méthode dégressive (Instr. BCC 38 art. 11), bornes, garanties, assurance, frais (Instr. BCC 40 art. 8)", async () => {
    await connecter("jpmukendi");
    const P = { typeProduit: "CNO", numero: "L001", nom: "Crédit commerce", devise: "CDF", modeCalcul: "Dégressif", typeInteret: "Fixe", tauxInteret: "2,5", tauxDiffere: 2,
      montantMin: 100000, montantMax: 5000000, dureeMin: 3, dureeMax: 12, differeMin: 0, differeMax: 2, interetMin: 1, interetMax: 4, clientPhysique: true, periodicite: "M",
      modeDiffere: "Réparti", paiementInteret: "Normal", interetAnticipation: false, ageMax: 65, epargneNature: "Taux", epargneValeur: 10, categorie: "Prêt commercial",
      penaliteAnticipation: 50, frais: [{ typeFrais: "Frais de dossier", nature: "Taux", valeur: 1, compte: "71520000" }] };
    expect((await api.produitsCredit.lire()).options.modesCalcul).toEqual(["Dégressif"]);
    await expect(api.produitsCredit.enregistrer({ ...P, numero: "", nom: "" })).rejects.toThrow("Num Produit, Nom du produit");
    await expect(api.produitsCredit.enregistrer({ ...P, modeCalcul: "Linéaire" })).rejects.toThrow("dégressive");
    await expect(api.produitsCredit.enregistrer({ ...P, clientPhysique: false })).rejects.toThrow("au moins un type");
    await expect(api.produitsCredit.enregistrer({ ...P, montantMax: 1000 })).rejects.toThrow("Montant : le maximum");
    await expect(api.produitsCredit.enregistrer({ ...P, differeMax: 12 })).rejects.toThrow("différé maximum");
    await expect(api.produitsCredit.enregistrer({ ...P, tauxInteret: 5 })).rejects.toThrow("hors des bornes");
    await expect(api.produitsCredit.enregistrer({ ...P, penaliteAnticipation: 60 })).rejects.toThrow("50 %");
    await expect(api.produitsCredit.enregistrer({ ...P, epargneNature: null })).rejects.toThrow("choisir Montant ou Taux");
    await expect(api.produitsCredit.enregistrer({ ...P, assuranceNature: "Taux", assuranceValeur: 2 })).rejects.toThrow("type d'assurance");
    await expect(api.produitsCredit.enregistrer({ ...P, frais: [{ typeFrais: "Frais de dossier", nature: "Taux", valeur: 1, compte: "99999" }] })).rejects.toThrow("n'existe pas");
    await expect(api.produitsCredit.enregistrer({ ...P, frais: [...P.frais, ...P.frais] })).rejects.toThrow("deux fois");
    const r = await api.produitsCredit.enregistrer(P);
    expect([r.produit.tauxInteret, r.produit.frais[0]!.compte, r.produit.assuranceNature]).toEqual([2.5, "71520000", null]);
    const teg = r.produit.tegIndicatif as number[];   // TEG du prêt minimum et du prêt maximum, frais compris (plan 2.16) : au-dessus du taux nominal annuel
    expect(teg).toHaveLength(2); expect(teg[0]!).toBeGreaterThan(30);
    expect(r.produits[0]!.typeClient).toBe("Physique");
    await expect(api.produitsCredit.enregistrer({ ...P, numero: "l001" })).rejects.toThrow("existe déjà");
    const m = (await api.produitsCredit.enregistrer({ ...P, nom: "Crédit commerce AGR", clientGroupe: true, frais: [] }, r.produit.id)).produit;
    expect([m.nom, m.clientGroupe, m.frais]).toEqual(["Crédit commerce AGR", true, []]);
    // S25 (p. 39) : Activer, Désactiver les produits cochés
    await expect(api.produitsCredit.activer({ ids: [], actif: false })).rejects.toThrow("Cocher");
    await expect(api.produitsCredit.activer({ ids: [m.id, 999], actif: false })).rejects.toThrow("introuvable");
    expect((await api.produitsCredit.activer({ ids: [m.id], actif: false })).produits[0]!.actif).toBe(false);
    expect((await api.produitsCredit.activer({ ids: [m.id], actif: true })).produits[0]!.actif).toBe(true);
  });

  it("ordre de remboursement (S22, p. 37) : cinq éléments une fois chacun, code des initiales, ordre de chaque degré (S21)", async () => {
    await connecter("jpmukendi");
    const l = await api.ordres.lire();
    expect(l.lignes.map((x) => x.code)).toEqual(["CIPES", "CPIES", "PICES"]);
    await expect(api.ordres.enregistrer({ ordre: ["I", "C", "P", "E"] })).rejects.toThrow("une fois chacun");
    await expect(api.ordres.enregistrer({ ordre: ["I", "C", "P", "E", "E"] })).rejects.toThrow("une fois chacun");
    await expect(api.ordres.enregistrer({ ordre: ["C", "I", "P", "E", "S"] })).rejects.toThrow("existe déjà");
    const r = (await api.ordres.enregistrer({ ordre: ["I", "C", "P", "E", "S"] })).lignes.at(-1)!;
    expect([r.code, r.libelle]).toEqual(["ICPES", "Intérêt Capital Pénalité Epargne Solidarité"]);
    const m = (await api.ordres.enregistrer({ ordre: ["I", "P", "C", "E", "S"] }, r.id)).lignes.at(-1)!;
    expect([m.id, m.code]).toEqual([r.id, "IPCES"]);
    expect((await api.credit.lire("degres")).lignes[0]!.affichage.ordre).toBe("Pénalité, intérêt, capital, épargne, solidarité");
    await expect(api.ordres.supprimer(l.lignes[0]!.id)).rejects.toThrow("attaché à un degré");
    const d = await api.credit.enregistrerOrdres({ 7: m.id });
    expect(d.lignes[6]!.affichage.ordre).toBe("Intérêt, pénalité, capital, épargne, solidarité");
    await expect(api.credit.enregistrerOrdres({ 9: m.id })).rejects.toThrow("inconnu");
    await api.ordres.supprimer(l.lignes[1]!.id);
  });

  it("exemples du site publié (registre T40) : créés par les règles des écrans, une seule fois, comme la commande « exemples » du serveur", async () => {
    const fait = exemplesDemo();
    expect(fait.filter((f) => f.includes("sauté"))).toEqual([]); expect(fait.length).toBe(9);
    expect(exemplesDemo()).toEqual([]);
    expect(_etat().comptesBancaires.length).toBe(2);
    expect(_etat().paieEmployes!.find((e) => e.matricule === "EMP/000/26")!.salaireBase).toBe(50955 * 26);   // classe 7 du décret 25/22, annexe 2
  });
  it("localisation (S20) : découpage officiel en lecture ; l'institution tient les pays, les quartiers et les groupements ; un quartier ajouté depuis une fiche, comme le serveur", async () => {
    await connecter("jpmukendi");
    const pr = await api.localisation.lire("province");
    expect(pr.lignes).toHaveLength(26);
    const rdc = (await api.localisation.lire("pays")).lignes[0]!;
    expect([rdc.nationalite, rdc.code, rdc.zone]).toEqual(["Congolaise", "CD", "Afrique"]);
    await expect(api.localisation.enregistrer("pays", { nom: "Angola" })).rejects.toThrow("Nationalite, Code, Zone");
    const nk = pr.lignes.find((x) => x.nom === "Nord-Kivu")!;
    for (const [niveau, d] of [["province", { parentId: rdc.id, nom: "Nouvelle" }], ["ville", { parentId: nk.id, nom: "Mutiri", nature: "Ville" }],
      ["commune", { parentId: nk.id, nom: "Kasando", nature: "Commune" }]] as const)
      await expect(api.localisation.enregistrer(niveau, d)).rejects.toThrow("découpage officiel");
    await expect(api.localisation.supprimer("province", nk.id)).rejects.toThrow("découpage officiel");
    const matete = (await api.localisation.lire("commune")).lignes.find((x) => x.nom === "Matete")!;
    await expect(api.localisation.enregistrer("quartier", { nom: "Mbanza-Lemba" })).rejects.toThrow("Commune, secteur ou chefferie");
    const q = (await api.localisation.enregistrer("quartier", { parentId: matete.id, nom: "Mbanza-Lemba" })).lignes.find((x) => x.nom === "Mbanza-Lemba")!;
    await expect(api.localisation.enregistrer("quartier", { parentId: matete.id, nom: "mbanza-lemba" })).rejects.toThrow("existe déjà");
    await api.localisation.enregistrer("quartier", { parentId: matete.id, nom: "Mbanza Lemba" }, q.id);
    await api.localisation.supprimer("quartier", q.id);
    await connecter("bkasongo");
    await expect(api.adresse.ajouterQuartier({ province: "Kinshasa", ville: "Kinshasa", nom: "Ndanu" })).rejects.toThrow("Choisissez");
    const r = await api.adresse.ajouterQuartier({ province: "Kinshasa", ville: "Kinshasa", commune: "Limete", nom: "Ndanu" });
    expect(r.arbre[0]!.provinces.find((p) => p.province === "Kinshasa")!.villes[0]!.communes.find((c) => c.commune === "Limete")!.quartiers).toEqual(["Ndanu"]);
    await expect(api.adresse.ajouterQuartier({ province: "Kinshasa", ville: "Kinshasa", commune: "Limete", nom: "ndanu" })).rejects.toThrow("existe déjà");
  });

  it("motif de départ d'un client (S18, p. 26) : Libellé Motif seul, unique, ordre de saisie, lu par la résiliation", async () => {
    await connecter("jpmukendi");
    let l = await api.listes.lire("motif_depart");
    expect(l.lignes.map((x) => x.libelle)[0]).toBe("Départ du pays");
    await expect(api.listes.enregistrer("motif_depart", { code: "", libelle: "" })).rejects.toThrow("Libellé Motif");
    await expect(api.listes.enregistrer("motif_depart", { code: "", libelle: "autres" })).rejects.toThrow("existe déjà");
    l = await api.listes.enregistrer("motif_depart", { code: "", libelle: "Mutation professionnelle" });
    const m = l.lignes.at(-1)!; expect(m.libelle).toBe("Mutation professionnelle");
    l = await api.listes.enregistrer("motif_depart", { code: "", libelle: "Mutation" }, m.id);                    // Modifier (T01)
    expect(l.lignes.at(-1)!).toMatchObject({ id: m.id, code: m.code, libelle: "Mutation" });
    expect((await api.referentiel.contexte()).motifsDepart).toContain("Mutation");
    await api.listes.supprimer("motif_depart", m.id);                                                              // Supprimer (T02)
    expect((await api.referentiel.contexte()).motifsDepart).not.toContain("Mutation");
  });

  it("paramétrages liés aux clients (S15, p. 23 et 24) : institution obligatoire, ordre des éléments cochés", async () => {
    await connecter("jpmukendi");
    const l = await api.numerotation.lire(); const i = l.institutions[0]!.id;
    const r = { institutionId: i, prefixe: { actif: true, valeur: "TJ" }, suffixe: { actif: false, valeur: "" }, institution: { actif: false, position: 1 },
      agence: { actif: true, position: 2 }, categorie: { actif: false, position: 1 }, position: 1, compteur: 1, ordre: ["PREFIXE", "AGENCE", "COMPTEUR"] };
    await expect(api.numerotation.enregistrer({ ...r, institutionId: null })).rejects.toThrow("Institution");
    await expect(api.numerotation.enregistrer({ ...r, ordre: ["PREFIXE", "COMPTEUR"] })).rejects.toThrow("Ordre");
    await expect(api.numerotation.enregistrer({ ...r, prefixe: { actif: true, valeur: "" } })).rejects.toThrow("Préfixe");
    expect([l.compteurs[0]!.dernier, l.exemple.COMPTEUR, l.exemple.INSTITUTION]).toEqual([320, 321, "CTJ"]);
    const p = { nom: "Tshibangu", prenom: "Anne", naissance: "1995-03-01", lieuNaissance: "Kinshasa", sexe: "F" as const, profession: "Commerçant",
      pays: "République démocratique du Congo", ville: "Kinshasa", quartier: "Kinsaku", rue: "", email: "", bp: "", telephoneFixe: "", telephone: "+243 810 000 111" };
    await connecter("bkasongo"); expect((await api.tiers.creerProspect(p)).numero).toBe("0412-000321");   // sans règle (S15-9)
    await connecter("jpmukendi"); const regle = (await api.numerotation.enregistrer({ ...r, compteur: 500 })).regles[String(i)]!;
    expect([regle.ordre, regle.agence.position, regle.position]).toEqual([["PREFIXE", "AGENCE", "COMPTEUR"], 2, 3]);
    await connecter("bkasongo"); expect((await api.tiers.creerProspect({ ...p, nom: "Kabeya" })).numero).toBe("TJ-0412-000500");   // S15-3, S15-9
  });

  it("affectation des guichets (S10, p. 20 et 96) : un guichet à la fois, ouverture réservée à l'affecté", async () => {
    await connecter("jpmukendi");
    const ligne = (l: Awaited<ReturnType<typeof api.guichets.affectations>>, login: string) => l.utilisateurs.find((x) => x.login === login)!;
    let l = await api.guichets.affectations();
    expect(ligne(l, "engalula").guichet).toBe("Caisse 2");
    await expect(api.guichets.affecter({ utilisateurId: 1, guichetId: 1, voirSolde: false, voirSoldeVip: false })).rejects.toThrow("déjà un guichet");
    l = await api.guichets.affecter({ utilisateurId: 4, guichetId: 1, voirSolde: true, voirSoldeVip: false });
    expect(ligne(l, "bkasongo").guichet).toBe("Caisse 1");
    l = await api.guichets.retirer(4);
    expect(ligne(l, "bkasongo").guichet).toBe("");
    await api.journees.ouvrir("2026-11-05");
    await connecter("engalula");
    await expect(api.caisses.ouvrir(1)).rejects.toThrow("pas affecté");
  });

  it("journée suivante refusée tant qu'un guichet est ouvert (S12, registre S12-4)", async () => {
    await journeeOuverte();
    await connecter("jpmukendi");
    await expect(api.journees.ouvrir("2026-11-06")).rejects.toThrow("Guichet encore ouvert : Caisse 2 (05/11/2026)");
  });

  it("plan des comptes (S102, T20) : PCCI complet, compte divisionnaire, PCCI non modifiable, suppression", async () => {
    await connecter("plumbala");
    let l = await api.comptes.lire();
    expect(l.comptes.filter((c) => c.pcci).length).toBe(604 + 9);   // 604 comptes et 9 classes
    const corps = { parent: "570", suite: "1", libelle: "Caisse Matete CDF", ouvert: true, saisissable: true };
    await expect(api.comptes.enregistrer({ ...corps, parent: "5799" })).rejects.toThrow("Parent");
    await expect(api.comptes.enregistrer({ ...corps, parent: "57", suite: "0" })).rejects.toThrow("existe déjà");
    l = await api.comptes.enregistrer(corps);
    expect(l.comptes.find((c) => c.numero === "5701")).toMatchObject({ pcci: false, libelle: "Caisse Matete CDF" });
    l = await api.comptes.enregistrer({ ...corps, libelle: "Caisse Matete", ouvert: false }, "5701");
    expect(l.comptes.find((c) => c.numero === "5701")).toMatchObject({ libelle: "Caisse Matete", ouvert: false });
    await expect(api.comptes.enregistrer({ ...corps, parent: "57", suite: "0" }, "570")).rejects.toThrow("PCCI");
    await expect(api.comptes.supprimer("570")).rejects.toThrow("PCCI");
    l = await api.comptes.supprimer("5701");
    expect(l.comptes.some((c) => c.numero === "5701")).toBe(false);
    await connecter("jpmukendi");
    await expect(api.comptes.enregistrer(corps)).rejects.toThrow("Droit manquant");
  });

  it("numéro de compte (S17, p. 26) : règle Prefixe, Suffixe, Position", async () => {
    expect(composerNumeroCompte(null, "0412-000321", "0412", 2)).toBe("0412-000321-02");
    expect(composerNumeroCompte({ prefixe: true, suffixe: true, position: 3 }, "0412-000321", "0412", 2)).toBe("0412-0412-000321-002");
    await connecter("jpmukendi");
    expect((await api.numerotation.lireCompte()).regle).toBeNull();
    await expect(api.numerotation.enregistrerCompte({ prefixe: true, suffixe: true, position: 0 })).rejects.toThrow("Position");
    expect((await api.numerotation.enregistrerCompte({ prefixe: true, suffixe: true, position: 3 })).regle).toEqual({ prefixe: true, suffixe: true, position: 3 });
  });

  it("écart de caisse (S80-5) : manquant au débit de 671, excédent au crédit de 7790, le compte du guichet rejoint le solde réel", async () => {
    await connecter("jpmukendi"); await api.journees.ouvrir("2026-11-05");
    await connecter("engalula");
    const s = await api.caisses.ouvrir(2);
    const th = await api.caisses.theorique(s.id, "CDF");
    const v = Math.max(...Object.keys(th).map(Number));
    const avant = await api.caisses.soldeComptable(s.id, "CDF");
    const b = await api.caisses.saisirBilletage(s.id, "CDF", { ...th, [v]: (th[v] ?? 0) - 1 });
    await connecter("jpmukendi"); await api.caisses.validerBilletage(b.id);
    expect(await api.caisses.soldeComptable(s.id, "CDF")).toBe(avant - v * 100);
    const e = (await api.caisses.billetages(s.id)).find((x) => x.id === b.id)!;
    expect(e.ecritureEcartId).toBeTruthy();
    await connecter("engalula");
    const avantUsd = await api.caisses.soldeComptable(s.id, "USD");
    const thu = await api.caisses.theorique(s.id, "USD");
    const bu = await api.caisses.saisirBilletage(s.id, "USD", { ...thu, 10: (thu[10] ?? 0) + 1 });   // un billet de 10 USD de plus : excédent
    await connecter("jpmukendi"); await api.caisses.validerBilletage(bu.id);
    expect(await api.caisses.soldeComptable(s.id, "USD")).toBe(avantUsd + 1000);
  });

  it("quatre yeux sur le billetage", async () => {
    await connecter("jpmukendi"); await api.journees.ouvrir("2026-11-05");
    await connecter("engalula");
    const s = await api.caisses.ouvrir(2);
    const b = await api.caisses.saisirBilletage(s.id, "CDF", await api.caisses.theorique(s.id, "CDF"));
    await expect(api.caisses.validerBilletage(b.id)).rejects.toThrow("Droit manquant");
  });
  /** Billetages arrêtés et validés, puis Comptabiliser (S111) */
  async function comptabiliserJournee(jid: number, sid: number) {
    await connecter("engalula");
    for (const d of ["CDF", "USD"] as const) await api.caisses.saisirBilletage(sid, d, await api.caisses.theorique(sid, d));
    await connecter("jpmukendi");
    for (const b of await api.caisses.aValider()) await api.caisses.validerBilletage(b.id);
    await connecter("plumbala");
    expect((await api.comptabilisation.comptabiliser(jid)).statut).toBe("fermee");
  }
  /** Le chef vise, l'agent valide (droit S114 donné pour l'essai) : trois personnes distinctes (Instr. BCC 008, art. 66) */
  async function viserValider(...ids: number[]) {
    await connecter("jpmukendi");
    for (const id of ids) expect((await api.operationsCompta.viser(id)).statut).toBe("visee");
    await connecter("lkabeya");
    for (const id of ids) expect((await api.operationsCompta.valider(id)).statut).toBe("validee");
    await connecter("plumbala");
  }
  const soldeCompte = (n: string) => _etat().ecritures.flatMap((e) => e.lignes).filter((x) => x.compte.startsWith(n)).reduce((t, x) => t + (x.sens === "D" ? x.montant : -x.montant), 0);
  const compteDe = (numeroClient: string, devise: string) => { const t = _etat().tiers.find((x) => x.numero === numeroClient)!;
    return { tid: t.id, c: _etat().comptes.filter((x) => x.tiersId === t.id && x.devise === devise && !x.closLe).sort((a, b) => a.numero.localeCompare(b.numero))[0]! }; };

  it("déclarations systématiques, virements entre comptes (loi 22/068, art. 92 bis, al. 3 ; registre T310) : compte à compte de 12 000 USD, un intérêt seul n'en est pas, comme le serveur", async () => {
    const { j, s } = await journeeOuverte();
    const k = compteDe("0412-000318", "USD"), r = compteDe("0412-000319", "USD");
    const etat = async (tid: number, sens: string) => { await connecter("rngoy"); const l = (await api.conformite.systematiques(2026, 11)).lignes.find((x) => x.tiersId === tid && x.sens === sens);
      await connecter("plumbala"); return l; };
    const avant = await etat(k.tid, "entree");
    _poster({ journal: "OD", journeeId: j.id, libelle: "Intérêts du mois", piece: "ESSAI-T310", saisiPar: 3, validePar: 3, lignes: [
      { compte: "610", sens: "D", devise: "USD", montant: 1300000, montantCdf: 1300000 * 2850 }, { compte: k.c.pcci, sens: "C", devise: "USD", montant: 1300000, montantCdf: 1300000 * 2850, contrat: `depot:${k.c.id}` }] });
    expect(await etat(k.tid, "entree")).toEqual(avant);   // un intérêt crédité seul sur un compte : aucune ligne
    const o = await api.operationsCompta.enregistrerCompteACompte({ cle: cle(), onglet: "dav", emetteurId: k.c.id, recepteurId: r.c.id, montant: 1200000, ordreClient: "Ordre de virement du 05/11/2026" });
    expect(o.statut).toBe("saisie");
    await viserValider(o.id);
    await comptabiliserJournee(j.id, s.id);
    const sortie = (await etat(k.tid, "sortie"))!, entree = (await etat(r.tid, "entree"))!;
    expect([sortie.modes.includes("Virement entre comptes"), sortie.statut, sortie.totalUsd >= 12000]).toEqual([true, "a_declarer", true]);
    expect([entree.modes.includes("Virement entre comptes"), entree.totalUsd >= 12000]).toEqual([true, true]);
  });

  it("reporting LCB-FT mensuel : les montants des opérations de la clientèle comptent toutes les opérations du mois, pas seulement la caisse (registre T314), comme le serveur", async () => {
    const { j, s } = await journeeOuverte();
    const k = compteDe("0412-000318", "USD"), r = compteDe("0412-000319", "USD"), E0 = _etat();
    for (const [tiersId, niveau] of [[k.tid, "eleve"], [r.tid, "moyen"]] as const)
      E0.profilsRisque.push({ id: Math.max(0, ...E0.profilsRisque.map((x) => x.id)) + 1, tiersId, niveau, motif: "Essai", evalueLe: "2026-11-05", evaluePar: 7 });
    const lire = async () => {
      const avant = E0.session; await connecter("rngoy");
      try {
        const x = await api.conformite.reportingMensuel(2026, 11);
        const v = (t: string, c: string) => Number((x.tableaux.find((y) => y.cle === t)!.lignes.find((l) => l.code === c)!.valeur || "0").replace(",", "."));
        return Object.fromEntries([...["LAB5", "LAB6", "LAB10", "LAB11", "LAB12", "LAB13"].map((c) => [c, v("dispositif", c)]),
          ...["LAB7", "LAB8", "LAB9", "LAB10", "LAB16", "LAB17", "LAB18"].map((c) => [`P${c}`, v("produits", c)])]) as Record<string, number>;
      } finally { E0.session = avant; }
    };
    const ecart = (a: Record<string, number>, b: Record<string, number>) => Object.fromEntries(Object.keys(a).map((c) => [c, Math.round((b[c]! - a[c]!) * 100) / 100]).filter(([, d]) => d !== 0));
    const m0 = await lire();
    // un dépôt en espèces au guichet compte une fois (son écriture passe par la caisse)
    await api.guichet.depot({ cle: cle(), compteId: k.c.id, montant: 50000, coupures: { 100: 5 } });
    const m1 = await lire(), d = ecart(m0, m1), v = d.LAB13!;
    expect(v).toBeGreaterThan(0);
    expect(d).toEqual({ LAB10: v, LAB13: v, PLAB10: 1, PLAB18: v });
    // un intérêt crédité seul sur un compte n'est pas une opération de la clientèle
    _poster({ journal: "OD", journeeId: j.id, libelle: "Intérêts du mois", piece: "ESSAI-T314", saisiPar: 3, validePar: 3, lignes: [
      { compte: "610", sens: "D", devise: "USD", montant: 100000, montantCdf: 100000 * 2850 }, { compte: k.c.pcci, sens: "C", devise: "USD", montant: 100000, montantCdf: 100000 * 2850, contrat: `depot:${k.c.id}` }] });
    expect(await lire()).toEqual(m1);
    // un virement de compte à compte (S116) de 1 000 USD : sortie de l'émetteur, entrée du récepteur ; aucune ligne en espèces ne bouge
    await connecter("plumbala");
    const o = await api.operationsCompta.enregistrerCompteACompte({ cle: cle(), onglet: "dav", emetteurId: k.c.id, recepteurId: r.c.id, montant: 100000, ordreClient: "Ordre de virement du 05/11/2026" });
    expect(o.statut).toBe("saisie");
    await viserValider(o.id);
    await comptabiliserJournee(j.id, s.id);
    expect(ecart(m1, await lire())).toEqual({ LAB10: 2 * v, LAB11: 2 * v, LAB13: 4 * v, PLAB17: 2 * v, PLAB18: 2 * v });
  });

  it("reporting LCB-FT mensuel, hors du guichet (registre T314) : opération déplacée comptée une fois, remboursement par la banque sans les intérêts sortis du hors bilan, remboursement par l'épargne, salaire à un seul employé, virement client par la banque, comme le serveur", async () => {
    const cid = await creditDebloque(), E0 = _etat();
    const j = E0.journees.at(-1)!, s = E0.sessions.find((x) => x.journeeId === j.id && x.statut !== "fermee")!;
    const c = E0.credits.find((x) => x.id === cid)!, kusd = compteDe("0412-000318", "USD"), m0c = compteDe("0412-000319", "CDF"), lukusa = compteDe("0412-000320", "CDF");
    for (const [tiersId, niveau] of [[c.tiersId, "eleve"], [kusd.tid, "eleve"], [m0c.tid, "moyen"]] as const)
      E0.profilsRisque.push({ id: Math.max(0, ...E0.profilsRisque.map((x) => x.id)) + 1, tiersId, niveau, motif: "Essai", evalueLe: "2026-11-05", evaluePar: 7 });
    const lire = async () => {
      const avant = E0.session; await connecter("rngoy");
      try {
        const x = await api.conformite.reportingMensuel(2026, 11);
        const v = (t: string, k: string) => Number((x.tableaux.find((y) => y.cle === t)!.lignes.find((l) => l.code === k)!.valeur || "0").replace(",", "."));
        return Object.fromEntries([...["LAB10", "LAB11", "LAB12", "LAB13"].map((k) => [k, v("dispositif", k)]), ...["LAB16", "LAB17", "LAB18"].map((k) => [`P${k}`, v("produits", k)])]) as Record<string, number>;
      } finally { E0.session = avant; }
    };
    const ecart = (a: Record<string, number>, b: Record<string, number>) => Object.fromEntries(Object.keys(a).map((k) => [k, Math.round((b[k]! - a[k]!) * 100) / 100]).filter(([, d]) => d !== 0));
    const m0 = await lire();
    // Opération déplacée (S82) : dépôt d'un client de l'agence de Limete, visé, payé ici en caisse ; le reflet passe tout de suite dans son agence
    E0.agences.push({ ...E0.agences[0]!, id: 2, code: "0413", nom: "Limete" });
    E0.operationsCompta.push({ id: Math.max(0, ...E0.operationsCompta.map((x) => x.id)) + 1, cle: "essai-deplacee", type: "deplacee", statut: "visee", date: j.date, journalId: null, periode: "",
      reference: "AV-8", libelle: "Opération déplacée", montant: 3000000, devise: "CDF", sens: "DEPOT", lignes: [], compteDepotId: lukusa.c.id, compteDepotDestId: null, agenceClientId: 2,
      numeroClient: "0412-000320", nomClient: "Lukusa Marie", typeBudgetId: null, ligneBudgetId: null, saisiPar: 3, visePar: 2, piece: "" });
    await connecter("engalula");
    const dep = E0.operationsCompta.at(-1)!;
    expect((await api.operationsCompta.payer(dep.id, { cle: cle(), coupures: { 10000: 3 } })).statut).toBe("payee");
    expect(dep.refletEcritureId).toBeTruthy();
    const m1 = await lire();
    expect(ecart(m0, m1)).toEqual({ LAB13: 30000 });   // une fois, au guichet ; le reflet (451 contre le compte) non
    // Remboursement par la banque (S55) d'un crédit dont une part des intérêts est suivie en hors bilan (0630 contre 096)
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    const b = { banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "" };
    await api.banques.enregistrerCompte({ ...b, compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    await api.banques.enregistrerCompte({ ...b, compte: "56010003", numeroBancaire: "R-CDF-1", devise: "CDF" });
    for (const e of c.echeancier) e.date = new Date(Date.parse(`${e.date}T00:00:00Z`) - 40 * 86400000).toISOString().slice(0, 10);
    await connecter("engalula");
    const du = (await api.remboursementsCredit.detail(cid)).du, tout = Object.values(du).reduce((t, x) => t + (x ?? 0), 0), hb = Math.floor(du.interet! / 2);
    expect(hb).toBeGreaterThan(0);
    _poster({ journal: "OD", journeeId: j.id, libelle: "Intérêts en hors bilan", piece: "ESSAI-HB", saisiPar: 3, validePar: 3, lignes: [
      { compte: "0630", sens: "D", devise: "CDF", montant: hb, montantCdf: hb, contrat: `credit:${cid}` }, { compte: "096", sens: "C", devise: "CDF", montant: hb, montantCdf: hb, contrat: `credit:${cid}` }] });
    c.interetsHorsBilan = hb;
    const m2 = await lire();
    await connecter("plumbala");
    const cbs = (await api.banqueOperations.lire()).comptes, cdf = cbs.find((x) => x.devise === "CDF")!.id, usd = cbs.find((x) => x.devise === "USD")!.id;
    const r = await parLaFile<{ mode: string }>(await api.remboursementsCredit.rembourserBanque(cid, { mandataire: "Moi-même", compteBancaireId: cdf, montant: tout }));
    expect([r.mode, c.interetsHorsBilan]).toEqual(["banque", 0]);
    const m3 = await lire();
    expect(ecart(m2, m3)).toEqual({ LAB10: tout / 100, LAB13: tout / 100, PLAB18: tout / 100 });
    // Remboursement par l'épargne (S106) : compté pour son montant
    await connecter("plumbala");
    const k = (await api.remboursementsCredit.comptesClient(c.tiersId)).find((x) => x.devise === "CDF" && x.disponible >= 1000000)!;
    const re = await parLaFile<{ mode: string }>(await api.remboursementsCredit.rembourserEpargne(cid, { mandataire: "Moi-même", compteId: k.id, montant: 1000000, ordreClient: "Ordre écrit du 05/11/2026" }));
    expect(re.mode).toBe("epargne");
    const m4 = await lire();
    expect(ecart(m3, m4)).toEqual({ LAB10: 10000, LAB13: 10000, PLAB18: 10000 });
    // Salaire du personnel (S117) versé à un seul employé, puis virement client reçu par la banque (S53), visé et validé (S57)
    await connecter("plumbala");
    const ps = await api.operationsCompta.enregistrerMensuel({ cle: cle(), mode: "personnel", compteInstitutionId: null, devise: "CDF", total: 40000, lignes: [{ compteDepotId: m0c.c.id, montant: 40000 }] });
    await viserValider(ps.id);
    const vir = await api.banqueOperations.enregistrerVirement({ cle: cle(), type: "virement_client", date: "2026-11-05", compteBancaireId: usd, compteDepotId: kusd.c.id, libelle: "Ordre", montant: 30000, ...PARTIES });
    await connecter("jpmukendi"); expect((await api.banqueOperations.suivre(vir.id, "visa")).statut).toBe("visee");
    await connecter("lkabeya"); expect((await api.banqueOperations.suivre(vir.id, "validation")).statut).toBe("validee");
    await comptabiliserJournee(j.id, s.id);
    const taux = E0.coursListe.filter((x) => x.devise === "USD" && x.jour <= j.date).sort((a, b) => b.jour.localeCompare(a.jour))[0]!.cours, v = Math.round(300 * taux * 100) / 100;
    expect(ecart(m4, await lire())).toEqual({ LAB10: v, LAB11: 400, LAB13: Math.round((v + 400) * 100) / 100, PLAB17: 400, PLAB18: v });
  });

  it("saisie d'écriture (S109, p. 128 et 129) : lignes ajoutées une à une, visa (S113), validation (S114), comptabilisation (S111), journaux comptables (S115)", async () => {
    const { j, s } = await journeeOuverte();
    await expect(api.operationsCompta.lire()).rejects.toThrow("Droit manquant");
    await connecter("plumbala");
    const ctx = await api.operationsCompta.lire(), od = ctx.journaux.find((x) => x.code === "OD")!.id;
    expect([ctx.periodes.includes("11/2026"), ctx.periodes.includes("12/2026"), ctx.journaux.some((x) => x.type === "a_nouveaux")]).toEqual([true, false, false]);
    const base = { journalId: od, periode: "11/2026" };
    expect((await api.operationsCompta.ecritureOuvrir(base)).id).toBeNull();
    const l1 = { ...base, jour: 5, reference: "FA-12", libelle: "Honoraires", compte: "46100000", credit: 250000 };
    await expect(api.operationsCompta.ecritureAjouter({ ...l1, jour: 31 })).rejects.toThrow("Jour");
    await expect(api.operationsCompta.ecritureAjouter({ ...l1, jour: 6 })).rejects.toThrow("pas après la journée ouverte");
    await expect(api.operationsCompta.ecritureAjouter({ ...l1, compte: "57000000" })).rejects.toThrow("tenu par la gestion");
    await expect(api.operationsCompta.ecritureAjouter({ ...l1, compte: "33000000" })).rejects.toThrow("tenu par la gestion");
    await expect(api.operationsCompta.ecritureAjouter({ ...l1, debit: 5 })).rejects.toThrow("Débit ou Crédit");
    await expect(api.operationsCompta.ecritureAjouter({ ...l1, periode: "12/2026" })).rejects.toThrow("Période");
    await expect(api.operationsCompta.ecritureAjouter({ ...l1, libelle: " " })).rejects.toThrow("Libellé");
    let e = await api.operationsCompta.ecritureAjouter(l1);
    expect([e.statut, e.credit, e.lignes.length, e.jour, e.reference]).toEqual(["brouillon", 250000, 1, 5, "FA-12"]);
    await connecter("jpmukendi"); expect(await api.operationsCompta.visas("visa", "ecriture")).toEqual([]); await connecter("plumbala");
    const suite = { ...base, id: e.id, libelle: "Honoraires du mois" };
    await api.operationsCompta.ecritureAjouter({ ...suite, compte: "61000000", debit: 200000 });
    e = await api.operationsCompta.ecritureAjouter({ ...suite, compte: "61240000", debit: 50000 });
    expect([e.statut, e.debit, e.credit]).toEqual(["saisie", 250000, 250000]);
    e = await api.operationsCompta.ecritureSupprimer(e.id!, 3);
    expect([e.statut, e.lignes.length]).toEqual(["brouillon", 2]);
    expect((await api.operationsCompta.ecritureOuvrir(base)).id).toBe(e.id);
    e = await api.operationsCompta.ecritureAjouter({ ...base, libelle: "Honoraires du mois", compte: "61240000", debit: 50000 });
    await connecter("jpmukendi"); expect((await api.operationsCompta.visas("visa", "ecriture")).map((x) => [x.id, x.montant, x.date, x.libelle])).toEqual([[e.id, 250000, "2026-11-05", "Honoraires"]]); await connecter("plumbala");
    await expect(api.operationsCompta.viser(e.id!)).rejects.toThrow("Droit manquant");
    await viserValider(e.id!);
    await expect(api.operationsCompta.ecritureAjouter({ ...suite, compte: "61000000", debit: 1 })).rejects.toThrow("déjà visée");
    await expect(api.operationsCompta.ecritureSupprimer(e.id!, 1)).rejects.toThrow("déjà visée");
    expect((await api.operationsCompta.ecritureOuvrir(base)).id).toBeNull();
    const att = (await api.comptabilisation.aComptabiliser(j.id)).lignes.filter((x) => !x.piece).map((x) => [x.compte, x.debit, x.credit]).sort();
    expect(att).toEqual([["46100000", 0, 250000], ["61000000", 200000, 0], ["61240000", 50000, 0]]);
    await comptabiliserJournee(j.id, s.id);
    expect([soldeCompte("461"), soldeCompte("610"), soldeCompte("612")]).toEqual([-250000, 200000, 50000]);
    const o = _etat().operationsCompta.find((x) => x.id === e.id)!;
    expect([o.statut, o.piece.includes("OD")]).toEqual(["comptabilisee", true]);
    const jc = await api.etatsCompta.journauxContexte();
    expect([jc.exerciceActif, jc.mois.length]).toEqual([2026, 12]);
    // Allègement 7.12 : « Plan : Général / Analytique » montré seulement si une écriture définitive porte un compte auxiliaire
    const aux = _etat().ecritures.some((e) => _etat().journees.find((x) => x.id === e.journeeId)?.statut === "fermee" && e.lignes.some((l) => !!l.contrat));
    expect((await api.etatsCompta.contexte()).analytique).toBe(aux);
    const q = (k: Record<string, unknown>) => api.etatsCompta.journaux({ exercice: 2026, mois: 11, ...k });
    const jr = await q({ journalId: od });
    expect(jr.lignes.map((x) => [x.compte, x.debit, x.credit]).sort()).toEqual([["46100000", 0, 250000], ["61000000", 200000, 0], ["61240000", 50000, 0]]);
    expect([jr.totalDebit, jr.totalCredit]).toEqual([250000, 250000]);
    expect((await q({ journalId: od, mouvement: "C" })).lignes.map((x) => x.compte)).toEqual(["46100000"]);
    expect((await q({ journalId: od, montant: 200000 })).lignes.map((x) => x.compte)).toEqual(["61000000"]);
    expect([(await q({ journalId: od, libelle: "onoraires", libelleMode: "debut" })).lignes.length, (await q({ journalId: od, libelle: "onoraires", libelleMode: "contient" })).lignes.length]).toEqual([0, 3]);
    const c = await q({ type: "operations_diverses" });
    expect([c.lignes.every((x) => x.journal.startsWith("OD")), c.totalDebit === c.totalCredit]).toEqual([true, true]);
    expect((await q({ mois: 10 })).lignes).toEqual([]);
    await expect(api.etatsCompta.journaux({})).rejects.toThrow("Exercice");
    // B22 : schémas comptables appliqués, par évènement (Instr. BCC 008, art. 9 ; PCCI § 3.1)
    await expect(api.etatsCompta.schemas({ exercice: 2026 })).rejects.toThrow("Droit manquant");   // plan d'allègement, point 7.18 : au paramétrage des journaux (S30)
    await connecter("jpmukendi");
    const sc = await api.etatsCompta.schemas({ exercice: 2026 });
    const em = sc.schemas.find((x) => x.evenement === "ecriture_manuelle")!;
    expect([em.libelle, em.journaux, em.ecritures, em.debit.map((x) => x.compte), em.credit.map((x) => x.compte)]).toEqual(["Écriture saisie", ["OD"], 1, ["61000000", "61240000"], ["46100000"]]);   // comme le serveur
    expect([sc.exercice, sc.edition!.numero >= 1, (await api.etatsCompta.schemas({ exercice: 2025 })).schemas]).toEqual([2026, true, []]);
    await expect(api.etatsCompta.schemas({})).rejects.toThrow("Exercice");
  });

  it("date de valeur au libellé (PCCI § 3.4, al. 2 ; registre T343) : écriture saisie au jour de la veille et opération de banque datée de la veille, passées ce jour", async () => {
    const { j, s } = await journeeOuverte();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    await api.banques.enregistrerCompte({ banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "",
      compte: "56010001", numeroBancaire: "R-USD-1", devise: "USD" });
    await connecter("plumbala");
    const od = (await api.operationsCompta.lire()).journaux.find((x) => x.code === "OD")!.id, base = { journalId: od, periode: "11/2026" };
    const saisir = async (jour: number, libelle: string) => {
      const e = await api.operationsCompta.ecritureAjouter({ ...base, jour, reference: `R-${jour}`, libelle, compte: "46100000", credit: 1000 });
      return (await api.operationsCompta.ecritureAjouter({ ...base, id: e.id, libelle, compte: "61000000", debit: 1000 })).id!;
    };
    const veille = await saisir(4, "Régularisation"), duJour = await saisir(5, "Honoraires");
    const usd = (await api.banqueOperations.lire()).comptes[0]!.id;
    const enc = (date: string, libelle: string) => api.banqueOperations.enregistrer({ cle: cle(), type: "encaissement", date, compteBancaireId: usd, compte: "72700000", libelle, montant: 50000 });
    const b1 = await enc("2026-11-04", "Commission de la veille"), b2 = await enc("2026-11-05", "Commission du jour");
    await viserValider(veille, duJour);
    await connecter("jpmukendi"); for (const o of [b1, b2]) await api.banqueOperations.suivre(o.id, "visa");
    await connecter("lkabeya"); for (const o of [b1, b2]) await api.banqueOperations.suivre(o.id, "validation");
    await comptabiliserJournee(j.id, s.id);
    const ec = (id: number) => _etat().ecritures.find((x) => x.id === id)!.libelle;
    const parPiece = (piece: string) => _etat().ecritures.find((x) => x.piece === piece)!.libelle;
    const oc = (id: number) => ec(_etat().operationsCompta.find((o) => o.id === id)!.ecritureId!);
    const ob = (id: number) => parPiece(_etat().operationsBanque.find((o) => o.id === id)!.piece!);
    expect([oc(veille), oc(duJour), ob(b1.id), ob(b2.id)]).toEqual(["Régularisation, valeur 04/11/2026", "Honoraires", "Commission de la veille, valeur 04/11/2026", "Commission du jour"]);
  });

  it("hors bilan à la clôture (PCCI § 7.1, al. 2 ; § 7.3.1.2, al. 4 ; registre T345) : engagements en devise au cours de clôture, caution au-delà du restant dû bloquante", async () => {
    const cid = await creditMisEnPlace();
    const E = _etat(), j = E.journees.at(-1)!, ss = E.sessions.find((x) => x.journeeId === j.id && x.statut !== "fermee")!;
    await connecter("bkasongo");
    const k2 = E.comptes.find((k) => k.numero === "0412-000319-02")!;
    const g = await api.garanties.ajouter(cid, { type: "caution", cautionId: k2.tiersId, compteId: k2.id, montant: 1000000 });   // crédit pas encore débloqué : restant dû nul
    const c0 = E.coursListe.filter((x) => x.devise === "USD" && x.jour <= j.date).sort((a, b) => b.jour.localeCompare(a.jour))[0]!.cours;
    const ln = (compte: string, sens: "D" | "C", contrat: string) => ({ compte, sens, devise: "USD" as const, montant: 100000, montantCdf: Math.round(100000 * c0), contrat });
    _poster({ journal: "OD", journeeId: j.id, libelle: "Aval et caution reçue en devise", piece: "ESSAI-HB", saisiPar: 1, validePar: 2,
      lignes: [ln("0012", "D", "engagement:ES-HB"), ln("090", "C", "engagement:ES-HB"), ln("091", "D", "credit:999"), ln("0112", "C", "credit:999")] });
    await comptabiliserJournee(j.id, ss.id);
    await connecter("jpmukendi"); await api.journees.ouvrir("2026-12-01");
    E.coursListe.push({ id: 999, devise: "USD", jour: "2026-11-30", cours: 2900 } as (typeof E.coursListe)[number]);
    await connecter("plumbala");
    const q = { exercice: 2026, mois: 11 }, ctl = "Cautions et hypothèques reçues au plus égales au restant dû";
    const v = await api.finPeriode.apercuCloture(q);
    expect(v.mois!.controles.find((x) => x.libelle === ctl)).toMatchObject({ ok: false, bloquant: true });
    const ecart = 100000 * 2900 - Math.round(100000 * c0);
    expect(v.mois!.reevaluation.lignes.filter((x) => x.compte.startsWith("0")).map((x) => [x.compte.slice(0, 3), x.ecart]).sort())
      .toEqual([["001", ecart], ["011", -ecart], ["090", -ecart], ["091", ecart]].sort());
    await expect(api.finPeriode.cloturerMois(q)).rejects.toThrow(ctl);
    await connecter("bkasongo"); await api.garanties.liberer(g.garanties[0]!.id, { montant: 1000000 });
    await connecter("plumbala");
    expect((await api.finPeriode.cloturerMois(q)).periodes[10]!.cloture).toBe(true);
    const act = E.ecritures.filter((e) => e.libelle === "Actualisation du hors bilan au 30/11/2026");
    expect([act.length, act[0]!.type, act[0]!.lignes.every((l) => l.compte.startsWith("0") && l.montant === 0)]).toEqual([1, "reevaluation", true]);
    const solde = (p: string) => E.ecritures.flatMap((e) => e.lignes).filter((l) => l.compte.startsWith(p) && l.devise === "USD").reduce((t, l) => t + (l.sens === "D" ? l.montantCdf : -l.montantCdf), 0);
    expect([solde("0012"), solde("090"), solde("091"), solde("0112")]).toEqual([290000000, -290000000, 290000000, -290000000]);
    expect(E.ecritures.filter((e) => e.type === "reevaluation").flatMap((e) => e.lignes).some((l) => /^(623|723|472|473)/.test(l.compte) && l.devise === "USD")).toBe(false);
  });

  it("caution d'un crédit passé en perte : engagée au plus pour le reste suivi au 0612, sinon la clôture est refusée (PCCI § 7.3.1.2, al. 4 ; registre T345)", async () => {
    const cid = await creditMisEnPlace();
    const E = _etat(), j = E.journees.at(-1)!, ss = E.sessions.find((x) => x.journeeId === j.id && x.statut !== "fermee")!;
    await connecter("bkasongo");
    const k2 = E.comptes.find((k) => k.numero === "0412-000319-02")!;
    await api.garanties.ajouter(cid, { type: "caution", cautionId: k2.tiersId, compteId: k2.id, montant: 1000000 });
    const c = E.credits.find((x) => x.id === cid)!;
    c.statut = "passe_en_perte";
    const radier = (m: number, d: "D" | "C", cr: "D" | "C") => _poster({ journal: "OD", journeeId: E.journees.at(-1)!.id, libelle: "Essai : reste du crédit suivi en hors bilan", piece: `ESSAI-R${m}`, saisiPar: 1, validePar: 2,
      lignes: [{ compte: "0612", sens: d, devise: c.devise, montant: m, montantCdf: m, contrat: `credit:${cid}` }, { compte: "096", sens: cr, devise: c.devise, montant: m, montantCdf: m, contrat: `credit:${cid}` }] });
    radier(1000000, "D", "C");
    await comptabiliserJournee(j.id, ss.id);
    await connecter("jpmukendi"); await api.journees.ouvrir("2026-12-01");
    await connecter("plumbala");
    const q = { exercice: 2026, mois: 11 }, ctl = "Cautions et hypothèques reçues au plus égales au restant dû";
    const controle = async () => (await api.finPeriode.apercuCloture(q)).mois!.controles.find((x) => x.libelle === ctl)!;
    expect((await controle()).ok).toBe(true);                                       // caution égale au reste radié : admise, comme le serveur
    radier(400000, "C", "D");                                                         // le reste suivi au 0612 baisse à 600 000
    expect(await controle()).toMatchObject({ ok: false, bloquant: true });
    await expect(api.finPeriode.cloturerMois(q)).rejects.toThrow(ctl);
  });

  it("créance de la mise en jeu : à la clôture, au sous-compte 390x de son ancienneté ; le remboursement crédite ce sous-compte (PCCI, compte 39 ; registre T348)", async () => {
    const { j, s: ss } = await journeeOuverte();
    await connecter("jpmukendi");
    arreterFondsPropres("2026-11-01", 100000000000);
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    await api.banques.enregistrerCompte({ banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "",
      compte: "56010003", numeroBancaire: "R-CDF-1", devise: "CDF" });
    await connecter("bkasongo");
    const cb = (await api.engagements.contexte()).banques.find((x) => x.numero === "R-CDF-1")!, ce = (await api.engagements.beneficiaire(1)).comptes.find((x) => x.devise === "CDF")!;
    const e = await api.engagements.enregistrer({ tiersId: 1, reference: "ES-091", type: "caution", description: "Caution de marché", montant: 1000000, duree: 6, pourcentage: "0",
      forfait: 0, garantie: 0, compteEpargneId: ce.id, compteGarantiId: ce.id, compteBancaireId: cb.id, consultationCrLe: "2026-11-05", consultationCrRef: "CR-2026-0191",
      consentementLe: "2026-11-05", consentementRef: "CS-2026-0191" });
    const E = _etat(), dispo = (await api.engagements.beneficiaire(1)).comptes.find((x) => x.id === ce.id)!.disponible;
    E.blocages.push({ id: Math.max(0, ...E.blocages.map((b) => b.id)) + 1, compteId: ce.id, montant: dispo, motif: "Essai", debut: j.date, posePar: 1, fin: "", levePar: null, motifLevee: "" });
    await api.engagements.finir(e.id, { motif: "mise_en_jeu", montant: 80000 });
    const x = E.engagementsSignature.find((y) => y.id === e.id)!;
    expect(x.creanceLe).toBe(j.date);
    x.creanceLe = "2026-10-16";                                                       // mise en jeu 45 jours avant la fin de novembre
    const solde = (n: string) => E.ecritures.flatMap((y) => y.lignes).filter((y) => y.compte.startsWith(n) && y.contrat === "engagement:ES-091").reduce((t, y) => t + (y.sens === "D" ? y.montant : -y.montant), 0);
    await comptabiliserJournee(j.id, ss.id);
    await connecter("jpmukendi"); await api.journees.ouvrir("2026-12-01");
    await connecter("plumbala");
    await api.finPeriode.cloturerMois({ exercice: 2026, mois: 11 });
    const lg = E.ecritures.filter((y) => y.libelle === "Reclassement des créances sur engagements par signature au 30/11/2026");
    expect([lg.length, solde("3900"), solde("3901")]).toEqual([1, 0, 80000]);
    E.blocages.find((b) => b.motif === "Essai")!.fin = j.date;
    await connecter("bkasongo");
    await api.engagements.rembourserCreance(e.id, { montant: 30000, compteId: ce.id });
    expect([solde("3900"), solde("3901")]).toEqual([0, 50000]);
  });

  it("autres opérations (S116, p. 133 à 135) : virement, prélèvement, compte à compte ; le disponible tient compte des sorties saisies (T21) ; sans frais (Instr. BCC 37)", async () => {
    const { j, s } = await journeeOuverte();
    await connecter("plumbala");
    const k0 = compteDe("0412-000318", "CDF"), r0 = compteDe("0412-000319", "CDF"), usd = compteDe("0412-000319", "USD").c;
    const comptes = async (tid: number, id: number) => (await api.operationsCompta.comptesDuClient(tid)).find((x) => x.id === id)!;
    const k = await comptes(k0.tid, k0.c.id), r = await comptes(r0.tid, r0.c.id);
    expect([k.numeroComptable, k.solde > 0]).toEqual(["330", true]);
    const v = { cle: cle(), type: "prelevement", date: "2026-11-05", compteDepotId: k.id, lignes: [{ compte: "72700000", libelle: "Commission de tenue", montant: 5000 }], ordreClient: "" };
    await expect(api.operationsCompta.enregistrerVirement(v)).rejects.toThrow("Ordre du client");   // plan d'allègement, point 7.3
    v.ordreClient = "Clause 4 du contrat de compte";
    await expect(api.operationsCompta.enregistrerVirement({ ...v, type: "" })).rejects.toThrow("Type opération");
    await expect(api.operationsCompta.enregistrerVirement({ ...v, compteDepotId: null })).rejects.toThrow("N° Compte");
    await expect(api.operationsCompta.enregistrerVirement({ ...v, lignes: [{ compte: "57000000", libelle: "x", montant: 5 }] })).rejects.toThrow("tenu par la gestion");
    await expect(api.operationsCompta.enregistrerVirement({ ...v, lignes: [...v.lignes, ...v.lignes] })).rejects.toThrow("multiligne");
    await expect(api.operationsCompta.enregistrerVirement({ ...v, lignes: [{ compte: "72700000", libelle: "x", montant: k.solde + 100 }] })).rejects.toThrow("insuffisant");
    await expect(api.operationsCompta.enregistrerVirement({ ...v, date: "2026-11-06" })).rejects.toThrow("dépasser la journée");
    const p = await api.operationsCompta.enregistrerVirement(v);
    expect([p.statut, p.debit, p.credit, p.compteEpargne, p.numeroComptable]).toEqual(["saisie", 5000, 0, k.numero, "330"]);
    expect((await api.operationsCompta.enregistrerVirement(v)).id).toBe(p.id);
    expect((await comptes(k0.tid, k.id)).solde).toBe(k.solde - 5000);
    const vi = await api.operationsCompta.enregistrerVirement({ cle: cle(), type: "virement", compteDepotId: k.id, multiligne: true,
      lignes: [{ compte: "61000000", libelle: "Intérêts du mois", montant: 300 }, { compte: "61240000", libelle: "Bonus", montant: 200 }] });
    expect([vi.credit, vi.debit, vi.montant]).toEqual([500, 0, 500]);
    await expect(api.operationsCompta.enregistrerCompteACompte({ cle: cle(), onglet: "dav", emetteurId: k.id, recepteurId: r.id, montant: 20000 })).rejects.toThrow("loi 18/019, art. 42");
    const c = { cle: cle(), onglet: "dav", emetteurId: k.id, recepteurId: r.id, montant: 20000, ordreClient: "Ordre de virement du 05/11/2026" };
    await expect(api.operationsCompta.enregistrerCompteACompte({ ...c, recepteurId: usd.id })).rejects.toThrow("même devise");
    await expect(api.operationsCompta.enregistrerCompteACompte({ ...c, recepteurId: k.id })).rejects.toThrow("autre compte");
    await expect(api.operationsCompta.enregistrerCompteACompte({ ...c, montant: k.solde })).rejects.toThrow("insuffisant");
    await expect(api.operationsCompta.enregistrerCompteACompte({ ...c, onglet: "tontine" })).rejects.toThrow("compte tontine");
    const cc = await api.operationsCompta.enregistrerCompteACompte(c);
    expect([cc.type, cc.compteEmetteur, cc.compteRecepteur, cc.montant]).toEqual(["compte_a_compte", k.numero, r.numero, 20000]);
    expect(_etat().operationsCompta.find((x) => x.id === cc.id)!.ordreClient).toBe("Ordre de virement du 05/11/2026");
    await connecter("jpmukendi"); expect((await api.operationsCompta.visas("visa", "virement")).map((x) => x.id)).toEqual([p.id, vi.id]); await connecter("plumbala");
    await connecter("jpmukendi"); expect((await api.operationsCompta.visas("visa", "compte_a_compte")).map((x) => x.id)).toEqual([cc.id]); await connecter("plumbala");
    expect((await api.operationsCompta.saisies("prelevement")).map((x) => x.id)).toEqual([p.id]);
    await connecter("jpmukendi"); await expect(api.operationsCompta.visas("validation", "diverse")).rejects.toThrow("Liste inconnue"); await connecter("plumbala");
    await viserValider(p.id, vi.id, cc.id);
    await comptabiliserJournee(j.id, s.id);
    expect([(await comptes(k0.tid, k.id)).solde, (await comptes(r0.tid, r.id)).solde]).toEqual([k.solde - 5000 + 500 - 20000, r.solde + 20000]);
    expect([soldeCompte("727"), soldeCompte("610"), soldeCompte("612")]).toEqual([-5000, 300, 200]);
    expect(_etat().operationsCompta.filter((x) => x.statut === "comptabilisee" && x.piece !== "").length).toBe(3);
    expect(await soldeCdfGrandLivre()).toBe(0);
  });

  it("opération diverse (S116, p. 134 et 135) visée (S113) puis payée en caisse avec son billetage (S82, p. 93 et 94) ; opération déplacée : autre agence seulement", async () => {
    const { s } = await journeeOuverte();
    await connecter("plumbala");
    const d = { cle: cle(), sens: "DECAISSEMENT", date: "2026-11-05", lignes: [{ compte: "61000000", libelle: "Prime d'assurance", montant: 5000000 }] };
    await expect(api.operationsCompta.enregistrerDiverse({ ...d, sens: "X" })).rejects.toThrow("Type opération");
    await expect(api.operationsCompta.enregistrerDiverse({ ...d, lignes: [{ compte: "57000000", libelle: "x", montant: 5 }] })).rejects.toThrow("tenu par la gestion");
    const o = await api.operationsCompta.enregistrerDiverse(d);
    expect([o.statut, o.debit, o.credit, o.dateVisa]).toEqual(["saisie", 5000000, 0, ""]);
    const e = await api.operationsCompta.enregistrerDiverse({ cle: cle(), sens: "ENCAISSEMENT", lignes: [{ compte: "72700000", libelle: "Vente de carnets", montant: 1000000 }] });
    await connecter("jpmukendi"); expect((await api.operationsCompta.visas("visa", "diverse")).map((x) => x.id)).toEqual([o.id, e.id]); await connecter("plumbala");
    await expect(api.operationsCompta.enregistrerDeplacee({ cle: cle(), agenceId: 1, sens: "DEPOT", nom: "Mbuyi Paul", numeroCompte: "0412-000319-02", montant: 3000000 })).rejects.toThrow("autre que la vôtre");
    await expect(api.operationsCompta.enregistrerDeplacee({ cle: cle(), agenceId: null, sens: "DEPOT", nom: "x", numeroCompte: "y", montant: 5 })).rejects.toThrow("Agence");
    await connecter("engalula");
    expect(await api.operationsCompta.aPayer("diverse")).toEqual([]);
    await connecter("jpmukendi");
    for (const x of [o, e]) expect((await api.operationsCompta.viser(x.id)).statut).toBe("visee");
    await connecter("engalula");
    expect((await api.operationsCompta.aPayer("diverse")).map((x) => [x.id, x.debit, x.credit, x.lignes[0]!.compte])).toEqual([[o.id, 5000000, 0, "61000000"], [e.id, 0, 1000000, "72700000"]]);
    const avant = await api.caisses.theorique(s.id, "CDF");
    await expect(api.operationsCompta.payer(o.id, { cle: cle(), coupures: {} })).rejects.toThrow("billetage");
    const pay = await api.operationsCompta.payer(o.id, { cle: cle(), coupures: billets(avant, 5000000) });
    expect([pay.statut, pay.piece.includes("CA")]).toEqual(["payee", true]);
    await expect(api.operationsCompta.payer(o.id, { cle: cle(), coupures: billets(avant, 5000000) })).rejects.toThrow("Rien à valider");
    expect((await api.operationsCompta.payer(e.id, { cle: cle(), coupures: { 10000: 1 } })).statut).toBe("payee");
    const apres = await api.caisses.theorique(s.id, "CDF"), total = (c: Comptage) => Object.entries(c).reduce((t, [v, n]) => t + Number(v) * (n ?? 0), 0);
    expect(total(apres) - total(avant)).toBe((1000000 - 5000000) / 100);
    expect([soldeCompte("610"), soldeCompte("727")]).toEqual([5000000, -1000000]);
    expect(await soldeCdfGrandLivre()).toBe(0);
  });

  it("espèces refusées quel qu'en soit le montant (loi 22/068, art. 24 ; registre T305) : personnel, prestataires, impôts et taxes, comme le serveur", async () => {
    sansDonneesDemo();
    const { s } = await journeeOuverte();
    await connecter("jpmukendi");
    const ref = async (compte: string, libelle: string) =>
      (await api.edDivers.enregistrer({ sens: "CHARGE", compte, statut: "ACTIF", libelle })).operations.find((x) => x.libelle === libelle)!;
    const prime = await ref("65000000", "Prime de fin d'année"), fourn = await ref("64000000", "Fournitures de bureau");
    const agent = (await adm.droits.lire()).profils.find((p) => p.nom === "AGENT DE CRÉDIT")!.id;
    await adm.droits.enregistrer(agent, { droits: [...new Set([...(await adm.droits.lire(agent)).octroyes, "S114"])] });
    await api.facture.enregistrerType({ code: "ACHA_M", libelle: "Achat de matériel" });
    // ED divers au guichet : une prime au personnel (65) est refusée en espèces, même pour 1 000 CDF ; des fournitures (640) passent
    await connecter("engalula");
    const ed = (operationId: number) => api.guichet.edDivers({ cle: cle(), typeOperation: "DECAISSEMENT", operationId, montants: { CDF: 100000 }, coupures: { CDF: { 1000: 1 } }, libelle: "" });
    await expect(ed(prime.id)).rejects.toThrow("art. 24");
    expect((await ed(fourn.id)).type).toBe("ed_decaissement");
    // Opération diverse payée en caisse : impôt retenu (433) et impôt foncier (66) refusés ; un encaissement au 433 et un décaissement au 640 passent
    await connecter("plumbala");
    const d = { cle: cle(), sens: "DECAISSEMENT", date: "2026-11-05", lignes: [{ compte: "43300000", libelle: "IPR de novembre", montant: 50000 }] };
    await expect(api.operationsCompta.enregistrerDiverse(d)).rejects.toThrow("art. 24");
    await expect(api.operationsCompta.enregistrerDiverse({ ...d, lignes: [{ compte: "66000000", libelle: "Impôt foncier", montant: 50000 }] })).rejects.toThrow("art. 24");
    expect((await api.operationsCompta.enregistrerDiverse({ ...d, cle: cle(), sens: "ENCAISSEMENT" })).statut).toBe("saisie");
    const o = await api.operationsCompta.enregistrerDiverse({ ...d, cle: cle(), lignes: [{ compte: "64000000", libelle: "Fournitures", montant: 50000 }] });
    await connecter("jpmukendi"); expect((await api.operationsCompta.viser(o.id)).statut).toBe("visee");
    // le paiement en caisse revérifie : une opération dont la ligne porte sur 421 (rémunérations dues) ne sort pas en espèces
    const oc = _etat().operationsCompta.find((x) => x.id === o.id)!;
    oc.lignes[0]!.compte = "42100000";
    await connecter("engalula");
    const cp = billets(await api.caisses.theorique(s.id, "CDF"), 50000);
    await expect(api.operationsCompta.payer(o.id, { cle: cle(), coupures: cp })).rejects.toThrow("art. 24");
    oc.lignes[0]!.compte = "64000000";
    expect((await api.operationsCompta.payer(o.id, { cle: cle(), coupures: cp })).statut).toBe("payee");
    // Règlement de facture : honoraires (642) refusés en espèces, acceptés par virement ; fournitures (640) acceptées en espèces
    await connecter("plumbala");
    await api.refTiers.enregistrer("tiers", { typeTiers: "FOURNISSEUR", intitule: "Papeterie du Fleuve", compte: "40000000" });
    const four = (await api.facturesFournisseurs.contexte()).fournisseurs[0]!.id;
    const facture = async (compte: string, reference: string) => {
      await connecter("plumbala");
      const f = await api.facturesFournisseurs.enregistrerFacture({ cle: cle(), fournisseurId: four, directe: true, compte, montantHt: 300000, reference, libelle: reference });
      await connecter("jpmukendi"); await api.facturesFournisseurs.viser("facture", f.id);
      await connecter("bkasongo"); await api.facturesFournisseurs.valider("facture", f.id);
      return f;
    };
    const fh = await facture("64250000", "HON-11"), ff = await facture("64000000", "FOU-11");
    await connecter("plumbala");
    const rg = (factureId: number, mode: string) => api.facturesFournisseurs.enregistrerReglement({ cle: cle(), factureId, montant: 100000, mode });
    await expect(rg(fh.id, "ESPECE")).rejects.toThrow("art. 24");
    expect((await rg(fh.id, "VIREMENT")).statut).toBe("saisie");
    expect((await rg(ff.id, "ESPECE")).statut).toBe("saisie");
  });

  it("virements mensuels (S117, p. 135 et 136) : domiciliation de salaire et prélèvement automatique, sans commission (Instr. BCC 37)", async () => {
    const { j, s } = await journeeOuverte();
    await connecter("plumbala");
    const i0 = compteDe("0412-000318", "CDF"), e0 = compteDe("0412-000319", "CDF"), usd = compteDe("0412-000319", "USD").c;
    const comptes = async (tid: number, id: number) => (await api.operationsCompta.comptesDuClient(tid)).find((x) => x.id === id)!;
    const inst = await comptes(i0.tid, i0.c.id), emp = await comptes(e0.tid, e0.c.id);
    await expect(api.operationsCompta.enregistrerMensuel({ cle: cle(), mode: "domiciliation", compteInstitutionId: inst.id, total: 60000, lignes: [{ compteDepotId: emp.id, montant: 60000 }] }))
      .rejects.toThrow("Ordre du client (loi 18/019, art. 42");
    const d = { cle: cle(), mode: "domiciliation", compteInstitutionId: inst.id, total: 60000, ordreClient: "Convention de domiciliation n° 12", lignes: [{ compteDepotId: emp.id, montant: 60000, commission: 0 }] };
    await expect(api.operationsCompta.enregistrerMensuel({ ...d, lignes: [{ compteDepotId: emp.id, montant: 60000, commission: 500 }] })).rejects.toThrow("Commission : aucune");
    await expect(api.operationsCompta.enregistrerMensuel({ ...d, total: 50000 })).rejects.toThrow("Salaire total");
    await expect(api.operationsCompta.enregistrerMensuel({ ...d, lignes: [{ compteDepotId: usd.id, montant: 60000 }] })).rejects.toThrow("devise");
    await expect(api.operationsCompta.enregistrerMensuel({ ...d, total: 120000, lignes: [...d.lignes, ...d.lignes] })).rejects.toThrow("déjà dans la liste");
    await expect(api.operationsCompta.enregistrerMensuel({ ...d, lignes: [] })).rejects.toThrow("au moins un compte");
    const o = await api.operationsCompta.enregistrerMensuel(d);
    expect([o.type, o.debit, o.montant, o.lignes[0]!.numero]).toEqual(["domiciliation", 60000, 60000, emp.numero]);
    expect(_etat().operationsCompta.find((x) => x.id === o.id)!.ordreClient).toBe("Convention de domiciliation n° 12");
    await expect(api.operationsCompta.enregistrerMensuel({ cle: cle(), mode: "prelevement", compteInstitutionId: inst.id, lignes: [{ compteDepotId: emp.id, montant: 1500 }] }))
      .rejects.toThrow(`Compte ${emp.numero} : à remplir : Autorisation de prélèvement (loi 18/019, art. 42 et 58)`);
    const pa = await api.operationsCompta.enregistrerMensuel({ cle: cle(), mode: "prelevement", compteInstitutionId: inst.id, lignes: [{ compteDepotId: emp.id, montant: 1500, autorisation: "AP-2026-031" }] });
    expect([pa.type, pa.credit, pa.lignes[0]!.autorisation]).toEqual(["prelevement_auto", 1500, "AP-2026-031"]);
    expect((await comptes(e0.tid, emp.id)).solde).toBe(emp.solde - 1500);
    // Salaire du personnel (registre S117-7) : du compte 421 vers les comptes des employés
    const sp = { cle: cle(), mode: "personnel", compteInstitutionId: null, devise: "CDF", total: 40000, lignes: [{ compteDepotId: emp.id, montant: 40000 }] };
    await expect(api.operationsCompta.enregistrerMensuel({ ...sp, total: 1 })).rejects.toThrow("Salaire total");
    await expect(api.operationsCompta.enregistrerMensuel({ ...sp, lignes: [{ compteDepotId: usd.id, montant: 40000 }] })).rejects.toThrow("devise");
    const ps = await api.operationsCompta.enregistrerMensuel(sp);
    expect([ps.type, ps.operation, ps.credit]).toEqual(["salaire_personnel", "Salaire du personnel", 40000]);
    await connecter("jpmukendi"); expect((await api.operationsCompta.visas("visa", "virement")).map((x) => x.id)).toEqual([o.id, pa.id, ps.id]); await connecter("plumbala");
    await viserValider(o.id, pa.id, ps.id);
    await comptabiliserJournee(j.id, s.id);
    expect([(await comptes(i0.tid, inst.id)).solde, (await comptes(e0.tid, emp.id)).solde]).toEqual([inst.solde - 60000 + 1500, emp.solde + 60000 - 1500 + 40000]);
    expect(_etat().ecritures.flatMap((e) => e.lignes).filter((l) => l.compte.startsWith("421")).reduce((t, l) => t + (l.sens === "D" ? l.montant : -l.montant), 0)).toBe(40000);
    expect(await soldeCdfGrandLivre()).toBe(0);
  });

  it("interdiction judiciaire (loi 18/019, art. 91 ; Instr. BCC 52, art. 10) : notée sur la fiche, ordres du client refusés tant qu'elle court, notification et levée à la CIP", async () => {
    await journeeOuverte();
    const k0 = compteDe("0412-000318", "CDF"), r0 = compteDe("0412-000319", "CDF");
    await connecter("bkasongo");
    const b = { prononceeLe: "2026-10-20", dureeAns: 3, reference: "RP 145/2026" };
    await expect(api.conformite.noterInterdiction(k0.tid, {})).rejects.toThrow("À remplir : Interdiction judiciaire prononcée le, Durée (ans), Référence.");
    await expect(api.conformite.noterInterdiction(k0.tid, { ...b, dureeAns: 1 })).rejects.toThrow("de deux à cinq ans");
    await expect(api.conformite.noterInterdiction(k0.tid, { ...b, dureeAns: 6 })).rejects.toThrow("de deux à cinq ans");
    await expect(api.conformite.noterInterdiction(k0.tid, { ...b, prononceeLe: "2026-11-06" })).rejects.toThrow("journée ouverte");
    expect(await api.conformite.noterInterdiction(k0.tid, b)).toMatchObject({ prononceeLe: "2026-10-20", dureeAns: 3, reference: "RP 145/2026", enCours: true });
    await expect(api.conformite.noterInterdiction(k0.tid, b)).rejects.toThrow("déjà en cours");
    expect([(await api.tiers.lire(k0.tid))!.interdiction!.enCours, (await api.tiers.lire(r0.tid))!.interdiction]).toEqual([true, null]);
    await connecter("engalula");
    await expect(api.conformite.noterInterdiction(r0.tid, b)).rejects.toThrow("Droit manquant");
    await connecter("plumbala");
    const msg = "Client 0412-000318 : interdiction judiciaire en cours, il ne peut établir ni ordre de virement ni autorisation de prélèvement (loi 18/019, art. 91).";
    const cc = { onglet: "dav", emetteurId: k0.c.id, recepteurId: r0.c.id, montant: 2000, ordreClient: "Ordre de virement du 05/11/2026" };
    const v = { type: "prelevement", date: "2026-11-05", compteDepotId: k0.c.id, ordreClient: "Clause 4", lignes: [{ compte: "72700000", libelle: "Commission", montant: 500 }] };
    const dom = { mode: "domiciliation", compteInstitutionId: k0.c.id, total: 3000, ordreClient: "Convention n° 12", lignes: [{ compteDepotId: r0.c.id, montant: 3000, commission: 0 }] };
    const pa = { mode: "prelevement", compteInstitutionId: r0.c.id, lignes: [{ compteDepotId: k0.c.id, montant: 1500, autorisation: "AP-2026-031" }] };
    const essais = [() => api.operationsCompta.enregistrerCompteACompte({ cle: cle(), ...cc }), () => api.operationsCompta.enregistrerVirement({ cle: cle(), ...v }),
      () => api.operationsCompta.enregistrerMensuel({ cle: cle(), ...dom }), () => api.operationsCompta.enregistrerMensuel({ cle: cle(), ...pa })];
    for (const f of essais) await expect(f()).rejects.toThrow(msg);
    expect((await api.operationsCompta.enregistrerVirement({ cle: cle(), type: "virement", compteDepotId: k0.c.id, lignes: [{ compte: "61000000", libelle: "Intérêts", montant: 300 }] })).credit).toBe(300);
    expect((await api.operationsCompta.enregistrerCompteACompte({ cle: cle(), ...cc, emetteurId: r0.c.id, recepteurId: k0.c.id })).montant).toBe(2000);   // le client reste bénéficiaire
    await connecter("bkasongo");
    await expect(api.conformite.leverInterdiction(k0.tid, {})).rejects.toThrow("À remplir : Mainlevée le, Référence.");
    await expect(api.conformite.leverInterdiction(k0.tid, { mainleveeLe: "2026-10-19", reference: "Arrêt 12" })).rejects.toThrow("précède");
    await expect(api.conformite.leverInterdiction(k0.tid, { mainleveeLe: "2026-11-06", reference: "Arrêt 12" })).rejects.toThrow("journée ouverte");
    await expect(api.conformite.leverInterdiction(r0.tid, { mainleveeLe: "2026-11-05", reference: "x" })).rejects.toThrow("Aucune interdiction");
    expect(await api.conformite.leverInterdiction(k0.tid, { mainleveeLe: "2026-11-05", reference: "Arrêt 12" })).toMatchObject({ mainleveeLe: "2026-11-05", mainleveeReference: "Arrêt 12", enCours: false });
    await expect(api.conformite.leverInterdiction(k0.tid, { mainleveeLe: "2026-11-05", reference: "Arrêt 12" })).rejects.toThrow("Aucune interdiction");
    await connecter("plumbala");
    for (const f of essais) expect((await f()).id).toBeGreaterThan(0);
    await connecter("bkasongo");
    expect(await api.conformite.noterInterdiction(k0.tid, { ...b, prononceeLe: "2026-11-05", dureeAns: 2 })).toMatchObject({ enCours: true });   // une nouvelle, après la levée
    await connecter("jpmukendi");
    const l = (await api.conformite.cip("2026-11-01", "2026-11-30")).filter((e) => ["interdiction_judiciaire", "levee_interdiction_judiciaire"].includes(e.type));
    expect(l.map((e) => [e.type, e.typeLibelle, e.membre, e.date, e.echeance]).sort()).toEqual([
      ["interdiction_judiciaire", "Interdiction judiciaire", "0412-000318", "2026-11-05", "2026-11-09"],
      ["interdiction_judiciaire", "Interdiction judiciaire", "0412-000318", "2026-11-05", "2026-11-09"],
      ["levee_interdiction_judiciaire", "Levée d'une interdiction judiciaire", "0412-000318", "2026-11-05", "2026-11-09"]]);
    const j = _etat().interdictionsJudiciaires![0]!.id;
    await api.conformite.declarerCip({ evenements: [{ type: "interdiction_judiciaire", objetId: j }, { type: "levee_interdiction_judiciaire", objetId: j }], date: "2026-11-05", reference: "CIP-J1" });
    // Chaque interdiction se juge seule : celle notée après la levée des autres, au prononcé antérieur, court, se montre sur la fiche et se lève
    await connecter("bkasongo");
    await api.conformite.leverInterdiction(k0.tid, { mainleveeLe: "2026-11-05", reference: "Arrêt 13" });
    expect(await api.conformite.noterInterdiction(k0.tid, { ...b, prononceeLe: "2026-10-01", reference: "RP 7/2026" })).toMatchObject({ prononceeLe: "2026-10-01", reference: "RP 7/2026", enCours: true });
    expect((await api.tiers.lire(k0.tid))!.interdiction).toMatchObject({ reference: "RP 7/2026", enCours: true });
    await connecter("plumbala");
    await expect(essais[0]!()).rejects.toThrow(msg);
    await connecter("bkasongo");
    expect(await api.conformite.leverInterdiction(k0.tid, { mainleveeLe: "2026-11-05", reference: "Arrêt 14" })).toMatchObject({ reference: "RP 7/2026", mainleveeReference: "Arrêt 14", enCours: false });
    await expect(api.conformite.leverInterdiction(k0.tid, { mainleveeLe: "2026-11-05", reference: "Arrêt 15" })).rejects.toThrow("Aucune interdiction");
  });

  it("interdiction judiciaire (loi 18/019, art. 91) : prélèvement S53 et remboursement par prélèvement (S106) refusés", async () => {
    const cid = await creditDebloque();
    await connecter("jpmukendi");
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    await api.banques.enregistrerCompte({ banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "",
      compte: "56010002", numeroBancaire: "R-CDF-1", devise: "CDF" });
    await connecter("plumbala");
    const tid = _etat().credits.find((x) => x.id === cid)!.tiersId;
    const k = (await api.remboursementsCredit.comptesClient(tid)).find((x) => x.devise === "CDF" && x.disponible >= 1000)!;
    const s53 = { type: "prelevement_client" as const, date: "2026-11-05", compteBancaireId: (await api.banqueOperations.lire()).comptes[0]!.id, compteDepotId: k.id, libelle: "Facture",
      montant: 1000, ordreClient: "Ordre écrit du 05/11/2026", ...PARTIES };
    await connecter("bkasongo");
    await api.conformite.noterInterdiction(tid, { prononceeLe: "2026-11-01", dureeAns: 5, reference: "RP 9/2026" });
    await connecter("plumbala");
    await expect(api.banqueOperations.enregistrerVirement({ ...s53, cle: cle() })).rejects.toThrow("interdiction judiciaire en cours");
    await expect(api.remboursementsCredit.rembourserEpargne(cid, { mandataire: "Moi-même", compteId: k.id, montant: 1000, ordreClient: "Ordre écrit" })).rejects.toThrow("(loi 18/019, art. 91)");
    await connecter("bkasongo");
    await api.conformite.leverInterdiction(tid, { mainleveeLe: "2026-11-05", reference: "Arrêt 3" });
    await connecter("plumbala");
    expect((await api.banqueOperations.enregistrerVirement({ ...s53, cle: cle() })).type).toBe("prelevement_client");
  });
  it("factures des fournisseurs (S107, p. 124 à 128 et 147 à 153) : commande et tranches, facture, visa, validation, règlement par chèque et en espèces (S141), déclaration de taxe (S108)", async () => {
    sansDonneesDemo();
    const { j, s } = await journeeOuverte();
    await connecter("jpmukendi");
    const agent = (await adm.droits.lire()).profils.find((p) => p.nom === "AGENT DE CRÉDIT")!.id;
    await adm.droits.enregistrer(agent, { droits: [...new Set([...(await adm.droits.lire(agent)).octroyes, "S114"])] });
    await api.facture.enregistrerType({ code: "ACHA_M", libelle: "Achat de matériel" });
    await api.facture.enregistrerElement({ libelle: "Retenue sur loyers", compte: "43300000", taux: "20", retenue: true });
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    await api.banques.enregistrerCompte({ banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "", compte: "56010003", numeroBancaire: "R-CDF-1", devise: "CDF" });
    await connecter("plumbala");
    await api.refTaxes.enregistrer("taxes", { code: "TVA", designation: "Taxe sur la valeur ajoutée", taux: "16", compte: "43200000" });
    await api.refTaxes.enregistrer("taxes", { code: "PNR", designation: "Prélèvement prestataires non-résidents", taux: "14", compte: "43300000" });
    await api.refTiers.enregistrer("tiers", { typeTiers: "FOURNISSEUR", intitule: "Papeterie du Fleuve", compte: "40000000" });
    const ctx = await api.facturesFournisseurs.contexte(), four = ctx.fournisseurs[0]!.id, tc = ctx.typesCommande[0]!.id, tx = Object.fromEntries(ctx.taxes.map((t) => [t.code, t.id]));
    const cb = ctx.comptesBancaires[0]!.id;
    await api.chequiers.generer({ cle: cle(), compteBancaireId: cb, nbFeuillets: 25, debut: "0000001", barre: true });
    const ligne = { compte: "61000000", designation: "Rames de papier", unite: "Rame", quantite: "50", prixUnitaire: 55000, tva: true };
    const cmd = { cle: cle(), typeCommandeId: tc, fournisseurId: four, libelle: "Fournitures", lignes: [ligne], tranches: [{ date: "2026-11-05", taux: "44" }, { date: "2026-12-05", taux: "56" }] };
    await expect(api.facturesFournisseurs.enregistrerCommande({ ...cmd, typeCommandeId: null })).rejects.toThrow("Type Commande");
    await expect(api.facturesFournisseurs.enregistrerCommande({ ...cmd, lignes: [{ ...ligne, compte: "72700000" }] })).rejects.toThrow("classes 2 ou 6");
    await expect(api.facturesFournisseurs.enregistrerCommande({ ...cmd, tranches: [{ date: "2026-11-05", taux: "44" }] })).rejects.toThrow("100 %");
    await expect(api.facturesFournisseurs.enregistrerCommande({ ...cmd, lignes: [{ ...ligne, retenueTaxeId: tx.TVA }] })).rejects.toThrow("autre que la TVA");
    const c = await api.facturesFournisseurs.enregistrerCommande(cmd);
    expect([c.numero, c.ht, c.tva, c.ttc, c.statut]).toEqual(["CMDE_F00001", 2750000, 440000, 3190000, "saisie"]);
    expect(c.tranches.map((t) => [t.taux, t.montant])).toEqual([["44", 1210000], ["56", 1540000]]);
    await expect(api.facturesFournisseurs.validerCommande(c.id)).rejects.toThrow("Droit manquant");
    await connecter("lkabeya"); expect((await api.facturesFournisseurs.validerCommande(c.id)).statut).toBe("validee");
    await connecter("plumbala");
    const fa = { cle: cle(), fournisseurId: four, commandeId: c.id, tranche: 1, reference: "FA-2026-118", libelle: "Premier acompte", dateEcheance: "2026-11-20" };
    const ap = await api.facturesFournisseurs.apercuFacture(fa);
    expect([ap.typeFacture, ap.ht, ap.tva, ap.ttc, ap.aPayer, ap.charges.length]).toEqual(["ACHA_M", 1210000, 193600, 1403600, 1161600, 1]);   // retenue de 20 % paramétrée (S36)
    const f1 = await api.facturesFournisseurs.enregistrerFacture(fa);
    expect([f1.numero, f1.statut, f1.du, f1.reste, f1.etat]).toEqual(["000001", "saisie", 1403600, 1403600, "encours"]);
    await expect(api.facturesFournisseurs.enregistrerFacture({ ...fa, cle: cle(), reference: "FA-X" })).rejects.toThrow("déjà facturée");
    const fd = { cle: cle(), fournisseurId: four, directe: true, compte: "61240000", montantHt: 500000, reference: "LOY-11", libelle: "Loyer de novembre" };
    await expect(api.facturesFournisseurs.enregistrerFacture({ ...fd, compte: "40000000" })).rejects.toThrow("classes 2 ou 6");
    const f2 = await api.facturesFournisseurs.enregistrerFacture(fd);
    expect([f2.ht, f2.tva, f2.du, f2.aPayer, f2.charges[0]!.montant]).toEqual([500000, 0, 500000, 400000, 100000]);
    await connecter("jpmukendi"); for (const f of [f1, f2]) expect((await api.facturesFournisseurs.viser("facture", f.id)).statut).toBe("visee");
    await expect(api.facturesFournisseurs.valider("facture", f1.id)).rejects.toThrow("Droit manquant");
    await connecter("bkasongo"); for (const f of [f1, f2]) expect((await api.facturesFournisseurs.valider("facture", f.id)).statut).toBe("validee");
    await connecter("plumbala");
    expect((await api.facturesFournisseurs.facturesARegler(four)).map((x) => x.id)).toEqual([f1.id, f2.id]);
    await expect(api.facturesFournisseurs.enregistrerReglement({ cle: cle(), factureId: f1.id, montant: 1403601, mode: "CHEQUE" })).rejects.toThrow("reste à régler");
    const r1 = await api.facturesFournisseurs.enregistrerReglement({ cle: cle(), factureId: f1.id, montant: 1403600, mode: "CHEQUE" });
    expect([r1.statut, r1.aPayer, r1.totalCharges]).toEqual(["saisie", 1161600, 242000]);
    expect((await api.facturesFournisseurs.apercuReglement(f2.id, 250000)).aPayer).toBe(200000);
    // Loi 22/068, art. 23 : un fournisseur ne se règle pas en espèces à 10 000 USD ou plus (E4) ; essai avec un cours du dollar abaissé
    const Ec = _etat(), coursAvant = Ec.coursListe;
    Ec.coursListe = coursAvant.map((x) => (x.devise === "USD" ? { ...x, cours: 0.3 } : x));
    await expect(api.facturesFournisseurs.enregistrerReglement({ cle: cle(), factureId: f2.id, montant: 500000, mode: "ESPECE" })).rejects.toThrow("art. 23");
    Ec.coursListe = coursAvant;
    const r2 = await api.facturesFournisseurs.enregistrerReglement({ cle: cle(), factureId: f2.id, montant: 500000, mode: "ESPECE" });
    await connecter("jpmukendi"); for (const r of [r1, r2]) await api.facturesFournisseurs.viser("reglement", r.id);
    await connecter("bkasongo");
    await expect(api.facturesFournisseurs.valider("reglement", r1.id, {})).rejects.toThrow("Banque et N° Compte Bancaire");
    await expect(api.facturesFournisseurs.valider("reglement", r1.id, { compteBancaireId: cb, cheque: "9999999" })).rejects.toThrow("aucun chéquier");
    const v1 = await api.facturesFournisseurs.valider("reglement", r1.id, { compteBancaireId: cb, cheque: "0000001" });
    expect(["cheque" in v1 && v1.cheque, v1.statut]).toEqual(["0000001", "validee"]);
    expect((await api.facturesFournisseurs.valider("reglement", r2.id)).statut).toBe("validee");
    // état de validation du règlement : la fiche d'imputation (p. 154), équilibrée, sans pièce avant la comptabilisation
    const fi = await api.facturesFournisseurs.ficheImputation(r1.id), fe = await api.facturesFournisseurs.ficheImputation(r2.id);
    expect([fi.piece, fi.debit, fi.lignes[0]?.compte, fi.lignes[0]?.debit]).toEqual(["", fi.credit, "40000000", r1.montant]);
    expect([fe.journal, fe.debit, fe.lignes.slice(0, 2).map((x) => x.compte)]).toEqual(["CA", fe.credit, ["40000000", "570"]]);
    await connecter("engalula");
    expect((await api.facturesFournisseurs.reglementsEspece()).map((x) => x.id)).toEqual([r2.id]);
    await expect(api.facturesFournisseurs.payerReglement(r2.id, { cle: cle(), coupures: {} })).rejects.toThrow("billetage");
    const pay = await api.facturesFournisseurs.payerReglement(r2.id, { cle: cle(), coupures: billets(await api.caisses.theorique(s.id, "CDF"), 400000) });
    expect([pay.statut, pay.piece.includes("CA")]).toEqual(["payee", true]);
    await comptabiliserJournee(j.id, s.id);
    expect([soldeCompte("610"), soldeCompte("612"), soldeCompte("432"), soldeCompte("400"), soldeCompte("433")]).toEqual([1210000, 500000, 193600, 0, -342000]);
    expect(_etat().facturesFournisseurs.filter((x) => x.statut === "comptabilisee" && x.piece !== "").length).toBe(2);
    expect(await soldeCdfGrandLivre()).toBe(0);
    const q = (k: Record<string, unknown>) => api.facturesFournisseurs.rapport({ du: "2026-11-01", au: "2026-11-30", ...k });
    expect((await q({})).lignes.map((x) => [x.reference, x.etat])).toEqual([["FA-2026-118", "soldee"], ["LOY-11", "soldee"]]);
    expect((await q({ etat: "encours" })).lignes).toEqual([]);
    const g = await q({ resultat: "groupe" });
    expect([g.groupe, g.groupes[0]!.nombre, g.groupes[0]!.ttc, g.groupes[0]!.reste]).toEqual([true, 2, 1903600, 0]);
    const dt = await api.facturesFournisseurs.declarationTaxes({ exercice: 2026, mois: 11, taxeId: tx.TVA });
    expect([dt.total, dt.totalBase, dt.lignes[0]!.reference]).toEqual([193600, 1210000, "FA-2026-118"]);
    await expect(api.facturesFournisseurs.declarationTaxes({ exercice: 2026, mois: 11 })).rejects.toThrow("Taxe");
    // Plan d'allègement 7.10 : échéance le 15 du mois qui suit (O.-L. 10/001, art. 60 ; loi 004/2003, art. 22 bis) ; la quittance se note une fois
    expect([dt.echeance, dt.statut, dt.reference]).toEqual(["2026-12-15", "a_reverser", ""]);
    const bt = { exercice: 2026, mois: 11, taxeId: tx.TVA! };
    await expect(api.facturesFournisseurs.reverserTaxe({ ...bt, date: "2026-11-05", reference: " " })).rejects.toThrow("référence");
    await expect(api.facturesFournisseurs.reverserTaxe({ ...bt, date: "2026-11-06", reference: "Q-1" })).rejects.toThrow("journée ouverte");
    const rt = await api.facturesFournisseurs.reverserTaxe({ ...bt, date: "2026-11-05", reference: "DGI-TVA-2026-11" });
    expect([rt.statut, rt.reverseLe, rt.reference]).toEqual(["reverse", "2026-11-05", "DGI-TVA-2026-11"]);
    await expect(api.facturesFournisseurs.reverserTaxe({ ...bt, date: "2026-11-05", reference: "X" })).rejects.toThrow("déjà noté");
    const ja = await api.etatsCompta.journaux({ exercice: 2026, mois: 11, achats: true });
    expect([["400", "610", "612", "432", "433"].every((n) => ja.lignes.some((x) => x.compte.startsWith(n))), ja.totalDebit === ja.totalCredit]).toEqual([true, true]);
  });

  it("retenue posée sur une ligne de commande (S107) : retenue au règlement, au prorata, et déclarée (S108) ; loi 23/053, art. 142 à 144", async () => {
    sansDonneesDemo();
    const { j, s } = await journeeOuverte();
    await connecter("jpmukendi");
    const agent = (await adm.droits.lire()).profils.find((p) => p.nom === "AGENT DE CRÉDIT")!.id;
    await adm.droits.enregistrer(agent, { droits: [...new Set([...(await adm.droits.lire(agent)).octroyes, "S114"])] });
    await api.facture.enregistrerType({ code: "PREST", libelle: "Prestation" });
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    await api.banques.enregistrerCompte({ banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "", compte: "56010003", numeroBancaire: "R-CDF-1", devise: "CDF" });
    await connecter("plumbala");
    await api.refTaxes.enregistrer("taxes", { code: "PNR", designation: "Prélèvement prestataires non-résidents", taux: "14", compte: "43300000" });
    await api.refTiers.enregistrer("tiers", { typeTiers: "FOURNISSEUR", intitule: "Cabinet Delta", compte: "40000000" });
    const ctx = await api.facturesFournisseurs.contexte(), four = ctx.fournisseurs[0]!.id, pnr = ctx.taxes[0]!.id, cb = ctx.comptesBancaires[0]!.id;
    const c = await api.facturesFournisseurs.enregistrerCommande({ cle: cle(), typeCommandeId: ctx.typesCommande[0]!.id, fournisseurId: four,
      lignes: [{ compte: "61000000", designation: "Audit informatique", quantite: "1", prixUnitaire: 1000000, retenueTaxeId: pnr }] });
    expect([c.ht, c.tva, c.lignes[0]!.retenue, c.tranches.length]).toEqual([1000000, 0, 140000, 1]);
    await connecter("lkabeya"); await api.facturesFournisseurs.validerCommande(c.id);
    await connecter("plumbala");
    const f = await api.facturesFournisseurs.enregistrerFacture({ cle: cle(), fournisseurId: four, commandeId: c.id, tranche: 1, reference: "AUD-1", libelle: "Audit" });
    expect([f.du, f.aPayer, f.charges[0]!.taxeId]).toEqual([1000000, 860000, pnr]);
    await connecter("jpmukendi"); await api.facturesFournisseurs.viser("facture", f.id);
    await connecter("bkasongo"); await api.facturesFournisseurs.valider("facture", f.id);
    await connecter("plumbala");
    const r1 = await api.facturesFournisseurs.enregistrerReglement({ cle: cle(), factureId: f.id, montant: 300000, mode: "VIREMENT" });
    const r2 = await api.facturesFournisseurs.enregistrerReglement({ cle: cle(), factureId: f.id, montant: 700000, mode: "VIREMENT" });
    expect([r1.totalCharges, r1.aPayer, r2.totalCharges, r2.aPayer]).toEqual([42000, 258000, 98000, 602000]);
    await connecter("jpmukendi"); for (const r of [r1, r2]) await api.facturesFournisseurs.viser("reglement", r.id);
    await connecter("bkasongo"); for (const r of [r1, r2]) expect((await api.facturesFournisseurs.valider("reglement", r.id, { compteBancaireId: cb })).statut).toBe("validee");
    await comptabiliserJournee(j.id, s.id);
    expect([soldeCompte("400"), soldeCompte("433"), soldeCompte("610")]).toEqual([0, -140000, 1000000]);
    const dt = await api.facturesFournisseurs.declarationTaxes({ exercice: 2026, mois: 11, taxeId: pnr });
    expect([dt.total, dt.totalBase, dt.lignes.length]).toEqual([140000, 1000000, 2]);
    expect(await soldeCdfGrandLivre()).toBe(0);
  });
  it("rapprochement bancaire (S110, p. 129 et 153) et historique (S112) ; lettrage (S119) ; trésorerie et revenus (S118)", async () => {
    const { j, s } = await journeeOuverte();
    await connecter("jpmukendi");
    const profils = Object.fromEntries((await adm.droits.lire()).profils.map((p) => [p.nom, p.id]));
    for (const [nom, d] of [["CHEF D'AGENCE", "S57"], ["AGENT DE CRÉDIT", "S57"], ["AGENT DE CRÉDIT", "S114"]] as const) await adm.droits.enregistrer(profils[nom]!, { droits: [...new Set([...(await adm.droits.lire(profils[nom]!)).octroyes, d])] });
    const l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    await api.banques.enregistrerCompte({ banqueId: l.banques[0]!.id, journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "", compte: "56010003", numeroBancaire: "R-CDF-1", devise: "CDF" });
    await connecter("plumbala");
    const cb = (await api.controlesCompta.rapproContexte()).comptes[0]!.id;
    const banque = async (type: "encaissement" | "decaissement", compte: string, montant: number, libelle: string) => {
      await connecter("plumbala"); const o = await api.banqueOperations.enregistrer({ cle: cle(), type, date: "2026-11-05", compteBancaireId: cb, compte, libelle, montant });
      await connecter("jpmukendi"); await api.banqueOperations.suivre(o.id, "visa"); await connecter("bkasongo"); await api.banqueOperations.suivre(o.id, "validation"); };
    await banque("encaissement", "72700000", 500000, "Commission reçue"); await banque("decaissement", "61000000", 120000, "Frais de tenue");
    await connecter("plumbala");
    const od = (await api.operationsCompta.lire()).journaux.find((x) => x.code === "OD")!.id, base = { journalId: od, periode: "11/2026", jour: 5, libelle: "Facture à recevoir" };
    const ecriture = async (lignes: [string, "debit" | "credit", number][]) => { await connecter("plumbala"); let e = null;
      for (const [compte, sens, m] of lignes) e = await api.operationsCompta.ecritureAjouter({ ...base, compte, [sens]: m });
      await viserValider(e!.id!); };
    await ecriture([["61100000", "debit", 300000], ["46100000", "credit", 300000]]); await ecriture([["46100000", "debit", 300000], ["72890000", "credit", 300000]]);
    expect((await api.controlesCompta.lettrageLignes({ compte: "46100000", du: "2026-11-01" })).lignes).toEqual([]);   // rien de définitif avant la comptabilisation
    const tr = await api.controlesCompta.tresorerie({ date: "2026-11-05" });
    expect([tr.caisses.length > 0, tr.totalCaisses.CDF === tr.caisses.filter((x) => x.devise === "CDF").reduce((t, x) => t + x.solde, 0)]).toEqual([true, true]);
    await expect(api.controlesCompta.tresorerie({})).rejects.toThrow("Date");
    await comptabiliserJournee(j.id, s.id);
    const q = { compteBancaireId: cb, du: "2026-11-01", au: "2026-11-30" };
    const jb = await api.controlesCompta.journalBanque(q);
    expect([jb.soldeDebut, jb.soldeComptable, jb.lignes.map((x) => [x.libelle, x.debit, x.credit])]).toEqual([0, 380000, [["Commission reçue", 500000, 0], ["Frais de tenue", 0, 120000]]]);
    await expect(api.controlesCompta.etatRapprochement({ ...q, lignes: [] })).rejects.toThrow("Solde Fin");
    const enc = jb.lignes[0]!.id, e = await api.controlesCompta.etatRapprochement({ ...q, soldeFin: 500000, lignes: [enc] });
    expect([e.suspensDebit, e.suspensCredit, e.soldeTheorique, e.ecart]).toEqual([0, 120000, 500000, 0]);
    expect((await api.controlesCompta.etatRapprochement({ ...q, soldeFin: 480000, lignes: [enc] })).ecart).toBe(-20000);
    await expect(api.controlesCompta.etatRapprochement({ ...q, soldeFin: 1, lignes: ["999:1"] })).rejects.toThrow("plus dans le journal");
    expect((await api.controlesCompta.enregistrerRapprochement({ ...q, soldeFin: 500000, lignes: [enc] })).id).toBeGreaterThan(0);
    await expect(api.controlesCompta.enregistrerRapprochement({ ...q, soldeFin: 500000, lignes: [] })).rejects.toThrow("couvre déjà");
    const j2 = await api.controlesCompta.journalBanque({ ...q, du: "2026-12-01", au: "2026-12-31" });
    expect([j2.soldeDebut, j2.lignes.map((x) => x.libelle)]).toEqual([500000, ["Frais de tenue"]]);
    const h = await api.controlesCompta.historique({ du: "2000-01-01", au: "2099-12-31" });
    expect(h.map((x) => [x.soldeReleve, x.soldeComptable, x.ecart, x.lignes])).toEqual([[500000, 380000, 0, 1]]);
    expect(await api.controlesCompta.historique({ du: "2000-01-01", au: "2099-12-31", periodeDu: "2027-01-01" })).toEqual([]);
    expect((await api.controlesCompta.comptesLettrables()).map((x) => x.compte)).toContain("46100000");   // plan d'allègement 7.13
    expect((await api.controlesCompta.comptesLettrables()).map((x) => x.compte)).not.toContain("61100000");
    const lt = await api.controlesCompta.lettrageLignes({ compte: "46100000", du: "2026-11-01" });
    expect([lt.intitule, lt.lignes.map((x) => [x.debit, x.credit, x.lettre])]).toEqual(["Créditeurs divers", [[0, 300000, ""], [300000, 0, ""]]]);
    const ids = lt.lignes.map((x) => x.id);
    await expect(api.controlesCompta.lettrer({ compte: "46100000", lignes: ids.slice(0, 1) })).rejects.toThrow("au moins deux");
    expect(await api.controlesCompta.lettrer({ compte: "46100000", lignes: ids })).toEqual({ code: "A", montant: 300000 });
    await expect(api.controlesCompta.lettrer({ compte: "46100000", lignes: ids })).rejects.toThrow("déjà lettrée");
    expect((await api.controlesCompta.lettrageLignes({ compte: "46100000", du: "2026-11-01", etat: "lettrees" })).lignes.map((x) => x.lettre)).toEqual(["A", "A"]);
    const l611 = (await api.controlesCompta.lettrageLignes({ compte: "61100000", du: "2026-11-01" })).lignes;
    await expect(api.controlesCompta.lettrer({ compte: "61100000", lignes: [l611[0]!.id, l611[0]!.id] })).rejects.toThrow("total débit doit égaler");
    // Plan d'allègement 7.11 : l'état des revenus devient l'option « Détail par jour » du compte de résultat (S122), sur les écritures définitives
    const rj = (await api.etatsFinanciers.resultat({ du: "2026-11-01", au: "2026-11-30", parJour: true })).jours!;
    const tot = (k: "charges" | "produits" | "resultat") => rj.reduce((t, x) => t + x[k], 0);
    expect([tot("charges"), tot("produits"), tot("resultat"), rj[0]!.date]).toEqual([420000, 800000, 380000, "2026-11-05"]);
    expect((await api.etatsFinanciers.resultat({ du: "2026-11-01", au: "2026-11-30" })).jours).toBeUndefined();
    expect("revenus" in api.controlesCompta).toBe(false);
  });

  it("annulation d'un règlement de crédit fait par prélèvement (S142, p. 158) : écriture inverse liée, échéances d'avant retrouvées, rapport des annulations (S118)", async () => {
    const cid = await creditDebloque();
    await connecter("plumbala");
    const tid = _etat().credits.find((x) => x.id === cid)!.tiersId, ech0 = JSON.stringify(_etat().credits.find((x) => x.id === cid)!.echeancier.map((e) => [e.rang, e.capital, e.interet]));
    const k = (await api.remboursementsCredit.comptesClient(tid)).find((x) => x.devise === "CDF" && x.disponible >= 1000000)!;
    await parLaFile(await api.remboursementsCredit.rembourserEpargne(cid, { mandataire: "Moi-même", compteId: k.id, montant: 1000000, ordreClient: "Ordre écrit" }));
    expect(JSON.stringify(_etat().credits.find((x) => x.id === cid)!.echeancier.map((e) => [e.rang, e.capital, e.interet])) === ech0).toBe(false);
    const l = await api.controlesCompta.reglementsAnnulables();
    expect(l.map((x) => [x.montant, x.compteClient])).toEqual([[1000000, k.numero]]);
    const ann = async () => { await connecter("jpmukendi"); return (await api.centraleRisques.evenements("2026-11-01", "2026-11-05")).filter((x) => x.type === "annulation_remboursement").map((x) => [x.typeLibelle, x.date, x.montant]); };
    await connecter("jpmukendi");
    const rb = (await api.centraleRisques.evenements("2026-11-01", "2026-11-05")).find((x) => x.type === "remboursement")!;
    await api.centraleRisques.declarer({ evenements: [{ type: "remboursement", objetId: rb.objetId }], date: "2026-11-05", reference: "CR-RB-1" });
    await connecter("plumbala");
    await expect(api.controlesCompta.annulerReglement(l[0]!.id)).rejects.toThrow("Quatre yeux");
    await connecter("engalula"); await expect(api.controlesCompta.annulerReglement(l[0]!.id)).rejects.toThrow("Droit manquant");
    await connecter("jpmukendi");
    expect((await api.controlesCompta.annulerReglement(l[0]!.id)).pieceAnnulation.includes("OD")).toBe(true);
    expect([_etat().remboursementsCredit.filter((x) => x.creditId === cid).length, _etat().remboursementsAnnules.length]).toEqual([0, 1]);
    expect(JSON.stringify(_etat().credits.find((x) => x.id === cid)!.echeancier.map((e) => [e.rang, e.capital, e.interet]))).toBe(ech0);
    expect(_etat().ecritures.at(-1)!.contrePasseId).toBeGreaterThan(0);
    expect(await api.controlesCompta.reglementsAnnulables()).toEqual([]);
    await connecter("plumbala");
    expect((await api.remboursementsCredit.comptesClient(tid)).find((x) => x.id === k.id)!.solde).toBe(k.solde);
    const an = await api.controlesCompta.annulations({ du: "2026-11-01", au: "2026-11-30" });
    expect(an.map((x) => [x.type, x.montant, x.ancienne !== x.nouvelle, x.nom !== ""])).toEqual([["Remboursement de crédit", 1000000, true, true]]);
    expect(await api.controlesCompta.annulations({ du: "2026-11-01", au: "2026-11-30", type: "depot" })).toEqual([]);
    expect(await soldeCdfGrandLivre()).toBe(0);
    // Remboursement déjà déclaré puis annulé : déclaration de modification (Instr. BCC 05, annexe I, art. 7, al. 1 ; registre T278), comme le serveur
    expect(await ann()).toEqual([["Remboursement annulé", "2026-11-05", 1000000]]);
    await api.centraleRisques.declarer({ evenements: [{ type: "annulation_remboursement", objetId: rb.objetId }], date: "2026-11-05", reference: "CR-RB-2" });
    // Remboursement annulé avant toute déclaration : rien à déclarer
    await connecter("plumbala");
    await parLaFile(await api.remboursementsCredit.rembourserEpargne(cid, { mandataire: "Moi-même", compteId: k.id, montant: 1000000, ordreClient: "Ordre écrit" }));
    const r2 = (await api.controlesCompta.reglementsAnnulables())[0]!.id;
    await connecter("jpmukendi");
    await api.controlesCompta.annulerReglement(r2);
    expect(await ann()).toHaveLength(1);
    await expect(api.centraleRisques.declarer({ evenements: [{ type: "annulation_remboursement", objetId: r2 }], date: "2026-11-05", reference: "CR-RB-3" })).rejects.toThrow("Événement inconnu");
  });
  it("intérêts courus sur crédits sains (B8 ; PCCI § 4.1.3, § 6.4, classe 3) : passés aux créances rattachées, repris quand le crédit est en retard", async () => {
    const cid = await creditDebloque();
    const c = _etat().credits.find((x) => x.id === cid)!, j = (await api.journees.courante())!.date;
    const recule = (jours: number) => { const d = new Date(`${j}T00:00:00Z`); d.setUTCDate(d.getUTCDate() - jours); return d.toISOString().slice(0, 10); };
    const decale = (jours: number) => { for (const e of c.echeancier) { const d = new Date(`${e.date}T00:00:00Z`); d.setUTCDate(d.getUTCDate() - jours); e.date = d.toISOString().slice(0, 10); } };
    c.debloqueLe = recule(20); decale(20);                                   // débloqué 20 jours avant la journée
    await connecter("plumbala");
    const a = await api.finPeriode.apercuInteretsCredits({ date: j }), x = a.lignes.find((l) => l.id === cid)!;
    expect(x.couru).toBeGreaterThan(0); expect(x.aPasser).toBe(x.couru);
    const r = await api.finPeriode.passerInteretsCredits({ date: j });
    expect(r.lignes.find((l) => l.id === cid)!.aPasser).toBe(0);
    decale(60);                                                              // le crédit passe en retard : reprise entière
    const y = (await api.finPeriode.apercuInteretsCredits({ date: j })).lignes.find((l) => l.id === cid)!;
    expect([y.couru, y.aPasser]).toEqual([0, -x.couru]);
  });
  it("intérêts courus : rien sur un crédit prorogé, contentieux ou sain assimilé, même à jour (V033-5 ; Instr. BCC 003, art. 6, al. 2, et art. 11, al. 2), comme le serveur", async () => {
    const cid = await creditDebloque();
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!, j = (await api.journees.courante())!.date;
    const decale = (cr: typeof c, jours: number) => { for (const e of cr.echeancier) { const d = new Date(`${e.date}T00:00:00Z`); d.setUTCDate(d.getUTCDate() - jours); e.date = d.toISOString().slice(0, 10); } };
    const d0 = new Date(`${j}T00:00:00Z`); d0.setUTCDate(d0.getUTCDate() - 20); c.debloqueLe = d0.toISOString().slice(0, 10); decale(c, 20);
    await connecter("plumbala");
    const apercu = async () => (await api.finPeriode.apercuInteretsCredits({ date: j })).lignes.find((l) => l.id === cid);
    const couru = (await apercu())!.couru;
    expect(couru).toBeGreaterThan(0);
    await api.finPeriode.passerInteretsCredits({ date: j });
    E.prorogations.push({ id: 1, creditId: cid, date: "2026-11-01", demandeLe: "2026-10-31", mois: 2, motif: "Essai", par: 4, echeancierInitial: [{ rang: 1, date: "2026-09-01", capital: 1000000, interet: 25000 }] });
    const y = (await apercu())!;
    expect([y.couru, y.aPasser]).toEqual([0, -couru]);   // prorogé, à jour de son nouvel échéancier : reprise
    await api.finPeriode.passerInteretsCredits({ date: j });
    expect(c.interetsCourus).toBe(0);
    E.prorogations.length = 0;
    expect((await apercu())!.couru).toBe(couru);   // sain : l'intérêt couru revient
    E.contentieux.push({ id: 1, creditId: cid, type: "judiciaire", ouvertLe: "2026-11-01", reference: "RC 1", observation: "", closLe: "", issue: "", ouvertPar: 4 });
    expect(await apercu()).toBeUndefined();   // contentieux à jour : rien
    E.contentieux.length = 0;
    E.credits.push({ ...structuredClone(c), id: 999, numero: "ESSAI-999", interetsCourus: 0 });
    decale(E.credits.find((x) => x.id === 999)!, 60);   // autre crédit du client en retard
    expect(await apercu()).toBeUndefined();   // sain assimilé impayé : rien
  });
  it("rentrée sur une créance passée en perte (B18 ; PCCI, compte 791 ; hors bilan 0612 et 096)", async () => {
    const cid = await creditDebloque();
    await connecter("bkasongo");
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!;
    c.statut = "passe_en_perte"; c.radieLe = "2026-11-05";
    const ligne = (compte: string, sens: "D" | "C") => ({ compte, contrat: `credit:${cid}`, sens, devise: "CDF" as const, montant: 2000000, montantCdf: 2000000 });
    E.ecritures.push({ ...E.ecritures[0]!, id: 9002, numero: "ESSAI-2", libelle: "Passage en perte d'essai", piece: "ESSAI-2", lignes: [ligne("0612", "D"), ligne("096", "C")] });
    const k = (await api.tiers.comptes(c.tiersId)).find((x) => x.devise === "CDF" && x.disponible >= 500000)!;
    expect((await api.creancesRadiees.lister()).map((x) => [x.id, x.reste])).toEqual([[cid, 2000000]]);
    await expect(api.creancesRadiees.rentree(cid, { compteId: k.id, montant: 500000 })).rejects.toThrow("Ordre du client");
    await expect(api.creancesRadiees.rentree(cid, { compteId: k.id, montant: 2000001, ordreClient: "Ordre écrit" })).rejects.toThrow("au plus ce qui reste");
    const r = await api.creancesRadiees.rentree(cid, { compteId: k.id, montant: 500000, ordreClient: "Ordre écrit" });
    expect(r[0]!.reste).toBe(1500000);
  });
  it("plafond des personnes apparentées dépassé : noté, refusé ou couvert par la BCC (V038-3 ; Instr. BCC 008, art. 43 et 49)", async () => {
    const did = await demandeVerifiee();
    await connecter("jpmukendi");
    _etat().tiers.find((t) => t.id === 1)!.apparente = "administrateur";
    arreterFondsPropres("2026-10-31", 400000000);   // 20 % = 800 000 CDF, sous le crédit de 1 000 000 CDF
    await expect(api.dossiers.approuver(did, { montantApprouve: 100000000, ...DECISION, accordConseilRef: "CA/2026/9", accordBccRef: "BCC/2026/77" })).rejects.toThrow("art. 25");
    const note = (_etat().incidents ?? []).filter((x) => x.description.startsWith("Plafond des personnes apparentées dépassé, client 0412-000318 : 20 % des fonds propres prudentiels (Instr. BCC 002, art. 25)"));
    expect(note.map((x) => [x.description.endsWith(". Référence BCC : BCC/2026/77"), x.devise, x.montant! >= 100000000, x.origine])).toEqual([[true, "CDF", true, "automatique"]]);
    _etat().tiers.find((t) => t.id === 1)!.apparente = null;
    arreterFondsPropres("2026-10-31", 100000000000);
    expect((await api.dossiers.approuver(did, { montantApprouve: 100000000, ...DECISION })).statut).toBe("mise_en_place");
    expect((_etat().incidents ?? []).filter((x) => x.description.startsWith("Plafond des personnes apparentées"))).toHaveLength(1);
  });

  it("normes prudentielles surveillées à la fermeture de la journée (V038-3 ; Instr. BCC 008, art. 49) : une alerte par norme non respectée, sans doublon", async () => {
    const { j, s } = await journeeOuverte();
    const E = _etat();
    E.institution.profil = "societe_microfinance";   // capital libéré loin des 700 000 USD (Instr. BCC 0010, art. 4)
    for (const d of ["CDF", "USD"] as const) await api.caisses.saisirBilletage(s.id, d, await api.caisses.theorique(s.id, d));
    await connecter("jpmukendi");
    for (const b of await api.caisses.aValider()) await api.caisses.validerBilletage(b.id);
    expect((await api.journees.fermer(j.id)).statut).toBe("fermee");
    await connecter("plumbala");
    const ko = (await api.normes.etat({ date: "2026-11-05" })).normes.filter((n) => n.applicable && n.respect === false).map((n) => `Norme prudentielle non respectée : ${n.libelle} (${n.reference})`);
    const ouverts = () => (E.incidents ?? []).filter((x) => x.description.startsWith("Norme prudentielle non respectée : ") && !x.regulariseLe).map((x) => x.description);
    expect(ko).toContain("Norme prudentielle non respectée : Capital social libéré / capital minimum (Instr. BCC 0010, art. 2 et 4 ; Instr. BCC 002, art. 3)");
    expect(ouverts().sort()).toEqual([...ko].sort());
    await connecter("jpmukendi");
    const j2 = await api.journees.ouvrir("2026-11-06");
    expect((await api.journees.fermer(j2.id)).statut).toBe("fermee");
    expect(ouverts().sort()).toEqual([...ko].sort());   // encore ouvertes : pas de doublon
    const j3 = await api.journees.ouvrir("2026-11-09");
    E.coursListe = [];                                   // calcul impossible : la journée se ferme quand même
    expect((await api.journees.fermer(j3.id)).statut).toBe("fermee");
  });

  it("audit interne (Instr. BCC 008, art. 56 ; registre T372) : l'auditeur lit les dossiers et données sans pouvoir les modifier", async () => {
    await journeeOuverte(); await connecter("jpmukendi");
    const x = (await api.incidents.declarer({ type: "incident_operationnel", description: "Écart de caisse du 05/11" })).incidents[0]!;
    const aud = _etat().profils.find((p) => p.code === "auditeur")!;
    _etat().utilisateurs.find((v) => v.login === "bkasongo")!.profilId = aud.id;
    await connecter("bkasongo");
    expect((await api.incidents.lister()).incidents.some((y) => y.id === x.id)).toBe(true);
    await expect(api.incidents.traiter(x.id, { traitement: "Revu" })).rejects.toThrow("Lecture seule : l'audit interne accède aux dossiers et données sans les modifier (Instr. BCC 008, art. 56).");
    await expect(api.incidents.declarer({ type: "incident_operationnel", description: "Contrôle" })).rejects.toThrow("Lecture seule");
    // toutes les lectures reliées à un droit, hors gestion des accès (Instr. BCC 008, art. 16 et 56) : garanties, comptes inactifs, liste rouge, emprunts, lettrage
    await expect(api.garanties.credits(1)).resolves.toBeDefined();
    await expect(api.inactifs.comptes()).resolves.toBeDefined();
    await expect(api.listeRouge.lister()).resolves.toBeDefined();
    await expect(api.emprunts.enCours()).resolves.toBeDefined();
    await expect(api.controlesCompta.comptesLettrables()).resolves.toBeDefined();
    await expect(api.droits.lire(aud.id)).rejects.toThrow("Droit manquant");
    await expect(api.connexions.lire()).rejects.toThrow("Droit manquant");
    await connecter("gmbuyi");
    const l = await api.droits.lire(aud.id);
    expect(["S86", "SC06", "SN01", "SC01", "S94", "SE01", "S97", "S61", "S119"].every((c) => l.octroyes.includes(c))).toBe(true);
    expect(["S03", "S04", "S05", "S06", "S07"].some((c) => l.octroyes.includes(c))).toBe(false);
    await api.droits.enregistrer(aud.id, { droits: l.octroyes });
    await expect(api.droits.enregistrer(aud.id, { droits: [...l.octroyes, "S31"] })).rejects.toThrow("Un profil de contrôle");   // opérations diverses : aucune lecture
  });

  it("incidents et dépassements (B17 ; Instr. BCC 008, art. 43 et 49) : déclaration, traitement tracé, régularisation", async () => {
    await journeeOuverte(); await connecter("jpmukendi");
    await expect(api.incidents.declarer({ type: "incident_operationnel", description: " " })).rejects.toThrow("Description");
    const l = await api.incidents.declarer({ type: "deficit_tresorerie", description: "Encaisse insuffisante le 05/11", montant: 1000000 });
    const x = l.incidents[0]!;
    expect([x.typeLibelle, x.origine, x.regulariseLe]).toEqual(["Déficit de trésorerie", "manuelle", ""]);
    await expect(api.incidents.traiter(x.id, { traitement: "" })).rejects.toThrow("Traitement");
    const r = await api.incidents.traiter(x.id, { traitement: "Approvisionnement par la banque", regularise: true });
    expect(r.incidents.find((y) => y.id === x.id)!.regulariseLe).not.toBe("");
    await expect(api.incidents.traiter(x.id, { traitement: "x" })).rejects.toThrow("déjà régularisé");
    // Incident de paiement (loi 18/019, art. 79, 1° ; Instr. BCC 52, art. 11 et 18) : client, compte, instrument, motif ; donneur d'ordre informé sous deux jours ouvrables
    const usd = _etat().comptes.find((c) => c.numero === "0412-000318-01")!;
    let ip: Parameters<typeof api.incidents.declarer>[0] = { type: "incident_paiement", description: "Ordre de virement signé par une personne sans pouvoir" };
    await expect(api.incidents.declarer(ip)).rejects.toThrow("À remplir : Compte, Instrument, Référence de l'instrument, Motif, Constaté le.");
    ip = { ...ip, compteId: usd.id, instrument: "ordre_virement", instrumentReference: "OV-2026-014", motif: "utilisation_frauduleuse" };
    await expect(api.incidents.declarer({ ...ip, motif: "provision", constateLe: "2026-11-05" })).rejects.toThrow("À remplir : Motif.");
    await expect(api.incidents.declarer({ ...ip, constateLe: "2026-11-06" })).rejects.toThrow("La date de constatation ne peut pas dépasser la journée ouverte.");
    _etat().feries.push({ date: "2026-11-06", description: "Essai", exercice: 2026 });
    await api.incidents.declarer({ ...ip, constateLe: "2026-11-02", instrumentReference: "OV-2026-011" });
    const li = (await api.incidents.declarer({ ...ip, constateLe: "2026-11-04" })).incidents;
    const ancien = li.find((y) => y.instrumentReference === "OV-2026-011")!, p = li.find((y) => y.instrumentReference === "OV-2026-014")!;
    expect([p.typeLibelle, p.membre, p.compte, p.instrument, p.motif, p.constateLe, p.echeance, p.enRetard]).toEqual(["Incident de paiement", "0412-000318", "0412-000318-01",
      "Ordre de virement", "Utilisation frauduleuse ou abusive d'un instrument de paiement", "2026-11-04", "2026-11-09", false]);
    expect([ancien.echeance, ancien.enRetard]).toEqual(["2026-11-04", true]);
    // Le montant d'un incident de paiement est dans la devise du compte (Instr. BCC 52, art. 14 : le code de devise), ici des dollars ; un montant négatif est refusé
    await expect(api.incidents.declarer({ ...ip, constateLe: "2026-11-04", instrumentReference: "OV-2026-015", montant: -1 })).rejects.toThrow("Montant : un montant positif.");
    const u = (await api.incidents.declarer({ ...ip, constateLe: "2026-11-04", instrumentReference: "OV-2026-015", montant: 125050 })).incidents.find((y) => y.instrumentReference === "OV-2026-015")!;
    expect([u.montant, u.devise, usd.devise]).toEqual([125050, "USD", "USD"]);
    await expect(api.incidents.traiter(p.id, { traitement: "Lettre au client", donneurInformeLe: "2026-11-05" })).rejects.toThrow("À remplir : Donneur d'ordre informé le, Moyen.");
    await expect(api.incidents.traiter(p.id, { traitement: "x", donneurInformeLe: "2026-11-03", donneurInformeMoyen: "Lettre" })).rejects.toThrow("précède la constatation");
    await api.incidents.traiter(p.id, { traitement: "Lettre remise au client", donneurInformeLe: "2026-11-05", donneurInformeMoyen: "Lettre recommandée" });
    const y = (await api.incidents.traiter(p.id, { traitement: "Ordre annulé", regularise: true })).incidents.find((z) => z.id === p.id)!;
    expect([y.donneurInformeLe, y.donneurInformeMoyen, y.regulariseLe, y.enRetard]).toEqual(["2026-11-05", "Lettre recommandée", "2026-11-05", false]);
  });
  it("comptes courants débiteurs (B4 ; Instr. BCC 003, art. 7, al. 2 ; PCCI 33 et 39) : virement au 39, provision, recouvrement", async () => {
    await journeeOuverte(); await connecter("bkasongo");
    const E = _etat(), modele = E.comptes.find((c) => c.numero === "0412-000319-02")!, p = E.produits.find((x) => x.libelle === modele.intitule && x.devise === modele.devise)!;
    p.categorie = "Courant";
    const k = { ...modele, id: 9001, numero: "0412-000319-09" };   // un compte courant neuf, débiteur depuis plus de 30 jours
    E.comptes.push(k); E.journees.unshift({ id: 9001, date: "2026-09-01", statut: "fermee" });
    const ligne = (compte: string, contrat: string | undefined, sens: "D" | "C", montant: number) => ({ compte, contrat, sens, devise: "CDF" as const, montant, montantCdf: montant });
    E.ecritures.push({ ...E.ecritures[0]!, id: 9001, numero: "ESSAI-1", journeeId: 9001, libelle: "Découvert d'essai", piece: "ESSAI-1",
      lignes: [ligne(k.pcci, `depot:${k.id}`, "D", 3000000), ligne("570", undefined, "C", 3000000)] });
    let r = await api.decouverts.lire();
    expect(r.candidats.map((x) => [x.numero, x.solde])).toEqual([["0412-000319-09", 3000000]]);
    r = await api.decouverts.classer();
    const x = r.creances[0]!;
    expect([r.candidats.length, x.restant, x.provision]).toEqual([0, 3000000, Math.floor(3000000 * x.taux / 100)]);
    await expect(api.decouverts.recouvrer(x.id, { montant: 1000000 })).rejects.toThrow("solde du compte");
    await expect(api.decouverts.recouvrer(x.id, { montant: 4000000 })).rejects.toThrow("au plus ce qui reste dû");
  });
  it("contrôle de provisionnement avec les comptes courants douteux, classés ou non (V033-7 ; Instr. BCC 003, art. 7, al. 2, art. 12 et 14), comme le serveur", async () => {
    const cid = await creditDebloque();
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!;
    E.balancesAgees.push({ id: 9001, date: "2026-12-31", lanceLe: "2026-12-31T10:00:00Z", lancePar: 4, lignes: [{ creditId: cid, tiersId: c.tiersId, produitId: c.produitId, agentId: null,
      devise: "CDF", montant: c.montant, capitalRestant: 40000000, capitalImpaye: 0, interetImpaye: 0, joursRetard: 45, degre: 3, classe: "douteux", assimile: false }] });
    const modele = E.comptes.find((k) => k.numero === "0412-000319-02")!;
    E.produits.find((x) => x.libelle === modele.intitule && x.devise === modele.devise)!.categorie = "Courant";
    const k = { ...modele, id: 9001, numero: "0412-000319-09" };   // débiteur depuis le 15/07 : tranche de 91 à 180 jours au 05/11 comme au 31/12
    E.comptes.push(k); E.journees.unshift({ id: 9001, date: "2026-07-15", statut: "fermee" });
    const ligne = (compte: string, contrat: string | undefined, sens: "D" | "C", montant: number) => ({ compte, contrat, sens, devise: "CDF" as const, montant, montantCdf: montant });
    E.ecritures.push({ ...E.ecritures[0]!, id: 9001, numero: "ESSAI-1", journeeId: 9001, libelle: "Découvert d'essai", piece: "ESSAI-1",
      lignes: [ligne(k.pcci, `depot:${k.id}`, "D", 3000000), ligne("570", undefined, "C", 3000000)] });
    const f = (v: number) => `Insuffisance : ${(v / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).replace(/,/g, " ")} CDF`;
    const detail = async () => { await connecter("plumbala"); return (await api.finPeriode.apercuCloture({ exercice: 2026, mois: 12 })).mois!.controles.find((x) => x.libelle.startsWith("Provisions au niveau requis"))!.detail; };
    await connecter("bkasongo");
    const credit = Math.floor(40000000 * Number((await api.credit.lire("degres")).lignes[2]!.taux) / 100);   // le crédit n'est pas provisionné
    const cand = (await api.decouverts.lire()).candidats[0]!;
    expect(await detail()).toContain(f(credit + Math.floor(3000000 * cand.taux / 100)));   // compte débiteur pas encore classé
    await connecter("bkasongo");
    const x = (await api.decouverts.classer()).creances[0]!;   // viré au 39 et provisionné au 380
    expect([x.provision, x.taux]).toEqual([Math.floor(3000000 * cand.taux / 100), cand.taux]);
    expect(await detail()).toContain(f(credit));   // seul le manque du crédit reste
  });
  it("indicateurs de performance (V034 ; Instr. BCC 004, annexe ; PCCI § 4.3.8) : intérêts perçus, sans les écritures de clôture, actif sans compensation entre contrats ; écritures définitives seulement (Conformité C3, V027-1 ; Instr. BCC 55, art. 8), comme le serveur", async () => {
    const cid = await creditDebloque();
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!, jo = (await api.journees.courante())!, j = jo.date;
    const d0 = new Date(`${j}T00:00:00Z`); d0.setUTCDate(d0.getUTCDate() - 20); c.debloqueLe = d0.toISOString().slice(0, 10);   // crédit sain, débloqué 20 jours avant
    for (const e of c.echeancier) { const d = new Date(`${e.date}T00:00:00Z`); d.setUTCDate(d.getUTCDate() - 20); e.date = d.toISOString().slice(0, 10); }
    const lit = async () => { await connecter("bkasongo"); return Object.fromEntries((await api.rapportsCredit.rapport("indicateurs", { du: "2026-11-01", au: j })).lignes.map((y) => [String(y.v[1]), y.v])); };
    const jour = E.journees.find((x) => x.id === jo.id)!;
    const ind = async () => { const st = jour.statut; jour.statut = "fermee"; try { return await lit(); } finally { jour.statut = st; } };   // la journée fermée le temps de la lecture
    let avant = await ind();
    await connecter("plumbala");
    await api.finPeriode.passerInteretsCredits({ date: j });   // intérêts courus non échus : D 3x8, C 71
    expect(c.interetsCourus).toBeGreaterThan(0);
    expect((await ind())["Rendement du portefeuille"]![2]).toBe(avant["Rendement du portefeuille"]![2]);   // pas encore perçus
    // Réévaluation des créances rattachées d'un crédit en devise (PCCI § 7.1) : l'écart va au 723, le numérateur ne bouge pas
    avant = await ind();
    const r3x8 = E.ecritures.flatMap((e) => e.lignes).find((l) => l.contrat === `credit:${cid}` && /^3[0-2]8/.test(l.compte))!.compte;
    E.ecritures.push({ ...E.ecritures[0]!, id: 9003, numero: "ESSAI-3", journeeId: jo.id, type: "reevaluation", libelle: "Réévaluation d'essai", piece: "ESSAI-3",
      lignes: [{ compte: r3x8, contrat: `credit:${cid}`, sens: "D", devise: "USD", montant: 0, montantCdf: 10000 }, { compte: "723", sens: "C", devise: "CDF", montant: 10000, montantCdf: 10000 }] });
    const reev = await ind();
    expect(reev["Rendement du portefeuille"]![2]).toBe(avant["Rendement du portefeuille"]![2]);   // toujours les intérêts perçus
    expect(reev["Autosuffisance opérationnelle"]![2]).toBe(Number(avant["Autosuffisance opérationnelle"]![2]) + 10000);   // le profit de change est un produit
    avant = reev;
    const ligne = (compte: string, contrat: string | undefined, sens: "D" | "C", montant: number) => ({ compte, contrat, sens, devise: "CDF" as const, montant, montantCdf: montant });
    const p71 = E.ecritures.flatMap((e) => e.lignes).find((l) => l.compte.startsWith("71"))!.compte;
    E.ecritures.push({ ...E.ecritures[0]!, id: 9001, numero: "ESSAI-1", journeeId: jo.id, type: "vidage", libelle: "Vidage d'essai", piece: "ESSAI-1",
      lignes: [ligne(p71, undefined, "D", 1000000), ligne("130", undefined, "C", 1000000)] });
    expect(await ind()).toEqual(avant);   // sans les écritures de clôture de l'exercice
    const modele = E.comptes.find((k) => k.numero === "0412-000319-02")!;
    E.produits.find((x) => x.libelle === modele.intitule && x.devise === modele.devise)!.categorie = "Courant";
    const k = { ...modele, id: 9002, numero: "0412-000319-09" };   // compte courant débiteur, sur le même compte que les dépôts des autres membres
    E.comptes.push(k);
    const ouvert = await lit();
    E.ecritures.push({ ...E.ecritures[0]!, id: 9002, numero: "ESSAI-2", journeeId: jo.id, type: undefined, libelle: "Découvert d'essai", piece: "ESSAI-2",
      lignes: [ligne(k.pcci, `depot:${k.id}`, "D", 3000000), ligne("130", undefined, "C", 3000000)] });
    expect(await lit()).toEqual(ouvert);   // journée encore ouverte : rien ne change
    expect((await ind())["Taux d'encaisse oisive"]![3]).toBe(Number(avant["Taux d'encaisse oisive"]![3]) + 3000000);   // le découvert compte au total actif
  });
  it("fonds propres arrêtés sur la balance (Instr. BCC 008, art. 12 ; registre T272) : le montant de SN01, pas un montant saisi, comme le serveur", async () => {
    await journeeOuverte(); await connecter("plumbala");
    const sn = (await api.normes.etat({ date: "2026-11-05" })).fondsPropres.prudentiels;
    await connecter("jpmukendi");
    expect(await api.dossiers.enregistrerFondsPropres({ dateArrete: "2026-11-05", montant: 1 } as { dateArrete: string })).toEqual({ dateArrete: "2026-11-05", montant: sn });
    expect(sn).toBe(2001600000);   // réserve légale 20 000 000 CDF et parts sociales 16 000 CDF (graine)
    await expect(api.dossiers.enregistrerFondsPropres({ dateArrete: "2026-11-06" })).rejects.toThrow("pas après la journée");
  });
  it("normes prudentielles (SN01 ; Instr. BCC 002 ; loi 002/2002, art. 59) : état à une date, droit du comptable", async () => {
    await journeeOuverte(); await connecter("plumbala");
    const j = (await api.journees.courante())!.date;
    const r = await api.normes.etat({ date: j });
    expect(["solvabilite", "liquidite", "ressources", "immobilisations", "connexes"].every((c) => r.normes.some((x) => x.code === c))).toBe(true);
    expect(r.fondsPropres.prudentiels).toBe(r.fondsPropres.base + r.fondsPropres.retenus);
    await expect(api.normes.etat({ date: "" })).rejects.toThrow("Date de l'arrêté");
    const e1 = (await api.normes.etat({ date: j })).edition, e2 = (await api.normes.etat({ date: j })).edition;
    expect(e2.numero).toBe(e1.numero + 1);   // B12 : états numérotés et datés (PCCI § 3.4)
    // Police d'assurance de la trésorerie déclarée dans la fiche de l'institution (registre SN01-4)
    expect(r.assuranceTresorerie.couverte).toBe(false);
    await connecter("jpmukendi");
    const i = (await api.societe.lire()).institution;
    await expect(api.societe.enregistrer({ ...i, assurancePolice: "POL-1" })).rejects.toThrow("assureur, numéro de police");
    await api.societe.enregistrer({ ...i, assuranceAssureur: "SONAS", assurancePolice: "POL-1", assuranceEcheance: "2026-12-31" });
    await connecter("plumbala");
    expect([(await api.normes.etat({ date: j })).assuranceTresorerie.couverte, (await api.normes.etat({ date: "2027-01-15" })).assuranceTresorerie.couverte]).toEqual([true, false]);
    await connecter("engalula");
    await expect(api.normes.etat({ date: j })).rejects.toThrow();
  });
  it("capital social libéré d'une IMF au moins égal au capital minimum (Conformité C1, V029-1, V031-1 ; Instr. BCC 0010, art. 2 et 4 ; Instr. BCC 002, art. 3), comme le serveur", async () => {
    const { j, s } = await journeeOuverte();
    await connecter("plumbala");
    _etat().institution.profil = "societe_microfinance";
    const plan = await api.comptes.enregistrer({ parent: "1000", suite: "0001", libelle: "Capital souscrit et libéré", ouvert: true, saisissable: true });
    expect(plan.comptes.some((c) => c.numero === "10000001")).toBe(true);
    const od = (await api.operationsCompta.lire()).journaux.find((x) => x.code === "OD")!.id;
    let e = null;
    for (const [n, sens] of [["46100000", "debit"], ["10000001", "credit"]] as const)
      e = await api.operationsCompta.ecritureAjouter({ journalId: od, periode: "11/2026", jour: 5, libelle: "Libération du capital", compte: n, [sens]: 50_000_000 });
    await viserValider(e!.id!);
    await comptabiliserJournee(j.id, s.id);
    const x = Object.fromEntries((await api.normes.etat({ date: "2026-11-05" })).normes.map((z) => [z.code, z]));
    expect([x.capital_libere!.numerateur, x.capital_libere!.denominateur, x.capital_libere!.respect]).toEqual([50_000_000, x.capital!.denominateur, false]);
    expect([x.capital_libere!.reference, x.capital!.reference]).toEqual(["Instr. BCC 0010, art. 2 et 4 ; Instr. BCC 002, art. 3", "Instr. BCC 002, art. 6 ; Instr. BCC 0010, art. 4"]);
    expect(x.capital!.numerateur).toBeGreaterThan(x.capital_libere!.numerateur);   // les fonds propres de base gardent leur ligne (art. 6)
    _etat().institution.profil = "coopec";
    expect((await api.normes.etat({ date: "2026-11-05" })).normes.some((z) => z.code === "capital_libere")).toBe(false);
  });
  it("capital social libéré d'une IMF égal au capital minimum : respectée (Reprise C1, V029-1, V031-1 ; Instr. BCC 0010, art. 2 et 4), comme le serveur", async () => {
    const { j, s } = await journeeOuverte();
    await connecter("plumbala");
    _etat().institution.profil = "societe_microfinance";
    const cap = async () => (await api.normes.etat({ date: "2026-11-05" })).normes.find((z) => z.code === "capital_libere")!;
    const avant = await cap(), m = avant.denominateur - avant.numerateur;
    expect([avant.respect, m > 0]).toEqual([false, true]);
    const ligne = (compte: string, sens: "D" | "C", v: number) => ({ compte, sens, devise: "CDF" as const, montant: v, montantCdf: v });
    _poster({ journal: "OD", journeeId: j.id, libelle: "Libération du capital", piece: "ESSAI-316", saisiPar: 1, validePar: 2, lignes: [ligne("570", "D", m), ligne("1000", "C", m)] });
    await comptabiliserJournee(j.id, s.id);
    await connecter("plumbala");
    const apres = await cap();
    expect([apres.numerateur, apres.respect]).toEqual([avant.denominateur, true]);
  });
  it("solvabilité : provisions des prêts à terme et des comptes NOSTRI (581, 582) pondérées à 25 %, celles des titres (580) à 100 % (Reprise C1, V031-5 ; Instr. BCC 002, art. 15 ; T318), comme le serveur", async () => {
    const { j, s } = await journeeOuverte();
    await connecter("plumbala");
    const den = async () => (await api.normes.etat({ date: "2026-11-05" })).normes.find((z) => z.code === "solvabilite")!.denominateur;
    const avant = await den();
    const ligne = (compte: string, sens: "D" | "C", v: number) => ({ compte, sens, devise: "CDF" as const, montant: v, montantCdf: v });
    _poster({ journal: "OD", journeeId: j.id, libelle: "Provisions sur la classe 5", piece: "ESSAI-318B", saisiPar: 1, validePar: 2,
      lignes: [ligne("680", "D", 10_000_000), ligne("581", "C", 4_000_000), ligne("582", "C", 4_000_000), ligne("580", "C", 2_000_000)] });
    await comptabiliserJournee(j.id, s.id);
    await connecter("plumbala");
    expect(avant - await den()).toBe(1_000_000 + 1_000_000 + 2_000_000);
  });
  it("solvabilité : dépôt de garantie sous convention de fusion de compte déduit des crédits, au plus l'encours, rien après sa libération (Conformité C1, V031-5 ; Instr. BCC 002, art. 15 ; T318), comme le serveur", async () => {
    const cid = await creditDebloque();
    await connecter("bkasongo");
    const E = _etat(), k = E.comptes.find((x) => x.numero === "0412-000318-02")!.id;
    let s = await api.garanties.ajouter(cid, { type: "depot_garantie", compteId: k, montant: 300000, fusionCompte: true });
    expect(s.garanties.map((g) => g.fusionCompte)).toEqual([true]);
    s = await api.garanties.ajouter(cid, { type: "depot_garantie", compteId: k, montant: 200000 });
    expect(s.garanties.map((g) => g.fusionCompte)).toEqual([true, false]);
    const j = E.journees.at(-1)!;
    await comptabiliserJournee(j.id, E.sessions.find((x) => x.journeeId === j.id && x.statut !== "fermee")!.id);
    await connecter("plumbala");
    const den = async (au = "2026-11-05") => (await api.normes.etat({ date: au })).normes.find((z) => z.code === "solvabilite")!.denominateur;
    const g = E.garanties.find((x) => x.id === s.garanties[0]!.id)!, d1 = await den();
    g.fusionCompte = false;
    const d0 = await den();
    expect(d0 - d1).toBe(300000);
    g.fusionCompte = true;
    const encours = E.ecritures.flatMap((e) => e.lignes).filter((l) => l.contrat === `credit:${cid}` && ["30", "31", "32", "39"].includes(l.compte.slice(0, 2)))
      .reduce((t, l) => t + (l.sens === "D" ? l.montantCdf : -l.montantCdf), 0);
    g.montant = encours + 1_000_000;
    expect(d0 - await den()).toBe(encours);                                         // au plus l'encours du crédit
    E.liberationsGarantie.push({ id: 9001, garantieId: g.id, montant: g.montant, date: "2026-11-05", ecritureId: null, par: 1 });
    expect(await den()).toBe(d0);                                                   // libéré : plus rien à déduire
  });
  it("liquidité immédiate et risques d'une COOPEC : disponibilités et avoirs en soldes débiteurs ; un compte LORI ou un emprunt à terme créditeur ne vient pas en moins (Conformité C1, V031-6, V031-8 ; Instr. BCC 002, art. 17 et 23 ; PCCI § 4.3.8 ; T319), comme le serveur", async () => {
    const { j, s } = await journeeOuverte();
    await connecter("plumbala");
    const etat = async () => Object.fromEntries((await api.normes.etat({ date: "2026-11-05" })).normes.map((z) => [z.code, z]));
    expect(_etat().institution.profil).toBe("coopec");
    const avant = await etat();
    const ligne = (compte: string, sens: "D" | "C", m: number) => ({ compte, sens, devise: "CDF" as const, montant: m, montantCdf: m });
    _poster({ journal: "OD", journeeId: j.id, libelle: "Emprunt à terme et compte LORI", piece: "ESSAI-319", saisiPar: 1, validePar: 2,
      lignes: [ligne("5601", "D", 10_000_000), ligne("570", "D", 8_000_000), ligne("533", "C", 10_000_000), ligne("5620", "C", 8_000_000)] });
    await comptabiliserJournee(j.id, s.id);
    await connecter("plumbala");
    const apres = await etat();
    expect([apres.liquidite!.numerateur - avant.liquidite!.numerateur, apres.risques!.numerateur - avant.risques!.numerateur]).toEqual([18_000_000, 10_000_000]);
  });
  it("immobilisations retenues face à des fonds propres prudentiels négatifs : non respectée (Conformité C1, V035-1, V035-2 ; Instr. BCC 005, art. 3 et 4 ; T323), comme le serveur", async () => {
    const { j, s } = await journeeOuverte();
    await connecter("plumbala");
    const etat = () => api.normes.etat({ date: "2026-11-05" });
    const avant = await etat(), perte = Math.max(avant.fondsPropres.prudentiels, 0) + 10_000_000;
    const ligne = (compte: string, sens: "D" | "C", m: number) => ({ compte, sens, devise: "CDF" as const, montant: m, montantCdf: m });
    _poster({ journal: "OD", journeeId: j.id, libelle: "Perte de l'exercice", piece: "ESSAI-323", saisiPar: 1, validePar: 2, lignes: [ligne("610", "D", perte), ligne("241", "D", 5_000_000), ligne("330", "C", perte + 5_000_000)] });
    await comptabiliserJournee(j.id, s.id);
    await connecter("plumbala");
    const apres = await etat(), im = apres.normes.find((z) => z.code === "immobilisations")!;
    expect([apres.fondsPropres.prudentiels < 0, im.numerateur > 0, im.ratio! < 0, im.respect]).toEqual([true, true, true, false]);
    // Reprise C1 (T394) : les autres plafonds sur les fonds propres prudentiels se jugent aussi sur les montants (Instr. BCC 002, art. 25, 28 à 30 et 40)
    const plafonds = apres.normes.filter((z) => ["apparentes", "division", "correspondants", "participations", "change"].includes(z.code) || z.code.startsWith("change_"));
    expect([plafonds.length >= 4, plafonds.every((z) => z.respect === false)]).toEqual([true, true]);
  });
  for (const avecImmobilisation of [true, false])
    it(`immobilisations retenues face à des fonds propres prudentiels nuls : ${avecImmobilisation ? "non respectée avec une immobilisation" : "respectée sans immobilisation"} (Reprise C1, V035-1, V035-2 ; T323, T394), comme le serveur`, async () => {
      const { j, s } = await journeeOuverte();
      await connecter("plumbala");
      const etat = () => api.normes.etat({ date: "2026-11-05" });
      const avant = await etat(), im0 = avant.normes.find((z) => z.code === "immobilisations")!.numerateur, perte = avant.fondsPropres.base;
      const ligne = (compte: string, sens: "D" | "C", m: number) => ({ compte, sens, devise: "CDF" as const, montant: m, montantCdf: m });
      const immo = avecImmobilisation ? 5_000_000 - im0 : 0 - im0;   // une immobilisation de 5 000 000, ou plus aucune
      _poster({ journal: "OD", journeeId: j.id, libelle: "Perte de l'exercice", piece: "ESSAI-394", saisiPar: 1, validePar: 2,
        lignes: [ligne("610", "D", perte), ...(immo ? [ligne("241", immo > 0 ? "D" : "C", Math.abs(immo))] : []), ligne("330", perte + immo > 0 ? "C" : "D", Math.abs(perte + immo))].filter((l) => l.montant) });
      await comptabiliserJournee(j.id, s.id);
      await connecter("plumbala");
      const apres = await etat(), im = apres.normes.find((z) => z.code === "immobilisations")!;
      expect([apres.fondsPropres.prudentiels, im.numerateur, im.ratio, im.respect]).toEqual([0, avecImmobilisation ? 5_000_000 : 0, null, !avecImmobilisation]);
      for (const z of apres.normes.filter((x) => ["apparentes", "division", "correspondants", "participations"].includes(x.code))) expect(z.respect).toBe(z.numerateur <= 0);
    });
  it("avoirs chez un même correspondant additionnés ; banque non congolaise à 100 % (Conformité C1, V031-5, V031-11, V031-12 ; Instr. BCC 002, art. 15, 28 et 29 ; T318), comme le serveur", async () => {
    const { j, s } = await journeeOuverte();
    await connecter("plumbala");
    const c0 = (await api.normes.etat({ date: "2026-11-05" })).normes.find((z) => z.code === "correspondants")!.numerateur;
    await connecter("jpmukendi");
    let l = await api.banques.enregistrerBanque({ code: "RAW", libelle: "Rawbank", compteLiaison: "56010000", adresse: "" });
    expect(l.banques[0]!.congolaise).toBe(true);
    l = await api.banques.enregistrerBanque({ code: "CIT", libelle: "Citibank Londres", compteLiaison: "56010000", adresse: "", congolaise: false });
    const b = Object.fromEntries(l.banques.map((x) => [x.code, x]));
    expect([b.RAW!.congolaise, b.CIT!.congolaise]).toEqual([true, false]);
    for (const [banque, compte, num] of [["RAW", "56010001", "R-1"], ["RAW", "56010002", "R-2"], ["CIT", "56010003", "C-1"]] as const)
      l = await api.banques.enregistrerCompte({ banqueId: b[banque]!.id, compte, numeroBancaire: num, devise: "CDF", journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "" });
    // Reprise C1 (T393) : un prêt à terme (530) ou sa créance rattachée (538) se rattache à sa banque ; un emprunt à terme (533) n'est pas un compte de banque
    await expect(api.banques.enregistrerCompte({ banqueId: b.RAW!.id, compte: "53300001", numeroBancaire: "R-9", devise: "CDF", journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "" }))
      .rejects.toThrow("de 530 « Prêts à terme » ou de 538");
    for (const [banque, compte, num] of [["RAW", "53000001", "R-3"], ["CIT", "53800001", "C-2"]] as const)
      l = await api.banques.enregistrerCompte({ banqueId: b[banque]!.id, compte, numeroBancaire: num, devise: "CDF", journalId: l.journaux[0]!.id, contactNom: "Mutombo", contactNomComplet: "", contactTelephone: "" });
    const ligne = (compte: string, sens: "D" | "C", m: number) => ({ compte, sens, devise: "CDF" as const, montant: m, montantCdf: m });
    _poster({ journal: "OD", journeeId: j.id, libelle: "Avoirs chez les correspondants", piece: "ESSAI-318", saisiPar: 1, validePar: 2,
      lignes: [ligne("56010001", "D", 3_000_000), ligne("56010002", "D", 4_000_000), ligne("56010003", "D", 5_000_000), ligne("530", "D", 6_500_000),
        ligne("53000001", "D", 2_000_000), ligne("53800001", "D", 1_000_000), ligne("330", "C", 21_500_000)] });
    await comptabiliserJournee(j.id, s.id);
    await connecter("plumbala");
    const etat = async () => Object.fromEntries((await api.normes.etat({ date: "2026-11-05" })).normes.map((z) => [z.code, z]));
    const x = await etat();
    expect(x.correspondants!.numerateur).toBe(Math.max(c0, 9_000_000));          // Rawbank : 3 000 000 + 4 000 000 + 2 000 000 (530 rattaché) ; le compte 530 sans banque reste seul
    _etat().banques.find((z) => z.code === "CIT")!.congolaise = true;
    expect(x.solvabilite!.denominateur - (await etat()).solvabilite!.denominateur).toBe(4_500_000);   // 5 000 000 + 1 000 000 (538 rattaché) à 100 % au lieu de 25 %
  });
  it("apparentés au-delà de 20 % : part déduite des fonds propres de base, société de microfinance ; filiale ou participation établissement de crédit hors du calcul ; COOPEC inchangée (Conformité C3, V024-7, V024-8 ; Instr. BCC 51, art. 2 et 13), comme le serveur", async () => {
    const cid = await creditDebloque();
    const E = _etat(), j = E.journees.at(-1)!, t = E.tiers.find((x) => x.id === E.credits.find((c) => c.id === cid)!.tiersId)!;
    const ligne = (compte: string, sens: "D" | "C", m: number, contrat?: string) => ({ compte, sens, devise: "CDF" as const, montant: m, montantCdf: m, contrat });
    const compte = E.ecritures.flatMap((e) => e.lignes).find((l) => l.contrat === `credit:${cid}` && ["30", "31", "32"].includes(l.compte.slice(0, 2)))!.compte;
    _poster({ journal: "OD", journeeId: j.id, libelle: "Encours d'essai", piece: "ESSAI-334", saisiPar: 1, validePar: 2,
      lignes: [ligne(compte, "D", 900_000_000, `credit:${cid}`), ligne("330", "C", 900_000_000)] });
    await comptabiliserJournee(j.id, E.sessions.find((x) => x.journeeId === j.id && x.statut !== "fermee")!.id);
    await connecter("plumbala");
    const etat = async () => { const r = await api.normes.etat({ date: "2026-11-05" }); return { fp: r.fondsPropres, ap: r.normes.find((z) => z.code === "apparentes")! }; };
    t.apparente = "administrateur";
    const co = await etat();
    expect([co.fp.deductionApparentes, co.ap.reference]).toEqual([0, "Instr. BCC 002, art. 25 et 27"]);
    E.institution.profil = "societe_microfinance";
    const smf = await etat(), exc = co.ap.numerateur - Math.floor(Math.max(co.fp.prudentiels, 0) * 20 / 100);
    expect(exc).toBeGreaterThan(0);
    expect([smf.fp.deductionApparentes, smf.fp.base, smf.fp.prudentielsAvantDeduction]).toEqual([exc, co.fp.base - exc, co.fp.prudentiels]);
    expect([smf.ap.numerateur, smf.ap.denominateur, smf.ap.reference]).toEqual([co.ap.numerateur, co.fp.prudentiels, "Instr. BCC 002, art. 25 et 27 ; Instr. BCC 51, art. 13"]);
    t.apparente = "filiale_ec";
    const fi = await etat();
    expect([fi.ap.numerateur, fi.fp.deductionApparentes, fi.fp.base]).toEqual([co.ap.numerateur - E.ecritures.flatMap((e) => e.lignes)
      .filter((l) => l.contrat === `credit:${cid}` && ["30", "31", "32", "39"].includes(l.compte.slice(0, 2))).reduce((x, l) => x + (l.sens === "D" ? l.montantCdf : -l.montantCdf), 0), 0, co.fp.base]);
    E.institution.profil = "coopec";
    expect((await etat()).ap.numerateur).toBe(co.ap.numerateur);
  });
  it("crédit sur ressources affectées : hors des risques du 5° et du plus gros risque du 6°, gardé à l'art. 29 (Conformité F3, V044-6 ; loi 002/2002, art. 60, al. 2), comme le serveur", async () => {
    const cid = await creditDebloque();
    const E = _etat(), j = E.journees.at(-1)!, c = E.credits.find((x) => x.id === cid)!;
    await comptabiliserJournee(j.id, E.sessions.find((x) => x.journeeId === j.id && x.statut !== "fermee")!.id);
    await connecter("plumbala");
    const encours = E.ecritures.flatMap((e) => e.lignes).filter((l) => l.contrat === `credit:${cid}` && ["30", "31", "32", "39"].includes(l.compte.slice(0, 2)))
      .reduce((x, l) => x + (l.sens === "D" ? l.montantCdf : -l.montantCdf), 0);
    const etat = async () => Object.fromEntries((await api.normes.etat({ date: "2026-11-05" })).normes.map((z) => [z.code, z]));
    const n0 = await etat();
    c.ligneBudgetId = 1;
    const n1 = await etat();
    expect(encours).toBeGreaterThan(0);
    expect([n1.risques!.numerateur, n1.division!.numerateur, n1.risques!.reference]).toEqual([n0.risques!.numerateur - encours, n0.division!.numerateur,
      "Instr. BCC 002, art. 22 à 24 ; loi 002/2002, art. 59, 5°, et art. 60"]);
    expect(n1.division_depots!.numerateur).toBeLessThanOrEqual(n0.division_depots!.numerateur);
    expect(n0.division_depots!.numerateur).toBe(n0.division!.numerateur);
    c.ligneBudgetId = null;
    expect((await etat()).risques!.numerateur).toBe(n0.risques!.numerateur);
  });
  it("plafonds par membre d'une COOPEC : le crédit sur ressources affectées compte dans les 10 % des fonds propres, pas dans les 10 % des dépôts (Conformité F3, reprise V044-6, V050-2 ; Instr. BCC 002, art. 29 ; loi 002/2002, art. 59, 6°, et art. 60, al. 2), comme le serveur", async () => {
    const cid = await creditDebloque();
    const E = _etat(), c = E.credits.find((x) => x.id === cid)!;
    const depots = E.ecritures.flatMap((e) => e.lignes).filter((l) => l.contrat?.startsWith("depot:")).reduce((s, l) => s + (l.sens === "C" ? l.montantCdf : -l.montantCdf), 0);
    expect(depots).toBeGreaterThan(0);
    c.montant = depots;                                   // le crédit affecté dépasse à lui seul 10 % des dépôts
    const m = Math.floor(depots / 20);
    await connecter("bkasongo");
    const ce = (await api.engagements.beneficiaire(c.tiersId)).comptes.find((x) => x.devise === "CDF")!;
    const eng = (reference: string) => api.engagements.enregistrer({ tiersId: c.tiersId, reference, type: "caution", description: "Caution", montant: m, duree: 6,
      pourcentage: "0", forfait: 0, garantie: 0, compteEpargneId: ce.id, compteGarantiId: ce.id, consultationCrLe: "2026-11-04", consultationCrRef: "CR-F3",
      consentementLe: "2026-11-03", consentementRef: `CS-${reference}` });
    c.ligneBudgetId = 1;
    arreterFondsPropres("2026-10-31", m * 10 + 1);        // l'engagement seul tiendrait sous 10 % des fonds propres
    await expect(eng("ES-F3-1")).rejects.toThrow("Plafond par emprunteur dépassé : 10 % des fonds propres prudentiels (Instr. BCC 002, art. 29). Il faut l'accord préalable ou la dérogation de la BCC, référence à noter.");
    arreterFondsPropres("2026-10-31", 100000000000);
    c.ligneBudgetId = null;
    await expect(eng("ES-F3-2")).rejects.toThrow("10 % des dépôts des membres (loi 002/2002, art. 59, 6°)");
    c.ligneBudgetId = 1;
    expect((await eng("ES-F3-3")).reference).toBe("ES-F3-3");   // hors du 6° : seul l'engagement compte, sous 10 % des dépôts
  });
  it("réserve légale : au moins 10 % du résultat net positif, suspendue au niveau du capital libéré, hors entreprise de micro-crédit (Conformité F3, V050-3 ; loi 22/069, art. 54), comme le serveur", async () => {
    await connecter("jpmukendi");
    const E = _etat(), j = await api.journees.ouvrir("2026-11-05");
    const credit = (pref: string) => E.ecritures.flatMap((x) => x.lignes).filter((l) => l.compte.startsWith(pref)).reduce((s, l) => s + (l.sens === "C" ? l.montantCdf : -l.montantCdf), 0);
    const ecr = (d: string, c: string, m: number) => _poster({ journal: "OD", journeeId: j.id, libelle: "Essai", piece: "ESSAI-RL", saisiPar: 1, validePar: 2,
      lignes: [{ compte: d, sens: "D", devise: "CDF", montant: m, montantCdf: m }, { compte: c, sens: "C", devise: "CDF", montant: m, montantCdf: m }] });
    expect([credit("130"), credit("131"), credit("121")]).toEqual([0, 0, 0]);
    const r1110 = credit("1110");
    ecr("461", "1030", r1110 + 5000000 - credit("10"));                 // capital libéré (parts sociales, PCCI 103) : 5 000 000 au-dessus de la réserve légale
    ecr("461", "130", 1000000); ecr("121", "461", 600000);               // excédent ; report à nouveau déficitaire de 60 %
    E.exercices.find((x) => x.annee === 2026)!.clotureLe = j.date;
    await connecter("plumbala");
    const apercu = () => api.finPeriode.apercuAffectation({ exercice: 2026 });
    let a = await apercu();
    expect([a.resultat, a.reserveLegale, a.imputation, a.base, a.reserveMinimum]).toEqual([1000000, 100000, 600000, 400000, 60000]);
    ecr("121", "461", 350000); a = await apercu();                       // report de 95 % : l'imputation s'arrête au résultat moins la réserve légale
    expect([a.reserveLegale, a.imputation, a.base, a.reserveMinimum]).toEqual([100000, 900000, 50000, 7500]);
    ecr("461", "121", 350000);
    ecr("461", "1110", 5000000); expect((await apercu()).reserveLegale).toBe(0);   // réserve légale au niveau du capital libéré : suspendue
    ecr("1110", "461", 5000000);
    const profil = E.institution.profil; E.institution.profil = "entreprise_microcredit";
    expect((await apercu()).reserveLegale).toBe(0);                      // société financière : hors art. 54
    E.institution.profil = profil;
    const corps = { exercice: 2026, decisionReference: "AG du 15/03/2027, résolution 3", decisionLe: j.date };
    await expect(api.finPeriode.affecter({ ...corps, montants: { reserveGenerale: 60000, reportANouveau: 340000 } }))
      .rejects.toThrow("Réserve légale : au moins 10 % du résultat, soit 1 000,00 CDF (loi 22/069, art. 54).");
    expect((await api.finPeriode.affecter({ ...corps, montants: { reserveGenerale: 100000, reportANouveau: 300000 } })).affectee).toBe(true);
    expect([credit("130"), credit("1110") - r1110, credit("121")]).toEqual([0, 100000, 0]);
  });
  it("consolidation du réseau par la faîtière (loi 002/2002, art. 65 ; Instr. BCC 0011, art. 47 ; PCCI § 10.3 ; registre T235)", async () => {
    const { j, s } = await journeeOuverte();
    const co = api.consolidation, jour = { au: "2026-11-05" };
    // 1. Sans faîtière déclarée, pas d'onglet « Réseau » ; une affiliée exporte sa balance, elle ne consolide pas
    await connecter("plumbala");
    expect((await api.etatsFinanciers.contexte()).reseau).toBe(false);
    await connecter("jpmukendi");
    await api.societe.enregistrer({ ...(await api.societe.lire()).institution, faitiereAffiliation: "COOCEC Kinshasa", ...autorisationBcc(93) });
    await connecter("plumbala");
    expect((await api.etatsFinanciers.contexte()).reseau).toBe(true);
    expect(await co.etat(jour)).toEqual({ faitiere: false, sigle: "CTJ", affiliation: "COOCEC Kinshasa" });
    await expect(co.importer({ ...jour, contenu: "x" })).rejects.toThrow("faîtière du réseau");
    // 2. L'attribut « Appartenance au réseau » (PCCI § 10.3) sur les comptes de l'institution qui tiennent ces opérations
    let plan = await api.comptes.enregistrer({ parent: "5622", suite: "0001", libelle: "COOPEC Bolingo, compte à vue", ouvert: true, saisissable: true, reseau: true });
    plan = await api.comptes.enregistrer({ parent: "704", suite: "00001", libelle: "Intérêts reçus de la COOPEC Bolingo", ouvert: true, saisissable: true, reseau: true });
    const compte = (n: string) => plan.comptes.find((c) => c.numero === n)!;
    expect([compte("56220001").reseau, compte("70400001").reseau, !!compte("5622").reseau]).toEqual([true, true, false]);
    const od = (await api.operationsCompta.lire()).journaux.find((x) => x.code === "OD")!.id;
    let e = null;
    for (const [n, sens, m] of [["46100000", "debit", 13_000_000], ["56220001", "credit", 10_000_000], ["70400001", "credit", 3_000_000]] as const)
      e = await api.operationsCompta.ecritureAjouter({ journalId: od, periode: "11/2026", jour: 5, libelle: "Dépôt et intérêts, COOPEC Bolingo", compte: n, [sens]: m });
    await viserValider(e!.id!);
    await comptabiliserJournee(j.id, s.id);
    // 3. Le fichier de balance : en-tête, une ligne par compte, la colonne Réseau, les totaux
    await expect(co.exporter({})).rejects.toThrow("Date d'arrêté");
    const x = await co.exporter(jour), lg = x.contenu.split("\r\n");
    expect([x.nom, lg.slice(0, 3)]).toEqual(["balance-consolidation-CTJ-2026-11-05.csv", ["Exofina;balance pour consolidation;4", "Institution;CTJ;COOPEC Tujenge;", "Arrêté;2026-11-05"]]);
    // ce que la balance ne dit pas (normes sur une base consolidée, Instr. BCC 002, art. 2 ; cotisation sur l'actif productif, Instr. BCC 0011, art. 37) ;
    // version 3 : dépôts sous convention de fusion, avoirs non congolais, plus gros avoir chez un correspondant (art. 15, 28 et 29 ; T318) ;
    // version 4 : crédits sur ressources affectées, plus gros risque sans eux (loi 002/2002, art. 60, al. 2)
    expect(lg.slice(5, 15).map((l) => l.split(";")[0])).toEqual(["Crédits et engagements aux apparentés", "Plus gros risque sur un seul membre", "Décote des dettes subordonnées",
      "Encaisse couverte par une assurance", "Actif productif moyen", "Dépôts de garantie sous convention de fusion de compte", "Avoirs chez des correspondants non congolais",
      "Plus gros avoir chez un correspondant hors réseau", "Crédits sur ressources affectées", "Plus gros risque sur un seul membre, hors ressources affectées"]);
    expect(lg[9]).toBe("Actif productif moyen;0.00");                                // il ne se calcule qu'à la fin de l'exercice
    const tete = lg.indexOf("Compte;PCCI;Libellé;Débit;Crédit;Réseau");
    expect([lg.slice(15, tete).every((l) => l.startsWith("Position de change;")), lg.slice(15, tete).some((l) => l.startsWith("Position de change;USD;"))]).toEqual([true, true]);
    expect([lg.at(-2)!.startsWith("Total;;;"), lg.at(-1)]).toEqual([true, ""]);
    expect(lg).toContain("56220001;5622;COOPEC Bolingo, compte à vue;0.00;100000.00;O");
    expect(lg).toContain("70400001;7040;Intérêts reçus de la COOPEC Bolingo;0.00;30000.00;O");
    expect(lg.slice(tete + 1, -2).filter((l) => !l.startsWith("56220001") && !l.startsWith("70400001")).every((l) => l.endsWith(";N"))).toBe(true);
    // 4. La faîtière : sa balance se lit dans ses livres ; elle importe celle de chaque affiliée
    _etat().institution.profil = "faitiere";
    const dec = (v: number) => `${Math.floor(v / 100)}.${String(v % 100).padStart(2, "0")}`;
    type L = [string, string, string, number, number, string];
    type Plus = { version?: string; apparentes?: number; plusGros?: number; couverte?: number; productif?: number; change?: [string, string, string][]; fusion?: number; etrangers?: number; corresp?: number;
      affectees?: number; plusGrosHors?: number };
    const fichier = (sigle: string, nom: string, lignes: L[], resultat = 0, arrete = "2026-11-05", o: Plus = {}) => [`Exofina;balance pour consolidation;${o.version ?? "4"}`, `Institution;${sigle};${nom};A-${sigle}`, `Arrêté;${arrete}`,
      `Résultat en formation;${dec(resultat)}`, "Résultats antérieurs non clôturés;0.00", `Crédits et engagements aux apparentés;${dec(o.apparentes ?? 0)}`, `Plus gros risque sur un seul membre;${dec(o.plusGros ?? 0)}`,
      "Décote des dettes subordonnées;0.00", `Encaisse couverte par une assurance;${dec(o.couverte ?? 0)}`, `Actif productif moyen;${dec(o.productif ?? 0)}`,
      `Dépôts de garantie sous convention de fusion de compte;${dec(o.fusion ?? 0)}`, `Avoirs chez des correspondants non congolais;${dec(o.etrangers ?? 0)}`,
      `Plus gros avoir chez un correspondant hors réseau;${dec(o.corresp ?? 0)}`, `Crédits sur ressources affectées;${dec(o.affectees ?? 0)}`,
      `Plus gros risque sur un seul membre, hors ressources affectées;${dec(o.plusGrosHors ?? o.plusGros ?? 0)}`, ...(o.change ?? []).map(([dv, pos, vol]) => `Position de change;${dv};${pos};${vol}`),
      "Compte;PCCI;Libellé;Débit;Crédit;Réseau", ...lignes.map(([c, p, l, d, k, r]) => `${c};${p};${l};${dec(d)};${dec(k)};${r}`),
      `Total;;;${dec(lignes.reduce((t, z) => t + z[3], 0))};${dec(lignes.reduce((t, z) => t + z[4], 0))};${lignes.length}`, ""].join("\r\n");
    const bolingo: L[] = [["57000001", "570", "Caisse", 25_000_000, 0, "N"], ["56000001", "5600", "COOCEC, compte à vue", 10_000_000, 0, "O"], ["33000001", "330", "Épargne des membres", 0, 30_000_000, "N"],
      ["71000001", "710", "Intérêts sur crédits", 0, 8_000_000, "N"], ["60410001", "6041", "Intérêts payés à la COOCEC", 3_000_000, 0, "O"],
      ["00120001", "0012", "Cautions données", 2_000_000, 0, "N"], ["09000001", "090", "Compte général des engagements donnés", 0, 2_000_000, "N"]];
    const plus: Plus = { apparentes: 400_000, plusGros: 900_000_000, change: [["USD", "-1500.00", "9000.00"], ["EUR", "250.00", "250.00"]] };
    const bol = fichier("BOL", "COOPEC Bolingo", bolingo, 5_000_000, "2026-11-05", plus), imp = (contenu: string, q = jour) => co.importer({ ...q, contenu });
    await expect(imp(x.contenu)).rejects.toThrow("faîtière elle-même");
    await expect(imp("Compte;Débit;Crédit\r\n570;1;1\r\n".repeat(4))).rejects.toThrow("pas une balance pour consolidation");
    await expect(imp(bol.split("\r\n").slice(0, -2).join("\r\n"))).rejects.toThrow("ligne des totaux manque");                     // fichier coupé
    await expect(imp(bol.replace("250000.00", "260000.00"))).rejects.toThrow("totaux ne correspondent pas");                       // ligne modifiée
    await expect(imp(fichier("BOL", "COOPEC Bolingo", bolingo, 4_000_000))).rejects.toThrow("n'est pas équilibrée");
    await expect(imp(fichier("BOL", "COOPEC Bolingo", bolingo, 5_000_000, "2026-10-31"))).rejects.toThrow("pas à la date demandée");
    await expect(imp(fichier("BOL", "COOPEC Bolingo", [["49000001", "4900", "x", 1, 0, "N"], ["57000001", "570", "Caisse", 0, 1, "N"]]))).rejects.toThrow("aucun compte du PCCI");
    await expect(imp(fichier("BOL", "COOPEC Bolingo", [["57000001", "570", "Caisse", 1, 0, "N"], ["57000001", "570", "Caisse", 0, 1, "N"]]))).rejects.toThrow("en double");
    await expect(imp(bol.replace("250000.00", "=1+1"))).rejects.toThrow("montant illisible");
    await expect(imp(fichier("BOL", "COOPEC Bolingo", bolingo, 5_000_000, "2026-11-05", { version: "3" }))).rejects.toThrow("autre version du logiciel");
    await expect(imp(bol.replace("Actif productif moyen", "Actif moyen"))).rejects.toThrow("pas une balance pour consolidation");
    await expect(imp(bol.replace("Position de change;EUR", "Position de change;USD"))).rejects.toThrow("position de change illisible");       // devise en double
    await expect(imp(bol.replace("Position de change;EUR", "Position de change;CDF"))).rejects.toThrow("position de change illisible");
    let r = await imp(bol);
    expect(r.balances!.map((b) => [b.sigle, b.propre, b.reseauDebit, b.reseauCredit])).toEqual([["CTJ", true, 0, 13_000_000], ["BOL", false, 13_000_000, 0]]);
    expect([r.balances![1]!.debit, r.balances![1]!.credit, r.balances![1]!.agrement, r.balances![1]!.importePar]).toEqual([40_000_000, 40_000_000, "A-BOL", "Patrick Lumbala"]);
    expect(r.retire!.map((z) => [z.compte, z.debit, z.credit])).toEqual([["5600", 10_000_000, 0], ["5622", 0, 10_000_000], ["6041", 3_000_000, 0], ["7040", 0, 3_000_000]]);
    expect([r.ecart, r.accord]).toEqual([{ bilan: 0, gestion: 0, horsBilan: 0 }, true]);
    // 5. Les états consolidés : la somme des deux institutions, moins ce qu'elles se doivent et se facturent
    const q = { du: "2026-01-01", au: "2026-11-05", exercice: 2026 };
    const seul = await api.etatsFinanciers.bilan(q), res = await api.etatsFinanciers.resultat({ ...q, sansVidage: true }), b = r.etats!.bilan, cr = r.etats!.resultat;
    expect([b.equilibre, b.totalActif.n, b.totalPassif.n]).toEqual([true, seul.totalActif.n + 25_000_000, seul.totalActif.n + 25_000_000]);
    const poste = (l: { libelle: string; n: number }[], lib: string) => l.find((z) => z.libelle.startsWith(lib))!.n;
    expect(poste(b.passif, "Dettes envers la clientèle")).toBe(poste(seul.passif, "Dettes envers la clientèle") + 30_000_000);
    expect(poste(b.passif, "Banques, organe faîtier")).toBe(poste(seul.passif, "Banques, organe faîtier") - 10_000_000);
    const comptes = [...b.actif, ...b.passif].flatMap((z) => z.comptes.map((c) => c.compte));
    expect([comptes.includes("5600"), comptes.includes("5622"), comptes.includes("570")]).toEqual([false, false, true]);          // au niveau des comptes du PCCI
    expect(poste(cr.lignes, "Résultat net")).toBe(poste(res.lignes, "Résultat net") + 5_000_000);
    expect(poste(cr.lignes, "Produits sur Opérations avec l'organe")).toBe(poste(res.lignes, "Produits sur Opérations avec l'organe") - 3_000_000);
    expect(poste(cr.lignes, "Charges sur Opérations avec l'organe")).toBe(poste(res.lignes, "Charges sur Opérations avec l'organe"));
    expect(poste(cr.lignes, "Produits sur Opérations avec la clientèle")).toBe(poste(res.lignes, "Produits sur Opérations avec la clientèle") + 8_000_000);
    expect((await imp(bol)).balances!.length).toBe(2);                                                                        // la même affiliée : remplacée
    // 6. Des comptes réciproques qui ne s'accordent pas : l'écart est montré, les états consolidés ne s'établissent pas
    r = await imp(fichier("KIN", "COOPEC Kintambo", [["57000001", "570", "Caisse", 4_000_000, 0, "N"], ["56000001", "5600", "COOCEC, compte à vue", 4_000_000, 0, "O"], ["33000001", "330", "Épargne des membres", 0, 8_000_000, "N"]]));
    expect([r.balances!.length, r.ecart, r.accord, r.etats, r.normes]).toEqual([3, { bilan: 4_000_000, gestion: 0, horsBilan: 0 }, false, null, null]);
    await expect(co.retirer(0, jour)).rejects.toThrow("introuvable");
    r = await co.retirer(r.balances!.find((z) => z.sigle === "KIN")!.id!, jour);
    expect([r.balances!.length, r.accord, r.etats !== null]).toEqual([2, true, true]);
    r = await co.etat({ au: "2026-10-31" });
    expect([r.balances!.length, r.etats]).toEqual([1, null]);
    // 6 bis. Hors bilan consolidé, normes sur une base consolidée (Instr. BCC 002, art. 2), états du rapport annuel (Instr. BCC 0011, art. 47) ; registre T237
    r = await co.etat(jour);
    const donnes = (e: { postes: { code: string; n: number }[] }) => e.postes.find((z) => z.code === "00")!.n;
    expect(donnes(r.etats!.horsBilan!)).toBe(donnes(await api.etatsFinanciers.horsBilan(q)) + 2_000_000);
    const seules = await api.normes.etat({ date: "2026-11-05" });
    const nc = Object.fromEntries(r.normes!.normes.map((z) => [z.code, z])), ns = Object.fromEntries(seules.normes.map((z) => [z.code, z]));
    // ressources stables et immobilisations : sur les livres de chaque institution, pas sur la base consolidée (Instr. BCC 002, art. 31 et 36 ; Instr. BCC 005, art. 4 ; T322)
    expect(["ressources" in nc, "immobilisations" in nc, "ressources" in ns, "immobilisations" in ns]).toEqual([false, false, true, true]);
    expect(["capital" in nc, r.normes!.depots]).toEqual([false, seules.depots + 30_000_000]);
    // liquidité : la caisse de l'affiliée s'ajoute ; les comptes que les deux institutions tiennent l'une chez l'autre sont retirés ; le compte LORI créditeur
    // de la faîtière (5622) ne vient pas en moins de ses disponibilités (Instr. BCC 002, art. 17 ; T319)
    expect([nc.liquidite!.numerateur, nc.liquidite!.denominateur]).toEqual([ns.liquidite!.numerateur + 25_000_000, ns.liquidite!.denominateur + 30_000_000]);
    // ce que la balance ne dit pas vient des fichiers : les apparentés s'additionnent, le plus gros risque est le plus gros de ceux déclarés, les positions de change s'additionnent
    expect([nc.apparentes!.numerateur, nc.division!.numerateur]).toEqual([ns.apparentes!.numerateur + 400_000, 900_000_000]);
    expect([nc.change_USD!.numerateur, nc.change_EUR!.numerateur]).toEqual([ns.change_USD!.numerateur - 150_000, 25_000]);
    expect([nc.correspondants!.numerateur, nc.connexes!.ratio]).toEqual([ns.correspondants!.numerateur, null]);
    // l'encaisse d'une affiliée assurée pèse 0 % au lieu de 20 % (art. 15)
    const avant = nc.solvabilite!.denominateur;
    r = await imp(fichier("BOL", "COOPEC Bolingo", bolingo, 5_000_000, "2026-11-05", { couverte: 25_000_000 }));
    expect(r.normes!.normes.find((z) => z.code === "solvabilite")!.denominateur).toBe(avant - 5_000_000);
    // art. 15 : dépôts de garantie sous convention de fusion déduits, avoirs chez une banque non congolaise à 100 % ; art. 29, al. 2 : le plus gros avoir déclaré (T318)
    const r2 = await imp(fichier("BOL", "COOPEC Bolingo", bolingo, 5_000_000, "2026-11-05", { couverte: 25_000_000, fusion: 2_000_000, etrangers: 4_000_000, corresp: 900_000_000 }));
    const n2 = Object.fromEntries(r2.normes!.normes.map((z) => [z.code, z]));
    expect([n2.solvabilite!.denominateur, n2.correspondants!.numerateur]).toEqual([avant - 5_000_000 - 2_000_000 + 3_000_000, 900_000_000]);
    // Conformité F3 (V044-6) : les crédits sur ressources affectées s'additionnent et sortent des risques du 5° ; le plus gros risque du 6° est celui que chaque
    // institution déclare sans eux ; l'art. 29 garde le plus gros risque entier (loi 002/2002, art. 60, al. 2)
    expect(nc.division_depots!.numerateur).toBe(900_000_000);
    const n3 = Object.fromEntries((await imp(fichier("BOL", "COOPEC Bolingo", bolingo, 5_000_000, "2026-11-05", { ...plus, change: [], affectees: 5_000_000, plusGrosHors: 1_000_000 })))
      .normes!.normes.map((z) => [z.code, z]));
    expect([n3.risques!.numerateur, n3.division!.numerateur, n3.division_depots!.numerateur]).toEqual([nc.risques!.numerateur - 5_000_000, 900_000_000,
      Math.max(1_000_000, ns.division_depots!.numerateur)]);
    for (const b of _etat().consolidationBalances ?? []) { delete b.memo!.affectees; delete b.memo!.plusGrosHorsAffectees; }   // balance enregistrée avant la version 4
    const n4 = Object.fromEntries((await co.etat(jour)).normes!.normes.map((z) => [z.code, z]));
    expect([n4.risques!.numerateur, n4.division_depots!.numerateur]).toEqual([nc.risques!.numerateur, 900_000_000]);
    // Reprise C1 (T392) : une balance enregistrée avant la version 3 n'a pas le plus gros avoir chez un correspondant ; il se lit sur ses lignes 53 et 56 hors réseau
    for (const b of _etat().consolidationBalances ?? []) b.lignes.push({ compte: "56010001", pcci: "5601", libelle: "Rawbank", debit: 950_000_000, credit: 0, reseau: false });
    expect((await co.etat(jour)).normes!.normes.find((z) => z.code === "correspondants")!.numerateur).toBe(nc.correspondants!.numerateur);   // version 3 : le memo déclaré
    for (const b of _etat().consolidationBalances ?? []) { delete b.memo!.correspondant; delete b.memo!.depotsFusion; delete b.memo!.avoirsEtrangers; }   // version 2
    expect((await co.etat(jour)).normes!.normes.find((z) => z.code === "correspondants")!.numerateur).toBe(950_000_000);
    const ra = r.rapport!;
    expect(ra.depots.map((z) => z.libelle)).toEqual(["Epargnes et comptes ordinaires", "Comptes sur livrets", "Dépôts à terme", "Dépôts à régime spécial", "Autres comptes de la clientèle ou des membres", "TOTAL"]);
    expect(ra.credits.map((z) => z.libelle)).toEqual(["Crédits à long terme", "Crédits à moyen terme", "Crédits à court terme", "Créances litigieuses ou en retard", "TOTAL"]);
    expect(ra.placements.map((z) => z.libelle)).toEqual(["Comptes NOSTRI et prêts à terme", "Titres à court terme", "Titres de participation", "TOTAL"]);
    for (const etat of [ra.depots, ra.credits, ra.placements]) {
      for (const k of ["debut", "fin", "interets"] as const) expect(etat.at(-1)![k]).toBe(etat.slice(0, -1).reduce((t, z) => t + z[k], 0));
      for (const z of etat) { const den = z.debut + z.fin; expect([z.moyen, z.taux]).toEqual([Math.floor(den / 2), den > 0 ? Math.floor(z.interets / den * 20000 + 0.5) / 100 : null]); }
    }
    expect([ra.depots.at(-1)!.fin, ra.placements[0]!.interets]).toEqual([seules.depots, 3_000_000]);     // les dépôts des membres ; les intérêts reçus de l'affiliée (compte 704)
    // 6 ter. Cotisations des assujettis (Instr. BCC 0011, art. 29, 31 et 37) : à la fin de l'exercice seulement
    expect(r.cotisations).toBeNull();
    // V030-3 : la dotation du fonds de sécurité se lit au 172, sans le 1720, fonds de garantie « Décès » (Instr. BCC 0011, art. 28 et 31 ; T369)
    await api.comptes.enregistrer({ parent: "172", suite: "10001", libelle: "Fonds de sécurité du réseau", ouvert: true, saisissable: true });
    const jf = _etat().journees.find((x) => x.id === j.id)!;
    jf.statut = "ouverte";
    _poster({ journal: "OD", journeeId: j.id, libelle: "Fonds de garantie", piece: "ESSAI-172", saisiPar: 1, validePar: 2, lignes: [{ compte: "570", sens: "D", devise: "CDF", montant: 550, montantCdf: 550 },
      { compte: "1720", sens: "C", devise: "CDF", montant: 400, montantCdf: 400 }, { compte: "17210001", sens: "C", devise: "CDF", montant: 150, montantCdf: 150 }] });
    jf.statut = "fermee";
    const fin = { au: "2026-12-31" };
    const bol31 = fichier("BOL", "COOPEC Bolingo", [["57000001", "570", "Caisse", 6_000_000, 0, "N"], ["32000001", "320", "Crédits de trésorerie", 20_000_000, 0, "N"],
      ["38000001", "380", "Provisions sur créances en retard", 0, 1_000_000, "N"], ["56000001", "5600", "COOCEC, compte à vue", 10_000_000, 0, "O"], ["33000001", "330", "Épargne des membres", 0, 38_000_000, "N"],
      ["60410001", "6041", "Intérêts payés à la COOCEC", 3_000_000, 0, "O"]], -3_000_000, "2026-12-31", { productif: 12_000_000 });
    r = await imp(bol31, fin);
    const cot = r.cotisations!, actif = r.etats!.bilan.totalActif.n;
    expect([cot.exercice, cot.echeance, cot.securite, cot.generale]).toEqual([2026, "2027-06-30", 190_000, 720_000]);
    // 1 % de l'encours de crédit net (20 000 000 moins 1 000 000 de provisions) ; 6 % de l'actif productif moyen
    expect(cot.lignes).toEqual([{ sigle: "BOL", denomination: "COOPEC Bolingo", encoursNet: 19_000_000, securite: 190_000, actifProductif: 12_000_000, generale: 720_000 }]);
    expect(cot.fonds).toEqual({ dotation: 150, actifReseau: actif, plafond: Math.floor((actif + 5) / 10), obligatoire: true });
    // l'actif productif moyen de l'institution : moyenne des douze fins de mois de l'exercice (art. 37) ; ici, deux fins de mois portent les soldes de novembre
    const lg31 = (await co.exporter(fin)).contenu.split("\r\n"), t31 = lg31.indexOf("Compte;PCCI;Libellé;Débit;Crédit;Réseau");
    const productif = lg31.slice(t31 + 1, -2).map((l) => l.split(";")).filter((c) => ["30", "31", "32", "530", "560"].some((x) => c[0]!.startsWith(x)))
      .reduce((t, c) => t + Math.max(Math.round(Number(c[3]) * 100) - Math.round(Number(c[4]) * 100), 0), 0);
    expect(lg31[9]).toBe(`Actif productif moyen;${dec(Math.floor((2 * productif + 6) / 12))}`);
    // Sans le droit des États financiers, ni lecture ni import
    await connecter("engalula");
    await expect(co.importer({ ...jour, contenu: bol })).rejects.toThrow("Droit manquant");
  });

  it("livre d'inventaire (PCCI § 3.3 ; registre T244) : bilan, résultat, comptes de bilan au 31 décembre, immobilisations ; numéroté à chaque établissement", async () => {
    const { j, s } = await journeeOuverte();
    await connecter("jpmukendi");
    const profils = Object.fromEntries((await adm.droits.lire()).profils.map((p) => [p.nom, p.id]));
    await adm.droits.enregistrer(profils["AGENT DE CRÉDIT"]!, { droits: [...new Set([...(await adm.droits.lire(profils["AGENT DE CRÉDIT"]!)).octroyes, "S114"])] });
    await connecter("plumbala");
    const od = (await api.operationsCompta.lire()).journaux.find((x) => x.code === "OD")!.id, base = { journalId: od, periode: "11/2026", jour: 5, libelle: "Loyer du siège" };
    let e = null;
    for (const [compte, sens, m] of [["64000000", "debit", 300000], ["46100000", "credit", 300000]] as const) e = await api.operationsCompta.ecritureAjouter({ ...base, compte, [sens]: m });
    await viserValider(e!.id!);
    await comptabiliserJournee(j.id, s.id);
    await connecter("plumbala");
    await expect(api.etatsFinanciers.livreInventaire({ exercice: 1990 })).rejects.toThrow("Exercice inconnu");
    const li = await api.etatsFinanciers.livreInventaire({ exercice: 2026 });
    expect([li.exercice, li.du, li.au, li.cloture, li.bilan.equilibre]).toEqual([2026, "2026-01-01", "2026-12-31", false, true]);
    expect((await api.etatsFinanciers.livreInventaire({ exercice: 2026 })).edition.numero).toBe(li.edition.numero + 1);
    expect(li.comptes).toContainEqual({ compte: "46100000", intitule: "Créditeurs divers", debit: 0, credit: 300000 });
    const net = li.resultat.lignes.at(-1)!.n;
    expect(li.comptes.reduce((t, c) => t + c.debit - c.credit, 0)).toBe(net);   // le résultat de l'exercice ferme l'inventaire des comptes
    await connecter("engalula");
    await expect(api.etatsFinanciers.livreInventaire({ exercice: 2026 })).rejects.toThrow("Droit manquant");
  });

  it("états financiers (S122, p. 140 et 141 ; PCCI chap. 14) et indicateurs financiers (S123 ; Instr. BCC 004)", async () => {
    const { j, s } = await journeeOuverte();
    await connecter("jpmukendi");
    const profils = Object.fromEntries((await adm.droits.lire()).profils.map((p) => [p.nom, p.id]));
    await adm.droits.enregistrer(profils["AGENT DE CRÉDIT"]!, { droits: [...new Set([...(await adm.droits.lire(profils["AGENT DE CRÉDIT"]!)).octroyes, "S114"])] });
    await connecter("plumbala");
    const od = (await api.operationsCompta.lire()).journaux.find((x) => x.code === "OD")!.id, base = { journalId: od, periode: "11/2026", jour: 5, libelle: "Loyer du siège" };
    let e = null;
    for (const [compte, sens, m] of [["64000000", "debit", 300000], ["46100000", "credit", 300000]] as const) e = await api.operationsCompta.ecritureAjouter({ ...base, compte, [sens]: m });
    await viserValider(e!.id!);
    await connecter("plumbala");
    const q = { du: "2026-01-01", au: "2026-11-05", exercice: 2026 };
    const ctx = await api.etatsFinanciers.contexte();
    expect(ctx.annexes.map((a) => a.code)).toEqual(["emplois", "flux", "credits", "depots", "avoirs", "monnaies", "emprunts", "engagements-normaux", "engagements-litigieux", "engagements-recus", "hors-bilan-litigieux", "agr", "balance-agee-nature", "durees-initiales", "durees-residuelles", "pertes-prets", "risques-generaux", "parties-liees", "agents-economiques", "rapport-activites", "pilier-3"]);
    for (const annexe of ["engagements-normaux", "hors-bilan-litigieux", "agr", "balance-agee-nature"]) {   // B7 : Instr. BCC 009, art. 1er
      const x = await api.etatsFinanciers.annexe({ exercice: "2026", du: "2026-01-01", au: "2026-11-05", annexe });
      expect(x.forme).toBe(annexe === "agr" || annexe === "balance-agee-nature" ? "tableau" : "ventilation");
    }
    const autres = (x: Awaited<ReturnType<typeof api.etatsFinanciers.bilan>>) => x.passif.find((y) => y.libelle === "Autres passifs")!;
    const avant = await api.etatsFinanciers.bilan(q);
    await comptabiliserJournee(j.id, s.id);
    await connecter("plumbala");
    const b = await api.etatsFinanciers.bilan(q);
    expect([b.equilibre, b.totalActif.n === b.totalPassif.n, b.totalActif.n > 0, b.nonRattaches]).toEqual([true, true, true, []]);
    expect([b.actif.map((x) => x.code), b.passif.map((x) => x.code)]).toEqual([["1", "2", "3", "4", "5", "6", "7", "8"], Array.from({ length: 14 }, (_, i) => String(i + 1))]);
    expect(autres(b).comptes).toContainEqual({ compte: "46100000", intitule: "Créditeurs divers", n: 300000, n1: 0 });
    expect(autres(b).n - autres(avant).n).toBe(300000);   // la journée pas encore comptabilisée ne comptait pas (T13)
    const m = await api.etatsFinanciers.bilan({ ...q, type: "masses" });   // Par masses (registre S122-14) : quatre masses, total identique
    expect([m.actif.length, m.passif.length, m.equilibre, m.totalActif.n]).toEqual([4, 4, true, b.totalActif.n]);
    expect(m.actif.concat(m.passif).every((x) => x.comptes.every((c) => c.n !== 0 || c.n1 !== 0))).toBe(true);
    expect(m.actif[0]!.comptes.find((c) => c.compte === "57")?.intitule).toBe("Caisse");
    expect(ctx.typesResultat.map((x) => x.code)).toEqual(["developpe", "modele"]);
    const r = await api.etatsFinanciers.resultat({ ...q, sansVidage: true });
    expect([r.lignes.length, r.lignes[8]!.libelle, r.lignes.at(-1)!.libelle]).toEqual([25, "Produit Net Financier", "Résultat net de l'exercice"]);
    const charges = r.lignes.find((x) => x.libelle === "Charges générales d'exploitation")!;
    expect(charges.comptes.map((c) => [c.compte, c.n])).toContainEqual(["64000000", 300000]);
    const formation = b.passif.at(-1)!.comptes.find((c) => c.intitule.startsWith("Résultat en formation"))?.n ?? 0;
    expect([r.lignes.at(-1)!.n, r.nonRattaches]).toEqual([formation, []]);
    const signe = (x: (typeof r.lignes)[number]) => (x.signe === "+" ? x.n : -x.n), somme = (a: number, z: number) => r.lignes.slice(a, z).reduce((t, x) => t + signe(x), 0);
    expect([r.lignes[8]!.n, r.lignes[13]!.n, r.lignes[18]!.n]).toEqual([somme(0, 8), somme(0, 8) + somme(9, 13), somme(0, 8) + somme(9, 13) + somme(14, 18)]);
    // la subvention d'exploitation (76) est au résultat exceptionnel, après le résultat courant (PCCI, classe 8 ; registre S122-6)
    expect(r.lignes.slice(19, 23).map((x) => x.libelle)).toEqual(["Subvention d'exploitation", "Produits exceptionnels", "Pertes exceptionnelles", "Résultat exceptionnel"]);
    const h = await api.etatsFinanciers.horsBilan(q);
    expect([h.postes.map((x) => x.code), h.postes[0]!.lignes.map((l) => l.libelle)]).toEqual([["00", "01", "04", "06"], ["Engagements de financement", "Engagements de garanties"]]);
    const fl = await api.etatsFinanciers.annexe({ ...q, annexe: "flux" });
    if (fl.forme !== "flux") throw new Error("forme");
    const liquidites = b.actif[0]!.comptes.filter((x) => /^(56|57|59)/.test(x.compte)).reduce((t, x) => t + x.n, 0) - b.passif[0]!.comptes.filter((x) => /^(56|59)/.test(x.compte)).reduce((t, x) => t + x.n, 0);
    expect([fl.controle, fl.lignes[0]!.titre, fl.lignes.at(-1)!.n]).toEqual([true, true, liquidites]);
    const em = await api.etatsFinanciers.annexe({ ...q, annexe: "emplois" });
    if (em.forme !== "emplois") throw new Error("forme");
    expect([em.emplois === em.ressources, em.lignes.length]).toEqual([true, 22]);
    const mo = await api.etatsFinanciers.annexe({ ...q, annexe: "monnaies" });
    if (mo.forme !== "monnaies") throw new Error("forme");
    const anterieurs = b.passif.at(-2)!.comptes.filter((c) => !c.compte).reduce((t, c) => t + c.n, 0);
    expect(mo.lignes.reduce((t, x) => t + x.positionCdf, 0)).toBe(formation + anterieurs);   // avoirs moins engagements : le résultat pas encore viré
    const dep = await api.etatsFinanciers.annexe({ ...q, annexe: "depots" });
    if (dep.forme !== "ventilation") throw new Error("forme");
    expect(dep.n).toBe(b.passif[1]!.comptes.reduce((t, x) => t + x.n, 0) - b.actif[1]!.comptes.filter((x) => /^3[3-7]/.test(x.compte)).reduce((t, x) => t + x.n, 0));
    await expect(api.etatsFinanciers.annexe(q)).rejects.toThrow("Annexe");
    await expect(api.etatsFinanciers.bilan({ ...q, du: "2025-12-01" })).rejects.toThrow("exercice 2026");
    const ind = await api.etatsFinanciers.indicateurs({ exercice: 2026, indicateur: "mensuel", mois: 11 });
    expect([ind.du, ind.au, ind.lignes.length, ind.lignes[0]!.v[1]]).toEqual(["2026-11-01", "2026-11-30", 11, "Portefeuille à Risque"]);
    expect((await api.etatsFinanciers.indicateurs({ exercice: 2026, indicateur: "annuel" })).du).toBe("2026-01-01");
    await expect(api.etatsFinanciers.indicateurs({ exercice: 2026 })).rejects.toThrow("Mois");
    await connecter("engalula");
    await expect(api.etatsFinanciers.bilan(q)).rejects.toThrow("Droit manquant");
  });
  it("intérêts des DAV (S128 ; PCCI, compte 61 ; registre T339) : compte sur livret (332) au 611, épargne (330) au 610", async () => {
    await connecter("jpmukendi");
    await api.journees.ouvrir("2026-11-30");
    const E0 = _etat();
    const eav = E0.produits.find((p) => p.code === "EAV-CDF")!; eav.calculerInteret = true; eav.tauxInteret = "12";
    E0.comptes.find((c) => c.id === 2)!.pcci = "332";
    const solde = (n: string) => E0.ecritures.flatMap((e) => e.lignes).filter((x) => x.compte.startsWith(n)).reduce((t, x) => t + (x.sens === "D" ? x.montant : -x.montant), 0);
    await connecter("plumbala");
    const q = { exercice: 2026, mois: 11 };
    const a = (await api.finPeriode.apercuInteretsDav(q)).lignes.filter((x) => x.etat === "À servir");
    const livret = a.find((x) => x.compteId === 2)!, autres = a.filter((x) => x.compteId !== 2);
    expect([livret.interet > 0, autres.length > 0]).toEqual([true, true]);
    await api.finPeriode.passerInteretsDav(q);
    expect([solde("611"), solde("610")]).toEqual([livret.interet, autres.reduce((t, x) => t + x.interet, 0)]);
    await expect(api.finPeriode.passerInteretsDav(q)).rejects.toThrow("Aucun intérêt à servir");
  });

  it("calculs (S128) et clôtures (S127) : frais de tenue, intérêts courus des DAT, clôture du mois et de l'exercice, comme le serveur", async () => {
    const { j, s } = await journeeOuverte();
    await connecter("jpmukendi");
    const E0 = _etat();
    const eav = E0.produits.find((p) => p.code === "EAV-CDF")!; eav.tenueCompte = true;
    E0.tiers.find((t) => t.id === 1)!.sousTypeClient = "Homme";
    await connecter("plumbala");
    const q = { exercice: 2026, mois: 11 };
    await expect(api.finPeriode.apercuTenue(q)).rejects.toThrow("Paramétrage > Frais");
    await connecter("jpmukendi");
    const f = await api.parametrage.creerFrais({ typeOperation: "TENUE_COMPTE", libelle: "Tenue de compte", fondement: "autorisation_bcc", autorisationBcc: "BCC/2026/001" });
    await expect(api.parametrage.parametrerOperation({ fraisId: f.id, nature: "Taux", valeur: 100, compte: "72000000", sousTypes: ["Personne physique"] })).rejects.toThrow("Montant");
    await api.parametrage.parametrerOperation({ fraisId: f.id, nature: "Montant", valeur: 50000, compte: "72000000", sousTypes: ["Personne physique"] });
    await connecter("plumbala");
    const a = await api.finPeriode.apercuTenue(q);
    const kal = a.lignes.find((x) => x.client.startsWith("KALALA") || x.etat === "À prélever");
    expect(kal?.etat).toBe("À prélever");
    const solde720 = () => E0.ecritures.flatMap((e) => e.lignes).filter((x) => x.compte.startsWith("720")).reduce((t, x) => t + (x.sens === "C" ? x.montant : -x.montant), 0);
    const aPrelever = a.lignes.filter((x) => x.etat === "À prélever").length;   // frais par nature du membre : toutes les personnes physiques (plan d'allègement, point 2.2)
    expect((await api.finPeriode.passerTenue(q)).passes).toBe(aPrelever);
    expect(solde720()).toBe(50000 * aPrelever);
    await expect(api.finPeriode.passerTenue(q)).rejects.toThrow("Rien à prélever");
    await expect(api.finPeriode.apercuInteretsDav(q)).rejects.toThrow("pas fini");
    // DAT : 1 000 000 à 7,5 %, 92 jours = 18 904 d'intérêts courus, repris à la rupture
    await connecter("jpmukendi");
    await api.produitsEpargne.enregistrer({ numero: 6, code: "DAT", famille: "EPARGNE", libelle: "Dépôt à terme", devise: "CDF", soldeMinimum: 0, nbMaxComptes: 1,
      operer: true, depotCheque: false, caution: false, nantissement: false, calculerInteret: true, soldeNegatif: false, repartitionGroupe: false, actif: true, tauxNegociable: true });
    const pdat = (await api.produitsEpargne.lire()).produits.find((x) => x.code === "DAT")!;
    await api.parametrageEpargne.enregistrer({ onglet: "DAT", produitId: pdat.id, compteLie: "340" });
    await connecter("bkasongo");
    const g = (await api.depotsTerme.produits())[0]!;
    const cdat = await api.comptesEpargne.ouvrir({ cle: cle(), tiersId: 1, produitId: g.id });
    const em = (await api.tiers.comptes(1)).find((c) => c.devise === "CDF" && c.intitule !== "Dépôt à terme")!;
    const x = await api.depotsTerme.mettreEnPlace({ cle: cle(), produitId: g.id, tiersId: 1, compteEmetteurId: em.id, compteDatId: cdat.id, montant: 1000000, duree: 12, tauxInteret: "7,5",
      tauxPenalite: "2", aEcheance: true, dateDepot: "2026-08-05", observation: "", reconduction: false });
    await connecter("jpmukendi"); await api.depotsTerme.valider(x.id);
    await connecter("plumbala");
    const d = await api.finPeriode.apercuInteretsDat({});
    expect(d.lignes.map((l) => [l.couru, l.aPasser, l.compteCharge, l.compteDette])).toEqual([[18904, 18904, "6122", "349"]]);
    expect((await api.finPeriode.passerInteretsDat({})).passes).toBe(1);
    const solde349 = () => E0.ecritures.flatMap((e) => e.lignes).filter((y) => y.compte.startsWith("349")).reduce((t, y) => t + (y.sens === "C" ? y.montant : -y.montant), 0);
    expect(solde349()).toBe(18904);
    await expect(api.finPeriode.passerInteretsDat({})).rejects.toThrow("Aucun intérêt couru");
    await connecter("jpmukendi"); await api.depotsTerme.rompre(x.id, {});
    expect(solde349()).toBe(0);
    await connecter("plumbala");
    await expect(api.finPeriode.etatProvisions({ date: "2026-11-05" })).rejects.toThrow("Aucune balance âgée");
    // Clôture du mois : bloquée tant que novembre n'est pas fini et comptabilisé
    await expect(api.finPeriode.cloturerMois(q)).rejects.toThrow("Période terminée");
    await connecter("engalula");
    for (const dv of ["CDF", "USD"] as const) await api.caisses.saisirBilletage(s.id, dv, await api.caisses.theorique(s.id, dv));
    await connecter("jpmukendi");
    for (const b of await api.caisses.aValider()) await api.caisses.validerBilletage(b.id);
    await connecter("plumbala"); await api.comptabilisation.comptabiliser(j.id);
    await connecter("jpmukendi");
    const j2 = await api.journees.ouvrir("2026-12-01");
    E0.coursListe.push({ id: 999, devise: "USD", jour: "2026-11-30", cours: 2900 } as (typeof E0.coursListe)[number]);
    await connecter("plumbala");
    const v = await api.finPeriode.apercuCloture(q);
    expect(v.mois!.controles.filter((c) => c.bloquant).every((c) => c.ok)).toBe(true);
    const r = await api.finPeriode.cloturerMois(q);
    expect(r.periodes.map((p) => p.cloture)).toEqual([...Array(11).fill(true), false]);
    await expect(api.finPeriode.cloturerMois(q)).rejects.toThrow("déjà clôturé");
    await expect(api.finPeriode.cloturerMois({ exercice: 2026, mois: 12 })).rejects.toThrow("Décembre");
    // Clôture de l'exercice : comptes de gestion soldés, résultat au 13
    await expect(api.finPeriode.cloturer({ exercice: 2026 })).rejects.toThrow("Période terminée");
    await api.comptabilisation.comptabiliser(j2.id);
    if (!E0.exercices.some((e) => e.annee === 2027)) E0.exercices.push({ annee: 2027, actif: false, ouvert: true, valide: false });
    else E0.exercices.find((e) => e.annee === 2027)!.ouvert = true;
    await connecter("jpmukendi"); await api.journees.ouvrir("2027-01-04");
    await connecter("plumbala");
    const net = (await api.finPeriode.apercuCloture({ exercice: 2026 })).soldes.find((x) => x.compte === "87")!.montant;
    const c = await api.finPeriode.cloturer({ exercice: 2026 });
    expect(c.ecritures).toBeGreaterThanOrEqual(2);
    const lignes2026 = E0.ecritures.filter((e) => (E0.journees.find((y) => y.id === e.journeeId)?.date ?? "").startsWith("2026")).flatMap((e) => e.lignes);
    expect(lignes2026.filter((l) => "678".includes(l.compte[0]!)).reduce((t, l) => t + (l.sens === "D" ? l.montantCdf : -l.montantCdf), 0)).toBe(0);
    expect(E0.ecritures.filter((e) => e.type === "vidage").flatMap((e) => e.lignes).filter((l) => l.compte.startsWith("130") || l.compte.startsWith("131"))
      .reduce((t, l) => t + (l.sens === "C" ? l.montantCdf : -l.montantCdf), 0)).toBe(net);
    expect(net).not.toBe(0);
    await expect(api.finPeriode.cloturer({ exercice: 2026 })).rejects.toThrow("déjà clôturé");
    const total = E0.ecritures.flatMap((e) => e.lignes).reduce((t, l) => t + (l.sens === "D" ? l.montantCdf : -l.montantCdf), 0);
    expect(total).toBe(0);
  });

  it("cessation d'activité : la liquidation est un seul exercice, en situations annuelles provisoires jusqu'à sa fin (PCCI § 2.2, al. 1 ; § 4.3.1, al. 2 ; registre T349)", async () => {
    const E = _etat();
    await connecter("jpmukendi");
    const j1 = await api.journees.ouvrir("2026-11-05");
    type Ecr = (typeof E.ecritures)[number];
    const gestion = (journeeId: number, produit: number, charge: number) => {
      const lignes: [string, string, string, number][] = [["Essai : produit", "461", "727", produit], ["Essai : charge", "640", "461", charge]];
      for (const [libelle, d, c, m] of lignes) {
        const e = { id: Math.max(0, ...E.ecritures.map((x) => x.id)) + 1, numero: `ESS-${E.ecritures.length}`, journal: "OD", evenement: "cloture_exercice", journeeId, libelle, piece: "",
          saisiPar: 1, validePar: 1, type: "normale", lignes: [{ compte: d, sens: "D", devise: "CDF", montant: m, montantCdf: m }, { compte: c, sens: "C", devise: "CDF", montant: m, montantCdf: m }] };
        E.ecritures.push(e as unknown as Ecr);
      }
    };
    const dateDe = (e: Ecr) => E.journees.find((x) => x.id === e.journeeId)?.date ?? "";
    const entre = (du: string, au: string, classes = "678") => E.ecritures.filter((e) => dateDe(e) >= du && dateDe(e) <= au).flatMap((e) => e.lignes)
      .filter((l) => classes.includes(l.compte[0]!)).reduce((t, l) => t + (l.sens === "D" ? l.montantCdf : -l.montantCdf), 0);
    const r13 = () => E.ecritures.filter((e) => e.type === "vidage").flatMap((e) => e.lignes).filter((l) => l.compte.startsWith("130") || l.compte.startsWith("131"))
      .reduce((t, l) => t + (l.sens === "C" ? l.montantCdf : -l.montantCdf), 0);
    // Cessation d'activité le : au plus tard à la journée ouverte, par le profil d'Exercices (S11)
    await expect(api.exercices.enregistrer({ annee: "", lignes: [], cessationLe: "2026-11-06" })).rejects.toThrow("au plus tard le 05/11/2026");
    await connecter("engalula");
    await expect(api.exercices.enregistrer({ annee: "", lignes: [], cessationLe: "2026-11-05" })).rejects.toThrow();
    await connecter("jpmukendi");
    expect((await api.exercices.enregistrer({ annee: "", lignes: [], cessationLe: "2026-11-05" })).cessationLe).toBe("2026-11-05");
    gestion(j1.id, 500000, 200000);
    await connecter("plumbala"); await api.comptabilisation.comptabiliser(j1.id);
    await connecter("jpmukendi");
    const j2 = await api.journees.ouvrir("2026-11-06");
    gestion(j2.id, 300000, 100000);
    await connecter("plumbala"); await api.comptabilisation.comptabiliser(j2.id);
    await connecter("jpmukendi");
    if (!E.exercices.some((e) => e.annee === 2027)) await api.exercices.enregistrer({ annee: "2027", lignes: [] });
    if (!E.journauxDetail.some((x) => x.annee === 2027)) await api.exercices.ouvrir(2027);
    const j3 = await api.journees.ouvrir("2027-01-05");
    await connecter("plumbala");
    // L'exercice de la cessation va du 1er janvier au 05/11/2026 ; la liquidation commence le lendemain (PCCI § 4.3.1, al. 2)
    let v = await api.finPeriode.apercuCloture({ exercice: 2026 });
    const net = v.soldes.find((x) => x.compte === "87")!.montant;
    expect([v.liquidation, v.provisoire, net]).toEqual([true, false, -entre("2026-01-01", "2026-11-05", "67")]);
    expect(net).not.toBe(0);
    await expect(api.etatsCompta.balance({ du: "2026-01-01", au: "2026-12-31", exercice: 2026 })).rejects.toThrow("au plus tôt le 06/11/2026");
    await api.etatsCompta.balance({ du: "2026-01-01", au: "2026-11-05", exercice: 2026 });
    await api.finPeriode.cloturer({ exercice: 2026 });
    // Les écritures de clôture soldent la gestion jusqu'à la cessation, à la journée du 05/11 ; la liquidation reste ouverte (situation provisoire)
    expect([entre("2026-01-01", "2026-11-05"), r13(), entre("2026-11-06", "2026-12-31", "67")]).toEqual([0, net, 100000 - 300000]);
    expect(E.ecritures.filter((e) => e.type === "vidage").every((e) => dateDe(e) === "2026-11-05")).toBe(true);
    await connecter("jpmukendi");
    await expect(api.exercices.enregistrer({ annee: "", lignes: [], cessationLe: "2026-11-04" })).rejects.toThrow("clôturé");
    // Le livre d'inventaire de l'année de la cessation commence au début de la liquidation (PCCI § 2.2, al. 1 ; § 4.3.1, al. 2), comme le serveur
    await connecter("plumbala");
    const li = await api.etatsFinanciers.livreInventaire({ exercice: 2026 });
    expect([li.du, li.au]).toEqual(["2026-11-06", "2026-12-31"]);
    expect((await api.etatsFinanciers.contexte()).cessationLe).toBe("2026-11-05");
    // L'année suivante : la liquidation continue, un seul exercice depuis le 06/11/2026
    gestion(j3.id, 50000, 400000);
    await connecter("plumbala"); await api.comptabilisation.comptabiliser(j3.id);
    // Balance et grand livre de la liquidation : les comptes de gestion depuis le 06/11/2026, même l'année suivante ; mêmes lignes des deux côtés (T349)
    const b = await api.etatsCompta.balance({ du: "2026-11-06", au: "2027-01-05", exercice: 2027, type: "8" });
    const mv = (n: string) => b.lignes.filter((x) => x.compte.startsWith(n)).reduce((t, x) => [t[0]! + x.mouvementDebit, t[1]! + x.mouvementCredit], [0, 0]);
    expect([b.equilibree, mv("727"), mv("640")]).toEqual([true, [0, 300000 + 50000], [100000 + 400000, 0]]);
    const gl = await api.etatsCompta.grandLivre({ du: "2026-11-06", au: "2027-01-05", exercice: 2027 });
    expect([gl.totalDebit === gl.totalCredit, gl.comptes.filter((c) => c.compte.startsWith("727")).flatMap((c) => c.lignes).map((l) => l.date)]).toEqual([true, ["2026-11-06", "2027-01-05"]]);
    expect((await api.etatsFinanciers.livreInventaire({ exercice: 2027 })).du).toBe("2026-11-06");
    v = await api.finPeriode.apercuCloture({ exercice: 2027 });
    expect([v.liquidation, v.provisoire, v.soldes.find((x) => x.compte === "87")!.montant]).toEqual([true, true, (300000 - 100000) + (50000 - 400000)]);
    await expect(api.finPeriode.cloturer({ exercice: 2027 })).rejects.toThrow("Période terminée");
    await expect(api.finPeriode.cloturer({ exercice: 2027, finLiquidation: true, finLiquidationLe: "2026-12-31" })).rejects.toThrow("dans l'exercice 2027");
    await expect(api.finPeriode.cloturer({ exercice: 2027, finLiquidation: true, finLiquidationLe: "2027-01-04" })).rejects.toThrow("au plus tôt le 05/01/2027");
    const avant = r13();
    expect((await api.finPeriode.cloturer({ exercice: 2027, finLiquidation: true, finLiquidationLe: "2027-01-05" })).finLiquidationLe).toBe("2027-01-05");
    // Fin de la liquidation : un seul résultat pour toute la liquidation, au compte 13
    expect([entre("2026-11-06", "2027-01-05"), r13() - avant]).toEqual([0, (300000 - 100000) + (50000 - 400000)]);
    await connecter("jpmukendi");
    expect((await api.exercices.lire()).finLiquidationLe).toBe("2027-01-05");
    expect(E.ecritures.flatMap((e) => e.lignes).reduce((t, l) => t + (l.sens === "D" ? l.montantCdf : -l.montantCdf), 0)).toBe(0);
  });

  it("paie (S131 à S135, p. 269 à 278) : données de base, grilles et états, employé, rubriques, maquette, liste, retenues visées par une autre personne, comme le serveur", async () => {
    sansDonneesDemo();
    await journeeOuverte();
    await connecter("plumbala");
    const R = api.refPaie, id = (r: { lignes: Record<string, unknown>[] }, k: string, v: unknown) => r.lignes.find((x) => x[k] === v)!.id as number;
    const a = await R.enregistrer("categories", { libelle: "A" });
    expect([a.catalogue.slice(0, 3).map((x) => x.menu), a.catalogue[3]!.onglet]).toEqual([["Allocation", "Bârème d'imposition", "Catégorie Classe et Echelon"], "Classe"]);
    const cat = id(a, "libelle", "A"), cla = id(await R.enregistrer("classes", { libelle: "I" }), "libelle", "I"), ech = id(await R.enregistrer("echelons", { libelle: "1" }), "libelle", "1");
    await expect(R.enregistrer("categories", { libelle: "a" })).rejects.toThrow("existe déjà");
    expect((await R.enregistrer("grilles_salariales", { classeId: cla, categorieId: cat, echelonId: ech, salaire: "250000" })).lignes[0]!.affichage.categorieId).toBe("A");
    await expect(R.enregistrer("baremes", { min: "100", max: "10", taux: "3", montantTcs: "0" })).rejects.toThrow("Max");
    await expect(R.enregistrer("allocations", { nombrePersonne: "1", taux: "120", limiteAssurance: "0", montant: "0" })).rejects.toThrow("100 %");
    const fam = id(await R.enregistrer("grandes_familles", { libelle: "Salaire de base" }), "libelle", "Salaire de base");
    const gr = id(await R.enregistrer("grandes_rubriques", { code: "G01", libelle: "Salaire catégoriel", imposable: "Oui" }), "code", "G01");
    await expect(R.enregistrer("grandes_rubriques", { code: "G02", libelle: "X", imposable: "Peut-être" })).rejects.toThrow("inconnu");
    await R.enregistrer("types_heure_sup", { code: "HS1", libelle: "Heures de nuit", taux: "30", elementId: gr });
    const tg = id(await R.enregistrer("types_grille", { libelle: "Grille fiscale" }), "libelle", "Grille fiscale");
    await expect(R.enregistrer("types_retenue", { libelle: "Avance sur salaire" })).rejects.toThrow("Compte");
    const tr = id(await R.enregistrer("types_retenue", { libelle: "Avance sur salaire", compte: "42000000" }), "libelle", "Avance sur salaire");
    await expect(R.supprimer("classes", cla)).rejects.toThrow("Grille salariale");
    const gi = id(await api.refPaieStructure.enregistrer("grilles", { libelle: "IPR", typeGrilleId: tg }), "libelle", "IPR");
    await expect(R.supprimer("types_grille", tg)).rejects.toThrow("Gestion des grilles");
    const rub = id(await api.refPaieRubriques.enregistrer("rubriques", { familleId: fam, grandeRubriqueId: gr, code: "R100", libelle: "Salaire de base" }), "code", "R100");
    const E = { matricule: "EMP/001/26", sexe: "Féminin", civilite: "Madame", nom: "MUJINGA", prenoms: "Rose", dateNaissance: "1990-04-02", dateEmbauche: "2024-02-01",
      categorieId: cat, classeId: cla, echelonId: ech, salairePredefini: "Régime catégoriel", salaireBase: 250000, grilles: [gi], poste: "Caissière", fonction: "Guichet",
      typeContrat: "Contrat à durée déterminée", dateDebutContrat: "2024-02-01", dateFinContrat: "2026-01-31", personnesACharge: 1,
      personnes: [{ nom: "MUJINGA", prenoms: "Paul", dateNaissance: "2018-05-01", conjoint: false, employe: false, enfantPropre: true }] };
    await expect(api.paie.enregistrer({})).rejects.toThrow("Matricule");
    await expect(api.paie.enregistrer({ ...E, dateFinContrat: "2026-03-01" })).rejects.toThrow("art. 41");
    await expect(api.paie.enregistrer({ ...E, typeContrat: "Contrat à durée indéterminée" })).rejects.toThrow("art. 39");
    const e = await api.paie.enregistrer(E);
    expect([e.matricule, e.grilles, e.personnes.length, e.agenceId !== null]).toEqual(["EMP/001/26", [gi], 1, true]);
    await expect(api.paie.enregistrer({ ...E, matricule: "emp/001/26" })).rejects.toThrow("existe déjà");
    await api.paie.enregistrer({ ...E, typeContrat: "Contrat à durée indéterminée", dateFinContrat: "" }, e.id);
    expect((await api.paie.liste({ sexe: "Féminin" })).map((x) => [x.matricule, x.categorieSalariale, x.typeContrat])).toEqual([["EMP/001/26", "A - I - 1", "Contrat à durée indéterminée"]]);
    await connecter("engalula");
    await expect(api.paie.liste()).rejects.toThrow("Droit manquant");
    await connecter("plumbala");
    await expect(api.paie.ajouterMaquette({ employeId: e.id, rubriqueId: rub, montant: 250000 })).rejects.toThrow("Session");
    const m = await api.paie.ajouterMaquette({ employeId: e.id, rubriqueId: rub, montant: 250000, active: true, permanente: true });
    expect(m.map((x) => [x.rubrique, x.permanente, x.session])).toEqual([["R100 Salaire de base", true, ""]]);
    await expect(api.refPaieRubriques.supprimer("rubriques", rub)).rejects.toThrow("Maquette de paie");
    expect(await api.paie.retirerMaquette(m[0]!.id)).toEqual([]);
    await expect(api.paie.mettreEnPlace({ employeId: e.id, typeId: tr, session: "2026-11", montant: 300000 })).rejects.toThrow("Durée");
    const r = await api.paie.mettreEnPlace({ employeId: e.id, typeId: tr, session: "2026-11", montant: 300000, duree: 3 });
    expect([r.statut, r.mensualite]).toEqual(["saisie", 100000]);
    await expect(api.paie.viser(r.id)).rejects.toThrow("autre personne");
    await connecter("jpmukendi");
    expect((await api.paie.viser(r.id)).statut).toBe("visee");
    await expect(api.paie.viser(r.id)).rejects.toThrow("déjà visée");
  });

  it("calcul de la paie (registre T251 à T254) : CNSS, INPP, ONEM, IRPP, logement à 30 %, écriture au visa, supprimable avant le visa, comme le serveur", async () => {
    sansDonneesDemo();
    await journeeOuverte();
    await connecter("plumbala");
    const R = api.refPaie, id = (r: { lignes: Record<string, unknown>[] }, k: string, v: unknown) => r.lignes.find((x) => x[k] === v)!.id as number;
    const fam = id(await R.enregistrer("grandes_familles", { libelle: "Prime et indemnité" }), "libelle", "Prime et indemnité");
    const g: Record<string, number> = {};
    for (const [c, l, i] of [["G01", "Salaire catégoriel", "Oui"], ["G03", "Indemnité de logement", "Non"], ["G04", "Indemnité de transport", "Non"]] as const)
      g[c] = id(await R.enregistrer("grandes_rubriques", { code: c, libelle: l, imposable: i }), "code", c);
    const rub: Record<string, number> = {};
    for (const [c, gr, l] of [["HS", "G01", "Heures supplémentaires"], ["IL", "G03", "Indemnité de logement"], ["IT", "G04", "Indemnité de transport"]] as const)
      rub[c] = id(await api.refPaieRubriques.enregistrer("rubriques", { familleId: fam, grandeRubriqueId: g[gr], code: c, libelle: l }), "code", c);
    const tr = id(await R.enregistrer("types_retenue", { libelle: "Avance sur salaire", compte: "42000000" }), "libelle", "Avance sur salaire");
    const E = { matricule: "EMP/010/26", sexe: "Masculin", civilite: "Monsieur", nom: "KABEYA", prenoms: "Jean", dateNaissance: "1985-03-02", dateEmbauche: "2024-01-02",
      salaireBase: 2000000, personnesACharge: 2, typeContrat: "Contrat à durée indéterminée", dateDebutContrat: "2024-01-02", fonction: "Comptable" };
    await expect(api.paie.enregistrer({ ...E, typeEmploye: "Cadre" })).rejects.toThrow("Type d'employé inconnu");
    const e = await api.paie.enregistrer(E);
    for (const [code, montant, session] of [["IL", 800000, ""], ["IT", 100000, ""], ["HS", 150000, "2026-11"]] as const)
      await api.paie.ajouterMaquette({ employeId: e.id, rubriqueId: rub[code], montant, active: true, permanente: !session, session });
    const r = await api.paie.mettreEnPlace({ employeId: e.id, typeId: tr, session: "2026-10", montant: 300000, duree: 3 });
    await connecter("jpmukendi"); await api.paie.viser(r.id); await connecter("plumbala");
    await expect(api.calculPaie.lire("2025-12")).rejects.toThrow("2026-01");
    await expect(api.calculPaie.lire("2099-12")).rejects.toThrow("mois en cours");
    await expect(api.calculPaie.enregistrer({ session: "2026-12" })).rejects.toThrow("journée ouverte");
    await expect(api.calculPaie.lire("2026-11")).rejects.toThrow("Type d'employé");
    await api.paie.enregistrer({ ...E, typeEmploye: "Agent de catégorie" }, e.id);
    const p = await api.calculPaie.lire("2026-11"), b = p.bulletins[0]!;
    expect([b.brut, b.remuneration, b.cnss, b.imposable, b.irpp, b.retenues.map((x) => x.montant), b.net]).toEqual([3050000, 2150000, 107500, 2197000, 354900, [100000], 2487600]);
    expect([b.employeur.cnss.map((x) => x.montant), b.employeur.inpp, b.employeur.onem, p.tauxInpp]).toEqual([[107500, 139750, 32250], 75250, 10750, 3.5]);
    expect([p.enregistree, p.totaux.net]).toEqual([null, 2487600]);
    const o = await api.calculPaie.enregistrer({ session: "2026-11" });
    expect(o.enregistree!.statut).toBe("saisie");
    await expect(api.calculPaie.enregistrer({ session: "2026-11" })).rejects.toThrow("déjà enregistrée");
    const oc = _etat().operationsCompta.find((x) => x.id === o.enregistree!.operationId)!;
    const tri = (l: [string, string, number][]) => [...l].sort((a, b) => `${a[0]}${a[1]}`.localeCompare(`${b[0]}${b[1]}`));
    expect(tri(oc.lignes.map((x) => [x.compte!, x.sens!, x.montant / 100]))).toEqual(tri([["6502", "D", 2150000], ["6522", "D", 900000], ["6512", "D", 279500 + 75250 + 10750],
      ["421", "C", 2487600], ["461", "C", 107500 + 279500 + 75250 + 10750], ["433", "C", 354900], ["42000000", "C", 100000]]));
    expect([oc.montant, oc.statut, oc.periode]).toEqual([341550000, "saisie", "11/2026"]);   // francs de la paie, centimes au grand livre
    await api.paie.ajouterMaquette({ employeId: e.id, rubriqueId: rub.HS!, montant: 10000, active: true, session: "2026-10" });
    expect((await api.calculPaie.lire("2026-11")).bulletins[0]!.net).toBe(2487600);
    expect((await api.calculPaie.supprimer("2026-11")).enregistree).toBeNull();
    const o2 = await api.calculPaie.enregistrer({ session: "2026-11" });
    await connecter("jpmukendi"); await api.operationsCompta.viser(o2.enregistree!.operationId); await connecter("plumbala");
    await expect(api.calculPaie.supprimer("2026-11")).rejects.toThrow("déjà visée");
  });

  it("immobilisations (S136 à S140, chap. 7) : données de base, bien, affectation, transferts, libération, amortissement, inventaire, sortie, rapports, comme le serveur", async () => {
    sansDonneesDemo();
    await journeeOuverte();
    await connecter("plumbala");
    const R = api.refImmo, id = (r: { lignes: Record<string, unknown>[] }, k: string, v: unknown) => r.lignes.find((x) => x[k] === v)!.id as number;
    const ty = id(await R.enregistrer("types", { code: "CORP", libelle: "Immobilisation corporelle" }), "code", "CORP");
    await expect(R.enregistrer("utilisations", { code: "ENT", libelle: "ENTREPRISE", tvaApplicable: true })).rejects.toThrow("T.V.A");
    const ut = id(await R.enregistrer("utilisations", { code: "ENT", libelle: "ENTREPRISE", tvaApplicable: true, tva: "16" }), "code", "ENT");
    await expect(R.enregistrer("coefficients", { coefficient: "2", de: "6", a: "5" })).rejects.toThrow("ans à");
    await R.enregistrer("coefficients", { coefficient: "2", de: "5", a: "6" });
    const cat = id(await R.enregistrer("categories", { code: "MAB", libelle: "MATERIEL DE BUREAU" }), "code", "MAB");
    const F = { code: "FAM1", typeId: ty, categorieId: cat, libelle: "Matériel de bureau", systeme: "Linéaire", dureeMin: "1", dureeMax: "10", periodicite: "Annuelle",
      compteAcquisition: "22000000", compteDotation: "68100000", compteAmortissement: "28100000", compteChargeVcn: "67300000" };
    await expect(R.enregistrer("familles", { ...F, dureeMin: "11" })).rejects.toThrow("Durée Max");
    await expect(R.enregistrer("familles", { ...F, compteAcquisition: "28100000" })).rejects.toThrow("classe 2, hors 28");   // PCCI : classe 2, compte 28, compte 68
    await expect(R.enregistrer("familles", { ...F, compteAmortissement: "22000000" })).rejects.toThrow("un compte 28");
    await expect(R.enregistrer("familles", { ...F, compteDotation: "64000000" })).rejects.toThrow("un compte 68");
    const fam = id(await R.enregistrer("familles", F), "code", "FAM1");
    const loc = id(await R.enregistrer("localisations", { code: "10.DG.01", libelle: "Bureau Directeur Général" }), "code", "10.DG.01");
    const loc2 = id(await R.enregistrer("localisations", { code: "10.DG.02", libelle: "Salle d'attente" }), "code", "10.DG.02");
    const B = { codification: "MAB-001", categorieId: cat, familleId: fam, libelle: "Ordinateur", dateAcquisition: "2026-07-01", dureeVie: 3, utilisationId: ut, localisationId: loc,
      dateMiseService: "2026-07-15", montantTtc: 1160000, amortissable: true, subventionne: false, autorisationBcc: "BCC/DSIF/2026/044" };
    await expect(api.immobilisations.enregistrer({})).rejects.toThrow("Codification");
    await expect(api.immobilisations.enregistrer({ ...B, montantTtc: 2500000, autorisationBcc: "" })).rejects.toThrow("Acquisition au-delà de 10 %");   // Instr. BCC 41, art. 33 : au-delà de 2 001 600 CDF (graine, registre T272)
    await expect(api.immobilisations.enregistrer({ ...B, dureeVie: 12 })).rejects.toThrow("entre 1 et 10");
    const b = await api.immobilisations.enregistrer(B);
    expect([b.tva, b.prixAcquisition, b.statut, b.numeroPiece]).toEqual([160000, 1000000, "LIBRE", ""]);   // aucune pièce sans écriture (registre S137-2)
    await expect(api.immobilisations.enregistrer({ ...B, codification: "mab-001" })).rejects.toThrow("existe déjà");
    expect((await api.immobilisations.tableau(b.id)).map((x) => [x.exercice, x.dotation])).toEqual([[2026, 166667], [2027, 333333], [2028, 333333], [2029, 166667]]);
    const E0 = { sexe: "Féminin", civilite: "Madame", prenoms: "X", dateNaissance: "1990-01-01", dateEmbauche: "2020-01-01" };
    const e1 = (await api.paie.enregistrer({ ...E0, matricule: "E1", nom: "MBUYI" })).id, e2 = (await api.paie.enregistrer({ ...E0, matricule: "E2", nom: "KASA" })).id;
    await expect(api.immobilisations.affecter({ employeId: e1, date: "2026-11-05T09:00", biens: [] })).rejects.toThrow("au moins un bien");
    expect((await api.immobilisations.affecter({ employeId: e1, date: "2026-11-05T09:00", biens: [b.id] }))[0]!.statut).toBe("AFFECTE");
    await expect(api.immobilisations.affecter({ employeId: e2, date: "2026-11-05T09:00", biens: [b.id] })).rejects.toThrow("déjà affecté");
    const x = await api.immobilisations.transfererBien({ bienId: b.id, employeId: e2, localisationId: loc2, date: "2026-11-05T10:00" });
    expect([x.detenteurId, x.localisationId]).toEqual([e2, loc2]);
    expect((await api.immobilisations.transfererEmploye({ ancienId: e2, nouveauId: e1, date: "2026-11-05T11:00", biens: [b.id] }))[0]!.detenteurId).toBe(e1);
    await expect(api.immobilisations.sortir({ type: "Mise au rebut", bienId: b.id, date: "2026-11-05" })).rejects.toThrow("libérer d'abord");
    expect((await api.immobilisations.liberer({ date: "2026-11-05T12:00", biens: [b.id] }))[0]!.statut).toBe("LIBRE");
    const solde = (c: string) => _etat().ecritures.flatMap((e) => e.lignes).filter((l) => l.compte.startsWith(c)).reduce((t, l) => t + (l.sens === "D" ? l.montant : -l.montant), 0);
    expect((await api.immobilisations.amortir({ par: "materiel", bienId: b.id, exercice: 2026 })).amortis).toBe(1);
    expect(solde("2810")).toBe(-166667 * 100);   // francs du module, centimes au grand livre
    await expect(api.immobilisations.amortir({ par: "lot", exercice: 2026 })).rejects.toThrow("Rien à amortir");
    await expect(api.immobilisations.enregistrer(B, b.id)).rejects.toThrow("ne se modifie plus");
    await expect(api.immobilisations.inventorier({ bienId: b.id, date: "2026-11-05" })).rejects.toThrow("État du bien");
    await api.immobilisations.inventorier({ bienId: b.id, etat: "Bon", date: "2026-11-05", observation: "RAS" });
    const so = await api.immobilisations.sortir({ type: "Mise au rebut", bienId: b.id, date: "2026-11-05", observation: "Hors service" });
    expect([so.statut, so.vnc, solde("2810"), solde("673")]).toEqual(["SORTI", 833333, 0, 833333 * 100]);
    await expect(api.immobilisations.sortir({ type: "Cession", bienId: b.id, date: "2026-11-05" })).rejects.toThrow("déjà sorti");
    // Cession (PCCI, classe 2 ; registre S139-5) : prix au compte qui le reçoit, plus-value au 774, moins-value au 674
    const A = { date: "2026-11-05", autorisationBcc: "BCC/DSIF/2026/051" };
    const b2 = await api.immobilisations.enregistrer({ ...B, codification: "MAB-002" }), b3 = await api.immobilisations.enregistrer({ ...B, codification: "MAB-003" });
    await expect(api.immobilisations.sortir({ ...A, type: "Cession", bienId: b2.id })).rejects.toThrow("Prix de cession");
    await expect(api.immobilisations.sortir({ ...A, type: "Cession", bienId: b2.id, prixCession: 120000000, compteContrepartie: "67300000" })).rejects.toThrow("classe 5");
    const c570 = solde("570"), c774 = solde("774"), c674 = solde("674");
    const s2 = await api.immobilisations.sortir({ ...A, type: "Cession", bienId: b2.id, prixCession: 120000000, compteContrepartie: "57000000" });   // 1 200 000 CDF saisis, en centimes
    expect([s2.prixCession, s2.resultatCession, solde("570") - c570, solde("774") - c774]).toEqual([1200000, 200000, 120000000, -20000000]);
    const s3 = await api.immobilisations.sortir({ ...A, type: "Cession", bienId: b3.id, prixCession: 0 });
    expect([s3.resultatCession, solde("674") - c674]).toEqual([-1000000, 100000000]);
    const q = { rechercher: "periode", du: "2026-01-01", au: "2026-12-31" };
    expect((await api.immobilisations.rapportBiens(q)).map((y) => y.codification)).toEqual(["MAB-001", "MAB-002", "MAB-003"]);
    expect((await api.immobilisations.rapportInventaires(q)).map((y) => y.etat)).toEqual(["Bon"]);
    expect((await api.immobilisations.suivi({ ...q, resultat: "transfert" })).length).toBe(2);
    expect((await api.immobilisations.simuler({ systeme: "Dégressif", coefficient: "2", dateAcquisition: "2026-01-01", duree: 5, montant: 1000000 })).map((y) => y.dotation))
      .toEqual([400000, 240000, 144000, 108000, 108000]);
    await connecter("engalula");
    await expect(api.immobilisations.liste()).rejects.toThrow("Droit manquant");
  });

  it("financement (S126), nouveau budget (S124), consultation, suivi et consommation (S125)", async () => {
    const { j, s } = await journeeOuverte();
    await connecter("jpmukendi");
    const profils = Object.fromEntries((await adm.droits.lire()).profils.map((p) => [p.nom, p.id]));
    await adm.droits.enregistrer(profils["AGENT DE CRÉDIT"]!, { droits: [...new Set([...(await adm.droits.lire(profils["AGENT DE CRÉDIT"]!)).octroyes, "S114"])] });
    // S19 : centre, type de budget, période, deux plans
    const id = (r: { lignes: Record<string, unknown>[] }, cle: string, v: unknown) => r.lignes.find((x) => x[cle] === v)!.id as number;
    const tcSer = id(await api.budget.lire("types_centre"), "code", "SER");
    const ce = id(await api.budget.enregistrer("centres", { code: "SIE", libelle: "Siège", typeId: tcSer }), "code", "SIE");
    const tb = id(await api.budget.enregistrer("types_budget", { code: "FONC", libelle: "Fonctionnement", paramCompte: "6*" }), "code", "FONC");
    const tp = id(await api.budget.enregistrer("types_periode", { code: "ANN", libelle: "Annuel", dureeMois: 12 }), "code", "ANN");
    const pe = id(await api.budget.enregistrer("periodes", { code: "A", libelle: "Année", typeId: tp, debut: "01/01", fin: "31/12" }), "code", "A");
    await api.budgets.creer({ annee: 2026, code: "B26", libelle: "Budget 2026" });
    const plans = await api.budget.enregistrer("plans", { annee: 2025, code: "B25", libelle: "Budget 2025" }), b26 = id(plans, "code", "B26"), b25 = id(plans, "code", "B25");
    // S126 : listes ; le bailleur rejoint le référentiel du budget (S19, plan d'allègement, point 9.4)
    await connecter("jpmukendi");
    const t = await api.refFinancement.enregistrer("types_financement", { code: "RES_AFFECT", libelle: "Ressources affectées" }), ta = t.lignes[0]!.id;
    expect([t.fiche.entete, t.catalogue.map((x) => x.menu)]).toEqual(["Types de lignes de financement", ["Lignes de financement", "Types de financement", "Bailleur"]]);
    await expect(api.refFinancement.enregistrer("types_financement", { code: "res_affect", libelle: "Autre" })).rejects.toThrow("existe déjà");
    const bid = (await api.refFinancement.enregistrer("bailleurs", { typeBailleur: "Institutions sans but lucratif", code: "B0000001", nom: "Fonds Exemple" })).lignes[0]!.id;
    await expect(api.refFinancement.enregistrer("bailleurs", { typeBailleur: "Autre", code: "B2", nom: "X" })).rejects.toThrow("inconnu");
    await api.refFinancement.enregistrer("lignes_financement", { libelle: "Fonds Exemple", montant: 0, typeId: ta });
    const lf = await api.refFinancement.enregistrer("lignes_financement", { libelle: "Fonds Exemple", montant: 0, typeId: ta });   // même libellé permis (capture p. 144)
    expect(lf.lignes.map((x) => x.affichage.typeId)).toEqual(["Ressources affectées", "Ressources affectées"]);
    await expect(api.refFinancement.supprimer("types_financement", ta)).rejects.toThrow("Lignes de financement");
    await connecter("jpmukendi");
    await api.budget.enregistrer("lignes", { numero: "L1", libelle: "Loyers", planId: b26, centreId: ce, bailleurId: bid });
    const lg = await api.budget.enregistrer("lignes", { numero: "L2", libelle: "Fournitures", planId: b26, centreId: ce }), l1 = id(lg, "numero", "L1"), l2 = id(lg, "numero", "L2");
    await expect(api.refFinancement.supprimer("bailleurs", bid)).rejects.toThrow("Ligne de plan budgétaire");
    await connecter("plumbala");
    // S124 : définir le budget
    const ctx = await api.budgets.contexte();
    expect([ctx.lignes.find((x) => x.numero === "L1")!.financement, ctx.plans[0]!.code]).toEqual(["Fonds Exemple", "B26"]);
    expect((await api.budgets.comptesDuType(tb)).every((c) => c.numero.startsWith("6"))).toBe(true);
    const base = { planId: b26, typeId: tb, periodeId: pe };
    await expect(api.budgets.ajouter(base)).rejects.toThrow("Ligne budgétaire");
    await expect(api.budgets.ajouter({ ...base, ligneId: l1, compte: "461", valeur: 100 })).rejects.toThrow("type de budget");
    await expect(api.budgets.ajouter({ ...base, ligneId: l1, compte: "640" })).rejects.toThrow("Valeur");
    await api.budgets.ajouter({ ...base, ligneId: l1, compte: "640", valeur: 1000000 });
    let v = await api.budgets.ajouter({ ...base, ligneId: l2, compte: "640", valeur: 500000 });
    expect([v.total, v.lignes.map((x) => [x.numero, x.financement, x.valeur])]).toEqual([1500000, [["L1", "Fonds Exemple", 1000000], ["L2", "", 500000]]]);
    await expect(api.budgets.ajouter({ ...base, ligneId: l1, compte: "640", valeur: 5 })).rejects.toThrow("déjà une valeur");
    v = await api.budgets.modifier(v.lignes[1]!.id, { valeur: 600000 });
    expect(v.total).toBe(1600000);
    // S125 : suivi ; une écriture saisie sur la ligne L1, une autre sans ligne
    const od = (await api.operationsCompta.lire()).journaux.find((x) => x.code === "OD")!.id;
    const ecriture = async (libelle: string, montant: number, ligne?: number) => { await connecter("plumbala"); let e = null;
      for (const [compte, sens] of [["64000000", "debit"], ["46100000", "credit"]] as const) e = await api.operationsCompta.ecritureAjouter({ journalId: od, periode: "11/2026", jour: 5, libelle, compte, [sens]: montant,
        ...(ligne && compte === "64000000" ? { typeBudgetId: tb, ligneBudgetId: ligne } : {}) });
      await viserValider(e!.id!); };
    await ecriture("Loyer", 300000, l1); await ecriture("Divers", 40000);
    await connecter("plumbala");
    expect((await api.budgets.suivi({ planId: b26, periodeId: pe })).realise).toBe(0);   // rien de définitif avant la comptabilisation (T13)
    await comptabiliserJournee(j.id, s.id);
    await connecter("plumbala");
    const su = await api.budgets.suivi({ planId: b26, periodeId: pe });
    expect(su.lignes.map((x) => [x.numero, x.prevu, x.realise, x.ecart, x.taux])).toEqual([["L1", 1000000, 300000, 700000, 30], ["L2", 600000, 0, 600000, 0]]);
    expect([su.nonAffectes, su.du, su.au]).toEqual([[{ compte: "640", realise: 40000 }], "2026-01-01", "2026-12-31"]);
    expect((await api.budgets.suivi({ planId: b26, periodeId: pe, mode: "financement" })).groupes.map((g) => [g.libelle, g.prevu, g.realise])).toEqual([["Fonds Exemple", 1000000, 300000], ["Sans bailleur", 600000, 0]]);
    expect((await api.budgets.suivi({ planId: b26, periodeId: pe, mode: "analytique" })).groupes.map((g) => [g.libelle, g.charges, g.resultat])).toEqual([["Siège", 300000, -300000]]);
    await expect(api.budgets.suivi({ planId: b26, periodeId: pe, dateFin: "2027-01-15" })).rejects.toThrow("Date fin");
    expect((await api.budgets.suivi({ planId: b26, periodeId: pe, dateFin: "2026-10-31" })).realise).toBe(0);
    const co = await api.budgets.consommation({ exercice: 2026, periodeId: pe });
    expect(co.lignes.map((x) => [x.centre, x.numero, x.prevu, x.consomme, x.disponible])).toEqual([["Siège", "L1", 1000000, 300000, 700000], ["Siège", "L2", 600000, 0, 600000]]);
    await expect(api.budgets.consommation({ periodeId: pe })).rejects.toThrow("Exercice");
    // S124 : reconduire ; S125 : supprimer
    await expect(api.budgets.reconduire({ ancienPlanId: b26, nouveauPlanId: b26 })).rejects.toThrow("autre budget");
    const r = await api.budgets.reconduire({ ancienPlanId: b26, nouveauPlanId: b25 });
    expect([r.budget.code, r.total, r.lignes.map((x) => x.numero)]).toEqual(["B25", 1600000, ["L1", "L2"]]);
    await expect(api.budgets.reconduire({ ancienPlanId: b26, nouveauPlanId: b25 })).rejects.toThrow("déjà des valeurs");
    expect((await api.budgets.supprimer({ ...base, planId: b25 })).lignes).toEqual([]);
    await expect(api.budgets.supprimer({ ...base, planId: b25 })).rejects.toThrow("Rien à supprimer");
    await connecter("engalula");
    await expect(api.budgets.suivi({ planId: b26, periodeId: pe })).rejects.toThrow("Droit manquant");
  });
});

describe("plan d'allègement, lot 10 : les comptes de l'institution reçoivent les écritures (registre T167 à T172), comme le serveur", () => {
  it("dépôts par produit et catégorie, caisse par guichet et devise, parts au compte proposé ; paramétrage et saisie à la main sur les comptes de l'institution", async () => {
    const E0 = _etat(), lignes = E0.ecritures.flatMap((e) => e.lignes);
    const num = (contrat: string) => lignes.find((l) => l.contrat === contrat)?.compte;
    expect([num("depot:1"), num("depot:2"), num("parts:1")]).toEqual(["33000100", "33000200", "10300000"]);
    expect(lignes.filter((l) => l.contrat === "guichet:2").map((l) => l.compte).sort()).toEqual(["57001000", "57001100"]);
    const c = E0.comptesInstitution.find((x) => x.numero === "33000100")!;
    expect([c.libelle, c.bloque]).toEqual(["Épargne à vue EAV-USD, personnes physiques", true]);
    expect(E0.comptesInstitution.find((x) => x.numero === "57001100")!.libelle).toBe("Caisse Caisse 2 USD");
    expect(lignes.every((l) => !/^\d{1,5}$/.test(l.compte) || l.compte.length === 8)).toBe(true);
    await journeeOuverte(); await connecter("plumbala");
    expect((await api.comptes.lire()).comptes.filter((x) => x.pcci && x.saisissable)).toEqual([]);   // le PCCI sert de cadre
    const od = (await api.operationsCompta.lire()).journaux.find((x) => x.code === "OD")!.id;
    const base = { journalId: od, periode: "11/2026", jour: 5, libelle: "Essai", credit: 1000 };
    await expect(api.operationsCompta.ecritureAjouter({ ...base, compte: "6405" })).rejects.toThrow("64050000");
    await api.operationsCompta.ecritureAjouter({ ...base, compte: "64050000" });
    expect(_etat().comptesInstitution.find((x) => x.numero === "64050000")!.bloque).toBe(false);
    await api.comptes.enregistrer({ parent: "6405", suite: "0000", libelle: "Essai", ouvert: true, bloque: true, saisissable: true }, "64050000");
    await expect(api.operationsCompta.ecritureAjouter({ ...base, compte: "64050000", debit: 1000, credit: undefined })).rejects.toThrow("tenu par la gestion");
  });
});

describe("reporting LCB-FT mensuel à la BCC (Instr. BCC 15, art. 95, b ; annexe DSIF, p. 128 à 132), comme le serveur", () => {
  it("en-tête de l'annexe : Institution, Exercice Comptable, Date de Début, Date de Fin (registre T311)", async () => {
    await connecter("rngoy");
    const r = await api.conformite.reportingMensuel(2026, 11);
    expect([r.institution, r.annee, r.du, r.au]).toEqual([_etat().institution.nom, 2026, "2026-11-01", "2026-11-30"]);
    const f = await api.conformite.reportingMensuel(2028, 2);
    expect([f.du, f.au]).toEqual(["2028-02-01", "2028-02-29"]);
    await expect(api.conformite.reportingMensuel(2026, 13)).rejects.toThrow("Mois invalide");
    await connecter("engalula");
    await expect(api.conformite.reportingMensuel(2026, 11)).rejects.toThrow("Droit manquant");
  });

  it("clients : les membres admis au plus tard le dernier jour du mois ; ni demande à viser, ni demande refusée (registre T312)", async () => {
    await journeeOuverte();
    const lire = async (mois: number) => { await connecter("rngoy"); const r = await api.conformite.reportingMensuel(2026, mois);
      const v = (t: string, c: string) => Number(r.tableaux.find((x) => x.cle === t)!.lignes.find((l) => l.code === c)!.valeur);
      return [v("portefeuille", "LAB6"), v("dispositif", "LAB7") + v("dispositif", "LAB8") + v("dispositif", "LAB9")]; };
    const avant = await lire(11), octobre = await lire(10);
    expect(avant[0]).toBeGreaterThanOrEqual(2);   // les personnes physiques admises de la graine
    await connecter("bkasongo");
    const nouveau = async (nom: string, numero: string) => (await api.tiers.creer({ ...enrolementVide("2026-11-05"), ...IDENTITE, produitCode: "EAV-CDF", nom,
      pieceType: "Passeport", pieceNumero: numero })).id;
    const a = await nouveau("Demande", "LCB-1");
    await connecter("rngoy"); await api.conformite.evaluerProfil(a, { niveau: "faible", motif: "Essai", donneesRevues: true });
    expect(await lire(11)).toEqual(avant);           // demande à viser : pas encore un client
    await connecter("jpmukendi");
    expect((await api.tiers.refuser(a, { motif: "Dossier incomplet" })).statut).toBe("refuse");
    expect(await lire(11)).toEqual(avant);           // demande refusée : comptée à part (Portefeuille LAB1, saisi)
    await connecter("bkasongo");
    const b = await nouveau("Admis", "LCB-2");
    await connecter("jpmukendi"); expect((await viserClient(b)).statut).toBe("actif");
    expect(await lire(11)).toEqual([avant[0]! + 1, avant[1]! + 1]);
    expect(await lire(10)).toEqual(octobre);         // admis le 05/11/2026 : pas un client d'octobre
  });

  it("localisation : les clients en RDC sont les résidents ; un non-résident compte au Portefeuille LAB4, pas en RDC (registre T313)", async () => {
    await connecter("rngoy");
    const lire = async () => { const r = await api.conformite.reportingMensuel(2026, 11);
      const v = (t: string, c: string) => Number(r.tableaux.find((x) => x.cle === t)!.lignes.find((l) => l.code === c)!.valeur);
      return [[8, 9, 10, 11, 12, 13, 14].reduce((s, i) => s + v("localisation", `LAB${i}`), 0), v("portefeuille", "LAB4")] as const; };
    const [rdc, nonResidents] = await lire();
    expect(rdc).toBeGreaterThanOrEqual(2);
    _etat().tiers.find((t) => t.numero === "0412-000319")!.resident = false;
    expect(await lire()).toEqual([rdc - 1, nonResidents + 1]);
  });

  it("Produits LAB1 : « la case VALEUR de LAB1 est grisée » ; elle ne se remplit pas, les autres cases à saisir, oui (registre T315)", async () => {
    await connecter("rngoy");
    const produits = (r: Awaited<ReturnType<typeof api.conformite.reportingMensuel>>) => r.tableaux.find((x) => x.cle === "produits")!.lignes;
    const p = produits(await api.conformite.reportingMensuel(2026, 11));
    expect(p.find((l) => l.code === "LAB1")).toMatchObject({ grisee: true, rubrique: false, valeur: "" });
    expect(p.find((l) => l.code === "LAB2")!.grisee).toBe(false);
    await expect(api.conformite.enregistrerReportingMensuel({ annee: 2026, mois: 11, saisies: { "produits:LAB1": "12" } })).rejects.toThrow("Cellule inconnue : produits:LAB1.");
    const q = produits(await api.conformite.enregistrerReportingMensuel({ annee: 2026, mois: 11, saisies: { "produits:LAB2": "1" } }));
    expect([q.find((l) => l.code === "LAB1")!.valeur, q.find((l) => l.code === "LAB2")!.valeur]).toEqual(["", "1"]);
  });
});
