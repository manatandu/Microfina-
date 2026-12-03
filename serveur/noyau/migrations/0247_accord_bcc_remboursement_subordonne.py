from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0247_accord_bcc_remboursement_subordonne.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0246_virement_suspendu_gel")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
