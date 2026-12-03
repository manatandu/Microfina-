-- Liste rouge : organisme requérant d'une mise à l'index de la BCC ; crédit reçu en faveur d'une personne mise à l'index, à porter à la connaissance
-- de la personne et du requérant (Instr. BCC 13, art. 8 ; registre T283).
alter table liste_rouge add column requerant_institution boolean not null default false, add column requerant text;
alter table declaration_risque drop constraint if exists declaration_risque_type_evenement_check;
alter table declaration_risque add constraint declaration_risque_type_evenement_check
  check (type_evenement in ('octroi', 'remboursement', 'engagement', 'modification', 'passage_en_perte', 'radiation', 'prorogation', 'contentieux', 'fin_engagement',
                            'impaye', 'garantie', 'liberation_garantie', 'nantissement', 'liberation_nantissement', 'blocage_garantie', 'autorisation',
                            'annulation_remboursement', 'douteux', 'credit_recu_index'));
