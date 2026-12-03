-- État ou territoire dont les insuffisances de la législation ou les pratiques font obstacle à la lutte contre le blanchiment de capitaux et le financement
-- du terrorisme et de la prolifération (loi 22/068, art. 52, 4°) : marque posée par l'institution sur un pays (Info de base > Localisation).
alter table localite add column obstacle_lbc boolean not null default false;
