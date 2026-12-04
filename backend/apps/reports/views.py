"""Attendance reports with server-side filtering, aggregation and CSV export.

Phase 1 of the Reporting/Analytics module. All figures come from
``apps.reports.services`` which derives them from authoritative attendance and
leave rows at request time (no mock data, no denormalised summaries).
"""
from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import log_audit
from common.csvutils import rows_to_csv_bytes
from common.pagination import StandardPagination
from common.permissions import IsAdmin, IsAdminOrInstructor
from common.responses import paginated_success_response, success_response

from . import dashboards
from . import services
from . import risk as risk_service
from .models import AttendanceRiskRule
from .serializers import (
    InterventionCreateSerializer,
    InterventionUpdateSerializer,
    RiskRuleSerializer,
)


class AttendanceReportDataSerializer(serializers.Serializer):
    data = serializers.JSONField(help_text="รายงานอัตราการเข้าเรียนตามสูตร spec §11.1")


class ReportQuerySerializer(serializers.Serializer):
    """Documented query parameters for report endpoints (schema only)."""

    course_offering = serializers.UUIDField(required=False)
    term = serializers.UUIDField(required=False)
    course = serializers.UUIDField(required=False)
    program = serializers.UUIDField(required=False)
    class_group = serializers.UUIDField(required=False)
    student = serializers.UUIDField(required=False)
    search = serializers.CharField(required=False)
    academic_year = serializers.IntegerField(required=False)
    semester = serializers.ChoiceField(choices=["1", "2", "3"], required=False)
    class_year = serializers.IntegerField(required=False)
    month = serializers.CharField(required=False, help_text="YYYY-MM")
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    page = serializers.IntegerField(required=False)
    page_size = serializers.IntegerField(required=False)


class AttendanceReportView(APIView):
    """Per-student report — only CLOSED sessions count toward rates.

    Attendance-rate formula:
      rate = (present + late) / (present + late + absent + excused) * 100
      — Open/Cancelled/Scheduled sessions are excluded entirely.
    """

    permission_classes = [IsAdminOrInstructor]

    @extend_schema(
        parameters=[ReportQuerySerializer],
        responses=AttendanceReportDataSerializer,
        summary="รายงานอัตราการเข้าเรียนรายนักศึกษา (นับเฉพาะคาบปิดแล้ว)",
    )
    def get(self, request):
        filters = services.parse_filters(request.query_params)
        queryset, total_sessions = services.student_report_queryset(
            request.user, filters
        )

        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        rows = [
            services.serialize_student_row(row)
            for row in (page if page is not None else queryset)
        ]
        payload = {
            "rows": rows,
            "total_closed_sessions": total_sessions,
            "formula": services.ATTENDANCE_FORMULA,
            "note": services.ATTENDANCE_NOTE,
        }
        if page is not None:
            return paginated_success_response(
                payload, paginator, "โหลดรายงานการเข้าเรียนสำเร็จ"
            )
        return success_response(payload, "โหลดรายงานการเข้าเรียนสำเร็จ")


class AttendanceReportSummaryView(APIView):
    """Aggregated report by course / class group / program / month / term / year."""

    permission_classes = [IsAdminOrInstructor]

    @extend_schema(
        parameters=[ReportQuerySerializer],
        responses=AttendanceReportDataSerializer,
        summary="รายงานสรุปการเข้าเรียนตามมิติ",
    )
    def get(self, request):
        filters = services.parse_filters(request.query_params)
        dimension = (request.query_params.get("dimension") or "course").strip()
        rows = services.dimension_summary(request.user, dimension, filters)
        return success_response(
            {
                "dimension": dimension,
                "rows": rows,
                "formula": services.ATTENDANCE_FORMULA,
                "note": services.ATTENDANCE_NOTE,
            },
            "โหลดรายงานสรุปสำเร็จ",
        )


