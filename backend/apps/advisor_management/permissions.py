"""Permissions for Advisor Management (Phase 1).

- Admin: full access to admin operations.
- Instructor: access only to groups where they are an active advisor (owner/co-advisor),
  enforced via queryset filtering and object checks in views/services.
- Student: no access to advisor-management APIs in Phase 1 (except future student endpoints).
"""
from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.advisor_management import services


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == "admin")


class IsAdminOrInstructorAdvisor(BasePermission):
    """Allow admin for any; allow instructor only if they have an instructor profile
    (object-level scoping is applied in get_queryset / view actions)."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.user.role == "admin":
            return True
        if request.user.role == "instructor":
            return services.get_instructor_profile_for_user(request.user) is not None
        return False


class IsAdminOrGroupOwner(BasePermission):
    """Object-level: admin or active owner of the advisor group."""

    message = "ต้องเป็นผู้ดูแลระบบหรือที่ปรึกษาหลักของกลุ่ม"

    def has_object_permission(self, request, view, obj):
        if request.user.role == "admin":
            return True
        # obj is AdvisorGroup
        return services.user_is_group_owner(request.user, obj)


class IsAdminOrGroupAdvisor(BasePermission):
    """Object-level: admin or any active advisor (owner/co-advisor) of the group."""

    message = "ต้องเป็นผู้ดูแลระบบหรืออาจารย์ที่ปรึกษาของกลุ่ม"

    def has_object_permission(self, request, view, obj):
        if request.user.role == "admin":
            return True
        return services.user_is_group_advisor(request.user, obj)
