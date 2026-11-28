import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("survey", "0006_comment"),
    ]

    operations = [
        migrations.CreateModel(
            name="SwitchingSummary",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("shown", models.IntegerField()),
                ("preferred", models.IntegerField()),
                ("weighted_shown", models.FloatField()),
                ("weighted_shown_sq", models.FloatField()),
                ("weighted_preferred", models.FloatField()),
                ("current_brand", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="+", to="survey.brand")),
                ("rated_brand", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="+", to="survey.brand")),
                ("wave", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="+", to="survey.wave")),
            ],
            options={
                "constraints": [models.UniqueConstraint(fields=("wave", "current_brand", "rated_brand"), name="one_switching_cell")],
            },
        ),
    ]
