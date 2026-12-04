import { useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { enClair } from "../lib/enclair";
import { api } from "../donnees/acces";
import { enrolementVide, IMAGE_MAX, NATURES_EFFECTIF, personnaliteJuridique, type Images, type NouveauTiers, type RepresentantSaisi } from "../donnees/api";
import type { Beneficiaire, ControleEffectif, Tiers } from "../donnees/types";
import { BlocAdresse } from "../composants/Adresse";
import { useDonnees, message } from "../lib/useDonnees";
import { fr } from "../lib/dates";
import { Champ, ChampDate, Chargement, Dialogue, Fiche, Textes, type Boite, Lecture, Formulaire } from "../composants";
import { lireMontant } from "@design/montant.js";
import { RechercheClient, useTiersDeLAdresse } from "./Visa";
import { LIENS_APPARENTE } from "./PersonnesApparentees";

type Ctx = Awaited<ReturnType<typeof api.referentiel.contexte>>;
const nomComplet = (t: { nom: string; postnom: string; prenom: string }) => [t.nom, t.postnom, t.prenom].filter(Boolean).join(" ");

// ---------- Parties communes aux enrôlements (S37, S38, S39) ----------

/** Onglets, boutons Suivant, Précédent, Enregistrer et boîtes de dialogue (manuel p. 10, 11, 48 à 51) */
function Enrolement({ titre, onglets, numero, onglet, setOnglet, enregistrer, prospect, boite, setBoite, textes, children }: {
  titre: string; onglets: readonly string[]; numero?: string; onglet: number; setOnglet: (i: number) => void; enregistrer: () => void; prospect?: () => void;
  boite: Boite | null; setBoite: (b: Boite | null) => void; textes: string[]; children: ReactNode;
}) {
  const dernier = onglets.length - 1;
  return (
    <>
      <div className="entete-ecran">
        <h2>{titre}</h2>
        {numero && <p className="chiffres">N° {numero}</p>}
      </div>
      <div className="onglets" role="tablist" aria-label={titre}>
        {onglets.map((o, i) => (
          <button key={o} type="button" role="tab" id={`onglet-${i}`} aria-controls="volet" aria-selected={i === onglet} onClick={() => setOnglet(i)}>{o}</button>
        ))}
      </div>
      <section className="bloc pile" id="volet" role="tabpanel" aria-labelledby={`onglet-${onglet}`}><Formulaire className="pile" envoyer={() => (onglet < dernier ? setOnglet(onglet + 1) : enregistrer())}>
        <h2>{onglets[onglet]}</h2>
        {children}
        <div className="actions-onglets">
          {onglet > 0 && <button className="bouton secondaire" type="button" onClick={() => setOnglet(onglet - 1)}>Précédent</button>}
          {onglet < dernier && <button className="bouton" type="submit">Suivant</button>}
          {onglet === dernier && <button className="bouton" type="submit">Enregistrer</button>}
          {/* Prospect : la fiche physique enregistrée « comme prospect », les autres onglets facultatifs (plan d'allègement, point 3.11) */}
          {prospect && <button className="bouton secondaire" type="button" onClick={prospect}>Enregistrer comme prospect</button>}
        </div>
        <Textes sources={textes} />
      </Formulaire></section>
      <Dialogue boite={boite} fermer={() => setBoite(null)} />
    </>
  );
}

/** Onglet « Informations de base » : physique p. 48, entreprise p. 49, groupe p. 50 (mêmes champs pour l'essentiel, colonnes différentes) */
/** A8 (confrontation du 21/11/2026) : objet et nature de la relation, avant d'entrer en relation (loi 22/068, art. 34, al. 3 et art. 47) ;
 * provenance des fonds, exigée pour une personne morale (Instr. BCC 15, art. 17 b) */
function ChampsRelation({ f, maj, morale }: { f: NouveauTiers; maj: (p: Partial<NouveauTiers>) => void; morale: boolean }) {
  return <>
    <Champ libelle="Objet et nature de la relation : *">{(p) => <input {...p} className="saisie" required autoComplete="off" value={f.objetRelation ?? ""} onChange={(e) => maj({ objetRelation: e.target.value })} />}</Champ>
    <Champ libelle={morale ? "Origine des fonds : *" : "Origine des fonds :"}>{(p) => <input {...p} className="saisie" required={morale} autoComplete="off" value={f.origineFonds ?? ""} onChange={(e) => maj({ origineFonds: e.target.value })} />}</Champ>
  </>;
}

function InformationsDeBase({ genre, f, maj, ctx, numero, depot, setDepot, choisirProspect }: {
  genre: "physique" | "entreprise" | "groupe"; f: NouveauTiers; maj: (p: Partial<NouveauTiers>) => void; ctx: Ctx; numero: string; depot: string; setDepot: (v: string) => void;
  choisirProspect?: () => void;
}) {
  const sel = (k: "typeClient" | "zone" | "produitCode") => ({ value: f[k], onChange: (e: React.ChangeEvent<HTMLSelectElement>) => maj({ [k]: e.target.value }) });
  const nombre = (k: "nbHommes" | "nbFemmes") => ({ value: String(f[k] || ""), onChange: (e: React.ChangeEvent<HTMLInputElement>) => {
    const v = e.target.value.trim(); if (/^\d{0,6}$/.test(v)) maj({ [k]: Number(v) });   // chiffres seulement
  } });
  const produit = ctx.produits.find((p) => p.code === f.produitCode);
  const physique = genre === "physique", entreprise = genre === "entreprise", groupe = genre === "groupe";
  const types = physique ? ctx.typesClient : entreprise ? ctx.typesEntreprise : ctx.typesGroupe;
  return (
    <div className="deux-colonnes">
      <div className="pile">
        {groupe
          ? <ChampDate libelle="Date demande : *" valeur={f.dateDemande} onChange={(v) => maj({ dateDemande: v })} requis />
          : <div className="ligne-champ">
              <ChampDate libelle="Date demande : *" valeur={f.dateDemande} onChange={(v) => maj({ dateDemande: v })} requis />
              <button className="bouton secondaire" type="button" disabled={!choisirProspect} onClick={choisirProspect}
                title={choisirProspect ? undefined : "Un prospect (S45) est une personne physique"}>Choisir prospect</button>
            </div>}
        {numero && <Champ libelle={entreprise ? "N° de l'entreprise :" : groupe ? "N° du groupe :" : "N° du Client :"}>{(p) => <input {...p} className="saisie code" readOnly value={numero} />}</Champ>}
        {/* Type client : une seule valeur, posée d'office pour la personne physique (plan d'allègement, point 2.3) */}
        {entreprise && <Champ libelle="Agent économique (PCCI) : *">{(p) => <select {...p} className="saisie" required {...sel("typeClient")}>
          <option value=""></option>{types.map((t) => <option key={t} value={t}>{enClair(t)}</option>)}</select>}</Champ>}
        {groupe && <>
          <Champ libelle="Nombre d'Homme :">{(p) => <input {...p} className="saisie code court" inputMode="numeric" autoComplete="off" {...nombre("nbHommes")} />}</Champ>
          <Champ libelle="Nombre de Femme :">{(p) => <input {...p} className="saisie code court" inputMode="numeric" autoComplete="off" {...nombre("nbFemmes")} />}</Champ>
        </>}
      </div>
      <div className="pile">
        <SuiviCommercial f={f} maj={maj} ctx={ctx} zoneRequise={entreprise} />
        <Champ libelle="Type de compte à créer *">{(p) => <select {...p} className="saisie" required {...sel("produitCode")}><option value=""></option>
          {ctx.produits.map((x) => <option key={x.code} value={x.code}>{x.libelle} {x.devise}</option>)}</select>}</Champ>
        <Champ libelle={`Premier dépôt :${produit ? ` (${produit.devise})` : ""}`}>{(p) => <input {...p} className="saisie montant" inputMode="decimal" autoComplete="off" value={depot} onChange={(e) => setDepot(e.target.value)} />}</Champ>
        <ChampsRelation f={f} maj={maj} morale={entreprise || (groupe && personnaliteJuridique(f.formeJuridique))} />
      </div>
    </div>
  );
}

const LIENS = { liee: "Personne liée", effectif: "Bénéficiaire effectif" } as const;
type Controles = Record<number, ControleEffectif>;
const CONTROLE_VIDE: ControleEffectif = { nature: "", part: "" };
/** Nature et part de chaque bénéficiaire effectif, dans l'ordre de la liste (confrontation du 21/11/2026, E1) */
const versControles = (effectifs: Tiers[], c: Controles) => effectifs.map((t) => c[t.id] ?? CONTROLE_VIDE);
/** Onglet « Personnes Liées » : rechercher un membre, +Ajouter, Retirer (p. 48 à 50). Entreprise : lien Bénéficiaire effectif, une personne physique
 * (registre S38-3 ; Instr. BCC 15, art. 18) */
function PersonnesLiees({ liees, onChange, effectifs, onEffectifs, controles = {}, onControles }: { liees: Tiers[]; onChange: (l: Tiers[]) => void;
  effectifs?: Tiers[]; onEffectifs?: (l: Tiers[]) => void; controles?: Controles; onControles?: (c: Controles) => void }) {
  const ctl = (id: number, p: Partial<ControleEffectif>) => onControles?.({ ...controles, [id]: { ...(controles[id] ?? CONTROLE_VIDE), ...p } });
  const [q, setQ] = useState("");
  const [trouves, setTrouves] = useState<Tiers[]>([]);
  const [choisi, setChoisi] = useState(0);
  const [lien, setLien] = useState<keyof typeof LIENS>("liee");
  const tous = [...liees, ...(effectifs ?? [])];
  const proposes = trouves.filter((t) => lien === "liee" || t.type === "physique");
  async function chercher() {
    const r = (await api.tiers.rechercher(q)).filter((t) => t.statut === "actif" && !tous.some((x) => x.id === t.id));
    setTrouves(r); setChoisi(r.find((t) => lien === "liee" || t.type === "physique")?.id ?? 0);
  }
  function ajouter() {
    const t = proposes.find((x) => x.id === choisi);
    if (!t) return;
    if (lien === "effectif" && effectifs && onEffectifs) onEffectifs([...effectifs, t]); else onChange([...liees, t]);
    setTrouves(trouves.filter((x) => x.id !== t.id)); setChoisi(0);
  }
  const lignes = [...liees.map((t) => ({ t, lien: "liee" as const })), ...(effectifs ?? []).map((t) => ({ t, lien: "effectif" as const }))];
  const retirer = (id: number, l: keyof typeof LIENS) => l === "effectif" ? onEffectifs?.((effectifs ?? []).filter((x) => x.id !== id)) : onChange(liees.filter((x) => x.id !== id));
  return (
    <>
      <div className="formulaire">
        {onEffectifs && <Champ libelle="Lien :">{(p) => <select {...p} className="saisie" value={lien} onChange={(e) => {
          const l = e.target.value as keyof typeof LIENS; setLien(l); setChoisi(trouves.find((t) => l === "liee" || t.type === "physique")?.id ?? 0); }}>
          {Object.entries(LIENS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}</Champ>}
        <Champ libelle="Membre :">{(p) => <input {...p} className="saisie" type="search" autoComplete="off" value={q} onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void chercher(); } }} />}</Champ>
        <div className="champ"><span className="libelle-vide" aria-hidden="true">&nbsp;</span>
          <button className="bouton secondaire" type="button" onClick={() => void chercher()}>Rechercher</button></div>
      </div>
      {proposes.length > 0 && (
        <div className="formulaire">
          <Champ libelle="Liste des membres :">{(p) => <select {...p} className="saisie" value={choisi} onChange={(e) => setChoisi(Number(e.target.value))}>
            {proposes.map((t) => <option key={t.id} value={t.id}>{t.numero} {nomComplet(t)}</option>)}</select>}</Champ>
          <div className="champ"><span className="libelle-vide" aria-hidden="true">&nbsp;</span>
            <button className="bouton secondaire" type="button" onClick={ajouter}>+Ajouter</button></div>
        </div>
      )}
      {lignes.length > 0 && (
        <table className="grille">
          <thead><tr><th scope="col">N° du Client</th><th scope="col">Nom</th>{onEffectifs && <><th scope="col">Lien</th><th scope="col">Nature du contrôle</th>
            <th scope="col">Part (%)</th></>}<th scope="col"><span className="sr-only">Action</span></th></tr></thead>
          <tbody>{lignes.map(({ t, lien: l }) => (
            <tr key={t.id}><td className="chiffres">{t.numero}</td><td>{nomComplet(t)}</td>{onEffectifs && <><td>{LIENS[l]}</td>
              {/* loi 22/068, art. 34 bis, 1° à 3° ; participation de contrôle : plus de 25 % (art. 39, al. 2) */}
              <td>{l === "effectif" && <select className="saisie" aria-label={`Nature du contrôle : ${nomComplet(t)}`} value={controles[t.id]?.nature ?? ""}
                onChange={(e) => ctl(t.id, { nature: e.target.value })}><option value=""></option>{NATURES_EFFECTIF.map((n) => <option key={n} value={n}>{enClair(n)}</option>)}</select>}</td>
              <td>{l === "effectif" && <input className="saisie montant court" inputMode="decimal" autoComplete="off" aria-label={`Part (%) : ${nomComplet(t)}`}
                value={controles[t.id]?.part ?? ""} onChange={(e) => ctl(t.id, { part: e.target.value })} />}</td></>}
              <td><button className="bouton secondaire" type="button" onClick={() => retirer(t.id, l)}>Retirer</button></td></tr>
          ))}</tbody>
        </table>
      )}
    </>
  );
}

