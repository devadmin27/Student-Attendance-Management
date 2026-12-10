"""Executive summary for admin (Phase 4).

Scope: system-wide aggregates for advisor_management. No per-person sensitive lists.
"""
from __future__ import annotations

from collections import Counter
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from apps.accounts.models import StudentProfile
from apps.advisor_management.models import AdvisorGroup, AdvisorGroupMembership
from apps.reports import risk as risk_service


def build_executive_summary() -> dict:
    """Build executive summary payload for admin dashboard (aggregates only)."""
    # Groups by status
    from django.db.models import Count

    status_rows = (
        AdvisorGroup.objects.values("status")
        .annotate(c=Count("id"))
        .order_by("status")
    )
    groups_by_status = {"active": 0, "inactive": 0, "archived": 0}
    for row in status_rows:
        s = row.get("status")
        if s in groups_by_status:
            groups_by_status[s] = int(row.get("c") or 0)

    # Advisee grouping (definitions locked in Phase 4 plan)
    primary_active_exists = AdvisorGroupMembership.objects.filter(
        student_id=OuterRef("pk"),
        ended_at__isnull=True,
        is_primary=True,
    )
    students_with_primary_active_membership = StudentProfile.objects.filter(
        Exists(primary_active_exists)
    ).count()

    any_active_membership_exists = AdvisorGroupMembership.objects.filter(
        student_id=OuterRef("pk"),
        ended_at__isnull=True,
    )
    studying_without_active_membership = (
        StudentProfile.objects.filter(status="studying")
        .filter(~Exists(any_active_membership_exists))
        .count()
    )

    # Risk overview: students who have any active membership (ended_at null) in advisor groups
    active_member_student_ids = (
        AdvisorGroupMembership.objects.filter(ended_at__isnull=True)
        .values_list("student_id", flat=True)
        .distinct()
    )
    students_qs = StudentProfile.objects.filter(id__in=active_member_student_ids)
    risk_counts = Counter({k: 0 for k in risk_service.RISK_LEVEL_ORDER.keys()})
    # ensure all known keys present
    for k in ["normal", "monitoring", "at_risk", "high_risk"]:
        risk_counts[k] = risk_counts.get(k, 0)
    try:
        if students_qs.exists():
            rows, _ = risk_service.compute_risk_rows_for_students(students_qs, {})
            for r in rows:
                lvl = r.get("risk_level") or "normal"
                if lvl in risk_counts:
                    risk_counts[lvl] += 1
                else:
                    risk_counts[lvl] = risk_counts.get(lvl, 0) + 1
    except Exception:
        # keep zeros on failure to avoid breaking admin page
        pass

    risk_overview = {
        "normal": int(risk_counts.get("normal", 0)),
        "monitoring": int(risk_counts.get("monitoring", 0)),
        "at_risk": int(risk_counts.get("at_risk", 0)),
        "high_risk": int(risk_counts.get("high_risk", 0)),
    }
    # include any extra levels if present
    for k, v in risk_counts.items():
        if k not in risk_overview:
            risk_overview[k] = int(v)

    return {
        "groups_by_status": groups_by_status,
        "advisee_grouping": {
            "students_with_primary_active_membership": int(students_with_primary_active_membership),
            "studying_without_active_membership": int(studying_without_active_membership),
        },
        "risk_overview": risk_overview,
        "generated_at": timezone.now().isoformat(),
    }
