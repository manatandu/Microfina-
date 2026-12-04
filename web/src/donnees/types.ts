import type { Comptage, Devise } from "@design/montant.js";

export type Role = "caissier" | "chef_agence" | "agent_credit" | "comptable" | "administrateur" | "chef_comptable" | "raf" | "responsable_operations" | "agent_recouvrement" | "auditeur" | "controle_permanent" | "conformite" | "gestion_risques";   // administrateur : Instr. BCC 008, art. 16 (registre T29)

export interface Utilisateur { id: number; login: string; nom: string; roles: Role[];
  // S05 : Informations et Info Adresse (le mot de passe n'est pas gardé par la démo, registre S05-3)
  profilId?: number;   // S06 : profil de l'utilisateur
  agenceId?: number; controleConnecte?: boolean; rue?: string; adresse?: string; bp?: string; telephoneFixe?: string; portable?: string; email?: string;
  actif?: boolean }   // S05 : désactivé, il ne se connecte plus (registre S05-4)
export interface Institution {
  nom: string; sigle?: string; profil: string;
  partEffet?: string;   // date d'effet de la valeur de la part (statuts ; registre T134)
  autorisationModifReference?: string; autorisationModifLe?: string;   // registre T273 : Instr. BCC 41, art. 4, 5 et 31
  enDissolution?: boolean;   // en phase de dissolution : mention après l'agrément (Instr. BCC 41, art. 61, al. 2 ; registre T376)
  seuilImmoConseil?: number | null;   // Instr. BCC 007, art. 17 : seuil du manuel des procédures, au-delà le Conseil décide (choix q23)
  fusionControleReference?: string; fusionControleLe?: string;   // Instr. BCC 008, art. 22 ; Instr. BCC 41, art. 38 : fusion autorisée (choix q24)
  inactiviteMinutes?: number;   // verrouillage de la session après inactivité, 5 à 60 minutes, 15 par défaut (registre T211)
  motDePasseJours?: number; motDePasseHistorique?: number;   // expiration (0 : jamais, 30 à 365 jours) et derniers mots de passe refusés (0 à 12), registre T218
  // S32 Info générale
  description?: string; directeur?: string; numeroAgrement?: string; codeEtablissement?: string; plaintesContact?: string; journeeMax?: number; compteHorsBilan1?: string | null; compteHorsBilan2?: string | null;
  ifu?: string; nrc?: string; assuranceAssureur?: string; assurancePolice?: string; assuranceEcheance?: string;   // police de la trésorerie (SN01-4)
   pays?: string; province?: string; ville?: string; commune?: string; quartier?: string; rue?: string; numeroRue?: string; email?: string; bp?: string; telephoneFixe?: string; adresse?: string; logo?: string | null;
  delegationAdmission?: string;
  faitiereAffiliation?: string;   // B30 : faîtière d'affiliation d'une COOPEC (Instr. BCC 0011, art. 29)
  cessationLe?: string; finLiquidationLe?: string;   // V045-2 : cessation d'activité et fin de la liquidation, un seul exercice (PCCI § 2.2, al. 1)
  membresAuxiliaires?: string;   // écart E20 : article des statuts qui prévoit des membres auxiliaires (loi 002/2002, art. 23)
  criteresAtypiques?: CriteresAtypiques }   // écart E09 : critères fixés par l'institution (Instr. BCC 15, art. 36)
export interface CriteresAtypiques { montantUsd: number | null; montantEleveUsd: number | null; nombreJour: number | null; reveilMois: number | null;
  fractionnementUsd?: number | null }   // P7 : fractionnement (Instr. BCC 15, art. 36)   // écart E05 : décision du Conseil qui délègue l'admission des membres
/** Une seule adresse, la même partout (décision du porteur du 21/11/2026, registre T41) : « rue » est l'avenue, « numeroRue » le N° */
export interface Adresse { pays?: string; province?: string; ville?: string; commune?: string; quartier?: string; rue?: string; numeroRue?: string }
export interface Agence extends Adresse { id: number; code: string; codeRib?: string; nom: string; autorisationReference?: string; autorisationLe?: string; fermetureReference?: string; fermetureLe?: string; fuseau?: string; siege?: boolean }   // A3 : Instr. BCC 41, art. 35 ; fuseau : point 11.4
/** Guichet ; champs de « Gestion des guichets » (S08, manuel p. 18) */
export interface Guichet {
  id: number; code: string; nom: string;
  typeGuichet?: string; journalId?: number; plafonds?: Record<string, { maximum: number; retrait: number }>;   // par devise tenue (S08-3)
  compteGuichet?: string; compteLiaison?: string; compteSurplus?: string; compteManquant?: string; billetage?: boolean; actif?: boolean;
  horsAgence?: boolean; adresse?: Adresse;   // un guichet hors de son agence a sa propre adresse (registre T41)
}

export type EtatJournee = "ouverte" | "en_cloture" | "fermee";
export interface Journee { id: number; date: string; statut: EtatJournee; ouvertePar?: number; fermeePar?: number; ouverteLe?: string; fermeeLe?: string }   // S12, p. 21

export interface Billetage {
  id: number;
  sessionId: number;
  moment: "ouverture" | "arret";
  devise: Devise;
  compte: Comptage;            // ce que le caissier a compté
  theorique: Comptage;         // ce que la caisse devrait contenir
  justification?: string;      // anciens billetages : la saisie de S79 ne la demande plus
  saisiPar: number;
  validePar?: number;
  ecritureEcartId?: number;    // registre S80-5 : écriture de l'excédent ou du manquant, à la validation
}

/** S11 (manuel p. 20 et 21) : Nouvel Exercice et Liste Détails Journal */
export interface Exercice { annee: number; actif: boolean; ouvert: boolean; valide: boolean; clotureLe?: string; cloturePar?: number }   // clôture : S127
export interface JournalDetail { id: number; annee: number; journalId: number; actif: boolean; ouvert: boolean; compteur: number }

export interface SessionCaisse {
  id: number;
  guichetId: number;
  journeeId: number;
  caissierId: number;
  statut: "ouverte" | "arretee" | "fermee";   // « fermee » : bouton Fermeture de S09 (p. 19), avant l'arrêté validé
}

/** Dirigeant ou signataire d'une entreprise (S38), membre d'un groupe (S39), identifié comme un client : loi 22/068, art. 33 ; Instr. BCC 15, art. 13 et 16
 * (confrontation du 21/11/2026, E1). Qualité ou pouvoir : art. 31, al. 3. Adresse unique (registre T41). */
export interface Representant extends Adresse { nom: string; postnom: string; prenom: string; pieceType: string; pieceNumero: string; pieceExpire: string; photo: boolean; specimen: boolean;
  copiePiece?: boolean; copiePouvoir?: boolean;   // copies de la pièce et du pouvoir déposées (Instr. BCC 15, art. 12, al. 2 et 29)
  naissance?: string; lieuNaissance?: string; pieceDelivreeLe?: string; pieceLieu?: string; pieceAutorite?: string; piecePays?: string; qualite?: string;
  personneExposee?: boolean; adresse?: string;
  identificationNational?: string }   // membre d'un groupe sans personnalité juridique, client bénéficiaire du crédit (Instr. BCC 65, art. 3)
/** Procuration (Code civil, art. 526 à 548) : le mandataire identifié comme un client (loi 22/068, art. 33 ; Instr. BCC 15, art. 13 et 16), copies du pouvoir
 * et de la pièce (art. 33, al. 2 ; Instr. BCC 15, art. 12 et 29). Confrontation du 21/11/2026, E2. */
export interface Procuration extends Adresse { id: number; mandantId: number; typeId: number; type: string; reference: string; nom: string; postnom: string; prenom: string;
  naissance: string; lieuNaissance: string; pieceType: string; pieceNumero: string; pieceDelivreeLe: string; pieceLieu: string; pieceAutorite: string; pieceExpire: string;
  piecePays: string; telephone: string; adresse: string; dateDebut: string; dateFin: string; copieActe: boolean; copiePiece: boolean; finLe: string; finMotif: string; enCours: boolean;
  ayantDroit?: boolean }   // A16 : ayant droit d'un titulaire décédé, sur la pièce de succession
/** A12 : informations qui accompagnent un virement (loi 22/068, art. 57) */
export interface DonneurOrdre { nom: string; compte: string; identification: string; institution: string }
export interface BeneficiaireVirement { nom: string; compte: string }
/** Nature du contrôle du bénéficiaire effectif (loi 22/068, art. 34 bis, 1° à 3°) et part du capital ou des droits de vote (art. 39, al. 2) */
export interface ControleEffectif { nature: string; part: string }

/** S37 : fiche Bénéficiaire (registre S37-3) */
export interface Beneficiaire { nom: string; postnom: string; prenom: string; sexe: "F" | "M" | ""; naissance: string; filiation: string; telephone: string }