class AttendanceTrendsView(APIView):
    """Monthly / term / academic-year attendance trends."""

    permission_classes = [IsAdminOrInstructor]

    @extend_schema(
        parameters=[ReportQuerySerializer],
        responses=AttendanceReportDataSerializer,
        summary="แนวโน้มการเข้าเรียนตามช่วงเวลา",
    )
    def get(self, request):
        filters = services.parse_filters(request.query_params)
        granularity = (request.query_params.get("granularity") or "month").strip()
        rows = services.trend_rows(request.user, granularity, filters)
        return success_response(
            {
                "granularity": granularity,
                "rows": rows,
                "formula": services.ATTENDANCE_FORMULA,
                "note": services.ATTENDANCE_NOTE,
            },
            "โหลดแนวโน้มการเข้าเรียนสำเร็จ",
        )


class AttendanceComparisonView(APIView):
    """Month-over-month / term-over-term / year-over-year comparison."""

    permission_classes = [IsAdminOrInstructor]

    @extend_schema(
        parameters=[ReportQuerySerializer],
        responses=AttendanceReportDataSerializer,
        summary="เปรียบเทียบอัตราการเข้าเรียนระหว่างช่วงเวลา",
    )
    def get(self, request):
        filters = services.parse_filters(request.query_params)
        mode = (request.query_params.get("mode") or "month").strip()
        rows = services.comparison_rows(request.user, mode, filters)
        return success_response(
            {
                "mode": mode,
                "rows": rows,
                "formula": services.ATTENDANCE_FORMULA,
                "note": services.ATTENDANCE_NOTE,
            },
            "โหลดข้อมูลเปรียบเทียบสำเร็จ",
        )


