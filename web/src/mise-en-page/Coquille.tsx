// Cadre d'un module, sur le modèle de la « page du menu général » de Microfina++ (manuel, p. 13 et 14) :
// barre de menus horizontale, menus d'accès rapide à gauche, zone de travail, bas de page
// (serveur, base de données, journée ouverte, utilisateur), menus complémentaires langue, aide, déconnexion.
import { createContext, Suspense, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api, SUR_SERVEUR } from "../donnees/acces";
import { useDonnees } from "../lib/useDonnees";
import { definirFuseau, definirJourOuvert, fr } from "../lib/dates";
import { menus, applicationDe, APPLICATIONS, ECRANS, permisPour, type Menu } from "../ecrans/registre";
import { CONSTRUITS, prechargerEcrans } from "../ecrans/construits";
import { definirMonnaies } from "@design/montant.js";
import { mots } from "../lib/vocabulaire";
import { ICONES } from "./icones";
import { Marque } from "./Marque";
import { Dialogue, Fiche, MessageSucces, useSourcesEcran, type Boite } from "../composants";
import ChangerMotDePasse from "./MotDePasse";
import SecondFacteur from "./SecondFacteur";
import { Verrou } from "./Verrou";
import { choisirLangue, langue } from "../lib/langue";
import { reglesAide } from "../lib/aide";

const NombreAttente = createContext({ attente: 0, incidents: 0 });
/** Le nom d'un écran au menu ; « Opérations en attente » porte le nombre en attente (plan d'allègement 7.1) ; « Incidents et dépassements », le nombre
 *  d'incidents à traiter : l'alerte aux responsables et à la gestion des risques (Instr. BCC 008, art. 49 ; registre T272) */
function NomEcran({ id, nom }: { id: string; nom: string }) {
  const { attente: n, incidents: i } = useContext(NombreAttente);
  return <>{nom}{id === "S113" && n > 0 && <span className="compteur" aria-label={`, ${n} en attente`}>{n}</span>}
    {id === "SC06" && i > 0 && <span className="compteur" aria-label={`, ${i} à traiter`}>{i}</span>}</>;
}