/** Photo et signature : Choisir, Choisir Photo ou Signature, Charger (p. 48 à 51). Copie de la pièce, et du pouvoir avec qualite, d'un représentant
 *  (Instr. BCC 15, art. 12, al. 2, 16 et 29 ; loi 22/068, art. 33, al. 2). */
type Quoi = "photo" | "signature" | "copiePiece" | "copiePouvoir";
function ChargementImages({ images, onChange, erreur, qualite }: { images: Images; onChange: (i: Images) => void; erreur: (m: string) => void; qualite?: boolean }) {
  const [quoi, setQuoi] = useState<Quoi>("photo");
  const choix: [Quoi, string][] = [["photo", "Photo"], ["signature", "Signature"], ["copiePiece", "Copie de la pièce d'identité"], ...(qualite ? [["copiePouvoir", "Copie du pouvoir"]] as [Quoi, string][] : [])];
  const [fichier, setFichier] = useState<File | null>(null);
  const [cle, setCle] = useState(0);   // vide le champ fichier après chargement
  function charger() {
    if (!fichier) return;
    if (!/^image\/(png|jpeg)$/.test(fichier.type)) { erreur("Image PNG ou JPEG seulement."); return; }
    const lecteur = new FileReader();
    lecteur.onload = () => {
      const v = String(lecteur.result);
      if (v.length > IMAGE_MAX) { erreur("Image trop lourde : 300 Ko au plus."); return; }
      onChange({ ...images, [quoi]: v }); setFichier(null); setCle(cle + 1);
    };
    lecteur.readAsDataURL(fichier);
  }
  return (
    <>
      <div className="formulaire">
        <Champ libelle="Choisir :">{(p) => <select {...p} className="saisie" value={quoi} onChange={(e) => setQuoi(e.target.value as Quoi)}>
          {choix.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>}</Champ>
        <Champ libelle="Fichier :">{(p) => <div className="ligne-champ"><label className="bouton secondaire">Choisir un fichier<input {...p} key={cle} className="sr-only" type="file" accept="image/png,image/jpeg" onChange={(e) => setFichier(e.target.files?.[0] ?? null)} /></label><span>{fichier?.name ?? ""}</span></div>}</Champ>
        <div className="champ"><span className="libelle-vide" aria-hidden="true">&nbsp;</span>
          <button className="bouton secondaire" type="button" disabled={!fichier} onClick={charger}>Charger</button></div>
      </div>
      <div className="formulaire">
        {choix.map(([k, l]) => <figure key={k} className="apercu"><figcaption>{l}</figcaption>{images[k] ? <img src={images[k]} alt={`Aperçu : ${l}`} /> : <span className="muet">Aucune</span>}</figure>)}
      </div>
    </>
  );
}

/** Champs d'identité d'un dirigeant, d'un signataire ou d'un membre de groupe, identifié comme un client (loi 22/068, art. 33 ; Instr. BCC 15, art. 13, 14 et 16 ;
 * confrontation du 21/11/2026, E1). Qualité ou pouvoir pour une entreprise (art. 31, al. 3). Personne exposée pour le dirigeant (E3). Adresse unique (registre T41). */
export function ChampsRepresentant({ r, maj, ctx, qualite, exposee, identification }: { r: RepresentantSaisi; maj: (p: Partial<RepresentantSaisi>) => void; ctx: Ctx; qualite?: boolean;
  exposee?: boolean; identification?: boolean }) {
  type Cle = "nom" | "postnom" | "prenom" | "pieceNumero" | "lieuNaissance" | "pieceLieu" | "pieceAutorite" | "qualite" | "identificationNational";
  const t = (k: Cle) => ({ value: r[k] ?? "", onChange: (e: React.ChangeEvent<HTMLInputElement>) => maj({ [k]: e.target.value }) });
  return (
    <div className="deux-colonnes">
      <div className="pile">
        <Champ libelle="Nom : *">{(p) => <input {...p} className="saisie" required autoComplete="off" {...t("nom")} />}</Champ>
        <Champ libelle="Post-nom :">{(p) => <input {...p} className="saisie" autoComplete="off" {...t("postnom")} />}</Champ>
        <Champ libelle="Prénom : *">{(p) => <input {...p} className="saisie" required autoComplete="off" {...t("prenom")} />}</Champ>
        {qualite && <Champ libelle="Qualité ou pouvoir : *">{(p) => <input {...p} className="saisie" required autoComplete="off" {...t("qualite")} />}</Champ>}
        <ChampDate libelle="Date de naissance : *" valeur={r.naissance ?? ""} onChange={(v) => maj({ naissance: v })} requis />
        <Champ libelle="Lieu de naissance : *">{(p) => <input {...p} className="saisie" required autoComplete="off" {...t("lieuNaissance")} />}</Champ>
        <Champ libelle="Pièce d'identité : *">{(p) => <select {...p} className="saisie" required value={r.pieceType} onChange={(e) => maj({ pieceType: e.target.value })}>
          <option value=""></option>{ctx.pieces.map((x) => <option key={x} value={x}>{enClair(x)}</option>)}</select>}</Champ>
        <Champ libelle="N° de pièce : *">{(p) => <input {...p} className="saisie code" required autoComplete="off" {...t("pieceNumero")} />}</Champ>
        {identification && <Champ libelle="N° d'identification national :">{(p) => <input {...p} className="saisie code" autoComplete="off" {...t("identificationNational")} />}</Champ>}
        <Champ libelle="Pays de délivrance :">{(p) => <select {...p} className="saisie" value={r.piecePays ?? ""} onChange={(e) => maj({ piecePays: e.target.value })}>
          <option value=""></option>{ctx.localites.map((x) => <option key={x.pays}>{x.pays}</option>)}</select>}</Champ>
        <Champ libelle="Lieu de délivrance : *">{(p) => <input {...p} className="saisie" required autoComplete="off" {...t("pieceLieu")} />}</Champ>
        <ChampDate libelle="Date de délivrance : *" valeur={r.pieceDelivreeLe ?? ""} onChange={(v) => maj({ pieceDelivreeLe: v })} requis />
        <ChampDate libelle="Date d'expiration : *" valeur={r.pieceExpire} onChange={(v) => maj({ pieceExpire: v })} requis />
        <Champ libelle="Autorité de délivrance : *">{(p) => <input {...p} className="saisie" required autoComplete="off" {...t("pieceAutorite")} />}</Champ>
        {exposee && <label className="case"><input type="checkbox" checked={!!r.personneExposee} onChange={(e) => maj({ personneExposee: e.target.checked })} /><span>Personne politiquement exposée</span></label>}
      </div>
      <div className="pile">
        <BlocAdresse valeur={r} maj={(a) => { const { adresse: _ecrite, ...reste } = a; maj(reste); }} arbre={ctx.arbreLieux} requis ajouterQuartier={api.adresse.ajouterQuartier} />
      </div>
    </div>
  );
}
const REPRESENTANT_VIDE: RepresentantSaisi = { nom: "", postnom: "", prenom: "", pieceType: "", pieceNumero: "", pieceExpire: "" };

/** Liste avec fiche ouverte par un bouton : signataires d'une entreprise (p. 49), membres d'un groupe (p. 50) ; Retirer comme pour les personnes liées (registre S38-2) */
/** Chercher d'abord la personne parmi les fiches existantes, sinon la saisir (plan d'allègement, points 3.3 et 3.12 ; Instr. BCC 15, art. 16) :
 *  l'identité et la pièce d'un membre existant se reprennent telles quelles */
function RepriseFiche({ reprendre }: { reprendre: (r: Partial<RepresentantSaisi>) => void }) {
  const [q, setQ] = useState("");
  const [trouves, setTrouves] = useState<Tiers[] | null>(null);
  const chercher = async () => setTrouves(q.trim() ? (await api.tiers.rechercher(q.trim().toLowerCase())).filter((x) => x.type === "physique" && x.statut === "actif").slice(0, 5) : []);
  return (
    <fieldset className="pile cadre-champs">
      <legend>Reprendre une fiche existante</legend>
      <div className="ligne-champ">
        <Champ libelle="Membre :">{(p) => <input {...p} className="saisie" autoComplete="off" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void chercher(); } }} />}</Champ>
        <div className="champ"><span className="libelle-vide" aria-hidden="true">&nbsp;</span><button className="bouton secondaire" type="button" onClick={() => void chercher()}>Rechercher</button></div>
      </div>
      {trouves && (trouves.length === 0 ? <p className="muet">Aucun membre trouvé : saisir la personne ci-dessous.</p> : (
        <ul className="liste-simple">{trouves.map((x) => <li key={x.id}><button className="bouton secondaire" type="button" onClick={async () => { const copie = (await api.tiers.images(x.id))?.copiePiece; reprendre({
          nom: x.nom, postnom: x.postnom, prenom: x.prenom, pieceType: x.pieceType, pieceNumero: x.pieceNumero, pieceExpire: x.pieceExpire, naissance: x.naissance,
          lieuNaissance: x.lieuNaissance, pieceDelivreeLe: x.pieceDelivreeLe, pieceLieu: x.pieceLieu, pieceAutorite: x.pieceAutorite, piecePays: x.piecePays,
          pays: x.pays, province: x.province, ville: x.ville, commune: x.commune, quartier: x.quartier, rue: x.rue, numeroRue: x.numeroRue, personneExposee: x.personneExposee,
          ...(copie ? { copiePiece: copie } : {}) });
          setTrouves(null); setQ(""); }}>Reprendre : {x.numero} {nomComplet(x)}</button></li>)}</ul>))}
    </fieldset>
  );
}

