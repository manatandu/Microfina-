-- Instr. BCC 65 du 23/11/2026, art. 21 : la réclamation sur des informations transmises à un bureau d'information sur le crédit peut se déposer auprès
-- du fournisseur d'informations, qui en délivre un accusé de réception ; art. 22 : il la transmet au BIC concerné dans les cinq jours ouvrables de sa
-- réception, par tout moyen laissant trace écrite. Nouvelle nature de plainte et bureau concerné (registre T388).
alter table plainte drop constraint if exists plainte_nature_check;
alter table plainte add constraint plainte_nature_check
  check (nature in ('depot', 'retrait', 'credit', 'gestion_compte', 'frais', 'accueil', 'autre', 'paiement', 'bic'));
alter table plainte add column bureau text;
alter table plainte add constraint plainte_bic_bureau check (nature <> 'bic' or length(trim(coalesce(bureau, ''))) > 0);
