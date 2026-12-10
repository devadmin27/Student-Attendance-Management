"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import AppShell from "@/components/AppShell";
import { useRequireRole } from "@/lib/auth-context";
import { ApiError, samsRequest } from "@/lib/api";
import { alertError } from "@/lib/swal";

type ProfilePayload = {
  student: {
    id: string;
    student_code: string;
    full_name: string;
    email?: string | null;
    program_name?: string | null;
    class_group_name?: string | null;
    academic_year_level?: number | null;
    status?: string | null;
  };
  advisor_context?: {
    memberships?: Array<{ advisor_group_id: string; group_name: string; is_primary: boolean; joined_at?: string | null }>;
  };
  attendance_summary?: {
    totals?: Record<string, unknown> | null;
    courses?: unknown[];
    monthly?: unknown[];
  };
  risk?: { detail?: unknown };
  leaves?: {
    recent?: unknown[];
    leave_totals?: Record<string, unknown> | null;
  };
  recent_attendance_records?: unknown[];
};

function InstructorAdviseeProfileContent() {
  const user = useRequireRole(["instructor"]);
  const params = useParams<{ id: string }>();
  const studentId = params?.id;
  const [data, setData] = useState<ProfilePayload | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!user || !studentId) return;
    let cancelled = false;
    void (async () => {
      setLoading(true);
      try {
        const res = await samsRequest<ProfilePayload>({
          url: `/advisor-management/me/students/${studentId}/profile/`,
          method: "GET",
        });
        if (!cancelled) setData(res.data);
      } catch (e) {
        if (!cancelled) {
          await alertError("โหลดโปรไฟล์นักศึกษาไม่สำเร็จ", e instanceof ApiError ? e.message : undefined);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [user, studentId]);

  const totals = data?.attendance_summary?.totals as Record<string, unknown> | null | undefined;
  const leaveTotals = data?.leaves?.leave_totals as Record<string, unknown> | null | undefined;
  const recentLeaves = (data?.leaves?.recent as Array<Record<string, unknown>> | undefined) ?? [];
  const recentRecords = (data?.recent_attendance_records as Array<Record<string, unknown>> | undefined) ?? [];

  return (
    <AppShell title="โปรไฟล์นักศึกษาในที่ปรึกษา">
      {!user ? null : loading || !data ? (
        <p className="animate-pulse text-slate-500">กำลังโหลด…</p>
      ) : (
        <div className="space-y-6">
          <Link href="/instructor/advisor/students" className="text-sm text-blue-700 hover:underline">← กลับรายชื่อ</Link>

          <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="mb-2 text-base font-semibold text-slate-900">ข้อมูลส่วนตัว</h2>
            <dl className="grid gap-2 text-sm md:grid-cols-2">
              <div><dt className="text-slate-500">รหัสนักศึกษา</dt><dd className="font-medium text-slate-800">{data.student.student_code}</dd></div>
              <div><dt className="text-slate-500">ชื่อ-นามสกุล</dt><dd className="font-medium text-slate-800">{data.student.full_name}</dd></div>
              <div><dt className="text-slate-500">อีเมล</dt><dd className="text-slate-700">{data.student.email ?? "—"}</dd></div>
              <div><dt className="text-slate-500">หลักสูตร</dt><dd className="text-slate-700">{data.student.program_name ?? "—"}</dd></div>
              <div><dt className="text-slate-500">กลุ่มเรียน</dt><dd className="text-slate-700">{data.student.class_group_name ?? "—"}</dd></div>
              <div><dt className="text-slate-500">ชั้นปี</dt><dd className="text-slate-700">{data.student.academic_year_level ?? "—"}</dd></div>
              <div><dt className="text-slate-500">สถานะ</dt><dd className="text-slate-700">{data.student.status ?? "—"}</dd></div>
            </dl>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="mb-2 text-base font-semibold text-slate-900">กลุ่มที่ปรึกษาที่สังกัด (active)</h2>
            {(data.advisor_context?.memberships ?? []).length === 0 ? (
              <p className="text-sm text-slate-500">—</p>
            ) : (
              <ul className="list-disc pl-5 text-sm text-slate-700">
                {(data.advisor_context?.memberships ?? []).map((m) => (
                  <li key={m.advisor_group_id}>
                    {m.group_name} {m.is_primary ? "(Primary)" : ""}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="mb-2 text-base font-semibold text-slate-900">สรุปการเข้าเรียน (read-only)</h2>
            {!totals ? (
              <p className="text-sm text-slate-500">ไม่พบข้อมูลสรุป</p>
            ) : (
              <div className="grid grid-cols-2 gap-3 text-sm md:grid-cols-4">
                <div className="rounded-lg bg-slate-50 p-3"><div className="text-slate-500">Present</div><div className="text-lg font-semibold">{String(totals.present ?? 0)}</div></div>
                <div className="rounded-lg bg-slate-50 p-3"><div className="text-slate-500">Late</div><div className="text-lg font-semibold">{String(totals.late ?? 0)}</div></div>
                <div className="rounded-lg bg-slate-50 p-3"><div className="text-slate-500">Absent</div><div className="text-lg font-semibold">{String(totals.absent ?? 0)}</div></div>
                <div className="rounded-lg bg-slate-50 p-3"><div className="text-slate-500">Excused</div><div className="text-lg font-semibold">{String(totals.excused ?? 0)}</div></div>
              </div>
            )}
            {typeof totals?.attendance_rate === "number" && (
              <p className="mt-2 text-sm text-slate-700">Attendance rate: {(totals.attendance_rate as number).toFixed(2)}%</p>
            )}
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="mb-2 text-base font-semibold text-slate-900">ประวัติการลาล่าสุด (read-only)</h2>
            {leaveTotals && (
              <p className="mb-2 text-sm text-slate-600">
                สรุปลา: ทั้งหมด {String(leaveTotals.total ?? 0)} รายการ (อนุมัติ {String(leaveTotals.approved ?? 0)}, รอดำเนินการ {String(leaveTotals.pending ?? 0)})
              </p>
            )}
            {recentLeaves.length === 0 ? (
              <p className="text-sm text-slate-500">—</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b text-xs text-slate-500">
                    <tr><th className="px-2 py-2">ช่วงวันที่</th><th className="px-2 py-2">ประเภท</th><th className="px-2 py-2">สถานะ</th></tr>
                  </thead>
                  <tbody>
                    {recentLeaves.slice(0, 10).map((lv, idx) => (
                      <tr key={idx} className="border-b border-slate-100 last:border-0">
                        <td className="px-2 py-2">{String(lv.start_date ?? "")} — {String(lv.end_date ?? "")}</td>
                        <td className="px-2 py-2">{String(lv.leave_type ?? lv.leave_type_label ?? "—")}</td>
                        <td className="px-2 py-2">{String(lv.status ?? "—")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {recentRecords.length > 0 && (
            <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="mb-2 text-base font-semibold text-slate-900">บันทึกการเข้าเรียนล่าสุด (ตัวอย่าง)</h2>
              <p className="text-xs text-slate-500">แสดงสูงสุด 10 รายการจากข้อมูลที่ได้จาก API</p>
              <div className="mt-2 overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b text-xs text-slate-500">
                    <tr><th className="px-2 py-2">วันที่/คาบ</th><th className="px-2 py-2">สถานะ</th></tr>
                  </thead>
                  <tbody>
                    {recentRecords.slice(0, 10).map((r, idx) => (
                      <tr key={idx} className="border-b border-slate-100 last:border-0">
                        <td className="px-2 py-2">{String((r as Record<string, unknown>).session_date ?? (r as Record<string, unknown>).date ?? "—")}</td>
                        <td className="px-2 py-2">{String((r as Record<string, unknown>).status ?? "—")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      )}
    </AppShell>
  );
}

export default function Page() {
  return (
    <Suspense
      fallback={
        <AppShell title="โปรไฟล์นักศึกษาในที่ปรึกษา">
          <p className="animate-pulse text-slate-500">กำลังโหลด…</p>
        </AppShell>
      }
    >
      <InstructorAdviseeProfileContent />
    </Suspense>
  );
}
