"""Load a new survey month from a CSV file.

This is the "new data arrives" step of a survey platform: a fieldwork
supplier delivers a month of answers, and the dashboards should show it.
The whole file is checked first, and nothing is loaded unless every row is
valid, so a bad file can never leave a half-loaded month behind.

File format: one row per respondent.

    age_band,gender,region,fuel_type,current_brand,intent,nps,satisfaction,arden,brisa,...
    25-34,female,london,electric,lumen,0-6m,9,5,1,,2,...

* profile columns use the API's values (`25-34`, `north_east`, `plugin_hybrid`)
* `current_brand` is a brand slug
* one column per brand slug, describing that brand's rating:
  blank = not shown, 0 = shown but not aware, 1 = aware,
  2 = would consider, 3 = prefer (each level includes the ones before it)
* the respondent's own brand must be shown and at least "aware"
* an optional `comment` column holds the open-ended answer (up to 300
  characters); it's coded into a theme on the way in

`python manage.py sample_wave_csv --month 2026-12` writes a valid example.
"""

from __future__ import annotations

import csv
import io
import time
from dataclasses import dataclass
from datetime import date

from django.db import connection, transaction

from .choices import AgeBand, FuelType, Gender, IntentWindow, Region
from .comments import MAX_LENGTH as COMMENT_MAX
from .comments import code_comment
from .models import Brand, ImportJob, Wave
from .signals import wave_loaded
from .summaries import rebuild_summaries
from .weighting import apply_weights

PROFILE_COLUMNS = {
    "age_band": AgeBand.values,
    "gender": Gender.values,
    "region": Region.values,
    "fuel_type": FuelType.values,
    "intent": IntentWindow.values,
}
OTHER_COLUMNS = ["current_brand", "nps", "satisfaction"]
OPTIONAL_COLUMNS = ["comment"]
RATING_LEVELS = {"0": (False, False, False), "1": (True, False, False),
                 "2": (True, True, False), "3": (True, True, True)}
MAX_ERRORS = 20  # enough to see the pattern without flooding the page
MAX_BYTES = 20 * 1024 * 1024


@dataclass
class ImportRow:
    profile: dict[str, str]
    current_brand: int
    nps: int
    satisfaction: int
    ratings: list[tuple[int, bool, bool, bool]]  # (brand id, aware, considered, preferred)
    comment: str = ""


def parse_wave_csv(text: str, brands: dict[str, int]) -> tuple[list[ImportRow], list[str]]:
    """Check every row. Returns the parsed rows and a list of problems (empty if valid)."""
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))  # tolerate Excel's BOM
    header = reader.fieldnames or []
    missing = [c for c in [*PROFILE_COLUMNS, *OTHER_COLUMNS] if c not in header]
    if missing:
        return [], [f"Missing column(s): {', '.join(missing)}."]
    known = set(PROFILE_COLUMNS) | set(OTHER_COLUMNS) | set(OPTIONAL_COLUMNS) | set(brands)
    unknown = [c for c in header if c not in known]
    if unknown:
        return [], [f"Unknown column(s): {', '.join(unknown)}. Brand columns use brand slugs."]

    rows: list[ImportRow] = []
    errors: list[str] = []
    for line, record in enumerate(reader, start=2):  # line 1 is the header
        problems = []
        profile = {}
        for column, allowed in PROFILE_COLUMNS.items():
            value = (record.get(column) or "").strip()
            if value not in allowed:
                problems.append(f"{column} '{value}' isn't one of {', '.join(allowed)}")
            profile[column] = value

        current_slug = (record.get("current_brand") or "").strip()
        current = brands.get(current_slug)
        if current is None:
            problems.append(f"current_brand '{current_slug}' isn't a known brand")
        nps = _whole_number(record.get("nps"), 0, 10)
        if nps is None:
            problems.append("nps must be a whole number from 0 to 10")
        satisfaction = _whole_number(record.get("satisfaction"), 1, 5)
        if satisfaction is None:
            problems.append("satisfaction must be a whole number from 1 to 5")

        ratings = []
        for slug, brand_id in brands.items():
            cell = (record.get(slug) or "").strip()
            if cell == "":
                continue
            if cell not in RATING_LEVELS:
                problems.append(f"{slug} must be blank, 0, 1, 2 or 3")
                continue
            ratings.append((brand_id, *RATING_LEVELS[cell]))
        comment = " ".join((record.get("comment") or "").split())  # no tabs or line breaks
        if len(comment) > COMMENT_MAX:
            problems.append(f"comment is over {COMMENT_MAX} characters")
        if current is not None and not any(b == current and aware for b, aware, *_ in ratings):
            problems.append("their own brand must be rated at least 1 (aware)")

        if problems:
            errors.append(f"Row {line}: " + "; ".join(problems) + ".")
            if len(errors) >= MAX_ERRORS:
                errors.append("Stopped checking after 20 rows with problems.")
                break
        else:
            rows.append(ImportRow(profile, current, nps, satisfaction, ratings, comment))

    if not rows and not errors:
        errors.append("The file has no respondents.")
    return rows, errors