export interface Tiers {
  id: number;
  type: "physique" | "morale" | "groupe";
  apparente?: "actionnaire" | "administrateur" | "dirigeant" | "personnel" | "famille" | "societe_liee" | "contrat" | "filiale_ec" | null;   // registre CR-3 ; Instr. BCC 51, art. 13
  commissaireSignature?: string; commissaireEffet?: string;   // commissaire aux comptes client : signature du mandat, prise d'effet du contrat (Instr. BCC 19, art. 23 ; T366)
  numero: string;
  statut: "prospect" | "a_viser" | "actif" | "modifie_a_revalider" | "resilie" | "refuse";   // refuse : A5, refus motivé
  refusMotif?: string; refuseLe?: string;
  exclusionReference?: string; exclusionLe?: string;   // P1 : exclusion décidée par le Conseil d'administration (loi 002/2002, art. 25)
  nom: string;
  postnom: string;
  prenom: string;
  sexe: "F" | "M" | "";
  naissance: string;
  pieceType: string;
  pieceNumero: string;
  pieceExpire: string;
  adresse: string;
  telephone: string;
  personneExposee: boolean;
  // S37, onglet « Informations de base » (manuel Microfina++, p. 49)
  dateDemande: string;
  typeClient: string;
  zone: string;
  produitCode: string;         // type de compte à créer
  premierDepot: number;        // unités mineures, devise du produit
  resident: boolean;           // PCCI § 10.1
  preleverAgios: boolean;
  calculerInteret: boolean;
  // Instr. BCC 15, art. 13 : éléments de la pièce d'identité
  lieuNaissance: string;
  pieceDelivreeLe: string;
  pieceLieu: string;
  pieceAutorite: string;
  piecePays?: string;          // pays de délivrance (registre T42)
  liees: number[];             // personnes liées (onglet « Personnes Liées »)
  controleEffectifs?: ControleEffectif[];   // aligné sur beneficiairesEffectifs (confrontation du 21/11/2026, E1)
  representantsRetires?: (Representant & { retireLe: string })[];   // E8 : retirés, gardés avec leurs images (loi 22/068, art. 48)
  decesLe?: string; decesReference?: string;   // A16 : décès du titulaire, sur l'acte de décès
  decesSaisiLe?: string; cessationLe?: string; cessationReference?: string; cessationSaisieLe?: string;   // Instr. BCC 52, art. 15 : déclarés à la CIP/SRCC
  habilitationReference?: string;   // A7 : pièce qui habilite à exercer l'activité déclarée (loi 22/068, art. 33, al. 4)
  objetRelation?: string; origineFonds?: string;   // A8 : loi 22/068, art. 34, al. 3 et art. 47 ; Instr. BCC 15, art. 17 b
  beneficiairesEffectifs?: number[];   // onglet « Personnes Liées », lien Bénéficiaire effectif (registre S38-3 ; Instr. BCC 15, art. 18)
  // S38, entreprise : nom = dénomination, adresse = siège, typeClient = type entreprise (Instr. BCC 15, art. 17)
  formeJuridique: string;
  registre: string;
  idNat?: string;   // numéro d'identification nationale d'une personne morale (Instr. BCC 52, art. 14)
  numeroImpot?: string;   // numéro d'impôt d'une personne morale (Instr. BCC 65, art. 3)
  identificationNational?: string;   // numéro d'identification national d'une personne physique, lorsqu'il existe (Instr. BCC 65, art. 3)
  centreActivite: string;
  activite: string;
  dirigeant: Representant | null;
  signataires: Representant[];
  // S39, groupe : « Nombre d'Homme », « Nombre de Femme » (p. 51), membres du groupe avec photo et specimen
  nbHommes: number;
  nbFemmes: number;
  membres: Representant[];
  photo: boolean;
  specimen: boolean;
  creePar: number;
  visePar?: number;
  // S45, prospect (manuel p. 55)
  profession: string;
  pays: string;
  ville: string;
  quartier: string;
  rue: string;
  province?: string; numeroRue?: string;   // adresse unique (registre T41)
  email: string;
  bp: string;
  telephoneFixe: string;
  courrierDomicilie?: string;   // Instr. BCC 15, art. 39 : « chez_tiers », « guichet_etablissement » ou vide
  // S33 : sensibilisateur et commercial (prospect S45, fiche S37)
  sensibilisateurId?: number | null;
  commercialId?: number | null;
  // S37 : fiche du client physique (registre S37-1 à S37-3)
  civilite?: string; nationalite?: string; situationMatrimoniale?: string; pere?: string; mere?: string; commune?: string;
  secteurActivite?: string; typeActivite?: string; categorie?: string; sousTypeClient?: string; gestionnaireId?: number | null;
  beneficiaires?: Beneficiaire[];
  // S48, résiliation (manuel p. 57)
  motifDepart: string;
  resilieLe: string;
  creeLe: string;               // date de création de la fiche (rapports S51)
  // S40, visa (manuel p. 52)
  intitule: string;
  dateVisa: string;
  admissionLe?: string; admissionReference?: string;
  auxiliaire?: boolean;   // écart E20 : membre auxiliaire (loi 002/2002, art. 23)
  emancipationReference?: string; representantLegal?: string;   // écart E18 : mineur (Code de la famille, art. 219, 221, 289)
  representantLegalIdentite?: Representant;   // représentant légal identifié au visa, gardé avec les représentants (registre T295 ; comme la table representant du serveur)
  membresSolidaires?: number[];   // plan 3.12 : membres d'un groupement solidaire, fiches existantes (saisie seulement, lus par groupes.duTiers)
  icu?: string;   // écart E06 : identifiant client unique de la BCC (Instr. BCC 52, art. 13)   // écart E05 : décision d'admission (loi 002/2002, art. 22, 6°)
  interdiction?: { id: number; prononceeLe: string; dureeAns: number; reference: string; mainleveeLe: string; mainleveeReference: string; enCours: boolean } | null;   // lecture de la fiche (loi 18/019, art. 91)
  infraction?: { id: number; decisionLe: string; nature: "poursuite" | "condamnation"; reference: string } | null;   // lecture de la fiche (Instr. BCC 52, art. 24 et 25 ; q04)
}

/** Interdiction judiciaire d'émettre ou de se faire délivrer un instrument de paiement (loi 18/019, art. 89 à 92 ; Instr. BCC 52, art. 10) */
/** Choix du porteur q04 : décision judiciaire notifiée d'une infraction de blanchiment (Instr. BCC 52, art. 24 et 25) */
export interface InfractionBlanchiment { id: number; tiersId: number; decisionLe: string; nature: "poursuite" | "condamnation"; reference: string; noteeLe: string; noteePar: number }

export interface InterdictionJudiciaire {
  id: number; tiersId: number; prononceeLe: string; dureeAns: number; reference: string; noteeLe: string; noteePar: number;
  mainleveeLe?: string; mainleveeReference?: string; mainleveePar?: number; mainleveeNoteeLe?: string;
}

export interface CompteDepot {
  id: number;
  tiersId: number;
  numero: string;
  intitule: string;
  pcci: string;   // compte de dépôts du PCCI : compte lié du produit (S28) ou 330, 334 (S27-2)
  devise: Devise;
  bloque: number;
  motifBlocage?: string;
  closLe?: string;   // S70 : compte clôturé (registre S70-6)
  produitId?: number;   // S63 : produit du compte (les comptes de la graine se reconnaissent à l'intitulé et à la devise)
  ouvertLe?: string;
  cle?: string;
  numeroRib?: string;   // Instr. BCC 28, annexe, § 1 et 7 : onze chiffres attribués à l'ouverture ; à défaut, l'identifiant complété de 0 (registre T363)
}

export interface Ligne {
  compte: string;              // numéro PCCI
  contrat?: string;            // compte de dépôt, parts, caisse : la vue auxiliaire (ARCHITECTURE P1)
  sens: "D" | "C";
  devise: Devise;
  montant: number;             // unités mineures, dans la devise
  montantCdf: number;          // contre-valeur en CDF (PCCI § 3.2)
  budget?: number;             // ligne budgétaire saisie avec la ligne (S109, S116, S107), lue par le suivi budgétaire (S125)
}

/** S124, S125 : valeur du budget (capture « Budget - Consultation/Modification », p. 143) */
export interface BudgetValeur { id: number; actif: boolean; planId: number; typeId: number; periodeId: number; ligneId: number; compte: string; valeur: number; saisiPar: number }
export interface Ecriture {
  id: number;
  numero: string;
  journal: string;   // code du journal (S30) : CA, AN, OD, ou un journal de banque
  evenement?: string;   // évènement comptable dont le schéma a produit l'écriture (serveur : schema_comptable.type_evenement) ; édité par les schémas comptables (B22)
  journeeId: number;
  libelle: string;
  piece: string;
  saisiPar: number;
  validePar: number;
  lignes: readonly Ligne[];
  type?: "vidage" | "contre_passation" | "reevaluation";   // reevaluation : comptes en devises au cours de clôture (S127, PCCI § 7.1)   // vidage : écriture de clôture qui solde les comptes de gestion (S127), écartée des états « sans vidage »
  contrePasseId?: number;   // écriture d'origine qu'une annulation contre-passe (PCCI § 3.3 ; S142)
}

export type TypeOperation = "depot" | "retrait" | "adhesion" | "achat_parts" | "retrait_parts" | "ed_encaissement" | "ed_decaissement" | "transfert_sortie" | "transfert_entree" | "versement_banque" | "deblocage_credit" | "remboursement_credit";

