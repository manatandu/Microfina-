-- Admission d'un nouveau client : approbation au niveau hiérarchique approprié en fonction du risque encouru (Instr. BCC 15, art. 33, al. 2).
-- Le profil de risque est évalué avant le visa (loi 22/068, art. 47, al. 1) ; au niveau Élevé, une autre personne que l'évaluateur approuve l'admission
-- (Instr. BCC 008, art. 66 : séparation de l'enregistrement et de l'autorisation).
alter table profil_risque add column admission_approuvee_par bigint references utilisateur, add column admission_approuvee_le date;
