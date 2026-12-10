"""At-risk student detection and student-support tracking (Reporting Phase 3).

Risk levels are computed from authoritative attendance rows every time they are
requested, so correcting an attendance record immediately changes the result.
``AttendanceRiskAssessment`` rows are snapshots kept for auditing (written when
the level changes, on an explicit recalculation, or when a case is opened).

Policy (approved by the institution)
------------------------------------
* Approved leave is *exempt*: those absences are removed from the denominator
  instead of being counted as unexcused absence.
* Pending/submitted leave still counts as absence but is flagged, because the
  request has not been approved yet.
* Rejected leave is a normal absence.

Only ``closed`` attendance sessions count. Late arrivals count as attended for
the rate, matching the attendance report formula.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import timedelta

from django.db.models import Q
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import StudentProfile
from apps.attendance.models import AttendanceRecord, AttendanceSession
from apps.leaves.models import LeaveRequest, LeaveRoleAssignment

from . import services
from .models import (
    RISK_LEVEL_CHOICES,
    RISK_LEVEL_ORDER,
    AttendanceRiskAssessment,
    AttendanceRiskRule,
    StudentIntervention,
    StudentInterventionHistory,
)

logger = logging.getLogger(__name__)

LEVEL_LABELS = dict(RISK_LEVEL_CHOICES)
LEVEL_KEYS = tuple(RISK_LEVEL_ORDER)
RISK_LEVEL_FILTERS = ("all",) + LEVEL_KEYS
PENDING_LEAVE_STATUSES = (
    "submitted",
    "pending_advisor_review",
    "pending_program_head_review",
    "pending_final_approval",
)

RISK_NOTE = (
    "คำนวณจากคาบที่ปิดแล้ว; ลาที่อนุมัติแล้วไม่ถูกนับเป็นขาด "
    "(ตัดออกจากตัวหาร) แต่ลาที่ยังรออนุมัตินับเป็นขาดและแสดงธงเตือน"
)
RISK_FORMULA = (
    "(present + late) / (present + late + excused + absent_unexcused) * 100"
)

DEFAULT_RULE = {
    "id": None,
    "name": "ค่าเริ่มต้นตามข้อกำหนด",
    "program": None,
    "class_group": None,
    "academic_term": None,
    "normal_threshold": 90.0,
    "monitoring_threshold": 80.0,
    "at_risk_threshold": 70.0,
    "consecutive_absence_threshold": 3,
    "frequent_absence_days": 30,
    "frequent_absence_threshold": 3,
    "course_absence_threshold": 3,
    "late_threshold": 4,
    "decline_threshold_points": 15.0,
    "is_active": True,
}


# ---------------------------------------------------------------------------
# Rule resolution
# ---------------------------------------------------------------------------
def serialize_rule(rule) -> dict:
    if rule is None:
        return dict(DEFAULT_RULE)
    return {
        "id": str(rule.pk),
        "name": rule.name,
        "program": str(rule.program_id) if rule.program_id else None,
        "program_name": rule.program.program_name if rule.program_id else None,
        "class_group": str(rule.class_group_id) if rule.class_group_id else None,
        "class_group_name": rule.class_group.group_name
        if rule.class_group_id
        else None,
        "academic_term": str(rule.academic_term_id) if rule.academic_term_id else None,
        "normal_threshold": rule.normal_threshold,
        "monitoring_threshold": rule.monitoring_threshold,
        "at_risk_threshold": rule.at_risk_threshold,
        "consecutive_absence_threshold": rule.consecutive_absence_threshold,
        "frequent_absence_days": rule.frequent_absence_days,
        "frequent_absence_threshold": rule.frequent_absence_threshold,
        "course_absence_threshold": rule.course_absence_threshold,
        "late_threshold": rule.late_threshold,
        "decline_threshold_points": rule.decline_threshold_points,
        "is_active": rule.is_active,
    }


def load_active_rules() -> list[AttendanceRiskRule]:
    return list(
        AttendanceRiskRule.objects.filter(is_active=True).select_related(
            "program", "class_group", "academic_term"
        )
    )


def _specificity(rule: AttendanceRiskRule) -> int:
    return sum(
        1
        for value in (rule.program_id, rule.class_group_id, rule.academic_term_id)
        if value
    )


def resolve_rule(rules, program_id=None, class_group_id=None, term_id=None):
    """Most specific active rule matching the student's scope, else defaults."""
    candidates = [
        rule
        for rule in rules
        if (not rule.program_id or rule.program_id == program_id)
        and (not rule.class_group_id or rule.class_group_id == class_group_id)
        and (not rule.academic_term_id or rule.academic_term_id == term_id)
    ]
    if not candidates:
        return dict(DEFAULT_RULE)
    best = max(candidates, key=_specificity)
    return serialize_rule(best)


