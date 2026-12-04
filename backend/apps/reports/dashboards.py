"""Role dashboards for Reporting Phase 4.

The executive, advisor, program-head and instructor views all reuse the same
authoritative services as Phases 1–3. Nothing here writes derived numbers to
the database: an attendance correction or risk-rule change is reflected on the
next request.

Scope rules
-----------
* ``admin`` — institution-wide.
* ``instructor`` — own offerings **plus** students granted by an active
  ``LeaveRoleAssignment`` (advisor / program head), reusing
  ``risk.risk_scope_students``.
* ``student`` — not supported by this module (the student dashboard is
  separate and self-scoped).
"""
from __future__ import annotations

from django.utils import timezone

from apps.accounts.models import InstructorProfile, StudentProfile
from apps.academics.models import Program
from apps.attendance.models import AttendanceSession
from apps.courses.models import Course, CourseOffering
from apps.leaves.models import LeaveRequest, LeaveRoleAssignment

from . import risk as risk_service
from . import services
from .models import StudentIntervention

ATTENTION_LEVELS = ("at_risk", "high_risk")

ROLE_LABELS = {
    "admin": "ผู้ดูแลระบบ",
    "instructor": "อาจารย์",
    "student": "นักศึกษา",
}


# ---------------------------------------------------------------------------
# Viewer + scope
# ---------------------------------------------------------------------------
def _assignment_payload(assignment: LeaveRoleAssignment) -> dict:
    term_label = ""
    if assignment.academic_term_id:
        term = assignment.academic_term
        term_label = f"{term.academic_year}/{term.semester}"
    return {
        "id": str(assignment.pk),
        "role_type": assignment.role_type,
        "role_type_display": assignment.get_role_type_display(),
        "program_id": str(assignment.program_id)
        if assignment.program_id
        else None,
        "program_name": assignment.program.program_name
        if assignment.program_id
        else None,
        "class_group_id": str(assignment.class_group_id)
        if assignment.class_group_id
        else None,
        "class_group_name": assignment.class_group.group_name
        if assignment.class_group_id
        else None,
        "academic_term_id": str(assignment.academic_term_id)
        if assignment.academic_term_id
        else None,
        "term_label": term_label,
    }


def viewer_context(user) -> dict:
    """Return the caller's dashboard capabilities and workflow assignments."""
    assignments = list(
        LeaveRoleAssignment.objects.filter(user=user, is_active=True)
        .select_related("program", "class_group", "academic_term")
        .order_by("role_type")
    )
    advisor = [item for item in assignments if item.role_type == "advisor"]
    program_head = [item for item in assignments if item.role_type == "program_head"]
    final_approver = [
        item for item in assignments if item.role_type == "final_approver"
    ]
    global_scope = any(
        not (item.program_id or item.class_group_id or item.academic_term_id)
        for item in advisor + program_head
    )
    role = getattr(user, "role", None)
    return {
        "role": role,
        "role_label": ROLE_LABELS.get(role, role or "-"),
        "is_advisor": bool(advisor),
        "is_program_head": bool(program_head),
        "is_final_approver": bool(final_approver),
        "institution_wide": role == "admin" or global_scope,
        "can_configure_rules": role == "admin",
        "assignments": [_assignment_payload(item) for item in assignments],
    }


def _scoped_students(user, filters: dict):
    return risk_service._filter_students(
        risk_service.risk_scope_students(user), filters
    )


def _scope_payload(students) -> dict:
    rows = students.values(
        "program__program_name", "class_group__group_name"
    ).distinct()
    programs = sorted(
        {row["program__program_name"] for row in rows if row["program__program_name"]}
    )
    class_groups = sorted(
        {
            row["class_group__group_name"]
            for row in rows
            if row["class_group__group_name"]
        }
    )
    return {
        "students": students.count(),
        "programs": programs,
        "class_groups": class_groups,
    }


# ---------------------------------------------------------------------------
# Risk + intervention aggregates
# ---------------------------------------------------------------------------
def _risk_summary_row(row: dict) -> dict:
    return {
        "student_id": row["student_id"],
        "student_code": row["student_code"],
        "student_name": row["student_name"],
        "program_name": row["program_name"],
        "class_group_name": row["class_group_name"],
        "academic_year_level": row["academic_year_level"],
        "attendance_rate": row["attendance_rate"],
        "risk_level": row["risk_level"],
        "risk_level_display": row["risk_level_display"],
        "counts": row["counts"],
        "reasons": row["reasons"],
        "indicators": row["indicators"],
    }


