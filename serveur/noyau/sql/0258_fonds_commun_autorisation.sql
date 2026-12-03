-- V021-8 : le fonds de solidarité mis en commun, retenu et jamais rendu, n'est ni un frais ni une commission de la liste de l'Instr. BCC 40, art. 8 ;
-- il exige l'autorisation préalable de la BCC (Instr. BCC 40, art. 12, al. 1), dont le produit garde la référence (registre T356).
-- not valid : un produit ancien sans référence reste lisible ; il ne s'enregistre plus sans elle.
alter table produit_credit add column if not exists solidarite_autorisation_bcc text;
alter table produit_credit add constraint produit_credit_solidarite_autorisation check (solidarite_destination is distinct from 'commun'
    or coalesce(solidarite_valeur, 0) = 0 or coalesce(solidarite_autorisation_bcc, '') <> '') not valid;
