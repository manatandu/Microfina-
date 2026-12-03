from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0275_engagement_creance_le.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0274_examen_atypique_exige")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
