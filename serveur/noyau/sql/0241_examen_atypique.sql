-- Opération conclue atypique : examen renforcé (Instr. BCC 15, art. 61, al. 3, et art. 63) et rapport écrit (art. 62).
-- Origine et destination des fonds, objet de l'opération et acteurs économiques. Les trois premiers sont exigés pour toute nouvelle conclusion « atypique ».
alter table analyse_atypique add column origine_fonds text, add column destination_fonds text, add column objet text, add column acteurs text;
alter table analyse_atypique add constraint analyse_atypique_examen_renforce
  check (conclusion <> 'atypique' or (origine_fonds is not null and destination_fonds is not null and objet is not null)) not valid;
