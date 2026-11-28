from datetime import date

from survey.models import RatingSummary, Respondent, RespondentSummary, Wave

DIMENSIONS = {"wave", "age_band", "gender", "region", "fuel_type"}


def field_names(model):
    return {f.name for f in model._meta.get_fields()}


def test_wave_label():
    assert Wave(month=date(2025, 1, 1)).label == "2025-01"


def test_summary_dimension_names_match():
    # One filter function serves raw and summary tables, so the dimension
    # columns must be named the same everywhere.
    for model in (Respondent, RespondentSummary, RatingSummary):
        assert DIMENSIONS <= field_names(model), model.__name__
