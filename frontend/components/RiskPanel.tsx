"use client";
/**
 * At-risk students + intervention entry points (Reporting Phase 4).
 *
 * The risk table is always computed by the backend from closed attendance
 * sessions and approved/pending leave. Changing thresholds here only affects
 * the server-side rules; the frontend never re-classifies a student.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import DataTable, { PaginationControls } from "@/components/DataTable";
import { EmptyState, StatCard, StatusBadge } from "@/components/ui";
import { InterventionForm } from "@/components/InterventionPanel";
import { samsRequest, ApiError } from "@/lib/api";
import { loadOptions, type Option } from "@/lib/options";
import { alertError, confirmDialog, toastSuccess } from "@/lib/swal";
import type {
  RiskLevel,
  RiskLevelCounts,
  RiskLevelFilter,
  RiskListData,
  RiskRow,
  RiskRule,
  RiskRuleListData,
  RiskThresholds,
} from "@/lib/types";

const inputClass =
  "w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100";

const RISK_LEVELS: { value: RiskLevelFilter; label: string }[] = [
  { value: "at_risk", label: "เสี่ยงและเสี่ยงสูง" },
  { value: "high_risk", label: "เสี่ยงสูง" },
  { value: "monitoring", label: "เฝ้าระวัง" },
  { value: "normal", label: "ปกติ" },
  { value: "all", label: "ทุกระดับ" },
];

const RISK_TONES: Record<RiskLevel, string> = {
  normal: "bg-emerald-100 text-emerald-800",
  monitoring: "bg-amber-100 text-amber-800",
  at_risk: "bg-orange-100 text-orange-800",
  high_risk: "bg-red-100 text-red-800",
};

function riskBadge(level: RiskLevel, display?: string) {
  return (
    <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${RISK_TONES[level] ?? "bg-slate-100 text-slate-700"}`}>
      {display ?? level}
    </span>
  );
}

function buildParams(filters: Record<string, string>) {
  const params: Record<string, string> = {};
  for (const [key, value] of Object.entries(filters)) {
    if (value) params[key] = value;
  }
  return params;
}

const DEFAULT_THRESHOLDS: RiskThresholds = {
  normal_threshold: 90,
  monitoring_threshold: 80,
  at_risk_threshold: 70,
  consecutive_absence_threshold: 3,
  frequent_absence_days: 30,
  frequent_absence_threshold: 3,
  course_absence_threshold: 3,
  late_threshold: 4,
  decline_threshold_points: 15,
};

/* ------------------------------------------------------------------------- */
/* Risk rule editor (admin only)                                              */
/* ------------------------------------------------------------------------- */
const RULE_FIELDS: { key: keyof RiskThresholds; label: string; step?: string }[] = [
  { key: "normal_threshold", label: "เกณฑ์ปกติ (>= %)", step: "0.1" },
  { key: "monitoring_threshold", label: "เกณฑ์เฝ้าระวัง (>= %)", step: "0.1" },
  { key: "at_risk_threshold", label: "เกณฑ์เสี่ยง (>= %)", step: "0.1" },
  { key: "consecutive_absence_threshold", label: "ขาดติดต่อกัน (คาบ)" },
  { key: "frequent_absence_days", label: "ช่วงนับขาดบ่อย (วัน)" },
  { key: "frequent_absence_threshold", label: "ขาดบ่อย (ครั้ง)" },
  { key: "course_absence_threshold", label: "ขาดในรายวิชาเดียว (ครั้ง)" },
  { key: "late_threshold", label: "มาสาย (ครั้ง)" },
  { key: "decline_threshold_points", label: "อัตราลดลง (จุด)", step: "0.1" },
];

/** Keep only the numeric rule fields so read-only metadata never leaks back. */
function thresholdsFrom(source?: RiskThresholds | RiskRule | null): RiskThresholds {
  const values = { ...DEFAULT_THRESHOLDS };
  if (!source) return values;
  for (const field of RULE_FIELDS) {
    values[field.key] = Number(source[field.key]);
  }
  return values;
}

function RuleForm(props: {
  open: boolean;
  rule?: RiskRule | null;
  options: Record<string, Option[]>;
  onClose: () => void;
  onSaved: () => void;
}) {
  if (!props.open) return null;
  return <RuleFormFields {...props} />;
}