/** S52 : opération de banque, saisie puis visée et validée (S57), comptabilisée (S111) ; pièce donnée à la comptabilisation (registre S52-2) */
export type TypeOperationBanque = "encaissement" | "decaissement" | "banque_caisse" | "banque_banque" | "virement_client" | "prelevement_client" | "adhesion_banque";
/** S107 : bon de commande, facture et règlement d'un fournisseur ; S141 : règlement en espèces à la caisse */
export interface ChargeFacture { libelle: string; taux: string; montant: number; retenue: boolean; compte: string; taxeId?: number | null; elementId?: number; ligne?: number }
export interface CommandeFournisseur {
  id: number; cle: string; numero: string; typeCommandeId: number; fournisseurId: number; libelle: string; date: string;
  lignes: { compte: string; intitule: string; designation: string; unite: string; quantite: string; prixUnitaire: number; ht: number; tva: number; retenueTaxeId: number | null;
    retenueLibelle: string; retenueTaux: string; retenue: number; typeBudgetId: number | null; ligneBudgetId: number | null }[];
  tranches: { date: string; montant: number; taux: string }[]; ht: number; tva: number; ttc: number; statut: "saisie" | "validee" | "refusee"; saisiPar: number; validePar?: number;
}
export interface FactureFournisseur {
  id: number; cle: string; numero: string; commandeId: number | null; tranche: number | null; fournisseurId: number; typeFacture: string; reference: string; date: string; echeance: string;
  libelle: string; ht: number; tva: number; ttc: number; charges: ChargeFacture[]; imputation: { compte: string; montant: number; ligneBudgetId?: number | null }[]; du: number; aPayer: number; aJour: boolean; nif: boolean;
  statut: "saisie" | "visee" | "validee" | "comptabilisee" | "annulee" | "refusee"; saisiPar: number; visePar?: number; validePar?: number; dateValidation?: string; piece: string; ecritureId?: number;
}
export interface ReglementFournisseur {
  id: number; cle: string; factureId: number; montant: number; date: string; mode: "CHEQUE" | "ESPECE" | "PRELEVEMENT" | "VIREMENT"; charges: ChargeFacture[]; aPayer: number;
  observations: string; statut: "saisie" | "visee" | "validee" | "comptabilisee" | "payee" | "refusee"; cheque?: string; compteBancaireId?: number; dateEmission?: string;
  saisiPar: number; visePar?: number; validePar?: number; dateValidation?: string; piece: string; ecritureId?: number; operationId?: number;
}
/** S109, S116, S117 : opération saisie en comptabilité, visée (S113), validée (S114), puis comptabilisée (S111) ou payée en caisse (S82) */
export interface LigneOc { rang?: number; compte?: string; intitule?: string; libelle?: string; sens?: "D" | "C"; montant: number; auxiliaireId?: number | null;
  decisionConseil?: string;   // Instr. BCC 007, art. 17 (choix q22)
  typeBudgetId?: number | null; ligneBudgetId?: number | null; compteDepotId?: number; numero?: string; client?: string; autorisation?: string;
  autorisationBcc?: string }   // q27 : compte 251 au débit, référence de l'autorisation de la BCC (Instr. BCC 41, art. 5 et 62)
/** Loi 22/068, art. 163 : ordre de virement suspendu au profit d'une personne gelée, ou reçu d'elle (registre T309) */
export interface SuspensionGel { gelMotif?: string; gelInformeLe?: string; gelReferenceInformation?: string; gelDecisionJudiciaire?: string; gelBlocageId?: number | null;
  gelExecuteLe?: string; gelExecutePar?: number | null }
export interface OperationCompta extends SuspensionGel {
  id: number; cle: string; type: "ecriture" | "virement" | "prelevement" | "compte_a_compte" | "tontine_dav" | "diverse" | "deplacee" | "domiciliation" | "prelevement_auto" | "salaire_personnel";
  statut: "brouillon" | "saisie" | "visee" | "validee" | "comptabilisee" | "payee" | "refusee" | "suspendue"; date: string; journalId: number | null; periode: string; reference: string; libelle: string;
  montant: number; devise: Devise; sens: "" | "ENCAISSEMENT" | "DECAISSEMENT" | "DEPOT" | "RETRAIT"; lignes: LigneOc[];
  compteDepotId: number | null; compteDepotDestId: number | null; agenceClientId: number | null; numeroClient: string; nomClient: string;
  donneurOrdre?: DonneurOrdre | null; beneficiaire?: BeneficiaireVirement | null;   // A12
  ordreClient?: string;   // plan d'allègement, point 7.3 : référence de l'ordre du client pour un prélèvement (Code civil, livre III, art. 185, 2°)
  decisionConseil?: string;   // Instr. BCC 007, art. 17 : décision du Conseil qui autorise un placement (choix q22)
  typeBudgetId: number | null; ligneBudgetId: number | null; saisiPar: number; visePar?: number; viseLe?: string; validePar?: number; dateValidation?: string;
  piece: string; ecritureId?: number; operationId?: number; refletEcritureId?: number;
}
export interface OperationBanque extends SuspensionGel {
  id: number; cle: string; type: TypeOperationBanque; date: string; compteBancaireId: number; compteBancaireDestId: number | null; guichetId: number | null;
  compte: string; libelle: string; montant: number; devise: Devise; cheque: string; typeBudgetId: number | null; ligneBudgetId: number | null;
  statut: "saisie" | "visee" | "validee" | "comptabilisee" | "refusee" | "suspendue"; piece: string; saisiPar: number;
  visePar?: number; validePar?: number; dateValidation?: string;   // S57
  avertissement?: string;   // loi 22/068, art. 163 (registre T309)
  donneurOrdre?: DonneurOrdre | null; beneficiaire?: BeneficiaireVirement | null;   // A12 : loi 22/068, art. 57 et 61
  autorisationBcc?: string;   // q27 : compte 251 au débit (Instr. BCC 41, art. 5 et 62)
  compteDepotId?: number | null;   // S53 : compte du client
  recuOperationId?: number | null;   // plan d'allègement, point 7.5 : banque vers caisse, reçu par le caissier
  ordreClient?: string;   // plan d'allègement, point 7.3 : référence de l'ordre du client pour un prélèvement (Code civil, livre III, art. 185, 2°)
  decisionConseil?: string;   // Instr. BCC 007, art. 17 : décision du Conseil qui autorise un placement (choix q22)
  tiersId?: number | null; parts?: number | null; premierDepot?: number | null;   // S56 : adhésion par banque
}

/** V019-6 : barème des taux créditeurs et TEG du mois (Instr. BCC 38, art. 16 ; registre T357) */
export interface TegDuMois {
  mois: string;
  bareme: { code: string; libelle: string; devise: string; aTerme: boolean; durees: number[]; taux: number | null; negociable: boolean }[];
  tegCategories: { categorie: string; nombre: number; tegMoyen: number | null }[];
  tegIndividuels: { produit: string; categorie: string; devise: string; montant: number; duree: number; date: string; teg: number }[];
}
export interface DepotTerme {   // S65, S66
  id: number; cle: string; certificat: number; produitId: number; tiersId: number; compteEmetteurId: number; compteDatId: number; montant: number; devise: Devise;
  duree: number; tauxInteret: string; tauxPenalite: string; montantInteret: number; aEcheance: boolean; dateDepot: string; dateEcheance: string; observation: string;
  reconduction: boolean; statut: "saisie" | "valide" | "rompu" | "echu" | "annule" | "reconduit"; saisiPar: number; validePar: number | null; ecritureId: number | null;
  rupture?: RuptureDat & { dateRupture: string; dateDemande: string; ecritureId: number; rompuPar: number };   // S67
  interetsCourus?: number;   // S128 : intérêts courus déjà passés au 349 (PCCI § 6.4)
  echeance?: { interet: number; irc: number; montantVerse: number; ecritureId: number | null };   // S65 : traitement à l'échéance (reconduction ou versement)
  reconduitDe?: number;   // S65 : DAT dont celui-ci est la reconduction
}
/** S71 : blocage d'un compte (montant null : tout le compte) ou d'un montant (registre S71) */
export interface Blocage { id: number; compteId: number; montant: number | null; motif: string; debut: string; posePar: number; fin: string; levePar: number | null; motifLevee: string; garantieDe?: number | null;
  saisieReference?: string; ecritureId?: number | null; ecritureLeveeId?: number | null }   // saisie-arrêt : somme passée au compte 361 (registre T245)
/** S70 : clôture d'un compte (registre S70-1 à S70-6) */
export interface ClotureCompte { id: number; compteId: number; motif: "demande" | "inactivite"; observation: string; dateCloture: string; solde: number; devise: Devise;
  ecritureId: number | null; cloturePar: number; verseeBccLe: string; referenceBcc: string; compteBancaireId: number | null; ecritureVersementId: number | null }
