-- Conformité F1, V038-4 : l'audit interne « accède, pour les besoins de sa mission, aux archives, dossiers et données » (Instr. BCC 008, art. 56 ;
-- Instr. BCC 15, art. 81 ; loi 22/068, art. 44, 4°). Le profil auditeur lit les dossiers de crédit, les incidents, les normes, les plaintes, les provisions,
-- les engagements par signature, les crédits litigieux, le relevé et la conformité ; il n'y écrit rien (droits.LECTURES_AUDIT ; registres T209, T372).
insert into profil_droit (profil_id, droit_code)
  select p.id, d.droit from profil p
  cross join unnest(array['S86', 'S87', 'S88', 'S89', 'SC06', 'SN01', 'SC03', 'S99', 'S100', 'SL01', 'S64', 'SC01']) as d(droit)
  where p.code = 'auditeur' and not p.supprime
  on conflict do nothing;
