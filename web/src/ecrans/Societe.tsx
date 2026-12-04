import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../donnees/acces";
import { type InfoSociete } from "../donnees/api";
import { BlocAdresse, composerAdresse } from "../composants/Adresse";
import type { Adresse } from "../donnees/types";
import { useDonnees, message } from "../lib/useDonnees";
import { Champ, ChampDate, Chargement, Dialogue, Textes, type Boite, Paginee, Formulaire } from "../composants";
import { fr } from "../lib/dates";
import { decimal, lireMontant, montant } from "@design/montant.js";

const PAGES = [["societe", "Information Société"], ["agence", "Agence"]] as const;   // la zone passe dans « Agents et zones », les fonds propres dans les normes (plan d'allègement, point 2.21)

/** S32 : Paramétrage > Info société (manuel Microfina++, p. 42) : pages Information Societe, Agence, Zone */
export default function InfoSocietePage() {
  const [params, setParams] = useSearchParams();
  const page = PAGES.some(([p]) => p === params.get("page")) ? params.get("page")! : "societe";
  return (
    <>
      <h2>Information société</h2>
      <div className="onglets" role="tablist" aria-label="Information société">
        {PAGES.map(([p, nom]) => <button key={p} type="button" role="tab" id={`onglet-${p}`} aria-controls={`volet-${p}`} aria-selected={p === page}
          onClick={() => setParams(p === "societe" ? {} : { page: p })}>{nom}</button>)}
      </div>
      {page === "societe" && <InformationSociete />}
      {page === "agence" && <Agences />}
    </>
  );
}