class StudentReportDetailView(APIView):
    """Individual student drill-down (spec §4).

    Admins see any student, instructors only students enrolled in their own
    offerings, and students only themselves.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[ReportQuerySerializer],
        responses=AttendanceReportDataSerializer,
        summary="รายงานรายละเอียดนักศึกษา (รายวิชา/แนวโน้ม/ประวัติการลา)",
    )
    def get(self, request, student_id):
        filters = services.parse_filters(request.query_params)
        return success_response(
            services.student_detail(request.user, student_id, filters),
            "โหลดรายละเอียดนักศึกษาสำเร็จ",
        )


class OfferingReportDetailView(APIView):
    """Course-section drill-down: sessions + enrolled students (spec §5)."""

    permission_classes = [IsAdminOrInstructor]

    @extend_schema(
        parameters=[ReportQuerySerializer],
        responses=AttendanceReportDataSerializer,
        summary="รายงานรายวิชาที่เปิดสอน (คาบเรียนและรายนักศึกษา)",
    )
    def get(self, request, offering_id):
        filters = services.parse_filters(request.query_params)
        return success_response(
            services.offering_detail(request.user, offering_id, filters),
            "โหลดรายละเอียดรายวิชาสำเร็จ",
        )


class LeaveSummaryView(APIView):
    """Approved leave statistics (days by type / month / program)."""

    permission_classes = [IsAdmin]

    @extend_schema(
        parameters=[ReportQuerySerializer],
        responses=AttendanceReportDataSerializer,
        summary="สรุปสถิติการลา (เฉพาะคำร้องที่อนุมัติแล้ว)",
    )
    def get(self, request):
        filters = services.parse_filters(request.query_params)
        return success_response(
            services.leave_summary(request.user, filters),
            "โหลดสถิติการลาสำเร็จ",
        )


class AttendanceReportExportView(APIView):
    """CSV export — sanitized against formula injection (spec §16)."""

    permission_classes = [IsAdminOrInstructor]

    @extend_schema(
        parameters=[ReportQuerySerializer],
        responses={(200, "text/csv"): None},
        summary="ส่งออกรายงาน CSV (ป้องกัน formula injection)",
    )
    def get(self, request):
        filters = services.parse_filters(request.query_params)
        rows = services.student_report_rows(request.user, filters)
        csv_bytes = rows_to_csv_bytes(
            [
                "student_code",
                "name",
                "program",
                "class_group",
                "present",
                "late",
                "absent",
                "excused",
                "eligible_sessions",
                "attendance_rate_%",
            ],
            [
                [
                    row["student_code"],
                    row["student_name"],
                    row["program_name"],
                    row["class_group_name"],
                    row["present"],
                    row["late"],
                    row["absent"],
                    row["excused"],
                    row["eligible_sessions"],
                    row["attendance_rate"],
                ]
                for row in rows
            ],
        )
        log_audit(
            request.user,
            "report_export",
            "attendance_report",
            metadata={
                "filters": {
                    key: str(value) for key, value in filters.items()
                },
                "row_count": len(rows),
            },
            request=request,
        )
        response = HttpResponse(csv_bytes, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            'attachment; filename="attendance_report.csv"'
        )
        return response


# ---------------------------------------------------------------------------
# Phase 3 — at-risk detection & student support
# ---------------------------------------------------------------------------
class RiskRuleListView(APIView):
    """List/create configurable risk rules (admin only)."""

    permission_classes = [IsAdmin]

    @extend_schema(
        responses=AttendanceReportDataSerializer,
        summary="รายการกฎประเมินความเสี่ยง",
    )
    def get(self, request):
        rules = AttendanceRiskRule.objects.select_related(
            "program", "class_group", "academic_term"
        ).order_by("name")
        return success_response(
            {
                "rules": RiskRuleSerializer(rules, many=True).data,
                "defaults": risk_service.DEFAULT_RULE,
                "note": risk_service.RISK_NOTE,
            },
            "โหลดกฎความเสี่ยงสำเร็จ",
        )

    @extend_schema(
        request=RiskRuleSerializer,
        responses=AttendanceReportDataSerializer,
        summary="สร้างกฎประเมินความเสี่ยง",
    )
    def post(self, request):
        serializer = RiskRuleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rule = serializer.save(created_by=request.user)
        log_audit(
            request.user,
            "risk_rule_create",
            "attendance_risk_rule",
            rule.pk,
            metadata={"name": rule.name},
            request=request,
        )
        return success_response(
            RiskRuleSerializer(rule).data,
            "สร้างกฎความเสี่ยงสำเร็จ",
            http_status=status.HTTP_201_CREATED,
        )


class RiskRuleDetailView(APIView):
    """Read/update/delete a single risk rule (admin only)."""

    permission_classes = [IsAdmin]

    def _get_rule(self, rule_id):
        rule = AttendanceRiskRule.objects.select_related(
            "program", "class_group", "academic_term"
        ).filter(pk=rule_id).first()
        if rule is None:
            raise NotFound("ไม่พบกฎความเสี่ยง")
        return rule

    @extend_schema(
        request=RiskRuleSerializer,
        responses=AttendanceReportDataSerializer,
        summary="แก้ไขกฎประเมินความเสี่ยง",
    )
    def patch(self, request, rule_id):
        rule = self._get_rule(rule_id)
        serializer = RiskRuleSerializer(rule, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        rule = serializer.save()
        log_audit(
            request.user,
            "risk_rule_update",
            "attendance_risk_rule",
            rule.pk,
            metadata={"name": rule.name},
            request=request,
        )
        return success_response(
            RiskRuleSerializer(rule).data, "แก้ไขกฎความเสี่ยงสำเร็จ"
        )

    @extend_schema(
        responses=AttendanceReportDataSerializer,
        summary="ลบกฎประเมินความเสี่ยง",
    )
    def delete(self, request, rule_id):
        rule = self._get_rule(rule_id)
        name = rule.name
        rule.delete()
        log_audit(
            request.user,
            "risk_rule_delete",
            "attendance_risk_rule",
            rule_id,
            metadata={"name": name},
            request=request,
        )
        return success_response(None, "ลบกฎความเสี่ยงสำเร็จ")


class AtRiskListView(APIView):
    """At-risk students (spec §7) with reasons and metrics."""

    permission_classes = [IsAdminOrInstructor]

    @extend_schema(
        parameters=[ReportQuerySerializer],
        responses=AttendanceReportDataSerializer,
        summary="รายชื่อนักศึกษาเสี่ยง/เฝ้าระวัง พร้อมเหตุผล",
    )
    def get(self, request):
        filters = services.parse_filters(request.query_params)
        level = risk_service.parse_risk_level(request.query_params.get("risk_level"))
        rows, counts = risk_service.risk_rows(request.user, filters, level)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        payload = {
            "rows": page if page is not None else rows,
            "counts": counts,
            "risk_level_filter": level,
            "formula": risk_service.RISK_FORMULA,
            "note": risk_service.RISK_NOTE,
        }
        if page is not None:
            return paginated_success_response(
                payload, paginator, "โหลดรายชื่อนักศึกษาเสี่ยงสำเร็จ"
            )
        return success_response(payload, "โหลดรายชื่อนักศึกษาเสี่ยงสำเร็จ")


class StudentRiskDetailView(APIView):
    """Risk detail with reasons, per-course/monthly breakdown and case history."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[ReportQuerySerializer],
        responses=AttendanceReportDataSerializer,
        summary="รายละเอียดความเสี่ยงรายนักศึกษา",
    )
    def get(self, request, student_id):
        filters = services.parse_filters(request.query_params)
        return success_response(
            risk_service.student_risk_detail(request.user, student_id, filters),
            "โหลดรายละเอียดความเสี่ยงสำเร็จ",
        )


