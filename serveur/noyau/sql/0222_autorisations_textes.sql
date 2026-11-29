-- Relecture intégrale des Instr. BCC 007, 0011, 41, 36 et 40 (29/11/2026, registre T273).
-- Instr. BCC 41, art. 35 : la fermeture d'une agence demande l'autorisation préalable de la BCC.
alter table agence add column if not exists fermeture_bcc_reference text, add column if not exists fermeture_bcc_le date;
-- Instr. BCC 41, art. 4, 5 et 31 : changement de catégorie, modification des statuts, affiliation à une faîtière, sur autorisation de la BCC.
alter table institution add column if not exists autorisation_modif_reference text, add column if not exists autorisation_modif_le date;
-- Instr. BCC 0011, art. 8 : autorisation de la faîtière pour un crédit au-delà du plafond ou à une personne apparentée.
alter table demande_credit add column if not exists accord_faitiere_ref text;
-- Instr. BCC 36, art. 64 : durée de l'essai de restauration, pour apprécier le délai de reprise.
alter table sauvegarde add column if not exists duree_secondes integer;
