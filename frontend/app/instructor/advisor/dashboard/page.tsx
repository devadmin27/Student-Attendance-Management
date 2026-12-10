"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import AppShell from "@/components/AppShell";
import { StatCard } from "@/components/ui";
import { useRequireRole } from "@/lib/auth-context";
import { ApiError, samsRequest } from "@/lib/api";
import { alertError } from "@/lib/swal";
import { loadOptions, type Option } from "@/lib/options";

type RiskWatchItem = {
  student_id: string;
  student_code: string;
  full_name: string;
  advisor_group_id: string | null;
  advisor_group_name: string | null;
  risk_level: string;
  risk_reasons_short: string[];
  attendance_rate?: number | null;
};

type Summary = {
  total_groups: number;
  total_advisees: number;
  at_risk_advisees: number;
  high_risk_advisees: number;
  pending_leave_requests: number;
  leave_pending_breakdown?: Record<string, number>;
  generated_at?: string;
  filters_applied?: {
    mode: string | null;
    academic_term_id: string | null;
    date_from: string | null;
    date_to: string | null;
  } | null;
  risk_watchlist?: RiskWatchItem[];
  total_at_risk?: number;
};

type AdvisorGroup = {
  id: string;
  group_name: string;
  program_name?: string | null;
  class_group_name?: string | null;
  status: string;
};

function riskLevelLabel(level: string) {
  if (level === "high_risk") return "ความเสี่ยงสูง";
  if (level === "at_risk") return "มีความเสี่ยง";
  if (level === "monitoring") return "เฝ้าระวัง";
  return level;
}

