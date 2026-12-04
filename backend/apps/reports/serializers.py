from rest_framework import serializers

from .models import AttendanceRiskRule, StudentIntervention


class RiskRuleSerializer(serializers.ModelSerializer):
    program_name = serializers.CharField(
        source="program.program_name", read_only=True, default=None
    )
    class_group_name = serializers.CharField(
        source="class_group.group_name", read_only=True, default=None
    )

    class Meta:
        model = AttendanceRiskRule
        fields = [
            "id",
            "name",
            "program",
            "program_name",
            "class_group",
            "class_group_name",
            "academic_term",
            "normal_threshold",
            "monitoring_threshold",
            "at_risk_threshold",
            "consecutive_absence_threshold",
            "frequent_absence_days",
            "frequent_absence_threshold",
            "course_absence_threshold",
            "late_threshold",
            "decline_threshold_points",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        instance = self.instance
        values = {}
        for field in (
            "normal_threshold",
            "monitoring_threshold",
            "at_risk_threshold",
        ):
            if field in attrs:
                values[field] = attrs[field]
            elif instance is not None:
                values[field] = getattr(instance, field)
            else:
                values[field] = AttendanceRiskRule._meta.get_field(field).default

        if not (
            values["normal_threshold"]
            > values["monitoring_threshold"]
            > values["at_risk_threshold"]
        ):
            raise serializers.ValidationError(
                {
                    "normal_threshold": (
                        "เกณฑ์ต้องเรียงจากมากไปน้อย: "
                        "ปกติ > เฝ้าระวัง > เสี่ยง"
                    )
                }
            )
        return attrs


class InterventionCreateSerializer(serializers.Serializer):
    student_id = serializers.UUIDField()
    assigned_advisor_id = serializers.UUIDField(required=False, allow_null=True)
    status = serializers.ChoiceField(
        choices=StudentIntervention.STATUS_CHOICES, required=False
    )
    follow_up_date = serializers.DateField(required=False, allow_null=True)
    counseling_notes = serializers.CharField(
        required=False, allow_blank=True, max_length=5000
    )
    intervention_actions = serializers.ListField(
        child=serializers.DictField(), required=False
    )
    follow_up_result = serializers.CharField(
        required=False, allow_blank=True, max_length=5000
    )
    note = serializers.CharField(required=False, allow_blank=True, max_length=1000)


class InterventionUpdateSerializer(serializers.Serializer):
    assigned_advisor_id = serializers.UUIDField(required=False, allow_null=True)
    status = serializers.ChoiceField(
        choices=StudentIntervention.STATUS_CHOICES, required=False
    )
    follow_up_date = serializers.DateField(required=False, allow_null=True)
    counseling_notes = serializers.CharField(
        required=False, allow_blank=True, max_length=5000
    )
    intervention_actions = serializers.ListField(
        child=serializers.DictField(), required=False
    )
    follow_up_result = serializers.CharField(
        required=False, allow_blank=True, max_length=5000
    )
    note = serializers.CharField(required=False, allow_blank=True, max_length=1000)
