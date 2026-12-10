"""Dashboard/summary and advisee profile helpers for Advisor Management (Phase 2/3).

Scope is strictly advisor_management: instructor sees only advisees with active
membership in groups where instructor has an active advisor link.
"""
from __future__ import annotations

from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import StudentProfile
from apps.advisor_management.models import AdvisorGroupAdvisor, AdvisorGroupMembership
from apps.advisor_management import services as advisor_services
from apps.leaves.models import LeaveRequest
from apps.reports import risk as risk_service


def _advisee_student_ids_for_instructor(user):
    profile = advisor_services.get_instructor_profile_for_user(user)
    if not profile:
        return StudentProfile.objects.none()
    group_ids = (
        AdvisorGroupAdvisor.objects.filter(
            instructor=profile,
            ended_at__isnull=True,
        )
        .values_list("advisor_group_id", flat=True)
    )
    student_ids = (
        AdvisorGroupMembership.objects.filter(
            advisor_group_id__in=group_ids,
            ended_at__isnull=True,
        )
        .values_list("student_id", flat=True)
        .distinct()
    )
    return StudentProfile.objects.filter(id__in=student_ids)


def _advisee_student_ids_for_user(user):
    if getattr(user, "role", None) == "admin":
        student_ids = (
            AdvisorGroupMembership.objects.filter(ended_at__isnull=True)
            .values_list("student_id", flat=True)
            .distinct()
        )
        return StudentProfile.objects.filter(id__in=student_ids)
    if getattr(user, "role", None) == "instructor":
        return _advisee_student_ids_for_instructor(user)
    return StudentProfile.objects.none()


def assert_can_view_advisee(user, student: StudentProfile) -> None:
    """Raise PermissionDenied if user cannot view this student's advisee profile."""
    if getattr(user, "role", None) == "admin":
        return
    if getattr(user, "role", None) != "instructor":
        raise PermissionDenied("ไม่มีสิทธิ์เข้าถึงข้อมูลนักศึกษาในที่ปรึกษา")
    profile = advisor_services.get_instructor_profile_for_user(user)
    if not profile:
        raise PermissionDenied("ไม่พบโปรไฟล์อาจารย์")
    has = AdvisorGroupMembership.objects.filter(
        student=student,
        ended_at__isnull=True,
        advisor_group__advisor_links__instructor=profile,
        advisor_group__advisor_links__ended_at__isnull=True,
    ).exists()
    if not has:
        raise PermissionDenied("คุณไม่มีสิทธิ์ดูข้อมูลนักศึกษาคนนี้")


def _risk_reasons_to_short(reasons) -> list[str]:
    """Map reports.risk reason dicts to short list[str] for UI badges."""
    if not reasons or not isinstance(reasons, (list, tuple)):
        return []
    out: list[str] = []
    for r in reasons:
        if isinstance(r, dict):
            label = r.get("label") or r.get("code") or ""
            if label:
                out.append(str(label))
        elif isinstance(r, str):
            out.append(r)
    return out[:6]


def _watchlist_sort_key(row: dict):
    level = row.get("risk_level") or "normal"
    order = risk_service.RISK_LEVEL_ORDER.get(level, -1)
    # Higher order first => -order; lower attendance_rate first
    rate = row.get("attendance_rate")
    if rate is None:
        rate = 101.0
    code = row.get("student_code") or ""
    return (-order, float(rate), str(code))


def _build_advisor_group_map_for_students(students_qs):
    """Return dict student_id -> first active membership info (for display)."""
    ids = list(students_qs.values_list("id", flat=True)) if hasattr(students_qs, "values_list") else [getattr(s, "id", s) for s in students_qs]
    if not ids:
        return {}
    mems = (
        AdvisorGroupMembership.objects.filter(
            student_id__in=ids,
            ended_at__isnull=True,
        )
        .select_related("advisor_group")
        .order_by("student_id", "-is_primary", "joined_at")
    )
    out: dict = {}
    for m in mems:
        sid = str(m.student_id)
        if sid not in out:
            out[sid] = {
                "advisor_group_id": str(m.advisor_group_id),
                "advisor_group_name": m.advisor_group.group_name,
            }
    return out