class RiskAssessmentHistoryView(APIView):
    """Historic risk assessment snapshots (spec §7 rule 8)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses=AttendanceReportDataSerializer,
        summary="ประวัติการประเมินความเสี่ยง",
    )
    def get(self, request, student_id):
        rows = risk_service.risk_assessment_history(request.user, student_id)
        return success_response(
            {"rows": rows}, "โหลดประวัติการประเมินความเสี่ยงสำเร็จ"
        )


class RiskRecalculateView(APIView):
    """Recompute risk for the caller's scope and keep changed snapshots."""

    permission_classes = [IsAdminOrInstructor]

    @extend_schema(
        parameters=[ReportQuerySerializer],
        responses=AttendanceReportDataSerializer,
        summary="คำนวณความเสี่ยงใหม่ตามตัวกรอง",
    )
    def post(self, request):
        filters = services.parse_filters(request.data)
        result = risk_service.recalculate(request.user, filters)
        log_audit(
            request.user,
            "risk_recalculate",
            "attendance_risk_assessment",
            metadata={
                "filters": {key: str(value) for key, value in filters.items()},
                **result,
            },
            request=request,
        )
        return success_response(result, "คำนวณความเสี่ยงใหม่สำเร็จ")


def _get_intervention(user, intervention_id):
    return risk_service.get_intervention(user, intervention_id)


