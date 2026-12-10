"""Advisor Management views (Phase 1+2)."""
from django.core.exceptions import ValidationError
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import InstructorProfile, StudentProfile
from apps.advisor_management.models import (
    AdvisorGroup,
    AdvisorGroupAdvisor,
    AdvisorGroupMembership,
)
from apps.advisor_management.permissions import (
    IsAdmin,
    IsAdminOrInstructorAdvisor,
)
from apps.advisor_management.serializers import (
    AdvisorGroupAdvisorSerializer,
    AdvisorGroupDetailSerializer,
    AdvisorGroupListSerializer,
    AdvisorGroupMembershipSerializer,
)
from apps.advisor_management import services
from apps.advisor_management import services_dashboard
from apps.advisor_management import services_executive
from apps.reports import risk as risk_service
from apps.reports import services as report_services


class AdvisorGroupViewSet(viewsets.ModelViewSet):
    queryset = (
        AdvisorGroup.objects.all()
        .select_related("program", "class_group", "academic_term", "created_by")
        .prefetch_related("advisor_links__instructor__user", "memberships__student__user")
    )

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated(), IsAdminOrInstructorAdvisor()]
        if self.action == "create":
            return [IsAuthenticated(), IsAdminOrInstructorAdvisor()]
        if self.action == "set_status":
            return [IsAuthenticated(), IsAdminOrInstructorAdvisor()]
        if self.action == "destroy":
            return [IsAuthenticated(), IsAdmin()]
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

    def destroy(self, request, *args, **kwargs):
        if request.user.role != "admin":
            return Response({"detail": "เฉพาะผู้ดูแลระบบเท่านั้น"}, status=status.HTTP_403_FORBIDDEN)
        group = self.get_object()
        if group.status == AdvisorGroup.STATUS_ACTIVE:
            return Response(
                {"detail": "ไม่สามารถลบกลุ่มที่ยังสถานะ active ได้ กรุณาปิดใช้งานหรือจัดเก็บก่อน"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            group.delete()
        except Exception as e:
            # Common: protected FK (program/class_group/term) or existing related rows that block delete
            return Response(
                {"detail": "ไม่สามารถลบกลุ่มได้ เนื่องจากมีข้อมูลที่เกี่ยวข้อง (เช่น อาจารย์/สมาชิก/ประวัติ) หรือข้อจำกัดของข้อมูล กรุณาลบ/ยกเลิกความเชื่อมโยงที่เกี่ยวข้องก่อน หรือตั้งสถานะเป็น archived แทน"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="set-status")
    def set_status(self, request, pk=None):
        group = self.get_object()
        if request.user.role != "admin" and not services.user_is_group_owner(request.user, group):
            return Response(
                {"detail": "เฉพาะผู้ดูแลระบบหรือที่ปรึกษาหลักของกลุ่ม"},
                status=status.HTTP_403_FORBIDDEN,
            )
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
            if request.user.role != "admin" and not services.user_is_group_advisor(request.user, group):
                return Response({"detail": "ไม่มีสิทธิ์"}, status=status.HTTP_403_FORBIDDEN)
            links = group.advisor_links.select_related("instructor__user").filter(ended_at__isnull=True)
            return Response(AdvisorGroupAdvisorSerializer(links, many=True).data)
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
        if request.user.role != "admin" and not services.user_is_group_owner(request.user, group):
            return Response({"detail": "เฉพาะผู้ดูแลระบบหรือที่ปรึกษาหลักของกลุ่ม"}, status=status.HTTP_403_FORBIDDEN)
        is_primary = bool(request.data.get("is_primary", False))
        note = request.data.get("note") or ""
        student_ids = request.data.get("student_ids")
        if student_ids is None:
            single = request.data.get("student")
            student_ids = [single] if single else []
        if not isinstance(student_ids, (list, tuple)):
            return Response({"detail": "student_ids ต้องเป็นรายการ"}, status=status.HTTP_400_BAD_REQUEST)
        created = []
        errors = []
        for sid in student_ids:
            if not sid:
                continue
            try:
                student = StudentProfile.objects.select_related("user").get(pk=sid)
            except StudentProfile.DoesNotExist:
                errors.append({"student_id": str(sid), "detail": "ไม่พบนักศึกษา"})
                continue
            try:
                mem = services.add_member_to_group(
                    group, student, is_primary=is_primary, note=note, added_by=request.user
                )
                created.append(mem)
            except ValidationError as e:
                errors.append({"student_id": str(sid), "detail": str(e)})
        if not created and errors:
            return Response({"detail": "ไม่สามารถเพิ่มนักศึกษาได้", "errors": errors}, status=status.HTTP_400_BAD_REQUEST)
        if created:
            data = AdvisorGroupMembershipSerializer(created, many=True).data
            if errors:
                return Response({"data": data, "errors": errors}, status=status.HTTP_201_CREATED)
            return Response(data, status=status.HTTP_201_CREATED)
        return Response({"detail": "กรุณาเลือกนักศึกษา"}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path=r"members/(?P<membership_id>[^/.]+)/end")
    def end_member(self, request, pk=None, membership_id=None):
        group = self.get_object()
        if request.user.role != "admin" and not services.user_is_group_owner(request.user, group):
            return Response({"detail": "เฉพาะผู้ดูแลระบบหรือที่ปรึกษาหลักของกลุ่ม"}, status=status.HTTP_403_FORBIDDEN)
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
        if request.user.role != "admin" and not services.user_is_group_owner(request.user, group):
            return Response({"detail": "เฉพาะผู้ดูแลระบบหรือที่ปรึกษาหลักของกลุ่ม"}, status=status.HTTP_403_FORBIDDEN)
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


class MeAdvisorView(APIView):
    """Endpoints under /me/* for advisor (instructor/admin context as needed)."""

    permission_classes = [IsAuthenticated, IsAdminOrInstructorAdvisor]

    def get(self, request):
        # not used
        return Response(status=status.HTTP_405_METHOD_NOT_ALLOWED)


class MeGroupsView(APIView):
    permission_classes = [IsAuthenticated, IsAdminOrInstructorAdvisor]

    def get(self, request):
        user = request.user
        if getattr(user, "role", None) == "admin":
            groups = (
                AdvisorGroup.objects.all()
                .select_related("program", "class_group", "academic_term")
                .order_by("-created_at")
            )
            return Response(AdvisorGroupListSerializer(groups, many=True).data)
        if getattr(user, "role", None) != "instructor":
            return Response({"detail": "สำหรับอาจารย์หรือผู้ดูแลระบบ"}, status=status.HTTP_403_FORBIDDEN)
        profile = services.get_instructor_profile_for_user(user)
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


class MeStudentsView(APIView):
    permission_classes = [IsAuthenticated, IsAdminOrInstructorAdvisor]

    def get(self, request):
        user = request.user
        if getattr(user, "role", None) == "admin":
            memberships = (
                AdvisorGroupMembership.objects.filter(ended_at__isnull=True)
                .select_related("student__user", "advisor_group")
                .distinct()
                .order_by("student__student_code")
            )
        elif getattr(user, "role", None) == "instructor":
            profile = services.get_instructor_profile_for_user(user)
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
        else:
            return Response({"detail": "สำหรับอาจารย์หรือผู้ดูแลระบบ"}, status=status.HTTP_403_FORBIDDEN)
        data = [
            {
                "membership_id": str(m.id),
                "student_id": str(m.student_id),
                "student_code": m.student.student_code,
                "student_name": (
                    " ".join(
                        p
                        for p in [
                            (getattr(m.student, "first_name", "") or "").strip(),
                            (getattr(m.student, "last_name", "") or "").strip(),
                        ]
                        if p
                    )
                    or (
                        m.student.user.get_full_name().strip()
                        if hasattr(m.student.user, "get_full_name") and m.student.user.get_full_name().strip()
                        else (getattr(m.student.user, "username", "") or "").strip()
                    )
                ),
                "advisor_group_id": str(m.advisor_group_id),
                "advisor_group_name": m.advisor_group.group_name,
                "is_primary": m.is_primary,
            }
            for m in memberships
        ]
        return Response(data)


class MeDashboardSummaryView(APIView):
    permission_classes = [IsAuthenticated, IsAdminOrInstructorAdvisor]

    def get(self, request):
        from datetime import datetime

        from apps.academics.models import AcademicTerm

        academic_term_id = (request.query_params.get("academic_term") or "").strip()
        date_from = (request.query_params.get("date_from") or "").strip()
        date_to = (request.query_params.get("date_to") or "").strip()

        term_obj = None
        if date_from and date_to:
            try:
                datetime.strptime(date_from, "%Y-%m-%d")
                datetime.strptime(date_to, "%Y-%m-%d")
            except ValueError:
                return Response(
                    {"detail": "รูปแบบวันที่ต้องเป็น YYYY-MM-DD"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if date_from > date_to:
                return Response(
                    {"detail": "date_from ต้องไม่มากกว่า date_to"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        elif academic_term_id:
            try:
                term_obj = AcademicTerm.objects.get(pk=academic_term_id)
            except AcademicTerm.DoesNotExist:
                return Response(
                    {"detail": "ไม่พบภาคการศึกษาที่ระบุ"},
                    status=status.HTTP_404_NOT_FOUND,
                )
        # else: fallback to active term inside service

        data = services_dashboard.build_me_dashboard_summary(
            request.user,
            academic_term=term_obj,
            date_from=date_from or None,
            date_to=date_to or None,
        )
        return Response(data, status=status.HTTP_200_OK)


class ExecutiveSummaryView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request):
        data = services_executive.build_executive_summary()
        return Response(data, status=status.HTTP_200_OK)


class MeStudentProfileView(APIView):
    permission_classes = [IsAuthenticated, IsAdminOrInstructorAdvisor]

    def get(self, request, student_profile_id):
        try:
            student = StudentProfile.objects.select_related("user", "program", "class_group").get(pk=student_profile_id)
        except StudentProfile.DoesNotExist:
            return Response({"detail": "ไม่พบนักศึกษา"}, status=status.HTTP_404_NOT_FOUND)
        try:
            services_dashboard.assert_can_view_advisee(request.user, student)
        except PermissionDenied as e:
            return Response({"detail": str(e)}, status=status.HTTP_403_FORBIDDEN)

        filters = {}
        try:
            detail = report_services.student_detail(
                request.user if request.user.role == "admin" else request.user, str(student.pk), filters
            )
        except Exception:
            detail = None

        try:
            risk_detail = risk_service.student_risk_detail(
                request.user if request.user.role == "admin" else request.user, str(student.pk), filters
            )
        except Exception:
            risk_detail = None

        memberships = list(
            AdvisorGroupMembership.objects.filter(student=student, ended_at__isnull=True)
            .select_related("advisor_group")
        )
        advisor_context = {
            "memberships": [
                {
                    "advisor_group_id": str(m.advisor_group_id),
                    "group_name": m.advisor_group.group_name,
                    "is_primary": m.is_primary,
                    "joined_at": m.joined_at.isoformat() if m.joined_at else None,
                }
                for m in memberships
            ]
        }

        payload = {
            "student": {
                "id": str(student.pk),
                "student_code": student.student_code,
                "first_name": student.first_name,
                "last_name": student.last_name,
                "full_name": f"{student.first_name} {student.last_name}".strip(),
                "email": getattr(student.user, "email", None),
                "program_name": student.program.program_name if student.program_id else None,
                "class_group_name": student.class_group.group_name if student.class_group_id else None,
                "academic_year_level": student.academic_year_level,
                "status": student.status,
            },
            "advisor_context": advisor_context,
            "attendance_summary": {
                "source": "reports.services.student_detail (wrapped)",
                "totals": detail.get("totals") if detail else None,
                "courses": detail.get("courses") if detail else [],
                "monthly": detail.get("monthly") if detail else [],
            },
            "risk": {
                "source": "reports.risk.student_risk_detail (wrapped)",
                "detail": risk_detail,
            },
            "leaves": {
                "source": "reports.services.student_detail.leaves",
                "recent": detail.get("leaves") if detail else [],
                "leave_totals": detail.get("leave_totals") if detail else None,
            },
            "recent_attendance_records": detail.get("recent_records") if detail else [],
        }
        return Response(payload, status=status.HTTP_200_OK)
