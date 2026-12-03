"use client";
/**
 * Drill-down panels for the reporting module (Phase 2).
 *
 * Every figure is fetched from the backend report services — students and
 * offering panels are opened from an existing report row, so they always match
 * the filters that produced that row.
 */
import { useEffect, useState } from "react";
import DataTable from "@/components/DataTable";
import { EmptyState, StatCard, StatusBadge } from "@/components/ui";
import { ApiError, samsRequest } from "@/lib/api";
import { formatThaiDate } from "@/lib/format";
import { alertError } from "@/lib/swal";
import type {
  OfferingReportDetail,
  ReportComparisonData,
  ReportComparisonMode,
  ReportComparisonRow,
  ReportSummaryRow,
  StudentReportDetail,
} from "@/lib/types";

type Params = Record<string, string>;

function rateBadge(rate: number) {
  const tone =
    rate >= 80
      ? "bg-emerald-100 text-emerald-800"
      : rate >= 60
        ? "bg-amber-100 text-amber-800"
        : "bg-red-100 text-red-800";
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums ${tone}`}>
      {rate.toFixed(2)}%
    </span>
  );
}

function Delta({
  value,
  goodWhenPositive,
  suffix = " pp",
}: {
  value: number | null;
  goodWhenPositive: boolean;
  suffix?: string;
}) {
  if (value === null || value === undefined) {
    return <span className="text-slate-400">—</span>;
  }
  if (Math.abs(value) < 0.005) {
    return <span className="text-slate-500">0.00{suffix}</span>;
  }
  const good = value > 0 === goodWhenPositive;
  return (
    <span className={`font-medium tabular-nums ${good ? "text-emerald-700" : "text-red-700"}`}>
      {value > 0 ? "▲ +" : "▼ "}
      {value.toFixed(2)}
      {suffix}
    </span>
  );
}

function PanelHeader({
  title,
  subtitle,
  onClose,
}: {
  title: string;
  subtitle?: string;
  onClose: () => void;
}) {
  return (
    <div className="flex items-start justify-between gap-3">
      <div>
        <h3 className="text-base font-semibold text-slate-900">{title}</h3>
        {subtitle ? <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p> : null}
      </div>
      <button
        type="button"
        onClick={onClose}
        className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-50"
      >
        ปิด
      </button>
    </div>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return <h4 className="text-sm font-semibold text-slate-800">{children}</h4>;
}

function summaryRows(rows: ReportSummaryRow[]) {
  return rows.map((row) => ({ ...row, id: row.key }));
}

export function StudentDetailPanel({
  studentId,
  params,
  onClose,
}: {
  studentId: string;
  params: Params;
  onClose: () => void;
}) {
  const [detail, setDetail] = useState<StudentReportDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      setLoading(true);
      try {
        const { data } = await samsRequest<StudentReportDetail>({
          url: `/reports/students/${studentId}/`,
          params,
          method: "GET",
        });
        if (!cancelled) setDetail(data);
      } catch (error) {
        if (!cancelled) {
          await alertError(
            "โหลดรายละเอียดนักศึกษาไม่สำเร็จ",
            error instanceof ApiError ? error.message : undefined,
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [studentId, params]);

  if (loading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-500 shadow-sm">
        กำลังโหลดรายละเอียดนักศึกษา…
      </div>
    );
  }
  if (!detail) return null;

  return (
    <div className="space-y-3 rounded-xl border border-blue-200 bg-blue-50/40 p-4 shadow-sm">
      <PanelHeader
        title={`${detail.student.full_name} (${detail.student.student_code})`}
        subtitle={[
          detail.student.program_name ?? "ไม่ระบุหลักสูตร",
          detail.student.class_group_name ?? "ไม่ระบุกลุ่มเรียน",
          detail.student.academic_year_level
            ? `ชั้นปีที่ ${detail.student.academic_year_level}`
            : null,
        ]
          .filter(Boolean)
          .join(" · ")}
        onClose={onClose}
      />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <StatCard label="อัตราการเข้าเรียน" value={`${detail.totals.attendance_rate.toFixed(2)}%`} tone={detail.totals.attendance_rate >= 80 ? "green" : detail.totals.attendance_rate >= 60 ? "amber" : "red"} />
        <StatCard label="เข้าเรียน" value={detail.totals.present} tone="green" />
        <StatCard label="มาสาย" value={detail.totals.late} tone="amber" />
        <StatCard label="ขาดเรียน" value={detail.totals.absent} tone="red" />
        <StatCard label="ลา (excused)" value={detail.totals.excused} tone="blue" />
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <SectionTitle>
          สถิติรายวิชา ({detail.courses.length} รายวิชา · {detail.totals.sessions} คาบที่ปิดแล้ว)
        </SectionTitle>
        <div className="mt-3">
          {detail.courses.length === 0 ? (
            <EmptyState message="ยังไม่มีข้อมูลการเช็คชื่อตามตัวกรองที่เลือก" />
          ) : (
            <DataTable<ReportSummaryRow & { id: string }>
              columns={[
                {
                  key: "label",
                  label: "รายวิชา",
                  render: (row) => (
                    <div>
                      <div className="font-medium text-slate-800">{row.label}</div>
                      {row.sublabel ? (
                        <div className="text-xs text-slate-500">{row.sublabel}</div>
                      ) : null}
                    </div>
                  ),
                },
                { key: "sessions", label: "คาบ", className: "tabular-nums" },
                { key: "present", label: "เข้าเรียน", className: "tabular-nums" },
                { key: "late", label: "มาสาย", className: "tabular-nums" },
                { key: "absent", label: "ขาด", className: "tabular-nums" },
                { key: "excused", label: "ลา", className: "tabular-nums" },
                {
                  key: "rate",
                  label: "อัตราเข้าเรียน",
                  render: (row) => rateBadge(row.attendance_rate),
                },
              ]}
              rows={summaryRows(detail.courses)}
              emptyMessage="ยังไม่มีข้อมูล"
            />
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <SectionTitle>แนวโน้มรายเดือน</SectionTitle>
        <div className="mt-3">
          {detail.monthly.length === 0 ? (
            <EmptyState message="ยังไม่มีข้อมูลรายเดือน" />
          ) : (
            <DataTable<ReportSummaryRow & { id: string }>
              columns={[
                { key: "period", label: "เดือน" },
                { key: "sessions", label: "คาบ", className: "tabular-nums" },
                { key: "present", label: "เข้าเรียน", className: "tabular-nums" },
                { key: "absent", label: "ขาด", className: "tabular-nums" },
                {
                  key: "rate",
                  label: "อัตราเข้าเรียน",
                  render: (row) => rateBadge(row.attendance_rate),
                },
              ]}
              rows={summaryRows(detail.monthly)}
              emptyMessage="ยังไม่มีข้อมูล"
            />
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <SectionTitle>
          ประวัติการลา — อนุมัติแล้ว {detail.leave_totals.approved_requests} คำร้อง
          (ป่วย {detail.leave_totals.sick_days} วัน · กิจ {detail.leave_totals.personal_days} วัน ·
          อื่น ๆ {detail.leave_totals.other_days} วัน)
        </SectionTitle>
        <div className="mt-3">
          {detail.leaves.length === 0 ? (
            <EmptyState message="ยังไม่มีประวัติการลา" />
          ) : (
            <DataTable<StudentReportDetail["leaves"][number]>
              columns={[
                { key: "leave_type_display", label: "ประเภท" },
                {
                  key: "dates",
                  label: "ช่วงวันที่",
                  render: (row) =>
                    `${formatThaiDate(row.start_date)} – ${formatThaiDate(row.end_date)}`,
                },
                { key: "days", label: "จำนวนวัน", className: "tabular-nums" },
                {
                  key: "status",
                  label: "สถานะ",
                  render: (row) => (
                    <StatusBadge status={row.status} display={row.status_display} />
                  ),
                },
                { key: "reason", label: "เหตุผล" },
              ]}
              rows={detail.leaves}
              emptyMessage="ยังไม่มีประวัติการลา"
            />
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <SectionTitle>ประวัติการเช็คชื่อล่าสุด 20 รายการ</SectionTitle>
        <div className="mt-3">
          {detail.recent_records.length === 0 ? (
            <EmptyState message="ยังไม่มีประวัติการเช็คชื่อ" />
          ) : (
            <DataTable<StudentReportDetail["recent_records"][number]>
              columns={[
                {
                  key: "session_date",
                  label: "วันที่",
                  render: (row) => formatThaiDate(row.session_date),
                },
                {
                  key: "course",
                  label: "รายวิชา",
                  render: (row) => `${row.course_code} — ${row.course_name}`,
                },
                {
                  key: "status",
                  label: "สถานะ",
                  render: (row) => (
                    <StatusBadge status={row.status} display={row.status_display} />
                  ),
                },
              ]}
              rows={detail.recent_records}
              emptyMessage="ยังไม่มีประวัติการเช็คชื่อ"
            />
          )}
        </div>
        <p className="mt-2 text-xs text-slate-500">{detail.note}</p>
      </div>
    </div>
  );
}

export function OfferingDetailPanel({
  offeringId,
  params,
  onClose,
  onSelectStudent,
}: {
  offeringId: string;
  params: Params;
  onClose: () => void;
  onSelectStudent?: (studentId: string) => void;
}) {
  const [detail, setDetail] = useState<OfferingReportDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      setLoading(true);
      try {
        const { data } = await samsRequest<OfferingReportDetail>({
          url: `/reports/offerings/${offeringId}/`,
          params,
          method: "GET",
        });
        if (!cancelled) setDetail(data);
      } catch (error) {
        if (!cancelled) {
          await alertError(
            "โหลดรายละเอียดรายวิชาไม่สำเร็จ",
            error instanceof ApiError ? error.message : undefined,
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [offeringId, params]);

  if (loading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-500 shadow-sm">
        กำลังโหลดรายละเอียดรายวิชา…
      </div>
    );
  }
  if (!detail) return null;

  return (
    <div className="space-y-3 rounded-xl border border-emerald-200 bg-emerald-50/40 p-4 shadow-sm">
      <PanelHeader
        title={`${detail.offering.course_code} — ${detail.offering.course_name}`}
        subtitle={[
          `${detail.offering.academic_year}/${detail.offering.semester}`,
          detail.offering.class_group_name ?? "ไม่ระบุกลุ่มเรียน",
          detail.offering.instructors.length
            ? `ผู้สอน: ${detail.offering.instructors.join(", ")}`
            : null,
          `ลงทะเบียน ${detail.offering.enrolled} คน`,
        ]
          .filter(Boolean)
          .join(" · ")}
        onClose={onClose}
      />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <StatCard label="อัตราการเข้าเรียน" value={`${detail.totals.attendance_rate.toFixed(2)}%`} tone={detail.totals.attendance_rate >= 80 ? "green" : detail.totals.attendance_rate >= 60 ? "amber" : "red"} />
        <StatCard label="คาบที่ปิดแล้ว" value={detail.totals.sessions} tone="blue" />
        <StatCard label="เข้าเรียน" value={detail.totals.present} tone="green" />
        <StatCard label="มาสาย" value={detail.totals.late} tone="amber" />
        <StatCard label="ขาดเรียน" value={detail.totals.absent} tone="red" />
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <SectionTitle>รายคาบเรียน</SectionTitle>
        <div className="mt-3">
          {detail.sessions.length === 0 ? (
            <EmptyState message="ยังไม่มีคาบเรียนที่ปิดแล้วตามตัวกรอง" />
          ) : (
            <DataTable<ReportSummaryRow & { id: string }>
              columns={[
                {
                  key: "session_date",
                  label: "วันที่",
                  render: (row) => formatThaiDate(row.session_date ?? row.label),
                },
                { key: "students", label: "นักศึกษา", className: "tabular-nums" },
                { key: "present", label: "เข้าเรียน", className: "tabular-nums" },
                { key: "late", label: "มาสาย", className: "tabular-nums" },
                { key: "absent", label: "ขาด", className: "tabular-nums" },
                { key: "excused", label: "ลา", className: "tabular-nums" },
                {
                  key: "rate",
                  label: "อัตราเข้าเรียน",
                  render: (row) => rateBadge(row.attendance_rate),
                },
              ]}
              rows={summaryRows(detail.sessions)}
              emptyMessage="ยังไม่มีคาบเรียน"
            />
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <SectionTitle>รายนักศึกษา</SectionTitle>
        <div className="mt-3">
          {detail.students.length === 0 ? (
            <EmptyState message="ยังไม่มีข้อมูลนักศึกษา" />
          ) : (
            <DataTable<(typeof detail.students)[number] & { id: string }>
              columns={[
                { key: "student_code", label: "รหัสนักศึกษา" },
                { key: "student_name", label: "ชื่อ-นามสกุล" },
                { key: "program_name", label: "หลักสูตร" },
                { key: "class_group_name", label: "กลุ่มเรียน" },
                { key: "present", label: "เข้าเรียน", className: "tabular-nums" },
                { key: "late", label: "มาสาย", className: "tabular-nums" },
                { key: "absent", label: "ขาด", className: "tabular-nums" },
                { key: "excused", label: "ลา", className: "tabular-nums" },
                {
                  key: "rate",
                  label: "อัตราเข้าเรียน",
                  render: (row) => rateBadge(row.attendance_rate),
                },
              ]}
              rows={detail.students.map((row) => ({ ...row, id: row.student_id }))}
              emptyMessage="ยังไม่มีข้อมูลนักศึกษา"
              renderActions={
                onSelectStudent
                  ? (row) => (
                      <button
                        type="button"
                        onClick={() => onSelectStudent(row.id)}
                        className="rounded-lg border border-blue-200 px-3 py-1.5 text-xs font-medium text-blue-700 hover:bg-blue-50"
                      >
                        ดูรายละเอียด
                      </button>
                    )
                  : undefined
              }
            />
          )}
        </div>
        <p className="mt-2 text-xs text-slate-500">{detail.note}</p>
      </div>
    </div>
  );
}

const COMPARISON_MODES: { value: ReportComparisonMode; label: string }[] = [
  { value: "month", label: "เดือนต่อเดือน" },
  { value: "term", label: "ภาคต่อภาค" },
  { value: "year", label: "ปีต่อปี" },
];

export function ComparisonPanel({ params }: { params: Params }) {
  const [mode, setMode] = useState<ReportComparisonMode>("month");
  const [data, setData] = useState<ReportComparisonData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      setLoading(true);
      try {
        const response = await samsRequest<ReportComparisonData>({
          url: "/reports/attendance/comparison/",
          params: { ...params, mode },
          method: "GET",
        });
        if (!cancelled) setData(response.data);
      } catch (error) {
        if (!cancelled) {
          await alertError(
            "โหลดข้อมูลเปรียบเทียบไม่สำเร็จ",
            error instanceof ApiError ? error.message : undefined,
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [mode, params]);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {COMPARISON_MODES.map((item) => (
          <button
            key={item.value}
            type="button"
            onClick={() => setMode(item.value)}
            className={`rounded-lg px-3 py-1.5 text-sm ${
              mode === item.value
                ? "bg-slate-800 text-white"
                : "border border-slate-300 text-slate-600 hover:bg-slate-50"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {loading ? (
        <p className="animate-pulse text-slate-500">กำลังคำนวณข้อมูลเปรียบเทียบ…</p>
      ) : !data || data.rows.length === 0 ? (
        <EmptyState message="ยังไม่มีข้อมูลสำหรับเปรียบเทียบตามตัวกรองที่เลือก" />
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-blue-100 bg-blue-50 px-4 py-3 text-sm text-blue-900">
            <span className="font-medium">สูตร:</span>
            <code className="rounded bg-white px-2 py-1 text-xs">{data.formula}</code>
            <span className="ml-auto text-xs text-blue-700">
              เทียบบาทต่อช่วงเวลาก่อนหน้าที่มีข้อมูล
            </span>
          </div>
          <DataTable<ReportComparisonRow & { id: string }>
            columns={[
              { key: "period", label: "ช่วงเวลา" },
              { key: "sessions", label: "คาบ", className: "tabular-nums" },
              { key: "students", label: "นักศึกษา", className: "tabular-nums" },
              {
                key: "attendance_rate",
                label: "อัตราเข้าเรียน",
                render: (row) => rateBadge(row.attendance_rate),
              },
              {
                key: "change_rate",
                label: "เปลี่ยนแปลง",
                render: (row) => <Delta value={row.change_rate} goodWhenPositive />,
              },
              {
                key: "absence_rate",
                label: "อัตราขาด",
                className: "tabular-nums",
                render: (row) => `${row.absence_rate.toFixed(2)}%`,
              },
              {
                key: "change_absence_rate",
                label: "ขาดเปลี่ยนแปลง",
                render: (row) => (
                  <Delta value={row.change_absence_rate} goodWhenPositive={false} />
                ),
              },
            ]}
            rows={data.rows.map((row) => ({ ...row, id: row.key }))}
            emptyMessage="ยังไม่มีข้อมูล"
          />
          <p className="text-xs text-slate-500">{data.note}</p>
        </>
      )}
    </div>
  );
}
