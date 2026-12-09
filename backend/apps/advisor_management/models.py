"""Advisor Management models.

Domains: AdvisorGroup, AdvisorGroupAdvisor, AdvisorGroupMembership.
Rules (enforced in services + partial indexes where applicable):
- Group status in {active, inactive, archived}. Do not add/move members into non-active groups.
- One active primary advisor group per student (enforced via service + DB partial strategy in migrations).
"""
import uuid

from django.conf import settings
from django.db import models


class AdvisorGroup(models.Model):
    STATUS_ACTIVE = "active"
    STATUS_INACTIVE = "inactive"
    STATUS_ARCHIVED = "archived"

    STATUS_CHOICES = (
        (STATUS_ACTIVE, "ใช้งานอยู่"),
        (STATUS_INACTIVE, "ไม่ใช้งาน"),
        (STATUS_ARCHIVED, "จัดเก็บ"),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    program = models.ForeignKey(
        "academics.Program",
        on_delete=models.PROTECT,
        related_name="advisor_groups",
        verbose_name="หลักสูตร",
    )
    class_group = models.ForeignKey(
        "academics.ClassGroup",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="advisor_groups",
        verbose_name="กลุ่มเรียน",
    )
    academic_year_level = models.PositiveSmallIntegerField(
        "ระดับชั้นปี",
        null=True,
        blank=True,
        help_text="1-4 ตามโครงสร้างปีการศึกษา",
    )
    academic_term = models.ForeignKey(
        "academics.AcademicTerm",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="advisor_groups",
        verbose_name="ภาคการศึกษา",
    )
    group_name = models.CharField("ชื่อกลุ่มที่ปรึกษา", max_length=200)
    status = models.CharField(
        "สถานะ", max_length=16, choices=STATUS_CHOICES, default=STATUS_ACTIVE, db_index=True
    )
    note = models.TextField("หมายเหตุ", blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="advisor_groups_created",
        verbose_name="ผู้สร้าง",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "advisor_groups"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["program", "status"]),
            models.Index(fields=["class_group", "status"]),
        ]

    def __str__(self) -> str:
        return self.group_name


class AdvisorGroupAdvisor(models.Model):
    ROLE_OWNER = "owner"
    ROLE_CO_ADVISOR = "co_advisor"

    ROLE_CHOICES = (
        (ROLE_OWNER, "ที่ปรึกษาหลัก"),
        (ROLE_CO_ADVISOR, "ที่ปรึกษาร่วม"),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    advisor_group = models.ForeignKey(
        AdvisorGroup,
        on_delete=models.CASCADE,
        related_name="advisor_links",
        verbose_name="กลุ่มที่ปรึกษา",
    )
    instructor = models.ForeignKey(
        "accounts.InstructorProfile",
        on_delete=models.PROTECT,
        related_name="advisor_group_links",
        verbose_name="อาจารย์",
    )
    role_in_group = models.CharField(
        "บทบาทในกลุ่ม", max_length=20, choices=ROLE_CHOICES
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="advisor_assignments_made",
        verbose_name="ผู้มอบหมาย",
    )
    assigned_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField("สิ้นสุดเมื่อ", null=True, blank=True)

    class Meta:
        db_table = "advisor_group_advisors"
        ordering = ["-assigned_at"]
        indexes = [
            models.Index(fields=["advisor_group", "ended_at"]),
            models.Index(fields=["instructor", "ended_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.advisor_group_id} - {self.instructor_id} ({self.role_in_group})"


class AdvisorGroupMembership(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    advisor_group = models.ForeignKey(
        AdvisorGroup,
        on_delete=models.PROTECT,
        related_name="memberships",
        verbose_name="กลุ่มที่ปรึกษา",
    )
    student = models.ForeignKey(
        "accounts.StudentProfile",
        on_delete=models.PROTECT,
        related_name="advisor_memberships",
        verbose_name="นักศึกษา",
    )
    is_primary = models.BooleanField("เป็นที่ปรึกษาหลัก", default=False)
    joined_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField("สิ้นสุดเมื่อ", null=True, blank=True)
    note = models.TextField("หมายเหตุ", blank=True, default="")

    class Meta:
        db_table = "advisor_group_memberships"
        ordering = ["-joined_at"]
        indexes = [
            models.Index(fields=["advisor_group", "ended_at"]),
            models.Index(fields=["student", "ended_at"]),
            models.Index(fields=["student", "is_primary", "ended_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.student_id} -> {self.advisor_group_id}"
