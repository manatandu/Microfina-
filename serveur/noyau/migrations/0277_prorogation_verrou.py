from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0277_prorogation_verrou.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0276_auditeur_toutes_lectures")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
