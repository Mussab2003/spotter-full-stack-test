from django.urls import path

from .views import HeatmapView, PlacesView, PlanView

urlpatterns = [
    path("plan", PlanView.as_view(), name="trip-plan"),
    path("places", PlacesView.as_view(), name="trip-places"),
    path("heatmap", HeatmapView.as_view(), name="trip-heatmap"),
]
