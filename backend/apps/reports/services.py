"""Shared attendance / leave analytics services (Reporting Phase 1).

Every number in this module is derived from the authoritative
``AttendanceSession`` / ``AttendanceRecord`` / ``LeaveRequest`` rows at request
time. No mock values and no denormalised summary tables are used yet.

Key rules
---------
* Only ``closed`` attendance sessions count toward rates (same rule as the
  existing attendance report).
* ``attendance_rate = (present + late) / (present + late + absent + excused)``.
* Instructor visibility covers both the primary instructor and the
  ``instructors`` M2M, matching the attendance-taking screens.
* Approved leave is *not* written into attendance records; leave statistics are
  reported separately from ``LeaveRequest`` rows.
"""
from __future__ import annotations

import calendar
from datetime import date, datetime
from uuid import UUID

from django.db.models import Count, Q
from django.db.models.functions import TruncMonth
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import StudentProfile
from apps.attendance.models import AttendanceRecord, AttendanceSession
from apps.courses.models import CourseOffering, Enrollment
from apps.leaves.models import LeaveRequest

ATTENDANCE_FORMULA = "(present + late) / (present + late + absent + excused) * 100"
ATTENDANCE_NOTE = "นับเฉพาะคาบที่ปิดแล้ว; คาบที่เปิดอยู่/ยกเลิกไม่นับ"
LEAVE_NOTE = "นับเฉพาะคำร้องที่อนุมัติแล้ว (approved); คำร้องร่าง/ยกเลิกไม่นับ"

SUMMARY_DIMENSIONS = (
    "course",
    "class_group",
    "program",
    "month",
    "term",
    "academic_year",
)

TREND_GRANULARITIES = ("month", "term", "academic_year")