# ---------------------------------------------------------------------------
# Authorization scope
# ---------------------------------------------------------------------------
def risk_scope_students(user):
    """Students whose risk the caller may inspect.

    * admin — everyone
    * instructor — students enrolled in offerings they teach (incl. co-teaching)
    * advisor / program head — students matching their active LeaveRoleAssignment
    * student — only themselves (used by the detail endpoint)
    """
    role = getattr(user, "role", None)
    if role == "admin" or getattr(user, "is_superuser", False):
        return StudentProfile.objects.all()
    if role == "student":
        profile = getattr(user, "student_profile", None)
        if profile is None:
            return StudentProfile.objects.none()
        return StudentProfile.objects.filter(pk=profile.pk)

    condition = Q(pk__in=[])
    has_condition = False
    global_scope = False

    if role == "instructor":
        profile = getattr(user, "instructor_profile", None)
        if profile is not None:
            condition |= Q(
                enrollments__course_offering__instructor=profile
            ) | Q(enrollments__course_offering__instructors=profile)
            has_condition = True

    assignments = LeaveRoleAssignment.objects.filter(user=user, is_active=True)
    for assignment in assignments:
        if assignment.role_type not in {"advisor", "program_head"}:
            continue
        if not (
            assignment.program_id
            or assignment.class_group_id
            or assignment.academic_term_id
        ):
            # Institution-wide assignment.
            global_scope = True
            continue
        scoped = Q()
        if assignment.program_id:
            scoped &= Q(program_id=assignment.program_id)
        if assignment.class_group_id:
            scoped &= Q(class_group_id=assignment.class_group_id)
        if assignment.academic_term_id:
            scoped &= Q(
                enrollments__course_offering__academic_term_id=assignment.academic_term_id
            )
        condition |= scoped
        has_condition = True

    if global_scope:
        return StudentProfile.objects.all()
    if not has_condition:
        return StudentProfile.objects.none()
    return StudentProfile.objects.filter(condition).distinct()


def authorize_student(user, student: StudentProfile) -> None:
    role = getattr(user, "role", None)
    if role == "admin" or getattr(user, "is_superuser", False):
        return
    if role == "student":
        profile = getattr(user, "student_profile", None)
        if profile is not None and profile.pk == student.pk:
            return
        raise PermissionDenied("คุณดูข้อมูลความเสี่ยงได้เฉพาะของตนเอง")
    if risk_scope_students(user).filter(pk=student.pk).exists():
        return
    raise PermissionDenied("คุณดูข้อมูลความเสี่ยงได้เฉพาะนักศึกษาในความรับผิดชอบ")


def authorize_student_write(user, student: StudentProfile) -> None:
    """Students can never open/edit support cases."""
    if getattr(user, "role", None) == "student":
        raise PermissionDenied("นักศึกษาไม่มีสิทธิ์แก้ไขเคสช่วยเหลือ")
    if getattr(user, "role", None) == "admin" or getattr(user, "is_superuser", False):
        return
    if risk_scope_students(user).filter(pk=student.pk).exists():
        return
    raise PermissionDenied("คุณจัดการเคสได้เฉพาะนักศึกษาในความรับผิดชอบ")


def intervention_scope_queryset(user):
    qs = StudentIntervention.objects.select_related(
        "student", "assigned_advisor", "created_by", "updated_by"
    )
    if getattr(user, "role", None) == "admin" or getattr(user, "is_superuser", False):
        return qs
    student_ids = risk_scope_students(user).values("id")
    return qs.filter(
        Q(student_id__in=student_ids)
        | Q(assigned_advisor=user)
        | Q(created_by=user)
    ).distinct()


def _authorize_intervention(user, intervention: StudentIntervention) -> None:
    if getattr(user, "role", None) == "admin" or getattr(user, "is_superuser", False):
        return
    if intervention.assigned_advisor_id == user.id or intervention.created_by_id == user.id:
        return
    if risk_scope_students(user).filter(pk=intervention.student_id).exists():
        return
    raise PermissionDenied("คุณเข้าถึงเคสช่วยเหลือนี้ไม่ได้")


# ---------------------------------------------------------------------------
# Dataset loading
# ---------------------------------------------------------------------------
def _filter_students(students, filters: dict):
    if "program" in filters:
        students = students.filter(program_id=filters["program"])
    if "class_group" in filters:
        students = students.filter(class_group_id=filters["class_group"])
    if "class_year" in filters:
        students = students.filter(academic_year_level=filters["class_year"])
    if "student" in filters:
        students = students.filter(id=filters["student"])
    if "search" in filters:
        term = filters["search"]
        students = students.filter(
            Q(student_code__icontains=term)
            | Q(first_name__icontains=term)
            | Q(last_name__icontains=term)
        )
    return students