function ListeRepresentants({ fiche: titre, ajouter, liste, onChange, ctx, qualite, erreur, identification }: {
  fiche: string; ajouter: string; liste: RepresentantSaisi[]; onChange: (l: RepresentantSaisi[]) => void; ctx: Ctx; qualite?: boolean; erreur: (m: string) => void; identification?: boolean;
}) {
  const [fiche, setFiche] = useState<RepresentantSaisi | null>(null);
  return (
    <>
      <div><button className="bouton secondaire" type="button" onClick={() => setFiche(REPRESENTANT_VIDE)}>{ajouter}</button></div>
      {liste.length > 0 && (
        <table className="grille">
          <thead><tr><th scope="col">Nom</th>{qualite && <th scope="col">Qualité</th>}<th scope="col">Pièce</th><th scope="col">Photo</th><th scope="col">Signature</th><th scope="col"><span className="sr-only">Action</span></th></tr></thead>
          <tbody>{liste.map((r, i) => (
            <tr key={i}><td>{nomComplet(r)}</td>{qualite && <td>{r.qualite}</td>}<td>{r.pieceType} <span className="chiffres">{r.pieceNumero}</span></td>
              <td>{r.photo || r.existant?.photo ? "Oui" : "Non"}</td><td>{r.signature || r.existant?.specimen ? "Oui" : "Non"}</td>
              <td><button className="bouton secondaire" type="button" onClick={() => onChange(liste.filter((_, k) => k !== i))}>Retirer</button></td></tr>
          ))}</tbody>
        </table>
      )}
      <Fiche titre={titre} ouverte={!!fiche} fermer={() => setFiche(null)}>
        {fiche && (
          <Formulaire className="pile" envoyer={() => {
                if (!fiche.nom.trim() || !fiche.prenom.trim() || !fiche.pieceType || !fiche.pieceNumero.trim()) { erreur("À remplir : nom, prénom, type de pièce, numéro de pièce."); return; }
                onChange([...liste, fiche]); setFiche(REPRESENTANT_VIDE);
              }}>
            <RepriseFiche reprendre={(p) => setFiche({ ...fiche, ...p })} />
            <ChampsRepresentant r={fiche} maj={(p) => setFiche({ ...fiche, ...p })} ctx={ctx} qualite={qualite} identification={identification} />
            <ChargementImages key={liste.length} images={{ photo: fiche.photo, signature: fiche.signature, copiePiece: fiche.copiePiece, copiePouvoir: fiche.copiePouvoir }}
              onChange={(i) => setFiche({ ...fiche, ...i })} erreur={erreur} qualite={qualite} />
            <div className="actions-onglets">
              <button className="bouton secondaire" type="button" onClick={() => setFiche(null)}>Fermer</button>
              <button className="bouton" type="submit">Enregistrer</button>
            </div>
          </Formulaire>
        )}
      </Fiche>
    </>
  );
}

function useCommun() {
  const { donnees } = useDonnees(async () => ({ ctx: await api.referentiel.contexte(), j: await api.journees.courante() }));
  const [d, setD] = useState<NouveauTiers | null>(null);
  const [onglet, setOnglet] = useState(0);
  const [boite, setBoite] = useState<Boite | null>(null);
  const [cree, setCree] = useState<Tiers | null>(null);
  const [depot, setDepot] = useState("");
  const [liees, setLiees] = useState<Tiers[]>([]);
  const [generation, setGeneration] = useState(0);   // remet à zéro les onglets à état propre après un enregistrement
  const f = d ?? enrolementVide(donnees?.j?.statut === "ouverte" ? donnees.j.date : "");
  const maj = (p: Partial<NouveauTiers>) => setD({ ...f, ...p });
  const erreur = (m: string) => setBoite({ type: "erreur", message: m });
  /** Boîte « Voulez-vous vraiment enregistrer ? », puis succès ou erreur (p. 11) */
  function confirmer(creer: (premierDepot: number) => Promise<Tiers>, vider: () => void) {
    const m = depot.trim() ? lireMontant(depot) : 0;
    if (m === null || m < 0) { erreur("Premier dépôt invalide."); return; }
    setBoite({ type: "confirmation", message: "Voulez-vous vraiment enregistrer ?", oui: async () => {
      try {
        const t = await creer(m);
        setD(null); setOnglet(0); setDepot(""); setLiees([]); setGeneration(generation + 1); vider();
        setCree(t); setBoite({ type: "succes", message: "Enregistré avec succès !" });
      } catch (x) { erreur(message(x)); }
    } });
  }
  return { donnees, d, f, maj, onglet, setOnglet, boite, setBoite, cree, depot, setDepot, liees, setLiees, generation, erreur, confirmer,
    numero: d ? "" : cree?.numero ?? "" };
}

/** Cadre « Suivi commercial » : la zone et les agents d'agence (S33) ; une liste n'apparaît que s'il existe des agents de ce rôle, vide par défaut
 *  (registre S33-4, S37-2 ; plan d'allègement, point 3.10) */
function SuiviCommercial({ f, maj, ctx, zoneRequise }: { f: NouveauTiers; maj: (p: Partial<NouveauTiers>) => void; ctx: Ctx; zoneRequise: boolean }) {
  const liste = (libelle: string, k: "sensibilisateurId" | "gestionnaireId" | "commercialId", agents: { id: number; nom: string }[]) => agents.length > 0 && (
    <Champ libelle={libelle}>{(p) => <select {...p} className="saisie" value={f[k] ?? ""} onChange={(e) => maj({ [k]: e.target.value ? Number(e.target.value) : null })}>
      <option value=""></option>{agents.map((a) => <option key={a.id} value={a.id}>{a.nom}</option>)}</select>}</Champ>);
  return (
    <fieldset className="pile cadre-champs champs-a-gauche"><legend>Suivi commercial</legend>
      <Champ libelle={zoneRequise ? "Zone : *" : "Zone :"}>{(p) => <select {...p} className="saisie" required={zoneRequise} value={f.zone ?? ""} onChange={(e) => maj({ zone: e.target.value })}>
        <option value=""></option>{ctx.zones.map((z) => <option key={z} value={z}>{enClair(z)}</option>)}</select>}</Champ>
      {liste("Agent de crédit :", "gestionnaireId", ctx.gestionnaires)}{liste("Sensibilisateur :", "sensibilisateurId", ctx.sensibilisateurs)}{liste("Commercial :", "commercialId", ctx.commerciaux)}
    </fieldset>
  );
}

type CleTexte = "civilite" | "situationMatrimoniale" | "secteurActivite" | "typeActivite" | "categorie" | "sousTypeClient" | "nationalite" | "profession" | "piecePays"
  | "pere" | "mere" | "pays" | "ville" | "commune" | "quartier" | "rue" | "email" | "bp" | "telephoneFixe";
/** Liste déroulante lue dans le paramétrage (registre S37-2) */
function ChoixListe({ libelle, k, valeurs, f, maj, apres }: { libelle: string; k: CleTexte; valeurs: string[]; f: NouveauTiers; maj: (p: Partial<NouveauTiers>) => void;
  apres?: Partial<NouveauTiers> }) {
  return <Champ libelle={libelle}>{(p) => <select {...p} className="saisie" value={f[k] ?? ""} onChange={(e) => maj({ [k]: e.target.value, ...apres })}>
    <option value=""></option>{valeurs.map((x) => <option key={x} value={x}>{enClair(x)}</option>)}</select>}</Champ>;
}

/** Onglet Renseignements généraux (Info Généraux en S46) : identité et pièce. Le manuel ne montre pas ces champs : ceux que d'autres écrans affichent
 * du client (contrat p. 52, résiliation p. 56, situation p. 74) et les mentions de l'Instr. BCC 15, art. 12 et 13 (registre S37-1) */
// Pièce d'identité (décision du porteur du 21/11/2026, registre T42) : trois formes proposées, « Autre » ouvre une case à préciser parmi les autres pièces
// admises par l'Instr. BCC 15, art. 14
const FORMES_PIECE = ["Passeport", "Carte d'identité nationale", "Carte d'électeur"];
const AUTRE_PIECE = "Autre (veuillez préciser)";

function IdentitePhysique({ f, maj, ctx }: { f: NouveauTiers; maj: (p: Partial<NouveauTiers>) => void; ctx: Ctx }) {
  const texte = (k: keyof NouveauTiers) => ({ value: (f[k] as string) ?? "", onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => maj({ [k]: e.target.value }) });
  const [autre, setAutre] = useState(!!f.pieceType && !FORMES_PIECE.includes(f.pieceType));
  const forme = autre ? AUTRE_PIECE : f.pieceType;
  const autresPieces = ctx.pieces.filter((x) => !FORMES_PIECE.includes(x));
  const pays = ctx.localites.map((x) => x.pays);
  return (
    <div className="deux-colonnes">
      <div className="pile">
        <Champ libelle="Nom : *">{(p) => <input {...p} className="saisie" required autoComplete="off" {...texte("nom")} />}</Champ>
        <Champ libelle="Post-nom :">{(p) => <input {...p} className="saisie" autoComplete="off" {...texte("postnom")} />}</Champ>
        <Champ libelle="Prénom : *">{(p) => <input {...p} className="saisie" required autoComplete="off" {...texte("prenom")} />}</Champ>
        <Champ libelle="Forme d'identité : *">{(p) => <select {...p} className="saisie" required value={forme} onChange={(e) => {
          const v = e.target.value; setAutre(v === AUTRE_PIECE); maj({ pieceType: v === AUTRE_PIECE ? "" : v });
        }}><option value=""></option>{[...FORMES_PIECE, AUTRE_PIECE].map((x) => <option key={x} value={x}>{enClair(x)}</option>)}</select>}</Champ>
        {autre && <Champ libelle="Précisez la pièce : *">{(p) => <>
          <input {...p} className="saisie" required autoComplete="off" list="pieces-admises" {...texte("pieceType")} />
          <datalist id="pieces-admises">{autresPieces.map((x) => <option key={x} value={x} />)}</datalist></>}</Champ>}
        <Champ libelle="N° de pièce : *">{(p) => <input {...p} className="saisie code" required autoComplete="off" {...texte("pieceNumero")} />}</Champ>
        <Champ libelle="N° d'identification national :">{(p) => <input {...p} className="saisie code" autoComplete="off" {...texte("identificationNational")} />}</Champ>
        <ChoixListe libelle="Pays de délivrance :" k="piecePays" valeurs={pays} f={f} maj={maj} />
        <Champ libelle="Lieu de délivrance : *">{(p) => <input {...p} className="saisie" required autoComplete="off" {...texte("pieceLieu")} />}</Champ>
        <ChampDate libelle="Date de délivrance : *" valeur={f.pieceDelivreeLe} onChange={(v) => maj({ pieceDelivreeLe: v })} requis />
        <ChampDate libelle="Date d'expiration : *" valeur={f.pieceExpire} onChange={(v) => maj({ pieceExpire: v })} requis />
        {/* Instr. BCC 15, art. 13 : la pièce décline « les noms et la qualité de l'Autorité » qui l'a délivrée */}
        <Champ libelle="Autorité de délivrance : *">{(p) => <input {...p} className="saisie" required autoComplete="off" {...texte("pieceAutorite")} />}</Champ>
      </div>
      <div className="pile">
        <ChoixListe libelle="Nationalité :" k="nationalite" valeurs={pays} f={f} maj={maj} />
        <Champ libelle="Sexe :">{(p) => <select {...p} className="saisie" {...texte("sexe")}><option value=""></option><option value="F">Féminin</option><option value="M">Masculin</option></select>}</Champ>
        <ChoixListe libelle="Situation matrimoniale :" k="situationMatrimoniale" valeurs={ctx.listesFiche.situationMatrimoniale ?? []} f={f} maj={maj} />
        <ChampDate libelle="Date de naissance : *" valeur={f.naissance} onChange={(v) => maj({ naissance: v })} requis />
        <Champ libelle="Lieu de naissance : *">{(p) => <input {...p} className="saisie" required autoComplete="off" {...texte("lieuNaissance")} />}</Champ>
        <Champ libelle="Noms du père :">{(p) => <input {...p} className="saisie" autoComplete="off" {...texte("pere")} />}</Champ>
        <Champ libelle="Noms de la mère :">{(p) => <input {...p} className="saisie" autoComplete="off" {...texte("mere")} />}</Champ>
      </div>
    </div>
  );
}

