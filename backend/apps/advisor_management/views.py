"""Advisor Management views (Phase 1)."""
from django.core.exceptions import ValidationError
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import InstructorProfile, StudentProfile
from apps.advisor_management.models import (
    AdvisorGroup,
    AdvisorGroupAdvisor,
    AdvisorGroupMembership,
)
from apps.advisor_management.permissions import (
    IsAdmin,
    IsAdminOrGroupAdvisor,
    IsAdminOrGroupOwner,
    IsAdminOrInstructorAdvisor,
)
from apps.advisor_management.serializers import (
    AdvisorGroupAdvisorSerializer,
    AdvisorGroupDetailSerializer,
    AdvisorGroupListSerializer,
    AdvisorGroupMembershipSerializer,
)
from apps.advisor_management import services


class AdvisorGroupViewSet(viewsets.ModelViewSet):
    queryset = (
        AdvisorGroup.objects.all()
        .select_related("program", "class_group", "academic_term", "created_by")
        .prefetch_related("advisor_links__instructor__user", "memberships__student__user")
    )

    def get_permissions(self):
        if self.action in ("list", "retrieve", "me_groups", "me_students"):
            return [IsAuthenticated(), IsAdminOrInstructorAdvisor()]
        if self.action == "create":
            # Admin creates groups; instructors may be allowed later but spec says admin manages groups — allow admin only for create now
            return [IsAuthenticated(), IsAdmin()]
        if self.action == "set_status":
            return [IsAuthenticated(), IsAdmin()]
        # advisors/members sub-actions use object permission checks inside
        return [IsAuthenticated(), IsAdminOrInstructorAdvisor()]

    def get_serializer_class(self):
        if self.action == "retrieve":
            return AdvisorGroupDetailSerializer
        return AdvisorGroupListSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if getattr(user, "role", None) == "instructor" and user.is_authenticated:
            profile = services.get_instructor_profile_for_user(user)
            if profile:
                qs = qs.filter(
                    advisor_links__instructor=profile,
                    advisor_links__ended_at__isnull=True,
                ).distinct()
            else:
                qs = qs.none()
        status_f = self.request.query_params.get("status")
        if status_f:
            qs = qs.filter(status=status_f)
        program = self.request.query_params.get("program")
        if program:
            qs = qs.filter(program_id=program)
        class_group = self.request.query_params.get("class_group")
        if class_group:
            qs = qs.filter(class_group_id=class_group)
        return qs

    def perform_create(self, serializer):
        group = serializer.save(created_by=self.request.user)
        profile = services.get_instructor_profile_for_user(self.request.user)
        if profile:
            try:
                services.add_group_owner(group, profile, assigned_by=self.request.user)
            except ValidationError:
                pass

    @action(detail=True, methods=["post"], url_path="set-status")
    def set_status(self, request, pk=None):
        group = self.get_object()
        new_status = request.data.get("status")
        if new_status not in dict(AdvisorGroup.STATUS_CHOICES):
            return Response({"detail": "status ไม่ถูกต้อง"}, status=status.HTTP_400_BAD_REQUEST)
        group.status = new_status
        group.save(update_fields=["status", "updated_at"])
        return Response(AdvisorGroupDetailSerializer(group).data)

    # --- Advisors sub-actions ---
    @action(detail=True, methods=["get", "post"], url_path="advisors")
    def advisors(self, request, pk=None):
        group = self.get_object()
        if request.method == "GET":
            # any admin or group advisor can view
            if request.user.role != "admin" and not services.user_is_group_advisor(request.user, group):
                return Response({"detail": "ไม่มีสิทธิ์"}, status=status.HTTP_403_FORBIDDEN)
            links = group.advisor_links.select_related("instructor__user").filter(ended_at__isnull=True)
            return Response(AdvisorGroupAdvisorSerializer(links, many=True).data)
        # POST
        if request.user.role != "admin" and not services.user_is_group_owner(request.user, group):
            return Response({"detail": "เฉพาะผู้ดูแลระบบหรือที่ปรึกษาหลักของกลุ่ม"}, status=status.HTTP_403_FORBIDDEN)
        instructor_id = request.data.get("instructor")
        role_in_group = request.data.get("role_in_group") or AdvisorGroupAdvisor.ROLE_CO_ADVISOR
        try:
            instructor = InstructorProfile.objects.select_related("user").get(pk=instructor_id)
        except InstructorProfile.DoesNotExist:
            return Response({"detail": "ไม่พบอาจารย์"}, status=status.HTTP_404_NOT_FOUND)
        try:
            link = services.add_advisor_to_group(group, instructor, role_in_group, assigned_by=request.user)
        except ValidationError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(AdvisorGroupAdvisorSerializer(link).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path=r"advisors/(?P<link_id>[^/.]+)/end")
    def end_advisor(self, request, pk=None, link_id=None):
        group = self.get_object()
        if request.user.role != "admin" and not services.user_is_group_owner(request.user, group):
            return Response({"detail": "เฉพาะผู้ดูแลระบบหรือที่ปรึกษาหลักของกลุ่ม"}, status=status.HTTP_403_FORBIDDEN)
        try:
            link = group.advisor_links.get(pk=link_id)
        except AdvisorGroupAdvisor.DoesNotExist:
            return Response({"detail": "ไม่พบรายการ"}, status=status.HTTP_404_NOT_FOUND)
        try:
            link = services.end_advisor_link(link, actor=request.user)
        except ValidationError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(AdvisorGroupAdvisorSerializer(link).data)

    @action(detail=True, methods=["post"], url_path=r"advisors/(?P<link_id>[^/.]+)/set-role")
    def set_advisor_role(self, request, pk=None, link_id=None):
        group = self.get_object()
        if request.user.role != "admin" and not services.user_is_group_owner(request.user, group):
            return Response({"detail": "เฉพาะผู้ดูแลระบบหรือที่ปรึกษาหลักของกลุ่ม"}, status=status.HTTP_403_FORBIDDEN)
        try:
            link = group.advisor_links.get(pk=link_id)
        except AdvisorGroupAdvisor.DoesNotExist:
            return Response({"detail": "ไม่พบรายการ"}, status=status.HTTP_404_NOT_FOUND)
        role_in_group = request.data.get("role_in_group")
        try:
            link = services.set_advisor_role(link, role_in_group, actor=request.user)
        except ValidationError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(AdvisorGroupAdvisorSerializer(link).data)

    # --- Members sub-actions ---
    @action(detail=True, methods=["get", "post"], url_path="members")
    def members(self, request, pk=None):
        group = self.get_object()
        if request.method == "GET":
            if request.user.role != "admin" and not services.user_is_group_advisor(request.user, group):
                return Response({"detail": "ไม่มีสิทธิ์"}, status=status.HTTP_403_FORBIDDEN)
            include_ended = request.query_params.get("include_ended") == "1"
            qs = group.memberships.select_related("student__user").all()
            if not include_ended:
                qs = qs.filter(ended_at__isnull=True)
            return Response(AdvisorGroupMembershipSerializer(qs, many=True).data)
        # POST
        if request.user.role != "admin" and not services.user_is_group_advisor(request.user, group):
            return Response({"detail": "เฉพาะผู้ดูแลระบบหรืออาจารย์ที่ปรึกษาของกลุ่ม"}, status=status.HTTP_403_FORBIDDEN)
        student_id = request.data.get("student")
        is_primary = bool(request.data.get("is_primary", False))
        note = request.data.get("note") or ""
        try:
            student = StudentProfile.objects.select_related("user").get(pk=student_id)
        except StudentProfile.DoesNotExist:
            return Response({"detail": "ไม่พบนักศึกษา"}, status=status.HTTP_404_NOT_FOUND)
        try:
            mem = services.add_member_to_group(group, student, is_primary=is_primary, note=note, added_by=request.user)
        except ValidationError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(AdvisorGroupMembershipSerializer(mem).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path=r"members/(?P<membership_id>[^/.]+)/end")
    def end_member(self, request, pk=None, membership_id=None):
        group = self.get_object()
        if request.user.role != "admin" and not services.user_is_group_advisor(request.user, group):
            return Response({"detail": "เฉพาะผู้ดูแลระบบหรืออาจารย์ที่ปรึกษาของกลุ่ม"}, status=status.HTTP_403_FORBIDDEN)
        try:
            mem = group.memberships.get(pk=membership_id)
        except AdvisorGroupMembership.DoesNotExist:
            return Response({"detail": "ไม่พบรายการ"}, status=status.HTTP_404_NOT_FOUND)
        try:
            mem = services.end_membership(mem)
        except ValidationError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(AdvisorGroupMembershipSerializer(mem).data)

    @action(detail=True, methods=["post"], url_path=r"members/(?P<membership_id>[^/.]+)/move")
    def move_member(self, request, pk=None, membership_id=None):
        group = self.get_object()
        if request.user.role != "admin" and not services.user_is_group_advisor(request.user, group):
            return Response({"detail": "เฉพาะผู้ดูแลระบบหรืออาจารย์ที่ปรึกษาของกลุ่ม"}, status=status.HTTP_403_FORBIDDEN)
        try:
            mem = group.memberships.get(pk=membership_id)
        except AdvisorGroupMembership.DoesNotExist:
            return Response({"detail": "ไม่พบรายการ"}, status=status.HTTP_404_NOT_FOUND)
        target_group_id = request.data.get("target_group")
        make_primary = bool(request.data.get("make_primary", False))
        try:
            target_group = AdvisorGroup.objects.get(pk=target_group_id)
        except AdvisorGroup.DoesNotExist:
            return Response({"detail": "ไม่พบกลุ่มปลายทาง"}, status=status.HTTP_404_NOT_FOUND)
        try:
            new_mem = services.move_membership_to_group(mem, target_group, make_primary=make_primary)
        except ValidationError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(AdvisorGroupMembershipSerializer(new_mem).data, status=status.HTTP_201_CREATED)

    # --- Me endpoints ---
    @action(detail=False, methods=["get"], url_path="me/groups")
    def me_groups(self, request):
        if request.user.role != "instructor":
            return Response({"detail": "สำหรับอาจารย์เท่านั้น"}, status=status.HTTP_403_FORBIDDEN)
        profile = services.get_instructor_profile_for_user(request.user)
        if not profile:
            return Response([], status=status.HTTP_200_OK)
        groups = (
            AdvisorGroup.objects.filter(
                advisor_links__instructor=profile, advisor_links__ended_at__isnull=True
            )
            .select_related("program", "class_group", "academic_term")
            .distinct()
            .order_by("-created_at")
        )
        return Response(AdvisorGroupListSerializer(groups, many=True).data)

    @action(detail=False, methods=["get"], url_path="me/students")
    def me_students(self, request):
        if request.user.role != "instructor":
            return Response({"detail": "สำหรับอาจารย์เท่านั้น"}, status=status.HTTP_403_FORBIDDEN)
        profile = services.get_instructor_profile_for_user(request.user)
        if not profile:
            return Response([], status=status.HTTP_200_OK)
        memberships = (
            AdvisorGroupMembership.objects.filter(
                advisor_group__advisor_links__instructor=profile,
                advisor_group__advisor_links__ended_at__isnull=True,
                ended_at__isnull=True,
            )
            .select_related("student__user", "advisor_group")
            .distinct()
            .order_by("student__student_code")
        )
        data = [
            {
                "membership_id": str(m.id),
                "student_id": str(m.student_id),
                "student_code": m.student.student_code,
                "student_name": (
                    m.student.user.get_full_name()
                    if hasattr(m.student.user, "get_full_name")
                    else str(m.student.user)
                ),
                "advisor_group_id": str(m.advisor_group_id),
                "advisor_group_name": m.advisor_group.group_name,
                "is_primary": m.is_primary,
            }
            for m in memberships
        ]
        return Response(data)
