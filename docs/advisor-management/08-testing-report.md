# 08 — Testing Report (Advisor Management, Phase 4)

- Branch: `Advisor_Management`
- วันที่ทดสอบ: 2026-12-10
- ผู้ทดสอบ/ผู้รัน: (ระบุผู้ดำเนินการ)
- สภาพแวดล้อม: Windows / Python 3.15 (ตามที่รันในเครื่องทดสอบ) / โปรเจกต์ Django (SAMS), PostgreSQL (test DB)

> หมายเหตุ: เอกสารนี้บันทึกผลที่รันจริงในรอบ Phase 4; ยังไม่ commit/push/merge เข้า `main` จนกว่าจะสั่ง

## 1) คำสั่งที่รัน (Backend)

### 1.1 Advisor Management tests (ผ่าน)

```bash
cd backend
python manage.py test apps.advisor_management.tests -v 2
```

**ผล:** `Ran 21 tests in 90.239s — OK` (รวมเคส `test_executive_summary_requires_admin`, `test_executive_summary_admin_ok_shape`)

### 1.2 Regression scope (ครบถ้วนตามที่ขอ — ผ่าน)

คำสั่งที่รัน (หลังแก้ปัญหา test DB ด้วย `--keepdb`):

```bash
cd backend
python manage.py test apps.advisor_management apps.accounts apps.reports apps.leaves apps.attendance --keepdb -v 2
```

**ผล:** `Found 242 test(s).` → `Ran 242 tests in 827.495s — OK` (Preserving test database สำหรับ alias `default`)

หมายเหตุ: รอบก่อนหน้าเคยพยายามรันแบบไม่ใช้ `--keepdb` แล้วติดปัญหา `test_postgres` already exists / มี session อื่นค้าง ทำให้ teardown/setup ไม่สมบูรณ์ — การใช้ `--keepdb` ช่วยให้รัน regression ชุดนี้จบและผ่านทั้งหมดในรอบนี้

### 1.3 Frontend (ผ่านในรอบ implement Phase 4)

- `cd frontend; npx tsc --noEmit` — ผ่าน
- `cd frontend; npm run build` — ผ่าน (รวมหน้า `admin/advisor-groups` และ route อื่น ๆ ตาม build output ที่บันทึกไว้)

## 2) Security & Permission Audit (Advisor Management API)

บันทึกจากการทดสอบอัตโนมัติ (`apps.advisor_management.tests`) + การตรวจโค้ด route/view ที่เกี่ยวข้อง:

| Endpoint (ตัวอย่าง) | Method | Role/สถานะ | Expected | Actual (จาก tests/โค้ด) |
|---|---|---|---|---|
| `/api/v1/advisor-management/executive-summary/` | GET | ไม่ auth | 401 | 401 (test: `test_executive_summary_requires_admin`) |
| `/api/v1/advisor-management/executive-summary/` | GET | instructor | 403 | 403 |
| `/api/v1/advisor-management/executive-summary/` | GET | student | 403 | 403 |
| `/api/v1/advisor-management/executive-summary/` | GET | admin | 200 + payload aggregates | 200 พร้อม key หลัก (`groups_by_status`, `advisee_grouping`, `risk_overview`, `generated_at`) |
| `/api/v1/advisor-management/groups/` | GET | student | 401/403 | 403 (test เดิม) |
| `/api/v1/advisor-management/me/dashboard/summary/` | GET | student | 401/403 | 403 (test เดิม) |
| `/api/v1/advisor-management/me/students/<id>/profile/` | GET | instructor ผู้อื่นที่ไม่ใช่ที่ปรึกษา | 403 | 403 (test เดิม) |

**หมายเหตุ:** รายละเอียด UAT เชิงลึกเพิ่มเติมอยู่ใน `07-uat-checklist.md`

## 3) สรุปปัญหา / Risk

- ไม่มี regression failure จากชุดเทสต์ 242 เคสของ `advisor_management, accounts, reports, leaves, attendance` ในรอบที่รันด้วย `--keepdb` (ผล OK)
- หากรันซ้ำในสภาพแวดล้อมอื่น อาจต้องจัดการ test DB ค้าง/สิทธิ์ PostgreSQL ให้พร้อมก่อน (หรือใช้ `--keepdb` ตามที่ทำในรอบนี้)

## 4) สรุปสถานะ Phase 4

- Executive Summary API + UI บนหน้า `admin/advisor-groups` + เทสต์หลักของ advisor_management: **ผ่าน**
- Regression รวม 5 apps: **ผ่าน (242 tests, OK)** ด้วยคำสั่ง `--keepdb`