/** Les pays découpés, puis les autres pays de la Localisation, réduits au seul pays (loi 22/068, art. 52, 4° ; registre T306) */
const arbreDomicile = (ctx: Ctx): Ctx["arbreLieux"] => [...ctx.arbreLieux,
  ...ctx.localites.filter((x) => !ctx.arbreLieux.some((p) => p.pays === x.pays)).map((x) => ({ pays: x.pays, provinces: [] }))];

/** Onglet Autres renseignements (Autre Info en S46) : domicile (S20), coordonnées, activité (S14, S14a, S14c, S14h), personne exposée (registre S37-1, S37-2).
 * Groupe : Catégorie de groupe, S14j (registre S39-1) */
function AutresRenseignements({ f, maj, ctx, physique, activiteRequise }: { f: NouveauTiers; maj: (p: Partial<NouveauTiers>) => void; ctx: Ctx;
  physique?: boolean; activiteRequise?: boolean }) {
  const texte = (k: CleTexte, libelle: string, classe = "saisie") => (
    <Champ libelle={libelle}>{(p) => <input {...p} className={classe} autoComplete="off" value={f[k] ?? ""} onChange={(e) => maj({ [k]: e.target.value })} />}</Champ>);
  return (
    <div className="deux-colonnes">
      <div className="pile">
        {/* Adresse géographique, la même que partout (registre T41) ; le domicile peut être un pays sans découpage (loi 22/068, art. 52, 4° ; registre T306) */}
        <BlocAdresse valeur={f} maj={maj} arbre={arbreDomicile(ctx)} requis ajouterQuartier={api.adresse.ajouterQuartier} />
        {/* Adresse, téléphones, adresse électronique, BP et « Résident » ensemble (plan d'allègement, point 3.1) */}
        {physique && <Champ libelle="Numéro de téléphone :">{(p) => <input {...p} className="saisie code" type="tel" inputMode="tel" autoComplete="off" value={f.telephone ?? ""} onChange={(e) => maj({ telephone: e.target.value })} />}</Champ>}
        {texte("telephoneFixe", "Téléphone fixe :", "saisie code")}
        {physique ? <Champ libelle="Adresse électronique :">{(p) => <input {...p} className="saisie" type="email" autoComplete="off" value={f.email ?? ""} onChange={(e) => maj({ email: e.target.value })} />}</Champ>
          : texte("email", "Email :")}
        {texte("bp", "BP :", "saisie code")}
        {/* Instr. BCC 15, art. 39 : courrier domicilié chez un tiers ou aux guichets d'un établissement de crédit, vigilance renforcée */}
        <Champ libelle="Courrier domicilié :">{(p) => <select {...p} className="saisie" value={f.courrierDomicilie ?? ""} onChange={(e) => maj({ courrierDomicilie: e.target.value })}>
          <option value=""></option><option value="chez_tiers">Chez un tiers</option><option value="guichet_etablissement">Aux guichets d'un établissement de crédit</option></select>}</Champ>
        <label className="case"><input type="checkbox" checked={f.resident} onChange={(e) => maj({ resident: e.target.checked })} /><span>Résident</span></label>
      </div>
      <div className="pile">
        {/* Une seule liste « Activité » ; le secteur s'en déduit (plan d'allègement, point 2.1 ; Instr. BCC 15, art. 13) */}
        {/* Personne morale, groupe doté de la personnalité juridique : activité exigée (Instr. BCC 15, art. 17 ; loi 22/068, art. 34, al. 3) */}
        <Champ libelle={activiteRequise ? "Activité : *" : "Activité :"}>{(p) => <select {...p} className="saisie" required={activiteRequise} value={f.typeActivite ?? ""}
          onChange={(e) => maj({ typeActivite: e.target.value, secteurActivite: ctx.typesActivite.find((t) => t.libelle === e.target.value)?.secteur ?? "" })}>
          <option value=""></option>{ctx.typesActivite.map((t) => <option key={`${t.secteur}-${t.libelle}`} value={t.libelle}>{t.libelle}</option>)}</select>}</Champ>
        <Champ libelle="Secteur :">{(p) => <Lecture {...p} value={enClair(f.secteurActivite ?? "")} />}</Champ>
        {/* Activité, profession et pièce d'habilitation ensemble (plan d'allègement, point 3.1) ; profession : champ libre (registre T42) */}
        {physique && <Champ libelle="Profession :">{(p) => <input {...p} className="saisie" autoComplete="off" value={f.profession ?? ""} onChange={(e) => maj({ profession: e.target.value })} />}</Champ>}
        {/* A7 : activité déclarée, pièce qui habilite à l'exercer (loi 22/068, art. 33, al. 4 ; Instr. BCC 15, art. 13, al. 2) ; sa copie se dépose dans Photos et signatures */}
        {physique && <Champ libelle={f.secteurActivite ? "Pièce d'habilitation professionnelle : *" : "Pièce d'habilitation professionnelle :"}>{(p) =>
          <input {...p} className="saisie" required={!!f.secteurActivite} autoComplete="off" value={f.habilitationReference ?? ""} onChange={(e) => maj({ habilitationReference: e.target.value })} />}</Champ>}
        {/* Personne physique seulement (loi 22/068, art. 3, 40° : « toute personne physique ») ; l'entreprise se vérifie par ses dirigeants et bénéficiaires effectifs (plan 3.9) */}
        {physique && <label className="case"><input type="checkbox" checked={f.personneExposee} onChange={(e) => maj({ personneExposee: e.target.checked })} /><span>Personne politiquement exposée</span></label>}
      </div>
    </div>
  );
}

const BENEFICIAIRE_VIDE: Beneficiaire = { nom: "", postnom: "", prenom: "", sexe: "", naissance: "", filiation: "", telephone: "" };
/** Onglet Bénéficiaires (p. 48) : +Ajouter ouvre la fiche, Ajouter l'inscrit, Fermer la quitte ; Retirer comme pour les personnes liées (registre S37-3) */
function Beneficiaires({ liste, onChange, filiations }: { liste: Beneficiaire[]; onChange: (l: Beneficiaire[]) => void; filiations: string[] }) {
  const [ouverte, setOuverte] = useState(false);
  const [b, setB] = useState<Beneficiaire>(BENEFICIAIRE_VIDE);
  const [erreur, setErreur] = useState("");
  const texte = (k: "nom" | "postnom" | "prenom" | "telephone", libelle: string) => (
    <Champ libelle={libelle}>{(p) => <input {...p} className="saisie" autoComplete="off" value={b[k]} onChange={(e) => setB({ ...b, [k]: e.target.value })} />}</Champ>);
  const ajouter = () => {
    if (!b.nom.trim()) { setErreur("À remplir : nom."); return; }
    onChange([...liste, { ...b, nom: b.nom.trim() }]); setB(BENEFICIAIRE_VIDE); setErreur("");
  };
  return (
    <>
      <div><button className="bouton secondaire" type="button" onClick={() => setOuverte(true)}>+Ajouter</button></div>
      <table className="grille">
        <thead><tr><th scope="col">Nom</th><th scope="col">Prénom</th><th scope="col">Lien de parenté</th><th scope="col">Téléphone</th><th scope="col"><span className="sr-only">Retirer</span></th></tr></thead>
        <tbody>
          {liste.length === 0 && <tr><td colSpan={5}>Aucune ligne.</td></tr>}
          {liste.map((x, i) => (
            <tr key={i}><td>{[x.nom, x.postnom].filter(Boolean).join(" ")}</td><td>{x.prenom}</td><td>{x.filiation}</td><td>{x.telephone}</td>
              <td><button className="bouton secondaire" type="button" onClick={() => onChange(liste.filter((_, k) => k !== i))}>Retirer</button></td></tr>
          ))}
        </tbody>
      </table>
      <Fiche titre="Bénéficiaire" ouverte={ouverte} fermer={() => setOuverte(false)}>
        <div className="formulaire">
          {texte("nom", "Nom : *")}{texte("postnom", "Post-nom :")}{texte("prenom", "Prénom :")}
          <Champ libelle="Sexe :">{(p) => <select {...p} className="saisie" value={b.sexe} onChange={(e) => setB({ ...b, sexe: e.target.value as Beneficiaire["sexe"] })}>
            <option value=""></option><option value="F">Féminin</option><option value="M">Masculin</option></select>}</Champ>
          <ChampDate libelle="Date de naissance :" valeur={b.naissance} onChange={(v) => setB({ ...b, naissance: v })} />
          <Champ libelle="Lien de parenté :">{(p) => <select {...p} className="saisie" value={b.filiation} onChange={(e) => setB({ ...b, filiation: e.target.value })}>
            <option value=""></option>{filiations.map((x) => <option key={x} value={x}>{enClair(x)}</option>)}</select>}</Champ>
          {texte("telephone", "Téléphone :")}
        </div>
        {erreur && <p className="ecart ko" role="alert">{erreur}</p>}
        <div className="actions-onglets">
          <button className="bouton" type="button" onClick={ajouter}>Ajouter</button>
          <button className="bouton secondaire" type="button" onClick={() => setOuverte(false)}>Fermer</button>
        </div>
      </Fiche>
    </>
  );
}

type Maj = (p: Partial<NouveauTiers>) => void;
const texteDe = (f: NouveauTiers, maj: Maj) => (k: keyof NouveauTiers) => ({ value: (f[k] as string) ?? "", onChange: (e: React.ChangeEvent<HTMLInputElement>) => maj({ [k]: e.target.value }) });

/** Onglet « Renseignements généraux » d'une entreprise (S38, Instr. BCC 15, art. 17), repris à la mise à jour (S46) */
function RenseignementsEntreprise({ f, maj, ctx }: { f: NouveauTiers; maj: Maj; ctx: Ctx }) {
  const texte = texteDe(f, maj);
  return (
    <div className="formulaire">
      <Champ libelle="Dénomination : *">{(p) => <input {...p} className="saisie" required autoComplete="off" {...texte("nom")} />}</Champ>
      <Champ libelle="Forme juridique : *">{(p) => <select {...p} className="saisie" required value={f.formeJuridique} onChange={(e) => maj({ formeJuridique: e.target.value })}>
        <option value=""></option>{(ctx.listesFiche.formeJuridique ?? []).map((x) => <option key={x} value={x}>{enClair(x)}</option>)}</select>}</Champ>
      <Champ libelle="N° du registre : *">{(p) => <input {...p} className="saisie code" required autoComplete="off" {...texte("registre")} />}</Champ>
      <Champ libelle="N° d'identification nationale :">{(p) => <input {...p} className="saisie code" autoComplete="off" {...texte("idNat")} />}</Champ>
      <Champ libelle="Numéro d'impôt :">{(p) => <input {...p} className="saisie code" autoComplete="off" {...texte("numeroImpot")} />}</Champ>
      <Champ libelle="Principal centre d'activité :">{(p) => <input {...p} className="saisie" autoComplete="off" {...texte("centreActivite")} />}</Champ>
    </div>
  );
}

/** Onglet « Renseignements généraux » d'un groupe (S39), repris à la mise à jour (S46) */
function RenseignementsGroupe({ f, maj, ctx }: { f: NouveauTiers; maj: Maj; ctx: Ctx }) {
  const texte = texteDe(f, maj);
  return (
    <div className="formulaire">
      <Champ libelle="Dénomination : *">{(p) => <input {...p} className="saisie" required autoComplete="off" {...texte("nom")} />}</Champ>
      <Champ libelle="Forme juridique : *">{(p) => <select {...p} className="saisie" required value={f.formeJuridique} onChange={(e) => maj({ formeJuridique: e.target.value })}>
        <option value=""></option>{(ctx.listesFiche.formeJuridiqueGroupe ?? []).map((x) => <option key={x} value={x}>{enClair(x)}</option>)}</select>}</Champ>
      {/* Groupe doté de la personnalité juridique : acte de constitution exigé (loi 22/068, art. 34 ; Instr. BCC 15, art. 17 a) */}
      <Champ libelle={personnaliteJuridique(f.formeJuridique) ? "N° du registre ou de l'acte : *" : "N° du registre ou de l'acte :"}>{(p) =>
        <input {...p} className="saisie code" required={personnaliteJuridique(f.formeJuridique)} autoComplete="off" {...texte("registre")} />}</Champ>
      {personnaliteJuridique(f.formeJuridique) && <>
        <Champ libelle="N° d'identification nationale :">{(p) => <input {...p} className="saisie code" autoComplete="off" {...texte("idNat")} />}</Champ>
        <Champ libelle="Numéro d'impôt :">{(p) => <input {...p} className="saisie code" autoComplete="off" {...texte("numeroImpot")} />}</Champ></>}
    </div>
  );
}

// ---------- S37 : Membre > Nouveau membre (manuel p. 48 à 50) ----------

/** Mêmes onglets, même ordre pour les trois natures ; seuls Identité et Personnes changent (plan d'allègement, point 3.1) */
const ONGLETS_MEMBRE = ["Informations de base", "Identité", "Adresse et activité", "Personnes", "Photos et pièces"] as const;
type Nature = "physique" | "entreprise" | "groupe";

/** Un seul « Nouveau membre » : la première question est la nature (plan d'allègement, point 3.1 ; Instr. BCC 15, art. 12 à 18) */
export function NouveauMembre() {
  const [params, setParams] = useSearchParams();
  const nature = (["physique", "entreprise", "groupe"].includes(params.get("nature") ?? "") ? params.get("nature") : "physique") as Nature;
  return (
    <>
      <fieldset className="cadre-champs choix-nature">
        <legend>Nature du membre</legend>
        <div className="ligne-champ">
          {([["physique", "Personne physique"], ["entreprise", "Entreprise"], ["groupe", "Groupe"]] as const).map(([k, l]) => (
            <label key={k} className="case"><input type="radio" name="nature-membre" checked={nature === k} onChange={() => setParams(k === "physique" ? {} : { nature: k })} /><span>{l}</span></label>))}
        </div>
      </fieldset>
      {nature === "physique" ? <EnrolementPhysique key="p" /> : nature === "entreprise" ? <EnrolementEntreprise key="e" /> : <EnrolementGroupe key="g" />}
    </>
  );
}

/** Rubrique « Apparenté à l'institution » : le lien qui fait de la personne un apparenté, lu par le crédit pour ses plafonds
 *  (Instr. BCC 002, art. 25 à 27 ; registre CR-3 ; plan d'allègement, points 3.3 et 3.16) */
function Apparente({ valeur, onChange }: { valeur: string; onChange: (v: string) => void }) {
  return (
    <Rubrique titre="Apparenté à l'institution">
      <Champ libelle="Lien :">{(p) => <select {...p} className="saisie" value={valeur} onChange={(e) => onChange(e.target.value)}>
        <option value="">Aucun</option>{LIENS_APPARENTE.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>}</Champ>
    </Rubrique>
  );
}
const marquer = async (t: Tiers, lien: string, avant?: string | null) => {
  if ((lien || null) !== (avant ?? null)) await api.dossiers.marquerApparente(t.id, { lien: (lien || null) as Tiers["apparente"] });
};

/** Une rubrique de l'onglet Personnes : un rôle (plan d'allègement, point 3.3) */
function Rubrique({ titre, children }: { titre: string; children: ReactNode }) {
  return <section className="pile" aria-label={titre}><h3>{titre}</h3>{children}</section>;
}

/** Onglet « Photos et pièces » : un cadre par document, dans les trois natures ; statuts et registre pour l'entreprise
 *  (Instr. BCC 15, art. 12, 13 et 17 a : copies exigées dès l'entrée en relation ; plan d'allègement, point 3.4) */
function PhotosEtPieces({ nature, images, onChange, erreur, statuts }: { nature: Nature; images: Images; onChange: (i: Images) => void; erreur: (m: string) => void;
  statuts?: boolean }) {   // statuts : groupe doté de la personnalité juridique, statuts et registre aux mêmes emplacements (Instr. BCC 15, art. 17 a ; registre T43)
  const cadres: [keyof Images, string][] = nature === "entreprise"
    ? [["copiePiece", "Copie des statuts"], ["justificatifAdresse", "Copie du registre (acte de constitution)"]]
    : [["photo", "Photo"], ["signature", "Signature"], ["copiePiece", statuts ? "Copie des statuts" : "Copie de la pièce d'identité"],
      ["justificatifAdresse", statuts ? "Copie du registre (acte de constitution)" : "Justificatif d'adresse"],
      ...(nature === "physique" ? [["copieHabilitation", "Pièce d'habilitation professionnelle"]] as [keyof Images, string][] : [])];
  function charger(k: keyof Images, fichier: File | undefined) {
    if (!fichier) return;
    if (fichier.size > IMAGE_MAX) { erreur("Image trop lourde."); return; }
    const r = new FileReader();
    r.onload = () => onChange({ ...images, [k]: String(r.result) });
    r.readAsDataURL(fichier);
  }
  return (
    <div className="grille-deux">
      {cadres.map(([k, titre]) => (
        <fieldset key={k} className="pile cadre-champs">
          <legend>{titre}</legend>
          <label className="bouton secondaire">Choisir un fichier<input className="sr-only" type="file" accept="image/png,image/jpeg" aria-label={`Choisir : ${titre}`}
            onChange={(e) => { charger(k, e.target.files?.[0]); e.target.value = ""; }} /></label>
          <div className="cadre-signature apercu-grand">{images[k] ? <img src={images[k]} alt={`Aperçu : ${titre}`} /> : <p className="muet">Aucun document</p>}</div>
        </fieldset>))}
    </div>
  );
}



export function EnrolementPhysique() {
  const [apparente, setApparente] = useState("");
  const c = useCommun();
  const [images, setImages] = useState<Images>({});
  const [prospect, setProspect] = useState<Tiers | null>(null);
  const [rechercheProspect, setRechercheProspect] = useState(false);
  if (!c.donnees) return <Chargement />;
  const { ctx } = c.donnees;
  const { f, maj } = c;
  return (
    <Enrolement titre="Nouveau membre : personne physique" onglets={ONGLETS_MEMBRE} numero={c.cree?.numero} onglet={c.onglet} setOnglet={c.setOnglet}
      boite={c.boite} setBoite={c.setBoite}
      enregistrer={() => c.confirmer(async (m) => { const t = await api.tiers.creer({ ...f, premierDepot: m, liees: c.liees.map((t) => t.id) }, images, prospect?.id); await marquer(t, apparente); return t; },
        () => { setImages({}); setProspect(null); setApparente(""); })}
      prospect={() => c.setBoite({ type: "confirmation", message: "Voulez-vous vraiment enregistrer ce prospect ?", oui: async () => {
        const d = { nom: f.nom, prenom: f.prenom, naissance: f.naissance, lieuNaissance: f.lieuNaissance, sexe: f.sexe, profession: f.profession, pays: f.pays, province: f.province ?? "",
          ville: f.ville, commune: f.commune ?? "", quartier: f.quartier, rue: f.rue, numeroRue: f.numeroRue ?? "", email: f.email, bp: f.bp, telephoneFixe: f.telephoneFixe, telephone: f.telephone,
          sensibilisateurId: f.sensibilisateurId ?? null, commercialId: f.commercialId ?? null };
        try { await (prospect ? api.tiers.modifierProspect(prospect.id, d) : api.tiers.creerProspect(d)); setProspect(null); c.maj(enrolementVide(f.dateDemande)); c.setOnglet(0); c.setBoite({ type: "succes", message: "Enregistré avec succès !" }); }
        catch (x) { c.erreur(message(x)); }
      } })}
      textes={["Manuel Microfina++, p. 48 et 49 : onglets, champs de l'onglet Informations de base, boutons Suivant, Précédent, Enregistrer ; fiche des bénéficiaires (+Ajouter, Ajouter, Fermer)",
        "Champs des onglets non montrés, pris aux écrans qui affichent le client : contrat d'adhésion p. 52 (profession, fils de, et de), résiliation p. 56 (secteur, type d'activité, catégorie, nationalité, pièce, établie à, date d'expiration), rapport p. 58, situation p. 74 (domicile, BP, email)",
        "Listes lues dans le paramétrage : Info de base > Client > Général (S14 à S14n), Localisation (S20), Agence > Paramètre (S33)",
        "Manuel Microfina++, p. 10 et 11 : boîtes de confirmation, de succès et d'erreur",
        "PCCI § 10.1 : lieu de résidence (case Résident)",
        "Instr. BCC 15, art. 12 et 13 : pièce d'identité et ses mentions ; art. 14 : pièces admises",
        "Instr. BCC 15, art. 60 : personne politiquement exposée",
        "ARCHITECTURE P7 : enrôlement et visa par deux personnes"]}>

      {c.onglet === 0 && <InformationsDeBase genre="physique" f={f} maj={maj} ctx={ctx} numero={prospect?.numero ?? c.numero} depot={c.depot} setDepot={c.setDepot}
        choisirProspect={() => setRechercheProspect(true)} />}
      <Fiche titre="Prospects" ouverte={rechercheProspect} fermer={() => setRechercheProspect(false)}>
        <RechercheClient source={async (q) => (await api.tiers.prospects()).filter((x) => [x.numero, x.nom, x.prenom].join(" ").toLowerCase().includes(q))}
          choisir={(p) => { setProspect(p); setRechercheProspect(false);
            maj({ nom: p.nom, prenom: p.prenom, sexe: p.sexe, naissance: p.naissance, lieuNaissance: p.lieuNaissance, telephone: p.telephone,   // registre S37-6
              profession: p.profession, pays: p.pays, ville: p.ville, quartier: p.quartier, rue: p.rue, email: p.email, bp: p.bp, telephoneFixe: p.telephoneFixe,
              sensibilisateurId: p.sensibilisateurId ?? null, commercialId: p.commercialId ?? null }); }}
          fermer={() => setRechercheProspect(false)} />
      </Fiche>

      {c.onglet === 1 && <IdentitePhysique f={f} maj={maj} ctx={ctx} />}

      {c.onglet === 2 && <AutresRenseignements f={f} maj={maj} ctx={ctx} physique />}

      {/* Personnes autour du membre, une rubrique par rôle (plan d'allègement, point 3.3 ; Instr. BCC 15, art. 16, 17 b et 18) */}
      {c.onglet === 3 && <>
        <Rubrique titre="Personnes liées"><PersonnesLiees key={c.generation} liees={c.liees} onChange={c.setLiees} /></Rubrique>
        <Rubrique titre="Héritiers désignés"><Beneficiaires liste={f.beneficiaires ?? []} onChange={(l) => maj({ beneficiaires: l })} filiations={ctx.listesFiche.filiation ?? []} /></Rubrique>
        <Apparente valeur={apparente} onChange={setApparente} />
      </>}

      {c.onglet === 4 && <PhotosEtPieces key={c.generation} nature="physique" images={images} onChange={setImages} erreur={c.erreur} />}
    </Enrolement>
  );
}

// ---------- S38 : Client > Enrôlement > Entreprise (manuel p. 49 et 50) ----------



export function EnrolementEntreprise() {
  const [apparente, setApparente] = useState("");
  const c = useCommun();
  const [avecDirigeant, setAvecDirigeant] = useState(true);   // « par défaut, le champ [Renseigner Dirigeant] est coché » (p. 50)
  const [dirigeant, setDirigeant] = useState<RepresentantSaisi>(REPRESENTANT_VIDE);
  const [signataires, setSignataires] = useState<RepresentantSaisi[]>([]);
  const [effectifs, setEffectifs] = useState<Tiers[]>([]);
  const [controles, setControles] = useState<Controles>({});
  const [images, setImages] = useState<Images>({});
  if (!c.donnees) return <Chargement />;
  const { ctx } = c.donnees;
  const { f, maj } = c;
  function vider() { setAvecDirigeant(true); setDirigeant(REPRESENTANT_VIDE); setSignataires([]); setEffectifs([]); setControles({}); setImages({}); setApparente(""); }
  return (
    <Enrolement titre="Nouveau membre : entreprise" onglets={ONGLETS_MEMBRE} numero={c.cree?.numero} onglet={c.onglet} setOnglet={c.setOnglet}
      boite={c.boite} setBoite={c.setBoite}
      enregistrer={() => c.confirmer(async (m) => {
        const t = await api.tiers.creerEntreprise({ ...f, premierDepot: m, liees: c.liees.map((t) => t.id), beneficiairesEffectifs: effectifs.map((t) => t.id), controleEffectifs: versControles(effectifs, controles) }, avecDirigeant ? dirigeant : null, signataires);
        if (images.copiePiece || images.justificatifAdresse) await api.tiers.changerSpecimen(t.id, images);   // statuts et registre déposés dès l'enrôlement (plan 3.4)
        await marquer(t, apparente);
        return t;
      }, vider)}
      textes={["Manuel Microfina++, p. 49 : onglets, champs de l'onglet Informations de base, Renseigner Dirigeant coché par défaut, personnes liées (+Ajouter, Retirer), fiche des signataires",
        "Onglet Autres renseignements et listes : comme le client physique (S37) ; Forme juridique : Paramétrage > Info de base > Client > Général (S14i) ; Sensibilisateur, Gestionnaire, Commercial : Agence > Paramètre (S33)",
        "Manuel Microfina++, p. 10 et 11 : boîtes de confirmation, de succès et d'erreur",
        "PCCI § 10.1 : lieu de résidence ; § 10.2 : agents économiques (liste provisoire des types d'entreprise)",
        "Instr. BCC 15, art. 17 : dénomination, forme juridique, registre, siège, activité, dirigeants ; art. 18 : bénéficiaire effectif",
        "AUSCGIE, art. 6 : formes des sociétés commerciales",
        "Instr. BCC 15, art. 16 : représentants identifiés comme des clients ; art. 13 et 14 : pièces",
        "Instr. BCC 15, art. 60 : personne politiquement exposée",
        "ARCHITECTURE P7 : enrôlement et visa par deux personnes"]}>

      {c.onglet === 0 && <InformationsDeBase genre="entreprise" f={f} maj={maj} ctx={ctx} numero={c.numero} depot={c.depot} setDepot={c.setDepot} />}

      {c.onglet === 1 && <RenseignementsEntreprise f={f} maj={maj} ctx={ctx} />}

      {c.onglet === 2 && <AutresRenseignements f={f} maj={maj} ctx={ctx} activiteRequise />}

      {c.onglet === 3 && <>
        <Rubrique titre="Dirigeant">
          <label className="case"><input type="checkbox" checked={avecDirigeant} onChange={(e) => setAvecDirigeant(e.target.checked)} /><span>Renseigner Dirigeant</span></label>
          {avecDirigeant && <><RepriseFiche reprendre={(p) => setDirigeant({ ...dirigeant, ...p })} /><ChampsRepresentant r={dirigeant} maj={(p) => setDirigeant({ ...dirigeant, ...p })} ctx={ctx} qualite exposee />
            <ChargementImages images={{ photo: dirigeant.photo, signature: dirigeant.signature, copiePiece: dirigeant.copiePiece, copiePouvoir: dirigeant.copiePouvoir }}
              onChange={(i) => setDirigeant({ ...dirigeant, ...i })} erreur={c.erreur} qualite /></>}
        </Rubrique>
        <Rubrique titre="Signataires"><ListeRepresentants fiche="Signataire" ajouter="+Ajouter" liste={signataires} onChange={setSignataires} ctx={ctx} qualite erreur={c.erreur} /></Rubrique>
        <Rubrique titre="Personnes liées et bénéficiaires effectifs">
          <PersonnesLiees key={c.generation} liees={c.liees} onChange={c.setLiees} effectifs={effectifs} onEffectifs={setEffectifs} controles={controles} onControles={setControles} />
        </Rubrique>
        <Apparente valeur={apparente} onChange={setApparente} />
      </>}

      {c.onglet === 4 && <PhotosEtPieces key={c.generation} nature="entreprise" images={images} onChange={setImages} erreur={c.erreur} />}
    </Enrolement>
  );
}

// ---------- S39 : Client > Enrôlement > Groupe (manuel p. 47 et 50) ----------



/** Groupement solidaire : forme « Groupement… » (même règle que services.controler_groupe) ; ses membres sont des fiches existantes (plan 3.12) */
const estGroupement = (f: { formeJuridique?: string }) => (f.formeJuridique ?? "").trim().startsWith("Groupement");

export function EnrolementGroupe() {
  const [apparente, setApparente] = useState("");
  const c = useCommun();
  const [membres, setMembres] = useState<RepresentantSaisi[]>([]);
  const [solidaires, setSolidaires] = useState<Tiers[]>([]);   // groupement solidaire : fiches existantes (plan 3.12)
  const [dirigeant, setDirigeant] = useState<RepresentantSaisi>(REPRESENTANT_VIDE);   // groupe doté de la personnalité juridique (Instr. BCC 15, art. 17 et 21)
  const [effectifs, setEffectifs] = useState<Tiers[]>([]);
  const [controles, setControles] = useState<Controles>({});
  const [images, setImages] = useState<Images>({});
  if (!c.donnees) return <Chargement />;
  const { ctx } = c.donnees;
  const { f, maj } = c;
  const groupement = estGroupement(f), pj = personnaliteJuridique(f.formeJuridique);
  return (
    <Enrolement titre="Nouveau membre : groupe" onglets={ONGLETS_MEMBRE} numero={c.cree?.numero} onglet={c.onglet} setOnglet={c.setOnglet}
      boite={c.boite} setBoite={c.setBoite}
      enregistrer={() => c.confirmer(async (m) => { const t = await api.tiers.creerGroupe({ ...f, premierDepot: m, liees: c.liees.map((t) => t.id), ...(groupement ? { membresSolidaires: solidaires.map((x) => x.id) } : {}),
        ...(pj ? { beneficiairesEffectifs: effectifs.map((t) => t.id), controleEffectifs: versControles(effectifs, controles) } : {}) },
        groupement ? [] : membres, images, pj ? dirigeant : null); await marquer(t, apparente); return t; },
        () => { setMembres([]); setSolidaires([]); setDirigeant(REPRESENTANT_VIDE); setEffectifs([]); setControles({}); setImages({}); setApparente(""); })}
      textes={["Manuel Microfina++, p. 47 : groupements, associations, ONG ; p. 50 : onglets, champs de l'onglet Informations de base, membres du groupe (Ajouter, Enregistrer), personnes liées, photo",
        "Onglet Autres renseignements et listes : comme le client physique (S37) ; Type de groupe (S14f), Catégorie de groupe (S14j), Forme juridique du groupe (S14o ; loi 004/2001, art. 2) : Paramétrage > Info de base > Client > Général ; Sensibilisateur, Gestionnaire, Commercial : Agence > Paramètre (S33)",
        "Manuel Microfina++, p. 10 et 11 : boîtes de confirmation, de succès et d'erreur",
        "PCCI § 10.1 : lieu de résidence ; § 10.2 : agents économiques (associations et ONG : institutions sans but lucratif)",
        "Instr. BCC 15, art. 11 et 17 : identification d'une personne morale ou d'une autre entité juridique",
        "Instr. BCC 15, art. 13 et 14 : identité des membres",
        "Instr. BCC 15, art. 60 : personne politiquement exposée",
        "ARCHITECTURE P7 : enrôlement et visa par deux personnes"]}>

      {c.onglet === 0 && <InformationsDeBase genre="groupe" f={f} maj={maj} ctx={ctx} numero={c.numero} depot={c.depot} setDepot={c.setDepot} />}

      {c.onglet === 1 && <RenseignementsGroupe f={f} maj={maj} ctx={ctx} />}

      {c.onglet === 2 && <AutresRenseignements f={f} maj={maj} ctx={ctx} activiteRequise={pj} />}

      {c.onglet === 3 && <>
        {/* Groupe doté de la personnalité juridique : dirigeant exigé, comme l'entreprise (loi 22/068, art. 34, al. 4 ; Instr. BCC 15, art. 17 et 21) */}
        {pj && <Rubrique titre="Dirigeant">
          <RepriseFiche reprendre={(p) => setDirigeant({ ...dirigeant, ...p })} /><ChampsRepresentant r={dirigeant} maj={(p) => setDirigeant({ ...dirigeant, ...p })} ctx={ctx} qualite exposee />
          <ChargementImages images={{ photo: dirigeant.photo, signature: dirigeant.signature, copiePiece: dirigeant.copiePiece, copiePouvoir: dirigeant.copiePouvoir }}
            onChange={(i) => setDirigeant({ ...dirigeant, ...i })} erreur={c.erreur} qualite />
        </Rubrique>}
        <Rubrique titre="Membres du groupe">{groupement ? <PersonnesLiees key={c.generation} liees={solidaires} onChange={setSolidaires} />
          : <ListeRepresentants fiche="Membre du groupe" ajouter="Ajouter" liste={membres} onChange={setMembres} ctx={ctx} qualite={pj} erreur={c.erreur} identification />}</Rubrique>
        <Rubrique titre={pj ? "Personnes liées et bénéficiaires effectifs" : "Personnes liées"}>
          <PersonnesLiees key={c.generation} liees={c.liees} onChange={c.setLiees} {...(pj ? { effectifs, onEffectifs: setEffectifs, controles, onControles: setControles } : {})} />
        </Rubrique>
        <Apparente valeur={apparente} onChange={setApparente} />
      </>}

      {c.onglet === 4 && <PhotosEtPieces key={c.generation} nature="groupe" statuts={pj} images={images} onChange={setImages} erreur={c.erreur} />}
    </Enrolement>
  );
}

// ---------- S46 : Client > Mise à jour d'un client (manuel p. 56) ----------

/** Onglets de la capture p. 56 (client physique) ; entreprise et groupe : ceux de leur enrôlement, sans l'onglet Photo, repris par S49 (registre S46-2) */
const TITRES_MODIFICATION = { physique: "Modification : personne physique", morale: "Modification : entreprise", groupe: "Modification : groupe" } as const;
/** Signataire ou membre déjà enregistré : gardé tel quel, avec ses images, ou retiré */
const gardeRepresentant = ({ photo, specimen, copiePiece, copiePouvoir, ...r }: Tiers["signataires"][number]): RepresentantSaisi => ({ ...r, existant: { photo, specimen, copiePiece, copiePouvoir } });

/** Interdiction judiciaire d'émettre ou de se faire délivrer un instrument de paiement, notée sur la fiche (loi 18/019, art. 91 ; Instr. BCC 52, art. 10) */
function InterdictionJudiciaire({ t, x, setX, setBoite }: { t: Tiers; x: Tiers["interdiction"]; setX: (v: Tiers["interdiction"]) => void; setBoite: (b: Boite) => void }) {
  const [le, setLe] = useState(""), [duree, setDuree] = useState(""), [ref, setRef] = useState("");
  const [levee, setLevee] = useState(""), [refLevee, setRefLevee] = useState("");
  const confirmer = (faire: () => Promise<Tiers["interdiction"]>) => setBoite({ type: "confirmation", message: "Voulez-vous vraiment enregistrer ?", oui: async () => {
    try { setX(await faire()); setLe(""); setDuree(""); setRef(""); setLevee(""); setRefLevee(""); setBoite({ type: "succes", message: "Enregistré avec succès !" }); }
    catch (e) { setBoite({ type: "erreur", message: message(e) }); }
  } });
  if (x?.enCours) return <>
    <Champ libelle="Interdiction judiciaire prononcée le :">{(p) => <Lecture {...p} value={x.prononceeLe} />}</Champ>
    <Champ libelle="Durée (ans) :">{(p) => <Lecture {...p} value={String(x.dureeAns)} />}</Champ>
    <Champ libelle="Référence :">{(p) => <Lecture {...p} value={x.reference} />}</Champ>
    <ChampDate libelle="Mainlevée le : *" valeur={levee} onChange={setLevee} />
    <Champ libelle="Référence : *">{(p) => <input {...p} className="saisie" autoComplete="off" value={refLevee} onChange={(e) => setRefLevee(e.target.value)} />}</Champ>
    <div className="actions-onglets"><button className="bouton secondaire" type="button"
      onClick={() => confirmer(() => api.conformite.leverInterdiction(t.id, { mainleveeLe: levee, reference: refLevee }))}>Mainlevée</button></div>
  </>;
  return <>
    <ChampDate libelle="Interdiction judiciaire prononcée le : *" valeur={le} onChange={setLe} />
    <Champ libelle="Durée (ans) : *">{(p) => <input {...p} className="saisie code court" inputMode="numeric" autoComplete="off" value={duree}
      onChange={(e) => /^\d?$/.test(e.target.value.trim()) && setDuree(e.target.value.trim())} />}</Champ>
    <Champ libelle="Référence : *">{(p) => <input {...p} className="saisie" autoComplete="off" value={ref} onChange={(e) => setRef(e.target.value)} />}</Champ>
    <div className="actions-onglets"><button className="bouton secondaire" type="button"
      onClick={() => confirmer(() => api.conformite.noterInterdiction(t.id, { prononceeLe: le, dureeAns: duree ? Number(duree) : undefined, reference: ref }))}>Noter</button></div>
  </>;
}

/** Choix du porteur q04 : client concerné par une infraction de blanchiment, sur une décision judiciaire notifiée, déclaré à la CIP/SRLBC-FTP
 *  (Instr. BCC 52, art. 24 et 25). Une condamnation peut suivre une poursuite. */
const NATURES_INFRACTION = [["poursuite", "Poursuite"], ["condamnation", "Condamnation"]] as const;
function InfractionBlanchiment({ t, x, setX, setBoite }: { t: Tiers; x: Tiers["infraction"]; setX: (v: Tiers["infraction"]) => void; setBoite: (b: Boite) => void }) {
  const [le, setLe] = useState(""), [nature, setNature] = useState(""), [ref, setRef] = useState("");
  const noter = () => setBoite({ type: "confirmation", message: "Voulez-vous vraiment enregistrer ?", oui: async () => {
    try { setX(await api.conformite.noterInfraction(t.id, { decisionLe: le, nature, reference: ref })); setLe(""); setNature(""); setRef(""); setBoite({ type: "succes", message: "Enregistré avec succès !" }); }
    catch (e) { setBoite({ type: "erreur", message: message(e) }); }
  } });
  return <>
    {x && <Champ libelle="Infraction de blanchiment :">{(p) => <Lecture {...p} value={`${NATURES_INFRACTION.find(([k]) => k === x.nature)?.[1] ?? ""} ${x.reference} du ${fr(x.decisionLe)}`} />}</Champ>}
    {x?.nature !== "condamnation" && <>
      <ChampDate libelle="Décision judiciaire (blanchiment) du : *" valeur={le} onChange={setLe} />
      <Champ libelle="Nature de la décision : *">{(p) => <select {...p} className="saisie" value={nature} onChange={(e) => setNature(e.target.value)}>
        <option value=""></option>{NATURES_INFRACTION.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>}</Champ>
      <Champ libelle="Référence de la décision : *">{(p) => <input {...p} className="saisie" autoComplete="off" value={ref} onChange={(e) => setRef(e.target.value)} />}</Champ>
      <div className="actions-onglets"><button className="bouton secondaire" type="button" onClick={noter}>Noter la décision</button></div>
    </>}
  </>;
}

/** Mise à jour : la même fiche que « Nouveau membre », ouverte en modification depuis la fiche du membre ; Enregistrer et Annuler (plan d'allègement, point 3.2).
 *  La modification reste validée par une autre personne (Membres à viser, 3.6). */
export function MiseAJourClient() {
  const { donnees: ctx } = useDonnees(() => api.referentiel.contexte());
  const [t, setT] = useState<Tiers | null>(null);
  useTiersDeLAdresse((x) => void choisir(x));   // ouvert depuis la fiche du membre (plan 3.8)
  const [f, setF] = useState<NouveauTiers | null>(null);
  const [liees, setLiees] = useState<Tiers[]>([]);
  const [effectifs, setEffectifs] = useState<Tiers[]>([]);
  const [controles, setControles] = useState<Controles>({});
  const [avecDirigeant, setAvecDirigeant] = useState(false);
  const [dirigeant, setDirigeant] = useState<RepresentantSaisi>(REPRESENTANT_VIDE);
  const [liste, setListe] = useState<RepresentantSaisi[]>([]);   // signataires ou membres
  const [solidaires, setSolidaires] = useState<Tiers[]>([]);   // groupement solidaire (plan 3.12)
  const [images, setImages] = useState<Images>({});
  const [apparente, setApparente] = useState("");
  const [icu, setIcu] = useState("");   // identifiant client unique donné par la BCC (Instr. BCC 52, art. 13 ; plan 3.16)
  const [interdiction, setInterdiction] = useState<Tiers["interdiction"]>(null);   // loi 18/019, art. 91
  const [infraction, setInfraction] = useState<Tiers["infraction"]>(null);   // Instr. BCC 52, art. 24 et 25 (q04)
  const [onglet, setOnglet] = useState(0);
  const [recherche, setRecherche] = useState(false);
  const [boite, setBoite] = useState<Boite | null>(null);
  if (!ctx) return <Chargement />;
  const genre = t?.type ?? "physique";
  const onglets = ONGLETS_MEMBRE, nom = onglets[onglet] ?? onglets[0];
  const titre = TITRES_MODIFICATION[genre];
  const maj = (p: Partial<NouveauTiers>) => f && setF({ ...f, ...p });
  const sel = (k: "typeClient" | "zone") => ({ value: f?.[k] ?? "", onChange: (e: React.ChangeEvent<HTMLSelectElement>) => maj({ [k]: e.target.value }) });
  const nombre = (k: "nbHommes" | "nbFemmes") => ({ value: String(f?.[k] || ""), onChange: (e: React.ChangeEvent<HTMLInputElement>) => {
    const v = e.target.value.trim(); if (/^\d{0,6}$/.test(v)) maj({ [k]: Number(v) });
  } });
  const lire = async (ids: number[]) => (await Promise.all(ids.map((id) => api.tiers.lire(id)))).filter((y): y is Tiers => !!y);

  async function choisir(x: Tiers) {
    setT(x); setF({ ...x }); setImages({}); setApparente(x.apparente ?? ""); setIcu(x.icu ?? ""); setOnglet(0); setRecherche(false);
    setAvecDirigeant(!!x.dirigeant);
    setDirigeant(x.dirigeant ? (({ photo: _p, specimen: _s, copiePiece: _c, copiePouvoir: _v, ...r }) => r)(x.dirigeant) : REPRESENTANT_VIDE);
    setListe((x.type === "groupe" ? x.membres : x.signataires).map(gardeRepresentant));
    setLiees(await lire(x.liees)); setEffectifs(await lire(x.beneficiairesEffectifs ?? []));
    setSolidaires(x.type === "groupe" ? await lire((await api.groupes.duTiers(x.id)).map((m) => m.tiersId)) : []);
    const lu = await api.tiers.lire(x.id);
    setInterdiction(lu?.interdiction ?? null); setInfraction(lu?.infraction ?? null);
    setControles(Object.fromEntries((x.beneficiairesEffectifs ?? []).map((id, i) => [id, x.controleEffectifs?.[i] ?? CONTROLE_VIDE])));
  }
  function vider() { setT(null); setF(null); setInterdiction(null); setInfraction(null); setSolidaires([]); setLiees([]); setEffectifs([]); setControles({}); setListe([]); setImages({}); setOnglet(0); }
  function terminer() {
    if (!t || !f) { setBoite({ type: "erreur", message: "Rechercher d'abord le membre." }); return; }
    const pj = t.type === "groupe" && personnaliteJuridique(f.formeJuridique);
    const d = { ...f, liees: liees.map((x) => x.id), ...(t.type === "morale" || pj ? { beneficiairesEffectifs: effectifs.map((x) => x.id), controleEffectifs: versControles(effectifs, controles) } : {}) };
    const groupement = t.type === "groupe" && estGroupement(f);
    if (groupement) Object.assign(d, { membresSolidaires: solidaires.map((x) => x.id) });
    const r = t.type === "morale" ? { dirigeant: avecDirigeant ? dirigeant : null, signataires: liste }
      : t.type === "groupe" ? { membres: groupement ? [] : liste, dirigeant: pj ? dirigeant : null } : {};
    setBoite({ type: "confirmation", message: "Voulez-vous vraiment enregistrer ?", oui: async () => {
      try {
        await api.tiers.modifier(t.id, d, r);
        if (Object.values(images).some(Boolean)) await api.tiers.changerSpecimen(t.id, images);   // photos et pièces de la même fiche (plan 3.2, 3.4)
        await marquer(t, apparente, t.apparente);
        if (icu.trim() && icu.trim() !== (t.icu ?? "")) await api.conformite.noterIcu(t.id, { icu });
        vider(); setBoite({ type: "succes", message: "Enregistré avec succès !" });
      }
      catch (x) { setBoite({ type: "erreur", message: message(x) }); }
    } });
  }
  const erreur = (m: string) => setBoite({ type: "erreur", message: m });
  const types = genre === "morale" ? ctx.typesEntreprise : genre === "groupe" ? ctx.typesGroupe : ctx.typesClient;
  const pj = genre === "groupe" && personnaliteJuridique(f?.formeJuridique);   // groupe doté de la personnalité juridique : identifié comme une personne morale

  return (
    <>
      <h2>{titre}</h2>
      <section className="bloc pile" aria-label="Client">
        <div className="formulaire">
          <div className="ligne-champ">
            <Champ libelle="N° Client">{(p) => <input {...p} className="saisie code" readOnly value={t?.numero ?? ""} />}</Champ>
            <button className="bouton secondaire" type="button" aria-label="Rechercher un client" onClick={() => setRecherche(true)}>Rechercher</button>
          </div>
          <Champ libelle="Intitulé">{(p) => <Lecture {...p} value={t ? t.intitule || nomComplet(t) : ""} />}</Champ>
          <Champ libelle="Nature">{(p) => <Lecture {...p} value={t ? ({ physique: "Personne physique", morale: "Entreprise", groupe: "Groupe" } as const)[t.type] : ""} />}</Champ>
        </div>
      </section>
      <div className="onglets" role="tablist" aria-label={titre}>
        {onglets.map((o, i) => <button key={o} type="button" role="tab" id={`onglet-${i}`} aria-controls="volet" aria-selected={i === onglet} onClick={() => setOnglet(i)}>{o}</button>)}
      </div>
      <section className="bloc pile" id="volet" role="tabpanel" aria-labelledby={`onglet-${onglet}`}><Formulaire className="pile" envoyer={terminer}>
        <h2>{nom}</h2>
        {f && t && (
          <fieldset className="sans-cadre pile">
            {nom === "Informations de base" && (
              <div className="deux-colonnes">
                <div className="pile">
                  <ChampDate libelle="Date demande : *" valeur={f.dateDemande} onChange={(v) => maj({ dateDemande: v })} requis />
                  {genre === "morale" && <Champ libelle="Agent économique (PCCI) : *">{(p) =>
                    <select {...p} className="saisie" required {...sel("typeClient")}><option value=""></option>{types.map((x) => <option key={x} value={x}>{enClair(x)}</option>)}</select>}</Champ>}
                  {genre === "groupe" && <>
                    <Champ libelle="Nombre d'Homme :">{(p) => <input {...p} className="saisie code court" inputMode="numeric" autoComplete="off" {...nombre("nbHommes")} />}</Champ>
                    <Champ libelle="Nombre de Femme :">{(p) => <input {...p} className="saisie code court" inputMode="numeric" autoComplete="off" {...nombre("nbFemmes")} />}</Champ>
                  </>}
                  <ChampsRelation f={f} maj={maj} morale={genre === "morale" || pj} />
                </div>
                <div className="pile">
                  <Champ libelle="ICU (BCC) :">{(p) => <input {...p} className="saisie code" autoComplete="off" value={icu} onChange={(e) => setIcu(e.target.value)} />}</Champ>
                  <InterdictionJudiciaire key={t.id} t={t} x={interdiction} setX={setInterdiction} setBoite={setBoite} />
                  <InfractionBlanchiment key={`i${t.id}`} t={t} x={infraction} setX={setInfraction} setBoite={setBoite} />
                  <SuiviCommercial f={f} maj={maj} ctx={ctx} zoneRequise={genre === "morale"} />
                </div>
              </div>
            )}
            {nom === "Identité" && (genre === "physique" ? <IdentitePhysique f={f} maj={maj} ctx={ctx} />
              : genre === "morale" ? <RenseignementsEntreprise f={f} maj={maj} ctx={ctx} /> : <RenseignementsGroupe f={f} maj={maj} ctx={ctx} />)}
            {nom === "Adresse et activité" && <AutresRenseignements f={f} maj={maj} ctx={ctx} physique={genre === "physique"} activiteRequise={genre === "morale" || pj} />}
            {nom === "Personnes" && <>
              {genre === "morale" && <>
                <Rubrique titre="Dirigeant">
                  <label className="case"><input type="checkbox" checked={avecDirigeant} onChange={(e) => setAvecDirigeant(e.target.checked)} /><span>Renseigner Dirigeant</span></label>
                  {avecDirigeant && <><RepriseFiche reprendre={(p) => setDirigeant({ ...dirigeant, ...p })} /><ChampsRepresentant r={dirigeant} maj={(p) => setDirigeant({ ...dirigeant, ...p })} ctx={ctx} qualite exposee />
            <ChargementImages images={{ photo: dirigeant.photo, signature: dirigeant.signature, copiePiece: dirigeant.copiePiece, copiePouvoir: dirigeant.copiePouvoir }}
              onChange={(i) => setDirigeant({ ...dirigeant, ...i })} erreur={erreur} qualite /></>}
                </Rubrique>
                <Rubrique titre="Signataires"><ListeRepresentants fiche="Signataire" ajouter="+Ajouter" liste={liste} onChange={setListe} ctx={ctx} qualite erreur={erreur} /></Rubrique>
              </>}
              {pj && <Rubrique titre="Dirigeant">
                <RepriseFiche reprendre={(p) => setDirigeant({ ...dirigeant, ...p })} /><ChampsRepresentant r={dirigeant} maj={(p) => setDirigeant({ ...dirigeant, ...p })} ctx={ctx} qualite exposee />
                <ChargementImages images={{ photo: dirigeant.photo, signature: dirigeant.signature, copiePiece: dirigeant.copiePiece, copiePouvoir: dirigeant.copiePouvoir }}
                  onChange={(i) => setDirigeant({ ...dirigeant, ...i })} erreur={erreur} qualite />
              </Rubrique>}
              {genre === "groupe" && <Rubrique titre="Membres du groupe">{estGroupement(f) ? <PersonnesLiees liees={solidaires} onChange={setSolidaires} />
                : <ListeRepresentants fiche="Membre du groupe" ajouter="Ajouter" liste={liste} onChange={setListe} ctx={ctx} qualite={pj} erreur={erreur} identification />}</Rubrique>}
              <Rubrique titre={genre === "morale" || pj ? "Personnes liées et bénéficiaires effectifs" : "Personnes liées"}>
                <PersonnesLiees liees={liees} onChange={setLiees} {...(genre === "morale" || pj ? { effectifs, onEffectifs: setEffectifs, controles, onControles: setControles } : {})} />
              </Rubrique>
              {genre === "physique" && <Rubrique titre="Héritiers désignés"><Beneficiaires liste={f.beneficiaires ?? []} onChange={(l) => maj({ beneficiaires: l })} filiations={ctx.listesFiche.filiation ?? []} /></Rubrique>}
              <Apparente valeur={apparente} onChange={setApparente} />
            </>}
            {nom === "Photos et pièces" && <PhotosEtPieces nature={genre === "morale" ? "entreprise" : genre} statuts={pj} images={images} onChange={setImages} erreur={erreur} />}
          </fieldset>
        )}
        <div className="actions-onglets">
          <button className="bouton" type="submit" disabled={!t}>Enregistrer</button>
          <button className="bouton secondaire" type="button" onClick={vider}>Annuler</button>
        </div>
        <Textes sources={["Manuel Microfina++, p. 56 : écran Modification d'un client physique ; la même fiche que l'enrôlement, Enregistrer et Annuler (plan d'allègement, point 3.2)",
          "Manuel Microfina++, p. 54 : le client modifié est validé puis réactivé (S42)",
          "Manuel Microfina++, p. 10 et 11 : boîtes de confirmation, de succès et d'erreur",
          "Instr. BCC 15, art. 10 : identification à refaire quand les éléments du client changent ; art. 12 et 13 : mentions de l'identité, exigées à la mise à jour ; art. 14, 16 à 18 et 60",
          "Instr. BCC 37, annexe : changement d'éléments du dossier du client, gratuit"]} />
      </Formulaire></section>
      <Fiche titre="Recherche d'un client" ouverte={recherche} fermer={() => setRecherche(false)}>
        <RechercheClient source={async (q) => (q ? (await api.tiers.rechercher(q)).filter((x) => x.statut === "actif" || x.statut === "modifie_a_revalider") : [])}
          choisir={(x) => void choisir(x)} fermer={() => setRecherche(false)} />
      </Fiche>
      <Dialogue boite={boite} fermer={() => setBoite(null)} />
    </>
  );
}