function InformationSociete() {
  const [f, setF] = useState<InfoSociete | null>(null);
  const [part, setPart] = useState<string | null>(null);   // valeur nominale de la part, saisie en CDF (registre T134)
  const [boite, setBoite] = useState<Boite | null>(null);
  const [relu, setRelu] = useState(0);
  const { donnees } = useDonnees(() => api.societe.lire(), [relu]);
  if (!donnees) return <Chargement />;
  const v: InfoSociete = f ?? donnees.institution;
  const maj = (x: Partial<InfoSociete>) => setF({ ...v, ...x });
  const texte = (k: keyof InfoSociete, libelle: string, classe = "saisie") => (
    <Champ libelle={libelle}>{(p) => <input {...p} className={classe} value={String(v[k] ?? "")} onChange={(e) => maj({ [k]: e.target.value })} />}</Champ>);
  function choisirLogo(fichier: File | undefined) {
    if (!fichier) return;
    if (!["image/png", "image/jpeg"].includes(fichier.type)) { setBoite({ type: "erreur", message: "Logo : une image PNG ou JPEG." }); return; }
    if (fichier.size > 200_000) { setBoite({ type: "erreur", message: "Logo : image trop lourde (200 Ko au plus)." }); return; }
    const r = new FileReader(); r.onload = () => maj({ logo: String(r.result) }); r.readAsDataURL(fichier);
  }
  const enregistrer = () => setBoite({ type: "confirmation", message: "Voulez-vous vraiment enregistrer ?", oui: async () => {
    try { await api.societe.enregistrer({ ...v, journeeMax: /^\d+$/.test(String(v.journeeMax)) ? Number(v.journeeMax) : null,
      valeurPart: part === null ? v.valeurPart : part.trim() ? lireMontant(part) : null }); setF(null); setPart(null); setRelu((x) => x + 1); setBoite({ type: "succes", message: "Enregistré avec succès !" }); }
    catch (x) { setBoite({ type: "erreur", message: message(x) }); }
  } });
  return (
    <section className="bloc pile" id="volet-societe" role="tabpanel" aria-labelledby="onglet-societe"><Formulaire className="pile" envoyer={enregistrer}>
      <fieldset className="cadre-champs">
        <legend>Info générale</legend>
        <div className="grille-deux">
          <div className="pile champs-a-gauche">
            {texte("code", "Code Institution : *", "saisie code")}
            {texte("denomination", "Dénomination *")}
            <Champ libelle="Type base : *">{(p) => <select {...p} className="saisie" value={v.typeBase} onChange={(e) => maj({ typeBase: e.target.value })}>
              <option value=""></option>{donnees.types.map((t: { code: string; libelle: string }) => <option key={t.code} value={t.code}>{t.libelle}</option>)}</select>}</Champ>
            <Champ libelle="Description :">{(p) => <textarea {...p} className="saisie" rows={3} value={v.description} onChange={(e) => maj({ description: e.target.value })} />}</Champ>
            {texte("directeur", "Directeur :")}
            {texte("agrement", "N° Agrément", "saisie code")}
            {/* Instr. BCC 41, art. 5, 60 et 61 : dissolution volontaire autorisée par la BCC ; la mention suit l'agrément pendant la liquidation (registre T376) */}
            <label className="case"><input type="checkbox" checked={!!v.enDissolution} onChange={(e) => maj({ enDissolution: e.target.checked })} /><span>En phase de dissolution</span></label>
            {texte("codeEtablissement", "Code établissement (BCC) :", "saisie code")}
            {/* Registre T273 : changer de catégorie, modifier les statuts ou s'affilier à une faîtière demande l'autorisation préalable de la BCC (Instr. BCC 41, art. 4, 5 et 31) */}
            {texte("autorisationModifReference", "Autorisation BCC de la modification :", "saisie code")}
            <ChampDate libelle="Date de l'autorisation :" valeur={String(v.autorisationModifLe ?? "")} onChange={(x) => maj({ autorisationModifLe: x })} />
            {/* Instr. BCC 008, art. 22, al. 2 ; Instr. BCC 41, art. 38 : fusion de fonctions de contrôle autorisée par la BCC (choix q24) */}
            {texte("fusionControleReference", "Autorisation BCC de fusion des fonctions de contrôle :", "saisie code")}
            <ChampDate libelle="Date de l'autorisation de fusion :" valeur={String(v.fusionControleLe ?? "")} onChange={(x) => maj({ fusionControleLe: x })} />
            {/* Instr. BCC 007, art. 17 : seuil du manuel des procédures relatif aux immobilisations, au-delà le Conseil décide (choix q23) */}
            <Champ libelle="Seuil des immobilisations (décision du Conseil) :">{(p) => <span className="avec-unite"><input {...p} className="saisie montant" inputMode="numeric"
              value={v.seuilImmoConseil === null || v.seuilImmoConseil === undefined ? "" : String(v.seuilImmoConseil)}
              onChange={(e) => { const x = e.target.value.replace(/\D/g, ""); maj({ seuilImmoConseil: x ? Number(x) : null }); }} /><span>CDF</span></span>}</Champ>
            {/* Instr. BCC 40, art. 14 : coordonnées de l'Unité de traitement des plaintes, reprises dans le contrat de crédit (registre T216) */}
            {texte("plaintesContact", "Unité des plaintes (contact) :")}
            <Champ libelle="Journée Maxi ouvert : *">{(p) => <input {...p} className="saisie code" inputMode="numeric" value={String(v.journeeMax ?? "")}
              onChange={(e) => setF({ ...v, journeeMax: e.target.value as unknown as number })} />}</Champ>
            {texte("ifu", "NIF")}
            {texte("nrc", "NRC")}
            {/* Police d'assurance de la trésorerie : déclarée une fois, lue par les normes prudentielles (Instr. BCC 002 ; registre SN01-4) */}
            {texte("assuranceAssureur", "Assurance de la trésorerie : assureur")}
            {texte("assurancePolice", "Assurance de la trésorerie : n° de police", "saisie code")}
            <ChampDate libelle="Assurance de la trésorerie : échéance" valeur={String(v.assuranceEcheance ?? "")} onChange={(x) => maj({ assuranceEcheance: x })} />
            {(v.typeBase === "coopec" || v.typeBase === "faitiere") && texte("delegationAdmission", "Délégation d'admission (décision du CA) :")}
            {(v.typeBase === "coopec" || v.typeBase === "faitiere") && texte("faitiereAffiliation", "Faîtière d'affiliation :")}   {/* une COOCEC affiliée à une Fédération est assujettie (Instr. BCC 0011, art. 1er ; registre T273) */}
            {(v.typeBase === "coopec" || v.typeBase === "faitiere") && texte("membresAuxiliaires", "Membres auxiliaires (article des statuts) :")}
            {/* Part sociale : valeur nominale des statuts et sa date d'effet (loi 002/2002, art. 20 ; plan d'allègement, point 2.18 ; registre T134) */}
            {(v.typeBase === "coopec" || v.typeBase === "faitiere") && <>
              <Champ libelle="Valeur nominale de la part (CDF) :">{(p) => <input {...p} className="saisie montant" inputMode="decimal" autoComplete="off"
                value={part ?? (v.valeurPart ? decimal.format(v.valeurPart / 100) : "")} onChange={(e) => setPart(e.target.value)} />}</Champ>
              <ChampDate libelle="Date d'effet (statuts) :" valeur={String(v.partEffet ?? "")} onChange={(x) => maj({ partEffet: x })} />
            </>}
          </div>
          <div className="pile champs-a-gauche">
            <BlocAdresse valeur={v} maj={(x) => maj(x)} arbre={donnees.arbreLieux} requis ajouterQuartier={api.adresse.ajouterQuartier} />
            {texte("email", "email :")}
            {texte("bp", "BP", "saisie code")}
            {texte("telephoneFixe", "Téléphone fixe :")}
          </div>
        </div>
        <fieldset className="cadre-champs pile">
          <legend>Logo</legend>
          <label className="bouton secondaire choisir-fichier">Choisir un fichier<input type="file" accept="image/png,image/jpeg" className="sr-only" onChange={(e) => choisirLogo(e.target.files?.[0])} /></label>
          <span>APERCU LOGO</span>
          {v.logo ? <img src={v.logo} alt="Logo de l'institution" className="apercu-logo" /> : <div className="apercu-logo" aria-hidden="true" />}
        </fieldset>
      </fieldset>
      <fieldset className="cadre-champs">
        <legend>Info sécurité</legend>
        <div className="grille-deux">
          <Champ libelle="Longueur minimale du mot de passe :">{(p) => <input {...p} className="saisie code" readOnly value={String(donnees.securite.motDePasseMin)} />}</Champ>
          <Champ libelle="Essais de connexion refusés avant blocage :">{(p) => <input {...p} className="saisie code" readOnly value={`${donnees.securite.essais} en ${donnees.securite.fenetreMinutes} minutes`} />}</Champ>
          <Champ libelle="Verrouillage après inactivité :">{(p) => <input {...p} className="saisie code" readOnly value={`${(donnees.securite as { inactiviteMinutes?: number }).inactiviteMinutes ?? 15} minutes`} />}</Champ>
        </div>
      </fieldset>
      <div className="actions-onglets"><button className="bouton" type="submit">Enregistrer</button></div>
      <Textes sources={["Manuel Microfina++, p. 42 : « Information société, Agence et zone, puis renseigner successivement sans omettre les champs obligatoires avec la possibilité d'intégrer le logo de l'institution » ; capture : Code Institution*, Dénomination*, Type base*, Description, Directeur, N° Agrément, Journée Maxi ouvert*, Compte Hors Bilan 1, I.F.U (NIF en RDC, demande du porteur du 13/11/2026), Pays, Ville, Quartier*, Rue / Maison (Commune entre Ville et Quartier : demande du porteur du 13/11/2026, découpage de S20), email, BP, Telephone fixe, Adresse, Hors Bilan 2, Logo (Choisir, APERCU LOGO), Liste institution",
        "Loi 002/2002 (COOPEC, structures faîtières) ; loi 11/020, art. 11 (sociétés de microfinance, entreprises de micro-crédit) : Type base",
        "PCCI § 9 : classe 0, comptes de hors bilan",
        "Loi 002/2002, art. 22, 6° : le Conseil d'Administration admet les membres ; sa décision de déléguer l'admission au visa se note ici (écart E05)"]} />
      <Dialogue boite={boite} fermer={() => setBoite(null)} />
    </Formulaire></section>
  );
}

