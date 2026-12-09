# Advisor Management — ภาพรวมและขอบเขต (Phase 0)

> อัปเดตจากการสแกนโค้ดจริงใน repo (รอบ Phase 0). เอกสารนี้เป็นส่วนหนึ่งของชุด `docs/advisor-management/` เพื่อรองรับการพัฒนาโมดูล **Advisor Management** บน branch `Advisor_Management` (ห้าม commit/push/merge เข้า `main` จนกว่าจะมีคำสั่งชัดเจน)

## อ้างอิงหลัก

- สเปก/แนวคิดหลัก: `docs/Advisor_Management.md`
- งานนี้เป็นการ **ขยายโมดูลเดิม** ของ SAMS (ไม่สร้างแอปใหม่) โดย reuse สแต็กเดิม: Next.js + TypeScript + Tailwind + SweetAlert2 (ฝั่ง frontend), Django + DRF, Supabase Postgres (ตามสภาพแวดล้อมที่ใช้อยู่ในโปรเจกต์)

## ข้อตัดสินใจที่ยึด (จากผู้อนุมัติ Phase 0)

1. **ความสัมพันธ์กับ LeaveRoleAssignment:** แยกโดเมนออกจากกันชัดเจน (**ไม่แก้โครงสร้างใบลาเดิม**). ในอนาคตสามารถทำปุ่ม/ตัวเลือก **Sync** ข้อมูลอาจารย์ที่ปรึกษาไปยังระบบใบลาได้เพื่อลดงานซ้ำซ้อน (เป็นงานที่ **ไม่ทำใน Phase 0–2** เว้นจะระบุชัด).
2. **กฎ One active primary advisor group per student (ในโดเมน advisor_management):** บังคับใช้ **เฉพาะ** ใน `advisor_management`. ใช้ **Partial Unique Index** ใน Postgres คุมสถานะ `active` + `primary` (รายละเอียด schema ระบุใน `02-database-and-domain.md`).
3. **สถานะ Group:** ใช้ **3 สถานะ**: `active` / `inactive` / `archived`. **ห้ามเพิ่มหรือโอนย้ายสมาชิกเข้ากลุ่มที่มีสถานะไม่ใช่ `active`** (ตรวจใน service layer + DB constraint ที่เหมาะสมเท่าที่ทำได้).
4. **Notification:** **ตรวจสอบจากโค้ดใน repo ก่อน** — หากยังไม่มี service จริง ให้ทำเป็น **interface/hooks เตรียมไว้ก่อน** แล้วค่อยเชื่อมจริงใน **Phase 3**.

## สิ่งที่มีอยู่แล้ว (Reuse — ห้ามสร้างซ้ำ)

| หมวด | มีในโค้ด (ตัวอย่าง) | หมายเหตุสำหรับ Advisor |
|------|---------------------|-------------------------|
| Auth / User roles | `backend/apps/accounts/models.py` (`User`, roles admin/instructor/student) | ใช้สิทธิ์/role เดิมเป็นพื้นฐาน |
| Student profile | `StudentProfile` (program, class_group, academic_year_level, status) | Advisor ผูกกับนักศึกษาผ่านข้อมูลนี้ |
| Instructor profile | `InstructorProfile` | ผู้เป็นอาจารย์ที่ปรึกษาในกลุ่ม |
| Academic structure | `backend/apps/academics/*` (Program, ClassGroup, AcademicTerm) | ผูกกลุ่มที่ปรึกษากับภาคเรียน/หลักสูตร/กลุ่มเรียนตามความจำเป็น (ระบุใน Phase 1) |
| Courses / offerings / enrollments / schedules | `apps/courses`, `apps/schedules` | Reference เท่านั้น |
| Attendance (read) | `apps/attendance/*` | **ห้ามคำนวณซ้ำ** — ใช้ข้อมูล/summary ที่ระบบมีอยู่หรืออ่านผ่าน API/logic เดิมที่เหมาะสม |
| Leaves (core + workflow + policy) | `apps/leaves/*` (models, services, views) | มี `LeaveRoleAssignment`, workflow, policy ครบในระดับ core; **โดเมนแยกจาก Advisor** ตามข้อ 1 |
| Audit | `apps/audit/*` (append-only, `log_audit`) | ต่อยอดการบันทึกเหตุการณ์สำคัญของ Advisor (ควรกำหนด action/resource_type ให้ชัด) |
| Frontend shell & patterns | `frontend/components/AppShell.tsx`, `pageDefs.tsx`, `CrudPage.tsx`, SweetAlert2 (`lib/swal.ts`) | เพิ่มเมนู/หน้าใหม่ตาม role patterns เดิม |
| Reports/Dashboard patterns | `apps/reports`, `apps/dashboard`, components `ReportPanel`, `InterventionPanel` ฯลฯ | อ้างอิง pattern UI/report เท่านั้น |

