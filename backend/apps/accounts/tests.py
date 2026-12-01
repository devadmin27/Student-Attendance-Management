"""Auth + RBAC + user management tests (spec §17.1)."""
import uuid
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponse
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.external_identity import ExternalIdentity
from apps.accounts.keycloak.oidc_client import OidcUserInfo
from apps.accounts.keycloak.state_store import create_flow_state, set_flow_state_cookie
from apps.accounts.models import InstructorProfile, StudentProfile, User
from apps.academics.models import AcademicTerm, ClassGroup, Program
from apps.courses.models import Course, CourseOffering, Enrollment
from apps.attendance.models import AttendanceRecord, AttendanceSession


def seed_flow_state(test_case, next_path: str | None = None):
    """Put a signed OIDC state cookie on the test client, like the login view does."""
    flow = create_flow_state(next_path)
    response = HttpResponse()
    set_flow_state_cookie(response, flow)
    for morsel in response.cookies.values():
        test_case.client.cookies[morsel.key] = morsel.value
    return flow


class BaseSamsTest(APITestCase):
    maxDiff = None

    @classmethod
    def setUpTestData(cls):
        cls.program = Program.objects.create(
            program_code="CSE", program_name="วิศวกรรมคอมพิวเตอร์"
        )
        cls.group = ClassGroup.objects.create(
            group_code="CSE-1", group_name="ห้อง 1", program=cls.program,
            academic_year_level=1,
        )
        cls.term = AcademicTerm.objects.create(
            academic_year=2569, semester="1",
            start_date=timezone.localdate(),
            end_date=timezone.localdate() + timedelta(days=90),
        )
        cls.admin_user = User.objects.create_user(
            "admin1", "admin1@x.ac.th", "Str0ngAdmin!Pass", role="admin",
            is_staff=True, is_superuser=True,
        )
        cls.instructor_user = User.objects.create_user(
            "teacher1", "t1@x.ac.th", "Str0ngTeach!Pass", role="instructor"
        )
        cls.instructor = cls.instructor_user.instructor_profile
        cls.instructor.first_name = "สมสอน"
        cls.instructor.last_name = "ทดสอบ"
        cls.instructor.save()
        cls.student_user = User.objects.create_user(
            "s64001", "s1@x.ac.th", "Str0ngStud!Pass", role="student"
        )
        cls.student = cls.student_user.student_profile
        cls.student.student_code = "640001"
        cls.student.first_name = "นักเรียน"
        cls.student.last_name = "ทดสอบ"
        cls.student.program = cls.program
        cls.student.class_group = cls.group
        cls.student.academic_year_level = 1
        cls.student.save()
        cls.course = Course.objects.create(course_code="IN20-111", course_name="ทดสอบรายวิชา")
        cls.offering = CourseOffering.objects.create(
            course=cls.course, academic_term=cls.term, instructor=cls.instructor,
            class_group=cls.group,
        )
        cls.enrollment = Enrollment.objects.create(
            student=cls.student, course_offering=cls.offering
        )

    def auth_user(self, user, password):
        response = self.client.post(
            "/api/v1/auth/login/",
            {"username": user.username, "password": password},
        )
        token = response.data["data"]["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return token

    def setUp(self):
        # Reset throttle history (LocMem cache is shared across tests).
        from django.core.cache import cache

        cache.clear()


class LoginTests(BaseSamsTest):
    def test_login_success_returns_role_and_access(self):
        response = self.client.post(
            "/api/v1/auth/login/", {"username": "s64001", "password": "Str0ngStud!Pass"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])
        self.assertIn("access", response.data["data"])
        self.assertEqual(response.data["data"]["user"]["role"], "student")
        self.assertEqual(response.data["data"]["user"]["profile"]["student_code"], "640001")
        self.assertEqual(
            response.data["data"]["user"]["profile"]["program_name"],
            "วิศวกรรมคอมพิวเตอร์",
        )
        self.assertEqual(
            response.data["data"]["user"]["profile"]["class_group_name"], "ห้อง 1"
        )
        self.assertEqual(
            response.data["data"]["user"]["profile"]["academic_year_level"], 1
        )
        # HttpOnly refresh cookie must be set (no refresh in body for clients)
        self.assertIn("sams_refresh", response.cookies)
        cookie = response.cookies["sams_refresh"]
        self.assertEqual(cookie["httponly"], True)
        self.assertEqual(cookie["samesite"], "Lax")

    def test_login_wrong_password_is_rejected(self):
        response = self.client.post(
            "/api/v1/auth/login/", {"username": "s64001", "password": "wrong"}
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(response.data["success"])

    def test_login_message_does_not_disclose_existing_account(self):
        """Unknown username vs wrong password must be identical."""
        r1 = self.client.post(
            "/api/v1/auth/login/", {"username": "s64001", "password": "bad"}
        )
        r2 = self.client.post(
            "/api/v1/auth/login/", {"username": "nobody", "password": "bad"}
        )
        self.assertEqual(r1.data["code"], r2.data["code"])
        self.assertNotIn("nobody", r2.data["message"])

    def test_me_requires_authentication(self):
        response = self.client.get("/api/v1/auth/me/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class RefreshLogoutTests(BaseSamsTest):
    login_user = None

    def _login(self, user, password):
        response = self.client.post(
            "/api/v1/auth/login/", {"username": user.username, "password": password}
        )
        return response

    def test_refresh_via_cookie_rotates_and_reuse_is_blocked(self):
        response = self._login(self.student_user, "Str0ngStud!Pass")
        raw_refresh = response.cookies["sams_refresh"].value
        self.client.credentials()
        # First refresh succeeds and rotates the token
        first = self.client.post("/api/v1/auth/refresh/")
        self.assertEqual(first.status_code, 200)
        new_access = first.data["data"]["access"]
        self.assertTrue(new_access)
        rotated = first.cookies["sams_refresh"].value
        # Reusing the ORIGINAL cookie token is rejected (blacklisted)
        self.client.cookies["sams_refresh"] = raw_refresh
        reuse = self.client.post("/api/v1/auth/refresh/")
        # Rotation already consumed it; this simulates token reuse detection
        self.assertIn(reuse.status_code, (401, 400))
        self.assertFalse(reuse.data["success"])
        # New refresh token works once more
        self.client.cookies["sams_refresh"] = rotated
        second = self.client.post("/api/v1/auth/refresh/")
        self.assertEqual(second.status_code, 200)

    def test_logout_revokes_refresh(self):
        response = self._login(self.student_user, "Str0ngStud!Pass")
        access = response.data["data"]["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        logout = self.client.post("/api/v1/auth/logout/")
        self.assertEqual(logout.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION="")
        refreshed = self.client.post(
            "/api/v1/auth/refresh/",
            data={},
            HTTP_COOKIE=f"sams_refresh={response.cookies['sams_refresh'].value}",
        )
        self.assertEqual(refreshed.status_code, 401)

    @patch("apps.accounts.views_keycloak.get_keycloak_config")
    def test_local_login_logout_does_not_redirect_to_keycloak(self, mock_config):
        mock_config.return_value = SimpleNamespace(
            enabled=True,
            end_session_on_logout=True,
            base_url="https://keycloak.example.ac.th",
            realm="scphtrang",
            client_id="sams-api",
            post_logout_redirect_uri="https://sams.example.ac.th/login/",
        )
        self._login(self.student_user, "Str0ngStud!Pass")
        response = self.client.post("/api/v1/auth/keycloak/logout/")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["data"]["keycloak_end_session_url"])

    @patch("apps.accounts.views_keycloak.get_keycloak_config")
    def test_keycloak_login_logout_redirects_to_end_session(self, mock_config):
        mock_config.return_value = SimpleNamespace(
            enabled=True,
            end_session_on_logout=True,
            base_url="https://keycloak.example.ac.th",
            realm="scphtrang",
            client_id="sams-api",
            post_logout_redirect_uri="https://sams.example.ac.th/login/",
        )
        token = RefreshToken.for_user(self.student_user)
        token["auth_method"] = "keycloak"
        self.client.cookies["sams_refresh"] = str(token)
        response = self.client.post("/api/v1/auth/keycloak/logout/")
        self.assertEqual(response.status_code, 200)
        end_url = response.data["data"]["keycloak_end_session_url"]
        self.assertIn(
            "https://keycloak.example.ac.th/realms/scphtrang/protocol/openid-connect/logout",
            end_url,
        )
        self.assertIn("post_logout_redirect_uri=", end_url)
        self.assertIn("client_id=sams-api", end_url)


class RBACTests(BaseSamsTest):
    def test_anonymous_is_401_on_protected_endpoints(self):
        for url in [
            "/api/v1/users/", "/api/v1/students/", "/api/v1/courses/",
            "/api/v1/dashboard/admin/", "/api/v1/attendance/sessions/",
        ]:
            self.assertEqual(
                self.client.get(url).status_code, status.HTTP_401_UNAUTHORIZED, url
            )

    def test_student_cannot_access_admin_endpoints(self):
        self.auth_user(self.student_user, "Str0ngStud!Pass")
        for url in [
            "/api/v1/users/", "/api/v1/students/", "/api/v1/instructors/",
            "/api/v1/dashboard/admin/", "/api/v1/audit-logs/",
        ]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN, url)
            self.assertEqual(response.data["code"], "PERMISSION_DENIED")

    def test_student_cannot_create_users(self):
        self.auth_user(self.student_user, "Str0ngStud!Pass")
        response = self.client.post(
            "/api/v1/users/",
            {"username": "hacked", "password": "whatever", "role": "admin"},
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(User.objects.filter(username="hacked").exists())

    def test_instructor_cannot_see_other_instructors_offerings(self):
        other_teacher = User.objects.create_user(
            "teacher2", "t2@x.ac.th", "Str0ngTeach!Pass", role="instructor"
        )
        other = other_teacher.instructor_profile
        other.first_name = "คนอื่น"
        other.save()
        other_offering = CourseOffering.objects.create(
            course=self.course, academic_term=self.term, instructor=other,
        )
        other_student_user = User.objects.create_user(
            "s64002", "s2@x.ac.th", "Str0ngStud!Pass", role="student"
        )
        other_student = other_student_user.student_profile
        other_student.student_code = "640002"
        other_student.first_name = "คนอื่น"
        other_student.last_name = "นักเรียน"
        other_student.program = self.program
        other_student.save()
        Enrollment.objects.create(student=other_student, course_offering=other_offering)
        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        listing = self.client.get("/api/v1/course-offerings/").json()
        offered_ids = [row["id"] for row in listing["data"]]
        self.assertNotIn(str(other_offering.pk), offered_ids)
        # Direct IDOR on the ID itself must still be denied
        detail = self.client.get(f"/api/v1/course-offerings/{other_offering.pk}/")
        self.assertEqual(detail.status_code, status.HTTP_404_NOT_FOUND)

    def test_role_cannot_be_changed_by_non_admin(self):
        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        me_id = str(self.instructor_user.pk)
        response = self.client.patch(
            f"/api/v1/users/{me_id}/", {"role": "admin"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.instructor_user.refresh_from_db()
        self.assertEqual(self.instructor_user.role, "instructor")

    def test_user_create_validates_password(self):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.post(
            "/api/v1/users/",
            {"username": "weakguy", "password": "12345678", "role": "student"},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "VALIDATION_ERROR")
        self.assertFalse(User.objects.filter(username="weakguy").exists())


class InstructorDeleteTests(BaseSamsTest):
    """Deleting an instructor must also remove the login account."""

    def test_delete_unreferenced_instructor_removes_user(self):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        user = User.objects.create_user(
            "temp_instructor", "temp@x.ac.th", "Str0ngTeach!Pass", role="instructor"
        )
        profile = user.instructor_profile
        profile.employee_code = "TEMP-DEL"
        profile.save()

        response = self.client.delete(f"/api/v1/instructors/{profile.pk}/")

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(User.objects.filter(pk=user.pk).exists())
        self.assertFalse(InstructorProfile.objects.filter(employee_code="TEMP-DEL").exists())

    def test_delete_referenced_instructor_deactivates_instead(self):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        # cls.instructor owns a course offering and its attendance session
        # references them through PROTECT relations.
        response = self.client.delete(f"/api/v1/instructors/{self.instructor.pk}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("ระงับบัญชีแทนการลบ", response.data["message"])
        self.instructor_user.refresh_from_db()
        self.instructor.refresh_from_db()
        self.assertFalse(self.instructor_user.is_active)
        self.assertEqual(self.instructor.status, "inactive")
        self.assertTrue(CourseOffering.objects.filter(pk=self.offering.pk).exists())

    def test_instructor_cannot_delete_accounts(self):
        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        response = self.client.delete(f"/api/v1/instructors/{self.instructor.pk}/")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(User.objects.filter(pk=self.instructor_user.pk).exists())


class DashboardTests(BaseSamsTest):
    def test_admin_dashboard_real_numbers(self):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get("/api/v1/dashboard/admin/")
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertEqual(data["users_total"], User.objects.count())
        self.assertEqual(data["students_total"], StudentProfile.objects.count())
        self.assertEqual(data["instructors_total"], 1)
        self.assertEqual(data["courses_total"], 1)

    def test_student_dashboard_scope(self):
        self.auth_user(self.student_user, "Str0ngStud!Pass")
        response = self.client.get("/api/v1/dashboard/student/")
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertEqual(data["profile"]["student_code"], "640001")
        self.assertIn(
            str(self.offering.pk), [row["id"] for row in data["courses"]]
        )

    def test_healthcheck_reports_db(self):
        response = self.client.get("/api/v1/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["database"], "connected")


class StudentCSVImportTests(BaseSamsTest):
    """CSV import takes its program/class-group scope from the upload form."""

    CSV = (
        "username,student_code,first_name,last_name,password\n"
        "imp001,690001,นักเรียน,นำเข้า,Str0ngStud!Pass\n"
    )

    def upload(self, program=None, class_group=None):
        from django.core.files.uploadedfile import SimpleUploadedFile

        payload = {
            "file": SimpleUploadedFile(
                "students.csv", self.CSV.encode("utf-8"), content_type="text/csv"
            )
        }
        if program is not None:
            payload["program"] = str(program.pk)
        if class_group is not None:
            payload["class_group"] = str(class_group.pk)
        return self.client.post("/api/v1/students/import-csv/", payload, format="multipart")

    def test_import_assigns_selected_program_and_class_group(self):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.upload(self.program, self.group)
        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        self.assertEqual(response.data["data"]["created"], 1)
        profile = StudentProfile.objects.get(student_code="690001")
        self.assertEqual(profile.program, self.program)
        self.assertEqual(profile.class_group, self.group)
        # ชั้นปีเริ่มต้นมาจากกลุ่มเรียนเมื่อไฟล์ไม่มีคอลัมน์ academic_year_level
        self.assertEqual(profile.academic_year_level, self.group.academic_year_level)

    def test_import_class_group_alone_derives_program(self):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.upload(class_group=self.group)
        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        profile = StudentProfile.objects.get(student_code="690001")
        self.assertEqual(profile.program, self.program)
        self.assertEqual(profile.class_group, self.group)

    def test_import_rejects_class_group_from_another_program(self):
        other_program = Program.objects.create(
            program_code="MTH", program_name="คณิตศาสตร์"
        )
        other_group = ClassGroup.objects.create(
            group_code="MTH-1", group_name="ห้อง 1", program=other_program
        )
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.upload(self.program, other_group)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "CLASS_GROUP_PROGRAM_MISMATCH")
        self.assertFalse(StudentProfile.objects.filter(student_code="690001").exists())

    def test_import_rejects_unknown_program(self):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.post(
            "/api/v1/students/import-csv/",
            {
                "file": SimpleUploadedFile(
                    "students.csv", self.CSV.encode("utf-8"), content_type="text/csv"
                ),
                "program": "00000000-0000-0000-0000-000000000000",
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "PROGRAM_NOT_FOUND")


class StudentStatusAuthTests(BaseSamsTest):
    """Final student states block sign-in; a leave of absence does not."""

    def _set_status(self, value):
        self.student.status = value
        self.student.save(update_fields=["status"])

    def test_graduated_and_withdrawn_cannot_login(self):
        for value, keyword in (("graduated", "สำเร็จการศึกษา"), ("withdrawn", "ลาออก")):
            with self.subTest(status=value):
                self._set_status(value)
                response = self.client.post(
                    "/api/v1/auth/login/",
                    {"username": "s64001", "password": "Str0ngStud!Pass"},
                )
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                self.assertEqual(response.data["code"], "ACCOUNT_STATUS_BLOCKED")
                self.assertIn(keyword, str(response.data["message"]))

    def test_leave_of_absence_can_still_login(self):
        self._set_status("leave_of_absence")
        response = self.client.post(
            "/api/v1/auth/login/",
            {"username": "s64001", "password": "Str0ngStud!Pass"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])

    def test_refresh_blocked_for_graduated_and_clears_cookie(self):
        login = self.client.post(
            "/api/v1/auth/login/",
            {"username": "s64001", "password": "Str0ngStud!Pass"},
        )
        raw = login.cookies["sams_refresh"].value
        self._set_status("graduated")
        self.client.credentials()
        self.client.cookies["sams_refresh"] = raw
        response = self.client.post("/api/v1/auth/refresh/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.data["code"], "ACCOUNT_STATUS_BLOCKED")
        self.assertIn("sams_refresh", response.cookies)


class StudentYearValidationTests(BaseSamsTest):
    def test_create_rejects_year_above_four(self):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.post(
            "/api/v1/students/",
            {
                "username": "s64010", "email": "s10@x.ac.th",
                "password": "Str0ngStud!Pass", "student_code": "640010",
                "first_name": "ปี", "last_name": "เกิน", "academic_year_level": 5,
            },
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("academic_year_level", response.data["errors"])

    def test_update_rejects_year_zero(self):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.patch(
            f"/api/v1/students/{self.student.pk}/", {"academic_year_level": 0}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("academic_year_level", response.data["errors"])


class StudentPromotionTests(BaseSamsTest):
    """Group mode moves the class group too; selected mode never does."""

    def setUp(self):
        super().setUp()
        from apps.audit.models import AuditLog

        self.AuditLog = AuditLog
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")

    def _extra_student(self, username="s64002", code="640002", year=1, status="studying"):
        user = User.objects.create_user(username, f"{username}@x.ac.th", "Str0ngStud!Pass", role="student")
        profile = user.student_profile
        profile.student_code = code
        profile.first_name = "เพิ่ม"
        profile.last_name = "ทดสอบ"
        profile.program = self.program
        profile.class_group = self.group
        profile.academic_year_level = year
        profile.status = status
        profile.save()
        return profile

    def _promote(self, url, data):
        return self.client.post(f"/api/v1/students/{url}/", data, format="json")

    # -- group mode ----------------------------------------------------------
    def test_promote_group_dry_run_changes_nothing(self):
        response = self._promote(
            "promote-group",
            {"program": str(self.program.pk), "from_year": 1, "reason": "ขึ้นปีการศึกษาใหม่", "dry_run": True},
        )
        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        data = response.data["data"]
        self.assertTrue(data["dry_run"])
        self.assertEqual(data["succeeded"], 1)
        self.student.refresh_from_db()
        self.group.refresh_from_db()
        self.assertEqual(self.student.academic_year_level, 1)
        self.assertEqual(self.group.academic_year_level, 1)
        self.assertFalse(self.AuditLog.objects.filter(action="student_promote").exists())

    def test_promote_group_writes_students_and_group_with_audit(self):
        response = self._promote(
            "promote-group",
            {"program": str(self.program.pk), "from_year": 1, "reason": "ขึ้นปีการศึกษาใหม่"},
        )
        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        data = response.data["data"]
        self.assertEqual((data["requested"], data["succeeded"], data["skipped"], data["failed"]), (1, 1, 0, 0))
        self.student.refresh_from_db()
        self.group.refresh_from_db()
        self.assertEqual(self.student.academic_year_level, 2)
        self.assertEqual(self.group.academic_year_level, 2)
        self.assertEqual(self.AuditLog.objects.filter(action="student_promote").count(), 1)
        self.assertEqual(self.AuditLog.objects.filter(action="class_group_promote").count(), 1)
        summary = self.AuditLog.objects.filter(action="students_promotion").first()
        self.assertIsNotNone(summary)
        self.assertEqual(summary.metadata["reason"], "ขึ้นปีการศึกษาใหม่")

    def test_promote_group_is_idempotent(self):
        self._promote(
            "promote-group",
            {"program": str(self.program.pk), "from_year": 1, "reason": "รอบแรก"},
        )
        second = self._promote(
            "promote-group",
            {"program": str(self.program.pk), "from_year": 1, "reason": "รอบสอง"},
        )
        self.assertEqual(second.status_code, status.HTTP_400_BAD_REQUEST)
        self.student.refresh_from_db()
        self.group.refresh_from_db()
        self.assertEqual(self.student.academic_year_level, 2)
        self.assertEqual(self.group.academic_year_level, 2)

    def test_promote_group_skips_non_studying_and_year_four(self):
        self._extra_student("s64003", "640003", year=4)
        self._extra_student("s64004", "640004", status="graduated")
        response = self._promote(
            "promote-group",
            {"program": str(self.program.pk), "from_year": 1, "reason": "ขึ้นปี"},
        )
        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        data = response.data["data"]
        self.assertEqual(data["skipped"], 2)
        codes = {row["code"] for row in data["results"] if row["skipped"]}
        self.assertEqual(codes, {"MAX_YEAR_REACHED", "INVALID_STATUS"})

    # -- selected mode -------------------------------------------------------
    def test_promote_selected_does_not_touch_class_group(self):
        response = self._promote(
            "promote-selected",
            {
                "ids": [str(self.student.pk)],
                "expected_years": {str(self.student.pk): 1},
                "reason": "เลื่อนรายคน",
            },
        )
        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        self.student.refresh_from_db()
        self.group.refresh_from_db()
        self.assertEqual(self.student.academic_year_level, 2)
        self.assertEqual(self.group.academic_year_level, 1)
        self.assertFalse(self.AuditLog.objects.filter(action="class_group_promote").exists())

    def test_promote_selected_year_mismatch_is_skipped(self):
        self.student.academic_year_level = 2
        self.student.save(update_fields=["academic_year_level"])
        response = self._promote(
            "promote-selected",
            {
                "ids": [str(self.student.pk)],
                "expected_years": {str(self.student.pk): 1},
                "reason": "ซ้ำ",
            },
        )
        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        data = response.data["data"]
        self.assertEqual(data["skipped"], 1)
        self.assertEqual(data["results"][0]["code"], "YEAR_MISMATCH")
        self.student.refresh_from_db()
        self.assertEqual(self.student.academic_year_level, 2)

    def test_promote_selected_batches_independently(self):
        other = self._extra_student("s64005", "640005", status="withdrawn")
        response = self._promote(
            "promote-selected",
            {
                "ids": [str(self.student.pk), str(other.pk)],
                "expected_years": {str(self.student.pk): 1, str(other.pk): 1},
                "reason": "เลื่อนหลายคน",
            },
        )
        self.assertEqual(response.status_code, 200, getattr(response, "data", None))
        data = response.data["data"]
        self.assertEqual((data["succeeded"], data["skipped"]), (1, 1))
        self.student.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(self.student.academic_year_level, 2)
        self.assertEqual(other.academic_year_level, 1)

    # -- request validation / RBAC -------------------------------------------
    def test_promotion_requires_reason(self):
        response = self._promote(
            "promote-selected", {"ids": [str(self.student.pk)], "from_year": 1}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "REASON_REQUIRED")

    def test_promotion_rejects_to_year(self):
        response = self._promote(
            "promote-selected",
            {"ids": [str(self.student.pk)], "from_year": 1, "to_year": 3, "reason": "x"},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "TARGET_YEAR_NOT_SUPPORTED")

    def test_promotion_rejects_batch_over_limit(self):
        ids = [str(uuid.uuid4()) for _ in range(201)]
        response = self._promote(
            "promote-selected", {"ids": ids, "from_year": 1, "reason": "x"}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "BATCH_TOO_LARGE")

    def test_instructor_cannot_promote(self):
        self.client.credentials()
        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        for url, data in (
            ("promote-group", {"program": str(self.program.pk), "from_year": 1, "reason": "x"}),
            ("promote-selected", {"ids": [str(self.student.pk)], "from_year": 1, "reason": "x"}),
        ):
            with self.subTest(url=url):
                response = self._promote(url, data)
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class StudentStatusVocabularyTests(APITestCase):
    """The migration mapping and the split vocabularies stay intentional."""

    def test_choices_are_split_and_statuses_are_ascii(self):
        from apps.accounts.models import INSTRUCTOR_STATUS_CHOICES, STUDENT_STATUS_CHOICES

        self.assertEqual(
            {value for value, _ in STUDENT_STATUS_CHOICES},
            {"studying", "graduated", "withdrawn", "leave_of_absence"},
        )
        self.assertEqual(
            {value for value, _ in INSTRUCTOR_STATUS_CHOICES},
            {"active", "suspended", "inactive"},
        )

    def test_migration_mapping_preserves_meaning(self):
        import importlib

        migration = importlib.import_module(
            "apps.accounts.migrations.0003_student_status_vocabulary"
        )
        self.assertEqual(
            migration.FORWARD,
            {"active": "studying", "suspended": "leave_of_absence", "inactive": "withdrawn"},
        )
        self.assertEqual(migration.REVERSE["graduated"], "inactive")

    def test_map_status_rewrites_existing_rows(self):
        import importlib

        from django.apps import apps

        from apps.accounts.models import User

        user = User.objects.create_user(
            "mig001", "mig@x.ac.th", "Str0ngStud!Pass", role="student"
        )
        profile = user.student_profile
        profile.status = "suspended"
        profile.save(update_fields=["status"])
        migration = importlib.import_module(
            "apps.accounts.migrations.0003_student_status_vocabulary"
        )
        migration.map_status(apps, migration.FORWARD)
        profile.refresh_from_db()
        self.assertEqual(profile.status, "leave_of_absence")


class AuthSettingTests(BaseSamsTest):
    def test_cannot_save_both_login_methods_disabled(self):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        res = self.client.patch(
            "/api/v1/admin/auth-settings/",
            {"enable_local_login": False, "enable_keycloak_login": False},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(res.data.get("success", True))

    def test_local_login_blocked_for_normal_user_when_disabled_but_superuser_allowed(self):
        from apps.accounts.models import AuthSetting

        s = AuthSetting.get_solo()
        s.enable_local_login = False
        s.enable_keycloak_login = True
        s.allow_superuser_local_login = True
        s.save()

        res_student = self.client.post(
            "/api/v1/auth/login/", {"username": "s64001", "password": "Str0ngStud!Pass"}
        )
        self.assertEqual(res_student.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(res_student.data.get("code"), "AUTH_METHOD_DISABLED")

        res_admin = self.client.post(
            "/api/v1/auth/login/", {"username": "admin1", "password": "Str0ngAdmin!Pass"}
        )
        self.assertEqual(res_admin.status_code, status.HTTP_200_OK)
        self.assertTrue(res_admin.data.get("success"))

    def test_keycloak_login_disabled_blocks_login_endpoint(self):
        from apps.accounts.models import AuthSetting

        s = AuthSetting.get_solo()
        s.enable_local_login = True
        s.enable_keycloak_login = False
        s.save()

        res = self.client.get("/api/v1/auth/keycloak/login/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(res.data.get("code"), "AUTH_METHOD_DISABLED")

    @patch("apps.accounts.views_keycloak.exchange_code_and_verify")
    @patch("apps.accounts.views_keycloak.get_keycloak_config")
    def test_keycloak_auto_link_by_username_success_case_insensitive(self, mock_cfg, mock_ex):
        from apps.accounts.models import AuthSetting

        s = AuthSetting.get_solo()
        s.enable_keycloak_login = True
        s.keycloak_auto_link_enabled = True
        s.keycloak_auto_link_by = "username"
        s.save()

        class _Cfg:
            enabled = True
            base_url = "http://keycloak"
            realm = "test"
            client_id = "sams-frontend"
            redirect_uri = "http://localhost/api/v1/auth/keycloak/callback/"
            issuer = "http://keycloak/realms/test"
            jwks_uri = "http://keycloak/realms/test/protocol/openid-connect/certs"
            scopes = "openid profile email"
            frontend_base_url = ""
            auto_link_by_verified_email = False
            auto_link_allowed_domains = []
            end_session_on_logout = False
            post_logout_redirect_uri = None

        mock_cfg.return_value = _Cfg()
        flow = seed_flow_state(self)
        mock_ex.return_value = OidcUserInfo(
            sub="kc-sub-username-1",
            issuer="http://keycloak/realms/test",
            email="",
            email_verified=False,
            preferred_username="S64001",
            claims={},
        )

        res = self.client.get(f"/api/v1/auth/keycloak/callback/?state={flow.state}&code=abc")
        self.assertEqual(res.status_code, 302)
        self.assertIn("/auth/callback?ok=1", res["Location"])
        self.assertTrue(
            ExternalIdentity.objects.filter(
                provider="keycloak", subject="kc-sub-username-1", user=self.student_user
            ).exists()
        )

    @patch("apps.accounts.views_keycloak.exchange_code_and_verify")
    @patch("apps.accounts.views_keycloak.get_keycloak_config")
    def test_keycloak_auto_link_by_username_fails_if_not_unique_or_missing(self, mock_cfg, mock_ex):
        from apps.accounts.models import AuthSetting

        s = AuthSetting.get_solo()
        s.enable_keycloak_login = True
        s.keycloak_auto_link_enabled = True
        s.keycloak_auto_link_by = "username"
        s.save()

        class _Cfg:
            enabled = True
            base_url = "http://keycloak"
            realm = "test"
            client_id = "sams-frontend"
            redirect_uri = "http://localhost/api/v1/auth/keycloak/callback/"
            issuer = "http://keycloak/realms/test"
            jwks_uri = "http://keycloak/realms/test/protocol/openid-connect/certs"
            scopes = "openid profile email"
            frontend_base_url = "http://localhost:3000"
            auto_link_by_verified_email = False
            auto_link_allowed_domains = []
            end_session_on_logout = False
            post_logout_redirect_uri = None

        mock_cfg.return_value = _Cfg()
        flow = seed_flow_state(self)
        mock_ex.return_value = OidcUserInfo(
            sub="kc-sub-username-2",
            issuer="http://keycloak/realms/test",
            email="",
            email_verified=False,
            preferred_username="",
            claims={},
        )
        res = self.client.get(f"/api/v1/auth/keycloak/callback/?state={flow.state}&code=abc")
        self.assertEqual(res.status_code, 302)
        self.assertIn("error=KEYCLOAK_IDENTITY_NOT_LINKED", res["Location"])

        flow2 = seed_flow_state(self)
        mock_ex.return_value = OidcUserInfo(
            sub="kc-sub-username-3",
            issuer="http://keycloak/realms/test",
            email="",
            email_verified=False,
            preferred_username="no_such_user",
            claims={},
        )
        res2 = self.client.get(f"/api/v1/auth/keycloak/callback/?state={flow2.state}&code=abc")
        self.assertEqual(res2.status_code, 302)
        self.assertIn("error=KEYCLOAK_IDENTITY_NOT_LINKED", res2["Location"])

    @patch("apps.accounts.views_keycloak.get_keycloak_config")
    def test_keycloak_callback_without_state_cookie_is_invalid(self, mock_cfg):
        from apps.accounts.models import AuthSetting

        s = AuthSetting.get_solo()
        s.enable_keycloak_login = True
        s.save()
        mock_cfg.return_value = SimpleNamespace(
            enabled=True,
            base_url="http://keycloak",
            realm="test",
            client_id="sams-api",
            redirect_uri="http://localhost/api/v1/auth/keycloak/callback/",
            issuer="http://keycloak/realms/test",
            jwks_uri="http://keycloak/realms/test/protocol/openid-connect/certs",
            scopes="openid profile email",
            frontend_base_url="http://localhost:3000",
            auto_link_by_verified_email=False,
            auto_link_allowed_domains=[],
            end_session_on_logout=False,
            post_logout_redirect_uri=None,
        )
        res = self.client.get("/api/v1/auth/keycloak/callback/?state=missing&code=abc")
        self.assertEqual(res.status_code, 302)
        self.assertIn("error=KEYCLOAK_INVALID_STATE", res["Location"])
