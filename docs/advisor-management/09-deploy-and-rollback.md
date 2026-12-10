# 09 — Deploy & Rollback Guide (Advisor Management)

เอกสารนี้สรุปแนวทาง deploy/rollback สำหรับการเปลี่ยนแปลงในสาขา `Advisor_Management` ที่เกี่ยวข้องกับ Phase 4 (Executive Summary) และงานที่ทำไปก่อนหน้าในสาขานี้

> หมายเหตุ: โปรเจกต์นี้ deploy ขึ้นกับสภาพแวดล้อมจริงของทีม (server/CI/container) — ให้ปรับคำสั่งให้ตรงกับ pipeline ที่ใช้งาน

## เงื่อนไขก่อน deploy

- ตรวจสอบว่าโค้ดอยู่บน branch ที่อนุมัติ (ในงานนี้คือ `Advisor_Management`) และ **ยังไม่ merge** เข้า `main` จนกว่าจะสั่ง
- สำรองฐานข้อมูล (PostgreSQL) ก่อน migrate/upgrade ใน production/staging
- ยืนยัน environment variables ของ backend/frontend ตรงกับสภาพแวดล้อมปลายทาง

## ขั้นตอน Deploy (โดยทั่วไป)

### Backend (Django)

1. ดึงโค้ดเวอร์ชันที่ต้องการ
2. ติดตั้ง dependencies (ตาม workflow ทีม เช่น `pip install -r requirements.txt`)
3. รัน migrate (ถ้ามี migration ใหม่):
   ```bash
   cd backend
   python manage.py migrate
   ```
   - **Phase 4 (รอบนี้):** การเปลี่ยนส่วนใหญ่เป็น API/UI/logic + tests; ต้องตรวจสอบว่าไม่มีไฟล์ migration ใหม่เพิ่มใน diff จริง — หากมี migration ใหม่ต้องระบุใน release note
4. รัน check:
   ```bash
   python manage.py check
   ```
5. (ถ้ามี) collectstatic ตามสภาพแวดล้อม
6. Restart service (gunicorn/uvicorn/asgi worker ตามที่ใช้)

### Frontend (Next.js)

1. ติดตั้ง dependencies:
   ```bash
   cd frontend
   npm ci
   ```
2. Build:
   ```bash
   npm run build
   ```
3. Deploy artifact/serve ตามวิธีของทีม (เช่น Node server, container)

## การทดสอบหลัง deploy (Smoke)

- เข้าสู่ระบบด้วยบัญชี admin แล้วเปิดหน้า `/admin/advisor-groups` เห็นบล็อก Executive Summary โหลดได้
- เรียก API (ผ่าน browser devtools หรือ curl ที่มี auth) `GET /api/v1/advisor-management/executive-summary/` ได้ 200 สำหรับ admin
- ทดสอบสิทธิ์เบื้องต้น: instructor/student ไม่ควรเข้าถึง executive summary ได้ (403)

## Rollback

### แนวทางทั่วไป

1. **Rollback โค้ด:** deploy เวอร์ชันก่อนหน้า (git tag/release ที่ทราบว่าใช้งานได้) ทั้ง backend + frontend ตามขั้นตอนเดียวกับ Deploy
2. **Rollback Database:**
   - ถ้า migration **ไม่ได้เพิ่มคอลัมน์/ตารางที่ไม่สามารถทนต่อโค้ดเก่าได้** ในกรณีส่วนใหญ่สามารถเลือกไม่รัน migrate ใหม่ แต่หากมี migration ที่ apply แล้วและต้องย้อน ให้ใช้วิธีที่ทีมอนุญาต (เช่น `migrate <app> <previous_migration_name>`) **โดยต้องระวังข้อมูล**
   - ในกรณี Phase 4 ส่วนใหญ่เป็น code-only; ควรยืนยัน `git diff --name-only` ว่ามี migration หรือไม่ก่อนตัดสินใจ
3. **หลัง rollback:** ทำ smoke test ตามข้างต้นอีกครั้ง

### หมายเหตุสำคัญ

- ห้าม rollback migration บน production โดยไม่มีการสำรองและแผนรองรับข้อมูล
- หากมีการเปลี่ยนแปลงนอกเหนือจากเอกสารนี้ (เช่น feature flag, config ภายนอก) ให้บันทึกเพิ่มใน runbook ของทีม

## อ้างอิง

- `docs/advisor-management/07-uat-checklist.md`
- `docs/advisor-management/08-testing-report.md`
