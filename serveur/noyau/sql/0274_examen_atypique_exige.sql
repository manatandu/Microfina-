-- Registre T300 : l'examen renforcé (Instr. BCC 15, art. 61, al. 3, et art. 63) n'est exigé que des analyses enregistrées depuis 0241.
-- La contrainte « not valid » de 0241 restait contrôlée à chaque mise à jour : une analyse conclue atypique avant 0241, sans examen, ne pouvait plus
-- recevoir sa déclaration à la CENAREF (art. 36, 4e tiret : « une identification et une déclaration rapides »). Les lignes déjà enregistrées valent false.
alter table analyse_atypique add column examen_exige boolean not null default false;
alter table analyse_atypique alter column examen_exige set default true;
alter table analyse_atypique drop constraint analyse_atypique_examen_renforce;
alter table analyse_atypique add constraint analyse_atypique_examen_renforce
  check (not examen_exige or conclusion <> 'atypique' or (origine_fonds is not null and destination_fonds is not null and objet is not null));
