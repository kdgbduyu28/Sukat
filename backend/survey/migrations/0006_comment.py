import django.contrib.postgres.indexes
import django.contrib.postgres.search
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("survey", "0005_annotation"),
    ]

    operations = [
        migrations.CreateModel(
            name="Comment",
            fields=[
                ("respondent", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, primary_key=True, related_name="comment", serialize=False, to="survey.respondent")),
                ("text", models.CharField(max_length=300)),
                ("theme", models.CharField(choices=[("reliability", "Reliability"), ("price", "Price and running costs"), ("comfort", "Comfort and space"), ("tech", "Tech and infotainment"), ("range", "Range and charging"), ("dealer", "Dealer and service"), ("other", "Other")], max_length=16)),
            ],
            options={
                "indexes": [
                    django.contrib.postgres.indexes.GinIndex(django.contrib.postgres.search.SearchVector("text", config="english"), name="comment_search"),
                    models.Index(fields=["theme"], name="comment_theme"),
                ],
            },
        ),
    ]