def _risk_dataset(students, filters: dict):
    """Load closed-session records + relevant leave windows in two queries."""
    student_ids = list(students.values_list("id", flat=True))
    if not student_ids:
        return {}, {}

    sessions = AttendanceSession.objects.filter(
        status="closed",
        course_offering__enrollments__student_id__in=student_ids,
    )
    sessions = services._apply_session_filters(sessions, filters).distinct()
    records = AttendanceRecord.objects.filter(
        attendance_session__in=sessions,
        student_id__in=student_ids,
    )
    records = services._apply_record_filters(records, filters)

    rows = list(
        records.values(
            "id",
            "student_id",
            "student__student_code",
            "student__first_name",
            "student__last_name",
            "student__program_id",
            "student__program__program_name",
            "student__class_group_id",
            "student__class_group__group_name",
            "student__academic_year_level",
            "status",
            "attendance_session_id",
            "attendance_session__session_date",
            "attendance_session__course_offering_id",
            "attendance_session__course_offering__course__course_code",
            "attendance_session__course_offering__course__course_name",
        ).order_by(
            "student_id",
            "attendance_session__session_date",
            "attendance_session_id",
        )
    )
    if not rows:
        return {}, {}

    grouped: dict = {}
    min_date = max_date = None
    for row in rows:
        student_id = row["student_id"]
        bucket = grouped.setdefault(
            student_id,
            {
                "student_id": student_id,
                "student_code": row["student__student_code"],
                "student_name": (
                    f"{row['student__first_name']} {row['student__last_name']}".strip()
                ),
                "program_id": row["student__program_id"],
                "program_name": row["student__program__program_name"],
                "class_group_id": row["student__class_group_id"],
                "class_group_name": row["student__class_group__group_name"],
                "academic_year_level": row["student__academic_year_level"],
                "records": [],
            },
        )
        bucket["records"].append(row)
        session_date = row["attendance_session__session_date"]
        min_date = session_date if min_date is None else min(min_date, session_date)
        max_date = session_date if max_date is None else max(max_date, session_date)

    leaves = LeaveRequest.objects.filter(
        student_id__in=student_ids,
        status__in=("approved", *PENDING_LEAVE_STATUSES),
        start_date__lte=max_date,
        end_date__gte=min_date,
    ).prefetch_related("courses")
    leave_index: dict = defaultdict(list)
    for leave in leaves:
        windows = []
        for course in leave.courses.all():
            windows.append(
                (course.affected_start_date, course.affected_end_date, course.course_offering_id)
            )
        if not windows:
            windows.append((leave.start_date, leave.end_date, None))
        for start_date, end_date, offering_id in windows:
            leave_index[leave.student_id].append(
                {
                    "status": leave.status,
                    "start_date": start_date,
                    "end_date": end_date,
                    "offering_id": offering_id,
                    "leave_type": leave.leave_type,
                }
            )
    return grouped, leave_index


def _leave_covers(record, leave_index, student_id, statuses) -> bool:
    session_date = record["attendance_session__session_date"]
    offering_id = record["attendance_session__course_offering_id"]
    for leave in leave_index.get(student_id, ()):  # noqa: PLC0206 - tiny lists
        if leave["status"] not in statuses:
            continue
        if not (leave["start_date"] <= session_date <= leave["end_date"]):
            continue
        if leave["offering_id"] is None or leave["offering_id"] == offering_id:
            return True
    return False


# ---------------------------------------------------------------------------
# Computation
# ---------------------------------------------------------------------------
def _rate(present: int, late: int, absent: int, excused: int) -> float:
    denominator = present + late + absent + excused
    if denominator <= 0:
        return 0.0
    return round((present + late) / denominator * 100, 2)


def _baseline_level(rate: float, rule: dict) -> str:
    if rate >= rule["normal_threshold"]:
        return "normal"
    if rate >= rule["monitoring_threshold"]:
        return "monitoring"
    if rate >= rule["at_risk_threshold"]:
        return "at_risk"
    return "high_risk"


def _escalate(level: str, minimum: str) -> str:
    if RISK_LEVEL_ORDER[level] >= RISK_LEVEL_ORDER[minimum]:
        return level
    return minimum


def _reason(code, label, value) -> dict:
    return {"code": code, "label": label, "value": value}


