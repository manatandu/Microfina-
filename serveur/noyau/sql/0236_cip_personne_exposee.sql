-- Instr. BCC 52, art. 26 : la liste des clients personnes politiquement exposées (loi 22/068) déclarée à la CIP, sous-registre pour la lutte contre
-- le blanchiment (art. 5). Liste complète des événements notés (reprend 0234 et ajoute personne_exposee)
alter table declaration_cip drop constraint if exists declaration_cip_type_evenement_check;
alter table declaration_cip add constraint declaration_cip_type_evenement_check
  check (type_evenement in ('ouverture_compte', 'cloture_compte', 'nouveau_client', 'modification_client', 'consultation_srcc', 'saisie_blocage',
                            'incident_paiement', 'regularisation_incident', 'interdiction_judiciaire', 'levee_interdiction_judiciaire',
                            'nouveau_mandataire', 'fin_mandat', 'deces_client', 'cessation_personne_morale', 'personne_exposee'));
