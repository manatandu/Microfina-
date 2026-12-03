// Écart E15 (docs/reglementaire/ECARTS-2026-11-15.md) : Paramétrage > Produit > Conditions de banque. État imposé par l'Instr. BCC 40, absent de Microfina++.
// Art. 2 (contenu), art. 3 (affichage trimestriel et à chaque changement, transmission à la BCC), art. 4 (libellés, tarifs, dates de valeur), art. 5 (police 12).
// Registre E15-1, E15-2, T357 et T358.
import { useState } from "react";
import { api } from "../donnees/api";
import { useDonnees } from "../lib/useDonnees";
import { fr } from "../lib/dates";
import { imprimer } from "../lib/imprimer";
import { exporterClasseur } from "../lib/excel";
import { enClair } from "../lib/enclair";
import { montant, type Devise } from "@design/montant.js";
import { Champ, Chargement, Textes } from "../composants";
import { PiedDocument, TeteA4 } from "../composants/Documents";

type Etat = Awaited<ReturnType<typeof api.conditionsBanque.etat>>;
type Teg = Awaited<ReturnType<typeof api.conditionsBanque.tegDuMois>>;
const pct = (v: number | null) => (v === null ? "" : `${v.toLocaleString("fr-FR", { maximumFractionDigits: 4 })} %`);
const valeur = (nature: string, v: number | null, devise: Devise = "CDF") => (v === null ? "" : nature === "Taux" ? pct(v / 100) : montant(v, devise));
const valeurCredit = (nature: string, v: number | null, devise: string) => (v === null || !nature ? "" : nature === "Taux" ? pct(v) : montant(Math.round(v * 100), devise as Devise));
const trimestre = (d: string) => (d ? `${Math.floor((Number(d.slice(5, 7)) - 1) / 3) + 1}e trimestre ${d.slice(0, 4)}` : "");

const ONGLETS = ["Conditions de banque", "Taux et TEG du mois"];   // V019-6 : Instr. BCC 38, art. 16 (registre T357)
export default function ConditionsBanque() {
  const [onglet, setOnglet] = useState(0);
  return (
    <>
      <div className="onglets" role="tablist" aria-label="Conditions de banque">
        {ONGLETS.map((o, i) => <button key={o} type="button" role="tab" id={`cb-${i}`} aria-controls="cb-volet" aria-selected={i === onglet} onClick={() => setOnglet(i)}>{o}</button>)}
      </div>
      {onglet === 0 ? <Conditions /> : <TegMois />}
    </>
  );
}

function Conditions() {
  const { donnees, erreur } = useDonnees(() => api.conditionsBanque.etat());
  if (erreur) return <><p role="alert" className="erreur-champ">{erreur}</p></>;
  if (!donnees) return <Chargement />;
  return (
    <>
      <section className="bloc pile" id="cb-volet" role="tabpanel" aria-labelledby="cb-0">
        <Document e={donnees} />
        <div className="actions-onglets"><button className="bouton" type="button" onClick={() => imprimer(".bloc .a-imprimer")}>Imprimer</button></div>
        <Textes sources={["Instr. BCC 40, art. 2 : taux applicables, prélèvements obligatoires au profit de l'État, commissions, frais d'assurance et autres frais",
          "Instr. BCC 40, art. 3 et 4 : affichage permanent dans les agences et guichets, chaque trimestre et à chaque changement ; copie à la BCC (Direction de la Surveillance des Intermédiaires Financiers)",
          "Instr. BCC 40, art. 5 : police d'au moins 12 ; art. 6 : informations exactes et à jour. L'état reprend le paramétrage du jour"]} />
      </section>
    </>
  );
}