/** S69 : plan d'épargne (manuel p. 78 à 80), dépôt à régime spécial (PCCI, compte 35) ; registre S69 */
export interface EcheancePlan { id: number; rang: number; datePrevue: string; capital: number; interetPrevu: number; dateReelle: string; interetReel: number; ecritureId: number | null }
export interface PlanEpargne {
  id: number; cle: string; numero: number; tiersId: number; produitId: number; compteEpargneId: number; comptePlanId: number; devise: Devise; duree: number;
  periodicite: string; montant: number; taux: string; modeReglement: string; dateDebut: string; dateFin: string; statut: "en_cours" | "termine" | "rompu";
  saisiPar: number; echeances: EcheancePlan[]; dateFinReelle: string; interetVerse: number | null; irc: number | null; montantVerse: number | null; ecritureFinId: number | null;
}
/** Écart E01 : examen renforcé des espèces de 10 000 USD ou plus (loi 22/068, art. 23 ; Instr. BCC 15, art. 61 et 62) */
export interface Examen {
  id: number; numero: number; cle: string; tiersId: number; journeeId: number; type: "depot" | "retrait" | "adhesion" | "achat_parts" | "retrait_parts" | "deblocage_credit" | "remboursement_credit";
  compteId: number | null; montant: number; devise: Devise; montantUsd: number; cumulUsd: number; motifDemande: string; demandePar: number;
  statut: "a_examiner" | "autorise" | "refuse"; origineFonds: string; destinationFonds: string; objet: string; acteurs: string; observations: string;
  examinePar: number | null; examineLe: string; operationId: number | null; declareLe: string; referenceDeclaration: string;
  donneurOrdre?: string;   // loi 22/068, art. 54, al. 3 : identité du donneur d'ordre au rapport ; vide quand le titulaire opère lui-même
}
/** Écart E02 : dossier d'une personne politiquement exposée (Instr. BCC 15, art. 41, 64, 65) */
export interface DossierPpe { tiersId: number; categorie?: string; qualite?: string; fonction: string; finFonction: string; originePatrimoine: string; saisiPar: number; autorisePar: number | null; autoriseLe: string; informeLe: string; referenceCenaref: string }
/** Écart E17 : événement du journal de sécurité (Instr. BCC 008, art. 16) */
export interface EvenementSecurite { id: number; le: string; evenement: string; login: string; utilisateurId: number | null; detail: string }
/** Écart E16 : reversement mensuel des retenues sur intérêts (arrêté 008/2025, art. 2) */
export interface ReversementRetenue { id: number; annee: number; mois: number; reverseLe: string; reference: string; notePar: number }
/** Écart E11 : lettre avant clôture d'un compte inactif (loi 22/069, titre III, chap. Ier) */
export interface LettreInactivite { id: number; compteId: number; derniereOperation: string; envoyeeLe: string; reference: string; noteePar: number }
/** Écart E10 : gel des avoirs (loi 22/068, art. 158 bis ; loi 22/069, art. 71 à 77) */
export interface GelAvoirs { id: number; tiersId: number; source: "onu" | "conasafic" | "bcc" | "judiciaire"; decisionReference: string; decisionLe: string; motif: string;
  gelePar: number; geleLe: string; informeLe: string; referenceInformation: string; leveLe: string; referenceLevee: string; levePar: number | null;
  autorisations?: AutorisationGel[] }
/** Loi 22/068, art. 169 (Ministre ayant les finances) et art. 170 (somme mensuelle du CONASAFIC) : paiement autorisé pendant le gel (registre T308) */
export interface AutorisationGel { id: number; fondement: "art169_al1" | "art169_al2" | "art170"; reference: string; decideLe: string; montant: number; devise: string;
  beneficiaire: string; finLe: string; saisiPar: number; usages: { ecritureId: number; montant: number; jour: string }[] }
/** Écart E09 : analyse d'une alerte (Instr. BCC 15, art. 36) ; cle = « écriture:rang » */
export interface AnalyseAtypique { cle: string; criteres: string[]; conclusion: "justifiee" | "atypique"; analyse: string; analysePar: number; analyseLe: string; declareLe: string; reference: string;
  origineFonds?: string; destinationFonds?: string; objet?: string; acteurs?: string }   // Instr. BCC 15, art. 61, al. 3, art. 62 et 63 : examen renforcé de l'opération conclue atypique
/** Écart E08 : évaluation du profil de risque (Instr. BCC 15, art. 28) */
export interface ProfilRisque { id: number; tiersId: number; niveau: "faible" | "moyen" | "eleve"; motif: string; evalueLe: string; evaluePar: number;
  admissionApprouveePar?: number; admissionApprouveeLe?: string }   // Instr. BCC 15, art. 33, al. 2 : admission du client à risque élevé
/** Écart E07 : plainte (Instr. BCC 39) */
/** Ligne de l'extraction du mois pour les bureaux d'information sur le crédit : données signalétiques (Instr. BCC 65, art. 3) et crédit (art. 5). Registre T387 */
export interface LigneBic {
  tiersId: number; membre: string; client: string; personne: string; nom: string; postnom: string; prenom: string; naissance: string; lieuNaissance: string;
  pieceType: string; pieceNumero: string; identificationNational: string; denomination: string; rccm: string; idNat: string; numeroImpot: string;
  nature: string; reference: string; misEnPlaceLe: string; montant: number; part: number | null; devise: string; finLe: string; encours: number; impayesMois: number;
  joursRetard: number; douteuxLe: string; prorogeLe: string; contentieuxLe: string; perteLe: string; consentement: string; aCompleter: string;
}
export interface TransmissionBic { id: number; bureau: string; transmisLe: string; reference: string; saisiPar: string; enRetard: boolean }
export interface ExtractionBic { mois: string; echeance: string; transmissions: TransmissionBic[]; enRetard: boolean; lignes: LigneBic[] }
export interface Plainte {
  id: number; agenceId: number; reference: string; cle: string; recueLe: string; tiersId: number | null; plaignant: string; contact: string;
  canal: string; provenance: string; nature: string; objet: string; enregistreePar: number; statut: "recue" | "repondue";
  fondee: boolean | null; reponse: string; reparation: string; repondueLe: string; repondueePar: number | null;
  operationExterieur?: boolean | null; repareeLe?: string;   // Instr. BCC 39, art. 15, al. 2 : opération avec l'extérieur, date de la réparation (registre T365)
  bureau?: string;   // réclamation sur un rapport de bureau d'information sur le crédit : le bureau concerné (Instr. BCC 65, art. 22 ; registre T388)
}
export interface RuptureDat { jours: number; interet: number; penalite: number; tauxIrc: string; irc: number; montantAVerser: number }

export interface Emprunt {   // S61
  id: number; cle: string; numero: number; compteBancaireId: number; reference: string; montant: number; devise: Devise; duree: number; dateEmprunt: string; taux: string;
  totalInteret: number; totalCommission: number; totalFrais: number; commentaire: string; compteEmprunt: string; dateSaisie: string; piece: string; saisiPar: number;
  decisionConseil?: string; autorisationBcc?: string;   // B29 : Instr. BCC 007, art. 17 ; B21 : Instr. BCC 002, art. 10
}
export interface RemboursementEmprunt { id: number; cle: string; empruntId: number; date: string; amortissement: number; interet: number; commission: number; piece: string; saisiPar: number;
  accordBcc?: string }

export interface Chequier {   // S60
  id: number; cle: string; compteBancaireId: number; nbFeuillets: number; debut: string; fin: string; barre: boolean; creePar: number;
}
/** type : Instr. BCC 25, ligne CMC7, zone 4 : code de type marqué sur chaque formule (registre T139) */
export interface ChequeInstitution { id: number; chequierId: number; compteBancaireId: number; numero: string; statut: "disponible" | "utilise"; operationBanqueId: number | null;
  type?: "ordinaire" | "certifie" | "garanti" | "banque" }

export interface ChequeClient {   // S59
  id: number; cle: string; date: string; tiersId: number; compteDepotId: number; compteBancaireId: number; numeroCheque: string; tireur: string; banqueTireur: string;
  montant: number; devise: Devise; deposant: string; pieceType: string; pieceNumero: string; etabliA: string; dateExpiration: string;
  statut: "depose" | "encaisse" | "retourne"; dateEncaissement: string; saisiPar: number;
  ecritureId?: number;   // S111 : écriture passée à la comptabilisation (registre S59-4)
  traitePar?: number;    // qui a encaissé ou retourné : bordereau d'encaissement (registre T361)
}

export interface Operation {
  id: number;
  cle: string;                 // clé d'idempotence tirée par le poste
  type: TypeOperation;
  statut: "visa_requis" | "visee" | "validee" | "a_recevoir";   // visa_requis : retrait au-delà du plafond, en attente du visa (registre S08-5) ; a_recevoir : point 7.5
  sessionId: number;
  tiersId: number | null;      // null : encaissement ou décaissement divers (S78)
  compteId?: number;
  montant: number;
  devise: Devise;
  parts?: number;
  coupures: Comptage;
  remisPar: string;            // Mandataire (S74), le titulaire s'il est vide
  procurationId?: number;      // retrait fait par un mandataire (confrontation du 21/11/2026, E2)
  motif?: string;              // Motif (S74, manuel p. 86)
  saisiPar: number;
  visePar?: number;
  ecritureId?: number;
  heure: string;
  avertissement?: string;      // encaisse au-dessus du maximum autorisé du guichet (registre S08-4), dans la réponse seulement
}

/** S16 (manuel p. 25 à 27) : frais, et leur valeur par sous type de client (opérations) ou par type de membre (adhésion) */
export interface Frais { id: number; libelle: string; typeOperation: string; fondement?: string; autorisationBcc?: string }   // fondement : écart E14
export interface ParamFrais { id: number; fraisId: number; nature: string; valeur: number | null; compte: string | null }
export type ParamOperation = ParamFrais & { sousType: string };
export type ParamAdhesion = ParamFrais & { typeMembre: string };

