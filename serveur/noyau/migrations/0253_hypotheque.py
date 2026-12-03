from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0253_hypotheque.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0252_radiation_autorisation_bcc")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
