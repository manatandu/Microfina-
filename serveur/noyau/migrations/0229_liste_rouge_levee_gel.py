from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0229_liste_rouge_levee_gel.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0228_liste_rouge_requerant")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
