"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import AppShell from "@/components/AppShell";
import { useRequireRole } from "@/lib/auth-context";
import { ApiError, samsRequest } from "@/lib/api";
import { alertError } from "@/lib/swal";

type AdviseeRow = {
  membership_id: string;
  student_id: string;
  student_code: string;
  student_name?: string | null;
  full_name?: string | null;
  first_name?: string | null;
  last_name?: string | null;
  student_full_name?: string | null;
  advisor_group_id: string;
  advisor_group_name: string;
  is_primary: boolean;
};

function getAdviseeDisplayName(r: AdviseeRow) {
  const anyR = r as any;
  const direct =
    (r.student_name && String(r.student_name).trim()) ||
    (r.full_name && String(r.full_name).trim()) ||
    (r.student_full_name && String(r.student_full_name).trim());
  if (direct) return direct;
  const fn = (r.first_name && String(r.first_name).trim()) || (anyR.student?.first_name && String(anyR.student.first_name).trim());
  const ln = (r.last_name && String(r.last_name).trim()) || (anyR.student?.last_name && String(anyR.student.last_name).trim());
  const combined = [fn, ln].filter(Boolean).join(" ").trim();
  if (combined) return combined;
  const nested = anyR.student?.full_name || anyR.student?.user?.full_name || anyR.student?.name;
  if (nested && String(nested).trim()) return String(nested).trim();
  return "-";
}

export default function InstructorAdvisorStudentsPage() {
  const user = useRequireRole(["instructor"]);
  const [rows, setRows] = useState<AdviseeRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    void (async () => {
      setLoading(true);
      try {
        const { data } = await samsRequest<AdviseeRow[]>({ url: "/advisor-management/me/students/", method: "GET" });
        if (!cancelled) setRows(Array.isArray(data) ? data : []);
      } catch (e) {
        if (!cancelled) {
          await alertError("โหลดรายชื่อนักศึกษาไม่สำเร็จ", e instanceof ApiError ? e.message : undefined);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [user]);

  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    if (!needle) return rows;
    return rows.filter((r) =>
      [r.student_code, r.student_name, r.advisor_group_name].some((v) => String(v).toLowerCase().includes(needle)),
    );
  }, [rows, q]);

  return (
    <AppShell title="นักศึกษาในที่ปรึกษา">
      {!user ? null : (
        <div className="space-y-4">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-sm text-slate-600">รายชื่อนักศึกษาที่อยู่ในกลุ่มที่คุณเป็นที่ปรึกษา (active)</p>
            <input
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm sm:w-72"
              placeholder="ค้นหารหัส/ชื่อ/กลุ่ม…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>

          {loading ? (
            <p className="animate-pulse py-8 text-center text-sm text-slate-500">กำลังโหลด…</p>
          ) : filtered.length === 0 ? (
            <p className="py-8 text-center text-sm text-slate-500">ไม่พบข้อมูลนักศึกษา</p>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 text-xs text-slate-500">
                  <tr>
                    <th className="px-3 py-2">รหัสนักศึกษา</th>
                    <th className="px-3 py-2">ชื่อ-นามสกุล</th>
                    <th className="px-3 py-2">กลุ่มที่ปรึกษา</th>
                    <th className="px-3 py-2">Primary</th>
                    <th className="px-3 py-2"></th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((r) => (
                    <tr key={r.membership_id} className="border-b border-slate-100 last:border-0">
                      <td className="px-3 py-2 font-medium text-slate-800">{r.student_code}</td>
                      <td className="px-3 py-2 text-slate-700">{getAdviseeDisplayName(r)}</td>
                      <td className="px-3 py-2 text-slate-600">{r.advisor_group_name}</td>
                      <td className="px-3 py-2">{r.is_primary ? "ใช่" : "—"}</td>
                      <td className="px-3 py-2">
                        <Link href={`/instructor/advisor/students/${r.student_id}`} className="text-blue-700 hover:underline">
                          ดูโปรไฟล์
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
}
