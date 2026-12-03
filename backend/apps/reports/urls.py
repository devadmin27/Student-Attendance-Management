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
        "reports/attendance/comparison/",
        views.AttendanceComparisonView.as_view(),
        name="report-attendance-comparison",
    ),
    path(
        "reports/attendance/export/",
        views.AttendanceReportExportView.as_view(),
        name="report-attendance-export",
    ),
    path(
        "reports/students/<uuid:student_id>/",
        views.StudentReportDetailView.as_view(),
        name="report-student-detail",
    ),
    path(
        "reports/offerings/<uuid:offering_id>/",
        views.OfferingReportDetailView.as_view(),
        name="report-offering-detail",
    ),
    path("reports/leaves/summary/", views.LeaveSummaryView.as_view(), name="report-leaves-summary"),
]
