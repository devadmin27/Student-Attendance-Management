# Phase Plan & Decisions Log (Phase 0 output)

## 1) สรุป Phase (อิง `docs/Advisor_Management.md` + ข้อตกลง)

### Phase 0 — Discovery & Documentation (งานนี้)
- **สถานะ:** กำลังสรุปผล (มีเอกสารใน `docs/advisor-management/` แล้ว)
- **ส่งมอบขั้นต่ำ:**
  - ภาพรวม/ขอบเขต (นี้)
  - Repo inventory
  - Database/domain mapping + ข้อควรตัดสินใจก่อน migrate
  - API/frontend plan
  - Permissions/audit/notifications
  - Implementation checklist + definition of done ต่อ phase

### Phase 1 — Core Advisor Management (Backend + DB หลัก)
- สร้าง app `advisor_management` (รอ confirm ชื่อ)
- โมเดล: `AdvisorGroup`, `AdvisorGroupAdvisor`, `AdvisorGroupMembership` (+ indexes/constraints ตามข้อ 2,3)
- Service layer: enforce กฎ group status, owner auto-assign, ย้ายสมาชิกใน transaction, ห้ามลบประวัติที่ต้องเก็บ
- API + serializers + permissions เริ่มต้น
- Tests: model constraints, permissions, business rules หลัก
- **ข้าม/Defer:** counseling/followup เต็ม, notification จริง, UI หนักนอกเหนือจำเป็นสำหรับทดสอบ

### Phase 2 — Advisor Operations
- Dashboard/summary API สำหรับ advisor (scoped)
- Student advisee profile view (aggregate จาก attendance/leaves ที่มีอยู่ — **อ่านอย่างเดียว**, ห้ามคำนวณซ้ำผิดหลัก)
- Counseling records + follow-up tasks **ถ้าพร้อม schema + นโยบาย**; ไม่พร้อมให้ **defer** และบันทึกใน docs
- Integration กับหน้า instructor/admin ตามที่ตกลง UX

### Phase 3 — Student & Notifications
- Student endpoint/UI “ที่ปรึกษาของฉัน” (IDOR test จำเป็น)
- Notification: ใช้ interface/hooks; เชื่อม provider จริง **เฉพาะเมื่อมี service ยืนยันแล้ว**

### Phase 4 — Reports, QA, Hardening
- รายงาน/สรุปตามสิทธิ์ (ไม่เปิดเผย counseling ใน aggregate โดยไม่มีสิทธิ์)
- Regression, security review, เอกสาร `testing-report`, `deployment-and-rollback` (ตามสเปกเอกสารหลัก)

## 2) Decisions (ล็อกจากผู้อนุมัติ)

| # | ประเด็น | การตัดสินใจ |
|---|--------|-------------|
| D1 | ความสัมพันธ์กับ LeaveRoleAssignment | แยกโดเมน; ไม่แก้โครงสร้างใบลาเดิม; อนาคตอาจมี **Sync** แบบเลือกทำ (ไม่ทำใน Phase 1–2 โดยไม่มีการตกลงเพิ่ม) |
| D2 | One active primary advisor group per student | บังคับใน `advisor_management` ด้วย **Partial Unique Index (Postgres)** สำหรับ active + primary |
| D3 | สถานะ Group | `active` / `inactive` / `archived`; **ห้ามเพิ่มหรือโอนย้ายสมาชิกเข้ากลุ่มที่ไม่ใช่ `active`** |
| D4 | Notification | ตรวจสอบ repo ก่อน; ถ้าไม่มี service จริงทำ **interface/hooks** ก่อน เชื่อม Phase 3 |

## 3) Definition of Done (ตัวอย่างสั้น)

- **Phase 0:** เอกสารใน `docs/advisor-management/` ครบตามไฟล์ที่สร้าง + ข้อ D1–D4 ปรากฏชัด + รายการ defer ชัด
- **Phase 1:** migrations ผ่าน, กฎ business ครอบคลุม tests สำคัญ, API มี permission tests ขั้นต้น, ไม่มีการแก้ attendance/leaves core ตามที่ห้าม
- **ทุก phase:** ไม่ commit/push/merge เข้า `main` จนกว่าจะมีคำสั่ง

## 4) Risks / Open Questions (ต้องปิดก่อนหรือระหว่าง Phase 1)

1. ชื่อ app และ URL prefix สุดท้าย (`advisor_management` vs อื่น, `/api/advisor/...` vs `/api/advisor-management/...`)
2. ความสัมพันธ์ FK ของ `AdvisorGroupAdvisor`/`Membership` ไปยัง `InstructorProfile` หรือ `User` (ให้สอดคล้องโค้ดเดิมและ permission)
3. นิยาม “primary” และพฤติกรรมเมื่อ group เปลี่ยนเป็น `inactive`/`archived` ต่อ unique constraint และประวัติ
4. UX เมนู admin/instructor วางตำแหน่งไหนใน `AppShell`
5. มี `notifications` service จริงหรือไม่ (ยืนยันซ้ำด้วยคำสั่งค้นหาใน repo)

## 5) Suggested next command (สำหรับผู้ใช้)

- ถ้าตกลง Phase 0 แล้ว: เริ่ม **Phase 1** โดยสร้าง app และโมเดล (ผมจะร่าง design รายละเอียดก่อนเขียน migration ถ้าคุณต้องการ)
- หากต้องการ ผมสามารถเพิ่มไฟล์ `docs/advisor-management/README.md` สรุปดัชนีเอกสารได้อีกไฟล์หนึ่ง (ไม่บังคับ)
