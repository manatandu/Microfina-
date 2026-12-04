-- Choix du porteur du 04/12/2026 (q22, q23, q24).
-- Instr. BCC 007 (modification n°1), art. 17 : le Conseil d'administration « autorise les placements et les emprunts » et « décide de l'acquisition,
-- de la construction et de la vente des actifs immobilisés au-delà de seuils fixés par le manuel des procédures relatif aux immobilisations ».
-- Instr. BCC 008, art. 22, al. 2 ; Instr. BCC 41, art. 38 : fusion de fonctions de contrôle de deuxième niveau sur autorisation préalable de la BCC.
alter table institution add column seuil_immo_conseil bigint check (seuil_immo_conseil >= 0);
alter table institution add column fusion_controle_reference text;
alter table institution add column fusion_controle_le date;
alter table immo_bien add column decision_conseil text;
alter table immo_sortie add column decision_conseil text;
alter table operation_banque add column decision_conseil text;
