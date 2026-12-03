-- Centrale des risques : crédit douteux déclaré à la BCC dès le 31e jour de retard (Instr. BCC 13, art. 2 a ; Instr. BCC 003, art. 7 ; registre T281).
alter table declaration_risque drop constraint if exists declaration_risque_type_evenement_check;
alter table declaration_risque add constraint declaration_risque_type_evenement_check
  check (type_evenement in ('octroi', 'remboursement', 'engagement', 'modification', 'passage_en_perte', 'radiation', 'prorogation', 'contentieux', 'fin_engagement',
                            'impaye', 'garantie', 'liberation_garantie', 'nantissement', 'liberation_nantissement', 'blocage_garantie', 'autorisation',
                            'annulation_remboursement', 'douteux'));
