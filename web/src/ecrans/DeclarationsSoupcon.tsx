// Onglet « Déclarations de soupçon » de Client > Conformité > Examen renforcé. Écran imposé par les textes, absent de Microfina++.
// Loi 22/068, art. 92 (déclarer sans délai tout soupçon, tentatives comprises), art. 93 (confidentiel), art. 94 (quatre rubriques, confirmation
// écrite d'une déclaration faite par téléphone, accusé de réception de la CENAREF). Confrontation du 21/11/2026, E6.
import { useState } from "react";
import { api } from "../donnees/acces";
import { useDonnees, message } from "../lib/useDonnees";
import { fr } from "../lib/dates";
import { Champ, ChampDate, Chargement, Dialogue, Fiche, type Boite, Formulaire } from "../composants";

type Ligne = Awaited<ReturnType<typeof api.conformite.soupcons>>[number];
const NATURES = [["", ""], ["operation", "Opération exécutée"], ["a_executer", "Opération à exécuter"], ["tentative", "Tentative"]] as const;
const MOYENS = [["", ""], ["ecrit", "Écrit"], ["numerique", "Numérique"], ["electronique", "Électronique"], ["telephone", "Téléphone"]] as const;
const VIDE = { membre: "", nature: "", description: "", personnes: "", raisons: "", delai: "", transmiseLe: "", moyen: "" };

