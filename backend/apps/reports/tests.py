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


class ReportingPhase3Tests(BaseSamsTest):
    """Phase 3: at-risk engine, risk rules and student support cases."""

    # -- helpers ---------------------------------------------------------
    def _session(self, day=0, offering=None, instructor=None):
        from datetime import timedelta

        return AttendanceSession.objects.create(
            course_offering=offering or self.offering,
            instructor=instructor or self.instructor,
            session_date=timezone.localdate() - timedelta(days=day),
            check_in_start=timezone.now() - timedelta(minutes=60),
            check_in_end=timezone.now() - timedelta(minutes=40),
            status="closed",
        )

    def _record(self, record_status, day=0, student=None, offering=None, session=None):
        session = session or self._session(day=day, offering=offering)
        return AttendanceRecord.objects.create(
            attendance_session=session,
            student=student or self.student,
            status=record_status,
        )

    def _mix(self, present=0, late=0, absent=0, excused=0, student=None, offering=None):
        day = 0
        records = []
        for record_status, count in (
            ("present", present),
            ("late", late),
            ("absent", absent),
            ("excused", excused),
        ):
            for _ in range(count):
                day += 1
                records.append(
                    self._record(
                        record_status, day=day, student=student, offering=offering
                    )
                )
        return records

    def _leave(self, student, start_day, end_day, status_value):
        from datetime import timedelta

        from apps.leaves.models import LeaveRequest

        return LeaveRequest.objects.create(
            student=student,
            leave_type="sick",
            start_date=timezone.localdate() - timedelta(days=start_day),
            end_date=timezone.localdate() - timedelta(days=end_day),
            reason="ทดสอบ",
            status=status_value,
        )

    def _new_student(self, code="640099", program=None, group=None):
        from apps.accounts.models import User

        user = User.objects.create_user(
            code, f"{code}@x.ac.th", "Str0ngStud!Pass", role="student"
        )
        student = user.student_profile
        student.student_code = code
        student.first_name = "นักศึกษา"
        student.last_name = code
        student.program = program or self.program
        student.class_group = group or self.group
        student.save()
        return user, student

    # -- risk detection --------------------------------------------------
    def test_risk_classification_uses_closed_records(self):
        self._mix(present=6, absent=4)

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(
            "/api/v1/reports/risk/students/", {"risk_level": "all"}
        )
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertEqual(len(data["rows"]), 1)
        row = data["rows"][0]
        self.assertEqual(row["student_code"], "640001")
        self.assertEqual(row["attendance_rate"], 60.0)
        self.assertEqual(row["risk_level"], "high_risk")
        self.assertEqual(row["counts"]["sessions"], 10)
        self.assertEqual(row["counts"]["absent"], 4)
        self.assertEqual(row["indicators"]["consecutive_absences"], 4)
        self.assertTrue(row["reasons"])
        self.assertEqual(data["counts"]["high_risk"], 1)

        default_list = self.client.get("/api/v1/reports/risk/students/")
        self.assertEqual(
            [item["student_code"] for item in default_list.data["data"]["rows"]],
            ["640001"],
        )

    def test_risk_default_list_only_returns_at_risk_and_above(self):
        self._mix(present=10, absent=0)  # 100% normal

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get("/api/v1/reports/risk/students/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["rows"], [])
        self.assertEqual(response.data["data"]["counts"]["normal"], 1)

    def test_approved_leave_is_exempt_from_absence(self):
        self._mix(present=6, absent=4)
        self._leave(self.student, start_day=10, end_day=7, status_value="approved")

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(
            "/api/v1/reports/risk/students/", {"risk_level": "all"}
        )
        row = response.data["data"]["rows"][0]
        self.assertEqual(row["attendance_rate"], 100.0)
        self.assertEqual(row["risk_level"], "normal")
        self.assertEqual(row["counts"]["absent"], 0)
        self.assertEqual(row["counts"]["approved_leave"], 4)

    def test_pending_leave_counts_as_absence_but_is_flagged(self):
        self._mix(present=8, absent=2)
        self._leave(
            self.student,
            start_day=10,
            end_day=9,
            status_value="pending_advisor_review",
        )

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(
            "/api/v1/reports/risk/students/", {"risk_level": "all"}
        )
        row = response.data["data"]["rows"][0]
        self.assertEqual(row["attendance_rate"], 80.0)
        self.assertEqual(row["risk_level"], "monitoring")
        self.assertEqual(row["counts"]["absent"], 2)
        self.assertEqual(row["counts"]["pending_leave"], 2)
        self.assertIn(
            "pending_leave", {reason["code"] for reason in row["reasons"]}
        )

    def test_rejected_leave_is_a_normal_absence(self):
        self._mix(present=8, absent=2)
        self._leave(self.student, start_day=10, end_day=9, status_value="rejected")

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(
            "/api/v1/reports/risk/students/", {"risk_level": "all"}
        )
        row = response.data["data"]["rows"][0]
        self.assertEqual(row["counts"]["absent"], 2)
        self.assertEqual(row["counts"]["pending_leave"], 0)

    def test_late_streak_and_repeated_late_reasons(self):
        self._mix(present=4, late=4, absent=2)

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(
            "/api/v1/reports/risk/students/", {"risk_level": "all"}
        )
        row = response.data["data"]["rows"][0]
        self.assertEqual(row["attendance_rate"], 80.0)
        codes = {reason["code"] for reason in row["reasons"]}
        self.assertIn("repeated_late", codes)

    # -- configurable rules ---------------------------------------------
    def test_risk_rules_are_admin_only_with_valid_thresholds(self):
        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        denied = self.client.post(
            "/api/v1/reports/risk/rules/",
            {"name": "x", "normal_threshold": 90, "monitoring_threshold": 80,
             "at_risk_threshold": 70},
        )
        self.assertEqual(denied.status_code, 403)

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        invalid = self.client.post(
            "/api/v1/reports/risk/rules/",
            {"name": "ไม่ถูกต้อง", "normal_threshold": 70,
             "monitoring_threshold": 80, "at_risk_threshold": 90},
        )
        self.assertEqual(invalid.status_code, 400)

        created = self.client.post(
            "/api/v1/reports/risk/rules/",
            {"name": "กฎคณะ", "normal_threshold": 90,
             "monitoring_threshold": 80, "at_risk_threshold": 70},
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["data"]["name"], "กฎคณะ")

    def test_program_rule_overrides_default_thresholds(self):
        from apps.reports.models import AttendanceRiskRule

        AttendanceRiskRule.objects.create(
            name="กฎหลักสูตร",
            program=self.program,
            normal_threshold=95,
            monitoring_threshold=85,
            at_risk_threshold=75,
        )
        self._mix(present=8, absent=2)  # 80%: monitoring normally, at_risk here

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        response = self.client.get(
            "/api/v1/reports/risk/students/", {"risk_level": "all"}
        )
        row = response.data["data"]["rows"][0]
        self.assertEqual(row["risk_level"], "at_risk")
        self.assertEqual(row["rule"]["name"], "กฎหลักสูตร")
        self.assertEqual(row["rule"]["normal_threshold"], 95.0)

    # -- scope + authorization ------------------------------------------
    def test_risk_list_only_contains_instructor_students(self):
        self._mix(present=6, absent=4)  # own student

        # Another instructor/offering/student outside this instructor's scope.
        from apps.accounts.models import User
        from apps.courses.models import Course, CourseOffering

        other_user = User.objects.create_user(
            "teacher8", "t8@x.ac.th", "Str0ngTeach!Pass", role="instructor"
        )
        other = other_user.instructor_profile
        other_course = Course.objects.create(
            course_code="IN20-999", course_name="รายวิชาอื่น"
        )
        other_offering = CourseOffering.objects.create(
            course=other_course, academic_term=self.term, instructor=other
        )
        _, other_student = self._new_student(code="640099")
        from apps.courses.models import Enrollment

        Enrollment.objects.create(student=other_student, course_offering=other_offering)
        self._mix(
            present=6, absent=4, student=other_student,
            offering=other_offering,
        )
        # Reassign the second student's sessions to the other instructor.
        AttendanceSession.objects.filter(
            course_offering=other_offering
        ).update(instructor=other)

        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        response = self.client.get(
            "/api/v1/reports/risk/students/", {"risk_level": "all"}
        )
        self.assertEqual(response.status_code, 200)
        codes = [row["student_code"] for row in response.data["data"]["rows"]]
        self.assertEqual(codes, ["640001"])

    def test_advisor_assignment_grants_program_scope(self):
        from apps.academics.models import ClassGroup, Program
        from apps.accounts.models import User
        from apps.courses.models import Course, CourseOffering, Enrollment
        from apps.leaves.models import LeaveRoleAssignment

        program = Program.objects.create(
            program_code="EE", program_name="วิศวกรรมไฟฟ้า"
        )
        group = ClassGroup.objects.create(
            group_code="EE-1", group_name="ห้อง EE1", program=program,
            academic_year_level=1,
        )
        other_user = User.objects.create_user(
            "teacher7", "t7@x.ac.th", "Str0ngTeach!Pass", role="instructor"
        )
        offering = CourseOffering.objects.create(
            course=Course.objects.create(course_code="EE-111", course_name="ไฟฟ้า"),
            academic_term=self.term,
            instructor=other_user.instructor_profile,
            class_group=group,
        )
        _, student = self._new_student(code="640077", program=program, group=group)
        Enrollment.objects.create(student=student, course_offering=offering)
        self._mix(present=6, absent=4, student=student, offering=offering)
        AttendanceSession.objects.filter(course_offering=offering).update(
            instructor=other_user.instructor_profile
        )

        LeaveRoleAssignment.objects.create(
            user=self.instructor_user, role_type="advisor", program=program
        )

        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        response = self.client.get(
            "/api/v1/reports/risk/students/", {"risk_level": "all"}
        )
        self.assertEqual(response.status_code, 200)
        codes = {row["student_code"] for row in response.data["data"]["rows"]}
        self.assertIn("640077", codes)

        detail = self.client.get(f"/api/v1/reports/risk/students/{student.pk}/")
        self.assertEqual(detail.status_code, 200)

    def test_student_can_read_own_risk_but_not_others(self):
        self._mix(present=6, absent=4)
        own_user, other_student = self._new_student(code="640099")

        self.auth_user(self.student_user, "Str0ngStud!Pass")
        own = self.client.get(
            f"/api/v1/reports/risk/students/{self.student.pk}/"
        )
        self.assertEqual(own.status_code, 200)
        self.assertTrue(own.data["data"]["restricted"])
        self.assertEqual(own.data["data"]["interventions"], [])

        denied = self.client.get(
            f"/api/v1/reports/risk/students/{other_student.pk}/"
        )
        self.assertEqual(denied.status_code, 403)

    def test_instructor_cannot_read_other_instructors_student_risk(self):
        _, other_student = self._new_student(code="640099")

        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        response = self.client.get(
            f"/api/v1/reports/risk/students/{other_student.pk}/"
        )
        self.assertEqual(response.status_code, 403)

    # -- snapshots + corrections ---------------------------------------
    def test_recalculate_is_idempotent_and_correction_adds_history(self):
        records = self._mix(present=6, absent=4)

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        first = self.client.post("/api/v1/reports/risk/recalculate/", {}, format="json")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.data["data"]["evaluated"], 1)
        self.assertEqual(first.data["data"]["stored"], 1)
        self.assertEqual(first.data["data"]["levels"]["high_risk"], 1)

        second = self.client.post("/api/v1/reports/risk/recalculate/", {}, format="json")
        self.assertEqual(second.data["data"]["stored"], 0)

        # Correct one absence to present: 70% => at_risk, snapshot must change.
        record = records[-1]
        record.status = "present"
        record.save()

        history = self.client.get(
            f"/api/v1/reports/risk/students/{self.student.pk}/history/"
        )
        self.assertEqual(history.status_code, 200)
        levels = [row["risk_level"] for row in history.data["data"]["rows"]]
        self.assertEqual(levels[0], "at_risk")
        self.assertIn("high_risk", levels)
        self.assertTrue(
            any(
                row["source"] == "correction"
                for row in history.data["data"]["rows"]
            )
        )

    # -- intervention workflow -----------------------------------------
    def test_intervention_workflow_and_history(self):
        self._mix(present=6, absent=4)

        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        created = self.client.post(
            "/api/v1/reports/interventions/",
            {
                "student_id": str(self.student.pk),
                "assigned_advisor_id": str(self.instructor_user.pk),
                "follow_up_date": "2026-12-20",
                "counseling_notes": "นัดพบครั้งแรก",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        case = created.data["data"]
        self.assertEqual(case["status"], "assigned")
        self.assertEqual(case["risk_level"], "high_risk")
        self.assertEqual(case["assigned_advisor_name"], "สมสอน ทดสอบ")

        updated = self.client.patch(
            f"/api/v1/reports/interventions/{case['id']}/",
            {"status": "under_follow_up", "follow_up_result": "นักศึกษาเข้าพบแล้ว"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["data"]["status"], "under_follow_up")

        history = self.client.get(
            f"/api/v1/reports/interventions/{case['id']}/history/"
        )
        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.data["data"]["rows"]), 2)
        self.assertEqual(
            history.data["data"]["rows"][0]["status"], "under_follow_up"
        )

        listed = self.client.get("/api/v1/reports/interventions/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data["data"]["rows"]), 1)

        self.assertEqual(
            AuditLog.objects.filter(action="intervention_create").count(), 1
        )
        self.assertEqual(
            AuditLog.objects.filter(action="intervention_update").count(), 1
        )

    def test_interventions_are_hidden_from_students_and_outsiders(self):
        from apps.accounts.models import User
        from apps.reports.models import StudentIntervention

        intervention = StudentIntervention.objects.create(
            student=self.student,
            risk_level="at_risk",
            status="identified",
            created_by=self.instructor_user,
        )

        self.auth_user(self.student_user, "Str0ngStud!Pass")
        self.assertEqual(
            self.client.get("/api/v1/reports/interventions/").status_code, 403
        )

        outsider = User.objects.create_user(
            "teacher6", "t6@x.ac.th", "Str0ngTeach!Pass", role="instructor"
        )
        self.auth_user(outsider, "Str0ngTeach!Pass")
        self.assertEqual(
            self.client.get("/api/v1/reports/interventions/").status_code, 200
        )
        self.assertEqual(len(self.client.get("/api/v1/reports/interventions/").data["data"]["rows"]), 0)
        self.assertEqual(
            self.client.get(
                f"/api/v1/reports/interventions/{intervention.pk}/"
            ).status_code,
            404,
        )



class ReportingPhase4Tests(BaseSamsTest):
    """Phase 4: role dashboards + risk/intervention aggregates."""

    # -- helpers ---------------------------------------------------------
    def _session(self, day=0, offering=None, instructor=None, status_value="closed"):
        from datetime import timedelta

        return AttendanceSession.objects.create(
            course_offering=offering or self.offering,
            instructor=instructor or self.instructor,
            session_date=timezone.localdate() - timedelta(days=day),
            check_in_start=timezone.now() - timedelta(minutes=60),
            check_in_end=timezone.now() - timedelta(minutes=40),
            status=status_value,
        )

    def _record(self, record_status, day=0, student=None, offering=None, session=None):
        session = session or self._session(day=day, offering=offering)
        return AttendanceRecord.objects.create(
            attendance_session=session,
            student=student or self.student,
            status=record_status,
        )

    def _mix(self, present=0, late=0, absent=0, excused=0, student=None, offering=None):
        day = 0
        for record_status, count in (
            ("present", present),
            ("late", late),
            ("absent", absent),
            ("excused", excused),
        ):
            for _ in range(count):
                day += 1
                self._record(
                    record_status, day=day, student=student, offering=offering
                )

    def _leave(self, student, start_day, end_day, status_value):
        from datetime import timedelta

        from apps.leaves.models import LeaveRequest

        return LeaveRequest.objects.create(
            student=student,
            leave_type="sick",
            start_date=timezone.localdate() - timedelta(days=start_day),
            end_date=timezone.localdate() - timedelta(days=end_day),
            reason="ทดสอบ",
            status=status_value,
        )

    def _new_student(self, code, program=None, group=None, year=1):
        from apps.accounts.models import User

        user = User.objects.create_user(
            code, f"{code}@x.ac.th", "Str0ngStud!Pass", role="student"
        )
        student = user.student_profile
        student.student_code = code
        student.first_name = "นักศึกษา"
        student.last_name = code
        student.program = program or self.program
        student.class_group = group or self.group
        student.academic_year_level = year
        student.save()
        return user, student

    def _new_instructor(self, code):
        from apps.accounts.models import User

        return User.objects.create_user(
            code, f"{code}@x.ac.th", "Str0ngTeach!Pass", role="instructor"
        )

    def _new_offering(self, code, instructor, group=None):
        from apps.academics.models import AcademicTerm
        from apps.courses.models import Course, CourseOffering, Enrollment

        term = AcademicTerm.objects.filter(pk=self.term.pk).first() or self.term
        course = Course.objects.create(course_code=code, course_name=f"วิชา {code}")
        offering = CourseOffering.objects.create(
            course=course,
            academic_term=term,
            instructor=instructor,
            class_group=group or self.group,
        )
        return course, offering, Enrollment

    def _assign_role(self, user, role_type, program=None, class_group=None):
        from apps.leaves.models import LeaveRoleAssignment

        return LeaveRoleAssignment.objects.create(
            user=user,
            role_type=role_type,
            program=program,
            class_group=class_group,
            is_active=True,
        )

    def _dashboard(self, user, password, path="role", params=None):
        self.auth_user(user, password)
        return self.client.get(f"/api/v1/reports/dashboard/{path}/", params or {})

    # -- executive dashboard --------------------------------------------
    def test_executive_dashboard_aggregates_institution_data(self):
        self._mix(present=3, absent=1)
        self._leave(self.student, start_day=10, end_day=9, status_value="approved")
        self._leave(
            self.student,
            start_day=8,
            end_day=8,
            status_value="pending_advisor_review",
        )

        response = self._dashboard(
            self.admin_user, "Str0ngAdmin!Pass", path="executive"
        )
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]

        self.assertTrue(data["viewer"]["institution_wide"])
        self.assertTrue(data["viewer"]["can_configure_rules"])
        self.assertEqual(data["scope"]["students"], 1)
        self.assertIn(
            self.program.program_name, data["scope"]["programs"]
        )

        attendance = data["attendance"]
        self.assertEqual(attendance["present"], 3)
        self.assertEqual(attendance["absent"], 1)
        self.assertEqual(attendance["records"], 4)
        self.assertEqual(attendance["sessions"], 4)
        self.assertEqual(attendance["attendance_rate"], 75.0)

        leaves = data["leaves"]
        self.assertEqual(leaves["total_days"], 2)
        self.assertEqual(leaves["sick_days"], 2)
        self.assertEqual(leaves["approved_requests"], 1)
        self.assertEqual(leaves["pending_requests"], 1)

        risk = data["risk"]
        self.assertEqual(risk["counts"]["at_risk"], 1)
        self.assertEqual(risk["attention_total"], 1)
        self.assertEqual(risk["attention"][0]["student_code"], "640001")
        self.assertEqual(risk["total_students"], 1)

        self.assertEqual(data["interventions"]["total"], 0)
        self.assertEqual(len(data["by_program"]), 1)
        self.assertEqual(data["by_program"][0]["attendance_rate"], 75.0)
        self.assertEqual(len(data["by_class_year"]), 1)
        self.assertEqual(data["by_class_year"][0]["class_year"], 1)
        self.assertTrue(data["monthly_trend"])

        institution = data["institution"]
        self.assertGreaterEqual(institution["students_total"], 1)
        self.assertGreaterEqual(institution["programs_total"], 1)
        self.assertGreaterEqual(institution["offerings_total"], 1)
        self.assertEqual(institution["sessions_total"], 4)

    def test_dashboard_ignores_open_and_cancelled_sessions(self):
        self._record("present", day=0)
        self._record("absent", day=1, session=self._session(day=1, status_value="open"))
        self._record(
            "absent", day=2, session=self._session(day=2, status_value="cancelled")
        )

        response = self._dashboard(self.admin_user, "Str0ngAdmin!Pass")
        data = response.data["data"]
        self.assertEqual(data["attendance"]["present"], 1)
        self.assertEqual(data["attendance"]["absent"], 0)
        self.assertEqual(data["attendance"]["sessions"], 1)

    def test_dashboard_risk_indicators_and_intervention_summary(self):
        from apps.reports.models import StudentIntervention

        self._mix(present=6, absent=4)
        StudentIntervention.objects.create(
            student=self.student,
            risk_level="high_risk",
            status="identified",
            created_by=self.instructor_user,
        )

        response = self._dashboard(
            self.instructor_user, "Str0ngTeach!Pass"
        )
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]

        risk = data["risk"]
        self.assertEqual(risk["counts"]["high_risk"], 1)
        self.assertEqual(risk["indicator_totals"]["consecutive_absence_students"], 1)
        self.assertEqual(risk["indicator_totals"]["frequent_absence_students"], 1)
        self.assertEqual(risk["indicator_totals"]["students_with_reasons"], 1)

        interventions = data["interventions"]
        self.assertEqual(interventions["total"], 1)
        self.assertEqual(interventions["open"], 1)
        self.assertEqual(interventions["status_counts"]["identified"], 1)
        self.assertEqual(interventions["recent"][0]["student_code"], "640001")

    # -- scoping ---------------------------------------------------------
    def test_instructor_dashboard_is_limited_to_own_offerings(self):
        self._mix(present=2, absent=0)

        outsider = self._new_instructor("teacher9")
        _course, other_offering, enrollment_model = self._new_offering(
            "OUT-101", outsider.instructor_profile
        )
        _user, other_student = self._new_student("649999")
        enrollment_model.objects.create(
            student=other_student, course_offering=other_offering
        )
        self._record(
            "absent", day=5, student=other_student, offering=other_offering
        )

        response = self._dashboard(
            self.instructor_user, "Str0ngTeach!Pass"
        )
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertEqual(data["scope"]["students"], 1)
        self.assertEqual(data["risk"]["total_students"], 1)
        self.assertEqual(data["risk"]["attention_total"], 0)
        codes = {row["course_code"] for row in data["by_course"]}
        self.assertEqual(codes, {"IN20-111"})

    def test_advisor_dashboard_is_limited_to_assigned_class_group(self):
        from apps.academics.models import ClassGroup, Program

        self._mix(present=2, absent=0)

        other_program = Program.objects.create(
            program_code="DIG", program_name="ดิจิทัล"
        )
        other_group = ClassGroup.objects.create(
            group_code="DIG-1",
            group_name="กลุ่มดิจิทัล 1",
            program=other_program,
            academic_year_level=1,
        )
        _user, other_student = self._new_student(
            "649998", program=other_program, group=other_group
        )
        _course, other_offering, enrollment_model = self._new_offering(
            "DIG-101", self.instructor, group=other_group
        )
        enrollment_model.objects.create(
            student=other_student, course_offering=other_offering
        )
        self._record(
            "absent", day=5, student=other_student, offering=other_offering
        )

        advisor = self._new_instructor("advisor1")
        self._assign_role(
            advisor,
            "advisor",
            program=self.program,
            class_group=self.group,
        )

        response = self._dashboard(advisor, "Str0ngTeach!Pass")
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertTrue(data["viewer"]["is_advisor"])
        self.assertFalse(data["viewer"]["institution_wide"])
        self.assertEqual(data["viewer"]["assignments"][0]["role_type"], "advisor")
        self.assertEqual(data["scope"]["students"], 1)
        self.assertEqual(data["risk"]["total_students"], 1)
        self.assertEqual(
            [row["student_code"] for row in data["risk"]["attention"]],
            [],
        )

    def test_program_head_dashboard_covers_program_students(self):
        from apps.academics.models import ClassGroup

        self._mix(present=2, absent=0)

        second_group = ClassGroup.objects.create(
            group_code="CSE-2",
            group_name="กลุ่ม 2",
            program=self.program,
            academic_year_level=1,
        )
        _user, second_student = self._new_student("649997", group=second_group)
        _course, second_offering, enrollment_model = self._new_offering(
            "CSE-202", self.instructor, group=second_group
        )
        enrollment_model.objects.create(
            student=second_student, course_offering=second_offering
        )
        self._record(
            "present", day=6, student=second_student, offering=second_offering
        )

        head = self._new_instructor("head1")
        self._assign_role(head, "program_head", program=self.program)

        response = self._dashboard(head, "Str0ngTeach!Pass")
        self.assertEqual(response.status_code, 200)
        data = response.data["data"]
        self.assertTrue(data["viewer"]["is_program_head"])
        self.assertFalse(data["viewer"]["is_advisor"])
        self.assertFalse(data["viewer"]["institution_wide"])
        self.assertEqual(data["scope"]["students"], 2)
        self.assertEqual(data["risk"]["total_students"], 2)
        self.assertEqual(data["attendance"]["present"], 3)

    # -- permissions -----------------------------------------------------
    def test_dashboard_permissions(self):
        self.auth_user(self.student_user, "Str0ngStud!Pass")
        self.assertEqual(
            self.client.get("/api/v1/reports/dashboard/role/").status_code, 403
        )
        self.assertEqual(
            self.client.get("/api/v1/reports/dashboard/executive/").status_code, 403
        )

        self.auth_user(self.instructor_user, "Str0ngTeach!Pass")
        self.assertEqual(
            self.client.get("/api/v1/reports/dashboard/role/").status_code, 200
        )
        self.assertEqual(
            self.client.get("/api/v1/reports/dashboard/executive/").status_code, 403
        )

        self.auth_user(self.admin_user, "Str0ngAdmin!Pass")
        self.assertEqual(
            self.client.get("/api/v1/reports/dashboard/executive/").status_code, 200
        )
