from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0264_audit_incidents.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0263_forme_coocec")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
