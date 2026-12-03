-- Instr. BCC 15, art. 9, al. 1, 2e tiret, art. 12, al. 2, art. 29 et art. 61, al. 3 ; loi 22/068, art. 32 modifié par la loi 25/048 : celui qui verse
-- des espèces pour le titulaire (dépôt, remboursement de crédit) est identifié comme un client, avec la copie de sa pièce, quand l'opération passe
-- par l'examen renforcé. Mêmes mentions d'identité que le mandataire d'une procuration (0137_procurations.sql).
create table remettant (
  id              bigint generated always as identity primary key,
  operation_id    bigint not null unique references operation on delete restrict,
  nom             text not null,
  postnom         text,
  prenom          text,
  date_naissance  date,
  lieu_naissance  text,
  piece_type      text not null,
  piece_numero    text not null,
  piece_delivree_le date,
  piece_lieu      text,
  piece_autorite  text,
  piece_validite  date,
  piece_pays      text,
  pays            text,
  province        text,
  ville           text,
  commune         text,
  quartier        text,
  rue             text,
  numero_rue      text,
  adresse         text,
  copie_piece     text not null,
  saisi_par       bigint references utilisateur on delete restrict,
  saisi_le        timestamptz not null default now()
);
-- L'examen renforcé d'un déblocage ou d'un remboursement de crédit en espèces (conformite.TYPES) n'entrait pas en base : la liste des types les reçoit.
alter table examen_renforce drop constraint if exists examen_renforce_type_operation_check;
alter table examen_renforce add constraint examen_renforce_type_operation_check
  check (type_operation in ('depot', 'retrait', 'adhesion', 'achat_parts', 'retrait_parts', 'deblocage_credit', 'remboursement_credit'));
