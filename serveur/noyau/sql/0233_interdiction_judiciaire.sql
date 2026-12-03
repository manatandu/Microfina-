-- Loi 18/019, art. 89 à 92 ; Instr. BCC 52, art. 10 : l'interdiction judiciaire d'émettre ou de se faire délivrer un instrument de paiement, notée sur
-- la fiche du membre avec la date du prononcé, la durée (deux à cinq ans, art. 91) et la référence de la décision ; sa mainlevée, datée et référencée.
-- Elle et sa levée se déclarent à la CIP.
create table interdiction_judiciaire (
  id                  bigint generated always as identity primary key,
  institution_id      bigint not null references institution on delete restrict,
  tiers_id            bigint not null references tiers on delete restrict,
  prononcee_le        date not null,
  duree_ans           smallint not null check (duree_ans between 2 and 5),
  reference           text not null,
  notee_le            timestamptz not null default now(),
  notee_par           bigint references utilisateur on delete restrict,
  mainlevee_le        date,
  mainlevee_reference text,
  mainlevee_par       bigint references utilisateur on delete restrict,
  mainlevee_notee_le  timestamptz,
  check (mainlevee_le is null or mainlevee_reference is not null and mainlevee_le >= prononcee_le)
);
create index on interdiction_judiciaire (tiers_id);
alter table declaration_cip drop constraint if exists declaration_cip_type_evenement_check;
alter table declaration_cip add constraint declaration_cip_type_evenement_check
  check (type_evenement in ('ouverture_compte', 'cloture_compte', 'nouveau_client', 'modification_client', 'consultation_srcc', 'saisie_blocage',
                            'incident_paiement', 'regularisation_incident', 'interdiction_judiciaire', 'levee_interdiction_judiciaire'));
