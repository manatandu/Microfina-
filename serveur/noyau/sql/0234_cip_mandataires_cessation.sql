-- Instr. BCC 52, art. 10 et 15 : création d'un mandataire et fin de mandat, décès d'un client personne physique, cessation d'activité ou liquidation
-- d'une personne morale, déclarés à la CIP/SRCC dans les 48 heures. Le décès et la cessation sont datés du jour où ils sont saisis.
alter table tiers add column cessation_le date, add column cessation_reference text, add column cessation_par bigint references utilisateur,
  add column cessation_saisie_le timestamptz, add column deces_saisi_le timestamptz;
-- Motif de départ de la résiliation (S48), ajouté à la liste de chaque institution qui ne l'a pas
insert into liste_reference (institution_id, liste, code, libelle)
  select i.id, 'motif_depart',
         (select coalesce(max(case when r.code ~ '^\d+$' then r.code::int end), 0) + 1 from liste_reference r where r.institution_id = i.id and r.liste = 'motif_depart')::text,
         'Cessation d''activité ou liquidation'
    from institution i
   where not exists (select 1 from liste_reference r where r.institution_id = i.id and r.liste = 'motif_depart' and r.libelle = 'Cessation d''activité ou liquidation');
alter table declaration_cip drop constraint if exists declaration_cip_type_evenement_check;
alter table declaration_cip add constraint declaration_cip_type_evenement_check
  check (type_evenement in ('ouverture_compte', 'cloture_compte', 'nouveau_client', 'modification_client', 'consultation_srcc', 'saisie_blocage',
                            'incident_paiement', 'regularisation_incident', 'interdiction_judiciaire', 'levee_interdiction_judiciaire',
                            'nouveau_mandataire', 'fin_mandat', 'deces_client', 'cessation_personne_morale'));
