from django.contrib import admin

from .models import Brand, BrandRating, Respondent, Wave


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ["name", "slug"]


@admin.register(Wave)
class WaveAdmin(admin.ModelAdmin):
    list_display = ["label"]


@admin.register(Respondent)
class RespondentAdmin(admin.ModelAdmin):
    list_display = [
        "id", "wave", "age_band", "gender", "region", "fuel_type", "current_brand", "nps",
    ]
    list_filter = ["wave", "age_band", "gender", "region", "fuel_type", "current_brand"]
    # Join wave and brand in the same query instead of one query per row (N+1).
    list_select_related = ["wave", "current_brand"]
    # Counting a million rows on every page load is slow; skip the exact total.
    show_full_result_count = False


@admin.register(BrandRating)
class BrandRatingAdmin(admin.ModelAdmin):
    list_display = ["respondent_id", "rated_brand", "aware", "considered", "preferred"]
    list_filter = ["rated_brand", "aware", "considered", "preferred"]
    list_select_related = ["rated_brand"]
    raw_id_fields = ["respondent"]
    show_full_result_count = False
