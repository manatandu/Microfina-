from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0240_courrier_domicilie.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0239_admission_risque")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
