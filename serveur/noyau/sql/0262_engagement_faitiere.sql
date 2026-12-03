-- V030-1 : l'engagement par signature est un crédit (loi 22/069, définitions, 17°) ; au-delà du plafond ou pour une personne apparentée,
-- l'autorisation de la faîtière d'affiliation (Instr. BCC 0011, art. 8 ; registre T273).
alter table engagement_signature add column if not exists accord_faitiere_ref text;
