-- Instr. BCC 65 du 23/11/2026, art. 16, al. 1 : consentement préalable et libre du client au partage avec les Bureaux d'information sur le crédit et à leur
-- consultation, « pour chaque demande de crédit ou de prestation de services » ; art. 18 : la pièce est conservée dans chaque dossier de crédit.
-- La clause de la demande (Instr. BCC 05, annexe I, art. 13 ; registre S86-7, T280) vise désormais la Centrale des risques et les BIC, et se lie à sa demande
-- ou à son engagement. Les lignes anciennes gardent bic = false : elles ne visaient que la Centrale des risques.
alter table consentement add column bic boolean not null default false,
  add column demande_credit_id bigint references demande_credit on delete restrict,
  add column engagement_id bigint references engagement_signature on delete restrict,
  add constraint consentement_un_dossier check (demande_credit_id is null or engagement_id is null);
update consentement c set demande_credit_id = d.id from demande_credit d where d.tiers_id = c.tiers_id and c.commentaire = 'Demande de crédit ' || d.numero;
update consentement c set engagement_id = e.id from engagement_signature e where e.tiers_id = c.tiers_id and c.commentaire = 'Engagement par signature ' || e.reference;
create index consentement_demande on consentement (demande_credit_id);
create index consentement_engagement on consentement (engagement_id);
