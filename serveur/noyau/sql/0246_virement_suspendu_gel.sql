-- Loi 22/068, art. 163 (non modifié par la loi 25/048) : l'ordre d'un client de virer des fonds au profit d'une personne gelée est suspendu et le
-- CONASAFIC informé sans délai ; les fonds dont le virement est suspendu sont gelés (al. 1 et 2). L'ordre reçu d'une personne gelée au profit d'un
-- client est suspendu, le requérant et la CENAREF informés ; les fonds restent gelés sauf décision de l'autorité judiciaire compétente (al. 3 et 4).
alter table operation_comptable drop constraint if exists operation_comptable_statut_check;
alter table operation_comptable add constraint operation_comptable_statut_check
  check (statut in ('brouillon', 'saisie', 'visee', 'validee', 'comptabilisee', 'payee', 'refusee', 'suspendue'));
alter table operation_banque drop constraint if exists operation_banque_statut_check;
alter table operation_banque add constraint operation_banque_statut_check check (statut in ('saisie', 'visee', 'validee', 'comptabilisee', 'refusee', 'suspendue'));
alter table operation_comptable add column gel_motif text, add column gel_informe_le date, add column gel_reference_information text,
  add column gel_decision_judiciaire text, add column gel_blocage_id bigint references blocage on delete restrict,
  add column gel_execute_le date, add column gel_execute_par bigint references utilisateur on delete restrict;
alter table operation_banque add column gel_motif text, add column gel_informe_le date, add column gel_reference_information text,
  add column gel_decision_judiciaire text, add column gel_blocage_id bigint references blocage on delete restrict,
  add column gel_execute_le date, add column gel_execute_par bigint references utilisateur on delete restrict;
