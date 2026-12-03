-- Déclaration de soupçon d'une opération qui doit encore être exécutée (loi 22/068, art. 94 ; Instr. BCC 15, art. 94) :
-- la déclaration indique alors le délai dans lequel l'opération doit être exécutée.
alter table declaration_soupcon drop constraint declaration_soupcon_nature_check;
alter table declaration_soupcon add constraint declaration_soupcon_nature_check check (nature in ('operation', 'a_executer', 'tentative'));
alter table declaration_soupcon add constraint declaration_soupcon_delai_check check (nature <> 'a_executer' or coalesce(delai, '') <> '');
