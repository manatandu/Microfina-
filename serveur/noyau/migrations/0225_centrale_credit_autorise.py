from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0225_centrale_credit_autorise.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0224_engagement_consultation_cr")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
