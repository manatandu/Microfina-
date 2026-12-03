-- Engagement par signature d'une personne apparentée (société de microfinance, entreprise de microcrédit) : référence de l'approbation préalable
-- du Conseil d'administration (Instr. BCC 51, art. 2 et 8)
alter table engagement_signature add column if not exists accord_conseil_ref text;
