-- Conformité F2, V040-5 : institution en phase de dissolution (Instr. BCC 41, modification n°1 du 04/07/2023, art. 5 et 60 : la dissolution volontaire
-- est soumise à l'autorisation préalable de la BCC ; art. 61, al. 2 : pendant la liquidation, l'établissement « ne peut faire état de sa qualité
-- d'établissement de crédit qu'en précisant qu'il est en phase de dissolution »). La case se coche sur Information Société ; la mention suit
-- l'agrément sur les documents, les états financiers et la balance remise à la faîtière (registre T376).
alter table institution add column en_dissolution boolean not null default false;
