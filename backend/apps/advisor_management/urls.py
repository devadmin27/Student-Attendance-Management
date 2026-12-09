"""Advisor Management API routes."""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.advisor_management import views

router = DefaultRouter()
router.register("groups", views.AdvisorGroupViewSet, basename="advisor-group")

urlpatterns = [
    path("", include(router.urls)),
]
