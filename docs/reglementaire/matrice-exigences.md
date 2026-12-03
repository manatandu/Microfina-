# Matrice des exigences réglementaires

Chaque ligne relie un texte à une exigence et à l'endroit du logiciel qui la porte. Une exigence sans module est un trou. Un module sans exigence doit se justifier ailleurs.

Textes lus pour cette version : PCCI (BCC, juillet 2009, rendu obligatoire par l'Instr. 006 du 14/04/2012), Loi 11/020, Instructions BCC 002, 003, 004, 008 (mod. 1), 009, et survol des n° 5, 15 bis, 36, 38, 39. Versions vérifiées dans l'index des Instructions BCC en vigueur.

Écarts constatés entre le logiciel et les textes : `ECARTS-2026-11-15.md` (inspection du 15/11/2026), puis les deux confrontations du 21/11/2026, qui font foi pour ce qui est réellement construit : `CONFRONTATION-2026-11-21-instructions-bcc.md` (Instructions de la BCC et PCCI) et `CONFRONTATION-2026-11-21-lois.md` (lois des institutions, blanchiment, Code civil).

Attention : la colonne « Module ou règle » de cette matrice dit où l'exigence doit être portée. Elle ne dit pas que c'est construit. La confrontation du 21/11/2026 a relevé quatre lignes annoncées ici et absentes du code ; elles sont marquées « non construit » ci-dessous.

Statut : **lu** = article lu et reporté ici ; **à lire** = texte identifié, détail à reprendre avant le développement du module.

## Comptabilité (PCCI)

| Réf. | Exigence | Module | Mise en œuvre | Statut |
|---|---|---|---|---|
| PCCI § 3.2 | Comptabilité en français et en CDF, partie double | Grand livre | Équilibre vérifié en base, contre-valeur CDF sur chaque ligne | lu |
| PCCI § 3.2 | Pièce justificative datée pour chaque écriture, piste d'audit | Grand livre | `piece_id` obligatoire | lu |
| PCCI § 3.2 | Enregistrement chronologique, récapitulation au plus mensuelle | Grand livre | Numérotation continue par journal et période | lu |
| PCCI § 3.3 | Livre-journal, grand-livre, balance, livre d'inventaire | Reporting | Livre-journal (Journaux : consultation), grand livre et balance en Excel avec filtres (T246) ; livre d'inventaire en Excel depuis les États financiers : bilan, compte de résultat, soldes des comptes de bilan au 31 décembre, inventaire des immobilisations (T244, analyse du 27/11/2026 : il manquait) ; éditions numérotées et datées (B12) | lu |
| PCCI chap. 3, § 8 | Support informatique tenant lieu de livre d'inventaire : identifié, numéroté et daté dès son établissement | Livre d'inventaire | Numéro suivant de l'institution et date à chaque établissement, sur la page de garde (T244) | lu le 27/11/2026, en place |
| PCCI, classe 3, compte 36 ; liste des comptes, 361 | Comptes frappés par une décision judiciaire : 361 Comptes bloqués (Saisie arrêt), crédité des saisies arrêts | Blocage (S71) | Choix « Saisie-arrêt » : écriture du compte du membre au 361 avec la référence de la décision ; la mainlevée la rend (T245) | lu le 27/11/2026, en place |
| PCCI § 3.3 | Correction uniquement par inscription en négatif | Grand livre | Contre-passation liée (`contre_passe_id`), pas d'UPDATE | lu |
| PCCI § 3.4 | Irréversibilité, validation au plus tard mensuelle | Grand livre | Droits base de données, trigger | lu |
| PCCI § 3.4 | Clôture informatique mensuelle ; opération en période close passée au 1er jour ouvert avec date de valeur au libellé | Grand livre | Table `periode`, règle de report automatique | lu |
| PCCI § 3.3 et 3.4 | Pas de suppression après validation ; date de valeur dans une période clôturée : enregistrement au premier jour non clôturé | Saisie d'écritures (S109) | Ligne supprimable avant le visa seulement ; l'écriture validée passe dans la journée comptabilisée (registre S109-6, S109-8) | lu le 20/11/2026, en place |
| PCCI, compte 45 | Comptes de liaison : réciprocité entre l'agence donneuse d'ordre et l'agence bénéficiaire ; le reflet ne passe pas nécessairement dans la même journée | Opérations déplacées (S116, S82) | 570 contre 451 à la caisse qui paie, reflet 451 contre le dépôt dans l'agence du client (registre S116-6) | lu le 20/11/2026, en place |
| PCCI, compte 45 (450, 451) | Opérations entre le siège et ses agences, et entre agences : tout mouvement de l'agence donneuse d'ordre est reflété dans l'agence bénéficiaire par un mouvement de montant égal et de signe contraire ; comptes soldés par agrégation, dits « de suspens » | Virement interne (S81), Info société (S32), Clôture (S127) | Envoi de fonds vers une autre agence : débit 450 (avec le siège) ou 451, crédit 570 ; réception dans « Fonds à recevoir » : le reflet ; reprise tant que rien n'est reçu ; contrôle de clôture « Comptes de liaison (45) soldés » (registre T233) | lu |
| PCCI, compte 59 | Les virements internes excluent les opérations de liaison entre agences et entre le siège et les agences | Virement interne (S81) | Les fonds envoyés à une autre agence passent par le compte 45, jamais par le 59 (registre T233) | lu |
| Loi 002/2002, art. 65 | La COOPEC adresse son rapport annuel à la COOCEC ou à la Fédération, qui élabore le rapport annuel sur une base consolidée pour le réseau ; transmission à la Banque Centrale dans les six mois de la clôture | États financiers (S122), onglet « Réseau » | L'affiliée exporte sa balance ; la faîtière importe, additionne, retire les comptes du réseau et sort le bilan et le compte de résultat consolidés (registre T235) | lu |
| Instr. BCC 0011, art. 47 | Rapport annuel de la faîtière : relevé de l'actif et du passif et celui des résultats de la faîtière et des assujettis, sur une base consolidée suivant les principes comptables généralement reconnus ; états des dépôts des assujettis, des crédits et des placements avec leur rendement moyen | États financiers (S122), onglet « Réseau » | Bilan et compte de résultat consolidés construits ; la méthode n'étant donnée par aucun texte lu, seuls l'addition et le retrait des comptes marqués « Réseau » sont faits (registre T235) ; états des dépôts des assujettis et des crédits et placements, par catégories du PCCI, avec leur taux moyen, lus dans les livres de la faîtière (registre T237) | lu |
| Instr. BCC 0011, art. 29, 31 et 37 | Fonds de sécurité : cotisation annuelle de 1 % de l'encours de crédit net à la fin de l'exercice, reçue au plus tard six mois après la clôture ; dotation plafonnée à 10 % de l'actif total du réseau ; cotisation générale de 6 % de l'actif productif, moyennes mensuelles des 12 mois de l'année précédente | États financiers (S122), onglet « Réseau », état « Cotisations des assujettis » | Calculées sur les balances arrêtées au 31 décembre ; la cotisation spéciale, facturée au service, n'est pas calculée (registre T237) | lu |
| Instr. BCC 002, art. 2 | En réseau, les mêmes normes prudentielles s'appliquent sur une base consolidée | États financiers (S122), onglet « Réseau », état « Normes prudentielles consolidées » | Même calcul que pour une institution, sur la balance consolidée ; ce que la balance ne dit pas voyage dans le fichier de chaque institution (registre T237 ; fichier version 3 : dépôts sous convention de fusion, avoirs non congolais, plus gros avoir chez un correspondant hors réseau, T318 ; version 4 : crédits sur ressources affectées, plus gros risque sans eux, T377 ; balance de la version 2 déjà enregistrée : le plus gros avoir chez un correspondant se lit sur ses lignes, T392) | lu |
| PCCI § 10.3 | Appartenance au réseau : identifier les opérations faites avec les affiliées du même réseau et avec les fonds de garantie du réseau | Plan des comptes (S102) | Case « Appartenance au réseau » sur le compte de l'institution ; la colonne Réseau du fichier de balance la reprend (registre T235) | lu |
| Instr. BCC 002, art. 2, 31 et 36 ; Instr. BCC 005, art. 4, al. 3 | Normes prudentielles sur une base consolidée pour les COOPEC constituées en réseau, sauf disposition contraire (couverture des emplois stables et immobilisations : non consolidé) | Normes prudentielles (SN01) ; États financiers (S122), onglet « Réseau » | Chaque institution calcule toutes ses normes sur ses livres (SN01) ; les normes consolidées de la faîtière laissent de côté la couverture des emplois stables et celle des immobilisations (registres T237, T322) | lu, en place |
| PCCI, comptes 40, 432, 433 | Fournisseurs : crédités des factures toutes taxes comprises par le débit des classes 2, 6 ou du compte 47 ; débités des règlements par un compte de trésorerie. 432 : impôts et taxes déductibles ; 433 : taxes retenues à la source | Factures (S107, S141, S108) | Facture : débit achat et 432, crédit 40 ; règlement : débit 40, crédit banque ou caisse et 433 (registre S107-3, S107-11, S141-4) | lu le 20/11/2026, en place |
| PCCI § 3.3 et 3.4 | Correction par inscription en négatif ; irréversibilité des enregistrements | Annulation de règlement de crédit (S142) | Écriture inverse liée à l'écriture d'origine, sur la journée ouverte ; rien n'est effacé (registre S142-2) | lu le 20/11/2026, en place |
| PCCI et Instructions (recherche du 20/11/2026) | Aucun texte ne fixe la forme de l'état de rapprochement bancaire ni du lettrage | Rapprochement (S110, S112), lettrage (S119) | Pratique comptable, sous l'exigence générale de justification des soldes (Instr. BCC 008, art. 10 et 11) ; registre S110-3, S119-2 | lu, textes muets |
| PCCI, chap. 14 ; chap. 9 ; classe 8 | Comptes annuels : bilan et hors-bilan, compte de résultat, tableau de flux de trésorerie, annexe ; colonnes N et N - 1 | États financiers (S122) | Modèles repris poste par poste ; comptes rattachés d'après le cadre des comptes (replica/etats-pcci.json) ; registre S122-2 à S122-12 | lu le 20/11/2026, en place |
| PCCI § 3.4 | États numérotés et datés | Reporting | Non construit : seul le relevé de compte a un numéro d'édition (confrontation du 21/11/2026, B12) | lu |
| PCCI § 3.4 | Accès au chemin de révision et à la documentation pour contrôle | Habilitations, Audit | Profil auditeur en lecture seule | lu |
| PCCI § 3.5 | Arrêté annuel dans les trois mois ; conservation dix ans | Grand livre, Exploitation | Partitionnement par exercice, archivage | lu |
| PCCI § 7.1 | Conversion en CDF au cours du jour ou de clôture | Cours et change | Table des cours, cours référencé sur chaque ligne | lu |
| PCCI § 7.1 | Positions de change et contre-valeur en régularisation | Cours et change | Réévaluation à la clôture construite (S127) ; comptes 472 et 473 non tenus (confrontation du 21/11/2026, B9) | lu |
| PCCI § 7.1 | Interdiction des opérations de change | Épargne, Caisse | Devise de l'opération = devise du compte, sans exception | lu |
| PCCI § 9 | Plan de comptes ; ouverture de divisionnaires ou regroupement possible | Référentiel, Schémas | Plan PCCI livré en standard, extension contrôlée | lu |
| PCCI § 10 | Attributs : résidence, agent économique, réseau, statut des créances, support, durées initiale et résiduelle, garanties, monnaie | Tiers, Épargne, Crédit, Grand livre | Champs obligatoires, copiés sur les lignes d'écriture | lu |
| PCCI § 10.5 | Pas d'opération en blanc ou sans support | Crédit, Épargne | Contrat et contrepartie obligatoires | lu |
| PCCI § 11 | Contrôle interne et gouvernance | Habilitations | Voir Instr. 008 | lu |
| PCCI, comptes 340, 6121, 6122, 6124 | Dépôts à terme au compte 340 ; intérêts en charge selon la durée (6124 six mois au plus, 6122 neuf mois au plus, 6121 plus de douze mois ; 10 à 12 mois non rangés par le texte) | Épargne (S65, S66) | Constitution débit compte émetteur, crédit compte DAT (340) ; compte d'intérêt noté sur le DAT, 10 à 12 mois en 6122 (court terme, PCCI comptes 30 à 32) ; registre S65-4 | lu |
| PCCI, comptes 56 et 59 (592) | Virement de banque à banque par le compte de virements internes 592, débité de la sortie, crédité de la réception | Opérations de banque (S52), comptabilisation (S111) | Écriture D 592 / C banque d'origine, D banque de destination / C 592, soldée dans l'écriture (registre T338) | lu le 03/12/2026, en place |
| PCCI, comptes 61 (610, 611) et 332 | Intérêts sur comptes sur livrets au 611, intérêts sur épargne et comptes ordinaires au 610 | Calculs, intérêts sur DAV (S128) | Débit 611 pour un produit au compte 332, 610 sinon (registre T339) | lu le 03/12/2026, en place |
| PCCI, compte 71 (715) ; hors bilan | Commissions qui rémunèrent les crédits à la clientèle, crédits hors bilan compris, au 715 par terme | Engagement par signature (S100) | Frais au 7152, 7151 ou 7150 selon la durée de l'engagement, plus au 727 (registre T340) | lu le 03/12/2026, en place |
| PCCI 14.4.2, point 6 ; compte 180 | Montants réservés au titre des risques financiers généraux indiqués séparément dans l'annexe | États financiers (S122), état annexe | État « Risques financiers généraux » : solde créditeur du 180, exercice et exercice précédent (registre T341) | lu le 03/12/2026, en place |
| PCCI 14.4.2, point 8 | Transactions avec les parties liées : montants ou pourcentage des prêts, dépôts, produits, pertes, provision et engagements | États financiers (S122), état annexe | État « Transactions avec des parties liées » : apparentés, total de l'institution et pourcentage (registre T342) | lu le 03/12/2026, en place |
| PCCI § 3.4, al. 2, tiret 4 | Date de valeur déjà clôturée : enregistrement à la période ouverte, date de valeur mentionnée dans le libellé | Grand livre (toutes les écritures) | Libellé terminé par « , valeur jj/mm/aaaa » quand la date de l'opération précède la journée (registre T343) | lu le 03/12/2026, en place |
| PCCI § 3.5, al. 2 et 3 | Date d'arrêté mentionnée, outre la date de clôture, dans toute transmission des états financiers | États financiers (S122), exports et liasse | Champs « Date de clôture » et « Date d'arrêté » ; export refusé sans date d'arrêté ou avec une date d'arrêté avant la clôture (registre T344) | lu le 03/12/2026, en place |
| PCCI § 7.1, al. 2 ; § 7.3.1.2, al. 4 | Hors bilan en devise converti au cours de clôture ; engagements de garantie corrigés au restant dû et actualisés aux cours officiels à chaque clôture | Clôtures (S127) | Écriture « Actualisation du hors bilan » à la clôture du mois et de l'exercice ; contrôle des cautions au restant dû bloquant (registre T345) | lu le 03/12/2026, en place |
| PCCI § 10.2 | Opérations ventilées par catégorie d'agents économiques (financiers ; administrations, entreprises, institutions sans but lucratif, ménages) | États financiers (S122), état annexe | État « Ventilation par agents économiques » : crédits, dépôts et engagements par signature par catégorie du client (registre T346) | lu le 03/12/2026, en place |
| PCCI § 10.8 ; Instr. BCC 34, tableau, V.7 | Emplois identifiés par garantie (cautions, gages, hypothèques) ; hypothèque inscrite | Garanties du crédit (S94) | Ajouter une hypothèque : bien, montant garanti, N° et date d'inscription ; hors bilan 0112/091 ; onglet du rapport (registre T347) | lu le 03/12/2026, en place |
| PCCI, compte 39 | Créance née d'un engagement par signature non payée à l'échéance, débitée au 39 ; créditée du montant remboursé | Engagement par signature (S100), Fin de l'engagement | Mise en jeu : la part non couverte au 3900 ; bouton Rembourser la créance (registre T348) | lu le 03/12/2026, en place |
| PCCI § 2.2, al. 1 ; § 4.3.1, al. 2 | Liquidation après cessation d'activité comptée pour un seul exercice, avec situations annuelles provisoires ; durée de l'exercice de cessation précisée | Exercices (S11), Clôtures (S127), états comptables | Cessation d'activité le ; clôture de la cessation à cette date ; situation annuelle provisoire ; case Fin de la liquidation (registre T349) | lu le 03/12/2026, en place |

## Crédit (Instr. 003)

| Réf. | Exigence | Module | Mise en œuvre | Statut |
|---|---|---|---|---|
| Art. 3 et 6 | Sain = aucune échéance en retard ; impayé dès 1 jour | Classement | Balance âgée (S98), lancée à une date comme dans Microfina++ ; le texte n'impose pas de calcul quotidien (registre S98-2, CR-16) | en place |
| Art. 6 al. 2 | Les crédits sains d'un membre ayant un litigieux sont assimilés impayés | Classement | Balance âgée (S98) : crédit sain marqué « assimilé » (registre S98-3), aussi quand le compte courant du client est douteux (art. 7, al. 2 ; T327) | en place |
| Art. 5 | Prorogation une seule fois ; interdiction de refinancer un retard | Crédit | Prorogation et contentieux (E27) ; refus de la demande et de l'approbation (CR-15), aussi quand le compte courant du client est douteux, débiteur ou créance virée au 39 non recouvrée, chacun avec son message (art. 7, al. 2 ; T326) | en place |
| Art. 7 | Douteux à partir du 31e jour ; comptes courants débiteurs sans mouvement créditeur significatif depuis 30 jours | Classement | Règle paramétrée ; seuil « significatif » à définir avec toi | lu |
| Art. 9 et 10 | Irrécupérable au-delà de 12 mois ; passage en perte au 31/12, suivi hors bilan | Classement, Grand livre | 12 mois comptés de date à date (T324) ; Radier par anticipation (S99), seulement au 31/12 et pour un irrécupérable, prorogé et contentieux compris (T325) ; 6910, 6911, hors bilan 0612/096 | en place |
| Art. 11 | Intérêts non réglés des litigieux en hors bilan, en produit seulement à l'encaissement | Classement, Schémas | 0630 contre 096 au provisionnement (S99), sortis à l'encaissement (S76) ; produits à l'encaissement (CR-19) ; pas d'intérêt couru sur un prorogé, un contentieux ou un sain assimilé (T328) | en place |
| Art. 12 | Provisions mensuelles : 5 %, 25 %, 50 %, 75 %, 100 % du capital restant dû par tranche ; prorogés depuis l'échéancier initial | Classement | Déclassement et provisions (S99) : comptes 3800 à 3804, dotation 6902, reprise 7902 ; prorogés en attente (CR-16b) | en place |
| Art. 14 | Pénalité de 1 % par mois de l'insuffisance de provision | Prudentiel | Clôtures (S127) : contrôle « Provisions au niveau requis », insuffisance et pénalité de 1 % (T82) ; niveau requis avec les comptes courants douteux, classés ou non (art. 7, al. 2 ; T329) | en place |

## Normes prudentielles (Instr. 002)

Les normes se calculent sur la balance dans l'écran Normes prudentielles (SN01, registre T75) ; les plafonds de crédit lisent les fonds propres prudentiels qui en sortent (registre T272).

| Réf. | Exigence | Module | Statut |
|---|---|---|---|
| Instr. 0010, art. 2 et 4 ; Instr. 002, art. 3 et 6 | IMF : capital social libéré (compte 100) et fonds propres de base au moins égaux au capital minimum | Prudentiel (SN01, T316) | en place |
| Art. 7 à 11 | Fonds propres de base et complémentaires, avec leurs comptes | Prudentiel | lu |
| Art. 10 | Emprunt subordonné : durée initiale d'au moins cinq ans, autorisation préalable de la BCC ; remboursement anticipé sur accord préalable de la BCC | Emprunts bancaires (S61) : T98, T317 | en place |
| Art. 12 à 15 | Solvabilité ≥ 10 % (hors entreprises de micro-crédit), pondérations 0, 20, 25, 100 % ; banques et institutions financières congolaises à 25 % ; crédits après déduction des dépôts de garantie sous convention de fusion de compte en cas d'impayés | Prudentiel (SN01) ; Banque Client (case « congolaise ») ; Ajout de dépôt de garantie (case « Convention de fusion de compte ») : T318 | en place |
| Art. 16 à 18 | Liquidité immédiate ≥ 20 % : (56 + 57) / (330 + 331 + 332) ; disponibilités en soldes débiteurs, compte par compte | Prudentiel (SN01, T319) | en place |
| Art. 19 | Réserve générale ≥ 15 % des excédents nets | Grand livre (affectation) | lu |
| Art. 22 à 24 ; loi 002/2002, art. 60, al. 2 | COOPEC : risques ≤ 2 × dépôts ; avoirs auprès des correspondants (53, 56) en soldes débiteurs ; crédits sur ressources affectées hors des risques | Prudentiel (SN01, T319, T377) | en place |
| Art. 25 à 27 | Apparentés ≤ 20 % des FPP (jugé sur les montants, T394), sans dérogation (et ≤ 20 % des dépôts pour une COOPEC, dérogation BCC possible : loi 002/2002, art. 61) | Tiers, Crédit, Engagement par signature (T320) | Contrôle **avant** déblocage | lu, en place |
| Art. 28 | IMF : un client ≤ 5 % des FPP, au-delà accord préalable BCC ; al. 4 : de même pour les avoirs chez un correspondant | Crédit ; Prudentiel (avoirs additionnés par correspondant, comptes 560, 530 et 538 rattachés à leur banque, T97, T318, T393 ; jugé sur les montants, T394) | Contrôle avant déblocage | lu |
| Art. 29 | COOPEC : un membre ≤ 10 % des FPP ; al. 2 : de même pour les avoirs chez un correspondant | Crédit ; Prudentiel (avoirs additionnés par correspondant, comptes 560, 530 et 538 rattachés à leur banque, T97, T318, T393 ; jugé sur les montants, T394) | Contrôle avant déblocage | lu |
| Art. 31 à 33 | Ressources stables / emplois stables ≥ 100 % ; en réseau, non consolidé (art. 31, al. 2) | Prudentiel (SN01 ; hors normes consolidées, T322) | lu |
| Art. 34 à 36 ; Instr. 005, art. 2 à 4 | Immobilisations retenues ≤ 50 % des FPP, jugé sur les montants (FPP nuls ou négatifs : non respectée) ; en réseau, non consolidé (art. 36, al. 3 ; Instr. 005, art. 4, al. 3) | Prudentiel (SN01, T323 ; hors normes consolidées, T322) | en place |
| Art. 39 | Produits connexes ≤ 20 % des produits N-1 | Prudentiel | lu |
| Art. 40 à 43 | Position de change par devise entre -5 % et 5 % des FPP (15 % pour les devises principales), globale ≤ 15 % ; jugé sur les montants (T394) | Prudentiel, Cours et change | lu |

Note : l'art. 14 associe les pondérations à des niveaux de risque dans l'ordre inverse. Le calcul suit l'art. 15, qui est sans ambiguïté.

## Parts sociales (COOPEC)

| Réf. | Exigence | Module | Statut |
|---|---|---|---|
| Loi 002/2002, art. 20 | Capital constitué de parts dont la valeur nominale est fixée par les statuts ; il varie avec le nombre de parts et de membres | Référentiel (statuts), Tiers | lu |
| Loi 002/2002, art. 21 | Parts intégralement libérées, nominatives, non négociables, cessibles selon les statuts, insaisissables pour le minimum requis ; rémunération dans les limites fixées par l'AG | Tiers, Caisse | lu |
| Loi 002/2002, art. 22 | Au moins une part souscrite et libérée pour être membre ; droit d'adhésion éventuel fixé par l'AG | Tiers | lu ; droit d'adhésion à confronter à l'Instr. 37 (ouverture de compte gratuite) |
| Loi 002/2002, art. 24 | Retrait du membre impossible s'il est emprunteur ou caution ; refus possible deux ans si dissolution de fait | Tiers, Crédit | lu |
| Loi 002/2002, art. 27 | Perte de la qualité de membre : apurement des créances et engagements | Tiers, Crédit, Épargne | lu |
| Loi 002/2002, art. 62 | Membre exonéré de tout impôt et taxe sur les parts sociales | Caisse | lu |
| PCCI, compte 10 | Souscription intégralement libérée ; crédit du 1030, 1031 ou 1032 selon la catégorie du membre ; débit au retrait ou à la démission | Grand livre | lu |
| Instr. 002, art. 8 | Le capital (compte 10) entre dans les fonds propres de base | Prudentiel | lu |
| Loi 11/020, art. 14 | IMF en SPRL ou SARL : pas de parts sociales au guichet | Référentiel (profil) | lu |
| AUSCOOP, art. 2 al. 2 et art. 11 | Coopératives à activité financière soumises au droit interne de cette activité ; retrait sur avis écrit, constaté par l'organe d'administration, parts remboursées dans l'année | Tiers | lu ; application aux COOPEC à confirmer |

## Performance et reporting

| Réf. | Exigence | Module | Statut |
|---|---|---|---|
| Instr. 004, annexe | 11 indicateurs et leurs normes (PAR < 5 %, autosuffisance > 119,2 %, etc.) | Prudentiel | lu |
| Instr. 004, annexe | Anomalie : « emprunteurs par agent » multiplié par 100 alors que la norme est > 130 | Prudentiel | Calcul sans le ×100, écart signalé dans l'état | lu |
| Instr. 009, art. 1 A | États mensuels au format FinA, le 15 du mois suivant (situation comptable et 13 états annexes) | Reporting | lu ; **format FinA à obtenir** |
| Instr. 009, art. 1 B | États annuels : 6e mois (COOPEC), 4e mois (IMF) | Reporting | lu |
| Instr. 009, art. 3 | Rapport d'activités annuel selon modèle | Reporting | lu |

## Contrôle interne et SI (Instr. 008, mod. 1 du 04/07/2023)

| Réf. | Exigence | Module | Statut |
|---|---|---|---|
| Art. 9 | Manuels de procédures à jour | Documentation produit | lu |
| Art. 11 | Piste d'audit : reconstitution chronologique, de la pièce à la synthèse et retour, explication des soldes d'un arrêté à l'autre | Grand livre, Reporting | lu |
| Art. 15, 16 | Sécurité informatique, RSI indépendant de l'exploitation, accès et authentification maîtrisés, détection des actions anormales | Profil ADMINISTRATEUR SÉCURITÉ seul à gérer les accès, sans droit d'opération (T29) ; journal de sécurité (SA01) | en place |
| Art. 12 | Les données des normes et ratios prudentiels respectent la piste d'audit | Fonds propres de l'arrêté calculés sur la balance (SN01), lus par les plafonds de crédit (T272) | lu le 28/11/2026 |
| Art. 26, 33, 56 | Outils de surveillance, accès à toute information, accès de l'audit interne aux données | Tous les écrans de lecture pour les profils de contrôle (T272) | lu le 28/11/2026 |
| Art. 43, 49 | Base des incidents ; alerte automatisée des dépassements aux responsables et à la gestion des risques ; traitement tracé | SC06, tenu aussi par la gestion des risques ; nombre à traiter au menu (T272) | lu le 28/11/2026 |
| Art. 17, 18, 22 | Contrôle de deuxième niveau en trois fonctions (contrôle permanent, conformité, gestion des risques), sans fonctions opérationnelles et strictement séparées ; troisième niveau : audit interne indépendant | Profils de départ CONTRÔLE PERMANENT et GESTION DES RISQUES en lecture, CONFORMITÉ avec la lutte anti-blanchiment seule (refus de tout droit d'opération) ; AUDITEUR en lecture avec le journal des activités (T270, T271) | lu le 28/11/2026 |
| Art. 66 | Séparation des tâches incompatibles (manipulation des valeurs, enregistrement, autorisation, vérification, inspection) | Profils de départ (T271) : le comptable saisit, le chef d'agence vise, le chef comptable valide ; l'agent de crédit monte le dossier, le responsable des opérations le vérifie, le chef d'agence décide, le chef comptable vise pour le service financier ; le caissier seul paie ; chaque file refuse aussi la même personne à deux étapes (Épargne S66, Banque S57, Opérations en attente S113, S114) | lu le 28/11/2026 |

## Autres instructions

| Réf. | Exigence | Module | Statut |
|---|---|---|---|
| Instr. BCC 009, art. 1 à 3 | Situations mensuelles (bilan, formation du résultat, flux de trésorerie, états annexes) le 15 du mois suivant ; états certifiés chaque année ; format FinA | États financiers (S122), indicateurs (S123) | lu le 20/11/2026 : états produits à l'écran et à l'export ; le format FinA et les états tirés du portefeuille (S98, S99, S101) ne sont pas regroupés dans un envoi |
| Instr. BCC 004, art. 3 à 8 et annexe | Onze indicateurs de performance, formules et normes | Indicateurs financiers (S123), indicateur de gestion (S101) | lu : un seul calcul pour les deux écrans (registre S101-9, S101-10, S123-3) |
| O.-L. 10/001 du 20/08/2010, art. 35, 43 et exonération point 17 | TVA de 16 % ; les opérations de crédit des COOPEC et des IMF sont exonérées ; déduction au prorata pour les assujettis partiels | Factures (S107), déclaration de taxe (S108) | lu le 20/11/2026 : taux lu dans les taxes (S104), jamais écrit dans le logiciel ; TVA des achats au 432 ; le prorata n'est pas calculé (registre S107-4) |
| Loi 23/053, art. 142 à 144 ; O.-L. 69/009, art. 10 et 11 | Prélèvement de 14 % sur les prestataires non résidents, dû au paiement ; retenue de 20 % sur les loyers | Factures (S107), déclaration de taxe (S108) | lu le 20/11/2026 : retenues posées par l'institution dans les taxes (S104) ou les éléments de facture (S36), portées au 433, déclarées à la validation du règlement (registre S107-5, S108-2) |
| Loi 23/053, art. 78, 81, 115, 120 ; AM 008/2025 | Retenue de 20 % sur l'intérêt brut des dépôts à échéance fixe des personnes physiques, à la mise à disposition ; reversement le 15 du mois suivant | Épargne (S67 rupture ; échéance et arrêtés à venir) | lu |
| PCCI § 7.1 ; Instr. 41, art. 36 | Opérations de change interdites aux COOPEC et IMF ; change manuel possible pour une IMF autorisée par la BCC (activité connexe) | Banque (S52, S53, S59) : même devise exigée | lu |
| Loi 11/020, art. 11 à 14 | IMF : entreprises de micro-crédit (crédit direct, pas d'épargne du public) et sociétés de microfinance (épargne et crédit), en SARL ou SA | Profil de l'institution (S32) : parts sociales COOPEC seulement, pas d'épargne pour l'entreprise de micro-crédit (registre S32-7 à S32-10) | lu |
| Code civil livre III, art. 480 | Taux d'intérêt conventionnel fixé librement par les parties | Contrat de DAT : mode de calcul écrit | lu |
| Code civil livre III, art. 185, 2° ; loi 11/020, art. 48 | Pas de compensation contre la restitution d'un dépôt ; compensation de plein droit seulement pour le dépôt nanti d'un prêt | Remboursement par prélèvement (S106), rentrée sur créance radiée (S99), virement et prélèvement (S53) : « Ordre du client » obligatoire (registre T71, T191) | lu le 25/11/2026 |
| PCCI, comptes 57 (579) et 59 (590 à 592) | Le 579 sert de contrepartie entre les caisses, nul en fin de journée ; le 59, compte d'attente des virements internes, débité à la sortie et crédité à la réception, soldé en fin de période | Virements internes de trésorerie (S52, S81) : sortie tout de suite, entrée confirmée par le billetage du caissier qui reçoit (« Fonds à recevoir ») ; arrêté de caisse bloqué tant que des fonds attendent (registre T193) | lu le 25/11/2026 |
| Instr. 40, art. 2, 3 | Taux applicables à la clientèle publiés chaque trimestre et affichés | Épargne (taux du DAT) | lu |
| Instr. 40, art. 4, 5, 13 | Document remis au client, clair, en français, police d'au moins 12 | Contrat DAT (S66) en 12 ; relevé (S64) compact à la demande du porteur, écart signalé (registre S64-7) | lu |
| Instr. 5, art. 4 à 6, 10, 13 | Consultation et consentement écrit avant tout octroi ; déclaration en temps réel ; client à encours nul déclaré trois ans | Crédit (approbation, liste à déclarer) | lu, registre S88-1, CR-10 |
| Instr. 15 et annexes | LBC/FT : identification, vigilance, déclarations | LBC/FT | à lire, avec la loi 22/068 mod. 25/048 |
| Instr. 15 bis ; Instr. 15, art. 61 et 62 ; loi 22/068, art. 23 | Espèces ≥ USD 10 000 : examen renforcé, autorisation par l'institution, rapport confidentiel, déclaration à la CENAREF | Caisse, Client > Conformité (SC01) | lu |
| Instr. 24 | Monnaie électronique | Extensions | à lire |
| Instr. 29 | Agents bancaires | Extensions | à lire |
| Instr. 36 | Continuité d'activité : sauvegarde testée, informations tenues à jour, délai de reprise mesuré (art. 34, 49, 64) | Registre des sauvegardes, durée de l'essai (T220, T273) ; le reste est l'organisation de l'institution | lu le 29/11/2026 |
| Instr. 38 | TEG : taux annuel actuariel, frais, assurance, épargne obligatoire ; méthode dégressive ; pénalité d'anticipation au plus 50 % | Crédit (S84, S89, contrat) | lu, registre S84, CR-12, CR-24 |
| Instr. 37, art. 1er à 6 et annexe | Services gratuits sans condition : ouverture et clôture de compte, dépôt et retrait d'espèces, domiciliation de salaire, mise en place d'une autorisation de prélèvement ou de virement permanent, virement de compte à compte dans le même établissement | Remboursement par prélèvement (S106), autres opérations (S116), domiciliation de salaire (S117) | lu le 20/11/2026 ; S106 ne prélève aucun frais (registre S106-2) |
| Instr. 40 | Publication des conditions : contenu, unités exactes, police de 12, épargne obligatoire non déduite (art. 2 à 6, 10, 14) | SP01, contrat de prêt (T273) ; langues nationales à trancher | lu le 29/11/2026 |
| Instr. 39 | Plaintes : référence unique, réponse sous 45 jours calendaires, réparation, rapport trimestriel | Client > Conformité > Plaintes (SC03) | lu |
| Instr. 41 mod. 1 | Autorisations préalables : agence (ouverture, transfert, fermeture), catégorie, statuts, affiliation, actifs ; organes non exposés politiquement (art. 4, 5, 18, 31, 33, 35) | Info société, Agence, Immobilisations, contrôles de clôture (T70, T105, T273) | lu le 29/11/2026 |
| Instr. 0011 | Faîtière | Extensions | lu |

## Crédit (lu le 19/11/2026, avant l'étape 7)

| Réf. | Exigence | Module | Mise en œuvre | Statut |
|---|---|---|---|---|
| Instr. 002, art. 25 à 29 ; loi 002/2002, art. 59 à 61 ; loi 22/069, art. 48, al. 2 | Plafonds : un emprunteur 5 % (IMF) ou 10 % (COOPEC) des fonds propres prudentiels, 10 % des dépôts (COOPEC) ; apparentés 20 % ; ressources affectées hors 5° et 6° (art. 60), à l'approbation et dans SN01 (COOPEC) | Approbation, engagement par signature ; Normes prudentielles (SN01) | registre CR-2, CR-3, CR-14, T377 (ressources affectées hors des risques et du plus gros risque rapporté aux dépôts), T320 et T378 (aucune dérogation au plafond des apparentés sur les fonds propres ; loi 22/069, art. 48), T321 (accord préalable de la BCC noté sur l'engagement par signature) | lu |
| Instr. 003, art. 2 à 13 | Classement sain, impayé, douteux, contentieux, irrécupérable ; contagion ; une prorogation ; pas de crédit pour rembourser un retard ; provisions mensuelles 5 à 100 % ; perte au 31/12 ; intérêts des litigieux en hors bilan | Demande, balance âgée, déclassement et provisions | registre CR-15 à CR-19 | lu |
| Instr. 004, art. 1er et 8, annexe | Ratios et normes de performance | Rapports crédit | Indicateur de gestion (S101) : onze ratios, numérateur, dénominateur, norme ; sans le ×100 pour les emprunteurs par agent (S101-10) ; sans les écritures de clôture de l'exercice, sur toute l'institution (T330) ; total actif contrat par contrat, sans compensation, PCCI § 4.3.8 (T331) ; rendement sur les intérêts perçus, hors intérêts courus passés aux créances rattachées, la réévaluation en devise (PCCI § 7.1) restant hors du calcul (T332) | en place |
| Instr. 007, art. 32 et 33 ; loi 002/2002, art. 41 à 43 | Commission de crédit COOPEC : trois membres, unanimité, recours au Conseil | Visas | registre CR-4 | lu |
| Instr. 007, art. 33 | La commission vérifie le niveau des crédits en retard et s'assure du déclenchement des démarches de recouvrement | Prorogation et contentieux (SL01) | Crédits en retard avec la dernière démarche ; démarches notées sur le crédit (registre T206) | en place |
| Instr. 13, art. 2 a ; Instr. 003, art. 7 | Déclarer à la BCC tout crédit en souffrance au recouvrement incertain : douteux dès le 31e jour de retard | Centrale des risques (E26) | Événement « Crédit douteux », une fois par crédit (registre T281) | en place |
| Instr. 13, art. 7 ; loi 22/069, art. 77 | Mise à l'index : plus de crédit, dirigeants et associés compris | Liste rouge, approbation, déblocage | registre CR-9, CR-25, T282 | lu |
| Instr. 13, art. 8 | Crédit reçu en faveur d'une personne mise à l'index : informer concomitamment la personne et l'organisme requérant | Liste rouge (S97), Centrale des risques (E26) | Organisme requérant noté à l'inscription ; événement « Crédit reçu, personne mise à l'index », en retard s'il n'est pas noté le jour même (registre T283) | en place |
| Instr. 13, art. 11, al. 1 et 2 | Mise à l'index levée par la BCC, d'office ou à la demande du requérant, sur preuve du remboursement ou de la régularisation | Liste rouge (S97) | Retrait d'une mise à l'index de la BCC sur la référence et la date de la décision de levée (registre T284) | en place |
| Instr. 13, art. 11, al. 3 | Plan de remboursement ou arrangement entre parties : exécution de la mise à l'index gelée trois mois | Liste rouge (S97), crédit, engagement, ouverture de compte | Plan noté, gel de trois mois puis reprise du blocage (registre T285) | en place |
| Instr. 51 | Apparentés : accord préalable du Conseil, conditions de marché, plafond 20 % | Fiche client, approbation | registre CR-3 | lu |
| Instr. 51, art. 2, 3 et 8 | Société de microfinance, entreprise de microcrédit : approbation préalable du Conseil d'administration des transactions avec les apparentés, hors bilan compris | Engagement par signature (S100) | Référence de l'accord du Conseil exigée pour un apparenté, gardée sur l'engagement ; COOPEC non visée (registre T333) | en place |
| Instr. 51, art. 2, 13, 17 et 19 | Société de microfinance, entreprise de microcrédit : part des apparentés au-delà de 20 % déduite des fonds propres de base ; filiales et participations établissements de crédit hors plafond | Normes prudentielles (SN01), personnes apparentées (SC01), plafonds de crédit et d'engagement | Déduction de l'excédent, ratio sur les fonds propres d'avant la déduction, lien « Filiale ou participation, établissement de crédit » ; COOPEC non visée (registre T334) | en place |
| Instr. 51, art. 2 et 14 | Société de microfinance, entreprise de microcrédit : autorisation préalable de la BCC pour la radiation ou l'abandon des crédits aux apparentés | Déclassement et provisions (S99), passage en perte | Référence de l'autorisation exigée pour un crédit irrécupérable d'un apparenté, gardée avec la radiation ; COOPEC non visée (registre T335) | en place |
| Instr. 55, art. 2, 8, al. 2, et 9 | COOPEC, société de microfinance, entreprise de microcrédit : informations publiées exemptes d'erreur matérielle ; ROA et ROE | Indicateur de gestion (S101), indicateurs financiers (S123), rapport d'activités | Écritures définitives seulement, sans les écritures de clôture, pour les soldes comme pour le portefeuille et les pertes (déblocage, remboursements et passage en perte comptabilisés dans une journée fermée) ; un exercice clôturé garde ses indicateurs (registre T336) | en place |
| Instr. 55, art. 3, al. 2, 11, 15, 21 et annexe (tableaux VI à VIII) ; Instr. 003, art. 5 et 12 | COOPEC, société de microfinance, entreprise de microcrédit : Rapport Pilier III du premier semestre et de fin d'exercice, normes prudentielles, qualité du portefeuille, indicateurs de performance, sur l'ensemble des unités | Etats financiers (S122), état annexe | Annexe « Rapport Pilier III » au 30 juin ou au 31 décembre, toute l'institution, colonnes N-1 à N-3 aux fins de trimestre, en millions de CDF, mention de l'unité propre à chaque tableau ; encours brut sur le principal seul, sans les créances rattachées (PCCI, terminologie et classe 3) ; libellés recopiés de l'annexe ; formules absentes des textes laissées vides (registre T337) | en place |
| Loi 002/2002, art. 24 | Pas de démission d'un membre emprunteur ou caution | Résiliation de membre | registre CR-23 | lu |
| Loi 11/020, art. 43 à 48 | Sûretés : solidarité, rétention, nantissement ; compensation du dépôt nanti | Groupes, cautions et dépôts de garantie | registre CR-8, CR-21 | lu |
| Code civil, livre III, art. 151 à 154 | Imputation des paiements : intérêts d'abord, sauf accord du créancier | Remboursement | registre CR-20 | lu |
| Code civil, livre III, art. 33 et 50 | La convention tient lieu de loi ; la peine stipulée, ni plus forte ni moindre | Mise en place, remboursement, contrat de prêt | Conditions de pénalité figées sur le crédit (T380) | lu le 03/12/2026 |
| Code civil, livre III, art. 38, 44, 124, 127 et 128 | Pas de dommages et intérêts ni de peine sans mise en demeure ; demeure par la seule échéance si la convention le porte | Contrat de prêt | Clause de demeure à l'article 4 (T381) | lu le 03/12/2026 |
| Code civil, livre III, art. 137 et 139 ; Code de la famille, art. 219, 221 et 292 | Paiement au créancier incapable non valable ; le mineur est protégé pour ses intérêts pécuniaires par son représentant légal | Retrait au guichet, retrait de parts | Retrait d'un titulaire mineur payé à son représentant légal (T382) | lu le 03/12/2026 |
| Code civil, livre III, art. 181 à 183 ; loi 11/020, art. 3, al. 3, et 48 | Compensation de plein droit, à l'instant où les deux dettes existent à la fois ; de plein droit pour le dépôt nanti, frais dus déduits d'abord | Ouverture de la journée, remboursement, déclassement | Compensation du dépôt nanti à la date de l'échéance impayée (T383, remplace CR-21b pour l'instant) | lu le 03/12/2026 |
| Code civil, livre III, art. 481 | La quittance du capital donnée sans réserve des intérêts en fait présumer le paiement | Avis de remboursement | Réserve des intérêts restant dus sur l'avis quand le capital est soldé (T384) | lu le 03/12/2026 |
| Instr. BCC 65 (23/11/2026), art. 16, al. 1, 17 et 18 | Consentement préalable et libre du client au partage avec les bureaux d'information sur le crédit et à leur consultation, pour chaque demande ; formulaire signé, conservé dans chaque dossier de crédit | Demande de crédit, décision, engagement par signature | Clause unique Centrale des risques et BIC, liée à la demande ou à l'engagement, exigée à la décision (T385) | lu le 03/12/2026 |
| Instr. BCC 65 (23/11/2026), art. 3 et 5, 1er tiret | Données signalétiques transmises aux bureaux d'information sur le crédit : numéro d'identification national d'une personne physique, lorsqu'il existe ; identification nationale et numéro d'impôt d'une personne morale | Nouveau membre, entreprise, groupe, mise à jour | Champs facultatifs sur la fiche ; numéro national de chaque membre d'un groupement (T386) | lu le 03/12/2026 |
| Instr. BCC 65 (23/11/2026), art. 5, 8 et 10 | Informations sur le crédit transmises aux bureaux d'information sur le crédit au moins une fois par mois, dans les quinze jours après la fin du mois ; données corrigées transmises à nouveau | Centrales de la BCC (SC02), onglet Bureaux d'information sur le crédit | Extraction du mois, échéance et retard, transmissions notées par bureau (T387) | lu le 03/12/2026 |
| Instr. BCC 65 (23/11/2026), art. 20 à 22 | Réclamation sur des informations transmises à un bureau d'information sur le crédit : accusé de réception, transmission au bureau concerné dans les cinq jours ouvrables, trace écrite | Plaintes (SC03) | Nature dédiée, bureau concerné, échéance en jours ouvrables, accusé et transmission notés (T388) | lu le 03/12/2026 |
| PCCI, hors bilan (00, 01, 09) | Engagements donnés et reçus, sans compensation | Engagement par signature, cautions | Engagement par signature (S100) : 0001 ou 0012 contre 090 ; cautions reçues (S94) ; fin de l'engagement à poser (S100-7) | en place |

## Exigences issues du terrain

Les constats d'une mission d'octobre 2026 dans une COOPEC utilisatrice de Microfina++ (26 constats d'usage, 70 constats et recommandations) ajoutent des exigences que les textes impliquent sans les détailler : arrêté de caisse bloquant, comptes de transit soldés chaque soir, interdiction des débits au-delà du disponible, journal des modifications non désactivable, sauvegardes testées, rapprochements signés. Chacune est rattachée à son constat et à son module dans [`../analyse/microfina-ecarts.md`](../analyse/microfina-ecarts.md).

### Constats d'un rapport de commissariat aux comptes (exercice 2025, lu le 20/11/2026)

Rapport sur les états financiers d'une COOPEC, remis par le porteur. Seuls les constats sont repris ici, sans nom ni chiffre. Le porteur a demandé que le logiciel les comble (20/11/2026).

| Constat | Réponse du logiciel | État |
|---|---|---|
| Réserve : pas de tableau de flux de trésorerie, exigé par le PCCI (chap. 14.3) | Tableau produit à partir du grand livre, contrôlé sur les liquidités (S122) ; il entre dans la liasse exportée | en place à l'écran ; export en cours |
| Réserve : immobilisations sans inventaire à la clôture, écarts entre la comptabilité et le fichier, inventaire non valorisé, pas de rapprochement | Rapprochement inventaire, fichier des biens et comptes, écart affiché | à construire avec les Immobilisations (S136 à S140) |
| Indicateurs hors norme constatés une fois l'an | Onze ratios de l'Instr. BCC 004 chaque mois, norme et respect affichés (S123, S101) ; balance âgée et provisions par tranche (S98, S99) | en place |
| Planification et suivi budgétaires peu formalisés | Budget : définition, reconduction, suivi, consommation par centre de coût (S124 à S126) | en cours |
| Supervision des ressources humaines et des dettes sociales | Paie : calcul et suivi des retenues et cotisations (S131 à S135) | à construire |
| Contrôle interne peu indépendant, décisions peu tracées | Séparation des tâches imposée (saisie, visa, validation par des personnes distinctes), droits par profil, journal de sécurité, rapport des annulations | en place ; procès-verbaux des organes : « Gestion de réunion » non reprise, à décider par le porteur |
| Caisse importante, inventaires de caisse irréguliers | Arrêté quotidien avec billetage, validé par une autre personne ; plafond de caisse | en place |
| Rapprochements bancaires non périodiques ; monnaie électronique mal suivie | Rapprochement et historique (S110, S112) ; les comptes de monnaie électronique se tiennent et se rapprochent comme des comptes de banque | en place ; pas de liaison avec les opérateurs |
| Pas de circularisation des soldes d'épargne | Lettres de confirmation de solde à une date | proposé, attend l'accord du porteur |
| Comptes d'attente non régularisés | Lettrage (S119) ; contrôle des comptes 475 et 37 non soldés à la clôture du mois et de l'exercice (S127-5) | en place |
| Pertes de change élevées ; produits et pertes exceptionnels gonflés | Positions par monnaie (S122, annexe 6) ; réévaluation au cours de clôture, imputée aux comptes de change | positions en place ; réévaluation à construire avec la clôture (S127) |
| Affectation du résultat par l'Assemblée générale | Clôture de l'exercice : résultat net au 130 ou 131 (S127-9) ; l'affectation votée se passe ensuite par une écriture manuelle (S109) | clôture en place |

## Fin de période (lu le 20/11/2026, pour S127 et S128)

| Texte | Ce qui en sort | Où |
|---|---|---|
| PCCI § 3.4 | Validation au terme de chaque période, qui ne dépasse pas le mois ; clôture informatique mensuelle qui fige la chronologie | S127-3, S127-4 ; base : pas d'écriture dans un mois clôturé |
| PCCI § 7.1, § 4.3.5, § 4.3.8 | Conversion au cours de clôture lors des arrêtés ; écarts en produits (723) ou en charges (623), sans compensation ; coût historique pour le reste | S127-6, S127-7 (écart sur les sous-comptes 472 et 473, à revoir) |
| PCCI, classe 8 ; compte 13 | Soldes de gestion 80 à 87 en fin de période ; résultat net au 130 ou au 131 | S127-9, S127-10 ; compte 76 au résultat exceptionnel, tranché par le porteur le 21/11/2026 (S122-6, S127-12) |
| PCCI § 6.4 ; comptes 612, 349 | Intérêts courus rattachés à la période | S128-6 |
| Instr. BCC 003, art. 12 et 14 | Provisions constituées chaque mois ; niveau constaté à la fin de chaque mois | S127-5, S128-8 |
| Instr. BCC 37, annexe ; Instr. BCC 40, art. 8 et 12 | La tenue de compte n'est pas gratuite d'office ; tout frais hors liste exige l'autorisation de la BCC | S128-1, E21-1 |
| Loi 23/053, art. 78, 80, 120 | Intérêts des comptes courants imposables, 20 % ; intérêts des comptes d'épargne exonérés | S128-4 |

## Paie (lu le 21/11/2026, pour S131 à S135)

| Texte | Ce qui en sort | Où |
|---|---|---|
| Code du travail, art. 39, 40, 41 | Contrat à durée déterminée ou indéterminée ; durée déterminée de deux ans au plus | S133-7 |
| Code du travail, art. 112 | Retenues permises (fiscales, sécurité sociale, avances, indemnités, cautionnement, prêt, saisie-arrêt) | S135-4 |
| Code du travail, art. 114 | Quotité cessible : un cinquième jusqu'à cinq fois le SMIG, un tiers au-delà, après retenues fiscales et sociales | S135-5 : non contrôlée, faute de calcul du salaire net |
| Instr. BCC 008, art. 66 | Séparation des tâches : la retenue mise en place est visée par une autre personne | S135-3 |

## Immobilisations (lu le 21/11/2026, pour S136 à S140)

| Texte | Ce qui en sort | Où |
|---|---|---|
| PCCI, classe 2 (introduction) | Inventaire détaillé des immobilisations ; fichier ou registre de l'inventaire | S137, S139 (inventaire), S140 |
| PCCI, classe 2 (compte 20 et suivants) | Cession ou destruction : la valeur d'origine sort, avec les amortissements antérieurs et un compte de gestion (673, 674, 774) | S139-5 |
| PCCI, comptes 28 et 681 | Amortissements au 28, dotations au 681 | S139-2 |


## Données de départ (lu le 21/11/2026, pour les listes de base, la localisation, la paie, les immobilisations et les taxes)

| Réf. | Exigence | Module | Statut |
|---|---|---|---|
| Constitution, art. 2 | La ville de Kinshasa et 25 provinces | S20 (graine, registre S20-6) | lu |
| Loi organique 15/006 du 25/03/2015, art. 4 à 29 | Chef-lieu de chaque province ; Kinshasa a rang de province | S20 (graine) | lu |
| Nomenclature budgétaire 2015, § 3.7 ; arrêté provincial de Kinshasa 017/2023, art. 13 | 145 territoires ; 24 communes de Kinshasa | S20 (graine) | lu (document administratif ; la loi 10/011 sur les subdivisions n'a pas pu être lue) |
| Loi 002/2002, art. 22 et 23 ; PCCI, comptes 1030 à 1032 | Membres effectifs ; catégorie facultative de membres auxiliaires, sans vote | S14c Catégorie (registre S14-4) | lu |
| Code de la famille, art. 669 | États : célibataire, veuve, divorcée | S14l Situation matrimoniale | lu |
| Décret 25/22 de 2025 (SMIG), art. 2, 3, 7 et annexe 2 | Taux journalier par classe (17 classes, 7 catégories) ; valeur mensuelle = taux x 26 | S131 grille salariale (registre S131-8) | lu |
| Code du travail, art. 112 | Retenues permises : fiscales, sociales, avances, indemnité compensatoire, cautionnement, prêt, saisie-arrêt | S131 types de retenue | lu |
| Code général des impôts (loi 23/053), art. 68 et 69 | Avantages en nature imposables ; logement (30 % au plus), transport, allocations familiales immunisés | S131 grandes rubriques | lu |
| O.-L. 10/001, art. 35, modifié par la LF 25/060, art. 46 | TVA : taux normal 16 %, taux réduits 1 % et 5 % | S104, S136 utilisations (registre S104-2, S136-4) | lu |
| Loi 23/053, art. 142 à 144 | Prélèvement de 14 % sur les prestations des non-résidents | S104 | lu |

## Clientèle et blanchiment (lu le 21/11/2026, corrections de la confrontation)

| Réf. | Exigence | Module | Mise en œuvre | Statut |
|---|---|---|---|---|
| Loi 22/068, art. 31, al. 3 et 33 ; Instr. 15, art. 11 à 13, 16 | Représentant identifié comme un client, habilité | S38, S39, S46 | Naissance, pièce complète, adresse ; qualité ou pouvoir pour une entreprise (T45) | lu |
| Loi 22/068, art. 34 ; Instr. 15, art. 17 a, 29 | Statuts et registre de la personne morale, copie gardée | S49, S40 | Deux copies exigées avant le visa (T43) | lu |
| Loi 22/068, art. 34 bis, 39 | Bénéficiaire effectif : nature du contrôle, plus de 25 % | S38 Personnes liées | Nature et part (T46) | lu |
| Loi 22/068, art. 53 | Dirigeant personne exposée | S38, SC01 | Case sur la fiche du dirigeant, autorisation avant le visa (T47) | lu |
| Loi 22/068, art. 48 | Conservation des pièces dix ans | S46 | Représentant retiré gardé avec ses images (T48) | lu |
| Code civil, art. 526 à 548 ; loi 22/068, art. 31, 33, 44, 2° | Procuration, mandataire identifié | S47, S74 | Onglet Procurations, retrait sur procuration en cours (T49) | lu |
| Loi 22/068, art. 158, 158 bis, 161 bis, 168 bis | Gel sans délai des personnes désignées | SC01 | Import des listes, rapprochement, examen, gel (T44, T50) | lu |
| Loi 22/068, art. 162, al. 2 | Tentative sur fonds gelés | Journal de sécurité | Événement « fonds gelés » (T51) | lu |
| Loi 22/068, art. 47 ; Instr. 15, art. 17 b | Objet de la relation, origine des fonds | S37, S38, S39 | Deux champs à l'enrôlement (T52) | lu |
| Loi 22/068, art. 33, al. 4 ; Instr. 15, art. 13, al. 2 | Pièce d'habilitation du professionnel | S37, S49, S40 | Référence et copie si une activité est déclarée (T53) | lu |
| Instr. 15, art. 95, b et annexe DSIF | Reporting LCB-FT mensuel à la BCC | SC01 | Cinq tableaux LAB, calculés ou saisis (T54) ; en-tête de l'annexe à l'écran et à l'export (T311) ; clients : membres admis au plus tard le dernier jour du mois (T312) ; clients en RDC : les résidents (T313) ; montants des opérations de la clientèle : toutes les opérations du mois, au guichet et hors du guichet (T314) ; case VALEUR de Produits LAB1 grisée, sans saisie (T315) | lu |
| Loi 002/2002, art. 59, 1° ; Instr. 002, art. 19 à 21 ; loi 22/069, art. 54 | Réserve générale de 15 % à l'affectation ; réserve légale d'au moins 10 % du résultat, suspendue au niveau du capital libéré | S127 | Affectation du résultat (T55, T379) | lu |
| Code civil, art. 544 ; AUSCOOP, art. 380 | Décès du titulaire | S48, S47, S74 | Procurations closes, ayant droit (T56) | lu |
| Instr. 13, art. 7 | Mise à l'index : services suspendus | S63, S73 | Pas d'ouverture de compte (T57) | lu |
| Loi 22/068, art. 57, 58, 61 | Donneur d'ordre et bénéficiaire du virement | S53, S116 | Champs exigés (T58) | lu |
| Instr. 15, art. 31, 36 | Surveillance de tous les comptes et opérations | SC01 | Crédits et parts, fractionnement (T59) | lu |
| Loi 22/068, art. 92 | S'abstenir de l'opération soupçonnée jusqu'à la déclaration | SC01 | Mise en attente des sorties de fonds (T60) | lu |

## Incidents et systèmes de paiement (lu le 03/12/2026, domaine A2)

| Réf. | Exigence | Module | Mise en œuvre | Statut |
|---|---|---|---|---|
| Loi 18/019, art. 42 et 58 | Consentement du payeur pour toute opération de paiement ; prélèvement sur autorisation du payeur | S116 (virement entre comptes), S117 | Ordre du client exigé (virement entre comptes, domiciliation) ; autorisation de prélèvement par ligne (registre T286) | en place |
| Loi 18/019, art. 45, al. 2 et art. 46 | Réclamation d'une opération de paiement non autorisée ou mal exécutée : compte rétabli ou refus dans les trente jours calendaires | Plaintes (E07) | Nature dédiée, échéance à trente jours (registre T287) | en place |
| Loi 18/019, art. 78, al. 3, 2° et 3° | Saisies, blocages ou autres mesures conservatoires sur un compte, avis à tiers détenteur : déclarés immédiatement à la BCC | Conformité > Centrales de la BCC ; Épargne > Blocage | cip.py (type saisie_blocage, échéance le jour même, blocages en garantie exclus) ; blocages.py ; registre T288 | Fait |
| Loi 18/019, art. 79, 1° et 2° ; Instr. BCC 52, art. 10, 11, 17, 18 et 20 | Incident de paiement enregistré sous deux jours ouvrés, donneur d'ordre informé sous deux jours ouvrables, incident et régularisation déclarés à la CIP, compte d'abord au SRCC | Conformité > Incidents et dépassements ; Centrales de la BCC | incidents.py (type incident_paiement, instruments, motifs, information du donneur d'ordre) ; cip.py (incident_paiement, regularisation_incident, contrôle de l'art. 20) ; registre T289 | Fait |
| Loi 18/019, art. 91 ; Instr. BCC 52, art. 10 | Interdiction judiciaire : incapacité d'établir ou de se faire délivrer un instrument de paiement, deux à cinq ans, faculté recouvrée à la mainlevée ou cinq ans après le prononcé ; interdictions judiciaires et levées déclarées à la CIP sous deux jours ouvrables | Membres > Mise à jour ; Conformité > Centrales de la BCC ; S53, S106, S116, S117 | interdictions.py, table interdiction_judiciaire ; ordres du client refusés tant qu'elle court ; cip.py (types interdiction_judiciaire, levee_interdiction_judiciaire) (registre T290) | en place |
| Instr. BCC 52, art. 10 et 15 | Création d'un mandataire, fin de mandat, décès d'un client personne physique, cessation d'activité ou liquidation d'une personne morale déclarés à la CIP/SRCC dans les 48 heures | Conformité > Centrales de la BCC ; Client > Procurations ; Résiliation | cip.py (types nouveau_mandataire, fin_mandat, deces_client, cessation_personne_morale ; colonne Mandataire), procurations.declarer_cessation, motif de départ (registre T291) | en place |
| Instr. BCC 52, art. 14 ; Instr. BCC 28, annexe | Déclaration d'un compte au SRCC : identité du titulaire (physique ou morale), type, nature, RIB normalisé (23 chiffres, clé modulo 97), code de devise, statut du compte | Conformité > Centrales de la BCC ; Paramétrage > Info société | cip.py (rib, TYPE_COMPTE, NATURE_COMPTE, STATUT_COMPTE), institution.code_etablissement (registre T292) ; code agence et numéro de compte du RIB : registres T362 et T363 | en place |
| Instr. BCC 52, art. 26 | Liste des clients personnes politiquement exposées (loi 22/068) déclarée à la CIP, sous-registre LBC/FT ; aucun délai fixé | Conformité > Centrales de la BCC | cip.py (type personne_exposee, sans échéance), conformite.EXPOSE (registre T293) | en place |

## Identification et vigilance (lu le 03/12/2026, domaine B1)

| Réf. | Exigence | Module | Mise en œuvre | Statut |
|---|---|---|---|---|
| Instr. BCC 15, art. 9, 12, 29 et 61, al. 3 ; loi 22/068, art. 32 | Personne qui verse pour un client au seuil de l'examen renforcé : identité, pièce, adresse et copie de la pièce | S74 Dépôt ; S76 Remboursement de crédit | Cadre Remettant, table remettant, services.remettant_de (registre T294) | en place |
| Instr. BCC 15, art. 12, al. 2, 16 et 29 ; loi 22/068, art. 33, al. 2 et art. 158 bis, 4° | Copie de la pièce de chaque représentant et, le cas échéant, de son pouvoir ; représentant légal d'un mineur identifié avec ces copies et rapproché des listes de gel | S38, S39, S46, S40 | services.controler_representant (copies), representant.copie_piece et copie_pouvoir, rôle representant_legal, gel._personnes (registre T295) | en place |
| Instr. BCC 15, art. 11, 16, 17 a, b et dernier alinéa, 21, 29 ; loi 22/068, art. 34, al. 1, 3 et 4, art. 34 bis, 3° | Groupe doté de la personnalité juridique identifié comme une personne morale (acte, activité, origine des fonds, dirigeant, pouvoir des membres, statuts) ; activité d'une personne morale exigée | S37 Nouveau membre ; S46 ; S40 ; S49 | services.personnalite_juridique, controler_groupe, controler_activite, controler_dirigeant (registre T296) | en place |
| Instr. BCC 15, art. 18, al. 2 | Identité du bénéficiaire effectif vérifiée sur document écrit probant : un prospect sans pièce relevée n'est pas admis | S37 ; S46 | services.controler_base, ctxControle (registre T297) | en place |
| Instr. BCC 15, art. 33, al. 2 ; loi 22/068, art. 47, al. 1 ; Instr. BCC 008, art. 66 | Profil de risque évalué avant l'entrée en relation ; admission du client à risque élevé approuvée par une autre personne que l'évaluateur | E08 Profil de risque ; S40 Visa | conformite.exiger_profil_admission et profil_approuver, profil_risque.admission_approuvee_par et admission_approuvee_le (registre T298) | en place |
| Instr. BCC 15, art. 39 | Vigilance renforcée : courrier domicilié chez un tiers, dans une boîte postale ou aux guichets d'un établissement de crédit | S37 ; S46 ; E08 Profil de risque | tiers.courrier_domicilie, services.COURRIER_DOMICILIE, conformite.signaux_profil et profils_lister (registre T299) | en place |
| Instr. BCC 15, art. 36, 4e tiret ; art. 61, al. 2 et 3 ; art. 62 ; art. 63 | Opération conclue atypique : examen renforcé (origine et destination des fonds, objet, acteurs économiques) ; rapport écrit sur les modalités de l'opération, l'identité du donneur d'ordre et les acteurs ; analyse antérieure encore déclarable | E09 Opérations atypiques | analyse_atypique.origine_fonds, destination_fonds, objet, acteurs et examen_exige ; atypiques.analyser, alertes (donneurOrdre) et rapport (registre T300) | en place |
| Loi 22/068, art. 94 ; Instr. BCC 15, art. 94 | Déclaration de soupçon : opération déjà exécutée ou à exécuter ; pour celle-ci, délai dans lequel elle doit être exécutée | SC01 Déclarations de soupçon | declaration_soupcon (nature a_executer, declaration_soupcon_delai_check) ; soupcons.NATURES et enregistrer (registre T301) | en place |

## LBC/FT : espèces et sanctions financières ciblées (lu le 03/12/2026, domaine B2)

| Réf. | Exigence | Module | Mise en œuvre | Statut |
|---|---|---|---|---|
| Instr. BCC 15 bis, art. 1er ; loi 22/068, art. 23, al. 1 | Somme en espèces « globalement égale ou supérieure » à 10 000 USD : cumul du client dans toutes les agences, à la même date comptable | E01 Examen renforcé ; S74 ; S82 | services.especes_du_jour_usd (registre T302) | en place |
| Instr. BCC 15 bis, art. 4, 6 et 7 | Octroi d'un crédit en espèces au seuil : examen particulier, autorisation par l'institution, rapport à la CENAREF | S75 Déblocage ; E01 Examen renforcé | DeblocageCredit.tsx (boiteOperation, type deblocage_credit, net remis) ; deblocage.py et conformite.autorisation (registre T303) | en place |
| Loi 22/068, art. 54, al. 3 ; Instr. BCC 15 bis, art. 7 | Rapport confidentiel de l'examen : identité du donneur d'ordre | E01 Examen renforcé ; S74 ; S76 | examen_renforce.donneur_ordre (migration 0243) ; conformite.demander et vue ; Guichet.tsx, RemboursementCredit.tsx, ExamenRenforce.tsx (registre T304) | en place |
| Loi 22/068, art. 24 | Rémunérations du personnel et des prestataires, impôts et taxes dus à l'État : par virement, banque ou chèque, quel qu'en soit le montant | S78 ED Divers ; S116 et S82 ; S107 et S141 | services.controler_especes_art24 ; ed_guichet.enregistrer ; operations_compta.enregistrer_diverse et payer ; factures_fournisseurs.enregistrer_reglement et payer_reglement ; miroir api.ts (registre T305) | en place |
| Loi 22/068, art. 52, 4° | Vigilance complémentaire : client domicilié ou établi dans un État dont la législation ou les pratiques font obstacle à la LBC/FT | S20 Localisation ; S37 et S46 (adresse du client) ; E01 Profils de risque | localite.obstacle_lbc (migration 0244) ; localisation.enregistrer et lire ; adresse.pays_etranger et controler (domicile au seul pays, relecture du 03/12/2026) ; conformite.signaux_profil et profils_lister ; Localisation.tsx ; Membres.tsx ; miroir api.ts (registre T306) | en place |
| Loi 22/068, art. 164 | Intérêts et sommes dues au titre des contrats antérieurs au gel versés sur les comptes gelés | S65 DAT ; S69 Plan d'épargne ; E10 Gel des avoirs | gel.controler_lignes (événements dat_echeance et plan_fin) ; services.poster ; depots_terme.traiter_echeances ; plans_epargne.traiter_fins et rompre ; miroir api.ts (registre T307) | en place |
| Loi 22/068, art. 169 (réécrit par la loi 25/048) et art. 170 | Paiement ou restitution autorisés par le Ministre ayant les finances, au seul bénéficiaire nommé, non gelé (art. 169, al. 1 et al. 2, 2°) ; somme mensuelle autorisée par le Comité national, seule à couvrir les espèces remises au client gelé ; gel maintenu (art. 160) | E10 Gel des avoirs | gel.autoriser, couvre, controler_gel et controler_lignes ; services.poster (usage noté avec l'écriture) et retrait ; tables autorisation_gel et autorisation_gel_usage (migration 0245) ; GelAvoirs.tsx ; miroir api.ts (registre T308) | en place |
| Loi 22/068, art. 163 (non modifié par la loi 25/048) | Virement ordonné par un client au profit d'une personne gelée : suspendu, fonds gelés, CONASAFIC informé sans délai ; virement reçu d'une personne gelée : suspendu, requérant et CENAREF informés ; exécution du seul ordre reçu sur décision de l'autorité judiciaire (al. 4) ; l'ordre d'un client reste suspendu tant que la personne reste gelée (al. 2) | E10 Gel des avoirs ; S116 ; S53 ; opérations en attente | gel.controler_virement, informer_suspension, executer_suspension, suspendus (file par agence, registre T213) ; operations_compta et banque_operations (saisie, visa, validation) ; statut « suspendue » et colonnes gel_* (migration 0246) ; GelAvoirs.tsx ; OperationsEnAttente.tsx ; miroir api.ts (registre T309) | en place |
| Loi 22/068, art. 92 bis, al. 3 (loi 25/048) | Déclaration systématique de toute opération, une ou plusieurs liées, au seuil de l'art. 23, al. 1 | Examen renforcé, onglet Déclarations systématiques | declarations_systematiques._mouvements (virements entre comptes : au moins deux contrats de clients, sans caisse ni banque ; mode « Virement entre comptes ») ; miroir api.ts mouvementsSystematiques (registre T310) | en place |

## TEG, conditions de banque, services gratuits (lu le 03/12/2026, domaine E1)

| Réf. | Exigence | Module | Mise en œuvre | Statut |
|---|---|---|---|---|
| Instr. BCC 37, art. 2 et 3, annexe, point 1 ; loi 002/2002, art. 22, 2° et 5° | Ouverture de compte gratuite sans condition ; à l'adhésion, seuls la part sociale et le droit d'adhésion d'une coopérative | S16 Frais, S41 Frais liés, S73 et S56 Adhésion | frais.controler_frais et frais_lies ; contrainte frais_adhesion_gratuite (migration 0256) ; api.ts, controlerFrais et fraisLies (registre T350) | lu le 03/12/2026, en place |
| Instr. BCC 38, art. 3, al. 2 | TEG calculé au plus tard à la signature du contrat, sur les éléments connus et certains à cette date | Crédit (S89, S75, S54, S105) | Lignes de frais figées sur le crédit à la mise en place (colonne frais_detail, migration 0257) ; déblocage, écriture et contrat les reprennent (registre T351) | Conforme |
| Instr. BCC 38, art. 10, al. 2 ; Instr. BCC 40, art. 9 | Frais liés à la constitution des garanties exclus du TEG ; frais d'hypothèque et d'inscription des gages définis comme tels | Crédit (S23, S84, S89, contrat) | Lignes « Frais d'hypothèque » et « Frais d'inscription des gages » retenues sur le prêt mais hors du TEG ; mention au contrat (registre T352) | Conforme |
| Instr. BCC 40, art. 10 et 19 ; Instr. BCC 38, art. 9 | Épargne forcée ou obligatoire jamais déduite du crédit ; client informé de l'accès au compte | Crédit (S75, S54, S105, contrat) | Fonds de solidarité rendu au membre déposé d'abord, contrôlé au déblocage (somme avec l'épargne sur un même compte), bloqué, non retenu ; compte et restitution dits au contrat (registre T353) | Conforme |
| Instr. BCC 38, art. 4 | TEG : égalité entre les sommes prêtées et tous les versements dus au titre du prêt | Crédit (S84, S23, S89, contrat) | Fonds de solidarité compté dans le flux du TEG ; rendu au membre, il revient à la dernière échéance ; mis en commun, non (registre T354) | Conforme |
| Instr. BCC 40, art. 14 | Contrat de crédit : coût total agrégé et échéancier | Crédit (contrat de prêt) | Coût total : intérêts, frais, assurance et fonds de solidarité mis en commun (registre T355) | Conforme |
| Instr. BCC 40, art. 12, al. 1 (avec art. 8 et 10) | Tout frais ou commission hors liste : autorisation préalable de la BCC | Crédit (S23 Produit crédit) | Fonds de solidarité mis en commun : référence de l'autorisation BCC exigée par le produit, contrôlée par la base (migration 0258 ; registre T356) | Conforme |
| Instr. BCC 38, art. 16, al. 1 et 2 (avec art. 2 et 6) ; loi 002/2002, art. 79 | Barème mensuel des taux créditeurs par maturité et devise, TEG moyen par catégorie ; TEG individuels affichés | Paramétrage (SP01 Conditions de banque) | Onglet « Taux et TEG du mois » : barème, TEG moyen des crédits mis en place dans le mois, TEG individuels sans identité du client ; Imprimer et Exporter (registre T357) | Conforme |
| Instr. BCC 40, art. 2, 4 (al. 2) et 6 | Conditions de banque exactes : taux applicables à la clientèle | Paramétrage (SP01 Conditions de banque) | Taux annuel du produit pour le DAT, « négociable » s'il l'est ; taux différé et fonds de solidarité des produits de crédit (registre T358, E15-3 retiré) | Conforme |
| Instr. BCC 40, art. 4, al. 2 | Libellés précis et clairs des prestations | Paramétrage (SP01 Conditions de banque) | Opération des frais écrite en clair, plus de code en capitales (registre T359 ; langues nationales : T273) | Conforme |
| Instr. BCC 40, art. 5 | Police d'au moins 12 sur les documents remis au client | Crédit et épargne (contrat de prêt, plan d'épargne, échéanciers S84 et S89) | Échéanciers imprimés en 12 points, en-têtes compris ; le relevé reste l'écart accepté S64-7 (registre T360) | Conforme |
| Instr. BCC 40, art. 13 | Bordereau ou autre document remis à tout client qui a bénéficié d'un produit ou service financier | Banque (S59 Chèque client, S53 Virement et prélèvement), Épargne (SE03 Virement entre comptes) | Bordereau au gabarit du reçu, imprimé après Enregistrer ou Encaisser, noté au journal des impressions avec droit et agence contrôlés (registre T361, S59-4 corrigé) | Conforme |

## Plaintes et coordonnées bancaires (lu le 03/12/2026, domaine E2)

| Réf. | Exigence | Module | Mise en œuvre | Statut |
|---|---|---|---|---|
| Instr. BCC 28, annexe, § 1 (ordre 2) et § 6 | Code agence de cinq chiffres attribué par l'institution à chacune de ses agences, communiqué à la BCC | Paramétrage > Info société, page Agence | agence.code_rib (migration 0259), societe.enregistrer_agence ; à côté du Code de Microfina++ (registre T362) | en place |
| Instr. BCC 28, art. 2 et 3, annexe, § 1 (ordre 3), § 2, § 4 et § 7 ; Instr. BCC 52, art. 14 | Numéro de compte de onze chiffres attribué à l'ouverture ; RIB de 23 chiffres, clé modulo 97, dans la déclaration du compte au SRCC | Conformité > Centrales de la BCC ; comptes de dépôt | compte_depot.numero_rib (migration 0259, attribué à l'insertion), cip.rib (registre T363) | en place |
| Instr. BCC 39, art. 3 et 4 | Le client peut s'adresser directement à l'Unité Centrale de traitement des plaintes | Client > Conformité > Plaintes | plaintes.enregistrer : plainte reçue par un utilisateur de « Toutes les agences » rattachée à l'agence Siège (registre T364) | en place |
| Instr. BCC 39, art. 15, al. 1 et 2 | Plainte fondée : réparation immédiate ; pour une opération avec l'extérieur, réparation endéans 45 jours ouvrables | Client > Conformité > Plaintes | plaintes.repondre : « Opération avec l'extérieur » obligatoire si fondée ; échéance de réparation en jours ouvrables (cip.echeance, hors jours fériés), retard signalé ; plaintes.reparer : date de réparation (registre T365) | en place |

## Gouvernance, contrôle interne, faîtière, commissaires aux comptes (lu le 03/12/2026, domaine F1)

| Réf. | Exigence | Module | Mise en œuvre | Statut |
|---|---|---|---|---|
| Instr. BCC 19, art. 2 et 23 ; loi 22/069, définitions, 17° | Commissaire aux comptes client (employeur, associés, équipe de mission) : plus de nouveau crédit ni de renouvellement après la signature du mandat ; aucun crédit dans les douze mois avant la prise d'effet du contrat | Client > Conformité > Personnes apparentées ; Crédit (S86, S88, appel, S100) | tiers.commissaire_signature et commissaire_effet (migration 0261) ; dossiers.marquer_commissaire et controler_commissaire à la demande, à la décision, à l'appel accordé et à l'engagement par signature (registre T366) | en place |
| Instr. BCC 0011, art. 8 ; loi 22/069, définitions, 17° | COOPEC affiliée : autorisation de la faîtière pour un crédit au-delà du plafond ou à une personne apparentée, engagement par signature compris | Crédit > Engagement par signature (S100) | engagement_signature.accord_faitiere_ref (migration 0262) ; engagements.enregistrer passe la référence à controler_plafonds (registres T273, T367) | en place |
| Instr. BCC 0011, art. 1er, 1° et 2°, art. 18 | Une faîtière ne consent du crédit qu'à ses assujettis : une COOPEC ou une COOCEC affiliée | Crédit > Demande (S86), Engagement par signature (S100) ; forme juridique (S38) | forme « COOCEC » dans la liste (migration 0263) ; dossiers.controler_assujetti sur la forme juridique de la fiche, à la demande et à l'engagement (registres T273, T368) | en place |
| Instr. BCC 0011, art. 28 et 31 ; PCCI, comptes 172 et 1720 | Dotation du fonds de sécurité ou de garantie plafonnée à 10 % de l'actif total du réseau ; le fonds de garantie « Décès » (1720) n'en fait pas partie | États financiers > Réseau > Cotisations des assujettis | consolidation.cotisations : dotation au 172 sans le 1720 (FONDS_DECES) ; même calcul dans la démonstration (registres T237, T369) | en place |
| Loi 002/2002, art. 43 ; Instr. BCC 007, art. 18 | Tout membre se pourvoit devant le Conseil d'administration contre une décision de la Commission de crédit : un refus, ou un montant approuvé inférieur au montant demandé | Crédit > Suivi des visas > Historique (S91) | dossiers.appel_possible, dossiers.appel (montant relevé, au plus le montant demandé, contrôles du commissaire et des plafonds sur la hausse) ; mise_en_place.recalculer (crédit et échéancier) ; colonne « Appel » de l'historique Commission de crédit, Accepté ; registre T370 | en place |
| Instr. BCC 008, art. 43 et 49 ; Instr. BCC 002, art. 25 ; loi 002/2002, art. 59, 4° | Limites surveillées de manière automatisée ; dépassements en alerte et conservés ; traitement tracé | Conformité > Incidents et dépassements (SC06) ; Décision (S88), Engagement par signature (S100) ; Comptabilisation (S111) ; piste d'audit (SA01) | dossiers.controler_plafonds note le plafond des apparentés dépassé ; normes.surveiller à la fermeture de chaque journée (services.fermer_journee) ; migration 0264 : modifications d'un incident au journal d'audit ; registres T272, T371 | en place |
| Instr. BCC 008, art. 56 ; Instr. BCC 15, art. 81 ; loi 22/068, art. 44, 4° | L'audit interne accède, pour les besoins de sa mission, aux archives, dossiers et données ; fonction d'audit indépendante | Administration > Profils et droits (S04), profil AUDITEUR ; dossiers de crédit (S86 à S89), incidents (SC06), normes (SN01), plaintes (SC03), provisions (S99), engagements (S100), litigieux (SL01), relevé (S64), conformité (SC01) | droits.LECTURES_AUDIT, droits.droits_ecriture et verifier_route (« Lecture seule » sur les écritures que seul le profil auditeur porte) ; controler_separation ; migration 0265 ; registres T209, T272, T372 | en place |

## Agrément, mesures spéciales Est, sociétés financières, agents bancaires (lu le 03/12/2026, domaine F2)

| Réf. | Exigence | Module | Mise en œuvre | Statut |
|---|---|---|---|---|
| Instr. BCC 44 (modification n°2, 08/04/2025), art. 2 à 5 et 14 ; Instr. BCC 003, art. 5, al. 2, et art. 12 | Client dont les activités sont touchées par la crise sécuritaire à l'Est : pénalités de retard annulées sur les créances en souffrance ; nombre de restructurations non limité ; jusqu'à nouvel ordre | Crédit > Prorogation et contentieux (SL01), Remboursement (S76), Balance âgée (S98) | litigieux.noter_crise_est (crédit en souffrance, au jour ouvert) ; remboursements.etat (pénalité nulle dès la note) ; litigieux.proroger (une seule fois sans la note) ; migration 0266 (credit.crise_est_le, déclencheur à la place de l'unicité) ; balance_agee et centrale_risques lisent la première prorogation ; registre T373 | en place |
| Instr. BCC 44 (modification n°2, 08/04/2025), art. 6 | Liste mensuelle des créances restructurées, avec l'encours de chaque client, à la BCC (DSIF) | Crédit > Portefeuille de crédits (S93), date fixe, Etat « Prorogé », Exporter | etat_credit.portefeuille : prorogation datée au plus tard du jour, capital restant, pas passé en perte, même avec un contentieux ouvert ou soldé depuis ; registre T374 | en place |
| Instr. BCC 41 (modification n°1, 04/07/2023), art. 66 | COOPEC : agences, guichets et bureaux dans la province de son siège ; la province du siège et celle de l'agence doivent donc être connues | Paramétrage > Info société (S32), pages Information Société et Agence | societe.enregistrer (Province à remplir pour une COOPEC ou une faîtière) ; societe.enregistrer_agence (adresse jusqu'au quartier pour une COOPEC) ; controler_province_coopec inchangé ; registre T375 | en place |
| Instr. BCC 41 (modification n°1, 04/07/2023), art. 5, 60 et 61 | Dissolution volontaire soumise à l'autorisation préalable de la BCC ; pendant la liquidation, l'établissement ne fait état de sa qualité qu'en précisant qu'il est en phase de dissolution | Paramétrage > Info société (S32) ; documents remis au client ; États financiers ; Réseau | societe.enregistrer (case « En phase de dissolution », motif « dissolution volontaire ») ; migration 0267 (institution.en_dissolution) ; releves.entete, services.contexte, consolidation.identite : la mention suit l'agrément ; registre T376 | en place |

## Sources retenues (21/11/2026)

Décision du porteur : les lois internes et les Instructions de la BCC seulement. Les lignes qui citent l'Acte uniforme OHADA sur les coopératives (AUSCOOP) ne sont plus des exigences ; les règles qui n'avaient que lui pour base sont retirées (registre T63, T68, T73).
