-- Conformité F1, V038-4 (reprise) : l'audit interne « accède, pour les besoins de sa mission, aux archives, dossiers et données » (Instr. BCC 008,
-- art. 56). Le texte ne limite pas cet accès à une liste d'écrans : le profil auditeur reçoit les écrans de toutes les lectures reliées à un droit
-- (droits.LECTURES_ADMIN), hors gestion des accès (S03 à S07, Instr. BCC 008, art. 16) ; il n'y écrit rien (droits.LECTURES_AUDIT ; registres T209, T372).
insert into profil_droit (profil_id, droit_code)
  select p.id, d.droit from profil p
  cross join unnest(array['S09', 'S100', 'S101', 'S105', 'S106', 'S107', 'S108', 'S109', 'S110', 'S111', 'S112', 'S113', 'S114', 'S115', 'S116', 'S117',
                          'S118', 'S119', 'S12', 'S120', 'S121', 'S122', 'S123', 'S124', 'S125', 'S127', 'S128', 'S13', 'S132', 'S133', 'S134', 'S135',
                          'S137', 'S138', 'S139', 'S140', 'S142', 'S143', 'S21', 'S30', 'S32', 'S33', 'S37', 'S40', 'S43', 'S44', 'S46', 'S47',
                          'S48', 'S49', 'S51', 'S52', 'S53', 'S54', 'S55', 'S56', 'S57', 'S59', 'S60', 'S61', 'S62', 'S63', 'S64', 'S65',
                          'S66', 'S67', 'S68', 'S69', 'S70', 'S71', 'S72', 'S73', 'S74', 'S75', 'S76', 'S77', 'S78', 'S79', 'S80', 'S81',
                          'S82', 'S83', 'S84', 'S85', 'S86', 'S87', 'S88', 'S89', 'S90', 'S91', 'S92', 'S93', 'S94', 'S95', 'S96', 'S97',
                          'S98', 'S99', 'SA01', 'SA02', 'SC01', 'SC02', 'SC03', 'SC04', 'SC06', 'SE01', 'SE02', 'SE03', 'SF01', 'SL01', 'SN01']) as d(droit)
  where p.code = 'auditeur' and not p.supprime
  on conflict do nothing;
