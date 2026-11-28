-- Instr. BCC 008, art. 66 : séparation des tâches incompatibles (manipulation des valeurs, enregistrement, autorisation, vérification) ; art. 17, 18
-- et 22 : contrôle de deuxième niveau en trois fonctions séparées, sans fonction opérationnelle. Demande du porteur du 28/11/2026 (registre T271).
-- Les profils de départ, reconnus par leur code, sont remis à ces règles ; les profils créés par l'institution ne changent pas.
delete from profil_droit pd using profil p where pd.profil_id = p.id and (
     (p.code = 'comptable' and pd.droit_code in ('S113', 'S114', 'S57', 'S90'))
  or (p.code = 'chef_agence' and pd.droit_code in ('S114', 'S87', 'S90', 'S37', 'S46', 'S82', 'SC01'))
  or (p.code = 'agent_credit' and pd.droit_code in ('S87', 'S88', 'S90')));
insert into profil_droit (profil_id, droit_code)
  select p.id, d.droit from profil p cross join unnest(array['S57', 'S90', 'S91', 'S92', 'S93']) as d(droit)
  where p.code = 'chef_comptable' and not p.supprime
  on conflict do nothing;
insert into profil (institution_id, code, nom)
  select i.id, n.code, n.nom from institution i
  cross join (values ('controle_permanent', 'CONTRÔLE PERMANENT'), ('conformite', 'CONFORMITÉ'), ('gestion_risques', 'GESTION DES RISQUES')) as n(code, nom)
  where not exists (select 1 from profil p where p.institution_id = i.id and p.code = n.code)
    and not exists (select 1 from profil p where p.institution_id = i.id and lower(p.nom) = lower(n.nom) and not p.supprime);
insert into profil_droit (profil_id, droit_code)
  select p.id, d.droit from profil p cross join unnest(array['S13', 'SP01', 'S43', 'S51', 'SC04', 'S68', 'S72', 'S83', 'S91', 'S92', 'S93', 'S101', 'S112', 'S115', 'S118', 'S120', 'S121', 'S122', 'S123', 'S126', 'S140', 'SA02']) as d(droit)
  where p.code = 'controle_permanent' on conflict do nothing;
insert into profil_droit (profil_id, droit_code)
  select p.id, d.droit from profil p cross join unnest(array['SC01', 'S13', 'S43', 'S51', 'SC04', 'S72', 'S83']) as d(droit)
  where p.code = 'conformite' on conflict do nothing;
insert into profil_droit (profil_id, droit_code)
  select p.id, d.droit from profil p cross join unnest(array['S43', 'S51', 'S68', 'S72', 'S92', 'S93', 'S101', 'S121', 'S122', 'S123']) as d(droit)
  where p.code = 'gestion_risques' on conflict do nothing;
