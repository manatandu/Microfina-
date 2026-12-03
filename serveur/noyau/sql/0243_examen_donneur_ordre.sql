-- Rapport confidentiel de l'examen renforcé : identité du donneur d'ordre (loi 22/068, art. 54, al. 3 ; Instr. BCC 15 bis, art. 7) ;
-- vide quand le titulaire opère lui-même.
alter table examen_renforce add column donneur_ordre text;
