-- Instr. BCC 52, art. 14 : la déclaration d'un compte au SRCC porte son RIB ; Instr. BCC 28, annexe, § 1 et 5 : le RIB commence par le code
-- établissement, cinq chiffres attribués par la Banque Centrale à chaque assujetti (complétés de 0 à gauche)
alter table institution add column code_etablissement text check (code_etablissement ~ '^[0-9]{1,5}$');
