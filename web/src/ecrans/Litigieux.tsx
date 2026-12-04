// Écart E27 (docs/reglementaire/ECARTS-2026-11-15.md) : Crédit > Prorogation et contentieux. Écran imposé par les textes, absent de Microfina++.
// Instr. BCC 003 : art. 5 (prorogation à la demande du client, une seule fois), art. 8 (contentieux : résolution à l'amiable ou en justice d'une créance
// impayée), art. 12 (prorogé provisionné à compter de l'échéancier initial). Registre CR-16b, E27-1 à E27-5. Gabarit guichet : Infos client, Infos crédit.
// Plan d'allègement, point 6.17 : liste des crédits en retard avec la dernière démarche, démarches de recouvrement notées sur le crédit (Instr. BCC 007, art. 33).
// Instr. BCC 44, art. 3 à 5 et 14 : crédit en souffrance d'un client touché par la crise sécuritaire à l'Est, pénalités annulées, prorogations non limitées (registre T373).
import { useState } from "react";
import { api } from "../donnees/acces";
import type { Tiers } from "../donnees/types";
import { message, useDonnees } from "../lib/useDonnees";
import { fr } from "../lib/dates";
import { montant, type Devise } from "@design/montant.js";
import { Champ, ChampDate, Dialogue, Fiche, Lecture, Textes, type Boite } from "../composants";
import { RechercheClient } from "./Visa";

type Situation = Awaited<ReturnType<typeof api.litigieux.situation>>;
type Credit = Awaited<ReturnType<typeof api.litigieux.creditsDuClient>>[number];
type Retard = Awaited<ReturnType<typeof api.litigieux.retards>>[number];

