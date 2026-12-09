"""Tests for Advisor Management Phase 1 rules (D2, D3, authorization)."""
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import InstructorProfile, StudentProfile, User
from apps.academics.models import AcademicTerm, ClassGroup, Program
from apps.advisor_management.models import (
    AdvisorGroup,
    AdvisorGroupAdvisor,
    AdvisorGroupMembership,
)
from apps.advisor_management import services


class AdvisorManagementRuleTests(TestCase):
    def setUp(self):
        self.program = Program.objects.create(
            program_code="PN1", program_name="Prog 1", degree_level=Program.DEGREE_BACHELOR
        )
        self.class_group = ClassGroup.objects.create(
            program=self.program,
            academic_year_level=1,
            group_code="G1",
            group_name="Group 1",
        )
        self.term = AcademicTerm.objects.create(
            academic_year=2568,
            semester="1",
            start_date="2025-05-01",
            end_date="2025-09-30",
            is_active=True,
        )

        self.admin_user = User.objects.create_user(
            username="admin1", password="pass12345", role="admin", email="admin1@test.com"
        )
        self.instructor_user1 = User.objects.create_user(
            username="ins1", password="pass12345", role="instructor", email="ins1@test.com"
        )
        self.instructor_user2 = User.objects.create_user(
            username="ins2", password="pass12345", role="instructor", email="ins2@test.com"
        )
        self.instructor1 = self.instructor_user1.instructor_profile
        self.instructor2 = self.instructor_user2.instructor_profile

        self.student_user1 = User.objects.create_user(
            username="stu1", password="pass12345", role="student", email="stu1@test.com"
        )
        self.student_user2 = User.objects.create_user(
            username="stu2", password="pass12345", role="student", email="stu2@test.com"
        )
        self.student1 = self.student_user1.student_profile
        self.student2 = self.student_user2.student_profile

    def _make_group(self, status=AdvisorGroup.STATUS_ACTIVE):
        return AdvisorGroup.objects.create(
            program=self.program,
            class_group=self.class_group,
            academic_year_level=1,
            academic_term=self.term,
            group_name="Test Group",
            status=status,
            created_by=self.admin_user,
        )

    # D3
    def test_d3_auto_assign_owner_on_create_via_view_flow_simulated(self):
        """Simulate perform_create logic: creating group then adding owner when instructor creates."""
        group = self._make_group()
        link = services.add_group_owner(group, self.instructor1, assigned_by=self.admin_user)
        self.assertEqual(link.role_in_group, AdvisorGroupAdvisor.ROLE_OWNER)
        self.assertIsNone(link.ended_at)

    def test_d3_cannot_end_last_owner_of_active_group(self):
        group = self._make_group(status=AdvisorGroup.STATUS_ACTIVE)
        link = services.add_group_owner(group, self.instructor1, assigned_by=self.admin_user)
        with self.assertRaises(ValidationError):
            services.end_advisor_link(link)

    def test_d3_can_end_owner_if_another_owner_exists(self):
        group = self._make_group(status=AdvisorGroup.STATUS_ACTIVE)
        link1 = services.add_group_owner(group, self.instructor1, assigned_by=self.admin_user)
        services.add_advisor_to_group(
            group, self.instructor2, AdvisorGroupAdvisor.ROLE_OWNER, assigned_by=self.admin_user
        )
        services.end_advisor_link(link1)
        link1.refresh_from_db()
        self.assertIsNotNone(link1.ended_at)

    # D2
    def test_d2_cannot_add_member_to_non_active_group(self):
        group = self._make_group(status=AdvisorGroup.STATUS_INACTIVE)
        with self.assertRaises(ValidationError):
            services.add_member_to_group(group, self.student1, is_primary=True)

    def test_d2_cannot_set_primary_if_student_already_has_active_primary_elsewhere(self):
        g1 = self._make_group(status=AdvisorGroup.STATUS_ACTIVE)
        g1.group_name = "G1"
        g1.save()
        g2 = AdvisorGroup.objects.create(
            program=self.program,
            class_group=self.class_group,
            academic_year_level=1,
            academic_term=self.term,
            group_name="G2",
            status=AdvisorGroup.STATUS_ACTIVE,
            created_by=self.admin_user,
        )
        services.add_member_to_group(g1, self.student1, is_primary=True)
        with self.assertRaises(ValidationError):
            services.add_member_to_group(g2, self.student1, is_primary=True)

    def test_d2_move_membership_ends_old_and_creates_new_in_target(self):
        g1 = self._make_group(status=AdvisorGroup.STATUS_ACTIVE)
        g2 = AdvisorGroup.objects.create(
            program=self.program,
            class_group=self.class_group,
            academic_year_level=1,
            academic_term=self.term,
            group_name="G2",
            status=AdvisorGroup.STATUS_ACTIVE,
            created_by=self.admin_user,
        )
        mem1 = services.add_member_to_group(g1, self.student1, is_primary=False)
        new_mem = services.move_membership_to_group(mem1, g2, make_primary=False)
        mem1.refresh_from_db()
        self.assertIsNotNone(mem1.ended_at)
        self.assertEqual(new_mem.advisor_group_id, g2.id)
        self.assertIsNone(new_mem.ended_at)

    def test_d2_cannot_move_into_non_active_group(self):
        g1 = self._make_group(status=AdvisorGroup.STATUS_ACTIVE)
        g2 = AdvisorGroup.objects.create(
            program=self.program,
            class_group=self.class_group,
            academic_year_level=1,
            academic_term=self.term,
            group_name="G2",
            status=AdvisorGroup.STATUS_ARCHIVED,
            created_by=self.admin_user,
        )
        mem1 = services.add_member_to_group(g1, self.student1, is_primary=False)
        with self.assertRaises(ValidationError):
            services.move_membership_to_group(mem1, g2)

    # Authorization (API)
    def test_authz_student_cannot_access_advisor_groups_list(self):
        client = APIClient()
        client.force_authenticate(user=self.student_user1)
        res = client.get("/api/v1/advisor-management/groups/")
        self.assertIn(res.status_code, (401, 403))

    def test_authz_instructor_can_list_only_their_groups(self):
        client = APIClient()
        client.force_authenticate(user=self.instructor_user1)
        g1 = self._make_group()
        services.add_group_owner(g1, self.instructor1, assigned_by=self.admin_user)
        g2 = AdvisorGroup.objects.create(
            program=self.program,
            class_group=self.class_group,
            academic_year_level=1,
            academic_term=self.term,
            group_name="Other Group",
            status=AdvisorGroup.STATUS_ACTIVE,
            created_by=self.admin_user,
        )
        services.add_group_owner(g2, self.instructor2, assigned_by=self.admin_user)
        res = client.get("/api/v1/advisor-management/groups/")
        self.assertEqual(res.status_code, 200)
        payload = res.data
        rows = payload.get("data", payload) if isinstance(payload, dict) else payload
        ids = [str(x["id"]) for x in rows]
        self.assertIn(str(g1.id), ids)
        self.assertNotIn(str(g2.id), ids)
