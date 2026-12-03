-- Loi 18/019, art. 78, al. 3, 2° et 3° : les saisies, blocages ou autres mesures conservatoires opérés sur un compte, et les avis à tiers détenteur,
-- sont déclarés immédiatement à la Banque Centrale. Ils se notent avec les déclarations à la CIP : date et référence.
alter table declaration_cip drop constraint if exists declaration_cip_type_evenement_check;
alter table declaration_cip add constraint declaration_cip_type_evenement_check
  check (type_evenement in ('ouverture_compte', 'cloture_compte', 'nouveau_client', 'modification_client', 'consultation_srcc', 'saisie_blocage'));
