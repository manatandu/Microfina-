-- Engagement par signature au-delà du plafond par client : référence de l'accord préalable de la BCC, comme à l'approbation d'un crédit
-- (Instr. BCC 002, art. 28, al. 2 ; registre S100-5, T321)
alter table engagement_signature add column if not exists accord_bcc_ref text;
