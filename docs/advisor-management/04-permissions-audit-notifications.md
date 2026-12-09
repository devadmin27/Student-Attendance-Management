# Permissions, Audit, Notifications (Phase 0)

## 1) Permissions (แนวคิด)

### Roles พื้นฐาน (มีอยู่)
- `admin`: ผู้ดูแลระบบ
- `instructor`: อาจารย์ผู้สอน (มี `InstructorProfile`)
- `student`: นักศึกษา (มี `StudentProfile`)

### กฎแนะนำสำหรับ Advisor Management
- **Admin**
  - CRUD กลุ่มที่ปรึกษา, มอบหมาย owner/co-advisor, จัดการสมาชิกตามนโยบาย (ภายใต้ข้อห้าม group status)
- **Instructor (Owner / Co-advisor)**
  - เข้าถึงได้เฉพาะ: กลุ่มที่ตนเป็น owner หรือ co-advisor, นักศึกษาในกลุ่มเหล่านั้น
  - การแก้ counseling/followup: กำหนดตามนโยบาย (เช่น owner+co-advisor เท่ากัน หรือแยก) — **ตัดสินใจก่อน Phase 2**
- **Student**
  - อ่านได้เฉพาะ “ข้อมูลที่ปรึกษาของตนเอง” ผ่าน endpoint เฉพาะ (Phase 3)

### Implementation notes
- ใช้ `rest_framework.permissions` + custom classes (เช่น `IsAdvisorGroupMemberInstructor`, `IsAdminOrAdvisorScoped`) แบบเดียวกับแนวทางในโปรเจกต์
- ตรวจสอบ object-level ใน `get_queryset` / `get_object` เสมอ (ป้องกัน IDOR)
- ห้าม rely บนการซ่อนเมนูฝั่ง frontend เพียงอย่างเดียว

## 2) Audit

### ของมีอยู่
- `apps.audit.models.AuditLog` (append-only) + `log_audit()` helper บันทึก `actor`, `action`, `resource_type`, `resource_id`, `metadata` (sanitize keys ที่อ่อนไหว), `ip`, `user_agent`

### แนวทางสำหรับ Advisor (เสนอ)
- Log เหตุการณ์สำคัญ เช่น:
  - สร้าง/แก้ไข/เปลี่ยนสถานะ `advisor_group`
  - เพิ่ม/ลบ/เปลี่ยน role ของ advisor ในกลุ่ม
  - เพิ่ม/ย้าย/ลบสมาชิก (หรือ end membership) ตามนโยบายที่กำหนด
  - สร้าง/แก้ไข counseling record, followup task (Phase 2)
- ใช้ `action` naming สั้น ชัด เช่น `advisor_group.created`, `advisor_group.status_changed`, `advisor_membership.moved`
- `metadata` เก็บข้อมูล context ที่จำเป็น (old/new status, group id, student id แบบไม่เกินจำเป็น) — **ไม่เก็บ token/password/QR**

### ข้อจำกัด
- ถ้าอนาคตต้องการรายงาน audit เฉพาะโดเมน สามารถ filter ด้วย `resource_type` ได้

## 3) Notification (ข้อ 4)

### สถานะจากการสแกน Phase 0
- **ยังไม่พบ** Django app `notifications` ใน `backend/apps/` (ตามการสำรวจครั้งแรก). อาจยังไม่มีระบบ notification กลางแบบในแอป หรืออาจอยู่ในรูปแบบอื่น — ต้องยืนยันซ้ำก่อน Phase 3 จริง (ค้นหา keyword: `notification`, `send_mail`, `channels`, `firebase`, ฯลฯ ถ้าจำเป็น)

### แนวทางถ้ายังไม่มี service จริง
- กำหนด **interface/hooks** ในโค้ด (เช่น `advisor_management/notifications.py` หรือ service layer) ที่มีฟังก์ชันเช่น:
  - `notify_advisor_assigned(...)`
  - `notify_followup_due(...)` (ถ้ามี followup)
- ระยะแรก implement เป็น **no-op** หรือ log ผ่าน audit/structured log เท่านั้น พร้อม TODO ชัดเจน
- เชื่อมต่อ provider จริงใน **Phase 3** เมื่อยืนยันสถาปัตยกรรม (email/in-app/push ตามระบบที่มี)

### สิ่งที่ห้ามทำ
- อย่าสร้างระบบ notification ซ้อนแบบถาวรโดยไม่สอดคล้องกับระบบหลักของโปรเจกต์ถ้ามีในอนาคต (ให้รอการตัดสินใจสถาปัตยกรรม)
