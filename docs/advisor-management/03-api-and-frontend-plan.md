# API & Frontend Plan (Phase 0)

## 1) แนวทาง API (เสนอ — ยืนยันใน Phase 1 ตอนออกแบบจริง)

- วางใน app ใหม่ `advisor_management` พร้อม prefix ชัดเจน เช่น:
  - `/api/advisor-management/...` หรือ `/api/advisor/...` (ต้องเลือกให้สอดคล้องกับ convention `config/urls` และความชอบทีม — **ตัดสินใจก่อน implement**)
- ตัวอย่างกลุ่ม endpoint ตามสเปก (ปรับชื่อ field ให้ตรง serializer/FE):
  - Groups: list/create/retrieve/update (status transitions แยก action ชัดเจน)
  - Advisors in group: add/remove/change role (owner rules)
  - Members: add/move/remove (respect group status + primary rule)
  - Advisor dashboard/summary: scoped ตามผู้ใช้ที่เป็น advisor (owner/co-advisor)
  - Student profile view for advisor: `GET` แบบรวมข้อมูลจากหลายแหล่ง (read-only aggregation) — **ห้ามคำนวณ attendance ซ้ำ**
  - Counseling/followup: เฉพาะ Phase 2+ และต้องมี permission ชัดเจน

### สิทธิ์ (แนวคิด)
- Admin: จัดการกลุ่ม/มอบหมายได้ตามนโยบายที่กำหนด
- Instructor (owner/co-advisor): เห็นและดำเนินการได้เฉพาะกลุ่ม/นักศึกษาที่รับผิดชอบ (resource-scoped)
- Student: เฉพาะ endpoint ที่จำเป็น เช่น “ที่ปรึกษาของฉัน” (Phase 3) — ห้าม leak ข้อมูลนักศึกษาคนอื่น

ใช้ `common.permissions` เป็นฐาน + custom permission classes ต่อ resource

## 2) Frontend routes (เสนอ — ยังไม่มีในโค้ด)

### Admin (ตัวอย่าง)
- อาจเพิ่มภายใต้ `frontend/app/admin/*` เช่น:
  - `/admin/advisor-groups` (list/manage)
  - รายละเอียดกลุ่ม `/admin/advisor-groups/[id]`
- เมนู: เพิ่มใน `AppShell.tsx` ภายใต้ section ที่เหมาะสม (เช่น “การเรียนการสอน” หรือ section ใหม่ “ที่ปรึกษา”) — **ต้องตัดสินใจ UX กับผู้ใช้**

### Instructor
- ตัวเลือก A: เพิ่มกลุ่มเมนู “ที่ปรึกษา” ใน `INSTRUCTOR_MENU` พร้อมหน้า เช่น:
  - `/instructor/advisor/dashboard`
  - `/instructor/advisor/groups`
  - `/instructor/advisor/students/[id]`
- ตัวเลือก B: ถ้ายังเน้นเฉพาะมุมมอง “ของฉัน” อาจเริ่มจาก dashboard + รายชื่อนักศึกษาที่ดูแล

**แนะนำ Phase แรก:** ทำให้ instructor เห็น dashboard/รายชื่อจาก API ที่ปลอดภัยก่อน แล้วค่อยเพิ่มหน้าเต็ม

### Student
- Phase 3: เช่น `/student/advisor` หรือการ์ดใน `/student/dashboard` + หน้า detail เล็กน้อย — ขึ้นกับดีไซน์ที่มีอยู่
- API: `GET /api/.../student/my-advisor/` (ชื่อ path สุดท้ายต้องสอดคล้อง backend)

## 3) UI patterns ที่ควร reuse

- ตาราง/ฟอร์ม: รูปแบบใกล้เคียง `CrudPage`, `DataTable`, `pageDefs` pattern
- การยืนยัน/แจ้งเตือน: `sweetalert2` ผ่าน `lib/swal.ts` (`alertSuccess`, `alertError`, `confirmAction`, …)
- โหลด options: `lib/options.ts` (ถ้ามี endpoint options สำหรับ instructor/student/group)
- การดึงข้อมูล: `samsRequest` + จัดการ error ตาม convention เดิม

## 4) สิ่งที่ “ยังไม่พร้อม” ฝั่ง Frontend ใน repo ปัจจุบัน

- ยังไม่มีหน้า/route advisor ใด ๆ — ต้องสร้างทั้งโฟลเดอร์และเชื่อมเมนู
- ยังไม่พบ notification UI center กลางที่ครบถ้วนในโค้ดที่สแกน (อาจมีบางส่วน) — จึงไม่ทำ notification UI end-to-end ใน Phase 3 เว้นยืนยันแล้ว

## 5) Mapping กับสเปก `docs/Advisor_Management.md` (ส่วนที่ต้องระวัง)

- หัวข้อ “Student Self-Service Portal” (ส่วน 8): ต้องตรวจสอบสิทธิ์และว่า student เห็นได้เฉพาะข้อมูลของตนเองเท่านั้น (IDOR)
- หัวข้อ “Advisor Dashboard” / “Student Profile”: ให้ดึง attendance/leave จากแหล่งเดิม ห้าม duplicate calculation logic แบบซ้ำซ้อนโดยไม่จำเป็น
