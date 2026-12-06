"use client";
/**
 * Student support cases (Reporting Phase 4).
 *
 * Every number and status comes from `/reports/interventions/`; the panel does
 * not invent cases or derive risk locally. Updates are append-only on the
 * server (each PATCH writes a history row) so the UI simply reloads after save.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import DataTable, { PaginationControls } from "@/components/DataTable";
import { EmptyState, StatCard, StatusBadge } from "@/components/ui";
import { api, samsRequest, ApiError } from "@/lib/api";
import { loadOptions, loadUserOptions, type Option } from "@/lib/options";
import { alertError, toastSuccess } from "@/lib/swal";
import type {
  InterventionHistoryRow,
  InterventionListData,
  InterventionRow,
  InterventionStatus,
  RiskLevel,
  RiskLevelFilter,
  StudentProfile,
} from "@/lib/types";

const inputClass =
  "w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100";

const STATUS_OPTIONS: { value: InterventionStatus; label: string }[] = [
  { value: "identified", label: "ระบุความเสี่ยง" },
  { value: "assigned", label: "มอบหมายที่ปรึกษา" },
  { value: "contacting", label: "กำลังติดต่อนักศึกษา" },
  { value: "counseling_scheduled", label: "นัดให้คำปรึกษา" },
  { value: "under_follow_up", label: "ติดตามผล" },
  { value: "resolved", label: "แก้ไขแล้ว" },
  { value: "escalated", label: "ส่งต่อ/ยกระดับ" },
];

const RISK_OPTIONS: { value: RiskLevelFilter; label: string }[] = [
  { value: "all", label: "ทุกระดับ" },
  { value: "high_risk", label: "เสี่ยงสูง" },
  { value: "at_risk", label: "เสี่ยง" },
  { value: "monitoring", label: "เฝ้าระวัง" },
  { value: "normal", label: "ปกติ" },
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

function fmtDate(value: string | null | undefined) {
  if (!value) return "-";
  try {
    return new Date(value).toLocaleString("th-TH", {
      dateStyle: "medium",
      timeStyle: "short",
    });
  } catch {
    return value;
  }
}

function buildParams(filters: Record<string, string>) {
  const params: Record<string, string> = {};
  for (const [key, value] of Object.entries(filters)) {
    if (value) params[key] = value;
  }
  return params;
}

interface StudentOption {
  id: string;
  label: string;
  student_code?: string;
  student_name?: string;
}

/* ------------------------------------------------------------------------- */
/* Create / update form                                                       */
/* ------------------------------------------------------------------------- */
export function InterventionForm(props: {
  open: boolean;
  intervention?: InterventionRow | null;
  student?: { id: string; student_code?: string; student_name?: string } | null;
  isAdmin?: boolean;
  onClose: () => void;
  onSaved: () => void;
}) {
  if (!props.open) return null;
  return <InterventionFormFields {...props} />;
}

