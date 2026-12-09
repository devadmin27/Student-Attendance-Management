"""Business rules for Advisor Management (Phase 1)."""
from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import InstructorProfile, StudentProfile
from apps.advisor_management.models import (
    AdvisorGroup,
    AdvisorGroupAdvisor,
    AdvisorGroupMembership,
)


def ensure_group_active(group: AdvisorGroup) -> None:
    if group.status != AdvisorGroup.STATUS_ACTIVE:
        raise ValidationError("ไม่สามารถแก้ไขหรือเพิ่มสมาชิกในกลุ่มที่ไม่ใช่สถานะ active ได้")


def get_instructor_profile_for_user(user) -> InstructorProfile | None:
    """Return InstructorProfile for an authenticated instructor user, or None.
    Related name on User -> InstructorProfile is ``instructor_profile`` (accounts.models).
    """
    if not user or not getattr(user, "is_authenticated", False):
        return None
    if getattr(user, "role", None) != "instructor":
        return None
    try:
        return user.instructor_profile
    except InstructorProfile.DoesNotExist:
        return None
    except AttributeError:
        return None


def user_is_group_advisor(user, group: AdvisorGroup) -> bool:
    profile = get_instructor_profile_for_user(user)
    if not profile:
        return False
    return AdvisorGroupAdvisor.objects.filter(
        advisor_group=group,
        instructor=profile,
        ended_at__isnull=True,
    ).exists()


def user_is_group_owner(user, group: AdvisorGroup) -> bool:
    profile = get_instructor_profile_for_user(user)
    if not profile:
        return False
    return AdvisorGroupAdvisor.objects.filter(
        advisor_group=group,
        instructor=profile,
        role_in_group=AdvisorGroupAdvisor.ROLE_OWNER,
        ended_at__isnull=True,
    ).exists()


@transaction.atomic
def add_group_owner(group: AdvisorGroup, instructor: InstructorProfile, assigned_by=None) -> AdvisorGroupAdvisor:
    ensure_group_active(group)
    link, _created = AdvisorGroupAdvisor.objects.get_or_create(
        advisor_group=group,
        instructor=instructor,
        ended_at__isnull=True,
        defaults={
            "role_in_group": AdvisorGroupAdvisor.ROLE_OWNER,
            "assigned_by": assigned_by,
        },
    )
    if link.role_in_group != AdvisorGroupAdvisor.ROLE_OWNER:
        link.role_in_group = AdvisorGroupAdvisor.ROLE_OWNER
        link.assigned_by = assigned_by
        link.save(update_fields=["role_in_group", "assigned_by"])
    return link


@transaction.atomic
def add_advisor_to_group(
    group: AdvisorGroup,
    instructor: InstructorProfile,
    role_in_group: str,
    assigned_by=None,
) -> AdvisorGroupAdvisor:
    ensure_group_active(group)
    if role_in_group not in dict(AdvisorGroupAdvisor.ROLE_CHOICES):
        raise ValidationError("role_in_group ไม่ถูกต้อง")
    existing_active = AdvisorGroupAdvisor.objects.filter(
        advisor_group=group, instructor=instructor, ended_at__isnull=True
    ).first()
    if existing_active:
        raise ValidationError("อาจารย์คนนี้อยู่ในกลุ่มแล้ว (ยัง active)")
    return AdvisorGroupAdvisor.objects.create(
        advisor_group=group,
        instructor=instructor,
        role_in_group=role_in_group,
        assigned_by=assigned_by,
    )


@transaction.atomic
def end_advisor_link(link: AdvisorGroupAdvisor, actor=None) -> AdvisorGroupAdvisor:
    if link.ended_at is not None:
        return link
    if link.role_in_group == AdvisorGroupAdvisor.ROLE_OWNER and link.advisor_group.status == AdvisorGroup.STATUS_ACTIVE:
        owners_active = AdvisorGroupAdvisor.objects.filter(
            advisor_group=link.advisor_group,
            role_in_group=AdvisorGroupAdvisor.ROLE_OWNER,
            ended_at__isnull=True,
        ).exclude(pk=link.pk).count()
        if owners_active < 1:
            raise ValidationError("ไม่สามารถลบที่ปรึกษาหลักคนสุดท้ายของกลุ่มที่ยัง active ได้")
    link.ended_at = timezone.now()
    link.save(update_fields=["ended_at"])
    return link


