-- Choix du porteur (04/12/2026, q11) : la Banque Centrale du Congo peut imposer toute provision ou passation en perte additionnelle (Instr. BCC 003,
-- art. 13, al. 2). Sur un crédit : la référence de sa décision et la provision imposée, en dessous de laquelle le provisionnement mensuel ne descend pas.
alter table credit add column decision_bcc_ref text, add column provision_imposee bigint not null default 0 check (provision_imposee >= 0);

-- Choix du porteur (04/12/2026, q27) : un décaissement bancaire qui débite un compte 251 « Titres de participation » garde la référence de l'autorisation
-- préalable de la Banque Centrale du Congo (Instr. BCC 41, art. 5, 9e tiret, et art. 62 ; Instr. BCC 53, art. 38 et 41).
alter table operation_banque add column autorisation_bcc_ref text;
