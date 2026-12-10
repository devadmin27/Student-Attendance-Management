"""Advisor Management API routes."""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.advisor_management import views

router = DefaultRouter()
router.register("groups", views.AdvisorGroupViewSet, basename="advisor-group")

urlpatterns = [
    path("executive-summary/", views.ExecutiveSummaryView.as_view(), name="advisor-executive-summary"),
    path("me/groups/", views.MeGroupsView.as_view(), name="advisor-me-groups"),
    path("me/students/", views.MeStudentsView.as_view(), name="advisor-me-students"),
    path("me/dashboard/summary/", views.MeDashboardSummaryView.as_view(), name="advisor-me-dashboard-summary"),
    path(
        "me/students/<uuid:student_profile_id>/profile/",
        views.MeStudentProfileView.as_view(),
        name="advisor-me-student-profile",
    ),
    path("", include(router.urls)),
]
