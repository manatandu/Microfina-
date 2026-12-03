-- Engagement par signature : consultation de la Centrale des risques avant l'octroi (Instr. BCC 05, annexe I, art. 4, 1° et art. 13 ; registre T275).
alter table engagement_signature add column if not exists consultation_cr_le date, add column if not exists consultation_cr_ref text;