export interface Produit { code: string; libelle: string; devise: Devise; numero?: number }   // numero : S27, suffixe du numéro de compte (S17-2)

/** Plan d'allègement, point 7.2 (registre T138) : une opération saisie hors guichet, gardée jusqu'à sa validation (comme noyau/differees.py) */
export interface OperationDifferee {
  id: number; action: "deblocage_banque" | "deblocage_epargne" | "remboursement_banque" | "remboursement_epargne"; objetId: number; payload: Record<string, unknown>;
  libelle: string; montant: number | null; devise: string; statut: "saisie" | "visee" | "validee" | "refusee"; saisiPar: number; saisiLe: string;
  visePar?: number; valideePar?: number; resultat?: unknown;
}
export interface Etat {
  version: 89;
  institution: Institution;
  agence: Agence;
  agences: (Agence & { supprime: boolean; jours?: boolean[] })[];   // S32, page Agence ; jours : Journées de travail, Dimanche à Samedi (S34)
  guichets: Guichet[];
  produits: ProduitEpargne[];   // S27
  utilisateurs: Utilisateur[];
  coursListe: { devise: string; jour: string; cours: number }[];   // CDF pour une unité de devise, par jour (S35, page Cours)
  journees: Journee[];
  sessions: SessionCaisse[];
  exercices: Exercice[];               // S11
  journauxDetail: JournalDetail[];     // S11, Liste Détails Journal
  billetages: Billetage[];
  tiers: Tiers[];
  comptes: CompteDepot[];
  ecritures: Ecriture[];
  operations: Operation[];
  fondsVeille: Record<number, Record<Devise, Comptage>>;   // coupures laissées dans chaque guichet au dernier arrêté
  session: number | null;      // utilisateur connecté
  compteurs: { piece: number; tiers: number };
  frais: Frais[];
  paramOperations: ParamOperation[];
  paramAdhesion: ParamAdhesion[];
  modifications: { id: number; tiersId: number; avant: Tiers; apres: Tiers; modifiePar: number; modifieLe: string; validePar?: number; valideLe?: string }[];
  plaintes: Plainte[];   // écart E07
  // Balances des affiliées importées par la faîtière pour une date d'arrêté (loi 002/2002, art. 65 ; registre T235)
  consolidationBalances?: { id: number; date: string; sigle: string; denomination: string; agrement: string; resultat: number; anterieurs: number;
    // depotsFusion, avoirsEtrangers et correspondant manquent à une balance importée avant la version 3 (T392), affectees et plusGrosHorsAffectees avant la version 4
    memo?: { apparentes: number; plusGros: number; decote: number; caisseCouverte: number; actifProductif: number; depotsFusion?: number; avoirsEtrangers?: number; correspondant?: number;
      affectees?: number; plusGrosHorsAffectees?: number; positions: Record<string, { position: number; volume: number }> };
    lignes: { compte: string; pcci: string; libelle: string; debit: number; credit: number; reseau: boolean }[]; importePar: number; importeLe: string }[];
  // Fonds envoyés à une autre agence, en route puis reçus ou repris (PCCI, compte 45 ; registre T233)
  transfertsAgence?: { id: number; origineId: number; destinationId: number; devise: Devise; montant: number; compte: "450" | "451"; statut: "envoye" | "recu" | "annule";
    envoyePar: number; envoyeLe: string; recuPar?: number; recuLe?: string; annuleLe?: string }[];
  profilsRisque: ProfilRisque[];   // écart E08
  analysesAtypiques: AnalyseAtypique[];   // écart E09
  gels: GelAvoirs[];   // écart E10
  // A13 : listes de désignation importées et correspondances avec les clients (loi 22/068, art. 158 bis, 161 bis, 168 bis)
  // A1 : affectation du résultat d'un exercice clôturé (loi 002/2002, art. 59, 1° ; Instr. BCC 002, art. 19 à 21)
  affectationsResultat?: { exercice: number; resultat: number; decisionReference: string; decisionLe: string; lignes: { compte: string; sens: "D" | "C"; montant: number }[]; saisiPar: number }[];
  // P9 : opérations d'un client en attente de la déclaration de soupçon (loi 22/068, art. 92)
  attentesSoupcon?: { id: number; tiersId: number; motif: string; miseLe: string; misePar: number; leveeLe: string; leveeMotif: string; leveePar: number | null }[];
  reportingLcb?: { annee: number; mois: number; tableau: string; code: string; valeur: string }[];   // A11 : cellules saisies du reporting LCB-FT mensuel
  listesGel?: { imports: { id: number; source: "onu" | "conasafic"; reference: string; publieLe: string; lignes: number; importePar: number; importeLe: string }[];
    entrees: { id: number; importId: number; source: "onu" | "conasafic"; nom: string; autresNoms: string; naissance: string; piece: string; reference: string; designeLe: string; actif: boolean }[];
    correspondances: { id: number; tiersId: number; listeId: number; personne: string; raison: string; statut: "a_examiner" | "confirmee" | "ecartee"; observation: string;
      traitePar: number | null; traiteLe: string; creeLe: string }[] };
  lettresInactivite: LettreInactivite[];   // écart E11
  clotures: ClotureCompte[];   // S70
  blocages: Blocage[];   // S71
  analyses: AnalyseFinanciere[];   // S85
  demandes: DemandeCredit[];   // S86 à S88
  fondsPropres: { dateArrete: string; montant: number; saisiPar: number }[];   // registre CR-2
  credits: CreditPret[];   // S89 et suivants
  remboursementsCredit: RemboursementCredit[];   // S76, S55
  memosCredit: { id: number; creditId: number; date: string; texte: string; saisiPar: number }[];
  garanties: GarantieCredit[];   // S94
  listeRouge: { id: number; tiersId: number; motif: string; referenceBcc: string; ajouteLe: string; ajoutePar: number; retireLe: string; retirePar: number | null; motifRetrait: string ; personnesVisees?: { nom: string; piece: string }[]; bccOffice?: boolean; requerantInstitution?: boolean; requerant?: string; leveeReference?: string; leveeLe?: string; planConcluLe?: string; plans?: string[] }[];   // S97 ; requérant : Instr. BCC 13, art. 8 (T283) ; d'office : art. 1er, a (T390) ; levée et gel : art. 11 (T284, T285, T389)
  balancesAgees: BalanceAgee[];   // S98
  provisionsCredit: { id: number; creditId: number; date: string; nature: "provision" | "radiation"; degreAvant: number; degreApres: number; provisionAvant: number;
    provisionApres: number; capitalRestant: number; ecritureId: number | null; par: number; autorisationBccRef?: string | null }[];   // S99 ; Instr. BCC 51, art. 14
  engagementsSignature: { id: number; reference: string; tiersId: number; type: "financement" | "aval" | "caution"; description: string; dateDebut: string; dateFin: string;
    duree: number; montant: number; devise: Devise; pourcentage: string; forfait: number; frais: number; garantie: number; compteEpargneId: number; compteGarantiId: number;
    compteBancaireId: number | null; observation: string; blocageId: number | null; ecritureId: number; saisiPar: number;
    utilise?: number; clotureLe?: string; motifFin?: "echeance" | "mainlevee" | "mise_en_jeu" | ""; consultationCrLe?: string; consultationCrRef?: string; accordBccRef?: string;
    accordConseilRef?: string; accordFaitiereRef?: string; creance?: number; creanceRemboursee?: number; creanceLe?: string }[];   // S100 ; T275, T321 ; Instr. BCC 51, art. 8 ; Instr. BCC 0011, art. 8 ; créance de la mise en jeu au 3900 (T348)
  prorogations: { id: number; creditId: number; date: string; demandeLe: string; mois: number; motif: string; echeancierInitial: { rang: number; date: string; capital: number; interet: number }[]; par: number }[];   // E27
  contentieux: { id: number; creditId: number; type: "amiable" | "judiciaire"; ouvertLe: string; reference: string; observation: string; closLe: string; issue: string; ouvertPar: number }[];   // E27
  demarchesRecouvrement: { id: number; creditId: number; natureId: number; date: string; issue: string; par: number }[];   // plan d'allègement, point 6.17
  affectationsCredit: { id: number; creditId: number; de: number; vers: number; le: string; par: number }[];   // S96
  liberationsGarantie: { id: number; garantieId: number; montant: number; date: string; ecritureId: number | null; par: number }[];
  nantissementsMateriel?: NantissementMateriel[];   // A4 et P3
  decouvertsDouteux?: { id: number; compteId: number; devise: string; montant: number; restant: number; retardDepuis: string; degre: number; provision: number;
    classeLe: string; classePar: number; soldeLe: string }[];   // B4 : comptes courants débiteurs virés au 39 (Instr. BCC 003, art. 7, al. 2)
  incidents?: { id: number; type: "depassement_limite" | "incident_operationnel" | "deficit_tresorerie" | "incident_paiement"; origine: "automatique" | "manuelle"; le: string; description: string;
    montant: number | null; devise: string; utilisateurId: number | null; traitement: string; regulariseLe: string; traitePar: number | null;   // B17 : Instr. BCC 008, art. 43 et 49
    tiersId?: number; compteId?: number; instrument?: "ordre_virement" | "avis_prelevement"; instrumentReference?: string;   // incident de paiement (loi 18/019, art. 79 ; Instr. BCC 52, art. 11 et 18)
    motif?: "violation_interdiction" | "utilisation_frauduleuse" | "instrument_irregulier"; constateLe?: string; donneurInformeLe?: string; donneurInformeMoyen?: string }[];
  editions?: { numero: number; etat: string; le: string; par: number }[];   // B12 : états périodiques numérotés et datés (PCCI § 3.4)
  visasCredit: VisaCredit[];   // S90
  declarationsRisque: { type: string; objetId: number; dateEvenement: string; declareLe: string; reference: string; declarePar: number }[];   // E26, Instr. BCC 05
  transmissionsBic?: { id: number; mois: string; bureau: string; transmisLe: string; reference: string; saisiPar: number }[];   // Instr. BCC 65, art. 8 et 10 (registre T387)
  reversementsRetenues: ReversementRetenue[];   // écart E16
  reversementsTaxes: (ReversementRetenue & { taxeId: number })[];
  motifsRefus: { source: string; objetId: number; etape: "visa" | "validation"; motif: string; refusePar: number; refuseLe: string }[];   // plan d'allègement 7.1   // plan d'allègement 7.10 : déclaration ou quittance d'une taxe du mois (S108)
  operationsDifferees: OperationDifferee[];   // plan d'allègement, point 7.2 : déblocages et remboursements saisis hors guichet, en attente
  journalSecurite: EvenementSecurite[];   // écart E17
  journalActivite?: { id: number; le: string; utilisateurId: number; login: string; agenceId: number | null; activite: string }[];   // registre T269
  impressions?: { document: string; objet: number; exemplaire: number; par: number; le: string }[];   // point bloquant B12 : original puis duplicatas (registre T215)
  declarationsCip: { type: string; objetId: number; dateEvenement: string; declareLe: string; reference: string; declarePar: number }[];
  interdictionsJudiciaires?: InterdictionJudiciaire[];   // loi 18/019, art. 91
  infractionsBlanchiment?: InfractionBlanchiment[];   // Instr. BCC 52, art. 24 et 25 (choix du porteur q04)
  remettants?: (Omit<Representant, "photo" | "specimen" | "copiePiece" | "copiePouvoir"> & { operationId: number; copiePiece: string; saisiPar: number })[];   // Instr. BCC 15, art. 9 et 61 ; loi 22/068, art. 32
  consultationsSrcc?: { compteId: number; consulteLe: string; reponse: string; par: number }[];   // registre E06-2 (Instr. BCC 52, art. 13)   // écart E06   // S46, S42, S43
  banques: { id: number; code: string; libelle: string; compteLiaison: string; adresse: string; congolaise?: boolean }[];   // S58 ; Instr. BCC 002, art. 15 (T318)
  budget: Record<string, LigneBudget[]>;
  referentiels: Record<string, Record<string, LigneBudget[]>>;   // replica/referentiels.json : taxes (S104), tiers (S103), paie, immobilisations
  credit: Record<string, LigneBudget[]>;
  ordres: { id: number; code: string; libelle: string; actif: boolean }[];   // S22
  degreOrdres: Record<number, number>;
  modelesCredit: { id: number; libelle: string; actif: boolean; comptes: { degre: number; terme: number; compteCapital: string; compteInterne: string; compteInteret: string }[] }[];   // S26
  produitsCredit: (Record<string, unknown> & { id: number; frais: { typeFrais: string; nature: string; valeur: number; compte: string }[] })[];   // S23   // S21 Degré Crédit : rang du degré -> ordre de remboursement (S22)   // S21 : référentiel crédit, par onglet (Zone Credit : zones de la fiche client)   // S19 : huit référentiels du budget, par page
  listes: LigneListe[];   // moteur des listes simples : S14, S14a à S14n
  numerotation: Record<string, RegleNumerotation>;   // S15, par institution
  affectations: AffectationGuichet[];   // S10
  numerotationCompte: RegleNumeroCompte | null;   // S17
  numerotationPiece: ReglePieceEtat | null;   // S29
  agents: AgentAgence[];   // S33
  feries: { date: string; description: string; exercice: number }[];   // S34, jours fériés variables
  devises: { code: string; libelle: string; unite: string; subdivision: number }[];   // S35
  typesMonnaie: { id: number; libelle: string }[];   // S35
  elementsFacture: { id: number; libelle: string; compte: string; taux: number; tauxA: number; tauxNA: number; retenue: boolean; actif: boolean; supprime: boolean }[];   // S36
  typesCommande: { id: number; code: string; libelle: string; supprime: boolean }[];   // S36, Référence Commande
  historiqueProfils: { utilisateurId: number; profilId: number; debut: string; fin: string; par: number | null }[];   // S06, Historique profil
  profils: { id: number; code?: Role; nom: string; description: string; supprime: boolean; droits: string[]; secondFacteur?: boolean }[];   // S03 ; code : rôle du profil de départ (registre S03-1)
  monnaies: { devise: string; valeur: number; typeId: number }[];   // S35 : coupures, valeur en unités
  operationsDiverses: { id: number; sens: "PRODUIT" | "CHARGE"; compte: string; libelle: string; statut: "ACTIF" | "INACTIF" }[];   // S31
  journaux: { id: number; code: string; libelle: string; type: string; actif: boolean; supprime: boolean }[];   // S30
  comptesInstitution: CompteInstitution[];
  comptesUtilisation?: { pcci: string; objet: string; categorie: string; numero: string }[];   // lot 10 : comptes d'utilisation ouverts par le logiciel (T167 à T170)   // S102 : comptes divisionnaires ouverts par l'institution (PCCI § 9)
  comptesBancaires: { id: number; banqueId: number; compte: string; libelle: string; numeroBancaire: string; devise: Devise; journalId: number; contactNom: string; contactNomComplet: string; contactTelephone: string; comptePenalite?: string; contactAdresse?: string }[];
  consentements: { id: number; tiersId: number; code: string; dateDebut: string; dateFin: string; commentaire: string; bic?: boolean; demandeId?: number; engagementId?: number; compteId?: number }[];   // S50 ; Instr. BCC 65, art. 16 à 18
  operationsBanque: OperationBanque[];   // S52
  operationsCompta: OperationCompta[];   // S109, S116, S117
  rapprochements: Rapprochement[]; lettrages: Lettrage[]; remboursementsAnnules: RemboursementAnnule[];   // S110, S119, S142
  budgetValeurs: BudgetValeur[];
  calculsPeriodiques: { type: "tenue_compte" | "interet_dav"; exercice: number; mois: number; compteId: number; base: number; montant: number; retenue: number; devise: Devise; ecritureId: number; par: number }[];   // S128
  paieEmployes: PaieEmploye[];   // S133
  immoBiens: ImmoBien[];   // S137
  immoMouvements: { id: number; bienId: number; type: "affectation" | "transfert" | "liberation"; ancienDetenteurId: number | null; nouveauDetenteurId: number | null; ancienneLocalisationId: number | null; nouvelleLocalisationId: number | null; date: string; par: number }[];   // S138
  immoAmortissements: { id: number; bienId: number; exercice: number; dotation: number; cumul: number; vnc: number; ecritureId: number | null; par: number; le: string }[];   // S139
  immoInventaires: { id: number; bienId: number; etat: string; date: string; observation: string; par: number }[];   // S139
  immoSorties: { id: number; bienId: number; type: string; date: string; observation: string; vnc: number; cumul: number; ecritureId: number; par: number; prixCession?: number; compteContrepartie?: string; decisionConseil?: string }[];   // S139
  activationsUtilisateurs?: { utilisateurId: number; actif: boolean; motif: string; par: number; le: string }[];   // S05 : désactivations (registre S05-4)
  paieMaquette: { id: number; employeId: number; rubriqueId: number; montant: number; session: string; active: boolean; intersession: boolean; permanente: boolean; saisiPar: number }[];   // S134
  paieRetenues: { id: number; employeId: number; typeId: number; session: string; montant: number; duree: number; statut: "saisie" | "visee"; saisiPar: number; visePar: number | null }[];   // S135
  paieSessions?: PaieSession[];   // calcul de la paie, une par session et par agence (registre T251)
  periodesCloturees: { annee: number; mois: number; le: string; par: number }[];   // S127 : clôture informatique mensuelle (PCCI § 3.4)   // S124, S125 : une valeur par budget, type, période, ligne budgétaire et compte
  commandesFournisseurs: CommandeFournisseur[]; facturesFournisseurs: FactureFournisseur[]; reglementsFournisseurs: ReglementFournisseur[];   // S107
  chequesClients: ChequeClient[];   // S59
  chequiers: Chequier[];   // S60
  emprunts: Emprunt[];   // S61
  depotsTerme: DepotTerme[];   // S65
  plansEpargne: PlanEpargne[];   // S69
  examens: Examen[];   // écart E01, examen renforcé
  /** Registre des déclarations de soupçon (loi 22/068, art. 92 à 94) */
  declarationsSoupcon?: { id: number; numero: number; tiersId: number | null; nature: "operation" | "a_executer" | "tentative"; description: string; personnes: string; raisons: string; delai: string;
    transmiseLe: string; moyen: "ecrit" | "numerique" | "electronique" | "telephone"; confirmeeLe: string; accuseReference: string; accuseLe: string; saisiPar: number }[];
  /** Déclarations systématiques notées (loi 22/068, art. 92 bis, al. 3 ; registre T38) */
  declarationsSystematiques?: { tiersId: number; annee: number; mois: number; sens: "entree" | "sortie"; totalUsd: number; operations: number; declareLe: string; reference: string; declarePar: number }[];
  dossiersPpe: DossierPpe[];   // écart E02, personnes politiquement exposées
  relevesEdites: { numero: number; compteId: number; du: string; au: string; editePar: number }[];   // S64 : trace des relevés remis
  remboursementsEmprunt: RemboursementEmprunt[];
  chequesInstitution: ChequeInstitution[];
  typesProcuration: { id: number; libelle: string }[];   // S47
  procurations?: (Procuration & { copieActeImage: string; copiePieceImage: string; creePar: number; creeLe?: string })[];   // S47, confrontation du 21/11/2026, E2
  supprimes: { table: string; ligne: unknown; le: string; par: number | null }[];   // registre T02 : lignes supprimées, gardées pour l'historique
  lieux: LigneLieu[];   // S20 : Localisation, découpage de la RDC
  groupesSolidaires: { id: number; code: string; nom: string; tiersId?: number }[];      // S44 ; tiersId : la fiche du groupe (plan 3.12)
  membresGroupes: { groupeId: number; tiersId: number }[];
  fraisClient: { tiersId: number; fraisId: number; montant: number }[];   // S41 : montant propre à un client
  images: Record<number, { photo?: string; signature?: string; copiePiece?: string; justificatifAdresse?: string; copieHabilitation?: string }>;   // photo et specimen chargés à l'enrôlement
}

