from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("api/v1/trips/", include("trips.urls")),
    path("api/schema", SpectacularAPIView.as_view(throttle_classes=[]), name="schema"),
    path("api/docs", SpectacularSwaggerView.as_view(url_name="schema", throttle_classes=[]), name="docs"),
]

handler404 = "common.errors.not_found"
handler500 = "common.errors.server_error"