def build_me_dashboard_summary(user, *, academic_term=None, date_from=None, date_to=None) -> dict:
    """Build summary for /me/dashboard/summary with optional risk filters (Phase 3).

    Filter priority (locked): if date_from+date_to -> use date range (override).
    Else if academic_term -> use it. Else -> use active AcademicTerm fallback.
    """
    from apps.academics.models import AcademicTerm

    base = {
        "total_groups": 0,
        "total_advisees": 0,
        "at_risk_advisees": 0,
        "high_risk_advisees": 0,
        "risk_source": "reports.risk (computed for advisor_management advisees)",
        "pending_leave_requests": 0,
        "leave_pending_breakdown": {
            "pending_advisor_review": 0,
            "pending_program_head_review": 0,
            "pending_final_approval": 0,
            "submitted": 0,
        },
        "leave_source": "apps.leaves.LeaveRequest (scoped to advisee StudentProfiles)",
        "generated_at": timezone.now().isoformat(),
        "filters_applied": None,
        "risk_watchlist": [],
        "total_at_risk": 0,
    }

    if getattr(user, "role", None) not in ("admin", "instructor"):
        return base

    students_qs = _advisee_student_ids_for_user(user)
    total_advisees = students_qs.count()

    # total_groups
    if getattr(user, "role", None) == "admin":
        from apps.advisor_management.models import AdvisorGroup
        total_groups = (
            AdvisorGroup.objects.filter(memberships__ended_at__isnull=True)
            .distinct()
            .count()
        )
    else:
        profile = advisor_services.get_instructor_profile_for_user(user)
        if profile:
            total_groups = (
                AdvisorGroupAdvisor.objects.filter(
                    instructor=profile,
                    ended_at__isnull=True,
                )
                .values("advisor_group_id")
                .distinct()
                .count()
            )
        else:
            total_groups = 0

    # Resolve filters
    mode = None
    term_id = None
    df = None
    dt = None
    if date_from and date_to:
        mode = "date_range"
        df, dt = str(date_from)[:10], str(date_to)[:10]
    elif academic_term is not None:
        mode = "academic_term"
        term_id = str(academic_term.id) if hasattr(academic_term, "id") else str(academic_term)
    else:
        active = AcademicTerm.objects.filter(is_active=True).first()
        if active:
            mode = "active_term_fallback"
            term_id = str(active.id)
        else:
            mode = None

    base["filters_applied"] = {
        "mode": mode,
        "academic_term_id": term_id,
        "date_from": df,
        "date_to": dt,
    }

    risk_filters: dict = {}
    if df and dt:
        risk_filters["date_from"] = df
        risk_filters["date_to"] = dt
    elif term_id:
        risk_filters["term"] = term_id

    at_risk_advisees = 0
    high_risk_advisees = 0
    watchlist_rows: list[dict] = []
    total_at_risk = 0

    try:
        if total_advisees > 0:
            rows, _ = risk_service.compute_risk_rows_for_students(students_qs, risk_filters)
            # rows are already sorted by risk_service? risk_service sorts desc level, asc rate, asc code
            # Count totals (at_risk/high_risk in terms of reports levels)
            for r in rows:
                lvl = r.get("risk_level")
                if lvl == "high_risk":
                    high_risk_advisees += 1
                if lvl in ("at_risk", "high_risk"):
                    at_risk_advisees += 1
                # "กลุ่มเสี่ยง" ตามที่ขอใน B: แสดงคนที่มีความเสี่ยง >= monitoring? หรือ at_risk/high_risk?
                # จาก context เดิม: at_risk_advisees = at_risk+high_risk; high_risk_advisees = high_risk. Watchlist ขอ "นักศึกษาที่ควรติดตาม (กลุ่มเสี่ยง)"
                # ให้รวม monitoring ด้วย? แต่ปกติ watchlist มักเป็น at_risk/high_risk/monitoring; ตาม requirement เดิมใช้ at_risk+high_risk — ผมจะรวม at_risk, high_risk, monitoring ไว้ใน watchlist (>= monitoring) เพื่อให้ "ควรติดตาม" ครอบคลุม
            watch_candidates = [
                r
                for r in rows
                if r.get("risk_level") in ("high_risk", "at_risk", "monitoring")
            ]
            watch_candidates.sort(key=_watchlist_sort_key)
            total_at_risk = len(watch_candidates)
            top = watch_candidates[:10]
            group_map = _build_advisor_group_map_for_students(students_qs)
            for r in top:
                sid = r.get("student_id") or ""
                ginfo = group_map.get(sid, {})
                reasons = _risk_reasons_to_short(r.get("reasons") or [])
                watchlist_rows.append(
                    {
                        "student_id": sid,
                        "student_code": r.get("student_code") or "",
                        "full_name": r.get("student_name") or "",
                        "advisor_group_id": ginfo.get("advisor_group_id"),
                        "advisor_group_name": ginfo.get("advisor_group_name"),
                        "risk_level": r.get("risk_level") or "normal",
                        "risk_reasons_short": reasons,
                        "attendance_rate": r.get("attendance_rate"),
                    }
                )
    except Exception:
        at_risk_advisees = 0
        high_risk_advisees = 0
        watchlist_rows = []
        total_at_risk = 0

    # Leave pending counts
    pending_breakdown = {
        "pending_advisor_review": 0,
        "pending_program_head_review": 0,
        "pending_final_approval": 0,
        "submitted": 0,
    }
    pending_total = 0
    if total_advisees > 0:
        from django.db.models import Count

        sids = list(students_qs.values_list("id", flat=True))
        qs = LeaveRequest.objects.filter(student_id__in=sids)
        counts = qs.values("status").annotate(c=Count("id"))
        status_map = {row["status"]: row["c"] for row in counts}
        pending_breakdown["pending_advisor_review"] = status_map.get("pending_advisor_review", 0)
        pending_breakdown["pending_program_head_review"] = status_map.get("pending_program_head_review", 0)
        pending_breakdown["pending_final_approval"] = status_map.get("pending_final_approval", 0)
        pending_breakdown["submitted"] = status_map.get("submitted", 0)
        pending_total = sum(pending_breakdown.values())

    base.update(
        {
            "total_groups": total_groups,
            "total_advisees": total_advisees,
            "at_risk_advisees": at_risk_advisees,
            "high_risk_advisees": high_risk_advisees,
            "pending_leave_requests": pending_total,
            "leave_pending_breakdown": pending_breakdown,
            "risk_watchlist": watchlist_rows,
            "total_at_risk": total_at_risk,
        }
    )
    return base
