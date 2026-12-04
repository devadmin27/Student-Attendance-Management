"""Reporting Phase 3 — configurable risk rules and student support tracking.

These tables never duplicate attendance figures. Risk levels are always derived
from the authoritative ``AttendanceRecord`` / ``LeaveRequest`` rows at request
time; the assessment table only keeps auditable snapshots (one row per level
change) so historic risk decisions can be reviewed later.
"""
import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


RISK_LEVEL_CHOICES = (
    ("normal", "ปกติ"),
    ("monitoring", "เฝ้าระวัง"),
    ("at_risk", "เสี่ยง"),
    ("high_risk", "เสี่ยงสูง"),
)

RISK_LEVEL_ORDER = {
    "normal": 0,
    "monitoring": 1,
    "at_risk": 2,
    "high_risk": 3,
}


class AttendanceRiskRule(models.Model):
    """Configurable thresholds + indicators for at-risk detection (spec §7).

    The most specific active row wins: program/class group/term filters are
    matched against the student's current enrolment. When no row matches, the
    built-in defaults in ``apps.reports.risk.DEFAULT_RULE`` are used.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField("ชื่อกฎ", max_length=120)
    program = models.ForeignKey(
        "academics.Program", on_delete=models.CASCADE, null=True, blank=True,
        related_name="attendance_risk_rules", verbose_name="หลักสูตร",
    )
    class_group = models.ForeignKey(
        "academics.ClassGroup", on_delete=models.CASCADE, null=True, blank=True,
        related_name="attendance_risk_rules", verbose_name="กลุ่มเรียน",
    )
    academic_term = models.ForeignKey(
        "academics.AcademicTerm", on_delete=models.CASCADE, null=True, blank=True,
        related_name="attendance_risk_rules", verbose_name="ภาคการศึกษา",
    )

    # Attendance-rate bands (spec §7 example: 90 / 80 / 70).
    normal_threshold = models.FloatField(
        "เกณฑ์ปกติ (>=)", default=90.0,
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)],
    )
    monitoring_threshold = models.FloatField(
        "เกณฑ์เฝ้าระวัง (>=)", default=80.0,
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)],
    )
    at_risk_threshold = models.FloatField(
        "เกณฑ์เสี่ยง (>=)", default=70.0,
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)],
    )

    # Additional indicators (all optional by nature; 0 disables one).
    consecutive_absence_threshold = models.PositiveSmallIntegerField(
        "ขาดเรียนติดต่อกัน (คาบ)", default=3
    )
    frequent_absence_days = models.PositiveSmallIntegerField(
        "ช่วงเวลานับขาดบ่อย (วัน)", default=30
    )
    frequent_absence_threshold = models.PositiveSmallIntegerField(
        "ขาดบ่อย (ครั้ง)", default=3
    )
    course_absence_threshold = models.PositiveSmallIntegerField(
        "ขาดในรายวิชาเดียว (ครั้ง)", default=3
    )
    late_threshold = models.PositiveSmallIntegerField(
        "มาสาย (ครั้ง)", default=4
    )
    decline_threshold_points = models.FloatField(
        "อัตราเข้าเรียนลดลง (จุด)", default=15.0,
        validators=[MinValueValidator(0.0), MaxValueValidator(100.0)],
    )

    is_active = models.BooleanField("เปิดใช้งาน", default=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="created_attendance_risk_rules", verbose_name="ผู้สร้าง",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "attendance_risk_rules"
        ordering = ["name"]
        indexes = [
            models.Index(fields=["is_active", "program"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(normal_threshold__gt=models.F("monitoring_threshold")),
                name="risk_rule_normal_gt_monitoring",
            ),
            models.CheckConstraint(
                condition=models.Q(monitoring_threshold__gt=models.F("at_risk_threshold")),
                name="risk_rule_monitoring_gt_at_risk",
            ),
        ]

    def __str__(self):
        scope = self.program.program_name if self.program_id else "ทั้งระบบ"
        return f"{self.name} ({scope})"


class AttendanceRiskAssessment(models.Model):
    """Historic snapshot of a student's computed risk level (spec §7 rule 8)."""

    SOURCE_CHOICES = (
        ("recalculate", "คำนวณใหม่ตามคำสั่ง"),
        ("correction", "แก้ไขบันทึกการเข้าเรียน"),
        ("intervention", "เปิด/อัปเดตเคสช่วยเหลือ"),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.ForeignKey(
        "accounts.StudentProfile", on_delete=models.CASCADE,
        related_name="risk_assessments", verbose_name="นักศึกษา",
    )
    rule = models.ForeignKey(
        AttendanceRiskRule, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="assessments", verbose_name="กฎที่ใช้",
    )
    academic_term = models.ForeignKey(
        "academics.AcademicTerm", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="risk_assessments", verbose_name="ภาคการศึกษา",
    )
    attendance_rate = models.FloatField("อัตราการเข้าเรียน", default=0.0)
    risk_level = models.CharField(
        "ระดับความเสี่ยง", max_length=16, choices=RISK_LEVEL_CHOICES
    )
    reasons = models.JSONField("เหตุผล", default=list, blank=True)
    metrics = models.JSONField("ตัวชี้วัด", default=dict, blank=True)
    source = models.CharField(
        "ที่มา", max_length=16, choices=SOURCE_CHOICES, default="recalculate"
    )
    assessed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="risk_assessments_made", verbose_name="ผู้ประเมิน",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "attendance_risk_assessments"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["student", "-created_at"]),
            models.Index(fields=["risk_level", "-created_at"]),
        ]

    def __str__(self):
        return f"{self.student} — {self.get_risk_level_display()} ({self.created_at:%Y-%m-%d})"


