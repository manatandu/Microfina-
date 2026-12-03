from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0266_crise_est.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0265_auditeur_lectures")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
