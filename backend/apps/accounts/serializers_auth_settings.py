"""AuthSetting serializers (public methods + admin)."""
from __future__ import annotations

from rest_framework import serializers

from apps.accounts.models import AuthSetting


class AuthMethodsPublicSerializer(serializers.Serializer):
    enable_local_login = serializers.BooleanField()
    enable_keycloak_login = serializers.BooleanField()
    keycloak_button_label = serializers.CharField()
    disabled_login_message = serializers.CharField()


class AuthSettingAdminSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuthSetting
        fields = [
            "enable_local_login",
            "enable_keycloak_login",
            "keycloak_button_label",
            "keycloak_auto_link_enabled",
            "keycloak_auto_link_by",
            "keycloak_default_auto_provision",
            "allow_superuser_local_login",
            "disabled_login_message",
            "updated_at",
            "updated_by",
        ]
        read_only_fields = ["updated_at", "updated_by"]

    def validate(self, attrs):
        inst = AuthSetting.get_solo()
        enable_local = attrs.get("enable_local_login", inst.enable_local_login)
        enable_kc = attrs.get("enable_keycloak_login", inst.enable_keycloak_login)
        if not (enable_local or enable_kc):
            raise serializers.ValidationError(
                "ต้องเปิดอย่างน้อยหนึ่งช่องทาง: Local Login หรือ Keycloak Login"
            )
        return attrs
