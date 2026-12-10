# 07 — UAT Checklist (Advisor Management, Phase 4)

เอกสารนี้ใช้สำหรับตรวจรับ (UAT) รอบ Phase 4 (Executive Summary + การทดสอบ/Hardening) บน branch `Advisor_Management`

> หมายเหตุ: ยังไม่ commit/push/merge เข้า `main` จนกว่าจะสั่ง

## ขอบเขตที่ทดสอบ

- Admin: ดู Executive Summary บนหน้า `frontend/app/admin/advisor-groups/page.tsx`
- API: `GET /api/v1/advisor-management/executive-summary/` (สิทธิ์ admin เท่านั้น)
- Flow ที่มีอยู่เดิม (Regression focus): `advisor_management`, `accounts`, `reports`, `leaves`, `attendance` (ตาม scope การทดสอบ)

## บทบาทผู้ทดสอบ

- Admin
- Instructor (Advisor)
- Student (ควรถูกปฏิเสธการเข้าถึง API ฝั่ง advisor ที่ไม่อนุญาต)

## Checklist

### A. Authentication / Authorization

- [ ] ไม่ได้ล็อกอิน → เรียก `/api/v1/advisor-management/executive-summary/` ได้ `401`
- [ ] ล็อกอินเป็น `student` → ได้ `403`
- [ ] ล็อกอินเป็น `instructor` → ได้ `403`
- [ ] ล็อกอินเป็น `admin` → ได้ `200` และมีโครงสร้าง JSON ตามที่กำหนด

### B. Executive Summary (Admin UI)

หน้า: `/admin/advisor-groups`

- [ ] โหลดหน้าโดย admin แล้วเห็นบล็อก “ภาพรวมผู้บริหาร (Executive Summary)”
- [ ] แสดง `groups_by_status` (active/inactive/archived) เป็นตัวเลข
- [ ] แสดง `advisee_grouping.students_with_primary_active_membership`
- [ ] แสดง `advisee_grouping.studying_without_active_membership` (นับเฉพาะนักศึกษาสถานะ `studying` ที่ไม่มี active membership ตามนิยามที่ล็อก)
- [ ] แสดง `risk_overview` อย่างน้อย `normal/monitoring/at_risk/high_risk`
- [ ] กรณี API error → มีข้อความแจ้งเตือน (alert) ตามพฤติกรรมเดิมของหน้า

### C. Advisor Management (Regression เชิงฟังก์ชันย่อ)

- [ ] Admin เปิดรายการกลุ่มที่ปรึกษาได้ (หน้าเดิม)
- [ ] Instructor ที่มีสิทธิ์เข้าเมนู/หน้า advisor ตามเดิมยังใช้งานได้ (dashboard/groups/students ตามที่มีอยู่)
- [ ] Student ไม่สามารถเข้าถึง endpoint ฝั่ง advisor management ที่เดิมถูกห้ามได้ (เช่น `/me/*`, `groups/*` ตามกติกา)

### D. ข้อมูล/ความปลอดภัย

- [ ] Executive Summary **ไม่แสดงข้อมูลรายบุคคลที่อ่อนไหว** (เฉพาะตัวเลขสรุป)
- [ ] ไม่มีการเปิดเผย student list รายชื่อใน response ของ executive summary (เฉพาะ aggregates)

## ผลการทดสอบ (กรอกตอน UAT)

- ผู้ทดสอบ: _______________
- วันที่: _______________
- สภาพแวดล้อม (branch/commit/env): _______________
- สรุปผล: ผ่าน / ไม่ผ่าน (ระบุรายการที่ไม่ผ่าน): _______________
