-- Instr. BCC 002, art. 10, al. 1, 2e tiret : « l'accord préalable de la Banque Centrale du Congo est formellement requis pour procéder à son remboursement
-- anticipé ». La référence de cet accord se garde avec le remboursement d'un emprunt subordonné (compte 1622) fait avant l'échéance.
alter table remboursement_emprunt add column if not exists accord_bcc text;
