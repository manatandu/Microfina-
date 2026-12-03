-- Centrale des risques : annulation d'un remboursement déjà déclaré, déclaration de modification (Instr. BCC 05, annexe I, art. 7, al. 1 ; registre T278).
alter table declaration_risque drop constraint if exists declaration_risque_type_evenement_check;
alter table declaration_risque add constraint declaration_risque_type_evenement_check
  check (type_evenement in ('octroi', 'remboursement', 'engagement', 'modification', 'passage_en_perte', 'radiation', 'prorogation', 'contentieux', 'fin_engagement',
                            'impaye', 'garantie', 'liberation_garantie', 'nantissement', 'liberation_nantissement', 'blocage_garantie', 'autorisation',
                            'annulation_remboursement'));
