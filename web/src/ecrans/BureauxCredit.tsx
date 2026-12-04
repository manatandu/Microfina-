// Onglet « Bureaux d'information sur le crédit » de Conformité > Centrales de la BCC (SC02). Écran imposé par les textes, absent de Microfina++.
// Instr. BCC 65 : art. 3 et 5 (données signalétiques, crédits par mise à disposition des fonds et par signature, échéances, incidents), art. 8 (au moins une
// fois par mois, dans les quinze jours après la fin du mois), art. 10 (données corrigées transmises à nouveau). Registre T387. Même forme que la Centrale des risques.
// Art. 16 : consentement préalable et libre ; seul le concours consenti s'exporte (q32) ; un concours en cours reçoit ici un nouveau consentement (q33).
import { useState } from "react";
import { api } from "../donnees/acces";
import { useDonnees, message } from "../lib/useDonnees";
import { fr, aujourdhui } from "../lib/dates";
import { exporterExcel } from "../lib/excel";
import { montant, type Devise } from "@design/montant.js";
import { Champ, ChampDate, Chargement, Dialogue, Formulaire, type Boite, Paginee } from "../composants";

const MOIS = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"];
const precedent = (jour: string): [number, number] => { const a = Number(jour.slice(0, 4)), m = Number(jour.slice(5, 7)); return m === 1 ? [a - 1, 12] : [a, m - 1]; };

