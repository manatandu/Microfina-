# Likelemba, application web

Écrans en React et TypeScript. Deux sources de données : la démonstration dans le navigateur (`src/donnees/api.ts`), ou le serveur Django avec `VITE_DONNEES=serveur` (voir `../replica/backend.md`). Les écrans passent par `src/donnees/acces.ts` ; dans la version publiée, la démonstration est remplacée par `sans-locale.ts` (alias `@donnees-locales`) et sort du paquet de départ.

```bash
npm install
```

```bash
npm run dev
```

Puis ouvrir l'adresse affichée et choisir un profil : le chef d'agence ouvre la journée, la caissière ouvre sa caisse, l'agent enrôle, le comptable lit la balance. « Remettre la démonstration à zéro » est sur la page de connexion.

```bash
npm test
```

Parcours complet dans un navigateur, le serveur de développement lancé sur le port 5199 :

```bash
node e2e/tranche-verticale.cjs /tmp/captures 1366
```

Version publiée en page de démonstration (adresses après « # ») :

```bash
VITE_ROUTEUR=hash npx vite build --base ./
```

Les jetons et les styles des composants viennent de `../replica/design/` : on les change là, avec `generer.py`.
