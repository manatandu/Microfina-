from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0279_decision_bcc_credit.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0278_choix_conseil")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