export class ErreurMetier extends Error {
  constructor(message: string, public source?: string) { super(message); this.name = "ErreurMetier"; }
}
/** Session fermée (inactivité, durée dépassée, déconnexion par l'administrateur) : pendant le verrou, les écrans gardent ce qu'ils montrent (registre T243) */
export class SessionFermee extends ErreurMetier {
  constructor(message = "Session fermée. Reconnectez-vous.") { super(message); this.name = "SessionFermee"; }
}

/** S15 (manuel p. 23, capture p. 24) : Paramétrages liés aux clients */
export interface RegleNumerotation {
  prefixe: { actif: boolean; valeur: string };
  suffixe: { actif: boolean; valeur: string };
  institution: { actif: boolean; position: number };
  agence: { actif: boolean; position: number };
  categorie: { actif: boolean; position: number };
  position: number;
  compteur: number;
  ordre: string[];
}

/** S10 (manuel p. 20, 96 et 110) : guichet affecté à un utilisateur ; fin renseignée au retrait */
export interface AffectationGuichet {
  id: number; utilisateurId: number; guichetId: number; voirSolde: boolean; voirSoldeVip: boolean;
  debut: string; fin?: string; ajoutePar: number; retirePar?: number;
}

/** Moteur des listes simples (COMPLEMENTS § 7.2) : une valeur d'une page de Info de base > Client > Général (manuel p. 23) ; actif à false = supprimée (p. 12) */
export interface LigneListe { id: number; liste: string; code: string; libelle: string; parentId?: number; actif: boolean }

