-- V048-2 : mise en jeu d'un engagement par signature, la part que ni la garantie ni le compte épargne ne couvrent devient une créance au compte 3900
-- (PCCI, compte 39 : « des créances douteuses, non payées à l'échéance sur engagements par signature » ; crédité « du montant remboursé »).
alter table engagement_signature
  add column if not exists creance            bigint not null default 0 check (creance >= 0),
  add column if not exists creance_remboursee bigint not null default 0;
alter table engagement_signature drop constraint if exists engagement_signature_creance_remboursee;
alter table engagement_signature add constraint engagement_signature_creance_remboursee check (creance_remboursee between 0 and creance);
