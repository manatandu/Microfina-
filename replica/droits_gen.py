"""Génère web/src/donnees/droits.gen.ts depuis serveur/noyau/droits.py et web/src/donnees/http.ts (registre S04-3) :
pour chaque méthode d'écriture de la façade (objet.méthode), les écrans de sa route (ROUTES) ; pour chaque lecture, les écrans de sa route
dans LECTURES_ADMIN (registre T212) ; les droits des profils de départ ; et les lectures de l'audit interne (registre T372).
Les deux côtés appliquent ainsi la même table. Relancer après tout ajout de route : python3 replica/droits_gen.py"""
import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "serveur"))
src = (RACINE / "serveur" / "noyau" / "droits.py").read_text(encoding="utf-8")
def table_de(nom: str):
    bloc = src[src.index(f"{nom} = ["):]
    bloc = bloc[:bloc.index("\n]]")]
    return [(re.compile(m), json.loads(e.replace("'", '"'))) for m, e in re.findall(r'\(r"([^"]+)", (\[[^\]]*\])\)', bloc)]
routes, lectures = table_de("ROUTES"), table_de("LECTURES_ADMIN")
depart = json.loads(re.search(r"DROITS_DEPART = (\{.*\})\n", src).group(1))
# L'audit interne lit les écrans de toutes les lectures de LECTURES_ADMIN, hors gestion des accès (Instr. BCC 008, art. 16 et 56 ; registre T372),
# comme droits.LECTURES_AUDIT
audit = sorted({c for _, e in lectures for c in e} - {"S03", "S04", "S05", "S06", "S07"})

http = (RACINE / "web" / "src" / "donnees" / "http.ts").read_text(encoding="utf-8")
table, lecture, objet = {}, {}, None
lignes = http.splitlines()
for i, ligne in enumerate(lignes):
    if ligne.rstrip().endswith("=>") and i + 1 < len(lignes):
        ligne = ligne.rstrip() + " " + lignes[i + 1].strip()
    m = re.match(r"^    (\w+): \{", ligne)
    if m:
        objet = m.group(1)
        continue
    m = re.match(r'^      (\w+): (?:async )?\(.*?\)(?:: [^=]+)? => (?!.*(?:post|appel\("DELETE",))(.+)$', ligne)
    if objet and m and not ligne.lstrip().startswith("//"):   # lecture : la route de LECTURES_ADMIN, comme noyau/droits.py (verifier_route)
        meth, reste = m.groups()
        for url in re.findall(r'["`](/[^"`]*)["`]', reste)[:1]:
            chemin = re.sub(r"\$\{[^}]*\}", "12", url).split("?")[0]
            e = next((x for motif, x in lectures if motif.fullmatch(chemin)), None)
            if e:
                lecture[f"{objet}.{meth}"] = list(e)   # même ordre que le serveur : le message nomme le même écran
        continue
    m = re.match(r"^      (\w+): \(.*?\) => (?:post|appel\(\"DELETE\",)\s*\(?(.+)$", ligne)
    if objet and m:
        meth, reste = m.groups()
        urls = re.findall(r'["`](/[^"`]*)["`]', reste)
        ecrans = set()
        for url in urls:
            chemin = re.sub(r"\$\{[^}]*\}", "12", url).split("?")[0]
            if chemin.startswith("/listes/"):
                ecrans |= {"S14"}   # les motifs de départ sont une page des listes du membre (plan d'allègement, point 2.8)
                continue
            for motif, e in routes:
                if motif.fullmatch(chemin):
                    ecrans |= set(e)
                    break
        if ecrans:
            table[f"{objet}.{meth}"] = sorted(ecrans)

sortie = RACINE / "web" / "src" / "donnees" / "droits.gen.ts"
sortie.write_text("// Généré par replica/droits_gen.py depuis serveur/noyau/droits.py et http.ts : ne pas modifier à la main (registre S04-3).\n"
                  f"export const DROITS_METHODES: Record<string, string[]> = {json.dumps(table, ensure_ascii=False, indent=0, sort_keys=True)};\n"
                  f"export const DROITS_LECTURES: Record<string, string[]> = {json.dumps(lecture, ensure_ascii=False, indent=0, sort_keys=True)};\n"
                  f"export const DROITS_DEPART: Record<string, string[]> = {json.dumps(depart, ensure_ascii=False)};\n"
                  f"export const LECTURES_AUDIT: string[] = {json.dumps(audit, ensure_ascii=False)};\n", encoding="utf-8")
print(len(table), "méthodes d'écriture et", len(lecture), "lectures reliées à un écran")
