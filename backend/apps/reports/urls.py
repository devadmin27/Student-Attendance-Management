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
    # Phase 3 — at-risk detection & student support
    path("reports/risk/rules/", views.RiskRuleListView.as_view(), name="report-risk-rules"),
    path(
        "reports/risk/rules/<uuid:rule_id>/",
        views.RiskRuleDetailView.as_view(),
        name="report-risk-rule-detail",
    ),
    path(
        "reports/risk/recalculate/",
        views.RiskRecalculateView.as_view(),
        name="report-risk-recalculate",
    ),
    path(
        "reports/risk/students/",
        views.AtRiskListView.as_view(),
        name="report-risk-students",
    ),
    path(
        "reports/risk/students/<uuid:student_id>/",
        views.StudentRiskDetailView.as_view(),
        name="report-risk-student-detail",
    ),
    path(
        "reports/risk/students/<uuid:student_id>/history/",
        views.RiskAssessmentHistoryView.as_view(),
        name="report-risk-student-history",
    ),
    path(
        "reports/interventions/",
        views.InterventionListView.as_view(),
        name="report-interventions",
    ),
    path(
        "reports/interventions/<uuid:intervention_id>/",
        views.InterventionDetailView.as_view(),
        name="report-intervention-detail",
    ),
    path(
        "reports/interventions/<uuid:intervention_id>/history/",
        views.InterventionHistoryView.as_view(),
        name="report-intervention-history",
    ),
    # Phase 4 — role dashboards
    path(
        "reports/dashboard/role/",
        views.RoleDashboardView.as_view(),
        name="report-dashboard-role",
    ),
    path(
        "reports/dashboard/executive/",
        views.ExecutiveDashboardView.as_view(),
        name="report-dashboard-executive",
    ),
]
