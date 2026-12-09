# Repo Inventory (สแกนจริง — Phase 0)

เอกสารสรุป “ของมีอยู่” จากการสำรวจไฟล์/โครงสร้างใน repository เพื่อใช้วางแผน Advisor Management

## 1) Backend — Django apps (`backend/apps/`)

มีไดเรกทอรี/แอปที่เกี่ยวข้องโดยตรงกับสเปก Advisor:

| App | บทบาทหลัก (สั้น) | ไฟล์สำคัญที่เห็น |
|-----|-------------------|------------------|
| `accounts` | ผู้ใช้, role, โปรไฟล์นักศึกษา/อาจารย์, auth settings/Keycloak | `models.py`, `views.py`, `views_auth*.py`, `serializers*.py`, migrations |
| `academics` | Program, ClassGroup, AcademicTerm | `models.py`, `views.py`, `serializers.py` |
| `courses` | Course, CourseOffering, Enrollment | ตามโครงโปรเจกต์มาตรฐาน |
| `schedules` | ตารางเรียน | ตามโครงโปรเจกต์มาตรฐาน |
| `attendance` | Attendance sessions/records ฯลฯ (engine หลัก) | `models.py`, `services.py`, `views.py` |
| `leaves` | ใบลา, workflow, policy, role assignment | `models.py`, `services.py`, `views.py`, `urls.py`, migrations |
| `audit` | AuditLog append-only + `log_audit` | `models.py`, `views.py`, `urls.py` |
| `dashboard` | Dashboard APIs | ตามโครงโปรเจกต์ |
| `reports` | รายงาน | ตามโครงโปรเจกต์ |
| `interventions` (ถ้ามี) | การจัดการเคสช่วยเหลือ | พบใน frontend menu เป็นหน้า `interventions` (admin/instructor) — ตรวจสอบ backend app จริงใน repo |

**ยังไม่พบ:** `backend/apps/notifications` (จากการ `Get-ChildItem` ครั้งแรก). ต้องยืนยันอีกครั้งก่อน implement จริง (อาจมีชื่ออื่นหรืออยู่ที่ integration ภายนอก).

## 2) Backend — โมเดลที่เกี่ยวข้องโดยตรง

- **accounts.models:** `User` (UUID, role choices), `StudentProfile` (status, `academic_year_level`, FK `program`, `class_group`), `InstructorProfile`, `ExternalIdentity` ฯลฯ
- **academics.models:** `Program` (degree level, codes), `ClassGroup` (program, academic_year_level, `class_code`, status), `AcademicTerm`
- **leaves.models (ย่อ):** `LeaveRequest`, `LeaveAttachment`, `LeaveCourse`, `LeaveCourseReview`, `LeavePolicyConfig`, `LeaveRoleAssignment`, `LeaveWorkflowConfig`, `LeaveWorkflowStep`, `LeaveWorkflowHistory`
- **audit.models:** `AuditLog`, helper `log_audit`

## 3) Frontend — โครง `frontend/app` (ที่สแกน)

- `app/admin/*` มีหน้า เช่น: `dashboard`, `students`, `instructors`, `programs`, `class-groups`, `academic-terms`, `courses`, `course-offerings`, `enrollments`, `schedules`, `attendance-sessions`, `attendance-records`, `leaves`, `leave-roles`, `leave-workflow`, `reports`, `risk`, `interventions`, `users`, `audit-logs`, `settings/auth`
- `app/instructor/*`: `dashboard`, `courses`, `schedule`, `course-offerings`, `enrollments`, `schedules`, `attendance`, `reports`, `risk`, `interventions`, `leaves` (และ subpaths)
- `app/student/*`: `dashboard`, `courses`, `schedule`, `scan`, `history`, `leaves/*`, `profile`
- `app/approvals/*` (root level ตาม tree ที่เห็น) — คิวพิจารณา (ใช้ร่วมกับ role ตาม AppShell)
- ไม่มีเส้นทางที่ชัดเจนสำหรับ `advisor/*` หรือ `student/my-advisor` จากการสแกนชื่อโฟลเดอร์นี้

## 4) Frontend — คอมโพเนนต์/เมนูหลัก

- `components/AppShell.tsx`: เมนูแบ่งตาม role (ADMIN_MENU, INSTRUCTOR_MENU, STUDENT_MENU), `isActive`, localStorage เปิด/ปิด section, badge `leave-inbox` จาก `/leave-approvals/` (page_size=1 แล้วอ่าน `pagination.count`)
- `components/pageDefs.tsx`: defs/forms สำหรับ offering/enrollment/schedule (reuse pattern)
- คอมโพเนนต์ที่เกี่ยวข้องกับรายงาน/เคส: `ReportPanel.tsx`, `RiskPanel.tsx`, `InterventionPanel.tsx`, `ReportDrilldown.tsx` เป็นต้น

## 5) API patterns (สังเกตจากโค้ดที่อ่าน)

- Backend ใช้ DRF + `DefaultRouter` ในหลายแอป (ตัวอย่าง `leaves.urls` มี `leave-requests`, `leave-courses`, `leave-approvals`, `leave-role-assignments`, `leave-workflow-configs` พร้อม routes เสริม)
- Frontend ใช้ `samsRequest` / `lib/api.ts` (ตามการ import ใน `AppShell`, `pageDefs`) — การเพิ่ม endpoint Advisor ควรทำตาม convention เดิมของโปรเจกต์

## 6) สิ่งที่ต้องตรวจเพิ่มใน Phase 0 (ทำต่อถ้าจำเป็นก่อนเริ่ม Phase 1)

- รายละเอียด URL prefixes รวมของทุก `urls.py` (รวม root `config/urls` ถ้ามี) เพื่อยืนยัน namespace
- Backend app `interventions` (models/views/serializers) ว่ามีอยู่จริงและเชื่อมกับเมนูหรือไม่
- สถานะ Notification จริงใน codebase (ค้นหาคำว่า `notification`, `Notification`, `celery`, `tasks` ที่เกี่ยวข้อง) — เพื่อยืนยันข้อ 4
