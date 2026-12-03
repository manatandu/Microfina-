-- Autorisations de paiement pendant le gel des avoirs. Loi 22/068, art. 169, réécrit par la loi 25/048 : le Ministre ayant les finances dans ses
-- attributions autorise le paiement ou la restitution à un tiers titulaire d'un droit acquis avant le gel (al. 1), ou un paiement dû par un contrat
-- conclu avant l'inscription (al. 2). Art. 170 : le Comité national de mise en œuvre des sanctions financières ciblées autorise une somme mensuelle.
-- Le gel reste en vigueur (art. 160) : seul le débit qui tient dans le reste d'une autorisation passe ; chaque usage est gardé avec son écriture.
create table autorisation_gel (
  id bigint generated always as identity primary key,
  gel_id bigint not null references gel_avoirs on delete restrict,
  fondement text not null check (fondement in ('art169_al1', 'art169_al2', 'art170')),
  reference text not null,
  decide_le date not null,
  montant bigint not null check (montant > 0),
  devise char(3) not null,
  beneficiaire text,
  saisi_par bigint not null references utilisateur on delete restrict,
  saisi_le timestamptz not null default now(),
  fin_le date,
  check (fondement = 'art170' or beneficiaire is not null)
);
create index autorisation_gel_gel on autorisation_gel (gel_id);
create table autorisation_gel_usage (
  id bigint generated always as identity primary key,
  autorisation_id bigint not null references autorisation_gel on delete restrict,
  ecriture_id bigint not null references ecriture on delete restrict,
  montant bigint not null check (montant > 0),
  jour date not null
);
create index autorisation_gel_usage_autorisation on autorisation_gel_usage (autorisation_id, jour);
