"""Met l'inventaire de conformité aux textes (conformite-textes.csv) en page lisible : docs/reglementaire/CONFORMITE-TEXTES.md.
    python replica/conformite.py
L'inventaire se modifie dans conformite-textes.csv (une ligne par article lu) ; cette page est réécrite à chaque fois."""
import csv
from collections import Counter, OrderedDict
from pathlib import Path

RACINE = Path(__file__).resolve().parent
L = list(csv.DictReader(open(RACINE / "conformite-textes.csv", encoding="utf-8")))
PORTEE = {"logiciel": "porté par le logiciel", "hors_logiciel": "organisation de l'institution", "ne_s_applique_pas": "ne vise pas les COOPEC, IMF ou faîtières",
          "abroge": "abrogé", "definition_forme": "définition ou forme", "hors_perimetre": "hors périmètre", "doublon": "doublon"}
textes = OrderedDict()
for x in L:
    textes.setdefault(x["texte"], []).append(x)
s = Counter("corrigé" if x["suite"].startswith("corrigé") else "décision du porteur" if x["suite"].startswith("décision du porteur") else x["suite"] for x in L)
t = ["# Conformité du logiciel aux textes", "",
     "Chaque article lu des Instructions de la BCC, des lois des institutions (11/020, 002/2002, 22/069), du PCCI, de la loi 22/068 modifiée par la loi 25/048 "
     "et des titres utiles du Code civil, avec ce que le logiciel en fait. Confrontation de décembre 2026, version courte choisie par le porteur le 02/12/2026. "
     "Cette page est écrite par `replica/conformite.py` à partir de `replica/conformite-textes.csv`.", "",
     f"**{len(L)} lignes.** " + ", ".join(f"{v} {k}" for k, v in s.most_common()) + ".", "",
     "Lecture : « conforme » = le code qui porte l'article a été lu ; « conforme (vérifié) » = un écart relevé puis réfuté par un second lecteur ; "
     "« corrigé » = écart confirmé puis corrigé (le registre des décisions donne le numéro) ; « décision du porteur » = le texte laissait un choix, tranché par le porteur (le registre donne le numéro) ; « question au porteur » = le texte laisse un choix encore ouvert ; "
     "« sans objet » = l'article ne demande rien au logiciel.", ""]
t += ["## Par texte", "", "| Texte | Articles | Portés par le logiciel | Conformes | Corrigés | Questions | Reste |", "|---|---|---|---|---|---|---|"]
for nom, l in textes.items():
    lo = [x for x in l if x["portee"] == "logiciel"]
    c = Counter(x["suite"] for x in lo)
    reste = sum(v for k, v in c.items() if k in ("à corriger",))
    t.append(f"| {nom[:110]} | {len(l)} | {len(lo)} | {c['conforme'] + c['conforme (vérifié)']} | {sum(v for k, v in c.items() if k.startswith('corrigé'))} | {c['question au porteur']} | {reste} |")
t.append("")
for titre, filtre in (("Écarts confirmés", lambda x: x["suite"] == "à corriger" or x["suite"].startswith("corrigé")),
                      ("Questions au porteur", lambda x: x["suite"] == "question au porteur")):
    l = [x for x in L if filtre(x)]
    t += [f"## {titre} ({len(l)})", "", "| Texte | Article | Ce que le texte impose | Suite |", "|---|---|---|---|"]
    t += [f"| {x['texte'][:60]} | {x['numero']} | {x['objet'][:220].replace('|', '/')} | {x['suite']} |" for x in l]
    t.append("")
t += ["## Textes hors périmètre", "", "| Texte | Raison |", "|---|---|"]
t += [f"| {x['texte'][:110]} | {x['objet']} |" for x in L if x["portee"] in ("hors_perimetre", "doublon")]
(RACINE.parent / "docs" / "reglementaire" / "CONFORMITE-TEXTES.md").write_text("\n".join(t) + "\n", encoding="utf-8")
print(f"{len(L)} lignes : {dict(s)}")
