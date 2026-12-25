"""Django settings for Sukat.

Kept deliberately small: one app (`survey`), Postgres, DRF with token auth.
Everything that changes between machines comes from environment variables,
so the same code runs on a laptop and on Render:

    SUKAT_DEBUG=0             production mode (then SUKAT_SECRET_KEY is required)
    DATABASE_URL=postgres://  the database (Neon in production)
    SUKAT_ALLOWED_HOSTS       comma-separated host names Django will answer for
    SUKAT_CORS_ORIGINS        comma-separated origins the dashboard is served from
    SUKAT_RATE_IP             requests allowed per IP address (default 300/min)
    SUKAT_RATE_DEMO           demo sign-ins allowed per IP address (default 20/min)
"""

import os
from pathlib import Path

import dj_database_url
from corsheaders.defaults import default_headers
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


DEBUG = os.environ.get("SUKAT_DEBUG", "1") == "1"

# A fixed key is fine on a laptop. In production a missing key must stop the
# app from starting, rather than quietly signing sessions with a public one.
SECRET_KEY = os.environ.get("SUKAT_SECRET_KEY", "dev-only-not-a-secret" if DEBUG else "")
if not SECRET_KEY:
    raise ImproperlyConfigured("Set SUKAT_SECRET_KEY when SUKAT_DEBUG=0.")

ALLOWED_HOSTS = _list("SUKAT_ALLOWED_HOSTS", "localhost,127.0.0.1")
# Render sets this to the service's own host name, e.g. sukat-api.onrender.com.
if os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "corsheaders",
    "rest_framework",
    "rest_framework.authtoken",
    "drf_spectacular",
    "drf_spectacular_sidecar",  # Swagger UI files served locally: no CDN at demo time
    "survey",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Serves the admin and Swagger UI files in production, compressed and cached.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    # Lets the dashboard (a different origin in production) call the API.
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

if os.environ.get("DATABASE_URL"):
    # Production: one URL with host, user, password and options (Neon adds
    # ?sslmode=require). Reuse connections for 60s rather than reconnecting
    # on every request, and check they're still alive before using them,
    # since Neon closes idle connections when it scales to zero.
    DATABASES = {
        "default": dj_database_url.parse(
            os.environ["DATABASE_URL"], conn_max_age=60, conn_health_checks=True
        )
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "HOST": os.environ.get("SUKAT_DB_HOST", "localhost"),
            "PORT": os.environ.get("SUKAT_DB_PORT", "5434"),
            "NAME": os.environ.get("SUKAT_DB_NAME", "sukat"),
            "USER": os.environ.get("SUKAT_DB_USER", "sukat"),
            "PASSWORD": os.environ.get("SUKAT_DB_PASSWORD", "sukat"),
            "CONN_MAX_AGE": 60,
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Europe/London"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"  # `collectstatic` gathers files here for WhiteNoise
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

# The dashboard sends its token in a header, not a cookie, so cross-origin
# requests need no credentials, only these allowed origins.
CORS_ALLOWED_ORIGINS = _list("SUKAT_CORS_ORIGINS", "http://localhost:5173")
CORS_EXPOSE_HEADERS = [
    "X-Total-Count", "X-Truncated",  # read by the CSV export
    "ETag", "X-Cache", "Server-Timing",
]
# The browser revalidates cached answers with If-None-Match (see api/caching.py).
CORS_ALLOW_HEADERS = [*default_headers, "if-none-match"]

if not DEBUG:
    # Render terminates HTTPS in front of Django and says so in this header.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 3600
    SECURE_CONTENT_TYPE_NOSNIFF = True
    CSRF_TRUSTED_ORIGINS = [f"https://{host}" for host in ALLOWED_HOSTS]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    # Token auth for the React app; session auth so the browsable API and the
    # admin work in the browser.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    # Everything is private unless a view says otherwise.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # The live demo is public and everyone shares one demo account, so limit
    # by IP address rather than by user. See survey/api/throttles.py.
    "DEFAULT_THROTTLE_CLASSES": ["survey.api.throttles.IPRateThrottle"],
    # The browser tests raise these: a whole test run comes from one address.
    "DEFAULT_THROTTLE_RATES": {
        "ip": os.environ.get("SUKAT_RATE_IP", "300/min"),
        "demo": os.environ.get("SUKAT_RATE_DEMO", "20/min"),
    },
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Sukat API",
    "DESCRIPTION": "UK car-buyer survey insights (sample data).",
    "VERSION": "0.2.0",
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
}