def _whole_number(value, low: int, high: int) -> int | None:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if low <= number <= high else None


def import_wave(month: date, data: bytes, filename: str, user=None) -> ImportJob:
    """Validate and load one month. Always returns the ImportJob describing the outcome."""
    started = time.perf_counter()
    month = month.replace(day=1)

    def finish(status, rows=0, errors=()):
        return ImportJob.objects.create(
            month=month, filename=filename[:200], uploaded_by=user, status=status, rows=rows,
            errors=list(errors), seconds=round(time.perf_counter() - started, 2),
        )

    if len(data) > MAX_BYTES:
        return finish(ImportJob.Status.FAILED, errors=["The file is over 20 MB."])
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return finish(ImportJob.Status.FAILED, errors=["Save the file as UTF-8 CSV."])
    if Wave.objects.filter(month=month).exists():
        return finish(ImportJob.Status.FAILED, errors=[f"{month:%Y-%m} is already loaded."])

    brands = dict(Brand.objects.values_list("slug", "id"))
    rows, errors = parse_wave_csv(text, brands)
    if errors:
        return finish(ImportJob.Status.FAILED, errors=errors)

    with transaction.atomic():
        wave = Wave.objects.create(month=month)
        _copy_rows(wave.id, rows)
    # Weight the new month on its own (other months keep their weights),
    # then rebuild the summaries so the dashboards include it.
    apply_weights([wave.id])
    rebuild_summaries()
    job = finish(ImportJob.Status.DONE, rows=len(rows))
    wave_loaded.send(sender=ImportJob, wave=wave)  # e.g. alerts for watched brands
    return job


def _copy_rows(wave_id: int, rows: list[ImportRow]) -> None:
    """Bulk-load with COPY, like the seed: one round trip per table, not per row."""
    with connection.cursor() as cur:
        # Reserve ids up front, so each rating can name its respondent.
        cur.execute(
            "SELECT nextval(pg_get_serial_sequence('survey_respondent', 'id'))"
            " FROM generate_series(1, %s)",
            [len(rows)],
        )
        ids = [row[0] for row in cur.fetchall()]
        with cur.copy(
            "COPY survey_respondent (id, wave_id, age_band, gender, region, fuel_type,"
            " current_brand_id, intent, nps, satisfaction) FROM STDIN"
        ) as copy:
            for respondent_id, row in zip(ids, rows, strict=True):
                p = row.profile
                copy.write_row((
                    respondent_id, wave_id, p["age_band"], p["gender"], p["region"],
                    p["fuel_type"], row.current_brand, p["intent"], row.nps, row.satisfaction,
                ))
        with cur.copy(
            "COPY survey_brandrating (respondent_id, rated_brand_id, aware, considered, preferred)"
            " FROM STDIN"
        ) as copy:
            for respondent_id, row in zip(ids, rows, strict=True):
                for rating in row.ratings:
                    copy.write_row((respondent_id, *rating))
        with cur.copy("COPY survey_comment (respondent_id, text, theme) FROM STDIN") as copy:
            for respondent_id, row in zip(ids, rows, strict=True):
                if row.comment:
                    copy.write_row((respondent_id, row.comment, code_comment(row.comment)))
        cur.execute("ANALYZE survey_respondent")
        cur.execute("ANALYZE survey_brandrating")
