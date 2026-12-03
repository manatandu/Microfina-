-- Loi 18/019, art. 3, 17° et 19°, art. 79, 1° et 2° ; Instr. BCC 52, art. 10, 11, 17, 18 et 20 : l'incident de paiement s'enregistre dans les livres
-- au plus tard le deuxième jour ouvré, avec le client, le compte, l'instrument et le motif ; le donneur d'ordre en est informé dans les deux jours ouvrables,
-- par lettre ou tout moyen laissant trace ; l'incident et sa régularisation se déclarent à la CIP.
alter table incident
  add column tiers_id bigint references tiers on delete restrict,
  add column compte_id bigint references compte_depot on delete restrict,
  add column instrument text check (instrument in ('ordre_virement', 'avis_prelevement')),
  add column instrument_reference text,
  add column motif text check (motif in ('violation_interdiction', 'utilisation_frauduleuse', 'instrument_irregulier')),
  add column constate_le date,
  add column donneur_informe_le date,
  add column donneur_informe_moyen text;
alter table incident drop constraint if exists incident_type_check;
alter table incident add constraint incident_type_check check (type in ('depassement_limite', 'incident_operationnel', 'deficit_tresorerie', 'incident_paiement'));
alter table incident add constraint incident_paiement_complet check (type <> 'incident_paiement' or (tiers_id is not null and compte_id is not null
  and instrument is not null and instrument_reference is not null and motif is not null and constate_le is not null));
create index on incident (compte_id);
alter table declaration_cip drop constraint if exists declaration_cip_type_evenement_check;
alter table declaration_cip add constraint declaration_cip_type_evenement_check
  check (type_evenement in ('ouverture_compte', 'cloture_compte', 'nouveau_client', 'modification_client', 'consultation_srcc', 'saisie_blocage',
                            'incident_paiement', 'regularisation_incident'));