function Document({ e }: { e: Etat }) {
  const en = e.entete;
  const parts = e.frais.filter((f) => f.part), commissions = e.frais.filter((f) => !f.part);
  return (
    <article className="releve-std contrat-dat a-imprimer" aria-label="Conditions de banque imprimées">
      <TeteA4 e={en} num={<>{trimestre(e.date)}<br />En vigueur au <span className="chiffres">{fr(e.date)}</span></>} titre="CONDITIONS DE BANQUE" />
      <h3>1. Produits d'épargne</h3>
      <table className="releve-detail">
        <thead><tr><th scope="col">Produit</th><th scope="col">Devise</th><th scope="col">Solde minimum</th><th scope="col">Retrait maximum par jour</th><th scope="col">Intérêt</th></tr></thead>
        <tbody>
          {e.epargne.length === 0 && <tr><td colSpan={5}>Aucun produit actif.</td></tr>}
          {e.epargne.map((p) => <tr key={p.code}><td>{p.libelle}</td><td>{p.devise}</td><td className="chiffres">{montant(p.soldeMinimum, p.devise as Devise)}</td>
            <td className="chiffres">{p.retraitMaxJour ? montant(p.retraitMaxJour, p.devise as Devise) : "Aucun"}</td>
            <td>{p.categorie === "DAT" ? `${pct(p.tauxInteret ?? 0)} l'an${p.tauxNegociable ? ", négociable" : ""}` : p.calculInteret && p.tauxInteret ? `${pct(p.tauxInteret)} l'an` : "Aucun intérêt"}</td></tr>)}
        </tbody>
      </table>
      {/* Instr. BCC 40, art. 4 et 6 : tarifs exacts, avec leur unité, comme au paramétrage du produit (registre T273) */}
      <h3>2. Produits de crédit</h3>
      <table className="releve-detail">
        <thead><tr><th scope="col">Produit</th><th scope="col">Devise</th><th scope="col">Taux d'intérêt</th><th scope="col">Taux différé</th><th scope="col">Périodicité</th><th scope="col">Type, mode de calcul</th>
          <th scope="col">Pénalité de retard</th><th scope="col">Remboursement anticipé</th><th scope="col">Frais et commissions</th></tr></thead>
        <tbody>
          {e.credit.length === 0 && <tr><td colSpan={9}>Aucun produit actif.</td></tr>}
          {e.credit.map((p) => <tr key={p.numero}><td>{p.nom}</td><td>{p.devise}</td><td className="chiffres">{`${pct(p.tauxInteret)} par mois`}</td>
            <td className="chiffres">{`${pct(p.tauxDiffere)} par mois`}</td><td>{p.periodicite}</td>
            <td>{[p.typeInteret, p.modeCalcul].filter(Boolean).join(", ")}</td><td className="chiffres">{`${pct(p.penaliteRetard)} par mois`}</td><td className="chiffres">{`${pct(p.penaliteAnticipation)} des intérêts restant dus`}</td>
            <td>{[...p.frais.map((f) => `${f.type} : ${valeurCredit(f.nature, f.valeur, p.devise)}`),
              p.epargne.valeur ? `Épargne obligatoire : ${valeurCredit(p.epargne.nature, p.epargne.valeur, p.devise)}` : "",
              p.assurance.valeur ? `Assurance : ${valeurCredit(p.assurance.nature, p.assurance.valeur, p.devise)}` : "",
              p.solidarite.valeur ? `Fonds de solidarité : ${valeurCredit(p.solidarite.nature, p.solidarite.valeur, p.devise)}, ${p.solidarite.destination}` : ""].filter(Boolean).join(" ; ")}</td></tr>)}
        </tbody>
      </table>
      {/* La part sociale est une part du capital, remboursable, pas une commission : elle se publie à part (loi 002/2002, art. 20 et 22 ; Instr. BCC 40, art. 2 et 6 ;
          plan d'allègement, point 0.14 ; registre SP01-4) */}
      {parts.length > 0 && <><h3>Part sociale</h3>
        <table className="releve-detail">
          <thead><tr><th scope="col">Pour</th><th scope="col">Valeur de la part</th><th scope="col">Nature</th></tr></thead>
          <tbody>{parts.map((f, i) => <tr key={i}><td>{f.pour}</td><td className="chiffres">{valeur(f.nature, f.valeur)}</td><td>Part du capital social, remboursable au départ du membre</td></tr>)}</tbody>
        </table></>}
      <h3>3. Frais et commissions sur opérations</h3>
      <table className="releve-detail">
        <thead><tr><th scope="col">Frais</th><th scope="col">Opération</th><th scope="col">Pour</th><th scope="col">Tarif</th><th scope="col">Fondement</th></tr></thead>
        <tbody>
          {commissions.length === 0 && <tr><td colSpan={5}>Aucun frais paramétré.</td></tr>}
          {commissions.map((f, i) => <tr key={i}><td>{f.libelle}</td><td>{enClair(f.operation)}</td><td>{f.pour}</td><td className="chiffres">{valeur(f.nature, f.valeur)}</td>
            <td>{f.fondement}{f.autorisationBcc ? ` : ${f.autorisationBcc}` : ""}</td></tr>)}
        </tbody>
      </table>
      <h3>4. Prélèvements au profit de l'État</h3>
      <p>Retenue à la source de {e.retenueInterets} % sur les intérêts des dépôts des personnes physiques (loi n° 23/053, art. 120).</p>
      <h3>5. Dates de valeur</h3>
      <p>Toute opération prend la date de valeur du jour où elle est passée.</p>
      <PiedDocument e={en}><span>Instruction BCC n° 40, art. 2 à 6</span></PiedDocument>
    </article>
  );
}

const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
const teg = (v: number | null) => (v === null ? "" : `${v.toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} %`);
const maturite = (b: Teg["bareme"][number]) => (!b.aTerme ? "À vue" : b.durees.length ? `${b.durees.join(", ")} mois` : "À terme");
const tauxCrediteur = (b: Teg["bareme"][number]) => (b.taux === null ? "Aucun intérêt" : `${pct(b.taux)} l'an${b.negociable ? ", négociable" : ""}`);

