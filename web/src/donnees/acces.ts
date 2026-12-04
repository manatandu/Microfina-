// Point d'accès des écrans aux données. VITE_DONNEES=serveur : le serveur Django ; sinon la couche locale de démonstration.
// La couche locale passe par l'alias @donnees-locales : dans la version publiée, elle est remplacée par sans-locale.ts et sort du paquet de départ
// (plan d'allègement, point 11.5 : 150 Ko compressés au plus).
import { creerApiHttp } from "./http";
import { notifier } from "./abonnes";
import { apiLocale } from "@donnees-locales";
import type { ApiDonnees } from "./api";
export { abonner } from "./abonnes";
export { preparerDemo } from "@donnees-locales";

export const SUR_SERVEUR = import.meta.env.VITE_DONNEES === "serveur";
export const api: ApiDonnees = SUR_SERVEUR ? creerApiHttp(notifier) : apiLocale();
