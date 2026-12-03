-- V045-2 : cessation d'activité, la durée des opérations de liquidation est comptée pour un seul exercice, sous réserve de situations annuelles
-- provisoires (PCCI, annexé à l'Instr. BCC 006, § 2.2, al. 1 ; § 4.3.1, al. 2 : la durée d'un exercice de cessation en cours d'année est précisée).
alter table institution
  add column if not exists cessation_le       date,
  add column if not exists fin_liquidation_le date;
