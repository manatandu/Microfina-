-- V020-2 : Instr. BCC 39, art. 15 : la plainte jugée fondée est réparée immédiatement ; « Toutefois, la réparation du préjudice subi dans le cadre des
-- opérations avec l'extérieur doit se réaliser endéans quarante cinq (45) jours ouvrables ». Art. 3 et 17 : suivi du traitement, dossier de la résolution.
-- La réponse dit si la plainte fondée porte sur une opération avec l'extérieur ; la date de réparation se note (registre T365).
alter table plainte add column if not exists operation_exterieur boolean;
alter table plainte add column if not exists reparee_le date;
update plainte set reparee_le = repondue_le where fondee and reparee_le is null;      -- règle appliquée jusqu'ici : réparation immédiate
alter table plainte add constraint plainte_reparee_le check (reparee_le is null or (fondee and reparee_le >= repondue_le));