@transaction.atomic
def set_advisor_role(link: AdvisorGroupAdvisor, role_in_group: str, actor=None) -> AdvisorGroupAdvisor:
    ensure_group_active(link.advisor_group)
    if role_in_group not in dict(AdvisorGroupAdvisor.ROLE_CHOICES):
        raise ValidationError("role_in_group ไม่ถูกต้อง")
    if link.ended_at is not None:
        raise ValidationError("ไม่สามารถเปลี่ยนบทบาทของรายการที่สิ้นสุดแล้วได้")
    if link.role_in_group == AdvisorGroupAdvisor.ROLE_OWNER and role_in_group != AdvisorGroupAdvisor.ROLE_OWNER:
        others = AdvisorGroupAdvisor.objects.filter(
            advisor_group=link.advisor_group,
            role_in_group=AdvisorGroupAdvisor.ROLE_OWNER,
            ended_at__isnull=True,
        ).exclude(pk=link.pk).count()
        if others < 1:
            raise ValidationError("ต้องมีที่ปรึกษาหลักอย่างน้อย 1 คนในกลุ่ม")
    link.role_in_group = role_in_group
    link.save(update_fields=["role_in_group"])
    return link


@transaction.atomic
def add_member_to_group(
    group: AdvisorGroup,
    student: StudentProfile,
    is_primary: bool = False,
    note: str = "",
    added_by=None,
) -> AdvisorGroupMembership:
    ensure_group_active(group)
    if AdvisorGroupMembership.objects.filter(advisor_group=group, student=student, ended_at__isnull=True).exists():
        raise ValidationError("นักศึกษาคนนี้อยู่ในกลุ่มนี้แล้ว")
    if is_primary:
        existing_primary = AdvisorGroupMembership.objects.filter(
            student=student,
            is_primary=True,
            ended_at__isnull=True,
        ).select_related("advisor_group").first()
        if existing_primary:
            raise ValidationError("นักศึกษามีที่ปรึกษาหลักอยู่แล้วในกลุ่มอื่นที่ active")
    return AdvisorGroupMembership.objects.create(
        advisor_group=group,
        student=student,
        is_primary=is_primary,
        note=note or "",
    )


@transaction.atomic
def end_membership(membership: AdvisorGroupMembership) -> AdvisorGroupMembership:
    if membership.ended_at is not None:
        return membership
    membership.ended_at = timezone.now()
    membership.save(update_fields=["ended_at"])
    return membership


@transaction.atomic
def move_membership_to_group(
    membership: AdvisorGroupMembership, target_group: AdvisorGroup, make_primary: bool = False
) -> AdvisorGroupMembership:
    ensure_group_active(target_group)
    if membership.ended_at is not None:
        raise ValidationError("ไม่สามารถย้ายสมาชิกที่สิ้นสุดแล้วได้")
    if membership.advisor_group_id == target_group.id:
        raise ValidationError("นักศึกษาอยู่ในกลุ่มปลายทางอยู่แล้ว")
    membership.ended_at = timezone.now()
    membership.save(update_fields=["ended_at"])
    is_primary = make_primary or membership.is_primary
    if is_primary:
        existing_primary = AdvisorGroupMembership.objects.filter(
            student=membership.student,
            is_primary=True,
            ended_at__isnull=True,
        ).exists()
        if existing_primary:
            is_primary = False
    new_mem = AdvisorGroupMembership.objects.create(
        advisor_group=target_group,
        student=membership.student,
        is_primary=is_primary,
        note=membership.note or "",
    )
    return new_mem
