"""Reprise des données de Microfina++ à la mise en service (audit du 21/11/2026, point B4 ; registre T437).
    python manage.py reprendre <dossier> --saisi-par <identifiant> --valide-par <identifiant>             essai à blanc : rien n'est gardé
    python manage.py reprendre <dossier> --saisi-par <identifiant> --valide-par <identifiant> --appliquer
Format des fichiers : noyau/reprise.py. Une seule fois par institution, dans une journée ouverte, avec le cours du jour."""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from noyau.bd import ErreurMetier
from noyau.reprise import reprendre


class Command(BaseCommand):
    help = "Reprend membres, comptes, parts, crédits et balance de Microfina++"

    def add_arguments(self, parser):
        parser.add_argument("dossier")
        parser.add_argument("--saisi-par", required=True)
        parser.add_argument("--valide-par", required=True)
        parser.add_argument("--appliquer", action="store_true", help="garder la reprise ; sans cette option, essai à blanc")

    def handle(self, *args, **o):
        try:
            with transaction.atomic():
                r = reprendre(o["dossier"], o["saisi_par"], o["valide_par"])
                if not o["appliquer"]:
                    transaction.set_rollback(True)
        except ErreurMetier as e:
            raise CommandError(str(e))
        tot = ", ".join(f"{v / 100:,.2f} {d}".replace(",", " ") for d, v in r["totaux"].items())
        self.stdout.write(f"{r['membres']} membres, {r['comptes']} comptes, {r['parts']} porteurs de parts, {r['credits']} crédits, {r['echeances']} échéances.")
        self.stdout.write(f"Écriture {r['ecriture']} : {r['lignes']} lignes ; débits {tot}.")
        self.stdout.write(self.style.SUCCESS("Reprise appliquée.") if o["appliquer"] else "Essai à blanc : rien n'a été gardé. Relancer avec --appliquer.")
