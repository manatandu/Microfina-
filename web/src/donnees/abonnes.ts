// Les écrans s'abonnent aux changements de données ; la couche locale et le client du serveur préviennent les abonnés (plan d'allègement, point 11.5)
const abonnes = new Set<() => void>();
export function abonner(f: () => void) { abonnes.add(f); return () => { abonnes.delete(f); }; }
export function notifier() { abonnes.forEach((f) => f()); }
