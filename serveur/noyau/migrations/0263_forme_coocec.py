from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0263_forme_coocec.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0262_engagement_faitiere")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
