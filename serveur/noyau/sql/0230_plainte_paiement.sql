-- Loi 18/019, art. 45, al. 2 et art. 46 : la réclamation d'une opération de paiement non autorisée ou mal exécutée appelle, dans les trente jours
-- calendaires de sa réception, le rétablissement du compte ou le refus de rembourser. Nouvelle nature de plainte.
alter table plainte drop constraint if exists plainte_nature_check;
alter table plainte add constraint plainte_nature_check
  check (nature in ('depot', 'retrait', 'credit', 'gestion_compte', 'frais', 'accueil', 'autre', 'paiement'));
