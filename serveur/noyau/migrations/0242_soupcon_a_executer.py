from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0242_soupcon_a_executer.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0241_examen_atypique")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
