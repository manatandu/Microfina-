-- Instr. BCC 008 (relecture intégrale du 28/11/2026, registre T272) :
-- art. 26, 33 et 56 : les fonctions de contrôle accèdent aux données (tous les écrans de lecture, dont la trésorerie et le journal de sécurité) ;
-- art. 43 et 49 : la gestion des risques reçoit l'alerte des dépassements et suit leur traitement (Incidents et dépassements, SC06).
insert into profil_droit (profil_id, droit_code)
  select p.id, d.droit from profil p cross join unnest(array['S143', 'SA01']) as d(droit)
  where p.code in ('auditeur', 'controle_permanent', 'conformite', 'gestion_risques') and not p.supprime
  on conflict do nothing;
insert into profil_droit (profil_id, droit_code)
  select p.id, d.droit from profil p cross join unnest(array['S13', 'SP01', 'S43', 'S51', 'SC04', 'S68', 'S72', 'S83', 'S91', 'S92', 'S93', 'S101', 'S112', 'S115', 'S118', 'S120', 'S121', 'S122', 'S123', 'S126', 'S140', 'SA02', 'S143', 'SA01']) as d(droit)
  where p.code in ('conformite', 'gestion_risques') and not p.supprime
  on conflict do nothing;
insert into profil_droit (profil_id, droit_code)
  select p.id, 'SC06' from profil p where p.code = 'gestion_risques' and not p.supprime
  on conflict do nothing;
