from django.apps import AppConfig


class SurveyConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "survey"

    def ready(self):
        # Connect listeners here, once the app registry is loaded.
        from .alerts import on_wave_loaded
        from .signals import wave_loaded

        wave_loaded.connect(on_wave_loaded, dispatch_uid="alerts-on-wave-loaded")
