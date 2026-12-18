from django.urls import path

from .views import HeatmapView, PlanView

urlpatterns = [
    path("plan", PlanView.as_view(), name="trip-plan"),
    path("heatmap", HeatmapView.as_view(), name="trip-heatmap"),
]