function InterventionFormFields({
  intervention,
  student,
  isAdmin = false,
  onClose,
  onSaved,
}: {
  intervention?: InterventionRow | null;
  student?: { id: string; student_code?: string; student_name?: string } | null;
  isAdmin?: boolean;
  onClose: () => void;
  onSaved: () => void;
}) {
  const editing = Boolean(intervention);
  const needsStudentPicker = !editing && !student;
  const [studentId, setStudentId] = useState(
    () => student?.id ?? intervention?.student_id ?? "",
  );
  const [advisorId, setAdvisorId] = useState(
    () => intervention?.assigned_advisor_id ?? "",
  );
  const [status, setStatus] = useState<InterventionStatus>(
    () => intervention?.status ?? "identified",
  );
  const [followUpDate, setFollowUpDate] = useState(
    () => intervention?.follow_up_date ?? "",
  );
  const [notes, setNotes] = useState(() => intervention?.counseling_notes ?? "");
  const [result, setResult] = useState(() => intervention?.follow_up_result ?? "");
  const [saving, setSaving] = useState(false);
  const [students, setStudents] = useState<StudentOption[]>([]);
  const [advisors, setAdvisors] = useState<Option[]>([]);
  const [loadingStudentOptions, setLoadingStudentOptions] = useState(needsStudentPicker);
  const [studentQuery, setStudentQuery] = useState("");
  const [studentPickerLabel, setStudentPickerLabel] = useState(
    () =>
      [student?.student_code, student?.student_name].filter(Boolean).join(" · ") ||
      [intervention?.student_code, intervention?.student_name].filter(Boolean).join(" · ") ||
      "",
  );
  const [advisorInput, setAdvisorInput] = useState("");

  const resolvedAdvisorLabel = useMemo(() => {
    if (!advisorId) return "";
    return advisors.find((item) => item.value === advisorId)?.label ?? "";
  }, [advisorId, advisors]);

  const advisorDisplay = advisorInput || resolvedAdvisorLabel;

  useEffect(() => {
    if (!needsStudentPicker) return;
    let cancelled = false;
    const loadInitial = async () => {
      try {
        const { data } = await api.get<{
          data: { results: StudentProfile[] } | StudentProfile[];
        }>("/students/", { params: { page_size: 50, ordering: "student_code" } });
        const results = Array.isArray(data.data) ? data.data : (data.data?.results ?? []);
        if (!cancelled) {
          setStudents(
            results.map((row) => ({
              id: row.id,
              label: `${row.student_code} · ${row.first_name} ${row.last_name}`.trim(),
              student_code: row.student_code,
              student_name: `${row.first_name} ${row.last_name}`.trim(),
            })),
          );
        }
      } catch {
        if (!cancelled) setStudents([]);
      } finally {
        if (!cancelled) setLoadingStudentOptions(false);
      }
    };
    const id = window.setTimeout(() => {
      setLoadingStudentOptions(true);
      void loadInitial();
    }, 0);
    return () => {
      cancelled = true;
      window.clearTimeout(id);
    };
  }, [needsStudentPicker]);

  useEffect(() => {
    if (!needsStudentPicker) return;
    const query = studentQuery.trim();
    if (query.length < 2) return;
    let cancelled = false;
    const timer = window.setTimeout(() => {
      void (async () => {
        try {
          const { data } = await api.get<{
            data: { results: StudentProfile[] } | StudentProfile[];
          }>("/students/", { params: { search: query, page_size: 30 } });
          const results = Array.isArray(data.data) ? data.data : (data.data?.results ?? []);
          if (!cancelled) {
            setStudents((prev) => {
              const byId = new Map<string, StudentOption>();
              for (const row of prev) byId.set(row.id, row);
              for (const row of results) {
                byId.set(row.id, {
                  id: row.id,
                  label: `${row.student_code} · ${row.first_name} ${row.last_name}`.trim(),
                  student_code: row.student_code,
                  student_name: `${row.first_name} ${row.last_name}`.trim(),
                });
              }
              return [...byId.values()].slice(0, 30);
            });
          }
        } catch {
          // Keep existing options; the user can still pick from the current list.
        }
      })();
    }, 250);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [needsStudentPicker, studentQuery]);

  useEffect(() => {
    if (!isAdmin) return;
    let cancelled = false;
    void (async () => {
      try {
        const rows = await loadUserOptions();
        if (!cancelled) setAdvisors(rows);
      } catch {
        if (!cancelled) setAdvisors([]);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [isAdmin]);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!editing && !studentId) {
      await alertError("กรุณาเลือกนักศึกษา");
      return;
    }
    setSaving(true);
    try {
      if (editing && intervention) {
        const body: Record<string, unknown> = {
          status,
          counseling_notes: notes,
          follow_up_result: result,
          follow_up_date: followUpDate || null,
        };
        if (isAdmin) body.assigned_advisor_id = advisorId || null;
        await samsRequest({
          url: `/reports/interventions/${intervention.id}/`,
          method: "PATCH",
          data: body,
        });
        await toastSuccess("อัปเดตเคสช่วยเหลือแล้ว");
      } else {
        await samsRequest({
          url: "/reports/interventions/",
          method: "POST",
          data: {
            student_id: studentId,
            follow_up_date: followUpDate || undefined,
            counseling_notes: notes,
            assigned_advisor_id: isAdmin ? advisorId || undefined : undefined,
          },
        });
        await toastSuccess("เปิดเคสช่วยเหลือแล้ว");
      }
      onSaved();
      onClose();
    } catch (error) {
      await alertError("บันทึกเคสไม่สำเร็จ", error instanceof ApiError ? error.message : undefined);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-slate-900/50" onClick={() => !saving && onClose()} />
      <form
        onSubmit={(event) => void submit(event)}
        className="relative z-10 max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-xl bg-white p-5 shadow-xl"
      >
        <h2 className="text-lg font-semibold text-slate-800">
          {editing ? "อัปเดตเคสช่วยเหลือ" : "เปิดเคสช่วยเหลือนักศึกษา"}
        </h2>
        <p className="mt-1 text-xs text-slate-500">
          ระบบจะบันทึกประวัติทุกครั้งที่เปลี่ยนสถานะหรือรายละเอียด
        </p>

        <div className="mt-4 grid gap-3">
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">นักศึกษา</label>
            {editing || student ? (
              <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700">
                {intervention?.student_code ?? student?.student_code ?? "-"}{" "}
                {intervention?.student_name ?? student?.student_name ?? ""}
              </div>
            ) : (
              <>
                <input
                  type="text"
                  value={studentPickerLabel}
                  onChange={(event) => {
                    const next = event.target.value;
                    setStudentPickerLabel(next);
                    setStudentQuery(next);
                    const nextTrim = next.trim().toLowerCase();
                    const matched = students.find(
                      (row) => row.label.toLowerCase() === nextTrim || row.student_code?.toLowerCase() === nextTrim,
                    );
                    setStudentId(matched?.id ?? "");
                  }}
                  onBlur={() => {
                    const typed = studentPickerLabel.trim().toLowerCase();
                    const matched = students.find(
                      (row) =>
                        row.label.toLowerCase() === typed || row.student_code?.toLowerCase() === typed,
                    );
                    if (matched) {
                      setStudentId(matched.id);
                      setStudentPickerLabel(matched.label);
                    } else if (!typed) {
                      setStudentId("");
                    }
                  }}
                  list="student-pick-list"
                  className={inputClass}
                  placeholder="พิมพ์รหัสหรือชื่อนักศึกษา แล้วเลือกจากรายการ"
                  autoComplete="off"
                  aria-describedby="student-pick-hint"
                />
                <datalist id="student-pick-list">
                  {students.map((row) => (
                    <option key={row.id} value={row.label} />
                  ))}
                </datalist>
                <p id="student-pick-hint" className="text-[11px] text-slate-500">
                  {loadingStudentOptions ? "กำลังโหลดรายชื่อนักศึกษา…" : "พิมพ์อย่างน้อย 2 ตัวอักษรเพื่อค้นหา แล้วเลือกจากรายการ"}
                </p>
              </>
            )}
          </div>

          {isAdmin && (
            <div className="flex flex-col gap-1">
              <label className="text-xs font-medium text-slate-500">ผู้รับผิดชอบเคส</label>
              <input
                type="text"
                value={advisorDisplay}
                onChange={(event) => {
                  const next = event.target.value;
                  setAdvisorInput(next);
                  const trimmed = next.trim();
                  if (!trimmed) {
                    setAdvisorId("");
                    return;
                  }
                  const matched = advisors.find((item) => item.label.toLowerCase() === trimmed.toLowerCase());
                  setAdvisorId(matched ? matched.value : "");
                }}
                list="advisor-pick-list"
                className={inputClass}
                placeholder="พิมพ์ชื่อผู้ใช้เพื่อค้นหา หรือเลือกจากรายการ"
                autoComplete="off"
              />
              <datalist id="advisor-pick-list">
                {advisors.map((row) => (
                  <option key={row.value} value={row.label} />
                ))}
              </datalist>
              <p className="text-[11px] text-slate-500">
                {advisorId
                  ? "เลือกแล้ว — ลบข้อความเพื่อยกเลิกการมอบหมาย"
                  : "พิมพ์ได้ และต้องเลือกจากรายการ (คลิกหรือเลือกจากตัวเลือก) จึงจะมอบหมายได้"}
              </p>
            </div>
          )}

          {editing && (
            <div className="flex flex-col gap-1">
              <label className="text-xs font-medium text-slate-500">สถานะเคส</label>
              <select
                value={status}
                onChange={(event) => setStatus(event.target.value as InterventionStatus)}
                className={inputClass}
              >
                {STATUS_OPTIONS.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">วันนัดติดตาม</label>
            <input
              type="date"
              value={followUpDate}
              onChange={(event) => setFollowUpDate(event.target.value)}
              className={inputClass}
            />
          </div>

          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">บันทึกการให้คำปรึกษา</label>
            <textarea
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              rows={3}
              maxLength={5000}
              className={inputClass}
              placeholder="สรุปประเด็นที่พูดคุย / ข้อตกลงร่วมกัน"
            />
          </div>

          {editing && (
            <div className="flex flex-col gap-1">
              <label className="text-xs font-medium text-slate-500">ผลการติดตาม</label>
              <textarea
                value={result}
                onChange={(event) => setResult(event.target.value)}
                rows={2}
                maxLength={5000}
                className={inputClass}
              />
            </div>
          )}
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
            {saving ? "กำลังบันทึก…" : editing ? "บันทึกการอัปเดต" : "เปิดเคส"}
          </button>
        </div>
      </form>
    </div>
  );
}

/* ------------------------------------------------------------------------- */
/* Detail + history modals                                                    */
/* ------------------------------------------------------------------------- */
function InterventionDetailModal({
  intervention,
  onClose,
}: {
  intervention: InterventionRow;
  onClose: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-slate-900/50" onClick={onClose} />
      <div className="relative z-10 max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-xl bg-white p-5 shadow-xl">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-800">เคสช่วยเหลือ</h2>
            <p className="text-sm text-slate-600">
              {intervention.student_code} · {intervention.student_name}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-50"
          >
            ปิด
          </button>
        </div>

        <div className="mt-4 grid gap-2 text-sm md:grid-cols-2">
          <div>
            <span className="text-xs text-slate-500">ระดับความเสี่ยง: </span>
            {riskBadge(intervention.risk_level, intervention.risk_level_display)}
          </div>
          <div>
            <span className="text-xs text-slate-500">สถานะ: </span>
            <StatusBadge status={intervention.status} display={intervention.status_display} />
          </div>
          <div>
            <span className="text-xs text-slate-500">ผู้รับผิดชอบ: </span>
            {intervention.assigned_advisor_name ?? "ยังไม่มอบหมาย"}
          </div>
          <div>
            <span className="text-xs text-slate-500">วันนัดติดตาม: </span>
            {intervention.follow_up_date ?? "-"}
          </div>
          <div className="md:col-span-2">
            <span className="text-xs text-slate-500">เหตุผลความเสี่ยง: </span>
            {intervention.risk_reasons.length === 0
              ? "-"
              : intervention.risk_reasons.map((reason) => reason.label).join(" · ")}
          </div>
          {intervention.counseling_notes ? (
            <div className="md:col-span-2">
              <span className="text-xs text-slate-500">บันทึกการให้คำปรึกษา: </span>
              <p className="whitespace-pre-wrap text-slate-700">{intervention.counseling_notes}</p>
            </div>
          ) : null}
          {intervention.follow_up_result ? (
            <div className="md:col-span-2">
              <span className="text-xs text-slate-500">ผลการติดตาม: </span>
              <p className="whitespace-pre-wrap text-slate-700">{intervention.follow_up_result}</p>
            </div>
          ) : null}
          <div>
            <span className="text-xs text-slate-500">เปิดโดย: </span>
            {intervention.created_by ?? "-"}
          </div>
          <div>
            <span className="text-xs text-slate-500">แก้ไขล่าสุด: </span>
            {fmtDate(intervention.updated_at)}
          </div>
        </div>
      </div>
    </div>
  );
}

function InterventionHistoryModal({
  intervention,
  onClose,
}: {
  intervention: InterventionRow;
  onClose: () => void;
}) {
  const [rows, setRows] = useState<InterventionHistoryRow[] | null>(null);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const { data } = await samsRequest<{ rows: InterventionHistoryRow[] }>({
          url: `/reports/interventions/${intervention.id}/history/`,
        });
        if (!cancelled) setRows(data.rows);
      } catch (error) {
        if (!cancelled) {
          await alertError("โหลดประวัติเคสไม่สำเร็จ", error instanceof ApiError ? error.message : undefined);
          setRows([]);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [intervention.id]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-slate-900/50" onClick={onClose} />
      <div className="relative z-10 max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-xl bg-white p-5 shadow-xl">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-800">ประวัติเคสช่วยเหลือ</h2>
            <p className="text-sm text-slate-600">
              {intervention.student_code} · {intervention.student_name}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-50"
          >
            ปิด
          </button>
        </div>

        {rows === null ? (
          <p className="mt-4 animate-pulse text-sm text-slate-500">กำลังโหลดประวัติ…</p>
        ) : rows.length === 0 ? (
          <div className="mt-4">
            <EmptyState message="ยังไม่มีประวัติการดำเนินการ" />
          </div>
        ) : (
          <ol className="mt-4 space-y-3">
            {rows.map((row) => (
              <li key={row.id} className="rounded-lg border border-slate-200 p-3">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <StatusBadge status={row.status} display={row.status_display} />
                  <span className="text-xs text-slate-500">{fmtDate(row.created_at)}</span>
                  <span className="ml-auto text-xs text-slate-500">{row.changed_by ?? "ระบบ"}</span>
                </div>
                {row.note ? <p className="mt-1 text-sm text-slate-700">{row.note}</p> : null}
              </li>
            ))}
          </ol>
        )}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------------- */
/* Main panel                                                                 */
/* ------------------------------------------------------------------------- */
export default function InterventionPanel({
  isAdmin = false,
  fixedStudent,
}: {
  isAdmin?: boolean;
  fixedStudent?: { id: string; student_code?: string; student_name?: string } | null;
}) {
  const [data, setData] = useState<InterventionListData | null>(null);
  const [loading, setLoading] = useState(true);
  const [filters, setFilters] = useState<Record<string, string>>(
    fixedStudent ? { student: fixedStudent.id } : {},
  );
  const [options, setOptions] = useState<Record<string, Option[]>>({});
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [count, setCount] = useState(0);
  const [formOpen, setFormOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<InterventionRow | null>(null);
  const [detailTarget, setDetailTarget] = useState<InterventionRow | null>(null);
  const [historyTarget, setHistoryTarget] = useState<InterventionRow | null>(null);

  const loadOptionsOnce = useCallback(async () => {
    try {
      const [programs, groups] = await Promise.all([
        loadOptions("programs").catch(() => []),
        loadOptions("class-groups").catch(() => []),
      ]);
      setOptions({ programs, "class-groups": groups });
    } catch {
      // Filters still work without dropdowns.
    }
  }, []);

  const load = useCallback(
    async (nextPage = 1, nextFilters: Record<string, string> = filters) => {
      setLoading(true);
      try {
        const { data: payload, envelope } = await samsRequest<InterventionListData>({
          url: "/reports/interventions/",
          params: { ...buildParams(nextFilters), page: nextPage, page_size: 20 },
        });
        setData(payload);
        setPage(envelope.pagination?.current ?? nextPage);
        setPages(envelope.pagination?.pages ?? 1);
        setCount(envelope.pagination?.count ?? payload.rows.length);
      } catch (error) {
        await alertError("โหลดเคสช่วยเหลือไม่สำเร็จ", error instanceof ApiError ? error.message : undefined);
      } finally {
        setLoading(false);
      }
    },
    [filters],
  );

  useEffect(() => {
    void (async () => {
      await Promise.resolve();
      await loadOptionsOnce();
      await load(1, filters);
    })();
    // Only the initial student scope is intentional; filters reload via handlers.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const updateFilter = (key: string, value: string) => {
    const next = { ...filters, [key]: value };
    if (!value) delete next[key];
    setFilters(next);
    void load(1, next);
  };

  const rows = useMemo(
    () => (data?.rows ?? []).map((row) => ({ ...row, id: row.id })),
    [data],
  );

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard label="เคสทั้งหมด" value={count} hint={`${rows.length} รายการในหน้านี้`} />
        <StatCard label="อยู่ระหว่างติดตาม" value={rows.filter((row) => !["resolved", "escalated"].includes(row.status)).length} tone="amber" />
        <StatCard label="แก้ไขแล้ว" value={rows.filter((row) => row.status === "resolved").length} tone="green" />
        <StatCard label="ส่งต่อ/ยกระดับ" value={rows.filter((row) => row.status === "escalated").length} tone="red" />
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="grid gap-3 md:grid-cols-4">
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">ค้นหารหัส / ชื่อนักศึกษา</label>
            <input
              type="search"
              value={filters.search ?? ""}
              onChange={(event) => updateFilter("search", event.target.value)}
              className={inputClass}
              placeholder="เช่น 640001"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">สถานะ</label>
            <select
              value={filters.status ?? ""}
              onChange={(event) => updateFilter("status", event.target.value)}
              className={inputClass}
            >
              <option value="">ทุกสถานะ</option>
              {STATUS_OPTIONS.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">ระดับความเสี่ยง</label>
            <select
              value={filters.risk_level ?? ""}
              onChange={(event) => updateFilter("risk_level", event.target.value)}
              className={inputClass}
            >
              <option value="">ทุกระดับ</option>
              {RISK_OPTIONS.filter((item) => item.value !== "all").map((item) => (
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
              onChange={(event) => updateFilter("program", event.target.value)}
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
        </div>
        <div className="mt-3 flex justify-end gap-2">
          <button
            type="button"
            onClick={() => setFormOpen(true)}
            className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800"
          >
            + เปิดเคสช่วยเหลือ
          </button>
        </div>
      </div>

      <DataTable<InterventionRow>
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
            key: "risk",
            label: "ความเสี่ยง",
            render: (row) => riskBadge(row.risk_level, row.risk_level_display),
          },
          {
            key: "status",
            label: "สถานะ",
            render: (row) => <StatusBadge status={row.status} display={row.status_display} />,
          },
          { key: "advisor", label: "ผู้รับผิดชอบ", render: (row) => row.assigned_advisor_name ?? "-" },
          { key: "follow_up_date", label: "วันนัด", render: (row) => row.follow_up_date ?? "-" },
          { key: "updated_at", label: "แก้ไขล่าสุด", render: (row) => fmtDate(row.updated_at) },
        ]}
        rows={rows}
        loading={loading}
        emptyMessage="ยังไม่มีเคสช่วยเหลือตามตัวกรองที่เลือก"
        renderActions={(row) => (
          <>
            <button
              type="button"
              onClick={() => setDetailTarget(row)}
              className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              ดูข้อมูล
            </button>
            <button
              type="button"
              onClick={() => {
                setEditTarget(row);
                setFormOpen(true);
              }}
              className="rounded-lg border border-blue-200 px-3 py-1.5 text-xs font-medium text-blue-700 hover:bg-blue-50"
            >
              อัปเดต
            </button>
            <button
              type="button"
              onClick={() => setHistoryTarget(row)}
              className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              ประวัติ
            </button>
          </>
        )}
      />

      <PaginationControls page={page} pages={pages} count={count} onChange={(next) => void load(next, filters)} />

      <InterventionForm
        open={formOpen}
        intervention={editTarget}
        student={
          editTarget
            ? null
            : fixedStudent ?? undefined
        }
        isAdmin={isAdmin}
        onClose={() => {
          setFormOpen(false);
          setEditTarget(null);
        }}
        onSaved={() => void load(page, filters)}
      />
      {detailTarget && (
        <InterventionDetailModal intervention={detailTarget} onClose={() => setDetailTarget(null)} />
      )}
      {historyTarget && (
        <InterventionHistoryModal intervention={historyTarget} onClose={() => setHistoryTarget(null)} />
      )}
    </div>
  );
}
