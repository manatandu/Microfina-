-- V048-2 : date de la mise en jeu qui a fait naître la créance au compte 39 ; à chaque clôture, la créance passe au sous-compte 390x de son ancienneté
-- (PCCI, compte 39 : « 3900 De 1 à 30 jours ; 3901 De 31 à 60 jours ; 3902 De 61 à 90 jours ; 3903 De 91 à 180 jours ; 3904 De 181 et plus »).
alter table engagement_signature add column if not exists creance_le date;
