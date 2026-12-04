// Libellés des profils, lus par la page de connexion sans charger la couche locale (plan d'allègement, point 11.5)
import type { Role } from "./types";

export const LIBELLES_ROLES: Record<Role, string> = { caissier: "caissier", chef_agence: "chef d'agence", agent_credit: "agent de crédit", comptable: "comptable", administrateur: "administrateur sécurité", chef_comptable: "chef comptable",
  raf: "responsable administratif et financier", responsable_operations: "responsable des opérations", agent_recouvrement: "agent de recouvrement", auditeur: "auditeur",
  controle_permanent: "contrôle permanent", conformite: "conformité", gestion_risques: "gestion des risques" };
