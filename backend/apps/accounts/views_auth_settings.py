"""Auth settings: public methods + admin CRUD."""
from __future__ import annotations

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import AuthSetting
from apps.accounts.serializers_auth_settings import (
    AuthMethodsPublicSerializer,
    AuthSettingAdminSerializer,
)
from apps.audit.models import log_audit
from common.permissions import IsAdmin


class AuthMethodsPublicView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        s = AuthSetting.get_solo()
        data = {
            "enable_local_login": s.enable_local_login,
            "enable_keycloak_login": s.enable_keycloak_login,
            "keycloak_button_label": s.keycloak_button_label,
            "disabled_login_message": s.disabled_login_message,
        }
        ser = AuthMethodsPublicSerializer(data)
        return Response(
            {"success": True, "message": "OK", "data": ser.data},
            status=status.HTTP_200_OK,
        )


class AuthSettingsAdminView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        s = AuthSetting.get_solo()
        ser = AuthSettingAdminSerializer(s)
        return Response(
            {"success": True, "message": "OK", "data": ser.data},
            status=status.HTTP_200_OK,
        )

    def patch(self, request):
        s = AuthSetting.get_solo()
        before = {
            "enable_local_login": s.enable_local_login,
            "enable_keycloak_login": s.enable_keycloak_login,
            "keycloak_button_label": s.keycloak_button_label,
            "keycloak_auto_link_enabled": s.keycloak_auto_link_enabled,
            "keycloak_auto_link_by": s.keycloak_auto_link_by,
            "keycloak_default_auto_provision": s.keycloak_default_auto_provision,
            "allow_superuser_local_login": s.allow_superuser_local_login,
            "disabled_login_message": s.disabled_login_message,
        }
        ser = AuthSettingAdminSerializer(s, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        s = ser.save(updated_by=request.user)
        after = {
            "enable_local_login": s.enable_local_login,
            "enable_keycloak_login": s.enable_keycloak_login,
            "keycloak_button_label": s.keycloak_button_label,
            "keycloak_auto_link_enabled": s.keycloak_auto_link_enabled,
            "keycloak_auto_link_by": s.keycloak_auto_link_by,
            "keycloak_default_auto_provision": s.keycloak_default_auto_provision,
            "allow_superuser_local_login": s.allow_superuser_local_login,
            "disabled_login_message": s.disabled_login_message,
        }
        changed = {k: {"from": before[k], "to": after[k]} for k in before if before[k] != after[k]}
        log_audit(
            actor=request.user,
            action="auth_settings_update",
            resource_type="auth_setting",
            resource_id="1",
            request=request,
            metadata={"changed": changed},
        )
        return Response(
            {
                "success": True,
                "message": "บันทึกการตั้งค่าสำเร็จ",
                "data": AuthSettingAdminSerializer(s).data,
            },
            status=status.HTTP_200_OK,
        )
