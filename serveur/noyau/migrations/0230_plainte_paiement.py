from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0230_plainte_paiement.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0229_liste_rouge_levee_gel")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
