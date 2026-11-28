from datetime import datetime

from django import forms
from django.contrib import admin, messages
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path

from .importer import import_wave
from .models import (
    Annotation,
    Brand,
    BrandRating,
    Comment,
    ImportJob,
    Respondent,
    SavedView,
    Notification,
    SummaryBuild,
    Wave,
    WatchedBrand,
)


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
        "weight",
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


class ReadOnlyAdmin(admin.ModelAdmin):
    """Records the app writes itself: viewable, never edited by hand."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(SummaryBuild)
class SummaryBuildAdmin(ReadOnlyAdmin):
    list_display = ["id", "built_at", "respondent_rows", "rating_rows"]


@admin.register(SavedView)
class SavedViewAdmin(admin.ModelAdmin):
    list_display = ["name", "owner", "path", "updated_at"]
    list_select_related = ["owner"]
    search_fields = ["name", "owner__username"]


class WaveUploadForm(forms.Form):
    month = forms.CharField(help_text="The survey month, e.g. 2026-12.", max_length=7)
    file = forms.FileField(help_text="CSV, one row per respondent. Up to 20 MB.")

    def clean_month(self):
        try:
            return datetime.strptime(self.cleaned_data["month"], "%Y-%m").date()
        except ValueError:
            raise forms.ValidationError("Use the format YYYY-MM.") from None


@admin.register(ImportJob)
class ImportJobAdmin(ReadOnlyAdmin):
    """Upload a month of survey answers, and see every past upload."""

    list_display = ["created_at", "month", "filename", "status", "rows", "seconds", "uploaded_by"]
    list_filter = ["status"]
    readonly_fields = [f.name for f in ImportJob._meta.fields]
    change_list_template = "admin/survey/importjob/change_list.html"

    def get_urls(self):
        upload = path(
            "upload/",
            self.admin_site.admin_view(self.upload_view),
            name="survey_importjob_upload",
        )
        return [upload, *super().get_urls()]

    def upload_view(self, request):
        if not request.user.has_perm("survey.add_respondent"):
            messages.error(request, "You need permission to add respondents.")
            return redirect("admin:survey_importjob_changelist")
        form = WaveUploadForm(request.POST or None, request.FILES or None)
        if request.method == "POST" and form.is_valid():
            upload = form.cleaned_data["file"]
            job = import_wave(form.cleaned_data["month"], upload.read(), upload.name, request.user)
            if job.status == ImportJob.Status.DONE:
                messages.success(
                    request, f"Loaded {job.rows:,} respondents for {job.month:%Y-%m}."
                    " Weights and summaries are rebuilt, so the dashboards already show it."
                )
                return redirect("admin:survey_importjob_changelist")
            for error in job.errors:
                form.add_error(None, error)
        latest = Wave.objects.order_by("-month").first()
        context = {
            **self.admin_site.each_context(request),
            "title": "Import a survey month",
            "form": form,
            "latest_wave": latest,
            "opts": self.model._meta,
        }
        return TemplateResponse(request, "admin/survey/importjob/upload.html", context)


@admin.register(WatchedBrand)
class WatchedBrandAdmin(admin.ModelAdmin):
    list_display = ["owner", "brand", "created_at"]
    list_select_related = ["owner", "brand"]


@admin.register(Notification)
class NotificationAdmin(ReadOnlyAdmin):
    list_display = ["created_at", "owner", "brand", "wave", "kind", "change", "read"]
    list_filter = ["kind", "read"]
    list_select_related = ["owner", "brand", "wave"]


@admin.register(Annotation)
class AnnotationAdmin(admin.ModelAdmin):
    list_display = ["wave", "brand", "text", "owner", "created_at"]
    list_select_related = ["owner", "brand", "wave"]
    search_fields = ["text", "owner__username"]


@admin.register(Comment)
class CommentAdmin(ReadOnlyAdmin):
    list_display = ["respondent_id", "theme", "text"]
    list_filter = ["theme"]
    search_fields = ["text"]
    show_full_result_count = False  # counting every comment on each page load is slow
