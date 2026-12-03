"""Reports + audit log + CSV import tests."""
import csv
import io

from apps.accounts.tests import BaseSamsTest
from apps.attendance import services
from apps.attendance.models import AttendanceRecord, AttendanceSession
from apps.audit.models import AuditLog
from django.urls import reverse
from django.utils import timezone
from rest_framework import status


def dt(days_ago_start, minutes):
    base = timezone.now() - timezone.timedelta(days=days_ago_start)
    start = base - timezone.timedelta(minutes=30)
    return start, base + timezone.timedelta(minutes=minutes)


class ReportTests(BaseSamsTest):
    def _prepare_sessions(self):
        from datetime import timedelta

        self.closed_session = AttendanceSession.objects.create(
            course_offering=self.offering,
            instructor=self.instructor,
            session_date=timezone.localdate(),
            check_in_start=timezone.now() - timedelta(minutes=60),
            check_in_end=timezone.now() - timedelta(minutes=40),
            status="closed",
        )
        AttendanceRecord.objects.create(
            attendance_session=self.closed_session, student=self.student,
            status="present",
        )
        # open session must NOT count toward reports
        self.open_session = AttendanceSession.objects.create(
            course_offering=self.offering,
            instructor=self.instructor,
            session_date=timezone.localdate(),
            check_in_start=timezone.now(),
            check_in_end=timezone.now() + timedelta(minutes=30),
            status="open",
        )

    def test_report_counts_only_closed_sessions(self):
        self._prepare_sessions()
        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        response = self.client.get("/api/v1/reports/attendance/")
        self.assertEqual(response.status_code, 200)
        rows = response.data["data"]["rows"]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["present"], 1)
        self.assertEqual(row["attendance_rate"], 100.0)
        self.assertEqual(response.data["data"]["total_closed_sessions"], 1)

    def test_report_rate_formula_with_mixed_statuses(self):
        """rate = attended / (present+late+absent+excused) * 100"""
        from datetime import timedelta

        self._prepare_sessions()
        self.open_session.status = "closed"  # counts toward formula now
        self.open_session.save()
        AttendanceRecord.objects.create(
            attendance_session=self.open_session, student=self.student, status="absent"
        )
        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        response = self.client.get("/api/v1/reports/attendance/")
        row = response.data["data"]["rows"][0]
        self.assertEqual(row["present"], 1)
        self.assertEqual(row["absent"], 1)
        self.assertEqual(row["attendance_rate"], 50.0)
        self.assertEqual(response.data["data"]["total_closed_sessions"], 2)

    def auth_report(self):
        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")

    def test_csv_export_sanitize_formula_injection(self):
        from common.csvutils import sanitize_csv_value

        self.assertEqual(sanitize_csv_value("=cmd()"), "'=cmd()")
        self.assertEqual(sanitize_csv_value("+1"), "'+1")
        self.assertEqual(sanitize_csv_value("สวัสดี"), "สวัสดี")