export default function DeclarationsSoupcon({ jour }: { jour: string }) {
  const [relu, setRelu] = useState(0);
  const { donnees, erreur } = useDonnees(() => api.conformite.soupcons(), [relu]);
  const [nouveau, setNouveau] = useState<typeof VIDE | null>(null);
  const [choisi, setChoisi] = useState<Ligne | null>(null);
  const [suivi, setSuivi] = useState({ confirmeeLe: "", accuseLe: "", accuseReference: "" });
  const [boite, setBoite] = useState<Boite | null>(null);
  if (erreur) return <p role="alert" className="erreur-champ">{erreur}</p>;
  if (!donnees) return <Chargement />;
  const ouvrir = (x: Ligne) => { setChoisi(x); setSuivi({ confirmeeLe: "", accuseLe: jour, accuseReference: "" }); };
  const agir = (msg: string, appel: () => Promise<Ligne>) => setBoite({ type: "confirmation", message: msg, oui: async () => {
    try { const x = await appel(); setNouveau(null); ouvrir(x); setRelu((v) => v + 1); setBoite({ type: "succes", message: "Enregistré avec succès !" }); }
    catch (x) { setBoite({ type: "erreur", message: message(x) }); }
  } });
  const zone = (k: "description" | "personnes" | "raisons" | "delai", libelle: string) => nouveau && (
    <Champ libelle={libelle}>{(p) => <textarea {...p} className="saisie" rows={2} value={nouveau[k]} onChange={(e) => setNouveau({ ...nouveau, [k]: e.target.value })} />}</Champ>);
  const etat = (x: Ligne) => (x.accuseReference ? `Accusé ${x.accuseReference}` : x.moyen === "telephone" && !x.confirmeeLe ? "Confirmation écrite à faire" : "Accusé de réception attendu");
  return (
    <section className="bloc pile" aria-label="Déclarations de soupçon">
      <div className="grille-cadre"><table className="grille">
        <caption>Registre des déclarations de soupçon</caption>
        <thead><tr><th scope="col">N°</th><th scope="col">Date</th><th scope="col">Origine</th><th scope="col">N° client</th><th scope="col">Client</th><th scope="col">Nature</th>
          <th scope="col">Moyen</th><th scope="col">Suite</th></tr></thead>
        <tbody>
          {donnees.length === 0 && <tr><td colSpan={8}>Aucune ligne.</td></tr>}
          {donnees.map((x) => (
            <tr key={x.cle} className="ligne-choix" tabIndex={0} aria-selected={choisi?.cle === x.cle} onClick={() => ouvrir(x)} onKeyDown={(e) => { if (e.key === "Enter") ouvrir(x); }}>
              <td className="chiffres">{x.numero ?? ""}</td><td className="chiffres">{fr(x.date)}</td><td>{x.origine}</td><td className="chiffres">{x.membre}</td><td>{x.client}</td>
              <td>{x.natureLibelle}</td><td>{x.moyenLibelle}</td><td>{etat(x)}</td>
            </tr>))}
        </tbody>
      </table></div>
      <div className="actions-onglets"><button className="bouton" type="button" onClick={() => setNouveau({ ...VIDE, transmiseLe: jour })}>Nouvelle déclaration</button></div>
      <Fiche titre="Nouvelle déclaration de soupçon" ouverte={!!nouveau} fermer={() => setNouveau(null)}>
        {nouveau && <Formulaire className="pile" envoyer={() => agir("Voulez-vous vraiment enregistrer cette déclaration ?", () => api.conformite.declarerSoupcon(nouveau))}>
          <fieldset className="pile cadre-champs">
            <legend>Opération</legend>
            <Champ libelle="N° client :">{(p) => <input {...p} className="saisie code" value={nouveau.membre} onChange={(e) => setNouveau({ ...nouveau, membre: e.target.value })} />}</Champ>
            <Champ libelle="Nature : *">{(p) => <select {...p} className="saisie" value={nouveau.nature} onChange={(e) => setNouveau({ ...nouveau, nature: e.target.value })}>{NATURES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>}</Champ>
            {zone("description", "Description de l'opération : *")}
            {zone("personnes", "Personnes qui y participent : *")}
            {zone("raisons", "Raisons : *")}
            {zone("delai", nouveau.nature === "a_executer" ? "Délai d'exécution : *" : "Délai d'exécution :")}
          </fieldset>
          <fieldset className="pile cadre-champs">
            <legend>Transmission à la CENAREF</legend>
            <ChampDate libelle="Date de transmission : *" valeur={nouveau.transmiseLe} onChange={(v) => setNouveau({ ...nouveau, transmiseLe: v })} />
            <Champ libelle="Moyen : *">{(p) => <select {...p} className="saisie" value={nouveau.moyen} onChange={(e) => setNouveau({ ...nouveau, moyen: e.target.value })}>{MOYENS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>}</Champ>
          </fieldset>
          <div className="actions-onglets">
            <button className="bouton" type="submit">Enregistrer</button>
            <button className="bouton secondaire" type="button" onClick={() => setNouveau(null)}>Fermer</button>
          </div>
        </Formulaire>}
      </Fiche>
      <Fiche titre={choisi ? `Déclaration de soupçon${choisi.numero ? ` n° ${choisi.numero}` : ""}` : ""} ouverte={!!choisi} fermer={() => setChoisi(null)}>
        {choisi && <div className="pile">
          <dl className="info-ligne-liste">
            <div className="info-ligne"><dt>Origine</dt><dd>{choisi.origine}</dd></div>
            <div className="info-ligne"><dt>Date</dt><dd className="chiffres">{fr(choisi.date)}</dd></div>
            <div className="info-ligne"><dt>Client</dt><dd>{choisi.client ? `${choisi.client} (${choisi.membre})` : ""}</dd></div>
            <div className="info-ligne"><dt>Nature</dt><dd>{choisi.natureLibelle}</dd></div>
            {choisi.id !== null && <>
              <div className="info-ligne"><dt>Description de l'opération</dt><dd>{choisi.description}</dd></div>
              <div className="info-ligne"><dt>Personnes qui y participent</dt><dd>{choisi.personnes}</dd></div>
              <div className="info-ligne"><dt>Raisons</dt><dd>{choisi.raisons}</dd></div>
              <div className="info-ligne"><dt>Délai d'exécution</dt><dd>{choisi.delai}</dd></div>
              <div className="info-ligne"><dt>Moyen</dt><dd>{choisi.moyenLibelle}{choisi.confirmeeLe ? `, confirmée par écrit le ${fr(choisi.confirmeeLe)}` : ""}</dd></div>
            </>}
            <div className="info-ligne"><dt>Accusé de réception</dt><dd>{choisi.accuseReference}{choisi.accuseLe ? ` du ${fr(choisi.accuseLe)}` : ""}</dd></div>
            <div className="info-ligne"><dt>Saisie par</dt><dd>{choisi.saisiPar}</dd></div>
          </dl>
          {choisi.id !== null && choisi.moyen === "telephone" && !choisi.confirmeeLe && <fieldset className="pile cadre-champs">
            <legend>Confirmation écrite</legend>
            <ChampDate libelle="Date de la confirmation écrite : *" valeur={suivi.confirmeeLe} onChange={(v) => setSuivi({ ...suivi, confirmeeLe: v })} />
            <div className="actions-onglets"><button className="bouton secondaire" type="button"
              onClick={() => agir("Voulez-vous vraiment noter la confirmation écrite ?", () => api.conformite.suivreSoupcon(choisi.id!, { confirmeeLe: suivi.confirmeeLe }))}>Noter la confirmation</button></div>
          </fieldset>}
          {choisi.id !== null && !choisi.accuseLe && <fieldset className="pile cadre-champs">
            <legend>Accusé de réception de la CENAREF</legend>
            <ChampDate libelle="Date de l'accusé : *" valeur={suivi.accuseLe} onChange={(v) => setSuivi({ ...suivi, accuseLe: v })} />
            <Champ libelle="Référence : *">{(p) => <input {...p} className="saisie" value={suivi.accuseReference} onChange={(e) => setSuivi({ ...suivi, accuseReference: e.target.value })} />}</Champ>
            <div className="actions-onglets"><button className="bouton" type="button"
              onClick={() => agir("Voulez-vous vraiment noter l'accusé de réception ?", () => api.conformite.suivreSoupcon(choisi.id!, { accuseLe: suivi.accuseLe, accuseReference: suivi.accuseReference }))}>Noter l'accusé</button></div>
          </fieldset>}
          <div className="actions-onglets"><button className="bouton secondaire" type="button" onClick={() => setChoisi(null)}>Fermer</button></div>
        </div>}
      </Fiche>
      <Attentes />
      <Dialogue boite={boite} fermer={() => setBoite(null)} />
    </section>
  );
}

/** P9 (confrontation du 21/11/2026) : l'assujetti déclare avant de réaliser l'opération soupçonnée (Instr. BCC 15, art. 36, 4e tiret ; loi 22/068, art. 92 : déclaration immédiate ; art. 96 : opposition).
 * Les sorties de fonds du client attendent ; la déclaration enregistrée ci-dessus les libère, ou la levée d'un soupçon écarté. */
function Attentes() {
  const [relu, setRelu] = useState(0);
  const { donnees } = useDonnees(() => api.conformite.attentes(), [relu]);
  const [f, setF] = useState({ membre: "", motif: "" });
  const [levee, setLevee] = useState<{ id: number; motif: string } | null>(null);
  const [boite, setBoite] = useState<Boite | null>(null);
  if (!donnees) return <Chargement />;
  const agir = (msg: string, appel: () => Promise<unknown>, apres: () => void) => setBoite({ type: "confirmation", message: msg, oui: async () => {
    try { await appel(); apres(); setRelu((v) => v + 1); setBoite({ type: "succes", message: "Enregistré avec succès !" }); } catch (x) { setBoite({ type: "erreur", message: message(x) }); }
  } });
  return (
    <>
      <h2>Opérations en attente de la déclaration</h2>
      <div className="formulaire">
        <Champ libelle="N° client : *">{(p) => <input {...p} className="saisie code" value={f.membre} onChange={(e) => setF({ ...f, membre: e.target.value })} />}</Champ>
        <Champ libelle="Motif du soupçon : *">{(p) => <input {...p} className="saisie" value={f.motif} onChange={(e) => setF({ ...f, motif: e.target.value })} />}</Champ>
        <div className="champ"><span className="libelle-vide" aria-hidden="true">&nbsp;</span><button className="bouton" type="button"
          onClick={() => agir("Voulez-vous vraiment mettre en attente les sorties de fonds de ce client ?", () => api.conformite.mettreEnAttente(f), () => setF({ membre: "", motif: "" }))}>Mettre en attente</button></div>
      </div>
      <table className="grille" aria-label="Opérations en attente">
        <thead><tr><th scope="col">N° client</th><th scope="col">Client</th><th scope="col">Motif</th><th scope="col">Depuis le</th><th scope="col">Levée</th><th scope="col"><span className="sr-only">Action</span></th></tr></thead>
        <tbody>
          {donnees.length === 0 && <tr><td colSpan={6}>Aucune</td></tr>}
          {donnees.map((x) => <tr key={x.id}><td className="chiffres">{x.membre}</td><td>{x.client}</td><td>{x.motif}</td><td className="chiffres">{fr(x.miseLe)}</td>
            <td>{x.leveeLe ? `${fr(x.leveeLe)} : ${x.leveeMotif}` : "En attente"}</td>
            <td>{!x.leveeLe && <button className="bouton secondaire" type="button" onClick={() => setLevee({ id: x.id, motif: "" })}>Lever</button>}</td></tr>)}
        </tbody>
      </table>
      {levee && <fieldset className="pile cadre-champs">
        <legend>Lever la mise en attente (soupçon écarté)</legend>
        <Champ libelle="Motif de la levée : *">{(p) => <input {...p} className="saisie" value={levee.motif} onChange={(e) => setLevee({ ...levee, motif: e.target.value })} />}</Champ>
        <div className="actions-onglets">
          <button className="bouton" type="button" onClick={() => agir("Voulez-vous vraiment lever la mise en attente ?", () => api.conformite.leverAttente(levee.id, { motif: levee.motif }), () => setLevee(null))}>Lever</button>
          <button className="bouton secondaire" type="button" onClick={() => setLevee(null)}>Annuler</button>
        </div>
      </fieldset>}
      <Dialogue boite={boite} fermer={() => setBoite(null)} />
    </>
  );
}