/** V019-6 : barème des taux créditeurs par maturité et devise, TEG moyen par catégorie, TEG individuels du mois (Instr. BCC 38, art. 16, al. 1 et 2) */
function TegMois() {
  const { donnees: j } = useDonnees(() => api.journees.courante());
  const [choix, setChoix] = useState<string | null>(null);
  const mois = choix ?? (j?.date ?? "").slice(0, 7);
  const { donnees, erreur } = useDonnees(() => (mois ? api.conditionsBanque.tegDuMois(mois) : Promise.resolve(null)), [mois]);
  if (j === undefined) return <Chargement />;
  const exporter = (e: Teg) => exporterClasseur(`Taux et TEG du mois ${e.mois}`, [
    { nom: "Barème des taux créditeurs", entetes: ["Produit", "Devise", "Maturité", "Taux annuel"], lignes: e.bareme.map((b) => [b.libelle, b.devise, maturite(b), tauxCrediteur(b)]) },
    { nom: "TEG moyen par catégorie", entetes: ["Catégorie", "Nombre de crédits", "TEG moyen"], lignes: e.tegCategories.map((c) => [c.categorie, c.nombre, c.tegMoyen ?? ""]) },
    { nom: "TEG individuels", entetes: ["Produit", "Catégorie", "Devise", "Montant", "Durée (mois)", "Mise en place le", "TEG"],
      lignes: e.tegIndividuels.map((x) => [x.produit, x.categorie, x.devise, x.montant / 100, x.duree, fr(x.date), x.teg]) }], [e.entete.nom, e.mois]);
  return (
    <section className="bloc pile" id="cb-volet" role="tabpanel" aria-labelledby="cb-1">
      <div className="ligne-champ">
        <Champ libelle="Mois">{(p) => <input {...p} className="saisie code" type="month" value={mois} onChange={(x) => setChoix(x.target.value)} />}</Champ>
      </div>
      {erreur && <p role="alert" className="erreur-champ">{erreur}</p>}
      {donnees && <DocumentTeg e={donnees} />}
      <div className="actions-onglets">
        <button className="bouton" type="button" disabled={!donnees} onClick={() => imprimer(".bloc .a-imprimer")}>Imprimer</button>
        <button className="bouton secondaire" type="button" disabled={!donnees} onClick={() => donnees && exporter(donnees)}>Exporter</button>
      </div>
      <Textes sources={["Instr. BCC 38, art. 16, al. 1 : barème des taux d'intérêt créditeurs par maturité, en monnaie nationale et en monnaies étrangères, et TEG moyen par catégorie de crédit, transmis chaque mois à la BCC par voie électronique",
        "Instr. BCC 38, art. 16, al. 2 : TEG individuels de chaque crédit, affichés en permanence ; loi 002/2002, art. 79 : sans nom ni compte du client"]} />
    </section>
  );
}

function DocumentTeg({ e }: { e: Teg }) {
  const [a, m] = e.mois.split("-");
  return (
    <article className="releve-std contrat-dat a-imprimer" aria-label="Taux et TEG du mois imprimés">
      <TeteA4 e={e.entete} num={<>{MOIS[Number(m) - 1]} {a}</>} titre="TAUX ET TEG DU MOIS" />
      <h3>1. Barème des taux d'intérêt créditeurs</h3>
      <table className="releve-detail">
        <thead><tr><th scope="col">Produit</th><th scope="col">Devise</th><th scope="col">Maturité</th><th scope="col">Taux annuel</th></tr></thead>
        <tbody>
          {e.bareme.length === 0 && <tr><td colSpan={4}>Aucun produit actif.</td></tr>}
          {e.bareme.map((b) => <tr key={b.code}><td>{b.libelle}</td><td>{b.devise}</td><td>{maturite(b)}</td><td className="chiffres">{tauxCrediteur(b)}</td></tr>)}
        </tbody>
      </table>
      <h3>2. TEG moyen par catégorie de crédit</h3>
      <table className="releve-detail">
        <thead><tr><th scope="col">Catégorie</th><th scope="col">Nombre de crédits</th><th scope="col">TEG moyen</th></tr></thead>
        <tbody>{e.tegCategories.map((c) => <tr key={c.categorie}><td>{c.categorie}</td><td className="chiffres">{c.nombre}</td><td className="chiffres">{teg(c.tegMoyen)}</td></tr>)}</tbody>
      </table>
      <h3>3. TEG individuels des crédits mis en place</h3>
      <table className="releve-detail">
        <thead><tr><th scope="col">Produit</th><th scope="col">Catégorie</th><th scope="col">Devise</th><th scope="col">Montant</th><th scope="col">Durée</th><th scope="col">Mise en place le</th><th scope="col">TEG</th></tr></thead>
        <tbody>
          {e.tegIndividuels.length === 0 && <tr><td colSpan={7}>Aucun crédit mis en place ce mois-là.</td></tr>}
          {e.tegIndividuels.map((x, i) => <tr key={i}><td>{x.produit}</td><td>{x.categorie}</td><td>{x.devise}</td><td className="chiffres">{montant(x.montant, x.devise as Devise)}</td>
            <td className="chiffres">{`${x.duree} mois`}</td><td className="chiffres">{fr(x.date)}</td><td className="chiffres">{teg(x.teg)}</td></tr>)}
        </tbody>
      </table>
      <PiedDocument e={e.entete}><span>Instruction BCC n° 38, art. 16</span></PiedDocument>
    </article>
  );
}
