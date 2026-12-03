-- Instr. BCC 65 du 23/11/2026, art. 8, al. 1 : les établissements de crédit transmettent aux BIC les informations au moins une fois par mois, dans les
-- quinze jours après la fin du mois concerné. Art. 10, al. 2 et 3 : les données corrigées d'une anomalie se transmettent à nouveau ; plusieurs
-- transmissions par mois et par bureau sont donc permises. Art. 37 : aucun BIC n'est privilégié, le bureau est noté à chaque transmission (registre T387).
create table transmission_bic (
  id              bigint generated always as identity primary key,
  institution_id  bigint not null references institution on delete restrict,
  mois            date not null check (extract(day from mois) = 1),
  bureau          text not null check (length(trim(bureau)) > 0),
  transmis_le     date not null,
  reference       text not null check (length(trim(reference)) > 0),
  saisi_par       bigint not null references utilisateur on delete restrict,
  saisi_le        timestamptz not null default now(),
  check (transmis_le >= (mois + interval '1 month')::date)
);
create index transmission_bic_mois on transmission_bic (institution_id, mois);
