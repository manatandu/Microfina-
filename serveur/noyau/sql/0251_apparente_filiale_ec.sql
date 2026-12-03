-- Lien « Filiale ou participation, établissement de crédit » : pour une société de microfinance ou une entreprise de microcrédit, ces apparentés sont
-- hors du plafond de 20 % des fonds propres réglementaires (Instr. BCC 51, art. 2 et 13, al. 2)
alter table tiers drop constraint if exists tiers_apparente_check;
alter table tiers add constraint tiers_apparente_check
  check (apparente in ('actionnaire', 'administrateur', 'dirigeant', 'personnel', 'famille', 'societe_liee', 'contrat', 'filiale_ec'));
