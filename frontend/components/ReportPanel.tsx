"use client";
/**
 * Attendance report panel shared by admin & instructor pages.
 *
 * Filters are applied server-side by `/reports/attendance/` (per-student) or
 * `/reports/attendance/summary/` (aggregated dimension). All numbers are
 * derived from authoritative attendance rows; nothing is calculated from mock
 * data. The CSV download uses the authenticated axios client so the JWT is
 * sent with the request (a plain window.open would be rejected with 401).
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { StatusBadge } from "@/components/ui";
import DataTable, { PaginationControls } from "@/components/DataTable";
import {
  ComparisonPanel,
  OfferingDetailPanel,
  StudentDetailPanel,
} from "@/components/ReportDrilldown";
import { api, samsRequest, ApiError } from "@/lib/api";
import { loadOptions, type Option } from "@/lib/options";
import { alertError } from "@/lib/swal";
import type {
  AttendanceReportData,
  ReportDimension,
  ReportSummaryData,
  ReportSummaryRow,
} from "@/lib/types";

const inputClass =
  "w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100";

const DIMENSIONS: { value: ReportDimension; label: string }[] = [
  { value: "course", label: "รายวิชาที่เปิดสอน" },
  { value: "class_group", label: "กลุ่มเรียน" },
  { value: "program", label: "หลักสูตร" },
  { value: "month", label: "รายเดือน" },
  { value: "term", label: "ภาคการศึกษา" },
  { value: "academic_year", label: "ปีการศึกษา" },
];

type Mode = "students" | "summary" | "comparison";

export default function ReportPanel() {
  const [report, setReport] = useState<AttendanceReportData | null>(null);
  const [summary, setSummary] = useState<ReportSummaryData | null>(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [options, setOptions] = useState<Record<string, Option[]>>({});
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [mode, setMode] = useState<Mode>("students");
  const [dimension, setDimension] = useState<ReportDimension>("course");
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [count, setCount] = useState(0);
  const [selectedStudent, setSelectedStudent] = useState<string | null>(null);
  const [selectedOffering, setSelectedOffering] = useState<string | null>(null);

  const update = (key: string, value: string) =>
    setFilters((prev) => ({ ...prev, [key]: value }));

  const buildParams = (source: Record<string, string>) => {
    const params: Record<string, string> = {};
    for (const [key, value] of Object.entries(source)) {
      if (value) params[key] = value;
    }
    return params;
  };

  // Stable object for the drill-down panels. Only committed filters (after
  // pressing "แสดงรายงาน") are used, so typing in the form does not refetch
  // an open drill-down panel on every keystroke.
  const [appliedFilters, setAppliedFilters] = useState<Record<string, string>>({});
  const appliedParams = useMemo(() => {
    const params: Record<string, string> = {};
    for (const [key, value] of Object.entries(appliedFilters)) {
      if (value) params[key] = value;
    }
    return params;
  }, [appliedFilters]);

  const loadStudentOptions = useCallback(async () => {
    try {
      const [terms, offerings, programs, groups, courses] = await Promise.all([
        loadOptions("academic-terms").catch(() => []),
        loadOptions("course-offerings").catch(() => []),
        loadOptions("programs").catch(() => []),
        loadOptions("class-groups").catch(() => []),
        loadOptions("courses").catch(() => []),
      ]);
      setOptions({
        "academic-terms": terms,
        "course-offerings": offerings,
        programs,
        "class-groups": groups,
        courses,
      });
    } catch {
      // Filters still work without the optional dropdown lists.
    }
  }, []);

  const loadStudents = useCallback(async (applyFilters: Record<string, string>, nextPage = 1) => {
    try {
      const { data, envelope } = await samsRequest<AttendanceReportData>({
        url: "/reports/attendance/",
        params: { ...buildParams(applyFilters), page: nextPage, page_size: 20 },
        method: "GET",
      });
      setReport(data);
      setPage(envelope.pagination?.current ?? nextPage);
      setPages(envelope.pagination?.pages ?? 1);
      setCount(envelope.pagination?.count ?? data.rows.length);
      setLoading(false);
    } catch (error) {
      await alertError("โหลดรายงานไม่สำเร็จ", error instanceof ApiError ? error.message : undefined);
      setLoading(false);
    }
  }, []);

  const loadSummary = useCallback(
    async (applyFilters: Record<string, string>, nextDimension: ReportDimension) => {
      try {
        const { data } = await samsRequest<ReportSummaryData>({
          url: "/reports/attendance/summary/",
          params: { ...buildParams(applyFilters), dimension: nextDimension },
          method: "GET",
        });
        setSummary(data);
        setLoading(false);
      } catch (error) {
        await alertError("โหลดรายงานสรุปไม่สำเร็จ", error instanceof ApiError ? error.message : undefined);
        setLoading(false);
      }
    },
    [],
  );

  useEffect(() => {
    void (async () => {
      await Promise.resolve(); // yield before setState (react-hooks/set-state-in-effect)
      await loadStudentOptions();
      await loadStudents({}, 1);
    })();
  }, [loadStudentOptions, loadStudents]);

  const apply = async (event: React.FormEvent) => {
    event.preventDefault();
    setAppliedFilters(filters);
    setSelectedStudent(null);
    setSelectedOffering(null);
    if (mode === "comparison") return;
    setLoading(true);
    if (mode === "students") await loadStudents(filters, 1);
    else await loadSummary(filters, dimension);
  };

  const switchMode = async (next: Mode) => {
    if (next === mode) return;
    setMode(next);
    setSelectedStudent(null);
    setSelectedOffering(null);
    if (next === "comparison") {
      setLoading(false);
      return;
    }
    setLoading(true);
    if (next === "students") await loadStudents(appliedFilters, 1);
    else await loadSummary(appliedFilters, dimension);
  };

  const changeDimension = async (next: ReportDimension) => {
    setDimension(next);
    setSelectedOffering(null);
    setLoading(true);
    await loadSummary(appliedFilters, next);
  };

  const clearFilters = async () => {
    setFilters({});
    setAppliedFilters({});
    setSelectedStudent(null);
    setSelectedOffering(null);
    if (mode === "comparison") return;
    setLoading(true);
    if (mode === "students") await loadStudents({}, 1);
    else await loadSummary({}, dimension);
  };

  const goToPage = async (nextPage: number) => {
    setSelectedStudent(null);
    setLoading(true);
    await loadStudents(appliedFilters, nextPage);
  };

  const exportCsv = async () => {
    setExporting(true);
    try {
      const response = await api.get("/reports/attendance/export/", {
        params: appliedParams,
        responseType: "blob",
      });
      const url = URL.createObjectURL(new Blob([response.data], { type: "text/csv;charset=utf-8" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = "attendance_report.csv";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      await alertError("ส่งออกรายงานไม่สำเร็จ", error instanceof ApiError ? error.message : undefined);
    } finally {
      setExporting(false);
    }
  };

  const summaryRows = (summary?.rows ?? []).map((row) => ({ ...row, id: row.key }));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => void switchMode("students")}
          className={`rounded-lg px-4 py-2 text-sm font-medium ${
            mode === "students" ? "bg-blue-700 text-white" : "border border-slate-300 text-slate-600 hover:bg-slate-50"
          }`}
        >
          รายนักศึกษา
        </button>
        <button
          type="button"
          onClick={() => void switchMode("summary")}
          className={`rounded-lg px-4 py-2 text-sm font-medium ${
            mode === "summary" ? "bg-blue-700 text-white" : "border border-slate-300 text-slate-600 hover:bg-slate-50"
          }`}
        >
          สรุปตามมิติ
        </button>
        <button
          type="button"
          onClick={() => void switchMode("comparison")}
          className={`rounded-lg px-4 py-2 text-sm font-medium ${
            mode === "comparison" ? "bg-blue-700 text-white" : "border border-slate-300 text-slate-600 hover:bg-slate-50"
          }`}
        >
          เปรียบเทียบช่วงเวลา
        </button>
        {mode === "summary" && (
          <select
            value={dimension}
            onChange={(e) => void changeDimension(e.target.value as ReportDimension)}
            className="ml-auto w-full rounded-lg border border-slate-300 px-3 py-2 text-sm md:w-64"
          >
            {DIMENSIONS.map((item) => (
              <option key={item.value} value={item.value}>
                สรุปตาม: {item.label}
              </option>
            ))}
          </select>
        )}
      </div>

      <form onSubmit={(e) => void apply(e)} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="grid gap-3 md:grid-cols-3">
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">ค้นหารหัส / ชื่อนักศึกษา</label>
            <input
              type="search"
              value={filters.search ?? ""}
              onChange={(e) => update("search", e.target.value)}
              placeholder="เช่น 640001 หรือ สมชาย"
              className={inputClass}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">ภาคการศึกษา</label>
            <select value={filters.term ?? ""} onChange={(e) => update("term", e.target.value)} className={inputClass}>
              <option value="">ทั้งหมด</option>
              {(options["academic-terms"] ?? []).map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">ปีการศึกษา</label>
            <input
              type="number"
              min={2500}
              max={2700}
              value={filters.academic_year ?? ""}
              onChange={(e) => update("academic_year", e.target.value)}
              placeholder="เช่น 2569"
              className={inputClass}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">ภาคเรียน</label>
            <select value={filters.semester ?? ""} onChange={(e) => update("semester", e.target.value)} className={inputClass}>
              <option value="">ทั้งหมด</option>
              <option value="1">ภาคเรียนที่ 1</option>
              <option value="2">ภาคเรียนที่ 2</option>
              <option value="3">ภาคเรียนฤดูร้อน</option>
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">รายวิชา</label>
            <select value={filters.course ?? ""} onChange={(e) => update("course", e.target.value)} className={inputClass}>
              <option value="">ทั้งหมด</option>
              {(options.courses ?? []).map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">รายวิชาที่เปิดสอน</label>
            <select
              value={filters.course_offering ?? ""}
              onChange={(e) => update("course_offering", e.target.value)}
              className={inputClass}
            >
              <option value="">ทั้งหมด</option>
              {(options["course-offerings"] ?? []).map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">หลักสูตร</label>
            <select value={filters.program ?? ""} onChange={(e) => update("program", e.target.value)} className={inputClass}>
              <option value="">ทั้งหมด</option>
              {(options.programs ?? []).map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">กลุ่มเรียน</label>
            <select
              value={filters.class_group ?? ""}
              onChange={(e) => update("class_group", e.target.value)}
              className={inputClass}
            >
              <option value="">ทั้งหมด</option>
              {(options["class-groups"] ?? []).map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">ชั้นปี</label>
            <select value={filters.class_year ?? ""} onChange={(e) => update("class_year", e.target.value)} className={inputClass}>
              <option value="">ทั้งหมด</option>
              {[1, 2, 3, 4].map((year) => (
                <option key={year} value={year}>
                  ชั้นปีที่ {year}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">เดือน</label>
            <input
              type="month"
              value={filters.month ?? ""}
              onChange={(e) => update("month", e.target.value)}
              className={inputClass}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">วันที่เริ่มนับ</label>
            <input
              type="date"
              value={filters.date_from ?? ""}
              onChange={(e) => update("date_from", e.target.value)}
              className={inputClass}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-500">วันสิ้นสุดช่วงนับ</label>
            <input
              type="date"
              value={filters.date_to ?? ""}
              onChange={(e) => update("date_to", e.target.value)}
              className={inputClass}
            />
          </div>
        </div>
        <div className="mt-3 flex flex-wrap justify-end gap-2">
          <button
            type="button"
            onClick={() => void clearFilters()}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm text-slate-600 hover:bg-slate-50"
          >
            ล้างตัวกรอง
          </button>
          <button type="submit" className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800">
            แสดงรายงาน
          </button>
          {mode === "students" && (
            <button
              type="button"
              onClick={() => void exportCsv()}
              disabled={exporting || !report || report.rows.length === 0}
              className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              {exporting ? "กำลังส่งออก…" : "⤓ ส่งออก CSV (ป้องกัน Formula Injection)"}
            </button>
          )}
        </div>
      </form>

      {loading ? (
        <p className="animate-pulse text-slate-500">กำลังคำนวณรายงานจากฐานข้อมูลจริง…</p>
      ) : mode === "comparison" ? (
        <ComparisonPanel params={appliedParams} />
      ) : mode === "students" ? (
        !report ? (
          <p className="text-sm text-slate-500">ไม่มีข้อมูลรายงาน</p>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-3 rounded-xl border border-blue-100 bg-blue-50 px-4 py-3 text-sm text-blue-900">
              <span className="font-medium">สูตร:</span>
              <code className="rounded bg-white px-2 py-1 text-xs">{report.formula}</code>
              <span className="ml-auto text-xs text-blue-700">{report.note}</span>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm shadow-sm">
              คาบที่นับอยู่ในรายงาน: <strong className="tabular-nums">{report.total_closed_sessions}</strong> คาบ (ปิดแล้วเท่านั้น)
            </div>
            <DataTable<{
              id: string;
              student_code: string;
              student_name: string;
              program_name: string | null;
              class_group_name: string | null;
              present: number;
              late: number;
              absent: number;
              excused: number;
              eligible_sessions: number;
              attendance_rate: number;
            }>
              columns={[
                { key: "student_code", label: "รหัสนักศึกษา" },
                { key: "student_name", label: "ชื่อ-นามสกุล" },
                { key: "program_name", label: "หลักสูตร" },
                { key: "class_group_name", label: "กลุ่มเรียน" },
                { key: "present", label: "เข้าเรียน", className: "tabular-nums" },
                { key: "late", label: "มาสาย", className: "tabular-nums" },
                { key: "absent", label: "ขาดเรียน", className: "tabular-nums" },
                { key: "excused", label: "ลา", className: "tabular-nums" },
                { key: "eligible_sessions", label: "คาบที่นับ", className: "tabular-nums" },
                {
                  key: "rate-drop",
                  label: "อัตราการเข้าเรียน",
                  className: "tabular-nums",
                  render: (row) => {
                    const tone =
                      row.attendance_rate >= 80
                        ? "bg-emerald-100 text-emerald-800"
                        : row.attendance_rate >= 60
                          ? "bg-amber-100 text-amber-800"
                          : "bg-red-100 text-red-800";
                    return (
                      <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${tone}`}>
                        {row.attendance_rate.toFixed(2)}%
                      </span>
                    );
                  },
                },
                {
                  key: "badge",
                  label: "ภาระเช็คชื่อ",
                  render: (row) =>
                    row.eligible_sessions === 0 ? (
                      <StatusBadge status="inactive" display="ไม่มีข้อมูล" />
                    ) : row.attendance_rate >= 80 ? (
                      <StatusBadge status="present" />
                    ) : row.attendance_rate >= 60 ? (
                      <StatusBadge status="late" display="ระวังขาดเรียน" />
                    ) : (
                      <StatusBadge status="absent" />
                    ),
                },
              ]}
              rows={report.rows.map((r) => ({ ...r, id: r.student_id }))}
              emptyMessage="ยังไม่มีรายการ — ลองปรับช่วงวันที่หรือรายวิชาที่เลือก"
              renderActions={(row) => (
                <button
                  type="button"
                  onClick={() => setSelectedStudent(row.id)}
                  className="rounded-lg border border-blue-200 px-3 py-1.5 text-xs font-medium text-blue-700 hover:bg-blue-50"
                >
                  ดูรายละเอียด
                </button>
              )}
            />
            <PaginationControls page={page} pages={pages} count={count} onChange={(next) => void goToPage(next)} />
            {selectedStudent && (
              <StudentDetailPanel
                studentId={selectedStudent}
                params={appliedParams}
                onClose={() => setSelectedStudent(null)}
              />
            )}
          </>
        )
      ) : !summary ? (
        <p className="text-sm text-slate-500">ไม่มีข้อมูลรายงานสรุป</p>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-blue-100 bg-blue-50 px-4 py-3 text-sm text-blue-900">
            <span className="font-medium">สูตร:</span>
            <code className="rounded bg-white px-2 py-1 text-xs">{summary.formula}</code>
            <span className="ml-auto text-xs text-blue-700">{summary.note}</span>
          </div>
          <DataTable<ReportSummaryRow & { id: string }>
            columns={[
              {
                key: "label",
                label: "มิติ",
                render: (row) => (
                  <div>
                    <div className="font-medium text-slate-800">{row.label}</div>
                    {row.sublabel ? <div className="text-xs text-slate-500">{row.sublabel}</div> : null}
                  </div>
                ),
              },
              { key: "sessions", label: "คาบ", className: "tabular-nums" },
              { key: "students", label: "นักศึกษา", className: "tabular-nums" },
              { key: "present", label: "เข้าเรียน", className: "tabular-nums" },
              { key: "late", label: "มาสาย", className: "tabular-nums" },
              { key: "absent", label: "ขาดเรียน", className: "tabular-nums" },
              { key: "excused", label: "ลา", className: "tabular-nums" },
              {
                key: "attendance_rate",
                label: "อัตราเข้าเรียน",
                className: "tabular-nums",
                render: (row) => {
                  const tone =
                    row.attendance_rate >= 80
                      ? "bg-emerald-100 text-emerald-800"
                      : row.attendance_rate >= 60
                        ? "bg-amber-100 text-amber-800"
                        : "bg-red-100 text-red-800";
                  return (
                    <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${tone}`}>
                      {row.attendance_rate.toFixed(2)}%
                    </span>
                  );
                },
              },
              {
                key: "absence_rate",
                label: "อัตราขาด",
                className: "tabular-nums",
                render: (row) => `${row.absence_rate.toFixed(2)}%`,
              },
            ]}
            rows={summaryRows}
            emptyMessage="ยังไม่มีข้อมูลตามตัวกรองที่เลือก"
            renderActions={
              dimension === "course"
                ? (row) => (
                    <button
                      type="button"
                      onClick={() => setSelectedOffering(row.id)}
                      className="rounded-lg border border-emerald-200 px-3 py-1.5 text-xs font-medium text-emerald-700 hover:bg-emerald-50"
                    >
                      เจาะดูรายวิชา
                    </button>
                  )
                : undefined
            }
          />
          {selectedOffering && (
            <OfferingDetailPanel
              offeringId={selectedOffering}
              params={appliedParams}
              onClose={() => setSelectedOffering(null)}
              onSelectStudent={(studentId) => setSelectedStudent(studentId)}
            />
          )}
          {selectedStudent && (
            <StudentDetailPanel
              studentId={selectedStudent}
              params={appliedParams}
              onClose={() => setSelectedStudent(null)}
            />
          )}
        </>
      )}
    </div>
  );
}
