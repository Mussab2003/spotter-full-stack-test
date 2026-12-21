"""One settings file for every environment; the differences are environment variables.

Defaults are the safe production choice. `.env.example` lists every variable.
There is no database: the API stores nothing, it only caches third-party answers.
"""

from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

from config import env

BASE_DIR = Path(__file__).resolve().parent.parent
# Real environment variables win over the file, so hosting needs no .env.
load_dotenv(BASE_DIR / ".env")

# --- Core

DEBUG = env.flag("DJANGO_DEBUG", False)
SECRET_KEY = env.text("DJANGO_SECRET_KEY", "insecure-development-key" if DEBUG else "")
if not SECRET_KEY:
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY, or DJANGO_DEBUG=true for local development.")
ALLOWED_HOSTS = env.items("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
APPEND_SLASH = False
DATABASES = {}
USE_TZ = True
TIME_ZONE = "UTC"

INSTALLED_APPS = [
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "trips",
]
MIDDLEWARE = [
    "common.middleware.RequestLogMiddleware",
    "common.middleware.HealthCheckMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
# Only the API documentation page uses a template.
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]

# --- Security
# There are no cookies or logins, so CSRF and session settings do not apply.

SILENCED_SYSTEM_CHECKS = ["security.W003"]  # the CSRF middleware is left out on purpose

CORS_ALLOWED_ORIGINS = env.items("CORS_ALLOWED_ORIGINS")
CORS_URLS_REGEX = r"^/api/"
X_FRAME_OPTIONS = "DENY"

SECURE_SSL_REDIRECT = env.flag("DJANGO_SSL_REDIRECT", not DEBUG)
SECURE_HSTS_SECONDS = env.integer("DJANGO_HSTS_SECONDS", 0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.flag("DJANGO_HSTS_INCLUDE_SUBDOMAINS", False)
# How many reverse proxies stand in front of the app. Their forwarded headers are
# trusted only when this is set, because otherwise any client could forge them.
TRUSTED_PROXIES = env.integer("TRUSTED_PROXIES", 0)
if TRUSTED_PROXIES:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# --- Cache
# Redis shares routes, forecasts and rate limits between worker processes.

REDIS_URL = env.text("REDIS_URL")
if REDIS_URL:
    _cache = {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
        # A stuck Redis must not stall requests; the app works without it.
        "OPTIONS": {"socket_connect_timeout": 1, "socket_timeout": 2},
    }
else:
    _cache = {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 5000},
    }
CACHES = {"default": {**_cache, "KEY_PREFIX": "trucks"}}

# --- API

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["common.limits.SmallJSONParser"],
    "DEFAULT_THROTTLE_CLASSES": ["common.limits.ClientRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"client": env.text("API_RATE_LIMIT", "30/min"), "suggestions": "120/min"},
    "NUM_PROXIES": TRUSTED_PROXIES,
    "EXCEPTION_HANDLER": "common.errors.exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}
SPECTACULAR_SETTINGS = {
    "TITLE": "Weather-Aware Truck Routing API",
    "DESCRIPTION": "Weather-aware truck routes: plans, risk by checkpoint, and a 48-hour corridor forecast.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {"RiskLabelEnum": "trips.serializers.RISK_LABELS"},
    # Highlighting a large response freezes the browser tab.
    "SWAGGER_UI_SETTINGS": {"syntaxHighlight": False},
}

# --- Third-party services
# The defaults are free public servers. Point these at paid or self-hosted ones for real traffic.

TOMTOM_API_KEY = env.text("TOMTOM_API_KEY")
TOMTOM_URL = env.url("TOMTOM_URL", "https://api.tomtom.com")
VALHALLA_URL = env.url("VALHALLA_URL", "https://valhalla1.openstreetmap.de")
OSRM_URL = env.url("OSRM_URL", "https://router.project-osrm.org")
PHOTON_URL = env.url("PHOTON_URL", "https://photon.komoot.io")
OPEN_METEO_URL = env.url("OPEN_METEO_URL", "https://api.open-meteo.com")
OPEN_METEO_API_KEY = env.text("OPEN_METEO_API_KEY")  # only for their paid servers
MET_NORWAY_URL = env.url("MET_NORWAY_URL", "https://api.met.no")
NWS_URL = env.url("NWS_URL", "https://api.weather.gov")
WEATHER_CONTACT = env.text("WEATHER_CONTACT")  # sent only to the two services above, which ask for one

# --- Logging: one line per event on stdout, each with its request ID

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "common.middleware.RequestIdFilter"}},
    "formatters": {
        "line": {"format": "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "filters": ["request_id"],
            "formatter": "line",
        },
    },
    "root": {"handlers": ["console"], "level": env.text("LOG_LEVEL", "INFO").upper()},
    "loggers": {
        # urllib3's debug output prints full URLs, which can contain an API key.
        "urllib3": {"level": "INFO"},
        # RequestLogMiddleware already reports every response.
        "django.request": {"level": "ERROR"},
        "django.server": {"level": "ERROR", "handlers": ["console"], "propagate": False},
    },
}