function RuleFormFields({
  rule,
  options,
  onClose,
  onSaved,
}: {
  rule?: RiskRule | null;
  options: Record<string, Option[]>;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [name, setName] = useState(() => rule?.name ?? "");
  const [program, setProgram] = useState(() => rule?.program ?? "");
  const [classGroup, setClassGroup] = useState(() => rule?.class_group ?? "");
  const [term, setTerm] = useState(() => rule?.academic_term ?? "");
  const [isActive, setIsActive] = useState(() => rule?.is_active ?? true);
  const [thresholds, setThresholds] = useState<RiskThresholds>(() =>
    thresholdsFrom(rule),
  );
  const [saving, setSaving] = useState(false);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      const body = {
        name,
        program: program || null,
        class_group: classGroup || null,
        academic_term: term || null,
        is_active: isActive,
        ...thresholds,
      };
      await samsRequest({
        url: rule ? `/reports/risk/rules/${rule.id}/` : "/reports/risk/rules/",
        method: rule ? "PATCH" : "POST",
        data: body,
      });
      await toastSuccess(rule ? "แก้ไขกฎความเสี่ยงแล้ว" : "สร้างกฎความเสี่ยงแล้ว");
      onSaved();
      onClose();
    } catch (error) {
      await alertError("บันทึกกฎไม่สำเร็จ", error instanceof ApiError ? error.message : undefined);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-slate-900/50" onClick={() => !saving && onClose()} />
      <form
        onSubmit={(event) => void submit(event)}
        className="relative z-10 max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-xl bg-white p-5 shadow-xl"
      >
        <h2 className="text-lg font-semibold text-slate-800">
          {rule ? "แก้ไขกฎความเสี่ยง" : "สร้างกฎความเสี่ยง"}
        </h2>
        <p className="mt-1 text-xs text-slate-500">
          กฎที่เฉพาะเจาะจงที่สุด (หลักสูตร → กลุ่มเรียน → ภาคการศึกษา) จะถูกใช้ก่อนกฎเริ่มต้นของระบบ
        </p>

        <div className="mt-4 grid gap-3 md:grid-cols-2">
          <div className="flex flex-col gap-1 md:col-span-2">
            <label className="text-xs font-medium text-slate-500">ชื่อกฎ</label>
            <input value={name} onChange={(event) => setName(event.target.value)} required className={inputClass} />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">หลักสูตร</label>
            <select value={program} onChange={(event) => setProgram(event.target.value)} className={inputClass}>
              <option value="">ทั้งระบบ</option>
              {(options.programs ?? []).map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">กลุ่มเรียน</label>
            <select value={classGroup} onChange={(event) => setClassGroup(event.target.value)} className={inputClass}>
              <option value="">ทั้งหมด</option>
              {(options["class-groups"] ?? []).map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">ภาคการศึกษา</label>
            <select value={term} onChange={(event) => setTerm(event.target.value)} className={inputClass}>
              <option value="">ทุกภาคการศึกษา</option>
              {(options["academic-terms"] ?? []).map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>
          <label className="flex items-center gap-2 self-end text-sm text-slate-700">
            <input type="checkbox" checked={isActive} onChange={(event) => setIsActive(event.target.checked)} />
            เปิดใช้งานกฎนี้
          </label>
          {RULE_FIELDS.map((field) => (
            <div key={field.key} className="flex flex-col gap-1">
              <label className="text-xs font-medium text-slate-500">{field.label}</label>
              <input
                type="number"
                min={0}
                step={field.step ?? "1"}
                value={thresholds[field.key]}
                onChange={(event) =>
                  setThresholds((prev) => ({ ...prev, [field.key]: Number(event.target.value) }))
                }
                className={inputClass}
              />
            </div>
          ))}
        </div>

        <div className="mt-5 flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            disabled={saving}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm text-slate-600 hover:bg-slate-50"
          >
            ยกเลิก
          </button>
          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800 disabled:opacity-50"
          >
            {saving ? "กำลังบันทึก…" : "บันทึกกฎ"}
          </button>
        </div>
      </form>
    </div>
  );
}

function RiskRuleSection({ options }: { options: Record<string, Option[]> }) {
  const [rules, setRules] = useState<RiskRule[] | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<RiskRule | null>(null);

  const load = useCallback(async () => {
    try {
      const { data } = await samsRequest<RiskRuleListData>({ url: "/reports/risk/rules/" });
      setRules(data.rules);
    } catch (error) {
      await alertError("โหลดกฎความเสี่ยงไม่สำเร็จ", error instanceof ApiError ? error.message : undefined);
      setRules([]);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      await Promise.resolve();
      if (!cancelled) await load();
    })();
    return () => {
      cancelled = true;
    };
  }, [load]);

  const remove = async (rule: RiskRule) => {
    const confirmed = await confirmDialog({
      title: "ลบกฎความเสี่ยง?",
      text: `กฎ “${rule.name}” จะถูกนำออก และระบบจะกลับไปใช้กฎที่กว้างกว่าหรือค่าเริ่มต้น`,
      confirmText: "ลบกฎ",
    });
    if (!confirmed) return;
    try {
      await samsRequest({ url: `/reports/risk/rules/${rule.id}/`, method: "DELETE" });
      await toastSuccess("ลบกฎความเสี่ยงแล้ว");
      await load();
    } catch (error) {
      await alertError("ลบกฎไม่สำเร็จ", error instanceof ApiError ? error.message : undefined);
    }
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-800">เกณฑ์ประเมินความเสี่ยง (ผู้ดูแลระบบ)</h2>
          <p className="text-xs text-slate-500">
            ค่าเริ่มต้นของระบบ: ปกติ ≥ 90 · เฝ้าระวัง ≥ 80 · เสี่ยง ≥ 70 · เสี่ยงสูง &lt; 70
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setEditTarget(null);
            setFormOpen(true);
          }}
          className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800"
        >
          + สร้างกฎ
        </button>
      </div>

      {rules === null ? (
        <p className="mt-3 animate-pulse text-sm text-slate-500">กำลังโหลดกฎ…</p>
      ) : rules.length === 0 ? (
        <div className="mt-3">
          <EmptyState message="ยังไม่มีกฎเฉพาะ — ระบบใช้ค่าเริ่มต้น 90/80/70 และตัวชี้วัดมาตรฐาน" />
        </div>
      ) : (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs text-slate-500">
              <tr>
                <th className="px-2 py-2">ชื่อกฎ</th>
                <th className="px-2 py-2">ขอบเขต</th>
                <th className="px-2 py-2">เกณฑ์ %</th>
                <th className="px-2 py-2">ตัวชี้วัด</th>
                <th className="px-2 py-2">สถานะ</th>
                <th className="px-2 py-2 text-right">จัดการ</th>
              </tr>
            </thead>
            <tbody>
              {rules.map((rule) => (
                <tr key={rule.id} className="border-b border-slate-100 last:border-0">
                  <td className="px-2 py-2 font-medium text-slate-800">{rule.name}</td>
                  <td className="px-2 py-2 text-xs text-slate-600">
                    {[rule.program_name, rule.class_group_name].filter(Boolean).join(" · ") || "ทั้งระบบ"}
                  </td>
                  <td className="px-2 py-2 tabular-nums">
                    {rule.normal_threshold}/{rule.monitoring_threshold}/{rule.at_risk_threshold}
                  </td>
                  <td className="px-2 py-2 text-xs text-slate-600">
                    ขาดติด {rule.consecutive_absence_threshold} · ขาดบ่อย {rule.frequent_absence_threshold}/
                    {rule.frequent_absence_days} วัน · สาย {rule.late_threshold}
                  </td>
                  <td className="px-2 py-2">
                    <StatusBadge status={rule.is_active ? "active" : "inactive"} />
                  </td>
                  <td className="px-2 py-2">
                    <div className="flex justify-end gap-1.5">
                      <button
                        type="button"
                        onClick={() => {
                          setEditTarget(rule);
                          setFormOpen(true);
                        }}
                        className="rounded-lg border border-blue-200 px-3 py-1.5 text-xs font-medium text-blue-700 hover:bg-blue-50"
                      >
                        แก้ไข
                      </button>
                      <button
                        type="button"
                        onClick={() => void remove(rule)}
                        className="rounded-lg border border-red-200 px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50"
                      >
                        ลบ
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <RuleForm
        open={formOpen}
        rule={editTarget}
        options={options}
        onClose={() => {
          setFormOpen(false);
          setEditTarget(null);
        }}
        onSaved={() => void load()}
      />
    </div>
  );
}

/* ------------------------------------------------------------------------- */
/* Student risk detail                                                        */
/* ------------------------------------------------------------------------- */
function RiskDetailPanel({
  studentId,
  params,
  onClose,
  onOpenCase,
}: {
  studentId: string;
  params: Record<string, string>;
  onClose: () => void;
  onOpenCase: (row: RiskRow) => void;
}) {
  const [detail, setDetail] = useState<RiskRow | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      setLoading(true);
      try {
        const { data } = await samsRequest<RiskRow>({
          url: `/reports/risk/students/${studentId}/`,
          params,
        });
        if (!cancelled) setDetail(data);
      } catch (error) {
        if (!cancelled) {
          await alertError("โหลดรายละเอียดความเสี่ยงไม่สำเร็จ", error instanceof ApiError ? error.message : undefined);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [studentId, params]);

  return (
    <div className="rounded-xl border border-blue-200 bg-blue-50/40 p-4 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <h2 className="text-sm font-semibold text-slate-800">รายละเอียดความเสี่ยงรายนักศึกษา</h2>
        <button
          type="button"
          onClick={onClose}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-50"
        >
          ปิด
        </button>
      </div>

      {loading || !detail ? (
        <p className="mt-3 animate-pulse text-sm text-slate-500">กำลังคำนวณจากฐานข้อมูลจริง…</p>
      ) : (
        <div className="mt-3 space-y-3">
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <span className="font-semibold text-slate-900">{detail.student_code}</span>
            <span className="text-slate-700">{detail.student_name}</span>
            <span className="text-xs text-slate-500">
              {detail.program_name ?? "-"} · {detail.class_group_name ?? "-"} · ชั้นปี {detail.academic_year_level ?? "-"}
            </span>
            {riskBadge(detail.risk_level, detail.risk_level_display)}
            <span className="tabular-nums font-semibold text-slate-800">{detail.attendance_rate.toFixed(2)}%</span>
            <button
              type="button"
              onClick={() => onOpenCase(detail)}
              className="ml-auto rounded-lg bg-blue-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-800"
            >
              เปิดเคสช่วยเหลือ
            </button>
          </div>

          <div className="grid grid-cols-2 gap-2 text-xs text-slate-700 md:grid-cols-4">
            <div className="rounded-lg bg-white p-2">เข้าเรียน <strong className="tabular-nums">{detail.counts.present}</strong></div>
            <div className="rounded-lg bg-white p-2">มาสาย <strong className="tabular-nums">{detail.counts.late}</strong></div>
            <div className="rounded-lg bg-white p-2">ขาด <strong className="tabular-nums">{detail.counts.absent}</strong></div>
            <div className="rounded-lg bg-white p-2">ลา/รออนุมัติ <strong className="tabular-nums">{detail.counts.approved_leave}/{detail.counts.pending_leave}</strong></div>
          </div>

          <div className="rounded-lg bg-white p-3">
            <div className="text-xs font-semibold text-slate-600">เหตุผลที่ถูกประเมิน</div>
            {detail.reasons.length === 0 ? (
              <p className="mt-1 text-sm text-slate-500">ไม่มีเหตุผลเสี่ยงเพิ่มเติม</p>
            ) : (
              <ul className="mt-1 list-disc pl-5 text-sm text-slate-700">
                {detail.reasons.map((reason) => (
                  <li key={reason.code}>{reason.label}</li>
                ))}
              </ul>
            )}
          </div>

          <div className="grid gap-3 lg:grid-cols-2">
            <div className="rounded-lg bg-white p-3">
              <div className="text-xs font-semibold text-slate-600">รายวิชา</div>
              {detail.courses.length === 0 ? (
                <p className="mt-1 text-sm text-slate-500">ไม่มีข้อมูลรายวิชา</p>
              ) : (
                <table className="mt-1 w-full text-left text-xs">
                  <thead className="text-slate-500">
                    <tr>
                      <th className="py-1">รายวิชา</th>
                      <th className="py-1">ขาด</th>
                      <th className="py-1">อัตรา</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.courses.map((course) => (
                      <tr key={course.course_offering_id} className="border-t border-slate-100">
                        <td className="py-1">
                          <span className="font-medium">{course.course_code}</span> {course.course_name}
                        </td>
                        <td className="py-1 tabular-nums">{course.absent}</td>
                        <td className="py-1 tabular-nums">{course.attendance_rate.toFixed(1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
            <div className="rounded-lg bg-white p-3">
              <div className="text-xs font-semibold text-slate-600">รายเดือน</div>
              {detail.monthly.length === 0 ? (
                <p className="mt-1 text-sm text-slate-500">ไม่มีข้อมูลรายเดือน</p>
              ) : (
                <table className="mt-1 w-full text-left text-xs">
                  <thead className="text-slate-500">
                    <tr>
                      <th className="py-1">เดือน</th>
                      <th className="py-1">ขาด</th>
                      <th className="py-1">อัตรา</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.monthly.map((month) => (
                      <tr key={month.period} className="border-t border-slate-100">
                        <td className="py-1">{month.period}</td>
                        <td className="py-1 tabular-nums">{month.absent}</td>
                        <td className="py-1 tabular-nums">{month.attendance_rate.toFixed(1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------------- */
/* Main panel                                                                 */
/* ------------------------------------------------------------------------- */
export default function RiskPanel({ isAdmin = false }: { isAdmin?: boolean }) {
  const [data, setData] = useState<RiskListData | null>(null);
  const [loading, setLoading] = useState(true);
  const [options, setOptions] = useState<Record<string, Option[]>>({});
  const [filters, setFilters] = useState<Record<string, string>>({ risk_level: "at_risk" });
  const [appliedFilters, setAppliedFilters] = useState<Record<string, string>>({ risk_level: "at_risk" });
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [count, setCount] = useState(0);
  const [selectedStudent, setSelectedStudent] = useState<string | null>(null);
  const [caseStudent, setCaseStudent] = useState<{ id: string; student_code?: string; student_name?: string } | null>(null);

  const loadOptionsOnce = useCallback(async () => {
    try {
      const [terms, programs, groups] = await Promise.all([
        loadOptions("academic-terms").catch(() => []),
        loadOptions("programs").catch(() => []),
        loadOptions("class-groups").catch(() => []),
      ]);
      setOptions({ "academic-terms": terms, programs, "class-groups": groups });
    } catch {
      // Filters still work without dropdowns.
    }
  }, []);

  const load = useCallback(async (nextPage: number, nextFilters: Record<string, string>) => {
    setLoading(true);
    try {
      const { data: payload, envelope } = await samsRequest<RiskListData>({
        url: "/reports/risk/students/",
        params: { ...buildParams(nextFilters), page: nextPage, page_size: 20 },
      });
      setData(payload);
      setPage(envelope.pagination?.current ?? nextPage);
      setPages(envelope.pagination?.pages ?? 1);
      setCount(envelope.pagination?.count ?? payload.rows.length);
    } catch (error) {
      await alertError("โหลดรายชื่อนักศึกษาเสี่ยงไม่สำเร็จ", error instanceof ApiError ? error.message : undefined);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void (async () => {
      await Promise.resolve();
      await loadOptionsOnce();
      await load(1, { risk_level: "at_risk" });
    })();
  }, [load, loadOptionsOnce]);

  const apply = (event: React.FormEvent) => {
    event.preventDefault();
    setSelectedStudent(null);
    setAppliedFilters(filters);
    void load(1, filters);
  };

  const clear = () => {
    const next = { risk_level: "at_risk" };
    setFilters(next);
    setAppliedFilters(next);
    setSelectedStudent(null);
    void load(1, next);
  };

  const counts: RiskLevelCounts = data?.counts ?? {
    normal: 0,
    monitoring: 0,
    at_risk: 0,
    high_risk: 0,
  };

  const rows = useMemo(() => data?.rows ?? [], [data]);
  const appliedParams = useMemo(() => buildParams(appliedFilters), [appliedFilters]);

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard label="ปกติ" value={counts.normal} tone="green" />
        <StatCard label="เฝ้าระวัง" value={counts.monitoring} tone="amber" />
        <StatCard label="เสี่ยง" value={counts.at_risk} tone="amber" />
        <StatCard label="เสี่ยงสูง" value={counts.high_risk} tone="red" />
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-blue-100 bg-blue-50 px-4 py-3 text-sm text-blue-900">
        <span className="font-medium">สูตร:</span>
        <code className="rounded bg-white px-2 py-1 text-xs">{data?.formula ?? "-"}</code>
        <span className="ml-auto text-xs text-blue-700">{data?.note ?? ""}</span>
      </div>

      <form onSubmit={apply} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="grid gap-3 md:grid-cols-3">
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">ค้นหารหัส / ชื่อนักศึกษา</label>
            <input
              type="search"
              value={filters.search ?? ""}
              onChange={(event) => setFilters((prev) => ({ ...prev, search: event.target.value }))}
              className={inputClass}
              placeholder="เช่น 640001"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">ระดับความเสี่ยง</label>
            <select
              value={filters.risk_level ?? "at_risk"}
              onChange={(event) => setFilters((prev) => ({ ...prev, risk_level: event.target.value }))}
              className={inputClass}
            >
              {RISK_LEVELS.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>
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
            แสดงรายชื่อ
          </button>
        </div>
      </form>

      <DataTable<RiskRow & { id: string }>
        columns={[
          {
            key: "student",
            label: "นักศึกษา",
            render: (row) => (
              <div>
                <div className="font-medium text-slate-800">{row.student_code}</div>
                <div className="text-xs text-slate-500">{row.student_name}</div>
              </div>
            ),
          },
          {
            key: "scope",
            label: "หลักสูตร / กลุ่มเรียน",
            render: (row) => (
              <div className="text-xs text-slate-600">
                <div>{row.program_name ?? "-"}</div>
                <div>{row.class_group_name ?? "-"} · ชั้นปี {row.academic_year_level ?? "-"}</div>
              </div>
            ),
          },
          {
            key: "rate",
            label: "อัตราเข้าเรียน",
            className: "tabular-nums",
            render: (row) => (
              <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${RISK_TONES[row.risk_level]}`}>
                {row.attendance_rate.toFixed(2)}%
              </span>
            ),
          },
          {
            key: "level",
            label: "ระดับ",
            render: (row) => riskBadge(row.risk_level, row.risk_level_display),
          },
          {
            key: "counts",
            label: "เข้า/สาย/ขาด/ลา",
            className: "tabular-nums",
            render: (row) =>
              `${row.counts.present}/${row.counts.late}/${row.counts.absent}/${row.counts.approved_leave}`,
          },
          {
            key: "reasons",
            label: "เหตุผล",
            render: (row) =>
              row.reasons.length === 0 ? (
                <span className="text-xs text-slate-500">-</span>
              ) : (
                <span className="text-xs text-slate-700" title={row.reasons.map((reason) => reason.label).join("\n")}>
                  {row.reasons[0].label}
                  {row.reasons.length > 1 ? ` +${row.reasons.length - 1}` : ""}
                </span>
              ),
          },
        ]}
        rows={rows.map((row) => ({ ...row, id: row.student_id }))}
        loading={loading}
        emptyMessage="ไม่มีนักศึกษาในระดับความเสี่ยงที่เลือก"
        renderActions={(row) => (
          <>
            <button
              type="button"
              onClick={() => setSelectedStudent(row.student_id)}
              className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              รายละเอียด
            </button>
            <button
              type="button"
              onClick={() =>
                setCaseStudent({
                  id: row.student_id,
                  student_code: row.student_code,
                  student_name: row.student_name,
                })
              }
              className="rounded-lg border border-blue-200 px-3 py-1.5 text-xs font-medium text-blue-700 hover:bg-blue-50"
            >
              เปิดเคส
            </button>
          </>
        )}
      />

      <PaginationControls
        page={page}
        pages={pages}
        count={count}
        onChange={(next) => {
          setSelectedStudent(null);
          void load(next, appliedFilters);
        }}
      />

      {selectedStudent && data ? (
        <RiskDetailPanel
          studentId={selectedStudent}
          params={appliedParams}
          onClose={() => setSelectedStudent(null)}
          onOpenCase={(detail) =>
            setCaseStudent({
              id: detail.student_id,
              student_code: detail.student_code,
              student_name: detail.student_name,
            })
          }
        />
      ) : null}

      <InterventionForm
        open={Boolean(caseStudent)}
        student={caseStudent}
        isAdmin={isAdmin}
        onClose={() => setCaseStudent(null)}
        onSaved={() => void load(page, appliedFilters)}
      />

      {isAdmin ? <RiskRuleSection options={options} /> : null}

      {caseStudent ? (
        <div className="sr-only" aria-live="polite">
          เปิดแบบฟอร์มเคสช่วยเหลือสำหรับ {caseStudent.student_code}
        </div>
      ) : null}
    </div>
  );
}
