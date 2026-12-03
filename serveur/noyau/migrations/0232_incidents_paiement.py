from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0232_incidents_paiement.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0231_cip_saisie_blocage")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