class AuditTests(BaseSamsTest):
    def test_audit_written_on_login_and_open_session(self):
        from datetime import timedelta

        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        session = AttendanceSession.objects.create(
            course_offering=self.offering,
            instructor=self.instructor,
            session_date=timezone.localdate(),
            check_in_start=timezone.now() - timedelta(minutes=2),
            check_in_end=timezone.now() + timedelta(minutes=30),
        )
        self.client.post(f"/api/v1/attendance/sessions/{session.pk}/open/")
        actions = set(AuditLog.objects.values_list("action", flat=True))
        self.assertIn("auth_login_success", actions)
        self.assertIn("session_open", actions)

    def test_audit_logs_read_only_for_admin(self):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        listing = self.client.get("/api/v1/audit-logs/")
        self.assertEqual(listing.status_code, 200)
        try:
            write = self.client.post(
                "/api/v1/audit-logs/",
                {"action": "forged", "resource_type": "x"},
            )
            self.assertIn(write.status_code, (403, 404, 405))
        except Exception:
            self.fail("POST to audit list should not crash")

    def test_student_cannot_read_audit_logs(self):
        self.auth_user(self.student_user, "Str0ngStud!Pass")
        response = self.client.get("/api/v1/audit-logs/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class CSVImportTests(BaseSamsTest):
    def _csv_file(self, content):
        from django.core.files.uploadedfile import SimpleUploadedFile

        return SimpleUploadedFile("students.csv", content.encode("utf-8-sig"))

    def test_import_creates_profiles_and_reports_row_errors(self):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        content = (
            "username,student_code,first_name,last_name,academic_year_level,password\n"
            "s99101,991001,นักเรียนใหม่,ทดสอบ,1,Xx9!aaaaaaa\n"
            "s99102,991002,นักเรียนสอง,นามสกุลสอง,1,Yy9!bbbbbbb\n"
            "s99101,991003,ซ้ำ,รายการเดิม,1,Zz9!ccccccc\n"
        )
        response = self.client.post(
            "/api/v1/users/import-students/", {"file": self._csv_file(content)}, format="multipart"
        )
        self.assertEqual(response.status_code, 200)
        failures = response.data["data"]["failed"]
        self.assertEqual(response.data["data"]["created"], 2, msg=failures)
        self.assertEqual(len(failures), 1)

    def test_import_rejects_bad_headers(self):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.post(
            "/api/v1/users/import-students/",
            {"file": self._csv_file("name,code\nfoo,1")},
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("CSV_HEADER_INVALID", response.data["code"])

    def test_import_throttled_and_admin_only(self):
        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        response = self.client.post(
            "/api/v1/users/import-students/", {"file": self._csv_file("")},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class ReportingPhase1Tests(BaseSamsTest):
    """Reporting/Analytics Phase 1: filters, summaries, trends, leave stats."""

    def _session(self, offering=None, session_date=None, status="closed"):
        from datetime import timedelta

        session = AttendanceSession.objects.create(
            course_offering=offering or self.offering,
            instructor=self.instructor,
            session_date=session_date or timezone.localdate(),
            check_in_start=timezone.now() - timedelta(minutes=60),
            check_in_end=timezone.now() - timedelta(minutes=40),
            status=status,
        )
        return session

    def _second_student(self):
        from apps.accounts.models import User
        from apps.academics.models import ClassGroup, Program
        from apps.courses.models import CourseOffering, Enrollment

        program = Program.objects.create(
            program_code="MTH", program_name="คณิตศาสตร์"
        )
        group = ClassGroup.objects.create(
            group_code="MTH-1", group_name="ห้อง 2", program=program,
            academic_year_level=2,
        )
        user = User.objects.create_user(
            "s64002", "s2@x.ac.th", "Str0ngStud!Pass", role="student"
        )
        student = user.student_profile
        student.student_code = "640002"
        student.first_name = "นักเรียนสอง"
        student.last_name = "ทดสอบ"
        student.program = program
        student.class_group = group
        student.academic_year_level = 2
        student.save()
        offering = CourseOffering.objects.create(
            course=self.course,
            academic_term=self.term,
            instructor=self.instructor,
            class_group=group,
        )
        Enrollment.objects.create(student=student, course_offering=offering)
        return student, program, group, offering

    def _program_report(self, program_id):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        return self.client.get(
            "/api/v1/reports/attendance/", {"program": str(program_id)}
        )

    def test_program_filter_uses_student_program(self):
        student2, program2, _, offering2 = self._second_student()
        session1 = self._session()
        session2 = self._session(offering=offering2)
        AttendanceRecord.objects.create(
            attendance_session=session1, student=self.student, status="present"
        )
        AttendanceRecord.objects.create(
            attendance_session=session2, student=student2, status="absent"
        )

        response = self._program_report(program2.pk)
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertEqual(len(data["rows"]), 1)
        self.assertEqual(data["rows"][0]["student_code"], "640002")
        self.assertEqual(data["rows"][0]["absent"], 1)
        self.assertEqual(data["total_closed_sessions"], 1)

        response = self._program_report(self.program.pk)
        data = response.data["data"]
        self.assertEqual(len(data["rows"]), 1)
        self.assertEqual(data["rows"][0]["student_code"], "640001")

    def test_student_search_and_pagination(self):
        student2, _, _, offering2 = self._second_student()
        session1 = self._session()
        session2 = self._session(offering=offering2)
        AttendanceRecord.objects.create(
            attendance_session=session1, student=self.student, status="present"
        )
        AttendanceRecord.objects.create(
            attendance_session=session2, student=student2, status="late"
        )

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        search = self.client.get(
            "/api/v1/reports/attendance/", {"search": "640002"}
        )
        self.assertEqual(
            [row["student_code"] for row in search.data["data"]["rows"]],
            ["640002"],
        )

        page = self.client.get(
            "/api/v1/reports/attendance/", {"page": 1, "page_size": 1}
        )
        self.assertEqual(len(page.data["data"]["rows"]), 1)
        self.assertEqual(page.data["pagination"]["count"], 2)
        self.assertEqual(page.data["pagination"]["pages"], 2)

    def test_course_summary_rates(self):
        session1 = self._session()
        session2 = self._session()
        AttendanceRecord.objects.create(
            attendance_session=session1, student=self.student, status="present"
        )
        AttendanceRecord.objects.create(
            attendance_session=session2, student=self.student, status="absent"
        )

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(
            "/api/v1/reports/attendance/summary/", {"dimension": "course"}
        )
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertEqual(data["dimension"], "course")
        self.assertEqual(len(data["rows"]), 1)
        row = data["rows"][0]
        self.assertEqual(row["present"], 1)
        self.assertEqual(row["absent"], 1)
        self.assertEqual(row["sessions"], 2)
        self.assertEqual(row["attendance_rate"], 50.0)
        self.assertEqual(row["absence_rate"], 50.0)
        self.assertEqual(row["enrolled"], 1)

    def test_summary_rejects_unknown_dimension(self):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(
            "/api/v1/reports/attendance/summary/", {"dimension": "bogus"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "VALIDATION_ERROR")

    def test_invalid_filter_values_return_400(self):
        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        for params in (
            {"program": "not-a-uuid"},
            {"date_from": "31/12/2026"},
            {"semester": "9"},
            {"month": "2026-13"},
        ):
            response = self.client.get("/api/v1/reports/attendance/", params)
            self.assertEqual(response.status_code, 400, msg=params)

    def test_monthly_trends(self):
        from datetime import date

        self._session(session_date=date(2026, 1, 10))
        self._session(session_date=date(2026, 2, 10))
        AttendanceRecord.objects.create(
            attendance_session=AttendanceSession.objects.get(
                session_date=date(2026, 1, 10)
            ),
            student=self.student,
            status="present",
        )
        AttendanceRecord.objects.create(
            attendance_session=AttendanceSession.objects.get(
                session_date=date(2026, 2, 10)
            ),
            student=self.student,
            status="absent",
        )

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(
            "/api/v1/reports/attendance/trends/", {"granularity": "month"}
        )
        self.assertEqual(response.status_code, 200)
        rows = response.data["data"]["rows"]
        self.assertEqual([row["period"] for row in rows], ["2026-01", "2026-02"])
        self.assertEqual(rows[0]["attendance_rate"], 100.0)
        self.assertEqual(rows[1]["attendance_rate"], 0.0)

    def test_leave_summary_counts_approved_days_only(self):
        from apps.leaves.models import LeaveRequest

        LeaveRequest.objects.create(
            student=self.student, leave_type="sick",
            start_date=timezone.localdate(),
            end_date=timezone.localdate() + timezone.timedelta(days=2),
            reason="ป่วย", status="approved",
        )
        LeaveRequest.objects.create(
            student=self.student, leave_type="personal",
            start_date=timezone.localdate(),
            end_date=timezone.localdate(),
            reason="ธุระ", status="approved",
        )
        LeaveRequest.objects.create(
            student=self.student, leave_type="sick",
            start_date=timezone.localdate(),
            end_date=timezone.localdate() + timezone.timedelta(days=1),
            reason="ไม่ได้รับอนุมัติ", status="rejected",
        )

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get("/api/v1/reports/leaves/summary/")
        self.assertEqual(response.status_code, 200)
        totals = response.data["data"]["totals"]
        self.assertEqual(totals["sick_days"], 3)
        self.assertEqual(totals["personal_days"], 1)
        self.assertEqual(totals["total_days"], 4)
        self.assertEqual(totals["approved_requests"], 2)
        self.assertEqual(totals["rejected_requests"], 1)

    def test_instructor_scope_includes_co_instructor(self):
        from apps.accounts.models import User

        co_user = User.objects.create_user(
            "teacher2", "t2@x.ac.th", "Str0ngTeach!Pass", role="instructor"
        )
        self.offering.instructors.add(co_user.instructor_profile)
        session = self._session()
        AttendanceRecord.objects.create(
            attendance_session=session, student=self.student, status="present"
        )

        self.auth_user(co_user, "Str0ngTeach!Pass")
        response = self.client.get("/api/v1/reports/attendance/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["data"]["rows"]), 1)
        self.assertEqual(response.data["data"]["rows"][0]["student_code"], "640001")

    def test_admin_dashboard_includes_phase1_metrics(self):
        closed = self._session()
        open_session = self._session(status="open")
        AttendanceRecord.objects.create(
            attendance_session=closed, student=self.student, status="absent"
        )
        AttendanceRecord.objects.create(
            attendance_session=open_session, student=self.student, status="present"
        )

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get("/api/v1/dashboard/admin/")
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertEqual(data["overall_attendance_rate"], 0.0)
        self.assertEqual(data["attendance_totals"]["absent"], 1)
        self.assertEqual(data["attendance_totals"]["sessions"], 1)
        self.assertNotIn("present", data["status_breakdown"])
        self.assertIn("leave_totals", data)
        self.assertIn("monthly_trend", data)
        self.assertIn("program_year_comparison", data)

    def test_student_cannot_read_report_or_leave_summary(self):
        self.auth_user(self.student_user, "Str0ngStud!Pass")
        self.assertEqual(
            self.client.get("/api/v1/reports/attendance/").status_code, 403
        )
        self.assertEqual(
            self.client.get("/api/v1/reports/attendance/summary/").status_code, 403
        )
        self.assertEqual(
            self.client.get("/api/v1/reports/leaves/summary/").status_code, 403
        )

    def test_program_dimension_summary(self):
        student2, program2, _, offering2 = self._second_student()
        session1 = self._session()
        session2 = self._session(offering=offering2)
        AttendanceRecord.objects.create(
            attendance_session=session1, student=self.student, status="present"
        )
        AttendanceRecord.objects.create(
            attendance_session=session2, student=student2, status="absent"
        )

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(
            "/api/v1/reports/attendance/summary/", {"dimension": "program"}
        )
        self.assertEqual(response.status_code, 200)
        rows = {row["label"]: row for row in response.data["data"]["rows"]}
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[self.program.program_name]["attendance_rate"], 100.0)
        self.assertEqual(rows[program2.program_name]["attendance_rate"], 0.0)
        self.assertEqual(rows[program2.program_name]["students"], 1)

    def test_leave_summary_clips_to_month_filter(self):
        from datetime import date

        from apps.leaves.models import LeaveRequest

        LeaveRequest.objects.create(
            student=self.student, leave_type="sick",
            start_date=date(2026, 1, 30), end_date=date(2026, 2, 2),
            reason="ป่วย", status="approved",
        )

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(
            "/api/v1/reports/leaves/summary/", {"month": "2026-01"}
        )
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertEqual(data["totals"]["sick_days"], 2)
        self.assertEqual(data["totals"]["total_days"], 2)
        self.assertEqual(
            [(row["month"], row["total_days"]) for row in data["by_month"]],
            [("2026-01", 2)],
        )

    def test_csv_export_respects_program_filter(self):
        student2, program2, _, offering2 = self._second_student()
        self._session()
        AttendanceRecord.objects.create(
            attendance_session=AttendanceSession.objects.first(),
            student=self.student, status="present",
        )
        AttendanceRecord.objects.create(
            attendance_session=self._session(offering=offering2),
            student=student2, status="present",
        )

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(
            "/api/v1/reports/attendance/export/", {"program": str(program2.pk)}
        )
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(content)))
        self.assertEqual(len(rows), 2)
        self.assertIn("640002", rows[1][0])
        self.assertEqual(rows[0][2], "program")
        self.assertEqual(rows[0][3], "class_group")


class ReportingPhase2Tests(BaseSamsTest):
    """Phase 2: historical comparisons and student/offering drill-down."""

    def _session(self, offering=None, session_date=None, status="closed"):
        from datetime import timedelta

        return AttendanceSession.objects.create(
            course_offering=offering or self.offering,
            instructor=self.instructor,
            session_date=session_date or timezone.localdate(),
            check_in_start=timezone.now() - timedelta(minutes=60),
            check_in_end=timezone.now() - timedelta(minutes=40),
            status=status,
        )

    def _closed_with(self, statuses, session_date=None):
        session = self._session(session_date=session_date)
        for student, record_status in statuses:
            AttendanceRecord.objects.create(
                attendance_session=session, student=student, status=record_status
            )
        return session

    def _other_student(self, code="640099"):
        from apps.accounts.models import User

        user = User.objects.create_user(
            code, f"{code}@x.ac.th", "Str0ngStud!Pass", role="student"
        )
        student = user.student_profile
        student.student_code = code
        student.first_name = "นักศึกษาอื่น"
        student.last_name = "ไม่ลงทะเบียน"
        student.save()
        return user, student

    def test_student_detail_totals_courses_and_records(self):
        self._closed_with([(self.student, "present")])
        self._closed_with([(self.student, "absent")])

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(f"/api/v1/reports/students/{self.student.pk}/")
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertEqual(data["student"]["student_code"], "640001")
        self.assertEqual(data["student"]["program_name"], self.program.program_name)
        self.assertEqual(data["totals"]["present"], 1)
        self.assertEqual(data["totals"]["absent"], 1)
        self.assertEqual(data["totals"]["sessions"], 2)
        self.assertEqual(data["totals"]["attendance_rate"], 50.0)
        self.assertEqual(len(data["courses"]), 1)
        self.assertEqual(data["courses"][0]["course_code"], self.course.course_code)
        self.assertEqual(data["courses"][0]["attendance_rate"], 50.0)
        self.assertEqual(len(data["recent_records"]), 2)
        self.assertEqual(
            {row["status"] for row in data["recent_records"]},
            {"present", "absent"},
        )

    def test_student_detail_includes_leave_history(self):
        from apps.leaves.models import LeaveRequest

        LeaveRequest.objects.create(
            student=self.student, leave_type="sick",
            start_date=timezone.localdate(),
            end_date=timezone.localdate() + timezone.timedelta(days=2),
            reason="ป่วย", status="approved",
        )

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(f"/api/v1/reports/students/{self.student.pk}/")
        data = response.data["data"]
        self.assertEqual(data["leave_totals"]["sick_days"], 3)
        self.assertEqual(len(data["leaves"]), 1)
        self.assertEqual(data["leaves"][0]["days"], 3)
        self.assertEqual(data["leaves"][0]["status_display"], "อนุญาต")

    def test_student_detail_permissions(self):
        other_user, other_student = self._other_student()

        # Student may read their own report only.
        self.auth_user(self.student_user, "Str0ngStud!Pass")
        own = self.client.get(f"/api/v1/reports/students/{self.student.pk}/")
        self.assertEqual(own.status_code, 200)
        denied = self.client.get(f"/api/v1/reports/students/{other_student.pk}/")
        self.assertEqual(denied.status_code, 403)

        # Instructor sees enrolled students only.
        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        self.assertEqual(
            self.client.get(
                f"/api/v1/reports/students/{self.student.pk}/"
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(
                f"/api/v1/reports/students/{other_student.pk}/"
            ).status_code,
            403,
        )

    def test_student_detail_404_for_unknown_student(self):
        from uuid import uuid4

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(f"/api/v1/reports/students/{uuid4()}/")
        self.assertEqual(response.status_code, 404)

    def test_offering_detail_sessions_and_students(self):
        self._closed_with([(self.student, "present")])
        self._closed_with([(self.student, "late")])

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(f"/api/v1/reports/offerings/{self.offering.pk}/")
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertEqual(data["offering"]["course_code"], self.course.course_code)
        self.assertEqual(data["offering"]["enrolled"], 1)
        self.assertTrue(data["offering"]["instructors"])
        self.assertEqual(data["totals"]["present"], 1)
        self.assertEqual(data["totals"]["late"], 1)
        self.assertEqual(len(data["sessions"]), 2)
        self.assertEqual(len(data["students"]), 1)
        self.assertEqual(data["students"][0]["student_code"], "640001")
        for session in data["sessions"]:
            self.assertEqual(session["attendance_rate"], 100.0)

    def test_offering_detail_permissions(self):
        from apps.accounts.models import User

        outsider = User.objects.create_user(
            "teacher9", "t9@x.ac.th", "Str0ngTeach!Pass", role="instructor"
        )

        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        self.assertEqual(
            self.client.get(
                f"/api/v1/reports/offerings/{self.offering.pk}/"
            ).status_code,
            200,
        )

        self.auth_user(outsider, "Str0ngTeach!Pass")
        self.assertEqual(
            self.client.get(
                f"/api/v1/reports/offerings/{self.offering.pk}/"
            ).status_code,
            403,
        )

    def test_comparison_month_deltas(self):
        from datetime import date

        self._closed_with([(self.student, "present")], session_date=date(2026, 1, 10))
        self._closed_with([(self.student, "absent")], session_date=date(2026, 2, 10))

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(
            "/api/v1/reports/attendance/comparison/", {"mode": "month"}
        )
        self.assertEqual(response.status_code, 200)
        rows = response.data["data"]["rows"]
        self.assertEqual([row["period"] for row in rows], ["2026-01", "2026-02"])
        self.assertIsNone(rows[0]["change_rate"])
        self.assertEqual(rows[0]["attendance_rate"], 100.0)
        self.assertEqual(rows[1]["attendance_rate"], 0.0)
        self.assertEqual(rows[1]["change_rate"], -100.0)
        self.assertEqual(rows[1]["change_absence_rate"], 100.0)

    def test_comparison_year_mode_and_invalid_mode(self):
        self._closed_with([(self.student, "present")])

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        ok = self.client.get(
            "/api/v1/reports/attendance/comparison/", {"mode": "year"}
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.data["data"]["mode"], "year")

        bad = self.client.get(
            "/api/v1/reports/attendance/comparison/", {"mode": "week"}
        )
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.data["code"], "VALIDATION_ERROR")

    def test_student_cannot_read_offering_detail(self):
        self.auth_user(self.student_user, "Str0ngStud!Pass")
        response = self.client.get(
            f"/api/v1/reports/offerings/{self.offering.pk}/"
        )
        self.assertEqual(response.status_code, 403)

