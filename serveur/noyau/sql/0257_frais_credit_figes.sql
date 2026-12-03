-- V019-1 : le TEG se calcule au plus tard à la signature du contrat, sur la base des éléments connus et certains à cette date (Instr. BCC 38, art. 3,
-- al. 2 ; art. 4). Les lignes de frais du produit sont figées sur le crédit à sa mise en place : le déblocage, l'écriture et le contrat les reprennent,
-- même si le produit change ensuite (registre T351).
alter table credit add column if not exists frais_detail jsonb not null default '[]';
-- Reprise : les crédits déjà nés prennent les lignes actuelles de leur produit, montants calculés comme simulation_credit.charge
update credit c set frais_detail = coalesce((
  select jsonb_agg(jsonb_build_object('libelle', f.type_frais, 'compte', f.compte,
                   'montant', case when f.nature = 'Montant' then round(f.valeur * 100) else round(c.montant * f.valeur / 100) end::bigint) order by f.id)
  from produit_credit_frais f where f.produit_id = c.produit_id), '[]')
where c.frais_detail = '[]';
