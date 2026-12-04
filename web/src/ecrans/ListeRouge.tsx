// S97 : Crédit > Liste rouge (manuel Microfina++, p. 119 et 120, captures « Gestion de la liste rouge ») : Infos client (N° Client, Intitulé, Motif),
// Ajouter, Retirer, chacun après confirmation ; grille des inscrits. Registre S97-1 à S97-4, CR-9 ; Instr. BCC 13, art. 7.
import { useState } from "react";
import { api } from "../donnees/acces";
import type { Tiers } from "../donnees/types";
import { useDonnees, message } from "../lib/useDonnees";
import { fr } from "../lib/dates";
import { Champ, ChampDate, Chargement, Dialogue, Fiche, Lecture, LigneFiltres, Paginee, Textes, type Boite, Formulaire } from "../composants";
import { RechercheClient } from "./Visa";

export default function ListeRouge() {
  const [t, setT] = useState<{ id: number; numero: string; nom: string } | null>(null);
  const [motif, setMotif] = useState("");
  const [reference, setReference] = useState("");
  const [bcc, setBcc] = useState(false);
  const [visees, setVisees] = useState("");
  const [demandee, setDemandee] = useState<"autre" | "institution" | "office">("autre");
  const [requerant, setRequerant] = useState("");
  const [leveeRef, setLeveeRef] = useState("");
  const [leveeLe, setLeveeLe] = useState("");
  const [planLe, setPlanLe] = useState("");
  const [recherche, setRecherche] = useState(false);
  const [relu, setRelu] = useState(0);
  const [boite, setBoite] = useState<Boite | null>(null);
  const { donnees: l } = useDonnees(() => api.listeRouge.lister(), [relu]);
  if (!l) return <Chargement />;
  const inscrit = l.find((x) => x.tiersId === t?.id);
  const choisir = (x: Tiers) => setT({ id: x.id, numero: x.numero, nom: x.intitule || [x.nom, x.postnom, x.prenom].filter(Boolean).join(" ") });
  function agir(sens: "ajouter" | "retirer" | "plan") {
    setBoite({ type: "confirmation", message: sens === "ajouter" ? "Voulez-vous ajouter ce client à la liste rouge ?" : sens === "plan" ? "Voulez-vous noter ce plan de remboursement ?"
      : "Voulez-vous retirer ce client de la liste rouge ?", oui: async () => {
      try {
        if (sens === "ajouter") await api.listeRouge.ajouter({ tiersId: t?.id ?? null, motif, referenceBcc: reference, bccOffice: demandee === "office", requerantInstitution: demandee === "institution", requerant,
          personnesVisees: visees.split("\n").map((x) => x.split(";")).map(([nom, piece]) => ({ nom: (nom ?? "").trim(), piece: (piece ?? "").trim() })) });
        else if (sens === "plan") await api.listeRouge.noterPlan({ tiersId: t?.id ?? null, planConcluLe: planLe });
        else await api.listeRouge.retirer({ tiersId: t?.id ?? null, motif, leveeReference: leveeRef, leveeLe });
        setMotif(""); setReference(""); setVisees(""); setDemandee("autre"); setRequerant(""); setLeveeRef(""); setLeveeLe(""); setPlanLe(""); setRelu((x) => x + 1); setBoite({ type: "succes", message: "Opération effectuée avec succès !" });
      } catch (x) { setBoite({ type: "erreur", message: message(x) }); }
    } });
  }
  return (
    <>
      <h2>Gestion de la liste rouge</h2>
      <Formulaire className="bloc pile" label="Gestion de la liste rouge" envoyer={() => agir("ajouter")}>
        <fieldset className="cadre-champs formulaire"><legend>Infos client</legend>
          <div className="ligne-champ"><Champ libelle="N° Client:">{(p) => <input {...p} className="saisie code" readOnly value={t?.numero ?? ""} />}</Champ>
            <button className="bouton secondaire" type="button" aria-label="Rechercher un client" onClick={() => setRecherche(true)}>Rechercher</button></div>
          <Champ libelle="Intitulé:">{(p) => <Lecture {...p} value={t?.nom ?? ""} />}</Champ>
          <Champ libelle="Motif: *">{(p) => <textarea {...p} className="saisie" rows={3} value={motif} onChange={(e) => setMotif(e.target.value)} />}</Champ>
          {/* Plan d'allègement, point 6.14 : les champs de la mise à l'index ne s'affichent que si l'origine est la BCC (Instr. BCC 13, art. 7) */}
          <fieldset className="cadre-champs"><legend>Origine</legend><div className="ligne-champ">
            <label className="case"><input type="radio" name="origine-lr" checked={!bcc} onChange={() => { setBcc(false); setReference(""); setVisees(""); setDemandee("autre"); setRequerant(""); }} /><span>Institution</span></label>
            <label className="case"><input type="radio" name="origine-lr" checked={bcc} onChange={() => setBcc(true)} /><span>BCC (mise à l'index)</span></label></div></fieldset>
          {bcc && <Champ libelle="Réf. décision BCC (mise à l'index)">{(p) => <input {...p} className="saisie code" autoComplete="off" value={reference} onChange={(e) => setReference(e.target.value)} />}</Champ>}
          {bcc && <fieldset className="cadre-champs"><legend>Requérant</legend><div className="ligne-champ">
            {([["autre", "Autre établissement"], ["institution", "Requise par notre institution"], ["office", "D'office par la BCC"]] as const).map(([v, l]) =>
              <label key={v} className="case"><input type="radio" name="requerant-lr" checked={demandee === v} onChange={() => { setDemandee(v); setRequerant(""); }} /><span>{l}</span></label>)}</div></fieldset>}
          {bcc && demandee === "autre" && <Champ libelle="Organisme requérant *">{(p) => <input {...p} className="saisie" autoComplete="off" value={requerant} onChange={(e) => setRequerant(e.target.value)} />}</Champ>}
          {bcc && <Champ libelle="Dirigeants et associés visés" aide="Pour une société mise à l'index : un par ligne, nom ; n° de pièce">{(p) => <textarea {...p} className="saisie" rows={2} value={visees} onChange={(e) => setVisees(e.target.value)} />}</Champ>}
          {/* Instr. BCC 13, art. 11 : levée par décision de la BCC (al. 1 ; T284) ; plan de remboursement, exécution gelée trois mois (al. 3 ; T285) */}
          {inscrit?.referenceBcc && <Champ libelle="Réf. décision de levée BCC *">{(p) => <input {...p} className="saisie code" autoComplete="off" value={leveeRef} onChange={(e) => setLeveeRef(e.target.value)} />}</Champ>}
          {inscrit?.referenceBcc && <ChampDate libelle="Levée le *" valeur={leveeLe} onChange={setLeveeLe} />}
          {inscrit?.referenceBcc && <ChampDate libelle="Plan ou arrangement conclu le" valeur={planLe} onChange={setPlanLe} />}
        </fieldset>
        <div className="actions-onglets">
          <button className="bouton" type="submit">Ajouter</button>
          <button className="bouton secondaire" type="button" onClick={() => agir("retirer")}>Retirer</button>
          {inscrit?.referenceBcc && <button className="bouton secondaire" type="button" onClick={() => agir("plan")}>Noter le plan</button>}
        </div>
        <Paginee lignes={l} colonnes={(x) => [x.membre, x.client, fr(x.date), null]}>{(v) => (<div className="defile-x"><table className="grille">
          <thead><tr><th scope="col">N° client</th><th scope="col">Intitulé</th><th scope="col">Date</th><th scope="col">Motif</th></tr>
            <LigneFiltres titres={["N° client", "Intitulé", "Date", null]} /></thead>
          <tbody>{v.length === 0 && <tr><td colSpan={4}>Aucune ligne.</td></tr>}
            {v.map((x) => <tr key={x.id} className="ligne-choix" tabIndex={0} aria-selected={x.tiersId === t?.id} onClick={() => setT({ id: x.tiersId, numero: x.membre, nom: x.client })}>
              <td className="code">{x.membre}</td><td>{x.client}</td><td className="chiffres">{fr(x.date)}</td>
              <td>{x.motif}{x.referenceBcc ? ` (décision BCC ${x.referenceBcc})` : ""}{x.personnesVisees.length ? ` ; visés : ${x.personnesVisees.map((y) => y.nom).join(", ")}` : ""}{x.requerant ? ` ; requérant : ${x.requerant}` : ""}{x.gelJusquau ? ` ; gel jusqu'au ${fr(x.gelJusquau)}` : ""}</td></tr>)}</tbody>
        </table></div>)}</Paginee>
        <Textes sources={["Manuel Microfina++, p. 119 et 120 : 8-Liste rouge, N° Client, motif, Ajouter ou Retirer pour confirmer l'opération ; deux captures (confirmations)",
          "Registre CR-9 : un client inscrit ne peut ni déposer une demande, ni être approuvé, ni recevoir une mise en place ; une mise à l'index de la BCC s'inscrit avec la référence de la décision",
          "Instr. BCC 13, art. 7 : la mise à l'index suspend ou interdit les services et facilités ; celle d'une personne morale touche ses dirigeants et associés, reconnus par leur pièce d'identité (dirigeants de la fiche de l'entreprise, personnes visées notées ici ; registre S97-4)"]} />
      </Formulaire>
      <Fiche titre="Recherche d'un client" ouverte={recherche} fermer={() => setRecherche(false)}>
        <RechercheClient source={async (x) => (x ? await api.tiers.rechercher(x) : [])} choisir={(x) => { choisir(x); setRecherche(false); }} fermer={() => setRecherche(false)} />
      </Fiche>
      <Dialogue boite={boite} fermer={() => setBoite(null)} />
    </>
  );
}
