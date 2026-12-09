"""Serializers for Advisor Management (Phase 1 scaffold)."""
from rest_framework import serializers

from apps.advisor_management.models import (
    AdvisorGroup,
    AdvisorGroupAdvisor,
    AdvisorGroupMembership,
)


class AdvisorGroupAdvisorSerializer(serializers.ModelSerializer):
    instructor_name = serializers.CharField(source="instructor.user.full_name", read_only=True)
    instructor_employee_code = serializers.CharField(source="instructor.employee_code", read_only=True)

    class Meta:
        model = AdvisorGroupAdvisor
        fields = [
            "id",
            "advisor_group",
            "instructor",
            "instructor_name",
            "instructor_employee_code",
            "role_in_group",
            "assigned_by",
            "assigned_at",
            "ended_at",
        ]
        read_only_fields = ["id", "assigned_by", "assigned_at"]


class AdvisorGroupMembershipSerializer(serializers.ModelSerializer):
    student_code = serializers.CharField(source="student.student_code", read_only=True)
    student_name = serializers.CharField(source="student.user.full_name", read_only=True)

    class Meta:
        model = AdvisorGroupMembership
        fields = [
            "id",
            "advisor_group",
            "student",
            "student_code",
            "student_name",
            "is_primary",
            "joined_at",
            "ended_at",
            "note",
        ]
        read_only_fields = ["id", "joined_at"]


class AdvisorGroupListSerializer(serializers.ModelSerializer):
    class Meta:
        model = AdvisorGroup
        fields = [
            "id",
            "program",
            "class_group",
            "academic_year_level",
            "academic_term",
            "group_name",
            "status",
            "note",
            "created_at",
            "updated_at",
        ]


class AdvisorGroupDetailSerializer(AdvisorGroupListSerializer):
    advisor_links = AdvisorGroupAdvisorSerializer(many=True, read_only=True)
    memberships = AdvisorGroupMembershipSerializer(many=True, read_only=True)

    class Meta(AdvisorGroupListSerializer.Meta):
        fields = AdvisorGroupListSerializer.Meta.fields + ["advisor_links", "memberships", "created_by"]
        read_only_fields = ["created_by"]
