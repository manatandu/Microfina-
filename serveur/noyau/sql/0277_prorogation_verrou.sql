-- Conformité F2, V023-4 : la garde de la prorogation unique (Instr. BCC 003, art. 5, al. 2 : « La prorogation d'un crédit n'est autorisée qu'une
-- seule fois. ») verrouille la ligne du crédit avant son contrôle. Deux prorogations simultanées d'un même crédit : la seconde attend la première
-- et la voit. Le crédit noté « crise sécuritaire à l'Est » reste sans limite (Instr. BCC 44, art. 4).
create or replace function credit_prorogation_unique() returns trigger language plpgsql as $$
begin
  perform 1 from credit where id = new.credit_id for update;
  if exists (select 1 from credit_prorogation where credit_id = new.credit_id)
     and (select crise_est_le from credit where id = new.credit_id) is null then
    raise exception 'Ce crédit a déjà été prorogé : la prorogation n''est autorisée qu''une seule fois (Instr. BCC 003, art. 5, al. 2).';
  end if;
  return new;
end $$;