export function Coquille() {
  const nav = useNavigate();
  const lieu = useLocation();
  // Téléphone : le menu d'accès rapide se replie derrière un bouton, pour que l'écran commence en haut de la page
  const [menuOuvert, setMenuOuvert] = useState(false);
  const [aide, setAide] = useState(false);
  const [mdp, setMdp] = useState(false);
  const [boite, setBoite] = useState<Boite | null>(null);
  useEffect(() => { setMenuOuvert(false); setAide(false); }, [lieu.pathname]);
  // Plan d'allègement, point 11.3 (guide accessibility) : chaque écran donne son titre à l'onglet du navigateur ; après une navigation, le focus va
  // au titre de l'écran, sauf si l'écran a déjà placé le focus dans sa zone de travail
  const premier = useRef(true);
  useEffect(() => {
    const e = ECRANS.find((x) => x.chemin === lieu.pathname);
    document.title = e ? `${e.nom} | Exofina` : "Exofina";
    if (premier.current) { premier.current = false; return; }
    requestAnimationFrame(() => { if (!document.getElementById("contenu")?.contains(document.activeElement)) document.getElementById("titre-ecran")?.focus(); });
  }, [lieu.pathname]);
  // Registre T239 : une session fermée par le serveur (durée de connexion, inactivité, déconnexion par l'administrateur, poste laissé ouvert la nuit)
  // ramène à la connexion. Le contexte et la journée exigent une session : quand ils sont refusés, c'est la réponse de la session qui décide.
  const { donnees, erreur } = useDonnees(async () => {
    const [u, ctx, j] = await Promise.all([api.session.courante(), api.referentiel.contexte().catch(() => null), api.journees.courante().catch(() => null)]);
    if (!u) return { u: null, ctx: null, j: null };
    const c = ctx ?? await api.referentiel.contexte();   // session valide mais contexte refusé : sa vraie erreur s'affiche
    definirMonnaies(c.devises, c.monnaies);              // devises et monnaies de S35 pour les guichets (registre S79-5)
    definirFuseau(c.agence?.fuseau);                      // jour et heure de l'agence (plan d'allègement, point 11.4 ; registre T153)
    definirJourOuvert(j?.date);                          // les dates proposées partent de la journée ouverte (registre T120)
    return { u, ctx: c, j };
  });
  // Registre T243 (demande du porteur, 27/11/2026) : une session fermée sans que l'utilisateur l'ait demandé ne renvoie plus à la connexion.
  // L'écran reste en place, caché par le verrou, avec ses saisies ; le même utilisateur rouvre la session et reprend où il en était.
  const derniere = useRef<{ u: NonNullable<NonNullable<typeof donnees>["u"]>; ctx: NonNullable<NonNullable<typeof donnees>["ctx"]>; j: NonNullable<typeof donnees>["j"] } | null>(null);
  const sortie = useRef(false);   // déconnexion demandée : pas de verrou
  if (donnees?.u && donnees.ctx) derniere.current = { u: donnees.u, ctx: donnees.ctx, j: donnees.j };
  const [verrou, setVerrou] = useState(false);
  const verrouille = !sortie.current && !!derniere.current && (verrou || (!!donnees && (!donnees.u || !donnees.ctx)));
  const connecte = !!donnees?.u;
  useEffect(() => { if (connecte) prechargerEcrans(); }, [connecte]);   // les autres écrans se chargent en fond : le clic suivant ne les attend pas
  // Registre T211 : sans geste pendant la durée fixée par l'institution (15 minutes par défaut), la session se ferme ; une minute avant, un avertissement.
  // Tant que l'utilisateur travaille, le serveur est prévenu toutes les deux minutes : une longue saisie ne perd rien.
  const minutes = (donnees?.u as { inactiviteMinutes?: number } | null | undefined)?.inactiviteMinutes ?? 15;
  useEffect(() => {
    if (!connecte || verrou) return;     // pendant le verrou, la minuterie s'arrête ; elle repart à la réouverture (registre T243)
    let dernier = Date.now(), prevenu = Date.now(), fini = false, averti = false;
    const geste = () => { dernier = Date.now(); averti = false; };
    const evenements = ["pointerdown", "keydown", "wheel"] as const;
    evenements.forEach((e) => window.addEventListener(e, geste, { passive: true }));
    const t = setInterval(() => {
      const ecoule = Date.now() - dernier;
      if (ecoule >= minutes * 60_000 && !fini) {
        fini = true; setBoite(null); setVerrou(true);
        void api.session.fermer().catch(() => undefined);
      } else if (ecoule >= (minutes - 1) * 60_000 && !averti) {
        averti = true;
        setBoite({ type: "confirmation", message: "Faute d'activité, la session se ferme dans une minute. Rester connecté ?", oui: () => { void api.session.courante().catch(() => undefined); } });
      }
      else if (dernier > prevenu && Date.now() - prevenu >= 2 * 60_000) { prevenu = Date.now(); void api.session.courante().catch(() => undefined); }
    }, 10_000);
    return () => { clearInterval(t); evenements.forEach((e) => window.removeEventListener(e, geste)); };
  }, [connecte, minutes, verrou]);   // eslint-disable-line react-hooks/exhaustive-deps
  // Plan d'allègement 7.1 : l'entrée « Opérations en attente » porte le nombre d'opérations que l'utilisateur peut viser ou valider ; relu à chaque écran
  const peutAttente = ((donnees?.u as { droits?: string[] } | null | undefined)?.droits ?? []).some((d) => ["S57", "S113", "S114"].includes(d));
  const { donnees: attente } = useDonnees(async () => (peutAttente ? (await api.attente.nombre()).nombre : 0), [peutAttente, lieu.pathname]);
  const peutIncidents = ((donnees?.u as { droits?: string[] } | null | undefined)?.droits ?? []).includes("SC06");
  const { donnees: incidents } = useDonnees(async () => (peutIncidents ? (await api.incidents.lister()).incidents.filter((x) => !x.regulariseLe).length : 0),
    [peutIncidents, lieu.pathname]);
  // En attendant la session : le cadre vide plutôt qu'une page blanche
  if (!donnees) return <div className="cadre" aria-busy={!erreur}><header className="barre-menus"><span className="logo"><Marque sombre taille={26} /></span></header>
    <div className="corps">{erreur && <main className="page"><p className="erreur-champ" role="alert">{erreur}</p>
      <div className="actions-onglets"><button className="bouton" type="button" onClick={() => location.reload()}>Réessayer</button></div></main>}</div><footer className="pied" /></div>;
  if ((!donnees.u || !donnees.ctx) && !verrouille) return <Navigate to="/connexion" replace state={{ apres: lieu.pathname }} />;
  const { u, ctx, j } = donnees.u && donnees.ctx ? { u: donnees.u, ctx: donnees.ctx, j: donnees.j } : derniere.current!;
  const application = applicationDe(lieu.pathname);
  // Registre T207 : le mot de passe donné par l'administrateur se remplace avant toute autre action ; les menus attendent
  // Registre T218 : même attente pour un mot de passe expiré, puis pour le second facteur qu'un profil exige
  const etat = u as { motDePasseAChanger?: boolean; motDePasseExpire?: boolean; secondFacteurAEnroler?: boolean };
  const mdpForce = !!etat.motDePasseAChanger, enroler = !mdpForce && !!etat.secondFacteurAEnroler;
  const force = mdpForce || enroler;
  // Registre T07 : un écran absent des droits de l'utilisateur n'apparaît pas au menu
  const permis = new Set(force ? [] : (u as { droits?: string[] }).droits ?? []);
  const barre = menus(application).map((x) => ({ ...x, groupes: x.groupes.map((g) => ({ ...g, ecrans: g.ecrans.filter((e) => permisPour(e, permis)) })).filter((g) => g.ecrans.length) }))
    .filter((x) => x.groupes.length);
  // Un écran ouvert par son adresse suit la même règle que le menu : sans le droit, il ne s'affiche pas (registre T07)
  const vise = ECRANS.find((e) => e.chemin === lieu.pathname), refuse = vise && !permisPour(vise, permis) ? vise : null;
  const nomApplication = APPLICATIONS.find((a) => a.id === application)?.libelle ?? "";
  const m = mots(ctx.institution);
  const libelle = (x: Menu) => (x.id === "clients" ? m.Membre : x.libelle);

  return (
    <NombreAttente.Provider value={{ attente: attente ?? 0, incidents: incidents ?? 0 }}>
    <div className="cadre">
      <a href="#contenu" className="lien-evitement" onClick={(e) => { e.preventDefault(); (document.getElementById("titre-ecran") ?? document.getElementById("contenu"))?.focus(); }}>Aller au contenu</a>
      <header className="barre-menus">
        <Link to="/" className="logo" title="Page des modules"><Marque sombre taille={26} />{nomApplication !== "Exofina" && <span className="logo-application">{nomApplication}</span>}</Link>
        <nav aria-label="Menus" className="menus">
          {barre.map((x) => <MenuDeroulant key={x.id} menu={x} libelle={libelle(x)} />)}
        </nav>
        <div className="complementaires">
          {/* Menu langue (manuel p. 14, article XX) : français et anglais ; le nom de chaque langue s'écrit dans cette langue */}
          <Deroulant id="menu-langue" titre="Langue" bouton={<span translate="no">{langue() === "en" ? "EN" : "FR"}</span>}>
            {([["fr", "Français", "fr"], ["en", "English", "en"]] as const).map(([code, nom, lang]) => (
              <button key={code} type="button" lang={lang} translate="no" aria-current={langue() === code ? "true" : undefined} className="choix-langue"
                onClick={() => { if (langue() !== code) choisirLangue(code); }}>{nom}</button>))}
          </Deroulant>
          <button type="button" className="sortir" title="Aide en ligne" aria-label="Aide en ligne" aria-expanded={aide} onClick={() => setAide((v) => !v)}>?</button>
          {!force && <button type="button" className="sortir" title="Changer mon mot de passe" aria-label="Changer mon mot de passe" onClick={() => setMdp(true)}>{ICONES.cle}</button>}
          <button type="button" className="sortir" title="Se déconnecter" aria-label="Se déconnecter"
            onClick={() => setBoite({ type: "confirmation", message: "Voulez-vous vraiment vous déconnecter ?", oui: async () => {   // demande du porteur du 26/11/2026
              sortie.current = true;
              const r = await api.session.fermer() as { nettoye?: boolean } | undefined;   // plan 11.6 : l'écran de connexion dit si le navigateur n'a pas nettoyé le poste
              nav("/connexion", r?.nettoye === false ? { state: { nettoyage: false } } : undefined); } })}>{ICONES.sortie}</button>
        </div>
      </header>

      <div className="corps">
        <button type="button" className="bouton secondaire bouton-acces-rapide" aria-expanded={menuOuvert} aria-controls="acces-rapide"
          onClick={() => setMenuOuvert((v) => !v)}>Menu</button>
        <aside className={`acces-rapide${menuOuvert ? " ouvert" : ""}`} id="acces-rapide" aria-label="Accès rapide">
          {barre.map((x) => (
            <details key={x.id} open={x.groupes.some((g) => g.ecrans.some((e) => lieu.pathname === e.chemin))}>
              <summary>{libelle(x)}</summary>
              {/* Plan d'allègement, point 7.19 : les groupes titrés du menu (Référentiels, Saisie, Contrôle…) aussi dans l'accès rapide */}
              {x.groupes.map((g, i) => (
                <div key={`${g.titre || "racine"}-${i}`} className="groupe-acces">
                  {g.titre && <p className="titre-groupe">{g.titre}</p>}
                  <ul>
                    {g.ecrans.map((e) => (
                      <li key={e.id}><NavLink to={e.chemin} className={CONSTRUITS[e.id] ? "" : "a-construire"}><NomEcran id={e.id} nom={e.nom} /></NavLink></li>
                    ))}
                  </ul>
                </div>
              ))}
            </details>
          ))}
        </aside>
        <main className="page" id="contenu" tabIndex={-1} key={lieu.pathname}>{aide && <AideEnLigne chemin={lieu.pathname} fermer={() => setAide(false)} />}
          {enroler ? <><h1 id="titre-ecran" tabIndex={-1}>Second facteur</h1><SecondFacteur fait={() => location.reload()} /></>
            : force ? <><h1 id="titre-ecran" tabIndex={-1}>Changer mon mot de passe</h1><ChangerMotDePasse force expire={!!etat.motDePasseExpire} fait={() => location.reload()} /></>
            : <>{vise && !refuse && <h1 id="titre-ecran" tabIndex={-1}>{vise.nom}</h1>}{refuse ? <p className="attention">Droit manquant : {refuse.nom} (Administration &gt; Sécurité &gt; Profils et droits).</p> : <Suspense fallback={null}><Outlet /></Suspense>}</>}</main><MessageSucces />
      </div>

      <footer className="pied">
        <span>Serveur : <strong>{SUR_SERVEUR ? location.host : "démonstration, dans ce navigateur"}</strong></span>
        <span>Base de données : <strong>{SUR_SERVEUR ? "PostgreSQL" : "locale"}</strong></span>
        <span>Journée ouverte : <strong className="chiffres">{j && j.statut === "ouverte" ? fr(j.date) : "aucune"}</strong></span>
        <span>Utilisateur : <strong>{u.nom}</strong></span>
        <span className="muet">{ctx.institution.nom} · {ctx.agence.id ? `agence de ${ctx.agence.nom}` : "toutes les agences"}</span>
      </footer>
      <Fiche titre="Changer mon mot de passe" ouverte={mdp} fermer={() => setMdp(false)}>
        <ChangerMotDePasse fait={() => { setMdp(false); setBoite({ type: "succes", message: "Enregistré avec succès !" }); }} annuler={() => setMdp(false)} />
      </Fiche>
      <Dialogue boite={boite} fermer={() => setBoite(null)} />
      {verrouille && <Verrou login={u.login} fait={() => setVerrou(false)}
        autre={() => { sortie.current = true; derniere.current = null; nav("/connexion"); }} />}
    </div>
    </NombreAttente.Provider>
  );
}