# ---------------------------------------------------------------------------
# Filter parsing
# ---------------------------------------------------------------------------
def _parse_date(value: str, field: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValidationError({field: "รูปแบบวันที่ต้องเป็น YYYY-MM-DD"}) from exc


def _parse_month(value: str) -> tuple[date, date]:
    try:
        first = datetime.strptime(value, "%Y-%m").date()
    except ValueError as exc:
        raise ValidationError({"month": "รูปแบบเดือนต้องเป็น YYYY-MM"}) from exc
    last_day = calendar.monthrange(first.year, first.month)[1]
    return first, date(first.year, first.month, last_day)


def parse_filters(params) -> dict:
    """Normalise and validate report query parameters.

    Unknown parameters are ignored on purpose so old clients keep working.
    """
    filters: dict = {}

    for key in (
        "course_offering",
        "term",
        "course",
        "program",
        "class_group",
        "student",
    ):
        value = (params.get(key) or "").strip()
        if not value:
            continue
        try:
            UUID(value)
        except (ValueError, AttributeError) as exc:
            raise ValidationError({key: "ต้องเป็น UUID ที่ถูกต้อง"}) from exc
        filters[key] = value

    search = (params.get("search") or "").strip()
    if search:
        filters["search"] = search[:100]

    raw_year = (params.get("academic_year") or "").strip()
    if raw_year:
        try:
            filters["academic_year"] = int(raw_year)
        except ValueError as exc:
            raise ValidationError({"academic_year": "ต้องเป็นตัวเลข"}) from exc

    semester = (params.get("semester") or "").strip()
    if semester:
        if semester not in {"1", "2", "3"}:
            raise ValidationError({"semester": "ต้องเป็น 1, 2 หรือ 3"})
        filters["semester"] = semester

    raw_class_year = (params.get("class_year") or "").strip()
    if raw_class_year:
        try:
            filters["class_year"] = int(raw_class_year)
        except ValueError as exc:
            raise ValidationError({"class_year": "ต้องเป็นตัวเลข"}) from exc

    for key in ("date_from", "date_to"):
        raw = (params.get(key) or "").strip()
        if raw:
            filters[key] = _parse_date(raw, key)

    if filters.get("date_from") and filters.get("date_to"):
        if filters["date_from"] > filters["date_to"]:
            raise ValidationError({"date_to": "วันสิ้นสุดต้องไม่ก่อนวันเริ่มต้น"})

    raw_month = (params.get("month") or "").strip()
    if raw_month:
        filters["month_start"], filters["month_end"] = _parse_month(raw_month)

    return filters


# ---------------------------------------------------------------------------
# Scope + filtering
# ---------------------------------------------------------------------------
def _has_student_scope(filters: dict) -> bool:
    return any(
        key in filters
        for key in ("program", "class_group", "class_year", "student", "search")
    )


def _session_student_filter(qs, filters: dict):
    """Restrict sessions to those with an enrolled student matching the filters.

    A single subquery is used so program + class group + class year always
    describe the *same* student (chained joins on multi-valued relations would
    otherwise let different students satisfy different conditions).
    """
    students = StudentProfile.objects.all()
    if "program" in filters:
        students = students.filter(program_id=filters["program"])
    if "class_group" in filters:
        students = students.filter(class_group_id=filters["class_group"])
    if "class_year" in filters:
        students = students.filter(
            academic_year_level=filters["class_year"]
        )
    if "student" in filters:
        students = students.filter(id=filters["student"])
    if "search" in filters:
        term = filters["search"]
        students = students.filter(
            Q(student_code__icontains=term)
            | Q(first_name__icontains=term)
            | Q(last_name__icontains=term)
        )
    return qs.filter(
        course_offering__enrollments__student_id__in=students.values("id")
    )


def _apply_session_filters(qs, filters: dict):
    if "course_offering" in filters:
        qs = qs.filter(course_offering_id=filters["course_offering"])
    if "course" in filters:
        qs = qs.filter(course_offering__course_id=filters["course"])
    if "term" in filters:
        qs = qs.filter(course_offering__academic_term_id=filters["term"])
    if "academic_year" in filters:
        qs = qs.filter(
            course_offering__academic_term__academic_year=filters["academic_year"]
        )
    if "semester" in filters:
        qs = qs.filter(
            course_offering__academic_term__semester=filters["semester"]
        )
    if _has_student_scope(filters):
        qs = _session_student_filter(qs, filters)
    if "date_from" in filters:
        qs = qs.filter(session_date__gte=filters["date_from"])
    if "date_to" in filters:
        qs = qs.filter(session_date__lte=filters["date_to"])
    if "month_start" in filters:
        qs = qs.filter(
            session_date__gte=filters["month_start"],
            session_date__lte=filters["month_end"],
        )
    return qs


def _apply_record_filters(qs, filters: dict):
    if "program" in filters:
        qs = qs.filter(student__program_id=filters["program"])
    if "class_group" in filters:
        qs = qs.filter(student__class_group_id=filters["class_group"])
    if "class_year" in filters:
        qs = qs.filter(student__academic_year_level=filters["class_year"])
    if "student" in filters:
        qs = qs.filter(student_id=filters["student"])
    if "search" in filters:
        term = filters["search"]
        qs = qs.filter(
            Q(student__student_code__icontains=term)
            | Q(student__first_name__icontains=term)
            | Q(student__last_name__icontains=term)
        )
    return qs


def scoped_sessions(user, filters: dict):
    """Closed sessions the caller is allowed to see, with report filters applied."""
    qs = AttendanceSession.objects.filter(status="closed")

    if user.role == "instructor":
        profile = getattr(user, "instructor_profile", None)
        if profile is None:
            return qs.none()
        qs = qs.filter(
            Q(course_offering__instructor=profile)
            | Q(course_offering__instructors=profile)
        )
    elif user.role == "student":
        profile = getattr(user, "student_profile", None)
        if profile is None:
            return qs.none()
        qs = qs.filter(course_offering__enrollments__student=profile)

    return _apply_session_filters(qs, filters).distinct()


def scoped_records(user, filters: dict):
    """Return ``(records queryset, sessions queryset)`` for the caller scope."""
    sessions = scoped_sessions(user, filters)
    records = AttendanceRecord.objects.filter(
        attendance_session_id__in=sessions.values("id")
    )
    if user.role == "student":
        profile = getattr(user, "student_profile", None)
        if profile is None:
            return records.none(), sessions
        records = records.filter(student=profile)
    return _apply_record_filters(records, filters), sessions


def records_for_student_scope(students, filters: dict):
    """Return ``(records, sessions)`` for an explicit student queryset.

    Reporting Phase 4 uses this for advisor / program-head dashboards, whose
    student scope comes from ``LeaveRoleAssignment`` rather than only from the
    offerings an instructor happens to teach.
    """
    student_ids = list(students.values_list("id", flat=True))
    if not student_ids:
        return AttendanceRecord.objects.none(), AttendanceSession.objects.none()

    sessions = AttendanceSession.objects.filter(
        status="closed",
        course_offering__enrollments__student_id__in=student_ids,
    )
    sessions = _apply_session_filters(sessions, filters).distinct()
    records = AttendanceRecord.objects.filter(
        attendance_session__in=sessions,
        student_id__in=student_ids,
    )
    records = _apply_record_filters(records, filters)
    return records, sessions


# ---------------------------------------------------------------------------
# Aggregation helpers
# ---------------------------------------------------------------------------
def _counts():
    return dict(
        present=Count("id", filter=Q(status="present")),
        late=Count("id", filter=Q(status="late")),
        absent=Count("id", filter=Q(status="absent")),
        excused=Count("id", filter=Q(status="excused")),
        sessions=Count("attendance_session_id", distinct=True),
        students=Count("student_id", distinct=True),
    )


def _rate(present: int, late: int, absent: int, excused: int) -> float:
    denominator = present + late + absent + excused
    if denominator == 0:
        return 0.0
    return round((present + late) / denominator * 100, 2)


def _row_rates(row: dict) -> dict:
    present = int(row.get("present") or 0)
    late = int(row.get("late") or 0)
    absent = int(row.get("absent") or 0)
    excused = int(row.get("excused") or 0)
    denominator = present + late + absent + excused
    row["attendance_rate"] = _rate(present, late, absent, excused)
    row["absence_rate"] = (
        round(absent / denominator * 100, 2) if denominator else 0.0
    )
    row["late_rate"] = round(late / denominator * 100, 2) if denominator else 0.0
    return row


def serialize_student_row(row: dict) -> dict:
    present = int(row.get("present") or 0)
    late = int(row.get("late") or 0)
    absent = int(row.get("absent") or 0)
    excused = int(row.get("excused") or 0)
    denominator = present + late + absent + excused
    return {
        "student_id": str(row["student_id"]),
        "student_code": row["student__student_code"],
        "student_name": (
            f"{row['student__first_name']} {row['student__last_name']}".strip()
        ),
        "program_name": row.get("student__program__program_name"),
        "class_group_name": row.get("student__class_group__group_name"),
        "academic_year_level": row.get("student__academic_year_level"),
        "present": present,
        "late": late,
        "absent": absent,
        "excused": excused,
        "eligible_sessions": denominator,
        "attendance_rate": _rate(present, late, absent, excused),
    }


def student_report_queryset(user, filters: dict):
    """Annotated per-student queryset plus the number of counted sessions."""
    records, sessions = scoped_records(user, filters)
    qs = (
        records.values(
            "student_id",
            "student__student_code",
            "student__first_name",
            "student__last_name",
            "student__program__program_name",
            "student__class_group__group_name",
            "student__academic_year_level",
        )
        .annotate(**_counts())
        .order_by("student__student_code")
    )
    return qs, sessions.count()


def student_report_rows(user, filters: dict) -> list[dict]:
    """Unpaginated rows (used by CSV export)."""
    qs, _ = student_report_queryset(user, filters)
    return [serialize_student_row(row) for row in qs]


# ---------------------------------------------------------------------------
# Dimension summaries
# ---------------------------------------------------------------------------
def _summary_row(key: str, label: str, row: dict, **extra) -> dict:
    payload = {
        "key": key,
        "label": label,
        "present": int(row.get("present") or 0),
        "late": int(row.get("late") or 0),
        "absent": int(row.get("absent") or 0),
        "excused": int(row.get("excused") or 0),
        "sessions": int(row.get("sessions") or 0),
        "students": int(row.get("students") or 0),
    }
    payload.update(extra)
    return _row_rates(payload)


def _enrolled_by_offering(offering_ids) -> dict:
    rows = (
        Enrollment.objects.filter(
            course_offering_id__in=offering_ids,
            enrollment_status="enrolled",
        )
        .values("course_offering_id")
        .annotate(enrolled=Count("student_id", distinct=True))
    )
    return {row["course_offering_id"]: row["enrolled"] for row in rows}


def dimension_summary(user, dimension: str, filters: dict, records=None) -> list[dict]:
    if dimension not in SUMMARY_DIMENSIONS:
        raise ValidationError({"dimension": "ค่าที่รองรับ: " + ", ".join(SUMMARY_DIMENSIONS)})

    if records is None:
        records, _ = scoped_records(user, filters)

    if dimension == "course":
        rows = (
            records.values(
                "attendance_session__course_offering_id",
                "attendance_session__course_offering__course__course_code",
                "attendance_session__course_offering__course__course_name",
                "attendance_session__course_offering__academic_term__academic_year",
                "attendance_session__course_offering__academic_term__semester",
                "attendance_session__course_offering__class_group__group_name",
            )
            .annotate(**_counts())
            .order_by("attendance_session__course_offering__course__course_code")
        )
        rows = list(rows)
        enrolled = _enrolled_by_offering(
            [row["attendance_session__course_offering_id"] for row in rows]
        )
        result = []
        for row in rows:
            code = row["attendance_session__course_offering__course__course_code"]
            name = row["attendance_session__course_offering__course__course_name"]
            year = row["attendance_session__course_offering__academic_term__academic_year"]
            semester = row["attendance_session__course_offering__academic_term__semester"]
            group = row["attendance_session__course_offering__class_group__group_name"]
            offering_id = row["attendance_session__course_offering_id"]
            result.append(
                _summary_row(
                    str(offering_id),
                    f"{code} — {name}",
                    row,
                    sublabel=" · ".join(
                        part for part in (f"{year}/{semester}", group) if part
                    ),
                    course_code=code,
                    course_name=name,
                    academic_year=year,
                    semester=semester,
                    class_group_name=group,
                    enrolled=enrolled.get(offering_id, 0),
                )
            )
        return result

    if dimension == "class_group":
        rows = (
            records.values(
                "student__class_group_id",
                "student__class_group__group_name",
                "student__class_group__program__program_name",
            )
            .annotate(**_counts())
            .order_by("student__class_group__group_name")
        )
        return [
            _summary_row(
                str(row["student__class_group_id"] or "unassigned"),
                row["student__class_group__group_name"] or "ไม่ระบุกลุ่มเรียน",
                row,
                sublabel=row["student__class_group__program__program_name"],
            )
            for row in rows
        ]

    if dimension == "program":
        rows = (
            records.values(
                "student__program_id",
                "student__program__program_name",
            )
            .annotate(**_counts())
            .order_by("student__program__program_name")
        )
        return [
            _summary_row(
                str(row["student__program_id"] or "unassigned"),
                row["student__program__program_name"] or "ไม่ระบุหลักสูตร",
                row,
            )
            for row in rows
        ]

    if dimension == "month":
        rows = (
            records.annotate(period=TruncMonth("attendance_session__session_date"))
            .values("period")
            .annotate(**_counts())
            .order_by("period")
        )
        return [
            _summary_row(
                row["period"].strftime("%Y-%m"),
                row["period"].strftime("%Y-%m"),
                row,
            )
            for row in rows
        ]

    if dimension == "term":
        rows = (
            records.values(
                "attendance_session__course_offering__academic_term_id",
                "attendance_session__course_offering__academic_term__academic_year",
                "attendance_session__course_offering__academic_term__semester",
            )
            .annotate(**_counts())
            .order_by(
                "attendance_session__course_offering__academic_term__academic_year",
                "attendance_session__course_offering__academic_term__semester",
            )
        )
        return [
            _summary_row(
                str(row["attendance_session__course_offering__academic_term_id"]),
                (
                    f"{row['attendance_session__course_offering__academic_term__academic_year']}"
                    f"/{row['attendance_session__course_offering__academic_term__semester']}"
                ),
                row,
                academic_year=row[
                    "attendance_session__course_offering__academic_term__academic_year"
                ],
                semester=row[
                    "attendance_session__course_offering__academic_term__semester"
                ],
            )
            for row in rows
        ]

    # academic_year
    rows = (
        records.values(
            "attendance_session__course_offering__academic_term__academic_year"
        )
        .annotate(**_counts())
        .order_by("attendance_session__course_offering__academic_term__academic_year")
    )
    return [
        _summary_row(
            str(row["attendance_session__course_offering__academic_term__academic_year"]),
            str(row["attendance_session__course_offering__academic_term__academic_year"]),
            row,
            academic_year=row[
                "attendance_session__course_offering__academic_term__academic_year"
            ],
        )
        for row in rows
    ]


# ---------------------------------------------------------------------------
# Trends
# ---------------------------------------------------------------------------
def trend_rows(user, granularity: str, filters: dict, records=None) -> list[dict]:
    if granularity not in TREND_GRANULARITIES:
        raise ValidationError(
            {"granularity": "ค่าที่รองรับ: " + ", ".join(TREND_GRANULARITIES)}
        )

    if records is None:
        records, _ = scoped_records(user, filters)

    if granularity == "month":
        rows = (
            records.annotate(period=TruncMonth("attendance_session__session_date"))
            .values("period")
            .annotate(**_counts())
            .order_by("period")
        )
        return [
            _summary_row(
                row["period"].strftime("%Y-%m"),
                row["period"].strftime("%Y-%m"),
                row,
                period=row["period"].strftime("%Y-%m"),
            )
            for row in rows
        ]

    if granularity == "term":
        rows = (
            records.values(
                "attendance_session__course_offering__academic_term__academic_year",
                "attendance_session__course_offering__academic_term__semester",
            )
            .annotate(**_counts())
            .order_by(
                "attendance_session__course_offering__academic_term__academic_year",
                "attendance_session__course_offering__academic_term__semester",
            )
        )
        result = []
        for row in rows:
            year = row[
                "attendance_session__course_offering__academic_term__academic_year"
            ]
            semester = row[
                "attendance_session__course_offering__academic_term__semester"
            ]
            result.append(
                _summary_row(
                    f"{year}/{semester}",
                    f"{year}/{semester}",
                    row,
                    period=f"{year}/{semester}",
                    academic_year=year,
                    semester=semester,
                )
            )
        return result

    rows = (
        records.values(
            "attendance_session__course_offering__academic_term__academic_year"
        )
        .annotate(**_counts())
        .order_by("attendance_session__course_offering__academic_term__academic_year")
    )
    return [
        _summary_row(
            str(row["attendance_session__course_offering__academic_term__academic_year"]),
            str(row["attendance_session__course_offering__academic_term__academic_year"]),
            row,
            period=str(
                row["attendance_session__course_offering__academic_term__academic_year"]
            ),
            academic_year=row[
                "attendance_session__course_offering__academic_term__academic_year"
            ],
        )
        for row in rows
    ]


# ---------------------------------------------------------------------------
# Leave statistics
# ---------------------------------------------------------------------------
def _leave_scope_filter(qs, filters: dict):
    if "program" in filters:
        qs = qs.filter(student__program_id=filters["program"])
    if "class_group" in filters:
        qs = qs.filter(student__class_group_id=filters["class_group"])
    if "class_year" in filters:
        qs = qs.filter(student__academic_year_level=filters["class_year"])
    if "student" in filters:
        qs = qs.filter(student_id=filters["student"])
    if "search" in filters:
        term = filters["search"]
        qs = qs.filter(
            Q(student__student_code__icontains=term)
            | Q(student__first_name__icontains=term)
            | Q(student__last_name__icontains=term)
        )
    if "date_from" in filters:
        qs = qs.filter(end_date__gte=filters["date_from"])
    if "date_to" in filters:
        qs = qs.filter(start_date__lte=filters["date_to"])
    if "month_start" in filters:
        qs = qs.filter(
            start_date__lte=filters["month_end"],
            end_date__gte=filters["month_start"],
        )
    return qs


def _clip_window(request: LeaveRequest, filters: dict) -> tuple[date, date] | None:
    start = request.start_date
    end = request.end_date
    if "date_from" in filters:
        start = max(start, filters["date_from"])
    if "date_to" in filters:
        end = min(end, filters["date_to"])
    if "month_start" in filters:
        start = max(start, filters["month_start"])
        end = min(end, filters["month_end"])
    if end < start:
        return None
    return start, end


def _month_segments(start: date, end: date):
    """Yield ``(YYYY-MM, days)`` for the overlap of [start, end] with each month."""
    cursor = date(start.year, start.month, 1)
    while cursor <= end:
        last_day = calendar.monthrange(cursor.year, cursor.month)[1]
        month_end = date(cursor.year, cursor.month, last_day)
        seg_start = max(start, cursor)
        seg_end = min(end, month_end)
        if seg_start <= seg_end:
            yield (
                f"{cursor.year:04d}-{cursor.month:02d}",
                (seg_end - seg_start).days + 1,
            )
        if cursor.month == 12:
            cursor = date(cursor.year + 1, 1, 1)
        else:
            cursor = date(cursor.year, cursor.month + 1, 1)


def leave_summary(user, filters: dict) -> dict:
    qs = _leave_scope_filter(LeaveRequest.objects.all(), filters)

    status_counts = {
        row["status"]: row["c"]
        for row in qs.values("status").annotate(c=Count("id"))
    }

    approved = qs.filter(status="approved").select_related("student__program")
    totals = {
        "sick_days": 0,
        "personal_days": 0,
        "other_days": 0,
        "total_days": 0,
        "approved_requests": approved.count(),
        "pending_requests": status_counts.get("pending_advisor_review", 0)
        + status_counts.get("pending_program_head_review", 0)
        + status_counts.get("pending_final_approval", 0),
        "submitted_requests": status_counts.get("submitted", 0),
        "rejected_requests": status_counts.get("rejected", 0),
    }
    by_month: dict[str, dict] = {}
    by_program: dict[str, dict] = {}

    for request in approved:
        window = _clip_window(request, filters)
        if window is None:
            continue
        start, end = window
        days = (end - start).days + 1
        totals["total_days"] += days
        if request.leave_type in ("sick", "personal"):
            totals[f"{request.leave_type}_days"] += days
        else:
            totals["other_days"] += days

        program_name = (
            request.student.program.program_name
            if getattr(request.student, "program_id", None)
            else "ไม่ระบุหลักสูตร"
        )
        program_row = by_program.setdefault(
            program_name,
            {
                "program": program_name,
                "sick_days": 0,
                "personal_days": 0,
                "other_days": 0,
                "total_days": 0,
            },
        )
        program_row["total_days"] += days
        if request.leave_type in ("sick", "personal"):
            program_row[f"{request.leave_type}_days"] += days
        else:
            program_row["other_days"] += days

        for month_key, month_days in _month_segments(start, end):
            month_row = by_month.setdefault(
                month_key,
                {
                    "month": month_key,
                    "sick_days": 0,
                    "personal_days": 0,
                    "other_days": 0,
                    "total_days": 0,
                },
            )
            month_row["total_days"] += month_days
            if request.leave_type in ("sick", "personal"):
                month_row[f"{request.leave_type}_days"] += month_days
            else:
                month_row["other_days"] += month_days

    return {
        "totals": totals,
        "by_month": sorted(by_month.values(), key=lambda row: row["month"]),
        "by_program": sorted(
            by_program.values(), key=lambda row: row["program"] or ""
        ),
        "note": LEAVE_NOTE,
    }


# ---------------------------------------------------------------------------
# Dashboard helpers
# ---------------------------------------------------------------------------
def attendance_totals(user, filters: dict, records=None, sessions=None) -> dict:
    if records is None:
        records, sessions = scoped_records(user, filters)
    if sessions is None:
        sessions = AttendanceSession.objects.filter(
            id__in=records.values("attendance_session_id")
        )
    aggregate = records.aggregate(**_counts())
    present = int(aggregate.get("present") or 0)
    late = int(aggregate.get("late") or 0)
    absent = int(aggregate.get("absent") or 0)
    excused = int(aggregate.get("excused") or 0)
    return {
        "present": present,
        "late": late,
        "absent": absent,
        "excused": excused,
        "sessions": sessions.count(),
        "records": present + late + absent + excused,
        "attendance_rate": _rate(present, late, absent, excused),
    }


def status_breakdown(user, filters: dict) -> dict:
    records, _ = scoped_records(user, filters)
    return {
        row["status"]: row["c"]
        for row in records.values("status").annotate(c=Count("id"))
    }


def program_year_comparison(user, filters: dict, records=None) -> list[dict]:
    if records is None:
        records, _ = scoped_records(user, filters)
    rows = (
        records.values(
            "student__program__program_name",
            "attendance_session__course_offering__academic_term__academic_year",
        )
        .annotate(**_counts())
        .order_by(
            "-attendance_session__course_offering__academic_term__academic_year",
            "student__program__program_name",
        )
    )
    result = []
    for row in rows:
        program = row["student__program__program_name"] or "ไม่ระบุหลักสูตร"
        year = row[
            "attendance_session__course_offering__academic_term__academic_year"
        ]
        result.append(
            _summary_row(
                f"{program}|{year}",
                program,
                row,
                program=program,
                academic_year=year,
            )
        )
    return result


def monthly_trend(user, filters: dict, limit: int = 12) -> list[dict]:
    rows = trend_rows(user, "month", filters)
    return rows[-limit:]


# ---------------------------------------------------------------------------
# Phase 2 — historical / drill-down reports
# ---------------------------------------------------------------------------
COMPARISON_MODES = {"month": "month", "term": "term", "year": "academic_year"}


def _authorize_student(user, student: StudentProfile) -> None:
    """Admin sees everyone; instructors see their own students; students self."""
    role = getattr(user, "role", None)
    if role == "admin":
        return
    if role == "student":
        profile = getattr(user, "student_profile", None)
        if profile is not None and profile.pk == student.pk:
            return
        raise PermissionDenied("คุณดูรายงานได้เฉพาะข้อมูลของตนเอง")
    if role == "instructor":
        profile = getattr(user, "instructor_profile", None)
        owns = profile is not None and student.enrollments.filter(
            course_offering__in=CourseOffering.objects.filter(
                Q(instructor=profile) | Q(instructors=profile)
            )
        ).exists()
        if owns:
            return
        raise PermissionDenied("คุณดูรายงานได้เฉพาะนักศึกษาในรายวิชาที่คุณสอน")
    raise PermissionDenied("ไม่มีสิทธิ์เข้าถึงรายงานนี้")


def _authorize_offering(user, offering: CourseOffering) -> None:
    if getattr(user, "role", None) == "admin":
        return
    if getattr(user, "role", None) == "instructor":
        profile = getattr(user, "instructor_profile", None)
        if profile is not None and offering.has_instructor(profile):
            return
        raise PermissionDenied("คุณดูรายงานได้เฉพาะรายวิชาที่คุณสอน")
    raise PermissionDenied("ไม่มีสิทธิ์เข้าถึงรายงานนี้")


def _instructor_name(profile) -> str:
    name = f"{profile.first_name} {profile.last_name}".strip()
    if name:
        return name
    return getattr(getattr(profile, "user", None), "username", "") or "-"


def _serialize_leave(request: LeaveRequest) -> dict:
    return {
        "id": str(request.pk),
        "leave_type": request.leave_type,
        "leave_type_display": request.get_leave_type_display(),
        "start_date": request.start_date.isoformat(),
        "end_date": request.end_date.isoformat(),
        "days": request.total_days,
        "status": request.status,
        "status_display": request.get_status_display(),
        "reason": request.reason,
        "submitted_at": request.submitted_at.isoformat()
        if request.submitted_at
        else None,
    }


def student_detail(user, student_id, filters: dict) -> dict:
    """Individual student report (spec §4) — drill-down from any report row."""
    student = (
        StudentProfile.objects.select_related("program", "class_group")
        .filter(pk=student_id)
        .first()
    )
    if student is None:
        raise NotFound("ไม่พบนักศึกษา")

    _authorize_student(user, student)

    scoped = {**filters, "student": str(student.pk)}
    totals = attendance_totals(user, scoped)
    courses = dimension_summary(user, "course", scoped)
    monthly = trend_rows(user, "month", scoped)
    leave_totals = leave_summary(user, scoped)["totals"]

    leaves_qs = _leave_scope_filter(
        LeaveRequest.objects.filter(student=student), scoped
    ).order_by("-start_date", "-created_at")[:50]

    records, _ = scoped_records(user, scoped)
    recent = [
        {
            "id": str(record.pk),
            "course_code": record.attendance_session.course_offering.course.course_code,
            "course_name": record.attendance_session.course_offering.course.course_name,
            "session_date": record.attendance_session.session_date.isoformat(),
            "status": record.status,
            "status_display": record.get_status_display(),
            "checked_in_at": record.checked_in_at.isoformat()
            if record.checked_in_at
            else None,
        }
        for record in records.select_related(
            "attendance_session__course_offering__course"
        ).order_by("-attendance_session__session_date", "-checked_in_at")[:20]
    ]

    return {
        "student": {
            "id": str(student.pk),
            "student_code": student.student_code,
            "first_name": student.first_name,
            "last_name": student.last_name,
            "full_name": f"{student.first_name} {student.last_name}".strip(),
            "program_name": student.program.program_name
            if student.program_id
            else None,
            "class_group_name": student.class_group.group_name
            if student.class_group_id
            else None,
            "academic_year_level": student.academic_year_level,
            "status": student.status,
            "status_display": student.get_status_display(),
        },
        "totals": totals,
        "courses": courses,
        "monthly": monthly,
        "leaves": [_serialize_leave(request) for request in leaves_qs],
        "leave_totals": leave_totals,
        "recent_records": recent,
        "formula": ATTENDANCE_FORMULA,
        "note": ATTENDANCE_NOTE,
    }


def offering_detail(user, offering_id, filters: dict) -> dict:
    """Course-section report with session and per-student drill-down (spec §5)."""
    offering = (
        CourseOffering.objects.select_related(
            "course", "academic_term", "class_group", "instructor"
        )
        .filter(pk=offering_id)
        .first()
    )
    if offering is None:
        raise NotFound("ไม่พบรายวิชาที่เปิดสอน")

    _authorize_offering(user, offering)

    scoped = {**filters, "course_offering": str(offering.pk)}
    totals = attendance_totals(user, scoped)
    student_rows = student_report_queryset(user, scoped)[0]
    students = [serialize_student_row(row) for row in student_rows]

    records, _ = scoped_records(user, scoped)
    session_rows = (
        records.values(
            "attendance_session_id",
            "attendance_session__session_date",
        )
        .annotate(**_counts())
        .order_by("-attendance_session__session_date")
    )
    sessions = [
        _summary_row(
            str(row["attendance_session_id"]),
            row["attendance_session__session_date"].isoformat(),
            row,
            session_date=row["attendance_session__session_date"].isoformat(),
        )
        for row in session_rows
    ]

    instructors = []
    if offering.instructor_id:
        instructors.append(_instructor_name(offering.instructor))
    for co_instructor in offering.instructors.all():
        name = _instructor_name(co_instructor)
        if name not in instructors:
            instructors.append(name)

    enrolled = offering.enrollments.filter(
        enrollment_status="enrolled"
    ).count()

    return {
        "offering": {
            "id": str(offering.pk),
            "course_code": offering.course.course_code,
            "course_name": offering.course.course_name,
            "academic_year": offering.academic_term.academic_year,
            "semester": offering.academic_term.semester,
            "class_group_name": offering.class_group.group_name
            if offering.class_group_id
            else None,
            "status": offering.status,
            "instructors": instructors,
            "enrolled": enrolled,
        },
        "totals": totals,
        "sessions": sessions,
        "students": students,
        "formula": ATTENDANCE_FORMULA,
        "note": ATTENDANCE_NOTE,
    }


def comparison_rows(user, mode: str, filters: dict) -> list[dict]:
    """Month-over-month / term-over-term / year-over-year comparison."""
    granularity = COMPARISON_MODES.get(mode)
    if granularity is None:
        raise ValidationError(
            {"mode": "ค่าที่รองรับ: " + ", ".join(COMPARISON_MODES)}
        )

    rows = trend_rows(user, granularity, filters)
    previous = None
    for row in rows:
        if previous is None:
            row["change_rate"] = None
            row["change_absence_rate"] = None
            row["change_late_rate"] = None
        else:
            row["change_rate"] = round(
                row["attendance_rate"] - previous["attendance_rate"], 2
            )
            row["change_absence_rate"] = round(
                row["absence_rate"] - previous["absence_rate"], 2
            )
            row["change_late_rate"] = round(
                row["late_rate"] - previous["late_rate"], 2
            )
        previous = row
    return rows