class StudentIntervention(models.Model):
    """Student support case (spec §7 "Student Support Tracking")."""

    STATUS_CHOICES = (
        ("identified", "ระบุความเสี่ยง"),
        ("assigned", "มอบหมายที่ปรึกษา"),
        ("contacting", "กำลังติดต่อนักศึกษา"),
        ("counseling_scheduled", "นัดให้คำปรึกษา"),
        ("under_follow_up", "ติดตามผล"),
        ("resolved", "แก้ไขแล้ว"),
        ("escalated", "ส่งต่อ/ยกระดับ"),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.ForeignKey(
        "accounts.StudentProfile", on_delete=models.CASCADE,
        related_name="interventions", verbose_name="นักศึกษา",
    )
    assigned_advisor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="assigned_interventions", verbose_name="อาจารย์ที่ปรึกษา",
    )
    risk_level = models.CharField(
        "ระดับความเสี่ยง", max_length=16, choices=RISK_LEVEL_CHOICES,
        default="at_risk",
    )
    risk_reasons = models.JSONField("เหตุผลความเสี่ยง", default=list, blank=True)
    status = models.CharField(
        "สถานะ", max_length=24, choices=STATUS_CHOICES, default="identified",
        db_index=True,
    )
    follow_up_date = models.DateField("วันติดตามผล", null=True, blank=True)
    counseling_notes = models.TextField("บันทึกการให้คำปรึกษา", blank=True, default="")
    intervention_actions = models.JSONField(
        "การดำเนินการ", default=list, blank=True,
        help_text="รายการ {date, action, by} — เก็บทุกครั้งที่บันทึก",
    )
    follow_up_result = models.TextField("ผลการติดตาม", blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="created_interventions", verbose_name="ผู้เปิดเคส",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="updated_interventions", verbose_name="ผู้แก้ไขล่าสุด",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "student_interventions"
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["student", "-updated_at"]),
            models.Index(fields=["status", "-updated_at"]),
            models.Index(fields=["assigned_advisor", "status"]),
        ]

    def __str__(self):
        return f"{self.student} — {self.get_status_display()}"


class StudentInterventionHistory(models.Model):
    """Append-only status/action trail for a support case."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    intervention = models.ForeignKey(
        StudentIntervention, on_delete=models.CASCADE,
        related_name="history", verbose_name="เคสช่วยเหลือ",
    )
    status = models.CharField(
        "สถานะ", max_length=24, choices=StudentIntervention.STATUS_CHOICES
    )
    note = models.TextField("หมายเหตุ", blank=True, default="")
    snapshot = models.JSONField("ข้อมูล ณ ขณะนั้น", default=dict, blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="intervention_history_entries", verbose_name="ผู้บันทึก",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "student_intervention_history"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["intervention", "-created_at"]),
        ]

    def __str__(self):
        return f"{self.intervention_id} — {self.get_status_display()}"
