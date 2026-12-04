import { vers } from "./registre";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../donnees/acces";
import { useDonnees, message } from "../lib/useDonnees";
import { coupuresDe, DEVISES, libelleCoupure, montant, totalComptage, type Comptage, type Devise } from "@design/montant.js";
import { Attention, Champ, Chargement, Dialogue, Textes, type Boite, Formulaire } from "../composants";
import { imprimer } from "../lib/imprimer";


/** S79 : Caisse > Billetage > Enregistrer de billetage (manuel Microfina++, p. 90 et 91) */
export function BilletageCaisse() {
  const navigate = useNavigate();
  const [nombres, setNombres] = useState<Record<Devise, Record<number, string>> | null>(null);
  const [boite, setBoite] = useState<Boite | null>(null);
  const [relu, setRelu] = useState(0);
  const { donnees } = useDonnees(async () => {
    const [s, ctx, j] = await Promise.all([api.caisses.duCaissier(), api.referentiel.contexte(), api.journees.courante()]);
    if (!s) return { s, ctx, j };
    const [billetages, ...th] = await Promise.all([api.caisses.billetages(s.id), ...DEVISES.map((d) => api.caisses.theorique(s.id, d))]);
    return { s, ctx, j, billetages: billetages.filter((b) => b.moment === "arret"), theorique: Object.fromEntries(DEVISES.map((d, i) => [d, th[i] ?? {}])) as Record<Devise, Comptage> };
  }, [relu]);
  if (!donnees) return <Chargement />;
  if (!donnees.s) return <><h2>Billetage</h2><Attention>Aucune caisse ouverte à votre nom. <Link to={vers("S09")}>Ouvrir une caisse</Link>.</Attention></>;
  const { s, ctx, billetages, theorique } = donnees as Required<typeof donnees>;
  const saisis = nombres ?? Object.fromEntries(DEVISES.map((d) => {
    const b = billetages.find((x) => x.devise === d);
    return [d, Object.fromEntries(coupuresDe(d).map((v) => [v, String(b?.compte[v] ?? 0)]))];
  })) as Record<Devise, Record<number, string>>;
  const compte = (d: Devise): Comptage => Object.fromEntries(coupuresDe(d).map((v) => [v, /^\d+$/.test(saisis[d]?.[v] ?? "") ? Number(saisis[d]?.[v]) : 0]));
  const changer = (d: Devise, v: number, x: string) => { if (/^\d{0,6}$/.test(x)) setNombres({ ...saisis, [d]: { ...saisis[d], [v]: x } }); };
  function enregistrer() {
    setBoite({ type: "confirmation", message: "Voulez-vous vraiment enregistrer ?", oui: async () => {
      try {
        for (const d of DEVISES) await api.caisses.saisirBilletage(s.id, d, compte(d));
        setNombres(null); setRelu((x) => x + 1); setBoite({ type: "succes", message: "Enregistré avec succès !" });
      } catch (x) { setBoite({ type: "erreur", message: message(x) }); }
    } });
  }
  return (
    <>
      <h2>Arrêté de caisse : {ctx.guichets.find((g) => g.id === s.guichetId)?.nom}</h2>
      <Formulaire className="bloc pile" label="Billetage" envoyer={enregistrer}>
        {/* Registre S79-2 et T12 : un tableau par devise, chacun comme la capture p. 91 */}
        {DEVISES.map((d) => (
          <fieldset key={d} className="pile cadre-champs" aria-label={`Billetage ${d}`}>
            <legend>{d}</legend>
            <div className="grille-cadres quatre">
              <Champ libelle={`Solde Caisse (${d}) :`}>{(p) => <input {...p} className="saisie montant" readOnly value={montant(totalComptage(theorique[d] ?? {}), d)} />}</Champ>
              <Champ libelle={`Total Caisse (${d})`}>{(p) => <input {...p} className="saisie montant" readOnly value={montant(totalComptage(compte(d)), d)} />}</Champ>
            </div>
            <table className="grille colonnes-billetage">
              <thead><tr><th scope="col">Libellé</th><th scope="col">Nombre</th><th scope="col" className="num">Total</th></tr></thead>
              <tbody>
                {coupuresDe(d).map((v) => {
                  const libelle = `${libelleCoupure(d, v)} ${d}`;   // registre S79-4 : libellé du type de monnaie (S35)
                  return (
                    <tr key={`${d}-${v}`}>
                      <td>{libelle}</td>
                      <td><input className="saisie nombre court" inputMode="numeric" aria-label={`Nombre : ${libelle}`} value={saisis[d]?.[v] ?? ""} onChange={(e) => changer(d, v, e.target.value)} /></td>
                      <td className="num chiffres">{montant((compte(d)[v] ?? 0) * v * 100, d)}</td>
                    </tr>
                  );
                })}
              </tbody>
              <tfoot><tr><td colSpan={2} className="num">Total Montant :</td><td className="num chiffres">{montant(totalComptage(compte(d)), d)}</td></tr></tfoot>
            </table>
          </fieldset>
        ))}
        <div className="actions-onglets">
          <button className="bouton" type="submit">Enregistrer</button>
          {/* Registre S79-1 : Terminer ferme la fenêtre sans rien enregistrer de plus */}
          <button className="bouton secondaire" type="button" onClick={() => navigate(-1)}>Terminer</button>
        </div>
        <Textes sources={["Manuel Microfina++, p. 90 et 91 : Arretée de, Solde Caisse, Journées, Total Caisse, Libelle, Nombre, Total, Total Montant, Enregistrer, Terminer",
          "Registre T12 : une case par devise ; le tableau de la capture est repris pour chaque devise que tient le guichet",
          "Manuel Microfina++, p. 10 et 11 : boîtes de confirmation, de succès et d'erreur",
          "Manuel Microfina++, p. 18 et 19 : ouverture du guichet sans comptage ; Solde Caisse : dernier arrêté validé et opérations de la journée"]} />
      </Formulaire>
      <Dialogue boite={boite} fermer={() => setBoite(null)} />
    </>
  );
}

