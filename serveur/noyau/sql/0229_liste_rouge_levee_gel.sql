-- Liste rouge : décision de levée de la BCC (Instr. BCC 13, art. 11, al. 1 ; registre T284) ; plan de remboursement ou arrangement conclu entre parties,
-- qui gèle l'exécution de la mise à l'index pendant trois mois (art. 11, al. 3 ; registre T285).
alter table liste_rouge add column levee_reference text, add column levee_le date, add column plan_conclu_le date;
