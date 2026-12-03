from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0243_examen_donneur_ordre.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0242_soupcon_a_executer")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