def _compute_one(bucket: dict, leaves, rule: dict) -> dict:
    student_id = bucket["student_id"]
    records = sorted(
        bucket["records"],
        key=lambda row: (
            row["attendance_session__session_date"],
            str(row["attendance_session_id"]),
        ),
    )

    present = late = excused = 0
    unexcused_absent = 0
    approved_leave_absences = 0
    pending_leave_absences = 0
    session_ids = set()
    courses: dict = {}
    monthly: dict = {}
    streak = 0
    max_streak = 0

    for record in records:
        session_ids.add(record["attendance_session_id"])
        status = record["status"]
        session_date = record["attendance_session__session_date"]
        offering_id = record["attendance_session__course_offering_id"]

        course = courses.setdefault(
            offering_id,
            {
                "course_offering_id": str(offering_id),
                "course_code": record[
                    "attendance_session__course_offering__course__course_code"
                ],
                "course_name": record[
                    "attendance_session__course_offering__course__course_name"
                ],
                "present": 0,
                "late": 0,
                "absent": 0,
                "excused": 0,
                "approved_leave": 0,
                "pending_leave": 0,
                "session_ids": set(),
            },
        )
        course["session_ids"].add(record["attendance_session_id"])

        month_key = session_date.strftime("%Y-%m")
        month = monthly.setdefault(
            month_key,
            {
                "period": month_key,
                "present": 0,
                "late": 0,
                "absent": 0,
                "excused": 0,
                "approved_leave": 0,
                "pending_leave": 0,
                "session_ids": set(),
            },
        )
        month["session_ids"].add(record["attendance_session_id"])

        if status == "present":
            present += 1
            course["present"] += 1
            month["present"] += 1
            streak = 0
        elif status == "late":
            late += 1
            course["late"] += 1
            month["late"] += 1
            streak = 0
        elif status == "excused":
            excused += 1
            course["excused"] += 1
            month["excused"] += 1
            streak = 0
        elif status == "absent":
            if _leave_covers(record, leaves, student_id, ("approved",)):
                approved_leave_absences += 1
                course["approved_leave"] += 1
                month["approved_leave"] += 1
                # Exempt: neutral, neither counted nor breaking an absence streak.
                continue
            if _leave_covers(record, leaves, student_id, PENDING_LEAVE_STATUSES):
                pending_leave_absences += 1
                course["pending_leave"] += 1
                month["pending_leave"] += 1
            unexcused_absent += 1
            course["absent"] += 1
            month["absent"] += 1
            streak += 1
            max_streak = max(max_streak, streak)
        else:  # pragma: no cover - defensive for future statuses
            streak = 0

    rate = _rate(present, late, unexcused_absent, excused)

    counts = dict(
        present=present,
        late=late,
        absent=unexcused_absent,
        excused=excused,
        approved_leave=approved_leave_absences,
        pending_leave=pending_leave_absences,
        sessions=len(session_ids),
    )

    # Per-course rows with rates (approved leave excluded from denominators).
    course_rows = []
    for course in courses.values():
        course_rate = _rate(
            course["present"], course["late"], course["absent"], course["excused"]
        )
        course_rows.append(
            {
                **{key: value for key, value in course.items() if key != "session_ids"},
                "sessions": len(course["session_ids"]),
                "attendance_rate": course_rate,
            }
        )
    course_rows.sort(key=lambda row: row["course_code"])

    monthly_rows = []
    for month in monthly.values():
        monthly_rows.append(
            {
                **{key: value for key, value in month.items() if key != "session_ids"},
                "sessions": len(month["session_ids"]),
                "attendance_rate": _rate(
                    month["present"], month["late"], month["absent"], month["excused"]
                ),
            }
        )
    monthly_rows.sort(key=lambda row: row["period"])

    # Indicators ---------------------------------------------------------
    latest_date = records[-1]["attendance_session__session_date"]
    window_start = latest_date - timedelta(days=rule["frequent_absence_days"])
    frequent_absences = sum(
        1
        for record in records
        if record["status"] == "absent"
        and record["attendance_session__session_date"] >= window_start
        and not _leave_covers(record, leaves, student_id, ("approved",))
    )

    course_absences = max(
        (row["absent"] for row in course_rows), default=0
    )
    low_rate_courses = [
        row for row in course_rows if row["attendance_rate"] < rule["at_risk_threshold"]
    ]
    decline_points = 0.0
    if len(monthly_rows) >= 2:
        decline_points = round(
            monthly_rows[-1]["attendance_rate"] - monthly_rows[-2]["attendance_rate"],
            2,
        )
    late_count = late

    reasons = []
    if rate < rule["normal_threshold"]:
        reasons.append(
            _reason(
                "attendance_rate",
                f"อัตราการเข้าเรียน {rate:.2f}% ต่ำกว่าเกณฑ์ปกติ "
                f"{rule['normal_threshold']:.2f}%",
                rate,
            )
        )
    if (
        rule["consecutive_absence_threshold"]
        and max_streak >= rule["consecutive_absence_threshold"]
    ):
        reasons.append(
            _reason(
                "consecutive_absences",
                f"ขาดเรียนติดต่อกัน {max_streak} คาบ "
                f"(เกณฑ์ {rule['consecutive_absence_threshold']} คาบ)",
                max_streak,
            )
        )
    if (
        rule["frequent_absence_threshold"]
        and frequent_absences >= rule["frequent_absence_threshold"]
    ):
        reasons.append(
            _reason(
                "frequent_absences",
                f"ขาดเรียน {frequent_absences} ครั้งใน {rule['frequent_absence_days']} วัน "
                f"(เกณฑ์ {rule['frequent_absence_threshold']} ครั้ง)",
                frequent_absences,
            )
        )
    if (
        rule["course_absence_threshold"]
        and course_absences >= rule["course_absence_threshold"]
    ):
        reasons.append(
            _reason(
                "course_absences",
                f"ขาดเรียนในรายวิชาเดียว {course_absences} ครั้ง "
                f"(เกณฑ์ {rule['course_absence_threshold']} ครั้ง)",
                course_absences,
            )
        )
    if (
        rule["late_threshold"]
        and late_count >= rule["late_threshold"]
    ):
        reasons.append(
            _reason(
                "repeated_late",
                f"มาสาย {late_count} ครั้ง (เกณฑ์ {rule['late_threshold']} ครั้ง)",
                late_count,
            )
        )
    if (
        rule["decline_threshold_points"]
        and decline_points <= -rule["decline_threshold_points"]
    ):
        reasons.append(
            _reason(
                "decline",
                f"อัตราการเข้าเรียนลดลง {abs(decline_points):.2f} จุดจากช่วงก่อน "
                f"(เกณฑ์ {rule['decline_threshold_points']:.2f} จุด)",
                decline_points,
            )
        )
    if len(low_rate_courses) >= 2:
        reasons.append(
            _reason(
                "multiple_low_courses",
                f"มี {len(low_rate_courses)} รายวิชาที่อัตราเข้าเรียนต่ำกว่า "
                f"{rule['at_risk_threshold']:.2f}%",
                len(low_rate_courses),
            )
        )
    if pending_leave_absences:
        reasons.append(
            _reason(
                "pending_leave",
                f"มีวันลาที่ยังรออนุมัติ {pending_leave_absences} คาบ "
                "ซึ่งนับเป็นขาดจนกว่าจะได้รับอนุมัติ",
                pending_leave_absences,
            )
        )

    level = _baseline_level(rate, rule)
    if (
        rule["consecutive_absence_threshold"]
        and max_streak >= rule["consecutive_absence_threshold"]
    ):
        level = _escalate(level, "at_risk")
    if len(low_rate_courses) >= 2:
        level = _escalate(level, "at_risk")
    if (
        rule["decline_threshold_points"]
        and decline_points <= -rule["decline_threshold_points"]
    ):
        level = _escalate(level, "at_risk")
    if (
        rule["frequent_absence_threshold"]
        and frequent_absences >= rule["frequent_absence_threshold"]
    ):
        level = _escalate(level, "monitoring")
    if (
        rule["course_absence_threshold"]
        and course_absences >= rule["course_absence_threshold"]
    ):
        level = _escalate(level, "monitoring")
    if rule["late_threshold"] and late_count >= rule["late_threshold"]:
        level = _escalate(level, "monitoring")

    return {
        "student_id": str(student_id),
        "student_code": bucket["student_code"],
        "student_name": bucket["student_name"],
        "program_id": str(bucket["program_id"]) if bucket["program_id"] else None,
        "program_name": bucket["program_name"],
        "class_group_id": (
            str(bucket["class_group_id"]) if bucket["class_group_id"] else None
        ),
        "class_group_name": bucket["class_group_name"],
        "academic_year_level": bucket["academic_year_level"],
        "counts": counts,
        "attendance_rate": rate,
        "risk_level": level,
        "risk_level_display": LEVEL_LABELS[level],
        "reasons": reasons,
        "indicators": {
            "consecutive_absences": max_streak,
            "frequent_absences": frequent_absences,
            "course_absences": course_absences,
            "low_rate_courses": len(low_rate_courses),
            "decline_points": decline_points,
            "late_count": late_count,
        },
        "courses": course_rows,
        "monthly": monthly_rows,
        "rule": rule,
        "formula": RISK_FORMULA,
        "note": RISK_NOTE,
    }


