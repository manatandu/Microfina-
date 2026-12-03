-- V010-1 : Instr. BCC 19 (modification n°2), art. 23 : le commissaire aux comptes client de l'institution (son employeur, ses associés, les membres de
-- l'équipe de mission compris) ne reçoit plus de nouveau crédit ni de renouvellement après la signature du mandat ; douze mois avant la prise d'effet
-- prévue du contrat, il ne peut contracter de crédit. Les deux dates se notent sur le client (registre T366).
alter table tiers
  add column if not exists commissaire_signature date,
  add column if not exists commissaire_effet     date,
  add column if not exists commissaire_par       bigint references utilisateur on delete restrict,
  add column if not exists commissaire_le        timestamptz;
