# Database & Domain Mapping (Phase 0)

## 1) ตาราง/โมเดลที่เกี่ยวข้อง (มีอยู่)

### accounts
- `User` — identity, `role` (admin/instructor/student)
- `StudentProfile` — หนึ่งต่อ user (student), FK ไป `Program`, `ClassGroup` (optional ในความหมาย business ขึ้นกับข้อมูล), `academic_year_level`, `status` (studying/graduated/withdrawn/leave_of_absence)
- `InstructorProfile` — หนึ่งต่อ user (instructor)

### academics
- `Program`
- `ClassGroup` — มี `academic_year_level`, สถานะ `is_active` (ตาม model)
- `AcademicTerm`

### leaves (โดเมนแยกตามข้อ 1)
- `LeaveRoleAssignment` — ผูก role/scope (ดู `services.py` และ model) สำหรับ workflow ใบลา
- `LeaveWorkflowConfig`, `LeaveWorkflowStep`, `LeaveWorkflowHistory` — ลำดับ/ประวัติขั้นตอน
- `LeaveRequest` / `LeaveCourse` / `LeaveCourseReview` / `LeaveAttachment` / `LeavePolicyConfig`

**นโยบาย:** Advisor Management **ไม่แก้ไข**โครงสร้างตาราง leaves ใน Phase 1–2 เพื่อ “ดึงที่ปรึกษาอัตโนมัติ” ยกเว้นจะมีการตกลงแยกเป็นงาน (และอาจเป็น Sync ภายหลัง)

## 2) โดเมนใหม่ที่เสนอ (ตามสเปก `docs/Advisor_Management.md`) — ยังไม่มีใน DB

ควรสร้างใน app ใหม่ เช่น `advisor_management` (ชื่อชั่วคราว รอ confirm ใน Phase 1):

- `AdvisorGroup`
  - ตัวอย่างฟิลด์แนวคิด: `program` (FK), `class_group` (FK, nullable ตามสเปก), `academic_year_level`, `academic_term` (nullable ขึ้นกับการใช้งาน), `group_name`, `status` ∈ **`active`, `inactive`, `archived`** (ข้อ 3)
  - ข้อห้าม: **ห้ามเพิ่มหรือโอนย้ายสมาชิกเข้ากลุ่มที่มีสถานะไม่ใช่ `active`** → enforce ใน service + ตรวจก่อน mutation
- `AdvisorGroupAdvisor`
  - `advisor_group`, `instructor` (FK ไป `InstructorProfile` หรือ `User` ตาม convention เดิมของโปรเจกต์ — ต้องชี้ให้ชัดใน Phase 1), `role_in_group` (`owner` | `co_advisor`)
  - กฎ: กลุ่มที่ `status != active` **ไม่อนุญาต**ให้เพิ่ม/เปลี่ยนแปลงความสัมพันธ์นี้ในทางที่เป็นการ “รับสมาชิกใหม่เข้า active workflow” ตามข้อห้ามของ group (ต้องเขียนกติกาให้ตรงทุกกรณี)
  - `Owner` สร้างอัตโนมัติเมื่อสร้างกลุ่ม (business rule)
- `AdvisorGroupMembership`
  - `advisor_group`, `student` (FK `StudentProfile`), `is_primary` (boolean)
  - **กฎข้อ 2 (บังคับในโดเมน advisor_management):** มีได้ **ไม่เกินหนึ่ง** active primary advisor group ต่อ student ในความหมายที่สเปกกำหนด → ใช้ **Partial Unique Index (Postgres)** เช่น unique เมื่อ `(student_id)` และ group มี `status='active'` และ membership เป็น `is_primary=true` (ต้องออกแบบ schema/สถานะให้ index อธิบายได้ชัด)
  - ห้ามโอนย้ายสมาชิก “เข้า” กลุ่มที่ `status != active`
- `AdvisorCounselingRecord` (ถ้าทำใน Phase 2 ตามความพร้อม)
- `AdvisorFollowupTask` (ถ้าทำใน Phase 2 ตามความพร้อม)

## 3) ข้อพึงระวังเรื่อง Integrity (ต้องทำใน Phase 1)

- Partial unique index สำหรับ primary active membership: ต้องระบุชัดว่า “primary หมายถึงอะไร” และความสัมพันธ์กับการเปลี่ยนสถานะ group (เช่น group ถูก archived → membership ยังอยู่ในประวัติหรือไม่) — **ตัดสินใจก่อน migrate**
- การ “ย้ายกลุ่ม” นักศึกษา: ต้องทำใน transaction และเคารพข้อห้ามเรื่อง group ที่ไม่ใช่ active
- Soft delete/history: เอกสารสเปกระบุห้ามลบประวัติการเป็นที่ปรึกษา → ใช้สถานะ/ended_at แทน delete จริงสำหรับความสัมพันธ์สำคัญ

## 4) Audit

- ใช้ `apps.audit.log_audit` เป็นหลัก
- แนะนำ resource types ชั่วคราว (ยืนยันใน Phase 1): `advisor_group`, `advisor_group_advisor`, `advisor_group_membership`, `advisor_counseling_record`, `advisor_followup_task`
- บันทึกการเปลี่ยน owner, เปลี่ยนสถานะ group, ย้ายสมาชิก, สร้าง/แก้ counseling/followup (ตามที่ implement)

## 5) ความสัมพันธ์กับข้อมูลอื่น (อ่านอย่างเดียวเป็นส่วนใหญ่)

- Student/Instructor ต้องเป็นบัญชี role ที่ถูกต้องและสถานะใช้งานได้ตามกฎธุรกิจ (เช่น instructor `INSTRUCTOR_STATUS_CHOICES`) — ตรวจใน service
- ข้อมูลเข้าเรียน/ใบลา: ดึงผ่าน query/join จากตารางเดิมด้วย `student_id` / enrollment context — **ไม่มี FK ผูกหนักข้ามโดเมนที่ไม่จำเป็น** เว้นเพื่อความสะดวกที่ไม่ทำลายกฎ
