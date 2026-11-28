from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0221_controle_lectures_incidents.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0220_profils_instruction_008")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
