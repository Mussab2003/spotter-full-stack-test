"""Fixed settings for tests, whatever the developer's own .env says."""

import os

os.environ.update(
    DJANGO_DEBUG="false",
    DJANGO_SECRET_KEY="test-only",
    DJANGO_SSL_REDIRECT="false",
    DJANGO_ALLOWED_HOSTS="testserver",
    CORS_ALLOWED_ORIGINS="https://app.example",
    TRUSTED_PROXIES="0",
    API_RATE_LIMIT="1000/min",
    REDIS_URL="",
    TOMTOM_API_KEY="",  # never use the developer's real keys
    OPEN_METEO_API_KEY="",
    WEATHER_CONTACT="",
)

from config.settings import *  # noqa: E402, F403
