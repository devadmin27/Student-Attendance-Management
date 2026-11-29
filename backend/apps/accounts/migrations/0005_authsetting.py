# Generated manually for AuthSetting singleton
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0004_external_identity"),
    ]

    operations = [
        migrations.CreateModel(
            name="AuthSetting",
            fields=[
                ("id", models.SmallIntegerField(default=1, editable=False, primary_key=True, serialize=False)),
                ("enable_local_login", models.BooleanField(default=True, verbose_name="เปิด Local Login")),
                ("enable_keycloak_login", models.BooleanField(default=True, verbose_name="เปิด Keycloak Login")),
                (
                    "keycloak_button_label",
                    models.CharField(default="เข้าสู่ระบบด้วยบัญชีสถาบัน", max_length=200, verbose_name="ข้อความปุ่ม Keycloak"),
                ),
                (
                    "keycloak_auto_link_enabled",
                    models.BooleanField(default=True, verbose_name="เปิด Auto-Link Keycloak ตอน Login ครั้งแรก"),
                ),
                (
                    "keycloak_auto_link_by",
                    models.CharField(
                        choices=[("email", "Email"), ("username", "Username")],
                        default="email",
                        max_length=16,
                        verbose_name="เกณฑ์จับคู่ Auto-Link",
                    ),
                ),
                (
                    "keycloak_default_auto_provision",
                    models.BooleanField(default=True, verbose_name="ค่าเริ่มต้น Auto-Provision ไป Keycloak"),
                ),
                (
                    "allow_superuser_local_login",
                    models.BooleanField(
                        default=True,
                        verbose_name="อนุญาต Superuser ใช้ Local Login แม้ปิด Local สำหรับทั่วไป",
                    ),
                ),
                (
                    "disabled_login_message",
                    models.CharField(
                        default="ช่องทางการเข้าสู่ระบบนี้ถูกปิดใช้งานชั่วคราว",
                        max_length=255,
                        verbose_name="ข้อความเมื่อปิดช่องทาง Login",
                    ),
                ),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="แก้ไขล่าสุด")),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="แก้ไขโดย",
                    ),
                ),
            ],
            options={
                "db_table": "auth_settings",
            },
        ),
    ]