type SaisieAgence = Adresse & { code: string; codeRib: string; nom: string; autorisationReference: string; autorisationLe: string; fuseau: string; siege: boolean };
const AGENCE_VIDE: SaisieAgence = { code: "", codeRib: "", nom: "", autorisationReference: "", autorisationLe: "", fuseau: "Africa/Kinshasa", siege: false, pays: "", province: "", ville: "", commune: "", quartier: "", rue: "", numeroRue: "" };
function Agences() {
  const [f, setF] = useState<SaisieAgence>(AGENCE_VIDE);
  const [choisi, setChoisi] = useState<number | null>(null);
  const [boite, setBoite] = useState<Boite | null>(null);
  const [relu, setRelu] = useState(0);
  const { donnees } = useDonnees(() => api.societe.lire(), [relu]);
  if (!donnees) return <Chargement />;
  const effacer = () => { setF(AGENCE_VIDE); setChoisi(null); };
  const confirmer = (texte: string, faire: () => Promise<unknown>) => setBoite({ type: "confirmation", message: texte, oui: async () => {
    try { await faire(); effacer(); setRelu((x) => x + 1); setBoite({ type: "succes", message: "Enregistré avec succès !" }); }
    catch (x) { setBoite({ type: "erreur", message: message(x) }); }
  } });
  const choisir = (a: SaisieAgence & { id: number }) => { setChoisi(a.id); const { id: _id, ...x } = a; setF({ ...AGENCE_VIDE, ...x }); };
  return (
    <section className="bloc pile" id="volet-agence" role="tabpanel" aria-labelledby="onglet-agence"><Formulaire className="pile" envoyer={() => confirmer(choisi === null ? "Voulez-vous vraiment enregistrer ?" : "Voulez-vous vraiment modifier ?",
          () => api.societe.enregistrerAgence(f, choisi ?? undefined))}>
      <div className="ligne-champ">
        <Champ libelle="Code : *">{(p) => <input {...p} className="saisie code" value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} />}</Champ>
        {/* Instr. BCC 28, annexe, § 1 et 6 : code agence du RIB, cinq chiffres attribués par l'institution (registre T362) */}
        <Champ libelle="Code agence (RIB) :">{(p) => <input {...p} className="saisie code" value={f.codeRib} onChange={(e) => setF({ ...f, codeRib: e.target.value })} />}</Champ>
        <Champ libelle="Nom : *">{(p) => <input {...p} className="saisie" value={f.nom} onChange={(e) => setF({ ...f, nom: e.target.value })} />}</Champ>
        {/* Plan d'allègement, point 11.4 ; registre T153 : le jour et l'heure de l'agence se calculent dans ce fuseau */}
        <Champ libelle="Fuseau horaire : *">{(p) => <select {...p} className="saisie" value={f.fuseau} onChange={(e) => setF({ ...f, fuseau: e.target.value })}>
          {donnees.fuseaux.map((z) => <option key={z.code} value={z.code}>{z.libelle}</option>)}</select>}</Champ>
        {/* Registre T233 : le siège choisit le compte de liaison des fonds entre agences (PCCI, compte 45 : 450 avec le siège, 451 entre agences) */}
        <label className="case"><input type="checkbox" checked={f.siege} onChange={(e) => setF({ ...f, siege: e.target.checked })} /><span>Siège</span></label>
      </div>
      {/* A3 et B19 (confrontation du 21/11/2026) ; registre T273 : autorisation préalable de la BCC pour ouvrir, transférer ou fermer une agence (Instr. BCC 41, art. 35) */}
      <div className="ligne-champ">
        <Champ libelle="Autorisation de la BCC, référence : *">{(p) => <input {...p} className="saisie code" value={f.autorisationReference} onChange={(e) => setF({ ...f, autorisationReference: e.target.value })} />}</Champ>
        <ChampDate libelle="Date de l'autorisation : *" valeur={f.autorisationLe} onChange={(v) => setF({ ...f, autorisationLe: v })} />
      </div>
      {/* Adresse de l'agence, la même que partout (décision du porteur du 21/11/2026, registre T41) */}
      <fieldset className="pile cadre-champs champs-a-gauche">
        <legend>Adresse de l'agence</legend>
        <BlocAdresse valeur={f} maj={(x) => { const { adresse: _a, ...r } = x; setF({ ...f, ...r }); }} arbre={donnees.arbreLieux}
          requis={donnees.institution.typeBase === "coopec" || donnees.institution.typeBase === "faitiere"} ajouterQuartier={api.adresse.ajouterQuartier} />
      </fieldset>
      <div className="actions-onglets">
        <button className="bouton" type="submit">Enregistrer</button>
        <button className="bouton secondaire" type="button" onClick={effacer}>Effacer</button>
        <button className="bouton secondaire" type="button" disabled={choisi === null} onClick={() => confirmer("Voulez-vous vraiment supprimer ?", () => api.societe.supprimerAgence(choisi!, { autorisationReference: f.autorisationReference, autorisationLe: f.autorisationLe }))}>Supprimer</button>
      </div>
      <Paginee lignes={donnees.agences}>{(visibles) => (<table className="grille">
        <thead><tr><th scope="col">Code</th><th scope="col">Nom</th><th scope="col">Adresse</th><th scope="col">Siège</th></tr></thead>
        <tbody>
          {visibles.map((a: SaisieAgence & { id: number }) => (
            <tr key={a.id} className="ligne-choix" tabIndex={0} aria-selected={a.id === choisi} onClick={() => choisir(a)} onKeyDown={(e) => { if (e.key === "Enter") choisir(a); }}>
              <td>{a.code}</td><td>{a.nom}</td><td>{composerAdresse(a)}</td><td><input type="checkbox" disabled checked={a.siege} aria-label={`Siège : ${a.nom}`} /></td>
            </tr>
          ))}
        </tbody>
      </table>)}</Paginee>
      <Textes sources={["Manuel Microfina++, p. 42 : pages Information société, Agence et zone ; page Agence non montrée : gabarit liste (COMPLEMENTS § 4.1), code et nom",
        "Manuel Microfina++, p. 23 et 24 : le code de l'agence entre dans le numéro du client (S15)",
        "PCCI, compte 45 : 450 Sièges et Agences locales, 451 Comptes de liaison inter agences ; la case Siège choisit le compte des fonds envoyés d'une agence à l'autre"]} />
      <Dialogue boite={boite} fermer={() => setBoite(null)} />
    </Formulaire></section>
  );
}

