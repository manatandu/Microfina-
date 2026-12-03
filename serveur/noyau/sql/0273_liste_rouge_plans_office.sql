-- Liste rouge, reprise après relecture (registres T389 et T390).
-- Chaque plan de remboursement ou arrangement conclu entre parties gèle trois mois l'exécution de la mise à l'index (Instr. BCC 13, art. 11, al. 3) :
-- tous les plans notés se gardent, un nouveau plan n'efface pas le gel du précédent. Les plans déjà notés sont repris.
create table liste_rouge_plan (
  id              bigint generated always as identity primary key,
  liste_rouge_id  bigint not null references liste_rouge on delete restrict,
  conclu_le       date not null,
  note_le         date not null,
  note_par        bigint references utilisateur on delete restrict
);
create index on liste_rouge_plan (liste_rouge_id);
insert into liste_rouge_plan (liste_rouge_id, conclu_le, note_le) select id, plan_conclu_le, plan_conclu_le from liste_rouge where plan_conclu_le is not null;
-- La BCC met à l'index d'office ou à la demande d'un établissement (Instr. BCC 13, art. 1er, a) : une mise à l'index d'office n'a pas de requérant
-- à informer (art. 8). Reprise : une inscription BCC antérieure sans requérant noté est tenue pour d'office.
alter table liste_rouge add column bcc_office boolean not null default false;
update liste_rouge set bcc_office = true where reference_bcc is not null and not requerant_institution and requerant is null;