/** S102 (manuel p. 122 et 146) : options d'un compte du plan */
export interface OptionsCompte {
  ouvert: boolean; bloque?: boolean; saisissable: boolean; saisieAnalytique: boolean; saisieEcheance: boolean; lettrageAuto: boolean; saisieTiers: boolean;
  immobilisation: boolean; compteTaxe: boolean; compteTaxable: boolean; typeSuivi: string;
  autorisationBcc?: string;   // B19 : autorisation préalable de la BCC pour une opération hors nomenclature du PCCI (Instr. BCC 006, art. 3)
  reseau?: boolean;   // « Appartenance au réseau » (PCCI § 10.3) : opérations avec la faîtière, les affiliées du même réseau, les fonds de garantie du réseau (T235)
}
export type CompteInstitution = OptionsCompte & { numero: string; libelle: string; classe: number; nature?: string };   // nature : actif, passif, charge, produit, hors bilan

/** S17 (manuel p. 26) : Prefixe, Suffixe, Position ; le N° Client est toujours présent */
export interface RegleNumeroCompte { prefixe: boolean; suffixe: boolean; position: number }

/** S19 : une ligne d'un référentiel du budget (champs décrits par CATALOGUE_BUDGET) */
export type LigneBudget = Record<string, unknown> & { id: number; actif: boolean };

/** S20 : un lieu de Localisation (pays, province, ville ou territoire, commune / secteur / chefferie, quartier ou groupement) */
export type NiveauLieu = "pays" | "province" | "ville" | "commune" | "quartier";
export interface LigneLieu { id: number; parentId: number | null; niveau: NiveauLieu; nom: string; nature?: string; nationalite: string; code: string; zone: string; actif: boolean;
  obstacleLbc?: boolean }   // nature : Ville ou Territoire (registre S20-8) ; obstacleLbc : pays marqué (loi 22/068, art. 52, 4° ; registre T306)

/** S27 : produit d'épargne (manuel p. 40) ; montants en unités mineures */
export interface ProduitEpargne extends Produit {
  id: number; numero: number; famille: "EPARGNE" | "BLOQUE" | "TONTINE"; soldeMinimum: number; retraitMaxJour: number | null; nbMaxComptes: number;
  afficherAdhesion: boolean; actif: boolean; virementPrelevement: boolean; operer: boolean; depotCheque: boolean; caution: boolean; nantissement: boolean;
  tenueCompte: boolean | null; calculerInteret: boolean; soldeNegatif: boolean; repartitionGroupe: boolean; supprime: boolean;
  tauxInteret?: string;   // registre S27-5 : taux du produit, affiché au plan d'épargne (S69)
  tauxNegociable?: boolean;   // registre T142 : taux du DAT négociable selon la politique de l'institution
  categorie?: "Epargne" | "Courant" | "DAT" | "Bloqué" | null; compteLie?: string | null; typesClient?: number[];   // S28
}

/** S29 : règle du numéro de pièce ; positions des éléments (Institution à 0 quand sa case n'est pas cochée) */
export type ReglePieceEtat = { institution: boolean; positions: Record<"INSTITUTION" | "AGENCE" | "JOURNAL" | "COMPTEUR", number> };

/** S33 : gestionnaire, sensibilisateur ou commercial d'agence (manuel p. 43) */
/** S33 : un agent, ses rôles cochés et l'utilisateur lié (plan d'allègement, point 2.20). « role » : ancienne forme, un rôle par ligne. */
export interface AgentAgence { id: number; role?: "gestionnaire" | "sensibilisateur" | "commercial"; gestionnaire?: boolean; sensibilisateur?: boolean; commercial?: boolean;
  utilisateurId?: number | null; agenceId: number | null; nom: string; prenom: string; sexe: "M" | "F"; portable: string; actif: boolean;
  naissance?: string; lieuNaissance?: string; profession?: string; rue?: string; email?: string; bp?: string; telephoneFixe?: string }

/** S85 : analyse financière, allégée ou développée (registre CR-11, S85-1 à S85-6) */
export interface AnalyseFinanciere {
  id: number; numero: string; type: "allegee" | "developpee"; tiersId: number; produitId: number; montant: number; duree: number; objet: string;
  donnees: Record<string, unknown>; echeanceMensuelle: number; avis: "favorable" | "reserve" | "defavorable"; montantRecommande: number | null;
  dureeRecommandee: number | null; commentaire: string; creePar: number; creeLe: string;
}

/** S86 à S88 : demande de crédit, contrôlée puis approuvée (registre S86, S87, S88, CR-8) */
export interface DemandeCredit {
  id: number; numero: string; tiersId: number; produitId: number; devise: Devise; analyseId: number | null; cycleId: number | null; provinceId: number; villeId: number; communeId?: number | null;
  nbHommes: number; nbFemmes: number; montantHommes: number; montantFemmes: number; nbGroupes: number; montant: number; duree: number;
  parts: { membre: string; montant: number; representantId?: number }[]; statut: "saisie" | "controlee" | "approuvee" | "rejetee" | "mise_en_place"; creeLe: string; saisiPar: number;
  controlePar: number | null; approuvePar: number | null; approuveLe?: string; montantApprouve: number | null; consultationCrLe: string; consultationCrRef: string;
  accordConseilRef: string; accordBccRef: string; accordFaitiereRef?: string;   // Instr. BCC 0011, art. 8 (T273)
  // Plan d'allègement, point 6.1 : ce que la mise en place demandait se saisit à la demande ; vérification et décision portent avis et motif
  differe?: number; objetId?: number | null; usagePrecis?: string; compteEpargneId?: number | null; compteSolidariteId?: number | null; assureurId?: number | null;
  ligneBudgetId?: number | null; controleLe?: string; verificationMotif?: string; decisionMembres?: { nom: string; avis: "accepte" | "refuse" }[]; decisionPv?: string;
  decisionMotif?: string; refusNiveau?: "responsable_credit" | "comite" | null; appelDecision?: "accorde" | "confirme" | null; appelReference?: string; appelLe?: string;
}

