from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0265_auditeur_lectures.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0264_audit_incidents")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
