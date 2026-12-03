-- Conformité G1, V054-1 et V054-4 : les conditions de pénalité du contrat sont figées sur le crédit à sa mise en place (Code civil, livre III, art. 33,
-- al. 2 : les conventions « ne peuvent être révoquées que de leur consentement mutuel » ; art. 50 : la somme stipulée, « ni plus forte ni moindre »).
-- La modification d'un produit ne vaut plus que pour les crédits établis ensuite. Les crédits existants prennent la valeur actuelle de leur produit
-- (registre T380).
alter table credit add column penalite_retard numeric(9,4),
                   add column penalite_anticipation numeric(9,4) check (penalite_anticipation between 0 and 50),
                   add column interet_anticipation boolean;
update credit c set penalite_retard = p.penalite_retard, penalite_anticipation = p.penalite_anticipation, interet_anticipation = p.interet_anticipation
  from produit_credit p where p.id = c.produit_id;
alter table credit alter column penalite_retard set not null, alter column penalite_anticipation set not null, alter column interet_anticipation set not null;
