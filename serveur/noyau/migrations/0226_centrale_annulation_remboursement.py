from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0226_centrale_annulation_remboursement.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0225_centrale_credit_autorise")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