/** Un menu de la barre, avec ses sous-menus comme dans le manuel ; ouvert au clic ou au clavier */
function MenuDeroulant({ menu, libelle }: { menu: Menu; libelle: string }) {
  const lieu = useLocation();
  const actif = menu.groupes.some((g) => g.ecrans.some((e) => lieu.pathname === e.chemin));
  return (
    <Deroulant id={`menu-${menu.id}`} actif={actif} fixe bouton={<>{ICONES[menu.id] ?? null}<span>{libelle}</span></>}>
      {menu.groupes.map((g, i) => (
        <div key={`${g.titre || "racine"}-${i}`} className="groupe-menu">
          {g.titre && <p className="titre-groupe">{g.titre}</p>}
          {g.ecrans.map((e) => (
            <NavLink key={e.id} to={e.chemin} className={CONSTRUITS[e.id] ? "" : "a-construire"}>
              <NomEcran id={e.id} nom={e.nom} />{!CONSTRUITS[e.id] && <span className="muet"> · à construire</span>}
            </NavLink>
          ))}
        </div>
      ))}
    </Deroulant>
  );
}

/** Bouton qui montre ou cache sa liste (navigation, pas menu d'application : les liens restent dans l'ordre de tabulation) */
function Deroulant({ id, bouton, titre, actif, fixe, children }: { id: string; bouton: ReactNode; titre?: string; actif?: boolean; fixe?: boolean; children: ReactNode }) {
  const lieu = useLocation();
  const ref = useRef<HTMLDivElement>(null);
  const [ouvert, setOuvert] = useState(false);
  // La barre défile de côté sur un écran étroit : la liste est placée sous le bouton, par rapport à la fenêtre, pour ne pas être coupée par la barre
  const [place, setPlace] = useState<{ top: number; left: number; maxHeight: number } | null>(null);
  const placer = () => {
    const r = ref.current?.querySelector(":scope > button")?.getBoundingClientRect();
    if (!r) return;
    const marge = 8, largeur = Math.min(320, window.innerWidth - 2 * marge);
    setPlace({ top: r.bottom, left: Math.max(marge, Math.min(r.left, window.innerWidth - largeur - marge)), maxHeight: window.innerHeight - r.bottom - marge });
  };
  useEffect(() => { setOuvert(false); }, [lieu.pathname]);
  useEffect(() => {
    if (!ouvert) return;
    placer();
    window.addEventListener("resize", placer);
    const bouton = () => ref.current?.querySelector<HTMLButtonElement>(":scope > button");
    const fermer = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOuvert(false); };
    const echap = (e: KeyboardEvent) => { if (e.key === "Escape") { setOuvert(false); bouton()?.focus(); } };
    const sortie = (e: FocusEvent) => { if (e.relatedTarget && !ref.current?.contains(e.relatedTarget as Node)) setOuvert(false); };
    document.addEventListener("mousedown", fermer); document.addEventListener("keydown", echap); ref.current?.addEventListener("focusout", sortie);
    const noeud = ref.current;
    return () => { document.removeEventListener("mousedown", fermer); document.removeEventListener("keydown", echap); noeud?.removeEventListener("focusout", sortie); window.removeEventListener("resize", placer); };
  }, [ouvert]);
  return (
    <div ref={ref} className={`deroulant${ouvert ? " ouvert" : ""}`}>
      <button type="button" className={actif ? "actif" : ""} title={titre} aria-label={titre} aria-expanded={ouvert} aria-controls={id} onClick={() => setOuvert((v) => !v)}>{bouton}</button>
      <div id={id} hidden={!ouvert} className="liste-deroulante" style={place && fixe ? { position: "fixed", top: place.top, left: place.left, maxHeight: place.maxHeight } : undefined}>{children}</div>
    </div>
  );
}

