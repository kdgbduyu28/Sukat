"""Fixed answer options for the survey's profile questions.

TextChoices store a short value in the database ("north_east") and keep a
human label for the UI ("North East"), so the API can offer both.
"""

from django.db import models


class AgeBand(models.TextChoices):
    A18_24 = "18-24", "18–24"
    A25_34 = "25-34", "25–34"
    A35_44 = "35-44", "35–44"
    A45_54 = "45-54", "45–54"
    A55_64 = "55-64", "55–64"
    A65_PLUS = "65+", "65+"


class Gender(models.TextChoices):
    FEMALE = "female", "Female"
    MALE = "male", "Male"
    OTHER = "other", "Other / prefer not to say"


class Region(models.TextChoices):
    """The 12 UK ITL1 regions."""

    NORTH_EAST = "north_east", "North East"
    NORTH_WEST = "north_west", "North West"
    YORKSHIRE = "yorkshire", "Yorkshire and the Humber"
    EAST_MIDLANDS = "east_midlands", "East Midlands"
    WEST_MIDLANDS = "west_midlands", "West Midlands"
    EAST_OF_ENGLAND = "east_of_england", "East of England"
    LONDON = "london", "London"
    SOUTH_EAST = "south_east", "South East"
    SOUTH_WEST = "south_west", "South West"
    WALES = "wales", "Wales"
    SCOTLAND = "scotland", "Scotland"
    NORTHERN_IRELAND = "northern_ireland", "Northern Ireland"


class FuelType(models.TextChoices):
    PETROL = "petrol", "Petrol"
    DIESEL = "diesel", "Diesel"
    HYBRID = "hybrid", "Hybrid"
    PLUGIN_HYBRID = "plugin_hybrid", "Plug-in hybrid"
    ELECTRIC = "electric", "Electric"


class IntentWindow(models.TextChoices):
    """When the respondent expects to buy their next car."""

    M0_6 = "0-6m", "Within 6 months"
    M6_12 = "6-12m", "6–12 months"
    M12_PLUS = "12m+", "More than 12 months"
    NONE = "none", "No plans"
