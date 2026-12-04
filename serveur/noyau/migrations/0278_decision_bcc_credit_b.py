from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0278_decision_bcc_credit_b.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0277_prorogation_verrou")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