export default function InstructorAdvisorDashboardPage() {
  const user = useRequireRole(["instructor"]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [groups, setGroups] = useState<AdvisorGroup[]>([]);
  const [loading, setLoading] = useState(true);
  const [terms, setTerms] = useState<Option[]>([]);
  const [termId, setTermId] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  async function loadSummary(opts?: { term?: string; df?: string; dt?: string }) {
    const params = new URLSearchParams();
    const t = opts?.term ?? termId;
    const df = opts?.df ?? dateFrom;
    const dt = opts?.dt ?? dateTo;
    if (df && dt) {
      params.set("date_from", df);
      params.set("date_to", dt);
    } else if (t) {
      params.set("academic_term", t);
    }
    const q = params.toString();
    const url = `/advisor-management/me/dashboard/summary/${q ? `?${q}` : ""}`;
    const sumRes = await samsRequest<Summary>({ url, method: "GET" });
    setSummary(sumRes.data);
  }

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    void (async () => {
      setLoading(true);
      try {
        const [sumRes, groupsRes] = await Promise.all([
          samsRequest<Summary>({ url: "/advisor-management/me/dashboard/summary/", method: "GET" }),
          samsRequest<AdvisorGroup[] | { data?: AdvisorGroup[] }>({ url: "/advisor-management/me/groups/", method: "GET" }),
        ]);
        if (cancelled) return;
        setSummary(sumRes.data);
        const g = Array.isArray(groupsRes.data) ? groupsRes.data : (groupsRes.data as { data?: AdvisorGroup[] })?.data ?? [];
        setGroups(g);
        try {
          const t = await loadOptions("academic-terms");
          if (!cancelled) setTerms(t);
        } catch {
          // ignore
        }
      } catch (e) {
        if (!cancelled) {
          await alertError("โหลดแดชบอร์ดที่ปรึกษาไม่สำเร็จ", e instanceof ApiError ? e.message : undefined);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [user]);

  async function onApplyFilters() {
    if (dateFrom && dateTo && dateFrom > dateTo) {
      await alertError("วันที่เริ่มต้องไม่มากกว่าวันที่สิ้นสุด");
      return;
    }
    setLoading(true);
    try {
      await loadSummary({ term: termId, df: dateFrom, dt: dateTo });
    } catch (e) {
      await alertError("โหลดข้อมูลไม่สำเร็จ", e instanceof ApiError ? e.message : undefined);
    } finally {
      setLoading(false);
    }
  }

  async function onClearFilters() {
    setTermId("");
    setDateFrom("");
    setDateTo("");
    setLoading(true);
    try {
      const sumRes = await samsRequest<Summary>({ url: "/advisor-management/me/dashboard/summary/", method: "GET" });
      setSummary(sumRes.data);
    } catch (e) {
      await alertError("โหลดข้อมูลไม่สำเร็จ", e instanceof ApiError ? e.message : undefined);
    } finally {
      setLoading(false);
    }
  }

  const watchlist = summary?.risk_watchlist ?? [];
  const totalAtRisk = summary?.total_at_risk ?? 0;

  return (
    <AppShell title="แดชบอร์ดที่ปรึกษา">
      {!user ? null : loading || !summary ? (
        <p className="animate-pulse text-slate-500">กำลังโหลดข้อมูล…</p>
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <StatCard label="กลุ่มที่ดูแล" value={summary.total_groups} tone="blue" />
            <StatCard label="นักศึกษาในความดูแล" value={summary.total_advisees} />
            <StatCard label="เสี่ยง (รวม at-risk/high)" value={summary.at_risk_advisees} tone="amber" />
            <StatCard label="คำร้องลารอพิจารณา" value={summary.pending_leave_requests} tone="red" />
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="mb-3 text-sm font-semibold text-slate-800">ตัวกรอง (สรุปความเสี่ยง)</h2>
            <div className="flex flex-wrap items-end gap-3">
              <label className="text-sm text-slate-700">
                ภาคการศึกษา
                <select
                  className="mt-1 block min-w-[12rem] rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  value={termId}
                  onChange={(e) => {
                    setTermId(e.target.value);
                    setDateFrom("");
                    setDateTo("");
                  }}
                >
                  <option value="">(ใช้ภาคเรียนปัจจุบันถ้าไม่เลือกช่วงวันที่)</option>
                  {terms.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-sm text-slate-700">
                จากวันที่
                <input
                  type="date"
                  className="mt-1 block rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  value={dateFrom}
                  onChange={(e) => setDateFrom(e.target.value)}
                />
              </label>
              <label className="text-sm text-slate-700">
                ถึงวันที่
                <input
                  type="date"
                  className="mt-1 block rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  value={dateTo}
                  onChange={(e) => setDateTo(e.target.value)}
                />
              </label>
              <button
                type="button"
                onClick={onApplyFilters}
                className="rounded-lg bg-blue-700 px-4 py-2 text-sm text-white hover:bg-blue-800"
              >
                ใช้ตัวกรอง
              </button>
              <button
                type="button"
                onClick={onClearFilters}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm text-slate-700 hover:bg-slate-50"
              >
                ล้าง
              </button>
            </div>
            {summary.filters_applied?.mode && (
              <p className="mt-2 text-xs text-slate-500">
                โหมดตัวกรอง: {summary.filters_applied.mode}
                {summary.filters_applied.date_from && summary.filters_applied.date_to
                  ? ` (${summary.filters_applied.date_from} – ${summary.filters_applied.date_to})`
                  : ""}
              </p>
            )}
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-800">นักศึกษาที่ควรติดตาม (กลุ่มเสี่ยง)</h2>
              <span className="text-xs text-slate-500">ทั้งหมดที่เสี่ยง: {totalAtRisk} คน (แสดงสูงสุด 10 รายการ)</span>
            </div>
            {watchlist.length === 0 ? (
              <p className="py-4 text-sm text-slate-500">ไม่มีนักศึกษาในกลุ่มเสี่ยงตามเงื่อนไข</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b text-xs text-slate-500">
                    <tr>
                      <th className="px-2 py-2">รหัส</th>
                      <th className="px-2 py-2">ชื่อ</th>
                      <th className="px-2 py-2">กลุ่มที่ปรึกษา</th>
                      <th className="px-2 py-2">ระดับ</th>
                      <th className="px-2 py-2">เหตุผล</th>
                      <th className="px-2 py-2">เข้าเรียน (%)</th>
                      <th className="px-2 py-2" />
                    </tr>
                  </thead>
                  <tbody>
                    {watchlist.map((w) => (
                      <tr key={w.student_id} className="border-b border-slate-100 last:border-0">
                        <td className="px-2 py-2">{w.student_code}</td>
                        <td className="px-2 py-2 font-medium text-slate-800">{w.full_name}</td>
                        <td className="px-2 py-2 text-slate-600">{w.advisor_group_name ?? "—"}</td>
                        <td className="px-2 py-2">{riskLevelLabel(w.risk_level)}</td>
                        <td className="px-2 py-2">
                          <div className="flex flex-wrap gap-1">
                            {(w.risk_reasons_short || []).slice(0, 4).map((r, i) => (
                              <span key={i} className="rounded bg-amber-50 px-1.5 py-0.5 text-xs text-amber-900">
                                {r}
                              </span>
                            ))}
                            {(w.risk_reasons_short || []).length === 0 && <span className="text-slate-400">—</span>}
                          </div>
                        </td>
                        <td className="px-2 py-2">
                          {typeof w.attendance_rate === "number" ? w.attendance_rate.toFixed(2) : "—"}
                        </td>
                        <td className="px-2 py-2">
                          <Link href={`/instructor/advisor/students/${w.student_id}`} className="text-blue-700 hover:underline">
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

          <div className="grid gap-4 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="mb-3 text-sm font-semibold text-slate-800">กลุ่มที่ปรึกษาของฉัน</h2>
              {groups.length === 0 ? (
                <p className="py-6 text-sm text-slate-500">ยังไม่มีกลุ่มที่ปรึกษา</p>
              ) : (
                <ul className="space-y-2 text-sm">
                  {groups.map((g) => (
                    <li key={g.id} className="flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2">
                      <div>
                        <div className="font-medium text-slate-800">{g.group_name}</div>
                        <div className="text-xs text-slate-500">
                          {g.program_name ?? "-"} / {g.class_group_name ?? "-"}
                        </div>
                      </div>
                      <span className="text-xs text-slate-500">{g.status}</span>
                    </li>
                  ))}
                </ul>
              )}
              <div className="mt-3">
                <Link href="/instructor/advisor/students" className="text-sm text-blue-700 hover:underline">
                  ดูรายชื่อนักศึกษาในที่ปรึกษา →
                </Link>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="mb-3 text-sm font-semibold text-slate-800">สรุปคำร้องลา (pending)</h2>
              <div className="space-y-1 text-sm text-slate-700">
                <div>
                  รอตรวจสอบที่ปรึกษา:{" "}
                  <span className="font-medium">{summary.leave_pending_breakdown?.pending_advisor_review ?? 0}</span>
                </div>
                <div>
                  รอหัวหน้าสาขา:{" "}
                  <span className="font-medium">{summary.leave_pending_breakdown?.pending_program_head_review ?? 0}</span>
                </div>
                <div>
                  รออนุมัติขั้นสุดท้าย:{" "}
                  <span className="font-medium">{summary.leave_pending_breakdown?.pending_final_approval ?? 0}</span>
                </div>
                <div>
                  ส่งแล้ว (submitted): <span className="font-medium">{summary.leave_pending_breakdown?.submitted ?? 0}</span>
                </div>
              </div>
              <p className="mt-3 text-xs text-slate-500">
                ข้อมูลดึงจากคำร้องลาของนักศึกษาในความดูแล (read-only ตาม scope ที่ปรึกษา)
              </p>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
