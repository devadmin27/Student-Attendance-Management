"""Django admin for accounts app."""
from django.contrib import admin

from .models import AuthSetting


@admin.register(AuthSetting)
class AuthSettingAdmin(admin.ModelAdmin):
    """Singleton-style: ตั้งค่าการเข้าสู่ระบบ (ห้ามเพิ่ม/ลบ แถวเดียว)."""

    list_display = (
        "id",
        "enable_local_login",
        "enable_keycloak_login",
        "keycloak_auto_link_enabled",
        "allow_superuser_local_login",
        "updated_at",
    )
    readonly_fields = ("updated_at", "updated_by")

    fieldsets = (
        (
            "ช่องทางเข้าสู่ระบบ",
            {
                "fields": (
                    "enable_local_login",
                    "enable_keycloak_login",
                    "keycloak_button_label",
                    "allow_superuser_local_login",
                ),
            },
        ),
        (
            "Keycloak / การเชื่อมบัญชี",
            {
                "fields": (
                    "keycloak_auto_link_enabled",
                    "keycloak_auto_link_by",
                    "keycloak_default_auto_provision",
                ),
            },
        ),
        ("ข้อความ", {"fields": ("disabled_login_message",)}),
        ("ข้อมูลระบบ", {"fields": ("updated_at", "updated_by")}),
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)