/** Registre CR-2 : fonds propres prudentiels du dernier arrêté mensuel ; la direction choisit la date, le montant se calcule sur la balance (registre T272) ;
 *  ils servent aux plafonds du crédit (Instr. BCC 002, art. 7 à 11, 25 à 29 ; Instr. BCC 008, art. 12) */
export function FondsPropres() {
  const [relu, setRelu] = useState(0);
  const { donnees: fp } = useDonnees(() => api.dossiers.fondsPropres(), [relu]);
  const [f, setF] = useState({ date: "" });
  const [boite, setBoite] = useState<Boite | null>(null);
  const enregistrer = () => setBoite({ type: "confirmation", message: "Voulez-vous vraiment enregistrer ?", oui: async () => {
    try { await api.dossiers.enregistrerFondsPropres({ dateArrete: f.date }); setF({ date: "" }); setRelu((v) => v + 1);
      setBoite({ type: "succes", message: "Enregistré avec succès !" }); }
    catch (x) { setBoite({ type: "erreur", message: message(x) }); }
  } });
  return (
    <section className="bloc pile" aria-label="Fonds propres prudentiels">
      <fieldset className="cadre-champs pile">
        <legend>Fonds propres prudentiels</legend>
        <p>Dernier arrêté : <strong className="chiffres">{fp ? `${montant(fp.montant, "CDF")} au ${fr(fp.dateArrete)}` : "non arrêté"}</strong></p>
        <Formulaire className="ligne-champ" envoyer={enregistrer}>
          <ChampDate libelle="Date de l'arrêté *" valeur={f.date} onChange={(v) => setF({ ...f, date: v })} />
          <button className="bouton secondaire" type="submit" disabled={!f.date}>Enregistrer</button>
        </Formulaire>
      </fieldset>
      <Textes sources={["Registre CR-2 (décision du porteur, 19/11/2026) : dernier arrêté mensuel ; Instr. BCC 002, art. 7 à 11 (composition), 25 à 29 (plafonds du crédit) ; Instr. BCC 008, art. 12 : montant calculé sur la balance, piste d'audit (registre T272)"]} />
      <Dialogue boite={boite} fermer={() => setBoite(null)} />
    </section>
  );
}
