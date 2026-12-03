from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0249_engagement_accord_bcc.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0248_fusion_compte_banque_congolaise")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