export default function BureauxCredit() {
  const { donnees: j } = useDonnees(() => api.journees.courante());
  const jour = j?.date ?? aujourdhui();
  const [choix, setChoix] = useState<[number, number] | null>(null);
  const [annee, mois] = choix ?? precedent(jour);
  const cle = `${annee}-${String(mois).padStart(2, "0")}`;
  const [relu, setRelu] = useState(0);
  const { donnees, erreur } = useDonnees(() => (j === undefined ? Promise.resolve(null) : api.bureauxCredit.extraction(cle)), [cle, relu, j === undefined]);
  const [t, setT] = useState({ bureau: "", transmisLe: "", reference: "" });
  const [c, setC] = useState({ concours: "", le: "", ref: "" });
  const [boite, setBoite] = useState<Boite | null>(null);
  if (j === undefined) return <Chargement />;
  if (erreur) return <p role="alert" className="erreur-champ">{erreur}</p>;
  if (!donnees) return <Chargement />;
  const lignes = donnees.lignes;
  const m = (v: number | null, d: string) => (v === null ? "" : montant(v, d as Devise));
  const annees = Array.from({ length: 6 }, (_, i) => Number(jour.slice(0, 4)) - i);
  function enregistrer() {
    setBoite({ type: "confirmation", message: "Voulez-vous vraiment noter cette transmission ?", oui: async () => {
      try { await api.bureauxCredit.transmettre({ mois: cle, bureau: t.bureau, transmisLe: t.transmisLe || jour, reference: t.reference });
        setT({ bureau: "", transmisLe: "", reference: "" }); setRelu((v) => v + 1); setBoite({ type: "succes", message: "Enregistré avec succès !" }); }
      catch (x) { setBoite({ type: "erreur", message: message(x) }); }
    } });
  }
  function consentir() {
    const [nature, reference] = c.concours.split("|");
    setBoite({ type: "confirmation", message: "Voulez-vous vraiment enregistrer ?", oui: async () => {
      try { await api.bureauxCredit.consentir({ mois: cle, nature: nature ?? "", reference: reference ?? "", consentementLe: c.le, consentementRef: c.ref });
        setC({ concours: "", le: "", ref: "" }); setRelu((v) => v + 1); setBoite({ type: "succes", message: "Enregistré avec succès !" }); }
      catch (x) { setBoite({ type: "erreur", message: message(x) }); }
    } });
  }
  const sans = lignes.filter((x) => x.consentement !== "Oui");
  const COL = ["N° client", "Client", "Personne", "Nom", "Post-nom", "Prénom", "Date de naissance", "Lieu de naissance", "Type de pièce", "Numéro de pièce",
    "N° d'identification national", "Dénomination", "RCCM", "N° d'identification nationale", "Numéro d'impôt", "Nature", "Référence", "Mis en place le", "Montant", "Part",
    "Fin", "Encours", "Impayés du mois", "Jours de retard", "Douteux le", "Prorogé le", "Contentieux le", "Passé en perte le", "Consentement BIC", "À compléter"];
  const exporter = () => exporterExcel(`bureaux-information-credit-${cle}`, COL, lignes.filter((x) => x.consentement === "Oui").map((x) => [x.membre, x.client, x.personne, x.nom, x.postnom, x.prenom, fr(x.naissance),
    x.lieuNaissance, x.pieceType, x.pieceNumero, x.identificationNational, x.denomination, x.rccm, x.idNat, x.numeroImpot, x.nature, x.reference, fr(x.misEnPlaceLe),
    m(x.montant, x.devise), m(x.part, x.devise), fr(x.finLe), m(x.encours, x.devise), m(x.impayesMois, x.devise), x.joursRetard, fr(x.douteuxLe), fr(x.prorogeLe),
    fr(x.contentieuxLe), fr(x.perteLe), x.consentement, x.aCompleter]));
  return (
    <>
      <section className="bloc pile" aria-label="Bureaux d'information sur le crédit">
        <div className="ligne-champ">
          <Champ libelle="Mois :">{(p) => <select {...p} className="saisie" value={mois} onChange={(e) => setChoix([annee, Number(e.target.value)])}>{MOIS.map((l, i) => <option key={l} value={i + 1}>{l}</option>)}</select>}</Champ>
          <Champ libelle="Année :">{(p) => <select {...p} className="saisie" value={annee} onChange={(e) => setChoix([Number(e.target.value), mois])}>{annees.map((a) => <option key={a} value={a}>{a}</option>)}</select>}</Champ>
          <p>Échéance : <span className="chiffres">{fr(donnees.echeance)}</span>{donnees.enRetard ? <strong> · en retard</strong> : ""}</p>
        </div>
        <Paginee lignes={lignes} colonnes={(x) => [x.membre, x.client, x.nature, x.reference, null, null, null, null, null, x.consentement, x.aCompleter]}>{(visibles) => (<div className="defile-x"><table className="grille">
          <thead><tr>{["N° client", "Client", "Nature", "Référence", "Montant", "Part", "Encours", "Impayés du mois", "Jours de retard", "Consentement BIC", "À compléter"].map((c) =>
            <th key={c} scope="col" className={["Montant", "Part", "Encours", "Impayés du mois", "Jours de retard"].includes(c) ? "num" : undefined}>{c}</th>)}</tr></thead>
          <tbody>
            {visibles.length === 0 && <tr><td colSpan={11}>Aucune ligne.</td></tr>}
            {visibles.map((x, i) => (
              <tr key={`${x.nature}:${x.reference}:${i}`}>
                <td className="code">{x.membre}</td><td>{x.personne === "Personne morale" ? x.denomination || x.client : [x.nom, x.postnom, x.prenom].filter(Boolean).join(" ") || x.client}</td>
                <td>{x.nature}</td><td className="code">{x.reference}</td><td className="num chiffres">{m(x.montant, x.devise)}</td><td className="num chiffres">{m(x.part, x.devise)}</td>
                <td className="num chiffres">{m(x.encours, x.devise)}</td><td className="num chiffres">{m(x.impayesMois, x.devise)}</td><td className="num chiffres">{x.joursRetard}</td>
                <td>{x.consentement}</td><td>{x.aCompleter}</td>
              </tr>))}
          </tbody>
        </table></div>)}</Paginee>
        <div className="actions-onglets">
          <button className="bouton secondaire" type="button" disabled={!lignes.some((x) => x.consentement === "Oui")} onClick={exporter}>Exporter</button>
        </div>
        {sans.length > 0 && <Formulaire className="pile" envoyer={consentir}>
          <fieldset className="pile cadre-champs">
            <legend>Nouveau consentement</legend>
            <div className="grille-deux">
              <Champ libelle="Concours *">{(p) => <select {...p} className="saisie" value={c.concours} onChange={(e) => setC({ ...c, concours: e.target.value })}><option value=""></option>
                {sans.map((x) => <option key={`${x.nature}|${x.reference}`} value={`${x.nature}|${x.reference}`}>{`${x.reference} · ${x.client} · ${x.nature}`}</option>)}</select>}</Champ>
              <ChampDate libelle="Signé le *" valeur={c.le} onChange={(v) => setC({ ...c, le: v })} />
              <Champ libelle="Référence de la pièce signée *">{(p) => <input {...p} className="saisie" autoComplete="off" value={c.ref} onChange={(e) => setC({ ...c, ref: e.target.value })} />}</Champ>
            </div>
          </fieldset>
          <div className="actions-onglets"><button className="bouton" type="submit">Enregistrer</button></div>
        </Formulaire>}
        <div className="defile-x"><table className="grille">
          <caption>Transmissions du mois</caption>
          <thead><tr><th scope="col">Bureau</th><th scope="col">Transmis le</th><th scope="col">Référence</th><th scope="col">Saisi par</th></tr></thead>
          <tbody>
            {donnees.transmissions.length === 0 && <tr><td colSpan={4}>Aucune ligne.</td></tr>}
            {donnees.transmissions.map((x) => <tr key={x.id}><td>{x.bureau}</td><td className="chiffres">{fr(x.transmisLe)}{x.enRetard ? <strong> · en retard</strong> : ""}</td>
              <td className="code">{x.reference}</td><td>{x.saisiPar}</td></tr>)}
          </tbody>
        </table></div>
        <Formulaire className="pile" envoyer={enregistrer}>
          <fieldset className="pile cadre-champs">
            <legend>Transmission</legend>
            <div className="grille-deux">
              <Champ libelle="Bureau *">{(p) => <input {...p} className="saisie" value={t.bureau} onChange={(e) => setT({ ...t, bureau: e.target.value })} />}</Champ>
              <ChampDate libelle="Transmis le *" valeur={t.transmisLe || jour} onChange={(v) => setT({ ...t, transmisLe: v })} />
              <Champ libelle="Référence *">{(p) => <input {...p} className="saisie code" value={t.reference} onChange={(e) => setT({ ...t, reference: e.target.value })} />}</Champ>
            </div>
          </fieldset>
          <div className="actions-onglets"><button className="bouton" type="submit">Enregistrer</button></div>
        </Formulaire>
      </section>
      <Dialogue boite={boite} fermer={() => setBoite(null)} />
    </>
  );
}