def _compute_rows(user, filters: dict):
    students = _filter_students(risk_scope_students(user), filters)
    grouped, leave_index = _risk_dataset(students, filters)
    if not grouped:
        return [], {}

    rules = load_active_rules()
    term_id = filters.get("term")
    rows = []
    for bucket in grouped.values():
        rule = resolve_rule(
            rules,
            program_id=bucket["program_id"],
            class_group_id=bucket["class_group_id"],
            term_id=term_id,
        )
        rows.append(
            _compute_one(
                bucket,
                leave_index,
                rule,
            )
        )
    rows.sort(
        key=lambda row: (
            -RISK_LEVEL_ORDER[row["risk_level"]],
            row["attendance_rate"],
            row["student_code"],
        )
    )
    return rows, {"students": len(rows)}


def parse_risk_level(value) -> str:
    level = (value or "at_risk").strip()
    if level not in RISK_LEVEL_FILTERS:
        raise ValidationError(
            {"risk_level": "ค่าที่รองรับ: " + ", ".join(RISK_LEVEL_FILTERS)}
        )
    return level


def risk_level_counts(rows: list[dict]) -> dict:
    counts = {key: 0 for key in LEVEL_KEYS}
    for row in rows:
        counts[row["risk_level"]] += 1
    return counts


def risk_rows(user, filters: dict, risk_level: str = "at_risk"):
    """Return ``(rows, counts)`` for the at-risk list (unpaginated).

    ``risk_level="at_risk"`` means *at risk and above* (the default list);
    use a single level name or ``"all"`` to narrow/widen it.
    """
    rows, _ = _compute_rows(user, filters)
    counts = risk_level_counts(rows)
    if risk_level == "all":
        selected = rows
    elif risk_level == "at_risk":
        selected = [
            row for row in rows if row["risk_level"] in ("at_risk", "high_risk")
        ]
    else:
        selected = [row for row in rows if row["risk_level"] == risk_level]
    return selected, counts


