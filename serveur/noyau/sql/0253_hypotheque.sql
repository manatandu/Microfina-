-- V046-10 : hypothèque enregistrée sur le crédit qu'elle couvre (PCCI § 10.8 ; Instr. BCC 34, tableau, V.7 « Non inscription des hypothèques »).
alter table garantie
  add column if not exists description        text,
  add column if not exists inscription_numero text,
  add column if not exists inscrit_le         date;
