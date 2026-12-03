from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0276_auditeur_toutes_lectures.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0275_engagement_creance_le")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
