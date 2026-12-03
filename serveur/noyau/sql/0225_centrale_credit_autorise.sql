-- Centrale des risques : crédit autorisé, déclaré au visa du service financier (Instr. BCC 05, annexe I, art. 3, 6° et art. 4, 2° ; registre T276).
alter table declaration_risque drop constraint if exists declaration_risque_type_evenement_check;
alter table declaration_risque add constraint declaration_risque_type_evenement_check
  check (type_evenement in ('octroi', 'remboursement', 'engagement', 'modification', 'passage_en_perte', 'radiation', 'prorogation', 'contentieux', 'fin_engagement',
                            'impaye', 'garantie', 'liberation_garantie', 'nantissement', 'liberation_nantissement', 'blocage_garantie', 'autorisation'));
