from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0274_examen_atypique_exige.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0273_liste_rouge_plans_office")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