def student_risk_detail(user, student_id, filters: dict) -> dict:
    student = (
        StudentProfile.objects.select_related("program", "class_group")
        .filter(pk=student_id)
        .first()
    )
    if student is None:
        raise NotFound("ไม่พบนักศึกษา")

    authorize_student(user, student)

    rows, _ = _compute_rows(user, {**filters, "student": str(student.pk)})
    if rows:
        detail = rows[0]
    else:
        rule = resolve_rule(
            load_active_rules(),
            program_id=student.program_id,
            class_group_id=student.class_group_id,
            term_id=filters.get("term"),
        )
        detail = {
            "student_id": str(student.pk),
            "student_code": student.student_code,
            "student_name": f"{student.first_name} {student.last_name}".strip(),
            "program_id": str(student.program_id) if student.program_id else None,
            "program_name": student.program.program_name
            if student.program_id
            else None,
            "class_group_id": str(student.class_group_id)
            if student.class_group_id
            else None,
            "class_group_name": student.class_group.group_name
            if student.class_group_id
            else None,
            "academic_year_level": student.academic_year_level,
            "counts": {
                "present": 0,
                "late": 0,
                "absent": 0,
                "excused": 0,
                "approved_leave": 0,
                "pending_leave": 0,
                "sessions": 0,
            },
            "attendance_rate": 0.0,
            "risk_level": "normal",
            "risk_level_display": LEVEL_LABELS["normal"],
            "reasons": [
                {
                    "code": "no_data",
                    "label": "ยังไม่มีข้อมูลการเช็คชื่อที่ปิดแล้วตามตัวกรอง",
                    "value": 0,
                }
            ],
            "indicators": {
                "consecutive_absences": 0,
                "frequent_absences": 0,
                "course_absences": 0,
                "low_rate_courses": 0,
                "decline_points": 0.0,
                "late_count": 0,
            },
            "courses": [],
            "monthly": [],
            "rule": rule,
            "formula": RISK_FORMULA,
            "note": RISK_NOTE,
        }

    detail["student"] = {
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
    }

    if getattr(user, "role", None) == "student":
        detail["interventions"] = []
        detail["assessments"] = []
        detail["restricted"] = True
    else:
        interventions = (
            intervention_scope_queryset(user)
            .filter(student=student)
            .order_by("-updated_at")
        )
        detail["interventions"] = [
            serialize_intervention(item) for item in interventions
        ]
        detail["assessments"] = [
            serialize_assessment(item)
            for item in AttendanceRiskAssessment.objects.filter(student=student)
            .select_related("rule", "assessed_by")
            .order_by("-created_at")[:10]
        ]
        detail["restricted"] = False
    return detail


# ---------------------------------------------------------------------------
# Snapshots + recalculation
# ---------------------------------------------------------------------------
def serialize_assessment(assessment: AttendanceRiskAssessment) -> dict:
    return {
        "id": str(assessment.pk),
        "student_id": str(assessment.student_id),
        "attendance_rate": assessment.attendance_rate,
        "risk_level": assessment.risk_level,
        "risk_level_display": assessment.get_risk_level_display(),
        "reasons": assessment.reasons,
        "metrics": assessment.metrics,
        "source": assessment.source,
        "source_display": assessment.get_source_display(),
        "rule_name": assessment.rule.name if assessment.rule_id else None,
        "assessed_by": (
            assessment.assessed_by.username if assessment.assessed_by_id else None
        ),
        "created_at": assessment.created_at.isoformat(),
    }


def _snapshot_payload(result: dict) -> dict:
    return {
        "student": result["student_id"],
        "attendance_rate": result["attendance_rate"],
        "risk_level": result["risk_level"],
        "reasons": result["reasons"],
        "metrics": {
            "counts": result["counts"],
            "indicators": result["indicators"],
            "rule": {
                "id": result["rule"].get("id"),
                "name": result["rule"].get("name"),
            },
        },
    }


def snapshot_student_risk(student_id, actor=None, source="recalculate", force=False):
    """Write an assessment snapshot when the level changed (or ``force``)."""
    rows, _ = _compute_rows_for_student_id(student_id)
    if not rows:
        return None
    result = rows[0]
    latest = (
        AttendanceRiskAssessment.objects.filter(student_id=student_id)
        .order_by("-created_at")
        .first()
    )
    if not force and latest is not None and latest.risk_level == result["risk_level"]:
        return None
    return AttendanceRiskAssessment.objects.create(
        student_id=student_id,
        rule_id=result["rule"].get("id"),
        attendance_rate=result["attendance_rate"],
        risk_level=result["risk_level"],
        reasons=result["reasons"],
        metrics=_snapshot_payload(result)["metrics"],
        source=source,
        assessed_by=actor if getattr(actor, "is_authenticated", False) else None,
    )


def _compute_rows_for_student_id(student_id):
    student = StudentProfile.objects.filter(pk=student_id).first()
    if student is None:
        return [], {}
    grouped, leave_index = _risk_dataset(
        StudentProfile.objects.filter(pk=student_id), {}
    )
    bucket = grouped.get(student.pk)
    if bucket is None:
        return [], {}
    rule = resolve_rule(
        load_active_rules(),
        program_id=bucket["program_id"],
        class_group_id=bucket["class_group_id"],
        term_id=None,
    )
    return [_compute_one(bucket, leave_index, rule)], {"students": 1}


