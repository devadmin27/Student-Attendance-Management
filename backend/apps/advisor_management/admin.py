"""Django admin for Advisor Management (support/operations)."""
from __future__ import annotations

from django.contrib import admin, messages
from django.db.models import ProtectedError

from apps.advisor_management.models import AdvisorGroup, AdvisorGroupAdvisor, AdvisorGroupMembership


class AdvisorGroupAdvisorInline(admin.TabularInline):
    model = AdvisorGroupAdvisor
    extra = 0
    readonly_fields = ["assigned_at"]


class AdvisorGroupMembershipInline(admin.TabularInline):
    model = AdvisorGroupMembership
    extra = 0
    readonly_fields = ["joined_at"]


@admin.register(AdvisorGroup)
class AdvisorGroupAdmin(admin.ModelAdmin):
    list_display = [
        "group_name",
        "program",
        "class_group",
        "academic_year_level",
        "academic_term",
        "status",
        "created_by",
        "created_at",
    ]
    list_filter = ["status", "program", "academic_term"]
    search_fields = ["group_name", "program__program_name", "class_group__group_name"]
    readonly_fields = ["created_at", "updated_at"]
    inlines = [AdvisorGroupAdvisorInline, AdvisorGroupMembershipInline]

    def delete_model(self, request, obj: AdvisorGroup) -> None:
        if obj.status == AdvisorGroup.STATUS_ACTIVE:
            self.message_user(
                request,
                "ไม่สามารถลบกลุ่มที่ยังสถานะ active ได้ กรุณาเปลี่ยนเป็น inactive หรือ archived ก่อน",
                level=messages.ERROR,
            )
            return
        try:
            super().delete_model(request, obj)
        except ProtectedError:
            self.message_user(
                request,
                "ไม่สามารถลบกลุ่มได้ เนื่องจากมีข้อมูลที่เกี่ยวข้อง (Protected). กรุณาลบ/ยกเลิกความเชื่อมโยงก่อน หรือตั้งเป็น archived",
                level=messages.ERROR,
            )

    def delete_queryset(self, request, queryset):
        blocked = queryset.filter(status=AdvisorGroup.STATUS_ACTIVE)
        if blocked.exists():
            self.message_user(
                request,
                f"ข้ามการลบกลุ่มที่ยัง active ({blocked.count()} รายการ) — กรุณาเปลี่ยนสถานะก่อน",
                level=messages.ERROR,
            )
        deletable = queryset.exclude(status=AdvisorGroup.STATUS_ACTIVE)
        if deletable.exists():
            try:
                count = deletable.count()
                deletable.delete()
                self.message_user(
                    request,
                    f"ลบกลุ่มแล้ว {count} รายการ (เฉพาะรายการที่ไม่ใช่ active)",
                    level=messages.SUCCESS,
                )
            except ProtectedError:
                self.message_user(
                    request,
                    "ไม่สามารถลบบางรายการได้ เนื่องจากมีข้อมูลที่เกี่ยวข้อง (Protected).",
                    level=messages.ERROR,
                )


@admin.register(AdvisorGroupAdvisor)
class AdvisorGroupAdvisorAdmin(admin.ModelAdmin):
    list_display = ["advisor_group", "instructor", "role_in_group", "assigned_at", "ended_at"]
    list_filter = ["role_in_group", "ended_at"]
    search_fields = [
        "advisor_group__group_name",
        "instructor__user__username",
        "instructor__user__first_name",
        "instructor__user__last_name",
    ]
    readonly_fields = ["assigned_at"]


@admin.register(AdvisorGroupMembership)
class AdvisorGroupMembershipAdmin(admin.ModelAdmin):
    list_display = ["advisor_group", "student", "is_primary", "joined_at", "ended_at"]
    list_filter = ["is_primary", "ended_at"]
    search_fields = [
        "advisor_group__group_name",
        "student__student_code",
        "student__first_name",
        "student__last_name",
    ]
    readonly_fields = ["joined_at"]