def risk_overview(user, filters: dict, limit: int = 20) -> dict:
    """Risk distribution, indicators and the students needing attention."""
    rows, _ = risk_service._compute_rows(user, filters)
    counts = risk_service.risk_level_counts(rows)
    attention = [row for row in rows if row["risk_level"] in ATTENTION_LEVELS]

    def _reason_present(code: str) -> int:
        return sum(
            1
            for row in rows
            if any(reason["code"] == code for reason in row["reasons"])
        )

    frequent = sum(
        1
        for row in rows
        if row["rule"]["frequent_absence_threshold"]
        and row["indicators"]["frequent_absences"]
        >= row["rule"]["frequent_absence_threshold"]
    )
    consecutive = sum(
        1
        for row in rows
        if row["rule"]["consecutive_absence_threshold"]
        and row["indicators"]["consecutive_absences"]
        >= row["rule"]["consecutive_absence_threshold"]
    )
    return {
        "counts": counts,
        "total_students": len(rows),
        "attention_total": len(attention),
        "indicator_totals": {
            "students_with_reasons": sum(1 for row in rows if row["reasons"]),
            "frequent_absence_students": frequent,
            "consecutive_absence_students": consecutive,
            "pending_leave_students": _reason_present("pending_leave"),
            "declining_students": _reason_present("decline"),
        },
        "attention": [
            _risk_summary_row(row) for row in attention[: max(limit, 1)]
        ],
        "formula": risk_service.RISK_FORMULA,
        "note": risk_service.RISK_NOTE,
    }


def intervention_overview(user, filters: dict, limit: int = 5) -> dict:
    """Support-case counts by status plus the most recently updated cases."""
    items = list(risk_service.list_interventions(user, filters))
    status_counts = {
        key: 0 for key, _label in StudentIntervention.STATUS_CHOICES
    }
    for item in items:
        status_counts[item.status] = status_counts.get(item.status, 0) + 1
    closed_statuses = {"resolved", "escalated"}
    open_count = sum(
        count
        for status, count in status_counts.items()
        if status not in closed_statuses
    )
    return {
        "total": len(items),
        "open": open_count,
        "resolved": status_counts.get("resolved", 0),
        "escalated": status_counts.get("escalated", 0),
        "status_counts": status_counts,
        "recent": [
            risk_service.serialize_intervention(item, include_notes=False)
            for item in items[: max(limit, 1)]
        ],
    }


# ---------------------------------------------------------------------------
# Scoped attendance / leave / dimensions
# ---------------------------------------------------------------------------
def _leave_totals(students, filters: dict) -> dict:
    """Approved leave days within the caller's student scope (spec §2)."""
    qs = LeaveRequest.objects.filter(student_id__in=students.values("id"))
    qs = services._leave_scope_filter(qs, filters)
    status_counts = {
        row["status"]: row["c"]
        for row in qs.values("status").annotate(c=services.Count("id"))
    }
    totals = {
        "sick_days": 0,
        "personal_days": 0,
        "other_days": 0,
        "total_days": 0,
        "approved_requests": qs.filter(status="approved").count(),
        "pending_requests": status_counts.get("pending_advisor_review", 0)
        + status_counts.get("pending_program_head_review", 0)
        + status_counts.get("pending_final_approval", 0),
        "submitted_requests": status_counts.get("submitted", 0),
        "rejected_requests": status_counts.get("rejected", 0),
    }
    for request in qs.filter(status="approved"):
        window = services._clip_window(request, filters)
        if window is None:
            continue
        start, end = window
        days = (end - start).days + 1
        totals["total_days"] += days
        if request.leave_type in ("sick", "personal"):
            totals[f"{request.leave_type}_days"] += days
        else:
            totals["other_days"] += days
    return totals


def _class_year_summary(records) -> list[dict]:
    rows = (
        records.values("student__academic_year_level")
        .annotate(**services._counts())
        .order_by("student__academic_year_level")
    )
    result = []
    for row in rows:
        year = row["student__academic_year_level"]
        result.append(
            services._summary_row(
                str(year) if year is not None else "unassigned",
                f"ชั้นปีที่ {year}" if year is not None else "ไม่ระบุชั้นปี",
                row,
                class_year=year,
            )
        )
    return result


# ---------------------------------------------------------------------------
# Public dashboard payloads
# ---------------------------------------------------------------------------
def build_role_dashboard(user, filters: dict) -> dict:
    """Shared payload for the executive / advisor / head / instructor views."""
    students = _scoped_students(user, filters)
    records, sessions = services.records_for_student_scope(students, filters)

    return {
        "viewer": viewer_context(user),
        "scope": _scope_payload(students),
        "attendance": services.attendance_totals(
            user, filters, records=records, sessions=sessions
        ),
        "leaves": _leave_totals(students, filters),
        "risk": risk_overview(user, filters),
        "interventions": intervention_overview(user, filters),
        "by_program": services.dimension_summary(
            user, "program", filters, records=records
        ),
        "by_class_group": services.dimension_summary(
            user, "class_group", filters, records=records
        ),
        "by_class_year": _class_year_summary(records),
        "by_course": services.dimension_summary(
            user, "course", filters, records=records
        ),
        "monthly_trend": services.trend_rows(
            user, "month", filters, records=records
        ),
        "term_trend": services.trend_rows(
            user, "term", filters, records=records
        ),
        "generated_at": timezone.now().isoformat(),
        "note": services.ATTENDANCE_NOTE,
    }


def build_executive_dashboard(user, filters: dict) -> dict:
    """Institution-level dashboard (spec §2 "Executive Dashboard")."""
    payload = build_role_dashboard(user, filters)
    payload["institution"] = {
        "students_total": StudentProfile.objects.count(),
        "instructors_total": InstructorProfile.objects.count(),
        "programs_total": Program.objects.count(),
        "courses_total": Course.objects.count(),
        "offerings_total": CourseOffering.objects.count(),
        "sessions_total": AttendanceSession.objects.count(),
    }
    return payload