def compute_risk_rows_for_students(
    students_qs, filters: dict | None = None
) -> tuple[list[dict], dict]:
    """Batch compute risk rows for given StudentProfile queryset (read-only).

    ``filters`` may include ``term`` (AcademicTerm id), ``date_from``, ``date_to``
    (same keys as reports filters). Used by Advisor Management dashboard summary.
    """
    filters = filters or {}
    from apps.accounts.models import StudentProfile

    if hasattr(students_qs, "values_list"):
        ids = list(students_qs.values_list("id", flat=True))
    else:
        ids = [getattr(s, "id", s) for s in students_qs]
    if not ids:
        return [], {"students": 0}
    students = StudentProfile.objects.filter(id__in=ids)
    grouped, leave_index = _risk_dataset(students, filters)
    if not grouped:
        return [], {"students": 0}
    rules = load_active_rules()
    term_id = filters.get("term")
    rows = []
    for bucket in grouped.values():
        rule = resolve_rule(
            rules,
            program_id=bucket.get("program_id"),
            class_group_id=bucket.get("class_group_id"),
            term_id=term_id,
        )
        rows.append(_compute_one(bucket, leave_index, rule))
    rows.sort(
        key=lambda row: (
            -RISK_LEVEL_ORDER.get(row["risk_level"], 0),
            row.get("attendance_rate", 0),
            row.get("student_code", ""),
        )
    )
    return rows, {"students": len(rows)}


def recalculate(user, filters: dict) -> dict:
    """Recompute risk for the caller's scope and store changed snapshots."""
    rows, _ = _compute_rows(user, filters)
    if not rows:
        return {"evaluated": 0, "stored": 0, "levels": risk_level_counts([])}

    student_ids = [row["student_id"] for row in rows]
    latest_by_student = {}
    for assessment in (
        AttendanceRiskAssessment.objects.filter(student_id__in=student_ids)
        .order_by("student_id", "-created_at")
    ):
        latest_by_student.setdefault(str(assessment.student_id), assessment)

    to_create = []
    for row in rows:
        latest = latest_by_student.get(row["student_id"])
        if latest is not None and latest.risk_level == row["risk_level"]:
            continue
        to_create.append(
            AttendanceRiskAssessment(
                student_id=row["student_id"],
                rule_id=row["rule"].get("id"),
                attendance_rate=row["attendance_rate"],
                risk_level=row["risk_level"],
                reasons=row["reasons"],
                metrics=_snapshot_payload(row)["metrics"],
                source="recalculate",
                assessed_by=user,
            )
        )
    if to_create:
        AttendanceRiskAssessment.objects.bulk_create(to_create)
    return {
        "evaluated": len(rows),
        "stored": len(to_create),
        "levels": risk_level_counts(rows),
    }


def risk_assessment_history(user, student_id) -> list[dict]:
    student = StudentProfile.objects.filter(pk=student_id).first()
    if student is None:
        raise NotFound("ไม่พบนักศึกษา")
    authorize_student(user, student)
    return [
        serialize_assessment(item)
        for item in AttendanceRiskAssessment.objects.filter(student=student)
        .select_related("rule", "assessed_by")
        .order_by("-created_at")
    ]


# ---------------------------------------------------------------------------
# Interventions
# ---------------------------------------------------------------------------
def _user_label(user) -> str | None:
    if not user:
        return None
    full_name = f"{user.first_name} {user.last_name}".strip()
    if full_name:
        return full_name
    profile = getattr(user, "instructor_profile", None)
    if profile is not None:
        profile_name = f"{profile.first_name} {profile.last_name}".strip()
        if profile_name:
            return profile_name
    return user.username


def serialize_intervention(
    intervention: StudentIntervention, include_notes: bool = True
) -> dict:
    payload = {
        "id": str(intervention.pk),
        "student_id": str(intervention.student_id),
        "student_code": intervention.student.student_code,
        "student_name": (
            f"{intervention.student.first_name} {intervention.student.last_name}".strip()
        ),
        "risk_level": intervention.risk_level,
        "risk_level_display": intervention.get_risk_level_display(),
        "risk_reasons": intervention.risk_reasons,
        "status": intervention.status,
        "status_display": intervention.get_status_display(),
        "assigned_advisor_id": (
            str(intervention.assigned_advisor_id)
            if intervention.assigned_advisor_id
            else None
        ),
        "assigned_advisor_name": _user_label(intervention.assigned_advisor),
        "follow_up_date": intervention.follow_up_date.isoformat()
        if intervention.follow_up_date
        else None,
        "intervention_actions": intervention.intervention_actions,
        "follow_up_result": intervention.follow_up_result,
        "created_by": _user_label(intervention.created_by),
        "updated_by": _user_label(intervention.updated_by),
        "created_at": intervention.created_at.isoformat(),
        "updated_at": intervention.updated_at.isoformat(),
    }
    if include_notes:
        payload["counseling_notes"] = intervention.counseling_notes
    return payload


def _intervention_snapshot(intervention: StudentIntervention) -> dict:
    return {
        "risk_level": intervention.risk_level,
        "status": intervention.status,
        "follow_up_date": intervention.follow_up_date.isoformat()
        if intervention.follow_up_date
        else None,
        "assigned_advisor_id": (
            str(intervention.assigned_advisor_id)
            if intervention.assigned_advisor_id
            else None
        ),
    }


def _record_history(intervention, user, note: str = "") -> StudentInterventionHistory:
    return StudentInterventionHistory.objects.create(
        intervention=intervention,
        status=intervention.status,
        note=note,
        snapshot=_intervention_snapshot(intervention),
        changed_by=user if getattr(user, "is_authenticated", False) else None,
    )


