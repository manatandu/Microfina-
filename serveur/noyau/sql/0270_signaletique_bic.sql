-- Instr. BCC 65 du 23/11/2026, art. 3 (données signalétiques) et art. 5, 1er tiret : personne physique, « lorsqu'il existe, le numéro d'identification
-- national » ; personne morale, « le numéro d'identification nationale et le numéro d'impôt ». La colonne id_nat existait sans être saisie (registre T292).
-- Le membre d'un groupe sans personnalité juridique est lui-même client bénéficiaire du crédit (art. 3, « client ») : son numéro se note avec lui.
alter table tiers_personne add column numero_identification_national text;
alter table tiers_morale add column numero_impot text;
alter table representant add column numero_identification_national text;
