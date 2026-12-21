import os
import threading

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()

from providers.geocoding import warm_up  # noqa: E402 - needs the settings loaded above

# In the background, so the server can answer health checks meanwhile.
threading.Thread(target=warm_up, daemon=True).start()
