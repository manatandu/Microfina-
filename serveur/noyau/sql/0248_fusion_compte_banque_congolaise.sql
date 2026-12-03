-- Instr. BCC 002, art. 15 : crédits à la clientèle après déduction des dépôts de garantie assortis d'une convention de fusion de compte en cas d'impayés ;
-- banques et institutions financières congolaises pondérées à 25 %. Registre T318.
alter table garantie add column if not exists fusion_compte boolean not null default false;
alter table banque add column if not exists congolaise boolean not null default true;
