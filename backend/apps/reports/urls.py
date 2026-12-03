from django.urls import path

from apps.reports import views

urlpatterns = [
    path("reports/attendance/", views.AttendanceReportView.as_view(), name="report-attendance"),
    path(
        "reports/attendance/summary/",
        views.AttendanceReportSummaryView.as_view(),
        name="report-attendance-summary",
    ),
    path(
        "reports/attendance/trends/",
        views.AttendanceTrendsView.as_view(),
        name="report-attendance-trends",
    ),
    path(
        "reports/attendance/export/",
        views.AttendanceReportExportView.as_view(),
        name="report-attendance-export",
    ),
    path("reports/leaves/summary/", views.LeaveSummaryView.as_view(), name="report-leaves-summary"),
]