## สิ่งที่ยังไม่พบในโค้ดปัจจุบัน (New / ยังไม่พร้อม — ตามสแกน Phase 0)

- Django app แยกสำหรับ Advisor (เช่น `advisor_management`) — **ยังไม่มี**
- โมเดล `AdvisorGroup`, `AdvisorGroupAdvisor`, `AdvisorGroupMembership`, `AdvisorCounselingRecord`, `AdvisorFollowupTask` (ตามสเปก) — **ยังไม่มี**
- API prefix เช่น `/api/advisor/...`, `/api/student/my-advisor/` ใน routing ที่สแกนแล้ว — **ยังไม่มี**
- Frontend routes หลักตามสเปก เช่น `/advisor/dashboard`, `/advisor/groups`, `/advisor/students/[id]` ในโครง `frontend/app` ที่มีอยู่ — **ยังไม่มี** (ต้องสร้างใน Phase ตามลำดับ)
- **Notification service/app** ชัดเจนใน `backend/apps/` (ไม่พบโฟลเดอร์ `notifications` จากการสำรวจ) — **ยังไม่พร้อม** → ใช้ interface/hooks เท่านั้นในช่วงแรก (ข้อ 4)

## ฟังก์ชันที่ “ข้าม” ในแผนนี้ (ไม่ทำซ้ำ / ไม่ทำเลยในรอบ)

- สร้างระบบ auth/user ใหม่
- สร้าง/แก้โครงสร้าง Attendance engine หลัก หรือคำนวณสรุปซ้ำจาก raw โดยไม่จำเป็น
- แก้โครงสร้าง Leave workflow/role/policy **เดิม** เพื่อ “ผูก Advisor” (ตามข้อ 1) — ทำได้เฉพาะการ **ออกแบบ Sync** ในเอกสาร/Phase ถัดไป ไม่ implement ภายใน Phase 1–2 โดยไม่ตกลงเพิ่ม
- AI features (ตาม `docs/Advisor_Management.md` ส่วนที่ระบุ) — **ข้าม**
- Notification end-to-end ถ้าไม่มี service จริง — **ข้ามการ implement จริง** ใน Phase 3, ทำเฉพาะ interface/hooks

## ขอบเขตนอกเหนือ (ต้องชี้แจงผู้ใช้ก่อนลงมือ)

- การ “เชื่อม” คิว/สิทธิ์ใบลาของอาจารย์ที่ปรึกษากับ `LeaveRoleAssignment` เดิม: **ไม่ทำอัตโนมัติใน Phase 1–2**; อนาคตอาจมี Sync แบบเลือกทำ (manual/action)
- การเปิดเผยข้อมูล counseling ในรายงานสรุป: ต้องปฏิบัติตามนโยบายความลับ — ออกแบบให้จำกัดสิทธิ์และ redact ตามความเหมาะสม (รายละเอียดใน Phase 2/4)

## ผลลัพธ์ที่คาดหวังของชุดเอกสารนี้

- ทีมเข้าใจว่า “อะไรมีแล้ว / อะไรใหม่ / อะไร defer”
- มีแผน Phase 0–4 ที่เชื่อมกับโค้ดจริง และมี checklist ก่อนเขียนโค้ดหนัก