/** S89 : crédit mis en place, avec son échéancier et son TEG (registre S89, CR-6, CR-8, CR-24) */
export interface CreditPret {
  id: number; demandeId: number; numero: string; tiersId: number; produitId: number; montant: number; devise: Devise; duree: number; nombreTraites: number;
  differe: number; periodicite: string; tauxInteret: string; tauxDiffere: string; dateEffet: string; dateDebut: string; cycleId: number | null; zoneId: number;
  agentId: number; ligneBudgetId: number | null; ligneFinancement: string; bailleur: string; structure: string; compteEpargneId: number | null;
  compteSolidariteId: number | null; epargneObligatoire: number; fondsSolidarite: number; frais: number; assurance: number; assureurId: number | null;
  objetId: number; usagePrecis?: string; tegR: number | null; tegA: number | null; parts: { membre: string; montant: number }[];
  penaliteRetard?: number; penaliteAnticipation?: number; interetAnticipation?: boolean;   // V054-1 : conditions de pénalité figées à la mise en place (Code civil, livre III, art. 33 et 50 ; registre T380)
  fraisDetail?: { libelle: string; compte: string; montant: number }[];   // V019-1 : lignes de frais figées à la mise en place (Instr. BCC 38, art. 3, al. 2 ; registre T351)
  statut: "mis_en_place" | "vise" | "refuse" | "debloque" | "solde" | "passe_en_perte"; misEnPlacePar: number; misEnPlaceLe: string; debloqueLe: string;
  interetsCourus?: number;   // B8 : intérêts courus non échus déjà passés aux créances rattachées (PCCI § 6.4)
  contratRemisLe?: string; contratRemisPar?: number;   // Instr. BCC 40, art. 14, al. 1 (q20)
  fraisEncaissesLe?: string; fraisEncaissesPar?: number; ecritureDeblocageId?: number; modeDeblocage?: "caisse" | "banque" | "epargne"; chequeDeblocage?: string;
  echeancier: { rang: number; date: string; capital: number; interet: number }[];
  degreComptable?: number; provision?: number; degreProvision?: number | null; provisionneLe?: string; radieLe?: string;   // S99
  interetsHorsBilan?: number;   // CR-19 : intérêts non réglés d'un crédit litigieux, suivis en 0630
  decisionBcc?: string; provisionImposee?: number;   // Instr. BCC 003, art. 13, al. 2 : décision de la BCC, provision imposée (q11)
  criseEstLe?: string; criseEstPar?: number;   // client touché par la crise sécuritaire à l'Est (Instr. BCC 44, art. 3 à 5 ; registre T373)
}

/** S76, S55 : un remboursement de crédit, sa répartition (registre S76, CR-7, CR-20) */
export interface RemboursementCredit {
  id: number; creditId: number; ecritureId: number; operationId: number | null; date: string; montant: number; repartition: Record<string, number>;
  modifie: boolean; mandataire: string; mode: "caisse" | "banque" | "compensation" | "epargne"; compteBancaireId: number | null; saisiPar: number;
  ordreClient?: string;   // T1 : référence de l'ordre du client pour un prélèvement sur son épargne (Code civil, livre III, art. 185, 2°)
  echeancesAvant?: { rang: number; capital: number; interet: number }[];   // échéances d'avant un remboursement anticipé : elles reviennent si le règlement est annulé (S142)
}
/** S110 : rapprochement bancaire enregistré (historique S112) ; S119 : lettrage ; S142 : règlement de crédit annulé */
export interface Rapprochement { id: number; compteBancaireId: number; du: string; au: string; soldeDebut: number; soldeReleve: number; soldeComptable: number; suspensDebit: number;
  suspensCredit: number; ecart: number; preparePar: number; date: string; lignes: string[] }
export interface Lettrage { id: number; compte: string; code: string; montant: number; lettrePar: number; lignes: string[] }
export interface RemboursementAnnule extends RemboursementCredit { ecritureAnnulation: number; annulePar: number; annuleLe: string }

/** S94 : caution ou dépôt de garantie d'un crédit (registre S94, CR-21) */
/** A4 et P3 (confrontation du 21/11/2026) : nantissement du matériel professionnel (loi 11/020, art. 49 à 51) ; la dernière inscription est en vigueur */
export interface NantissementMateriel {
  id: number; creditId: number; acte: "authentique" | "sous_seing_prive"; requerant: string; description: string; emplacement: string; deplacable: boolean; montant: number;
  exigibilite: string; registre: string; inscriptions: { numero: string; date: string; par: number }[]; ajouteLe: string; ajoutePar: number; libereLe: string; liberePar: number | null;
}
export interface GarantieCredit {
  id: number; creditId: number; type: "caution" | "depot_garantie" | "hypotheque"; cautionId: number | null; compteId: number | null; montant: number; libere: number;
  blocageId: number | null; ajouteLe: string; ajoutePar: number; ecritureId: number | null; libereeLe: string;
  fusionCompte?: boolean;   // dépôt de garantie sous convention de fusion de compte en cas d'impayés (Instr. BCC 002, art. 15 ; T318)
  description?: string; inscriptionNumero?: string; inscritLe?: string;   // hypothèque : bien, inscription (PCCI § 10.8 ; Instr. BCC 34, tableau, V.7 ; T347)
}

/** S90 : visa d'un niveau (registre S90, CR-4, CR-5) */
export interface VisaCredit { creditId: number; niveau: "responsable_credit" | "comite" | "service_financier"; avis: "accepte" | "refuse"; par: number; le: string;
  motif: string; referencePv: string; membres: { nom: string; avis: "accepte" | "refuse" }[];
  appelDecision?: "accorde" | "confirme"; appelReference?: string; appelLe?: string }   // B29 : appel devant le Conseil d'administration (Instr. BCC 007, art. 18)

// S98 : balance âgée générée à une date (Instr. BCC 003, art. 2 à 9)
export type BalanceAgee = { id: number; date: string; lanceLe: string; lancePar: number; lignes: { creditId: number; tiersId: number; produitId: number; agentId: number | null;
  devise: string; montant: number; capitalRestant: number; capitalImpaye: number; interetImpaye: number; joursRetard: number; degre: number;
  classe: "sain" | "impaye" | "douteux" | "irrecuperable" | "proroge" | "contentieux"; assimile: boolean }[] };

/** S133 : Paie > Personnel > Nouvel employé (onglets Informations générales, Classification, Affectation, Contrat ; manuel p. 276, captures GRH p. 201 à 206) */
/** Bulletin de paie d'un employé pour une session (registre T251 à T254 ; comme serveur/noyau/paie_calcul.py) */
export interface BulletinPaie {
  employeId: number; matricule: string; nomPrenoms: string; categorie: string; fonction: string; typeEmploye: string; personnesACharge: number; numeroSecuriteSociale: string;
  gains: { libelle: string; montant: number; nature: "remuneration" | "nature" | "logement" | "indemnite" }[];
  brut: number; remuneration: number; baseCnss: number; cnss: number; imposable: number; irpp: number; retenues: { libelle: string; compte: string; montant: number }[]; net: number;
  employeur: { cnss: { libelle: string; taux: number; montant: number }[]; inpp: number; onem: number };
}
export interface PaieSession { id: number; agenceId: number; session: string; bulletins: BulletinPaie[]; parametres: { effectif: number; tauxInpp: number }; operationId: number; saisiPar: number; saisiLe: string }
export interface PaieEmploye {
  id: number; agenceId: number | null; matricule: string; numeroSecuriteSociale: string; sexe: string; civilite: string; nom: string; prenoms: string; nomJeuneFille: string;
  situationMatrimoniale: string; dateNaissance: string; lieuNaissance: string; nationalite: string; groupeSanguin: string; contact1: string; contact2: string; adresse: string;
  email: string; bp: string; profession: string; personneAPrevenir: string; dateDebutCarriere: string; dateEmbauche: string; personnesACharge: number;
  personnes: { id: number; nom: string; prenoms: string; dateNaissance: string; conjoint: boolean; employe: boolean; enfantPropre: boolean }[];
  categorieId: number | null; classeId: number | null; echelonId: number | null; salairePredefini: string; salaireBase: number | null; surSalaire: number | null;
  dateReferenceAnciennete: string; tauxAnciennete: string; dureeAnciennete: number | null; montantAnciennete: number | null; congesDus: number | null; grilles: number[];
  centreId: number | null; poste: string; fonction: string;
  typeContrat: string; typeEmploye: string; dateDebutContrat: string; dateFinContrat: string; modeleContrat: string; creePar: number; creeLe: string;
}

/** S137 : Immobilisations > Création de bien (capture « Création de Bien immobilier ») */
export interface ImmoBien {
  id: number; actif: boolean; numeroPiece: string; dateOperation: string; codification: string; refConstructeur: string; categorieId: number; familleId: number; libelle: string;
  dateAcquisition: string; dureeVie: number; utilisationId: number; localisationId: number; dateMiseService: string; fournisseurId: number | null; factureId: number | null;
  montantTtc: number; tva: number; prixAcquisition: number; amortissable: boolean; subventionne: boolean; immatriculation: string; chassis: string; carburant: string;
  titreFoncier: string; description: string; statut: "LIBRE" | "AFFECTE" | "SORTI"; detenteurId: number | null; creePar: number;
  autorisationBcc?: string;   // Instr. BCC 41, art. 33 : acquisition au-delà de 10 % des fonds propres de base
  decisionConseil?: string;   // Instr. BCC 007, art. 17 : décision du Conseil au-delà du seuil du manuel des procédures (choix q23)
}