/** Ce que l'écran ouvert montre : ses onglets, ses zones obligatoires (marquées *) et ses boutons, lus sur l'écran tel qu'il est affiché */
function lireEcran(): { onglets: string[]; obligatoires: string[]; boutons: string[] } {
  const zone = document.getElementById("contenu");
  const dans = (sel: string) => [...(zone?.querySelectorAll<HTMLElement>(sel) ?? [])].filter((e) => !e.closest(".aide-en-ligne") && e.offsetParent !== null);
  const texte = (e: HTMLElement) => (e.innerText || e.textContent || "").replace(/\s+/g, " ").trim();
  const uniques = (l: string[]) => [...new Set(l.filter((x) => x && x.length < 80))];
  return {
    onglets: uniques(dans("[role=tab]").map(texte)),
    obligatoires: uniques(dans("label, legend, th").map(texte).filter((x) => /\*\s*$/.test(x)).map((x) => x.replace(/\s*:?\s*\*\s*$/, ""))),
    boutons: uniques(dans("button").filter((b) => !b.closest("[role=tablist], .pagination, thead")).map(texte).filter((x) => /[A-Za-zÀ-ÿ]/.test(x))),
  };
}

/** Aide en ligne (manuel p. 14, article XXI : « l'aide en ligne de Microfina++ est très riche en information … on peut y accéder en cliquant sur l'icône
 *  d'aide de la barre des menus ») : l'écran ouvert, son accès et son but (registre des écrans), ce qu'il montre (onglets, zones obligatoires, boutons),
 *  les règles qu'il applique avec leur texte, puis la marche générale du manuel (p. 11 et 12, articles XIV à XVII). Registre T30 et T119. */