/** S80 : Caisse > Billetage > Validation de billetage à la caisse (manuel Microfina++, p. 91 et 92) */
export function ValidationBilletage() {
  const navigate = useNavigate();
  const [guichetId, setGuichetId] = useState(0);
  const [relu, setRelu] = useState(0);
  const [boite, setBoite] = useState<Boite | null>(null);
  const { donnees } = useDonnees(async () => {
    const [ctx, j] = await Promise.all([api.referentiel.contexte(), api.journees.courante()]);
    const sessions = j ? await api.caisses.delaJournee(j.id) : [];
    const s = sessions.find((x) => x.guichetId === guichetId);
    if (!s) return { ctx, j, sessions, billetages: [], comptable: null };
    const [billetages, ...soldes] = await Promise.all([api.caisses.billetages(s.id), ...DEVISES.map((d) => api.caisses.soldeComptable(s.id, d))]);
    return { ctx, j, sessions, billetages: billetages.filter((b) => b.moment === "arret"), comptable: Object.fromEntries(DEVISES.map((d, i) => [d, soldes[i] ?? 0])) as Record<Devise, number> };
  }, [guichetId, relu]);
  if (!donnees) return <Chargement />;
  const { ctx, sessions, billetages, comptable } = donnees;
  const de = (d: Devise) => billetages.find((b) => b.devise === d);
  const guichet = ctx.guichets.find((g) => g.id === guichetId);
  function valider() {
    const a = billetages.filter((b) => !b.validePar);
    if (!a.length) { setBoite({ type: "erreur", message: billetages.length ? "Billetage déjà validé." : "Aucun billetage enregistré pour ce guichet." }); return; }
    setBoite({ type: "confirmation", message: "Voulez-vous vraiment enregistrer ?", oui: async () => {
      try { for (const b of a) await api.caisses.validerBilletage(b.id); setRelu((x) => x + 1); setBoite({ type: "succes", message: "Enregistré avec succès !" }); }
      catch (x) { setBoite({ type: "erreur", message: message(x) }); }
    } });
  }
  return (
    <>
      <h2>Validation de l'arrêté temporaire : {guichet?.nom ?? ""}</h2>
      <Formulaire className="bloc pile" label="Validation du billetage" envoyer={valider}>
        <div className="grille-cadres quatre">
          {/* Plan d'allègement, point 4.11 : une phrase plutôt qu'une liste vide ; « Journées » n'existe plus */}
          {sessions.length === 0 ? <Attention>Aucun guichet ouvert aujourd'hui.</Attention> : <Champ libelle="Guichet">{(p) => (
            <select {...p} className="saisie" value={guichetId || ""} onChange={(e) => setGuichetId(Number(e.target.value))}>
              <option value="" disabled></option>
              {ctx.guichets.filter((g) => sessions.some((x) => x.guichetId === g.id)).map((g) => <option key={g.id} value={g.id}>{g.nom}</option>)}
            </select>)}</Champ>}
        </div>
        <div className="pile a-imprimer">
          {/* Registre T12 : la capture p. 92 est reprise pour chaque devise que tient le guichet */}
          {DEVISES.map((d) => {
            const b = de(d);
            const lignes = coupuresDe(d).filter((v) => (b?.compte[v] ?? 0) > 0).map((v) => ({ v, n: b!.compte[v]! }));
            return (
              <fieldset key={d} className="pile cadre-champs" aria-label={`Validation ${d}`}>
                <legend>{d}</legend>
                <div className="grille-cadres quatre">
                  <Champ libelle={`Solde Informatique (${d})`}>{(p) => <input {...p} className="saisie montant" readOnly value={b ? montant(totalComptage(b.theorique), d) : ""} />}</Champ>
                  <Champ libelle={`Solde Reel (${d})`}>{(p) => <input {...p} className="saisie montant" readOnly value={b ? montant(totalComptage(b.compte), d) : ""} />}</Champ>
                  {/* Registre S80-2 : solde du compte comptable du guichet (S08) à la journée */}
                  <Champ libelle={`Compte Comptable (${d})`}>{(p) => <input {...p} className="saisie montant" readOnly value={comptable ? montant(comptable[d] ?? 0, d) : ""} />}</Champ>
                  {/* L'écart que la validation passe en écriture, montré avant de valider (plan d'allègement, point 0.11 ; registre S80-7) */}
                  {b && comptable && (() => { const ecart = totalComptage(b.compte) - (comptable[d] ?? 0);   // comme services.ecriture_ecart (registre S80-5)
                    return <Champ libelle={`Écart (${d}) : solde réel moins compte du guichet`} aide={ecart > 0 ? "Excédent de caisse" : ecart < 0 ? "Manquant de caisse" : "Aucun écart"}>{(p) =>
                      <input {...p} className="saisie montant" readOnly data-ecart={ecart ? "" : undefined} value={montant(ecart, d)} />}</Champ>; })()}
                </div>
                <table className="grille">
                  <thead><tr><th scope="col">Libellé</th><th scope="col">Nombre</th><th scope="col" className="num">Montant</th></tr></thead>
                  <tbody>
                    {lignes.length === 0 && <tr><td colSpan={3}>Aucune ligne.</td></tr>}
                    {lignes.map(({ v, n }) => <tr key={v}><td>{libelleCoupure(d, v)} {d}</td><td className="chiffres">{n}</td><td className="num chiffres">{montant(n * v * 100, d)}</td></tr>)}
                  </tbody>
                  <tfoot><tr><td /><td>Total Billetage</td>
                    <td className="num chiffres">{montant(totalComptage(b?.compte ?? {}), d)}</td></tr></tfoot>
                </table>
              </fieldset>
            );
          })}
        </div>
        <div className="actions-onglets">
          <button className="bouton" type="submit" disabled={!guichetId}>Valider</button>
          {/* Registre S80-4 : Imprimer sort l'arrêté (T11), Terminer ferme la fenêtre */}
          <button className="bouton secondaire" type="button" disabled={!billetages.length} onClick={() => imprimer(".bloc .a-imprimer")}>Imprimer</button>
          <button className="bouton secondaire" type="button" onClick={() => navigate(-1)}>Terminer</button>
        </div>
        <Textes sources={["Manuel Microfina++, p. 91 et 92 : Validation Arretée Temporaire, Solde Informatique, Solde Reel, Compte Comptable, Guichet, Journées, Libelle, Nombre, Montant, Total Billetage, Valider, Imprimer, Terminer",
          "Registre T12 : une case par devise ; la capture est reprise pour chaque devise que tient le guichet",
          "Manuel Microfina++, p. 10 et 11 : boîtes de confirmation, de succès et d'erreur"]} />
      </Formulaire>
      <Dialogue boite={boite} fermer={() => setBoite(null)} />
    </>
  );
}
