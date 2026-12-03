-- V018-1 : l'ouverture de compte est gratuite sans condition (Instr. BCC 37, art. 2 et 3 ; annexe, point 1). À l'adhésion, seuls la part sociale et
-- le droit d'adhésion d'une coopérative se perçoivent (loi 002/2002, art. 22, 2° et 5°) : plus de frais d'adhésion au fondement « autorisation de la BCC ».
-- not valid : les frais anciens restent lisibles, mais ne s'encaissent plus (frais.frais_lies) ; registre T350.
alter table frais add constraint frais_adhesion_gratuite check (type_operation <> 'ADHESION' or fondement is distinct from 'autorisation_bcc') not valid;
