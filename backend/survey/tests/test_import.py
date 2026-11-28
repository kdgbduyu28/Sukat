import csv
import io
from datetime import date

import pytest
from django.core.management import call_command

from survey.importer import import_wave, parse_wave_csv
from survey.models import Brand, ImportJob, RespondentSummary, SummaryBuild, Wave

pytestmark = pytest.mark.django_db

NEW_MONTH = date(2026, 12, 1)


def _sample(respondents=120) -> bytes:
    out = io.StringIO()
    call_command("sample_wave_csv", month="2026-12", respondents=respondents, stdout=out)
    return out.getvalue().encode()


def _brands():
    return dict(Brand.objects.values_list("slug", "id"))


def test_sample_file_loads():
    builds_before = SummaryBuild.objects.count()
    job = import_wave(NEW_MONTH, _sample(), "wave.csv")
    assert job.status == ImportJob.Status.DONE, job.errors
    assert job.rows == 120
    wave = Wave.objects.get(month=NEW_MONTH)
    assert wave.respondent_set.count() == 120
    # Weighted and summarised, so the dashboards see it straight away.
    assert wave.respondent_set.exclude(weight=1.0).exists()
    assert RespondentSummary.objects.filter(wave=wave).exists()
    assert SummaryBuild.objects.count() == builds_before + 1


def test_same_month_twice_is_rejected():
    import_wave(NEW_MONTH, _sample(), "wave.csv")
    job = import_wave(NEW_MONTH, _sample(), "again.csv")
    assert job.status == ImportJob.Status.FAILED
    assert "already loaded" in job.errors[0]


def test_one_bad_row_loads_nothing():
    rows = list(csv.reader(io.StringIO(_sample(10).decode())))
    header = rows[0]
    rows[3][header.index("nps")] = "11"
    rows[5][header.index("region")] = "atlantis"
    out = io.StringIO()
    csv.writer(out).writerows(rows)
    job = import_wave(NEW_MONTH, out.getvalue().encode(), "bad.csv")
    assert job.status == ImportJob.Status.FAILED
    assert any(e.startswith("Row 4:") and "nps" in e for e in job.errors)
    assert any(e.startswith("Row 6:") and "region" in e for e in job.errors)
    assert not Wave.objects.filter(month=NEW_MONTH).exists()


def test_missing_and_unknown_columns():
    _, errors = parse_wave_csv("age_band,gender\n18-24,female\n", _brands())
    assert errors[0].startswith("Missing column(s)")
    header = "age_band,gender,region,fuel_type,current_brand,intent,nps,satisfaction,tesla\n"
    _, errors = parse_wave_csv(header, _brands())
    assert "Unknown column(s): tesla" in errors[0]


def test_own_brand_must_be_aware():
    slugs = list(_brands())
    header = ["age_band", "gender", "region", "fuel_type", "current_brand", "intent", "nps",
              "satisfaction", *slugs]
    row = ["25-34", "female", "london", "electric", "lumen", "0-6m", "9", "5",
           *["" for _ in slugs]]
    row[header.index("lumen")] = "0"  # shown, but "not aware" of the car they drive
    text = ",".join(header) + "\n" + ",".join(row) + "\n"
    rows, errors = parse_wave_csv(text, _brands())
    assert not rows
    assert "own brand" in errors[0]


def test_not_utf8_is_rejected():
    job = import_wave(NEW_MONTH, "age_band\nÄ".encode("latin-1"), "latin.csv")
    assert job.status == ImportJob.Status.FAILED
    assert "UTF-8" in job.errors[0]


def test_comments_are_imported_and_coded():
    from survey.models import Comment

    job = import_wave(NEW_MONTH, _sample(400), "wave.csv")
    assert job.status == ImportJob.Status.DONE, job.errors
    loaded = Comment.objects.filter(respondent__wave__month=NEW_MONTH)
    assert 50 < loaded.count() < 150  # about a quarter answer the open question
    assert not loaded.filter(text="").exists()
    assert set(loaded.values_list("theme", flat=True)) <= set(Comment.Theme.values)


def test_comment_column_is_optional_and_checked():
    rows = list(csv.reader(io.StringIO(_sample(5).decode())))
    header = rows[0]
    rows[2][header.index("comment")] = "x" * 301
    text = "\n".join(",".join(f'"{c}"' for c in row) for row in rows)
    _, errors = parse_wave_csv(text, _brands())
    assert errors == ["Row 3: comment is over 300 characters."]

    i = header.index("comment")
    without = "\n".join(",".join(row[:i] + row[i + 1:]) for row in rows)
    parsed, errors = parse_wave_csv(without, _brands())
    assert not errors and len(parsed) == 5
