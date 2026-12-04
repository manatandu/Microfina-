// SC06 : Client > Conformité > Incidents et dépassements (confrontation du 21/11/2026, B17). Écran imposé par les textes, absent de Microfina++.
// Instr. BCC 008, art. 43 (incidents conservés dans une base de données) et art. 49 (alerte sur les dépassements de limites, traitement tracé) ; Instr. BCC 007, art. 39.
// Incident de paiement : loi 18/019, art. 79, 1° et 2° ; Instr. BCC 52, art. 11 (donneur d'ordre informé dans les deux jours ouvrables), 18 (motifs) et 20.
import { useState } from "react";
import { api } from "../donnees/acces";
import type { Tiers } from "../donnees/types";
import { useDonnees, message } from "../lib/useDonnees";
import { fr } from "../lib/dates";
import { lireMontant, montant, type Devise } from "@design/montant.js";
import { Champ, ChampDate, Chargement, Dialogue, Fiche, Textes, type Boite, Formulaire } from "../composants";
import { RechercheClient } from "./Visa";

export default function Incidents() {
  const [relu, setRelu] = useState(0);
  const { donnees } = useDonnees(() => api.incidents.lister(), [relu]);
  const VIDE = { type: "", description: "", montant: "", compte: "", instrument: "", instrumentReference: "", motif: "", constateLe: "" };
  const [f, setF] = useState(VIDE);
  const [client, setClient] = useState<Tiers | null>(null);
  const [recherche, setRecherche] = useState(false);
  const { donnees: comptes } = useDonnees(() => (client ? api.tiers.comptes(client.id) : Promise.resolve([])), [client?.id]);
  const [choisi, setChoisi] = useState<number | null>(null);
  const [t, setT] = useState({ traitement: "", regularise: false, donneurInformeLe: "", donneurInformeMoyen: "" });
  const [boite, setBoite] = useState<Boite | null>(null);
  if (!donnees) return <Chargement />;
  const paiement = f.type === "incident_paiement";
  const devise = paiement ? ((comptes ?? []).find((y) => String(y.id) === f.compte)?.devise ?? "CDF") : "CDF";   // incident de paiement : la devise du compte (Instr. BCC 52, art. 14)
  const x = donnees.incidents.find((y) => y.id === choisi && !y.regulariseLe) ?? null;
  const agir = (question: string, faire: () => Promise<unknown>, apres: () => void) => setBoite({ type: "confirmation", message: question, oui: async () => {
    try { await faire(); apres(); setRelu((v) => v + 1); setBoite({ type: "succes", message: "Enregistré avec succès !" }); }
    catch (e) { setBoite({ type: "erreur", message: message(e) }); }
  } });
  return (
    <>
      
      <section className="bloc pile" aria-label="Incidents et dépassements">
        <Formulaire envoyer={() => agir("Voulez-vous vraiment enregistrer ?",
            () => api.incidents.declarer({ type: f.type, description: f.description, montant: f.montant.trim() ? lireMontant(f.montant) : null,
              ...(paiement ? { compteId: f.compte ? Number(f.compte) : undefined, instrument: f.instrument, instrumentReference: f.instrumentReference, motif: f.motif, constateLe: f.constateLe } : {}) }),
            () => { setF(VIDE); setClient(null); })}><fieldset className="pile cadre-champs champs-a-gauche"><legend>Déclarer un incident</legend>
          <Champ libelle="Type : *">{(p) => <select {...p} className="saisie" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}><option value=""></option>
            {donnees.types.map((y) => <option key={y.code} value={y.code}>{y.libelle}</option>)}</select>}</Champ>
          {paiement && <>
            <div className="ligne-champ">
              <Champ libelle="N° Client : *">{(p) => <input {...p} className="saisie code" readOnly value={client?.numero ?? ""} />}</Champ>
              <button className="bouton secondaire" type="button" aria-label="Rechercher un client" onClick={() => setRecherche(true)}>Rechercher</button>
            </div>
            <Champ libelle="Compte : *">{(p) => <select {...p} className="saisie" value={f.compte} onChange={(e) => setF({ ...f, compte: e.target.value })}><option value=""></option>
              {(comptes ?? []).map((x) => <option key={x.id} value={x.id}>{x.numero}</option>)}</select>}</Champ>
            <Champ libelle="Instrument : *">{(p) => <select {...p} className="saisie" value={f.instrument} onChange={(e) => setF({ ...f, instrument: e.target.value })}><option value=""></option>
              {donnees.instruments.map((y) => <option key={y.code} value={y.code}>{y.libelle}</option>)}</select>}</Champ>
            <Champ libelle="Référence de l'instrument : *">{(p) => <input {...p} className="saisie code" autoComplete="off" value={f.instrumentReference} onChange={(e) => setF({ ...f, instrumentReference: e.target.value })} />}</Champ>
            <Champ libelle="Motif : *">{(p) => <select {...p} className="saisie" value={f.motif} onChange={(e) => setF({ ...f, motif: e.target.value })}><option value=""></option>
              {donnees.motifs.map((y) => <option key={y.code} value={y.code}>{y.libelle}</option>)}</select>}</Champ>
            <ChampDate libelle="Constaté le : *" valeur={f.constateLe} onChange={(v) => setF({ ...f, constateLe: v })} />
          </>}
          <Champ libelle="Description : *">{(p) => <input {...p} className="saisie" autoComplete="off" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />}</Champ>
          <Champ libelle={`Montant (${devise}) :`}>{(p) => <input {...p} className="saisie montant" inputMode="decimal" value={f.montant} onChange={(e) => setF({ ...f, montant: e.target.value })} />}</Champ>
          <div className="actions-onglets"><button className="bouton" type="submit">Enregistrer</button></div>
        </fieldset></Formulaire>
        <div className="defile-x"><table className="grille" aria-label="Liste des incidents">
          <thead><tr><th scope="col">Date</th><th scope="col">Type</th><th scope="col">Client</th><th scope="col">Compte</th><th scope="col">Motif</th><th scope="col">Description</th>
            <th scope="col" className="num">Montant</th><th scope="col">Origine</th><th scope="col">Échéance</th><th scope="col">Donneur d'ordre informé le</th>
            <th scope="col">Traitement</th><th scope="col">Régularisé le</th></tr></thead>
          <tbody>{donnees.incidents.length === 0 && <tr><td colSpan={12}>Aucune ligne.</td></tr>}
            {donnees.incidents.map((y) => <tr key={y.id} className="ligne-choix" tabIndex={0} aria-selected={y.id === choisi}
              onClick={() => { setChoisi(y.id); setT({ traitement: y.traitement, regularise: false, donneurInformeLe: y.donneurInformeLe, donneurInformeMoyen: y.donneurInformeMoyen }); }}
              onKeyDown={(e) => { if (e.key === "Enter") setChoisi(y.id); }}><td className="chiffres">{fr(y.le)}</td><td>{y.typeLibelle}</td>
              <td>{y.client}</td><td className="chiffres">{y.compte}</td><td>{y.motif}</td><td>{y.description}</td>
              <td className="num chiffres">{y.montant === null ? "" : montant(y.montant, (y.devise || "CDF") as Devise)}</td><td>{y.origine === "automatique" ? "Logiciel" : "Déclaré"}</td>
              <td className="chiffres">{fr(y.echeance)}{y.enRetard ? <strong> · en retard</strong> : ""}</td>
              <td className="chiffres">{y.donneurInformeLe ? `${fr(y.donneurInformeLe)} · ${y.donneurInformeMoyen}` : ""}</td>
              <td>{y.traitement}{y.traitePar ? ` (${y.traitePar})` : ""}</td><td className="chiffres">{y.regulariseLe ? fr(y.regulariseLe) : ""}</td></tr>)}</tbody>
        </table></div>
        {x && <Formulaire envoyer={() => agir("Voulez-vous vraiment enregistrer ce traitement ?",
            () => api.incidents.traiter(x.id, t), () => setChoisi(null))}><fieldset className="pile cadre-champs champs-a-gauche"><legend>Traitement</legend>
          <Champ libelle="Traitement : *">{(p) => <input {...p} className="saisie" autoComplete="off" value={t.traitement} onChange={(e) => setT({ ...t, traitement: e.target.value })} />}</Champ>
          {x.type === "incident_paiement" && <>
            <ChampDate libelle="Donneur d'ordre informé le :" valeur={t.donneurInformeLe} onChange={(v) => setT({ ...t, donneurInformeLe: v })} />
            <Champ libelle="Moyen :">{(p) => <input {...p} className="saisie" autoComplete="off" value={t.donneurInformeMoyen} onChange={(e) => setT({ ...t, donneurInformeMoyen: e.target.value })} />}</Champ>
          </>}
          <label className="case"><input type="checkbox" checked={t.regularise} onChange={(e) => setT({ ...t, regularise: e.target.checked })} /><span>Régularisé</span></label>
          <div className="actions-onglets"><button className="bouton" type="submit">Enregistrer</button></div>
        </fieldset></Formulaire>}
        <Textes sources={["Instr. BCC 008, art. 43 : les incidents de toutes natures (incidents opérationnels, dépassements de limites, déficits de trésorerie) sont conservés dans une base de données prévue à cet effet",
          "Instr. BCC 008, art. 49 : limites surveillées de manière automatisée ; alerte aux responsables sur un dépassement ; traitement formalisé et tracé",
          "Instr. BCC 007, art. 39 : l'organe exécutif informe l'organe délibérant des dépassements de limites et des incidents opérationnels significatifs (registre T102)"]} />
      </section>
      <Fiche titre="Recherche d'un client" ouverte={recherche} fermer={() => setRecherche(false)}>
        <RechercheClient source={async (q) => (q ? await api.tiers.rechercher(q) : [])} choisir={(y) => { setClient(y); setF({ ...f, compte: "" }); setRecherche(false); }} fermer={() => setRecherche(false)} />
      </Fiche>
      <Dialogue boite={boite} fermer={() => setBoite(null)} />
    </>
  );
}
