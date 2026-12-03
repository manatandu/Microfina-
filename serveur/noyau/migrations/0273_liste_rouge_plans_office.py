from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0273_liste_rouge_plans_office.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0272_plainte_bic")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
