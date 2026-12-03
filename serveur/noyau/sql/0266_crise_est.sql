-- Conformité F2, V023-1, V023-3, V023-4, V023-5 : crédit d'un client dont les activités sont touchées par la crise sécuritaire à l'Est (Instr. BCC 44,
-- modification n°2 du 08/04/2025, art. 2 à 5 et 14). Le crédit en souffrance se note : ses pénalités de retard sont annulées (art. 3, 1er tiret) et le
-- nombre de ses restructurations n'est plus limité (art. 4). Sans cette note, la prorogation reste unique (Instr. BCC 003, art. 5, al. 2) : la garde passe
-- de l'unicité de credit_prorogation à un déclencheur.
alter table credit
  add column crise_est_le  date,
  add column crise_est_par bigint references utilisateur on delete restrict,
  add constraint credit_crise_est_check check ((crise_est_le is null) = (crise_est_par is null));
alter table credit_prorogation drop constraint if exists credit_prorogation_credit_id_key;
create index if not exists credit_prorogation_credit on credit_prorogation (credit_id, date_prorogation, id);
create or replace function credit_prorogation_unique() returns trigger language plpgsql as $$
begin
  if exists (select 1 from credit_prorogation where credit_id = new.credit_id)
     and (select crise_est_le from credit where id = new.credit_id) is null then
    raise exception 'Ce crédit a déjà été prorogé : la prorogation n''est autorisée qu''une seule fois (Instr. BCC 003, art. 5, al. 2).';
  end if;
  return new;
end $$;
drop trigger if exists credit_prorogation_unique on credit_prorogation;
create trigger credit_prorogation_unique before insert on credit_prorogation for each row execute function credit_prorogation_unique();
