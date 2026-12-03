from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0248_fusion_compte_banque_congolaise.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0247_accord_bcc_remboursement_subordonne")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
