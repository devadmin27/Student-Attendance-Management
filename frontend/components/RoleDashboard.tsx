"use client";
/**
 * Role dashboard shared by the executive, advisor, program-head and instructor
 * views (Reporting Phase 4).
 *
 * Scope and aggregates are decided by the backend (`/reports/dashboard/*`).
 * The component only renders the payload, so an advisor never sees a student
 * outside their `LeaveRoleAssignment` scope even if the UI is bypassed.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { EmptyState, StatCard, StatusBadge } from "@/components/ui";
import { samsRequest, ApiError } from "@/lib/api";
import { loadOptions, type Option } from "@/lib/options";
import { alertError } from "@/lib/swal";
import type { ReportSummaryRow, RiskLevel, RoleDashboardData } from "@/lib/types";

const inputClass =
  "w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100";

const RISK_TONES: Record<RiskLevel, string> = {
  normal: "bg-emerald-100 text-emerald-800",
  monitoring: "bg-amber-100 text-amber-800",
  at_risk: "bg-orange-100 text-orange-800",
  high_risk: "bg-red-100 text-red-800",
};

function buildParams(filters: Record<string, string>) {
  const params: Record<string, string> = {};
  for (const [key, value] of Object.entries(filters)) {
    if (value) params[key] = value;
  }
  return params;
}

function BreakdownTable({
  title,
  rows,
  emptyMessage,
}: {
  title: string;
  rows: ReportSummaryRow[];
  emptyMessage: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <h2 className="mb-3 text-sm font-semibold text-slate-800">{title}</h2>
      {rows.length === 0 ? (
        <p className="py-6 text-center text-sm text-slate-500">{emptyMessage}</p>
      ) : (
        <div className="max-h-72 overflow-auto">
          <table className="w-full text-left text-sm">
            <thead className="sticky top-0 border-b border-slate-200 bg-white text-xs text-slate-500">
              <tr>
                <th className="px-2 py-2">มิติ</th>
                <th className="px-2 py-2 text-right">นักศึกษา</th>
                <th className="px-2 py-2 text-right">คาบ</th>
                <th className="px-2 py-2 text-right">อัตราเข้าเรียน</th>
                <th className="px-2 py-2 text-right">อัตราขาด</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.key} className="border-b border-slate-100 last:border-0">
                  <td className="px-2 py-2">
                    <div className="font-medium text-slate-800">{row.label}</div>
                    {row.sublabel ? <div className="text-xs text-slate-500">{row.sublabel}</div> : null}
                  </td>
                  <td className="px-2 py-2 text-right tabular-nums">{row.students}</td>
                  <td className="px-2 py-2 text-right tabular-nums">{row.sessions}</td>
                  <td className="px-2 py-2 text-right font-semibold tabular-nums text-emerald-700">
                    {row.attendance_rate.toFixed(2)}%
                  </td>
                  <td className="px-2 py-2 text-right tabular-nums text-red-700">
                    {row.absence_rate.toFixed(2)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default function RoleDashboard({
  variant = "role",
}: {
  variant?: "role" | "executive";
}) {
  const [data, setData] = useState<RoleDashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [options, setOptions] = useState<Record<string, Option[]>>({});
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [appliedFilters, setAppliedFilters] = useState<Record<string, string>>({});

  const loadOptionsOnce = useCallback(async () => {
    try {
      const [terms, programs, groups] = await Promise.all([
        loadOptions("academic-terms").catch(() => []),
        loadOptions("programs").catch(() => []),
        loadOptions("class-groups").catch(() => []),
      ]);
      setOptions({ "academic-terms": terms, programs, "class-groups": groups });
    } catch {
      // The dashboard still loads without filter dropdowns.
    }
  }, []);

  const load = useCallback(
    async (nextFilters: Record<string, string>) => {
      setLoading(true);
      try {
        const { data: payload } = await samsRequest<RoleDashboardData>({
          url:
            variant === "executive"
              ? "/reports/dashboard/executive/"
              : "/reports/dashboard/role/",
          params: buildParams(nextFilters),
        });
        setData(payload);
      } catch (error) {
        await alertError("โหลดแดชบอร์ดไม่สำเร็จ", error instanceof ApiError ? error.message : undefined);
      } finally {
        setLoading(false);
      }
    },
    [variant],
  );

  useEffect(() => {
    void (async () => {
      await Promise.resolve();
      await loadOptionsOnce();
      await load({});
    })();
  }, [load, loadOptionsOnce]);

  const apply = (event: React.FormEvent) => {
    event.preventDefault();
    setAppliedFilters(filters);
    void load(filters);
  };

  const clear = () => {
    setFilters({});
    setAppliedFilters({});
    void load({});
  };

  const monthly = useMemo(
    () =>
      (data?.monthly_trend ?? []).map((row) => ({
        period: row.period ?? row.label,
        attendance_rate: row.attendance_rate,
      })),
    [data],
  );

  const viewer = data?.viewer;
  const assignments = viewer?.assignments ?? [];

  return (
    <div className="space-y-5">
      {viewer ? (
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm shadow-sm">
          <span className="font-medium text-slate-800">มุมมอง: {viewer.role_label}</span>
          {viewer.institution_wide ? (
            <span className="rounded-full bg-blue-100 px-2 py-0.5 text-xs font-medium text-blue-800">
              ระดับสถาบัน
            </span>
          ) : null}
          {viewer.is_advisor ? (
            <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800">
              อาจารย์ที่ปรึกษา
            </span>
          ) : null}
          {viewer.is_program_head ? (
            <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">
              หัวหน้าหน่วยหลักสูตร
            </span>
          ) : null}
          {viewer.can_configure_rules ? (
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
              ตั้งค่าเกณฑ์ความเสี่ยงได้
            </span>
          ) : null}
          {assignments.length > 0 ? (
            <span className="ml-auto text-xs text-slate-500">
              ขอบเขต: {assignments
                .map((item) =>
                  [item.program_name, item.class_group_name, item.term_label]
                    .filter(Boolean)
                    .join(" · ") || item.role_type_display,
                )
                .join(" | ")}
            </span>
          ) : null}
        </div>
      ) : null}

      <form onSubmit={apply} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="grid gap-3 md:grid-cols-4">
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">ภาคการศึกษา</label>
            <select
              value={filters.term ?? ""}
              onChange={(event) => setFilters((prev) => ({ ...prev, term: event.target.value }))}
              className={inputClass}
            >
              <option value="">ทั้งหมด</option>
              {(options["academic-terms"] ?? []).map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">หลักสูตร</label>
            <select
              value={filters.program ?? ""}
              onChange={(event) => setFilters((prev) => ({ ...prev, program: event.target.value }))}
              className={inputClass}
            >
              <option value="">ทั้งหมด</option>
              {(options.programs ?? []).map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">กลุ่มเรียน</label>
            <select
              value={filters.class_group ?? ""}
              onChange={(event) => setFilters((prev) => ({ ...prev, class_group: event.target.value }))}
              className={inputClass}
            >
              <option value="">ทั้งหมด</option>
              {(options["class-groups"] ?? []).map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">ชั้นปี</label>
            <select
              value={filters.class_year ?? ""}
              onChange={(event) => setFilters((prev) => ({ ...prev, class_year: event.target.value }))}
              className={inputClass}
            >
              <option value="">ทั้งหมด</option>
              {[1, 2, 3, 4].map((year) => (
                <option key={year} value={year}>
                  ชั้นปีที่ {year}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="mt-3 flex justify-end gap-2">
          <button
            type="button"
            onClick={clear}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm text-slate-600 hover:bg-slate-50"
          >
            ล้างตัวกรอง
          </button>
          <button type="submit" className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800">
            แสดงแดชบอร์ด
          </button>
        </div>
      </form>

      {loading || !data ? (
        <p className="animate-pulse text-slate-500">กำลังคำนวณแดชบอร์ดจากฐานข้อมูลจริง…</p>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <StatCard
              label="นักศึกษาในขอบเขต"
              value={data.scope.students}
              hint={`${data.scope.programs.length} หลักสูตร · ${data.scope.class_groups.length} กลุ่มเรียน`}
            />
            <StatCard
              label="อัตราการเข้าเรียน"
              value={`${data.attendance.attendance_rate.toFixed(2)}%`}
              hint={`${data.attendance.sessions} คาบปิด · ${data.attendance.records} รายการ`}
              tone={
                data.attendance.attendance_rate >= 90
                  ? "green"
                  : data.attendance.attendance_rate >= 80
                    ? "amber"
                    : "red"
              }
            />
            <StatCard
              label="ขาดเรียน"
              value={data.attendance.absent}
              hint={`มาสาย ${data.attendance.late} รายการ`}
              tone="red"
            />
            <StatCard
              label="ลาอนุมัติแล้ว"
              value={`${data.leaves.total_days} วัน`}
              hint={`ป่วย ${data.leaves.sick_days} · กิจ ${data.leaves.personal_days} · รออนุมัติ ${data.leaves.pending_requests}`}
              tone="green"
            />
          </div>

          {data.institution ? (
            <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
              <StatCard label="นักศึกษาทั้งหมด" value={data.institution.students_total} tone="slate" />
              <StatCard label="อาจารย์" value={data.institution.instructors_total} tone="slate" />
              <StatCard label="หลักสูตร" value={data.institution.programs_total} tone="slate" />
              <StatCard label="รายวิชา" value={data.institution.courses_total} tone="slate" />
              <StatCard label="การเปิดสอน" value={data.institution.offerings_total} tone="slate" />
              <StatCard label="คาบทั้งหมด" value={data.institution.sessions_total} tone="slate" />
            </div>
          ) : null}

          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <StatCard label="นักศึกษาเสี่ยง/เสี่ยงสูง" value={data.risk.attention_total} tone="red" />
            <StatCard label="เฝ้าระวัง" value={data.risk.counts.monitoring} tone="amber" />
            <StatCard label="ขาดติดต่อกัน" value={data.risk.indicator_totals.consecutive_absence_students} tone="amber" />
            <StatCard label="ขาดบ่อย" value={data.risk.indicator_totals.frequent_absence_students} tone="amber" />
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-2">
              <h2 className="mb-3 text-sm font-semibold text-slate-800">นักเรียนที่ต้องติดตาม</h2>
              {data.risk.attention.length === 0 ? (
                <EmptyState message="ไม่มีนักศึกษาในกลุ่มเสี่ยงตามตัวกรองนี้" />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-slate-200 text-xs text-slate-500">
                      <tr>
                        <th className="px-2 py-2">นักศึกษา</th>
                        <th className="px-2 py-2">หลักสูตร</th>
                        <th className="px-2 py-2 text-right">อัตรา</th>
                        <th className="px-2 py-2">ระดับ</th>
                        <th className="px-2 py-2">เหตุผลหลัก</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.risk.attention.map((row) => (
                        <tr key={row.student_id} className="border-b border-slate-100 last:border-0">
                          <td className="px-2 py-2">
                            <div className="font-medium text-slate-800">{row.student_code}</div>
                            <div className="text-xs text-slate-500">{row.student_name}</div>
                          </td>
                          <td className="px-2 py-2 text-xs text-slate-600">
                            {row.program_name ?? "-"}
                            <div>{row.class_group_name ?? "-"}</div>
                          </td>
                          <td className="px-2 py-2 text-right font-semibold tabular-nums">
                            {row.attendance_rate.toFixed(2)}%
                          </td>
                          <td className="px-2 py-2">
                            <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${RISK_TONES[row.risk_level]}`}>
                              {row.risk_level_display}
                            </span>
                          </td>
                          <td className="px-2 py-2 text-xs text-slate-600">
                            {row.reasons[0]?.label ?? "-"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="mb-3 text-sm font-semibold text-slate-800">เคสช่วยเหลือ</h2>
              <div className="grid grid-cols-2 gap-2">
                <StatCard label="ทั้งหมด" value={data.interventions.total} tone="slate" />
                <StatCard label="ติดตามอยู่" value={data.interventions.open} tone="amber" />
                <StatCard label="แก้ไขแล้ว" value={data.interventions.resolved} tone="green" />
                <StatCard label="ส่งต่อ" value={data.interventions.escalated} tone="red" />
              </div>
              <div className="mt-3 space-y-2">
                {data.interventions.recent.length === 0 ? (
                  <p className="text-sm text-slate-500">ยังไม่มีเคสล่าสุด</p>
                ) : (
                  data.interventions.recent.map((item) => (
                    <div key={item.id} className="rounded-lg border border-slate-200 p-2 text-sm">
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-slate-800">{item.student_code}</span>
                        <StatusBadge status={item.status} display={item.status_display} />
                      </div>
                      <div className="text-xs text-slate-500">
                        {item.student_name} · {item.assigned_advisor_name ?? "ยังไม่มอบหมาย"}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="mb-3 text-sm font-semibold text-slate-800">แนวโน้มอัตราการเข้าเรียนรายเดือน (คาบที่ปิดแล้ว)</h2>
            {monthly.length === 0 ? (
              <p className="py-8 text-center text-sm text-slate-500">ยังไม่มีข้อมูลรายเดือน</p>
            ) : (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={monthly}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="period" fontSize={11} />
                    <YAxis domain={[0, 100]} fontSize={11} tickFormatter={(value: number) => `${value}%`} />
                    <Tooltip formatter={(value) => [`${value}%`, "อัตราการเข้าเรียน"]} />
                    <Line type="monotone" dataKey="attendance_rate" stroke="#059669" strokeWidth={2} dot />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <BreakdownTable title="อัตราการเข้าเรียนตามหลักสูตร" rows={data.by_program} emptyMessage="ยังไม่มีข้อมูลตามหลักสูตร" />
            <BreakdownTable title="อัตราการเข้าเรียนตามชั้นปี" rows={data.by_class_year} emptyMessage="ยังไม่มีข้อมูลตามชั้นปี" />
          </div>

          <BreakdownTable title="อัตราการเข้าเรียนตามรายวิชา" rows={data.by_course} emptyMessage="ยังไม่มีข้อมูลรายวิชา" />

          <div className="rounded-xl border border-slate-200 bg-white p-4 text-xs text-slate-500 shadow-sm">
            ข้อมูล ณ {new Date(data.generated_at).toLocaleString("th-TH")} — คำนวณจากฐานข้อมูลจริง
            {appliedFilters && Object.keys(appliedFilters).length > 0 ? " (ใช้ตัวกรองที่เลือก)" : ""}
          </div>
        </>
      )}
    </div>
  );
}
