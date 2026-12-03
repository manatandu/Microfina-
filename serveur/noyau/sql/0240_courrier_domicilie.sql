-- Vigilance renforcée à l'égard des personnes dont le courrier est domicilié chez un tiers, dans une boîte postale, aux guichets d'un établissement de crédit
-- (Instr. BCC 15, art. 39). La boîte postale a déjà son champ (bp) ; les deux autres cas se notent ici, vides par défaut.
alter table tiers add column courrier_domicilie text check (courrier_domicilie in ('chez_tiers', 'guichet_etablissement'));
