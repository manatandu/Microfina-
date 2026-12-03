from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0250_engagement_accord_conseil.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0249_engagement_accord_bcc")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