def create_intervention(user, data: dict) -> StudentIntervention:
    student = StudentProfile.objects.filter(pk=data["student_id"]).first()
    if student is None:
        raise NotFound("ไม่พบนักศึกษา")
    authorize_student_write(user, student)

    advisor = None
    if data.get("assigned_advisor_id"):
        advisor = _resolve_advisor(data["assigned_advisor_id"])

    # Freeze the current risk result on the case for context and history.
    rows, _ = _compute_rows_for_student_id(student.pk)
    risk = rows[0] if rows else None

    intervention = StudentIntervention.objects.create(
        student=student,
        assigned_advisor=advisor,
        risk_level=risk["risk_level"] if risk else (data.get("risk_level") or "at_risk"),
        risk_reasons=risk["reasons"] if risk else [],
        status=data.get("status") or ("assigned" if advisor else "identified"),
        follow_up_date=data.get("follow_up_date"),
        counseling_notes=data.get("counseling_notes", ""),
        intervention_actions=data.get("intervention_actions") or [],
        follow_up_result=data.get("follow_up_result", ""),
        created_by=user,
        updated_by=user,
    )
    _record_history(intervention, user, note="เปิดเคสช่วยเหลือ")
    if risk is not None:
        snapshot_student_risk(student.pk, actor=user, source="intervention")
    return intervention


def update_intervention(user, intervention: StudentIntervention, data: dict) -> StudentIntervention:
    _authorize_intervention(user, intervention)
    changed = []
    if "assigned_advisor_id" in data:
        intervention.assigned_advisor = (
            _resolve_advisor(data["assigned_advisor_id"])
            if data["assigned_advisor_id"]
            else None
        )
        changed.append("assigned_advisor")
    for field in ("status", "follow_up_date", "counseling_notes", "follow_up_result"):
        if field in data:
            setattr(intervention, field, data[field])
            changed.append(field)
    if "intervention_actions" in data:
        intervention.intervention_actions = data["intervention_actions"] or []
        changed.append("intervention_actions")
    intervention.updated_by = user
    intervention.save()

    note = data.get("note") or (
        f"อัปเดต: {', '.join(changed)}" if changed else "บันทึกความคืบหน้า"
    )
    _record_history(intervention, user, note=note)
    return intervention


def _resolve_advisor(user_id):
    from apps.accounts.models import User

    advisor = User.objects.filter(pk=user_id, is_active=True).first()
    if advisor is None:
        raise ValidationError({"assigned_advisor_id": "ไม่พบผู้ใช้ที่ระบุ"})
    if advisor.role not in {"admin", "instructor"}:
        raise ValidationError(
            {"assigned_advisor_id": "ผู้รับผิดชอบต้องเป็นอาจารย์หรือผู้ดูแลระบบ"}
        )
    return advisor


def list_interventions(user, filters: dict, status_filter=None, risk_level=None):
    qs = intervention_scope_queryset(user)
    if "student" in filters:
        qs = qs.filter(student_id=filters["student"])
    if "program" in filters:
        qs = qs.filter(student__program_id=filters["program"])
    if "class_group" in filters:
        qs = qs.filter(student__class_group_id=filters["class_group"])
    if "search" in filters:
        term = filters["search"]
        qs = qs.filter(
            Q(student__student_code__icontains=term)
            | Q(student__first_name__icontains=term)
            | Q(student__last_name__icontains=term)
        )
    if status_filter:
        valid = {choice[0] for choice in StudentIntervention.STATUS_CHOICES}
        if status_filter not in valid:
            raise ValidationError(
                {"status": "ค่าที่รองรับ: " + ", ".join(sorted(valid))}
            )
        qs = qs.filter(status=status_filter)
    if risk_level:
        if risk_level not in LEVEL_KEYS:
            raise ValidationError({"risk_level": "ค่าที่รองรับ: " + ", ".join(LEVEL_KEYS)})
        qs = qs.filter(risk_level=risk_level)
    return qs.order_by("-updated_at")


def intervention_history(user, intervention: StudentIntervention) -> list[dict]:
    _authorize_intervention(user, intervention)
    return [
        {
            "id": str(item.pk),
            "status": item.status,
            "status_display": item.get_status_display(),
            "note": item.note,
            "snapshot": item.snapshot,
            "changed_by": _user_label(item.changed_by),
            "created_at": item.created_at.isoformat(),
        }
        for item in intervention.history.select_related("changed_by").order_by(
            "-created_at"
        )
    ]


def get_intervention(user, intervention_id) -> StudentIntervention:
    """Fetch a case visible to the caller (404 when out of scope)."""
    intervention = (
        intervention_scope_queryset(user).filter(pk=intervention_id).first()
    )
    if intervention is None:
        raise NotFound("ไม่พบเคสช่วยเหลือ")
    _authorize_intervention(user, intervention)
    return intervention


# ---------------------------------------------------------------------------
# Attendance-correction hook (wired in apps.py)
# ---------------------------------------------------------------------------
def _snapshot_after_correction(student_id) -> None:
    try:
        snapshot_student_risk(student_id, source="correction")
    except Exception:  # pragma: no cover - reporting must never break attendance
        logger.exception("risk snapshot after attendance correction failed")
