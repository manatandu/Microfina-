-- Choix du porteur du 04/12/2026 (page « Choix à trancher »).
-- q04 : Instr. BCC 52, art. 24 et 25 : le client concerné par une infraction de blanchiment de capitaux et de financement du terrorisme et de la
-- prolifération se déclare à la CIP/SRLBC-FTP, sur une décision judiciaire notifiée (la déclaration de soupçon reste confidentielle : loi 22/068, art. 93).
create table infraction_blanchiment (
  id             bigint generated always as identity primary key,
  institution_id bigint not null references institution on delete restrict,
  tiers_id       bigint not null references tiers on delete restrict,
  decision_le    date not null,
  nature         text not null check (nature in ('poursuite', 'condamnation')),
  reference      text not null,
  notee_le       timestamptz not null default now(),
  notee_par      bigint references utilisateur on delete restrict
);
create index on infraction_blanchiment (tiers_id);
alter table declaration_cip drop constraint if exists declaration_cip_type_evenement_check;
alter table declaration_cip add constraint declaration_cip_type_evenement_check
  check (type_evenement in ('ouverture_compte', 'cloture_compte', 'nouveau_client', 'modification_client', 'consultation_srcc', 'saisie_blocage',
                            'incident_paiement', 'regularisation_incident', 'interdiction_judiciaire', 'levee_interdiction_judiciaire',
                            'nouveau_mandataire', 'fin_mandat', 'deces_client', 'cessation_personne_morale', 'personne_exposee', 'infraction_blanchiment'));
-- q20 : Instr. BCC 40, art. 14, al. 1 : au moins quatre jours calendaires pour lire le contrat avant le déblocage, sauf renouvellement
alter table credit add column contrat_remis_le date, add column contrat_remis_par bigint references utilisateur on delete restrict;
-- q33 : Instr. BCC 65, art. 16 : le nouveau consentement aux bureaux d'information sur le crédit d'un concours déjà en cours, lié à lui ; le compte
-- ordinaire débiteur n'a pas de demande de crédit
alter table consentement add column compte_id bigint references compte_depot on delete restrict;
create index consentement_compte on consentement (compte_id);