function AideEnLigne({ chemin, fermer }: { chemin: string; fermer: () => void }) {
  const e = ECRANS.find((x) => x.chemin === chemin);
  const regles = reglesAide(useSourcesEcran());
  const [vu, setVu] = useState<ReturnType<typeof lireEcran> | null>(null);
  useEffect(() => { const t = setTimeout(() => setVu(lireEcran()), 50); return () => clearTimeout(t); }, [chemin]);
  const liste = (titre: string, l: string[] | undefined) => l && l.length > 0 && <><dt>{titre}</dt><dd>{l.join(" · ")}</dd></>;
  return (
    <section className="bloc pile aide-en-ligne" aria-label="Aide en ligne">
      <h2>{`Aide en ligne${e ? ` : ${e.nom}` : ""}`}</h2>
      {e ? <dl className="definitions"><dt>Accès</dt><dd>{e.acces}</dd><dt>À quoi sert l'écran</dt><dd>{e.but}</dd>
          {liste("Onglets", vu?.onglets)}{liste("Zones obligatoires", vu?.obligatoires)}{liste("Boutons", vu?.boutons)}</dl>
        : <p>Choisir un écran dans les menus ; l'aide montre alors son accès, son but et les règles qu'il applique.</p>}
      {regles.length > 0 && <><h3>Règles appliquées par cet écran</h3><ul className="pile">{regles.map((r) => <li key={r}>{r}</li>)}</ul></>}
      <h3>Enregistrer une information</h3>
      <ol><li>Utiliser les menus pour accéder à la page.</li><li>Renseigner toutes les zones obligatoires, marquées d'un astérisque (*).</li>
        <li>Cliquer sur [Enregistrer].</li><li>Dans la boîte de confirmation, choisir [Oui].</li></ol>
      <h3>Annuler la saisie</h3>
      <p>[Annuler] ou [Effacer] vide les zones renseignées ; pendant une modification, la page se prépare pour un nouvel enregistrement.</p>
      <h3>Modifier une donnée enregistrée</h3>
      <ol><li>Cliquer sur la ligne dans la grille.</li><li>Ressaisir les informations erronées.</li><li>Cliquer sur [Modifier] ou [Enregistrer].</li><li>Confirmer par [Oui].</li></ol>
      <h3>Supprimer une donnée enregistrée</h3>
      <ol><li>Cliquer sur la ligne dans la grille.</li><li>Cliquer sur [Supprimer].</li><li>Confirmer par [Oui].</li></ol>
      <p>Les suppressions sont logiques : la donnée n'apparaît plus, mais elle reste dans la base pour retracer l'historique.</p>
      <h3>Grilles</h3>
      <p>Une grille se filtre par les zones placées sous ses titres et se parcourt page par page ; [Exporter] l'enregistre en fichier Excel.</p>
      <div className="actions-onglets"><button className="bouton secondaire" type="button" onClick={fermer}>Fermer l'aide</button></div>
    </section>
  );
}
