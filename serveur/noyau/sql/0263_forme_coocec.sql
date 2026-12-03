-- V030-2 : l'assujetti d'une faîtière est une COOPEC ou une COOCEC affiliée (Instr. BCC 0011, art. 1er, 1°) ; la faîtière ne prête qu'à eux (art. 18).
-- La forme juridique « COOCEC » rejoint la liste des formes des personnes morales, sur le modèle de 0168 (registre T368).
insert into liste_reference (institution_id, liste, code, libelle)
select i.id, 'forme_juridique',
       (coalesce((select max(case when r.code ~ '^\d+$' then r.code::int end) from liste_reference r where r.institution_id = i.id and r.liste = 'forme_juridique'), 0)
        + v.rang)::text, v.libelle
from institution i
cross join (values (1, 'Coopérative centrale d''épargne et de crédit (COOCEC)')) as v(rang, libelle)
where exists (select 1 from liste_reference r where r.institution_id = i.id and r.liste = 'forme_juridique')
  and not exists (select 1 from liste_reference r where r.institution_id = i.id and r.liste = 'forme_juridique' and r.libelle = v.libelle);