class InterventionListView(APIView):
    """Student support cases: list + open a new case."""

    permission_classes = [IsAdminOrInstructor]

    @extend_schema(
        parameters=[ReportQuerySerializer],
        responses=AttendanceReportDataSerializer,
        summary="รายการเคสช่วยเหลือนักศึกษา",
    )
    def get(self, request):
        filters = services.parse_filters(request.query_params)
        queryset = risk_service.list_interventions(
            request.user,
            filters,
            status_filter=(request.query_params.get("status") or "").strip() or None,
            risk_level=(request.query_params.get("risk_level") or "").strip() or None,
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        items = page if page is not None else list(queryset)
        payload = {
            "rows": [risk_service.serialize_intervention(item) for item in items],
        }
        if page is not None:
            return paginated_success_response(
                payload, paginator, "โหลดเคสช่วยเหลือสำเร็จ"
            )
        return success_response(payload, "โหลดเคสช่วยเหลือสำเร็จ")

    @extend_schema(
        request=InterventionCreateSerializer,
        responses=AttendanceReportDataSerializer,
        summary="เปิดเคสช่วยเหลือนักศึกษา",
    )
    def post(self, request):
        serializer = InterventionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        intervention = risk_service.create_intervention(
            request.user, serializer.validated_data
        )
        log_audit(
            request.user,
            "intervention_create",
            "student_intervention",
            intervention.pk,
            metadata={
                "student_id": str(intervention.student_id),
                "risk_level": intervention.risk_level,
                "status": intervention.status,
            },
            request=request,
        )
        return success_response(
            risk_service.serialize_intervention(intervention),
            "เปิดเคสช่วยเหลือสำเร็จ",
            http_status=status.HTTP_201_CREATED,
        )


class InterventionDetailView(APIView):
    """Read/update a student support case; every update appends history."""

    permission_classes = [IsAdminOrInstructor]

    @extend_schema(
        request=InterventionUpdateSerializer,
        responses=AttendanceReportDataSerializer,
        summary="รายละเอียด/อัปเดตเคสช่วยเหลือ",
    )
    def get(self, request, intervention_id):
        intervention = _get_intervention(request.user, intervention_id)
        return success_response(
            risk_service.serialize_intervention(intervention),
            "โหลดเคสช่วยเหลือสำเร็จ",
        )

    @extend_schema(
        request=InterventionUpdateSerializer,
        responses=AttendanceReportDataSerializer,
        summary="อัปเดตเคสช่วยเหลือ",
    )
    def patch(self, request, intervention_id):
        intervention = _get_intervention(request.user, intervention_id)
        serializer = InterventionUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        intervention = risk_service.update_intervention(
            request.user, intervention, serializer.validated_data
        )
        log_audit(
            request.user,
            "intervention_update",
            "student_intervention",
            intervention.pk,
            metadata={
                "student_id": str(intervention.student_id),
                "status": intervention.status,
            },
            request=request,
        )
        return success_response(
            risk_service.serialize_intervention(intervention),
            "อัปเดตเคสช่วยเหลือสำเร็จ",
        )


class InterventionHistoryView(APIView):
    """Append-only history trail for a student support case."""

    permission_classes = [IsAdminOrInstructor]

    @extend_schema(
        responses=AttendanceReportDataSerializer,
        summary="ประวัติการดำเนินการของเคสช่วยเหลือ",
    )
    def get(self, request, intervention_id):
        intervention = _get_intervention(request.user, intervention_id)
        return success_response(
            {"rows": risk_service.intervention_history(request.user, intervention)},
            "โหลดประวัติเคสช่วยเหลือสำเร็จ",
        )


# ---------------------------------------------------------------------------
# Phase 4 — role dashboards
# ---------------------------------------------------------------------------
class RoleDashboardView(APIView):
    """Role-scoped dashboard shared by advisor, program head and instructor.

    Advisors and program heads are instructor accounts granted scope through
    active ``LeaveRoleAssignment`` rows; the payload reports those capabilities
    so the UI can show the right sections without inventing new roles.
    """

    permission_classes = [IsAdminOrInstructor]

    @extend_schema(
        parameters=[ReportQuerySerializer],
        responses=AttendanceReportDataSerializer,
        summary="แดชบอร์ดตามบทบาท (อาจารย์/ที่ปรึกษา/หัวหน้าหน่วยหลักสูตร)",
    )
    def get(self, request):
        filters = services.parse_filters(request.query_params)
        payload = dashboards.build_role_dashboard(request.user, filters)
        return success_response(payload, "โหลดแดชบอร์ดตามบทบาทสำเร็จ")


class ExecutiveDashboardView(APIView):
    """Institution-level dashboard (spec §2 Executive Dashboard)."""

    permission_classes = [IsAdmin]

    @extend_schema(
        parameters=[ReportQuerySerializer],
        responses=AttendanceReportDataSerializer,
        summary="แดชบอร์ดภาพรวมระดับสถาบัน",
    )
    def get(self, request):
        filters = services.parse_filters(request.query_params)
        payload = dashboards.build_executive_dashboard(request.user, filters)
        return success_response(payload, "โหลดแดชบอร์ดภาพรวมสำเร็จ")
