-- Centrale des risques : échéances impayées et sûretés (Instr. BCC 05, art. 1er, 3e et 4e tirets ; annexe I, art. 3, 8° ; Instr. BCC 003, art. 6 ; registre T274).
alter table declaration_risque drop constraint if exists declaration_risque_type_evenement_check;
alter table declaration_risque add constraint declaration_risque_type_evenement_check
  check (type_evenement in ('octroi', 'remboursement', 'engagement', 'modification', 'passage_en_perte', 'radiation', 'prorogation', 'contentieux', 'fin_engagement',
                            'impaye', 'garantie', 'liberation_garantie', 'nantissement', 'liberation_nantissement', 'blocage_garantie'));
