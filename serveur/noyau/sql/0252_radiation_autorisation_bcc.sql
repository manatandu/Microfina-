-- Conformité C3 (V024-9) : la radiation du crédit d'une personne apparentée porte la référence de l'autorisation préalable de la Banque Centrale du Congo
-- (Instr. BCC 51, art. 2 et 14 ; registre T335)
alter table provision_credit add column if not exists autorisation_bcc_ref text;
