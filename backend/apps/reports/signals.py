"""Wire the attendance-correction hook for risk reassessment (Phase 3).

Only *updates* and deletes create a snapshot; normal check-ins stay untouched so
the attendance-taking flow is never slowed down by reporting work.
"""
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.attendance.models import AttendanceRecord

from . import risk


@receiver(
    post_save,
    sender=AttendanceRecord,
    dispatch_uid="reports.risk_on_attendance_record_save",
)
def _on_attendance_record_saved(sender, instance, created, raw=False, **kwargs):
    if created or raw:
        return
    risk._snapshot_after_correction(instance.student_id)


@receiver(
    post_delete,
    sender=AttendanceRecord,
    dispatch_uid="reports.risk_on_attendance_record_delete",
)
def _on_attendance_record_deleted(sender, instance, **kwargs):
    risk._snapshot_after_correction(instance.student_id)
