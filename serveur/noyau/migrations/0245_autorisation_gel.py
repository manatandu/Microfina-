from pathlib import Path
from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "0245_autorisation_gel.sql").read_text(encoding="utf-8")


class Migration(migrations.Migration):
    dependencies = [("noyau", "0244_pays_obstacle_lbc")]
    operations = [migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop)]
