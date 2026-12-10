"""Serializers for Advisor Management (Phase 1 scaffold)."""
from rest_framework import serializers

from apps.advisor_management.models import (
    AdvisorGroup,
    AdvisorGroupAdvisor,
    AdvisorGroupMembership,
)
from apps.advisor_management import services


class AdvisorGroupAdvisorSerializer(serializers.ModelSerializer):
    instructor_name = serializers.SerializerMethodField()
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

    def get_instructor_name(self, obj):
        instructor = getattr(obj, "instructor", None)
        if not instructor:
            return ""
        parts = []
        fn = (getattr(instructor, "first_name", "") or "").strip()
        ln = (getattr(instructor, "last_name", "") or "").strip()
        if fn:
            parts.append(fn)
        if ln:
            parts.append(ln)
        if parts:
            return " ".join(parts).strip()
        user = getattr(instructor, "user", None)
        if user is not None:
            try:
                full = (user.get_full_name() or "").strip()
            except Exception:
                full = ""
            if full:
                return full
            return (getattr(user, "username", "") or "").strip()
        return ""


class AdvisorGroupMembershipSerializer(serializers.ModelSerializer):
    student_code = serializers.CharField(source="student.student_code", read_only=True)
    student_name = serializers.SerializerMethodField()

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

    def get_student_name(self, obj):
        student = getattr(obj, "student", None)
        if not student:
            return ""
        # Prefer StudentProfile's own name fields
        parts = []
        fn = (getattr(student, "first_name", "") or "").strip()
        ln = (getattr(student, "last_name", "") or "").strip()
        if fn:
            parts.append(fn)
        if ln:
            parts.append(ln)
        if parts:
            return " ".join(parts).strip()
        # Fallback to user.get_full_name()
        user = getattr(student, "user", None)
        if user is not None:
            try:
                full = (user.get_full_name() or "").strip()
            except Exception:
                full = ""
            if full:
                return full
            return (getattr(user, "username", "") or "").strip()
        return ""


class AdvisorGroupListSerializer(serializers.ModelSerializer):
    program_name = serializers.CharField(source="program.program_name", read_only=True, allow_null=True)
    class_group_name = serializers.CharField(source="class_group.group_name", read_only=True, allow_null=True)
    academic_term_label = serializers.SerializerMethodField()

    class Meta:
        model = AdvisorGroup
        fields = [
            "id",
            "program",
            "program_name",
            "class_group",
            "class_group_name",
            "academic_year_level",
            "academic_term",
            "academic_term_label",
            "group_name",
            "status",
            "note",
            "created_at",
            "updated_at",
        ]

    def get_academic_term_label(self, obj):
        term = getattr(obj, "academic_term", None)
        if not term:
            return None
        year = getattr(term, "academic_year", None)
        semester = getattr(term, "semester", None)
        if year is not None and semester not in (None, ""):
            return f"{year}/{semester}"
        return str(term)


class AdvisorGroupDetailSerializer(AdvisorGroupListSerializer):
    advisor_links = AdvisorGroupAdvisorSerializer(many=True, read_only=True)
    memberships = AdvisorGroupMembershipSerializer(many=True, read_only=True)
    my_role_in_group = serializers.SerializerMethodField()
    can_manage_status = serializers.SerializerMethodField()
    can_manage_advisors = serializers.SerializerMethodField()
    can_manage_members = serializers.SerializerMethodField()

    class Meta(AdvisorGroupListSerializer.Meta):
        fields = AdvisorGroupListSerializer.Meta.fields + [
            "advisor_links",
            "memberships",
            "created_by",
            "my_role_in_group",
            "can_manage_status",
            "can_manage_advisors",
            "can_manage_members",
        ]
        read_only_fields = ["created_by"]

    def _user(self):
        request = self.context.get("request")
        return request.user if request else None

    def get_my_role_in_group(self, obj):
        user = self._user()
        if not user or not user.is_authenticated:
            return None
        if getattr(user, "role", None) == "admin":
            return "admin"
        if getattr(user, "role", None) != "instructor":
            return None
        profile = services.get_instructor_profile_for_user(user)
        if not profile:
            return None
        link = (
            obj.advisor_links.filter(instructor=profile, ended_at__isnull=True)
            .only("role_in_group")
            .first()
        )
        return link.role_in_group if link else None

    def get_can_manage_status(self, obj):
        user = self._user()
        if not user or not user.is_authenticated:
            return False
        if getattr(user, "role", None) == "admin":
            return True
        return services.user_is_group_owner(user, obj)

    def get_can_manage_advisors(self, obj):
        user = self._user()
        if not user or not user.is_authenticated:
            return False
        if getattr(user, "role", None) == "admin":
            return True
        return services.user_is_group_owner(user, obj)

    def get_can_manage_members(self, obj):
        user = self._user()
        if not user or not user.is_authenticated:
            return False
        if getattr(user, "role", None) == "admin":
            return True
        return services.user_is_group_owner(user, obj)
