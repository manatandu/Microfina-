-- Copie de la pièce d'identité et du pouvoir de représentation de chaque représentant (dirigeant, signataire, membre d'un groupe, représentant légal d'un mineur) :
-- Instr. BCC 15, art. 12, al. 2 (« dont il est pris copie ainsi que, le cas échéant, du pouvoir de représentation »), art. 16, al. 2 et art. 29 ;
-- loi 22/068, art. 33, al. 2. Les lignes enregistrées avant restent telles quelles (registre T45).
alter table representant add column copie_piece text, add column copie_pouvoir text;
-- Représentant légal d'un mineur (Code de la famille, art. 221 ; Instr. BCC 15, art. 12, al. 2), gardé comme les autres représentants
alter table representant drop constraint representant_role_check;
alter table representant add constraint representant_role_check check (role in ('dirigeant', 'signataire', 'membre', 'representant_legal'));
