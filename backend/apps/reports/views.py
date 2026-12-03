"""Attendance reports with server-side filtering, aggregation and CSV export.

Phase 1 of the Reporting/Analytics module. All figures come from
``apps.reports.services`` which derives them from authoritative attendance and
leave rows at request time (no mock data, no denormalised summaries).
"""
from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import log_audit
from common.csvutils import rows_to_csv_bytes
from common.pagination import StandardPagination
from common.permissions import IsAdmin, IsAdminOrInstructor
from common.responses import paginated_success_response, success_response

from . import services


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
