-- V014-7 : Instr. BCC 28, annexe, § 1 (ordre 2) et § 6 : code agence de cinq chiffres, attribué par l'institution à chacune de ses agences et
-- communiqué à la BCC. Tenu à côté du Code de Microfina++ (texte libre, figé par les numéros des clients, S15) ; vide tant qu'il n'est pas attribué.
alter table agence add column if not exists code_rib text not null default '' check (code_rib = '' or code_rib ~ '^[0-9]{5}$');
create unique index if not exists agence_code_rib on agence (institution_id, code_rib) where code_rib <> '' and not supprime;
-- V014-2, V014-3 : Instr. BCC 28, annexe, § 1 (ordre 3) et § 7 : numéro de compte de onze chiffres, complété de 0 à gauche, attribué à l'ouverture
-- du compte. Tiré de l'identifiant du compte ; une reprise peut en écrire un autre. Le numéro de Microfina++ (S17) ne change pas.
alter table compte_depot add column if not exists numero_rib text;
update compte_depot set numero_rib = lpad(id::text, 11, '0') where numero_rib is null;
alter table compte_depot alter column numero_rib set not null;
alter table compte_depot add constraint compte_depot_numero_rib_format check (numero_rib ~ '^[0-9]{11}$');
create unique index if not exists compte_depot_numero_rib on compte_depot (institution_id, numero_rib);
create or replace function compte_depot_numero_rib() returns trigger language plpgsql as $$
begin
  new.numero_rib := coalesce(new.numero_rib, lpad(new.id::text, 11, '0'));
  return new;
end $$;
drop trigger if exists compte_depot_numero_rib on compte_depot;
create trigger compte_depot_numero_rib before insert on compte_depot for each row execute function compte_depot_numero_rib();