export default function Litigieux() {
  const [client, setClient] = useState<{ numero: string; nom: string } | null>(null);
  const [credits, setCredits] = useState<Credit[]>([]);
  const [s, setS] = useState<Situation | null>(null);
  const [pr, setPr] = useState({ demandeLe: "", mois: "", motif: "" });
  const [ct, setCt] = useState({ type: "", reference: "", observation: "", issue: "" });
  const [dm, setDm] = useState({ date: "", natureId: "", issue: "" });
  const [relu, setRelu] = useState(0);
  const retards = useDonnees(() => api.litigieux.retards(), [relu]);
  const [recherche, setRecherche] = useState(false);
  const [boite, setBoite] = useState<Boite | null>(null);
  const erreur = (x: unknown) => setBoite({ type: "erreur", message: message(x) });
  async function choisirClient(t: Tiers) {
    setClient({ numero: t.numero, nom: t.intitule || [t.nom, t.postnom, t.prenom].filter(Boolean).join(" ") }); setS(null); setCredits([]);
    try { const l = await api.litigieux.creditsDuClient(t.id); setCredits(l); if (l.length === 1) setS(await api.litigieux.situation(l[0]!.id)); } catch (x) { erreur(x); }
  }
  async function choisirCredit(id: string) { setS(null); if (id) try { setS(await api.litigieux.situation(Number(id))); } catch (x) { erreur(x); } }
  async function choisirRetard(r: Retard) {
    setClient({ numero: r.membre, nom: r.client });
    try { setCredits(await api.litigieux.creditsDuClient(r.tiersId)); setS(await api.litigieux.situation(r.id)); } catch (x) { erreur(x); }
  }
  function agir(question: string, f: () => Promise<Situation>) {
    setBoite({ type: "confirmation", message: question, oui: async () => {
      try {
        setS(await f()); setPr({ demandeLe: "", mois: "", motif: "" }); setCt({ type: "", reference: "", observation: "", issue: "" }); setDm({ date: "", natureId: "", issue: "" });
        setRelu((x) => x + 1); setBoite({ type: "succes", message: "Opération effectuée avec succès !" });
      }
      catch (x) { erreur(x); }
    } });
  }
  const dv = (s?.devise ?? "CDF") as Devise;
  const ouvert = s?.contentieux.find((x) => !x.closLe);
  const contentieuxPossible = !!s && (s.joursRetard > 0 || s.contentieux.length > 0);   // Instr. BCC 003, art. 8
  const demarchePossible = !!s && (s.joursRetard > 0 || !!ouvert || s.demarches.length > 0);   // plan d'allègement, point 6.17
  return (
    <>
      
      <section className="bloc pile" aria-label="Crédits en retard">
        <h3>Crédits en retard</h3>
        <div className="defile-x"><table className="grille">
          <thead><tr><th scope="col">N° crédit</th><th scope="col">Client</th><th scope="col">Jours de retard</th><th scope="col">Capital restant</th>
            <th scope="col">Dernière démarche</th><th scope="col">Le</th><th scope="col">Jours depuis</th></tr></thead>
          <tbody>{(retards.donnees ?? []).length === 0 && <tr><td colSpan={7}>{retards.erreur ?? "Aucune ligne."}</td></tr>}
            {(retards.donnees ?? []).map((r) => <tr key={r.id} aria-selected={s?.id === r.id}>
              <td className="code"><button className="bouton discret" type="button" onClick={() => void choisirRetard(r)}>{r.numero}</button></td><td>{r.client}</td>
              <td className="chiffres">{r.joursRetard}</td><td className="chiffres">{montant(r.capitalRestant, r.devise as Devise)}</td>
              <td>{r.derniereDemarche}</td><td className="chiffres">{fr(r.derniereLe)}</td><td className="chiffres">{r.joursDepuis ?? ""}</td></tr>)}</tbody>
        </table></div>
      </section>
      <section className="bloc pile" aria-label="Prorogation et contentieux">
        <fieldset className="cadre-champs formulaire"><legend>Infos client</legend>
          <div className="ligne-champ"><Champ libelle="N° Client:">{(p) => <input {...p} className="saisie code" readOnly value={client?.numero ?? ""} />}</Champ>
            <button className="bouton secondaire" type="button" aria-label="Rechercher un client" onClick={() => setRecherche(true)}>Rechercher</button></div>
          <Champ libelle="Intitulé:">{(p) => <Lecture {...p} value={client?.nom ?? ""} />}</Champ>
          <Champ libelle="N° crédit: *">{(p) => <select {...p} className="saisie" value={s ? String(s.id) : ""} onChange={(e) => void choisirCredit(e.target.value)}>
            <option value=""></option>{credits.map((c) => <option key={c.id} value={c.id}>{c.numero}</option>)}</select>}</Champ>
        </fieldset>
        <fieldset className="cadre-champs formulaire"><legend>Infos crédit</legend>
          <Champ libelle="Montant crédit:">{(p) => <Lecture {...p} value={s ? montant(s.montant, dv) : ""} />}</Champ>
          <Champ libelle="Capital restant:">{(p) => <Lecture {...p} value={s ? montant(s.capitalRestant, dv) : ""} />}</Champ>
          <Champ libelle="Jours de retard:">{(p) => <Lecture {...p} value={s ? String(s.joursRetard) : ""} />}</Champ>
          <Champ libelle="Degré:">{(p) => <Lecture {...p} value={s?.degre ?? ""} />}</Champ>
          <Champ libelle="Prochaine échéance:">{(p) => <Lecture {...p} value={s?.echeances[0] ? `${fr(s.echeances[0].date)} · ${montant(s.echeances[0].capital + s.echeances[0].interet, dv)}` : ""} />}</Champ>
          <Champ libelle="Échéances à payer:">{(p) => <Lecture {...p} value={s ? String(s.echeances.length) : ""} />}</Champ>
        </fieldset>
        <fieldset className="cadre-champs formulaire"><legend>Crise sécuritaire à l'Est</legend>
          <Champ libelle="Activités du client touchées, noté le:">{(p) => <Lecture {...p} value={fr(s?.criseEstLe ?? "")} />}</Champ>
        </fieldset>
        {!s?.criseEstLe && <div className="actions-onglets">
          <button className="bouton secondaire" type="button" disabled={!s} onClick={() => agir("Voulez-vous vraiment noter que les activités de ce client sont touchées par la crise sécuritaire à l'Est ?",
            () => api.litigieux.noterCriseEst(s!.id))}>Noter</button>
        </div>}
        <fieldset className="cadre-champs formulaire"><legend>Prorogation</legend>
          {s?.prorogation && !s.criseEstLe ? <>
            <Champ libelle="Prorogé le:">{(p) => <Lecture {...p} value={fr(s.prorogation!.date)} />}</Champ>
            <Champ libelle="Demande du client le:">{(p) => <Lecture {...p} value={fr(s.prorogation!.demandeLe)} />}</Champ>
            <Champ libelle="Report (mois):">{(p) => <Lecture {...p} value={String(s.prorogation!.mois)} />}</Champ>
            <Champ libelle="Motif:">{(p) => <Lecture {...p} value={s.prorogation!.motif} />}</Champ>
          </> : <>
            <ChampDate libelle="Demande du client le: *" valeur={pr.demandeLe} onChange={(v) => setPr({ ...pr, demandeLe: v })} />
            <Champ libelle="Report (mois): *">{(p) => <input {...p} className="saisie montant" inputMode="numeric" value={pr.mois} onChange={(e) => setPr({ ...pr, mois: e.target.value.replace(/\D/g, "") })} />}</Champ>
            <Champ libelle="Motif: *">{(p) => <textarea {...p} className="saisie" rows={2} value={pr.motif} onChange={(e) => setPr({ ...pr, motif: e.target.value })} />}</Champ>
          </>}
        </fieldset>
        {(!s?.prorogation || !!s.criseEstLe) && <div className="actions-onglets">
          <button className="bouton secondaire" type="button" disabled={!s} onClick={() => agir(s?.criseEstLe ? "Voulez-vous vraiment proroger ce crédit ?"
            : "Voulez-vous vraiment proroger ce crédit ? La prorogation n'est autorisée qu'une seule fois.",
            () => api.litigieux.proroger(s!.id, { mois: pr.mois ? Number(pr.mois) : null, motif: pr.motif, demandeLe: pr.demandeLe }))}>Proroger</button>
        </div>}
        {!!s?.criseEstLe && <div className="defile-x"><table className="grille">
          <thead><tr><th scope="col">Prorogé le</th><th scope="col">Demande du client le</th><th scope="col">Report (mois)</th><th scope="col">Motif</th></tr></thead>
          <tbody>{s.prorogations.length === 0 && <tr><td colSpan={4}>Aucune ligne.</td></tr>}
            {s.prorogations.map((x, k) => <tr key={k}><td className="chiffres">{fr(x.date)}</td><td className="chiffres">{fr(x.demandeLe)}</td><td className="chiffres">{x.mois}</td><td>{x.motif}</td></tr>)}</tbody>
        </table></div>}
        {/* Plan d'allègement, point 6.14 : le contentieux vise une créance impayée (Instr. BCC 003, art. 8) : son cadre s'ouvre sur un crédit en retard */}
        {contentieuxPossible && <><fieldset className="cadre-champs formulaire"><legend>Contentieux</legend>
          {ouvert ? <>
            <Champ libelle="Type de résolution:">{(p) => <Lecture {...p} value={ouvert.typeLibelle} />}</Champ>
            <Champ libelle="Référence du dossier:">{(p) => <Lecture {...p} value={ouvert.reference} />}</Champ>
            <Champ libelle="Ouvert le:">{(p) => <Lecture {...p} value={fr(ouvert.ouvertLe)} />}</Champ>
            <Champ libelle="Observation:">{(p) => <Lecture {...p} value={ouvert.observation} />}</Champ>
            <Champ libelle="Issue du dossier: *">{(p) => <textarea {...p} className="saisie" rows={2} value={ct.issue} onChange={(e) => setCt({ ...ct, issue: e.target.value })} />}</Champ>
          </> : <>
            <Champ libelle="Type de résolution: *">{(p) => <select {...p} className="saisie" value={ct.type} onChange={(e) => setCt({ ...ct, type: e.target.value })}>
              <option value=""></option><option value="amiable">Résolution à l'amiable</option><option value="judiciaire">Résolution en justice</option></select>}</Champ>
            <Champ libelle="Référence du dossier: *">{(p) => <input {...p} className="saisie code" autoComplete="off" value={ct.reference} onChange={(e) => setCt({ ...ct, reference: e.target.value })} />}</Champ>
            <Champ libelle="Observation:">{(p) => <textarea {...p} className="saisie" rows={2} value={ct.observation} onChange={(e) => setCt({ ...ct, observation: e.target.value })} />}</Champ>
          </>}
        </fieldset>
        <div className="actions-onglets">
          {ouvert ? <button className="bouton" type="button" onClick={() => agir("Voulez-vous vraiment clore ce dossier contentieux ?", () => api.litigieux.cloreContentieux(s!.id, { issue: ct.issue }))}>Clore le dossier</button>
            : <button className="bouton" type="button" disabled={!s} onClick={() => agir("Voulez-vous vraiment ouvrir un dossier contentieux pour ce crédit ?",
              () => api.litigieux.ouvrirContentieux(s!.id, { type: ct.type, reference: ct.reference, observation: ct.observation }))}>Ouvrir le dossier</button>}
        </div></>}
        {demarchePossible && <><fieldset className="cadre-champs formulaire"><legend>Démarches de recouvrement</legend>
          <ChampDate libelle="Date de la démarche: *" valeur={dm.date} onChange={(v) => setDm({ ...dm, date: v })} />
          <Champ libelle="Démarche: *">{(p) => <select {...p} className="saisie" value={dm.natureId} onChange={(e) => setDm({ ...dm, natureId: e.target.value })}>
            <option value=""></option>{(s?.natures ?? []).map((n) => <option key={n.id} value={n.id}>{n.libelle}</option>)}</select>}</Champ>
          <Champ libelle="Issue:">{(p) => <textarea {...p} className="saisie" rows={2} value={dm.issue} onChange={(e) => setDm({ ...dm, issue: e.target.value })} />}</Champ>
        </fieldset>
        <div className="actions-onglets">
          <button className="bouton" type="button" onClick={() => agir("Voulez-vous vraiment enregistrer ?",
            () => api.litigieux.noterDemarche(s!.id, { natureId: dm.natureId ? Number(dm.natureId) : null, date: dm.date, issue: dm.issue }))}>Noter la démarche</button>
        </div>
        <div className="defile-x"><table className="grille">
          <thead><tr><th scope="col">Date</th><th scope="col">Démarche</th><th scope="col">Issue</th><th scope="col">Par</th></tr></thead>
          <tbody>{(s?.demarches ?? []).length === 0 && <tr><td colSpan={4}>Aucune ligne.</td></tr>}
            {(s?.demarches ?? []).map((x) => <tr key={x.id}><td className="chiffres">{fr(x.date)}</td><td>{x.nature}</td><td>{x.issue}</td><td>{x.par}</td></tr>)}</tbody>
        </table></div></>}
        <div className="defile-x"><table className="grille">
          <thead><tr><th scope="col">Type de résolution</th><th scope="col">Référence</th><th scope="col">Ouvert le</th><th scope="col">Clos le</th><th scope="col">Issue</th></tr></thead>
          <tbody>{(s?.contentieux ?? []).length === 0 && <tr><td colSpan={5}>Aucune ligne.</td></tr>}
            {(s?.contentieux ?? []).map((x) => <tr key={x.id}><td>{x.typeLibelle}</td><td className="code">{x.reference}</td><td className="chiffres">{fr(x.ouvertLe)}</td><td className="chiffres">{fr(x.closLe)}</td><td>{x.issue}</td></tr>)}</tbody>
        </table></div>
        <Textes sources={["Instr. BCC 003, art. 5 : crédit prorogé = échéances modifiées à la demande du membre ou client, avant ou après l'échéance ; une seule prorogation ; art. 12 : provisionné comme un crédit litigieux à compter de son échéancier initial",
          "Instr. BCC 44, art. 3 à 5 et 14 : client touché par la crise sécuritaire à l'Est, pénalités de retard annulées, restructurations non limitées, jusqu'à nouvel ordre",
          "Instr. BCC 003, art. 8 : crédit contentieux = créance impayée dont le dossier fait l'objet d'une résolution à l'amiable ou en justice",
          "Instr. BCC 007, art. 33 : la commission de crédit vérifie le niveau des crédits en retard et s'assure du déclenchement des démarches de recouvrement (plan d'allègement, point 6.17)",
          "Registre CR-16b, E27-1 à E27-5 : la prorogation reporte les échéances pas encore soldées du nombre de mois demandé, sans changer leurs montants ; le dossier contentieux se clôt seul quand le crédit est remboursé ; les deux se déclarent à la Centrale des risques"]} />
      </section>
      <Fiche titre="Recherche d'un client" ouverte={recherche} fermer={() => setRecherche(false)}>
        <RechercheClient source={async (x) => (x ? await api.tiers.rechercher(x) : [])} choisir={(x) => { void choisirClient(x); setRecherche(false); }} fermer={() => setRecherche(false)} />
      </Fiche>
      <Dialogue boite={boite} fermer={() => setBoite(null)} />
    </>
  );
}
