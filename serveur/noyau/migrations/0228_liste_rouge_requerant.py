from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0228_liste_rouge_requerant.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0227_centrale_credit_douteux")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
