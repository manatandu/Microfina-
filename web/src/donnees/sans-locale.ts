// Version publiée : la couche locale de démonstration n'y est pas (alias @donnees-locales, voir acces.ts)
import type { ApiDonnees } from "./api";
export function apiLocale(): ApiDonnees { throw new Error("Couche locale absente de la version publiée."); }
export function preparerDemo() { /* rien : la version publiée lit le serveur */ }
