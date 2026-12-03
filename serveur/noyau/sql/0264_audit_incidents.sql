-- Conformité F1, V038-3 : le traitement des dépassements et des incidents est tracé (Instr. BCC 008, art. 49 : « en assurant leur traçabilité » ;
-- registre T272). Chaque modification de la ligne (traitement, régularisation, donneur d'ordre informé) va au journal d'audit, avant et après.
-- L'ajout est la ligne de l'incident elle-même (date, origine, auteur) : il n'y va pas, et la note automatique, écrite sur une connexion à part,
-- n'attend jamais le verrou du journal tenu par l'opération en cours.
drop trigger if exists audit_parametres on incident;
create trigger audit_parametres after update or delete on incident for each row execute function journal_audit_noter();
