"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import AppShell from "@/components/AppShell";
import { StatusBadge } from "@/components/ui";
import { useRequireRole } from "@/lib/auth-context";
import { ApiError, samsRequest } from "@/lib/api";
import { alertError, toastSuccess } from "@/lib/swal";
import { loadOptions, type Option } from "@/lib/options";

type AdvisorGroup = {
  id: string;
  program?: string | null;
  program_name?: string | null;
  class_group?: string | null;
  class_group_name?: string | null;
  academic_year_level: number;
  academic_term?: string | null;
  academic_term_label?: string | null;
  group_name: string;
  status: string;
  note?: string;
};

type ExecutiveSummary = {
  groups_by_status: { active: number; inactive: number; archived: number };
  advisee_grouping: {
    students_with_primary_active_membership: number;
    studying_without_active_membership: number;
  };
  risk_overview: Record<string, number>;
  generated_at: string;
};

export default function AdminAdvisorGroupsPage() {
  const user = useRequireRole(["admin"]);
  const [rows, setRows] = useState<AdvisorGroup[]>([]);
  const [loading, setLoading] = useState(true);
  const [execSummary, setExecSummary] = useState<ExecutiveSummary | null>(null);
  const [execLoading, setExecLoading] = useState(true);
  const [q, setQ] = useState("");
  const [programs, setPrograms] = useState<Option[]>([]);
  const [classGroups, setClassGroups] = useState<Option[]>([]);
  const [terms, setTerms] = useState<Option[]>([]);
  const [form, setForm] = useState({
    program: "",
    class_group: "",
    academic_year_level: "1",
    academic_term: "",
    group_name: "",
    note: "",
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await samsRequest<AdvisorGroup[] | { data?: AdvisorGroup[] }>({
        url: "/advisor-management/groups/",
        method: "GET",
      });
      const list = Array.isArray(data) ? data : (data as { data?: AdvisorGroup[] }).data ?? [];
      setRows(list);
    } catch (e) {
      await alertError("โหลดรายการกลุ่มไม่สำเร็จ", e instanceof ApiError ? e.message : undefined);
    } finally {
      setLoading(false);
    }
  }, []);

  const loadExecSummary = useCallback(async () => {
    setExecLoading(true);
    try {
      const { data } = await samsRequest<ExecutiveSummary>({
        url: "/advisor-management/executive-summary/",
        method: "GET",
      });
      setExecSummary(data);
    } catch (e) {
      await alertError("โหลด Executive Summary ไม่สำเร็จ", e instanceof ApiError ? e.message : undefined);
      setExecSummary(null);
    } finally {
      setExecLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    void load();
    void loadExecSummary();
    void (async () => {
      try {
        const [p, cg, t] = await Promise.all([
          loadOptions("programs"),
          loadOptions("class-groups"),
          loadOptions("academic-terms"),
        ]);
        setPrograms(p);
        setClassGroups(cg);
        setTerms(t);
      } catch {
        // options are best-effort
      }
    })();
  }, [user, load, loadExecSummary]);

  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    if (!needle) return rows;
    return rows.filter((r) =>
      [r.group_name, r.program_name, r.class_group_name, r.academic_term_label]
        .filter(Boolean)
        .some((v) => String(v).toLowerCase().includes(needle)),
    );
  }, [rows, q]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!form.program || !form.class_group || !form.academic_term || !form.group_name.trim()) {
      await alertError("กรุณากรอกข้อมูลให้ครบ (หลักสูตร/กลุ่มเรียน/ภาคเรียน/ชื่อกลุ่ม)");
      return;
    }
    try {
      await samsRequest({
        url: "/advisor-management/groups/",
        method: "POST",
        data: {
          program: form.program,
          class_group: form.class_group,
          academic_year_level: Number(form.academic_year_level),
          academic_term: form.academic_term,
          group_name: form.group_name.trim(),
          note: form.note.trim(),
        },
      });
      await toastSuccess("สร้างกลุ่มสำเร็จ");
      setForm((f) => ({ ...f, group_name: "", note: "" }));
      await load();
    } catch (e) {
      await alertError("สร้างกลุ่มไม่สำเร็จ", e instanceof ApiError ? e.message : undefined);
    }
  }

  return (
    <AppShell title="จัดการอาจารย์ที่ปรึกษา">
      {!user ? null : (
        <div className="space-y-6">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="mb-3 text-sm font-semibold text-slate-800">ภาพรวมผู้บริหาร (Executive Summary)</h2>
            {execLoading ? (
              <p className="animate-pulse text-sm text-slate-500">กำลังโหลดสรุป…</p>
            ) : execSummary ? (
              <div className="grid gap-4 md:grid-cols-3">
                <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                  <div className="text-xs text-slate-500">กลุ่มที่ปรึกษา (ตามสถานะ)</div>
                  <div className="mt-2 text-sm text-slate-800">
                    active: <span className="font-semibold">{execSummary.groups_by_status?.active ?? 0}</span>
                    {" · "}inactive: <span className="font-semibold">{execSummary.groups_by_status?.inactive ?? 0}</span>
                    {" · "}archived: <span className="font-semibold">{execSummary.groups_by_status?.archived ?? 0}</span>
                  </div>
                </div>
                <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                  <div className="text-xs text-slate-500">การจัดกลุ่มนักศึกษา</div>
                  <div className="mt-2 text-sm text-slate-800">
                    มีกลุ่มหลัก (primary active): <span className="font-semibold">{execSummary.advisee_grouping?.students_with_primary_active_membership ?? 0}</span>
                  </div>
                  <div className="mt-1 text-sm text-slate-800">
                    กำลังศึกษายังไม่มีกลุ่ม active: <span className="font-semibold">{execSummary.advisee_grouping?.studying_without_active_membership ?? 0}</span>
                  </div>
                </div>
                <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                  <div className="text-xs text-slate-500">สรุปความเสี่ยง (นักศึกษาที่มี active membership)</div>
                  <div className="mt-2 text-sm text-slate-800">
                    normal: <span className="font-semibold">{execSummary.risk_overview?.normal ?? 0}</span>
                    {" · "}monitoring: <span className="font-semibold">{execSummary.risk_overview?.monitoring ?? 0}</span>
                  </div>
                  <div className="mt-1 text-sm text-slate-800">
                    at_risk: <span className="font-semibold">{execSummary.risk_overview?.at_risk ?? 0}</span>
                    {" · "}high_risk: <span className="font-semibold">{execSummary.risk_overview?.high_risk ?? 0}</span>
                  </div>
                </div>
              </div>
            ) : (
              <p className="text-sm text-slate-500">ไม่สามารถโหลดข้อมูลสรุปได้</p>
            )}
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="mb-3 text-sm font-semibold text-slate-800">สร้างกลุ่มใหม่</h2>
            <form onSubmit={handleCreate} className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
              <label className="text-sm text-slate-700">
                หลักสูตร *
                <select
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  value={form.program}
                  onChange={(e) => setForm((f) => ({ ...f, program: e.target.value }))}
                  required
                >
                  <option value="">— เลือก —</option>
                  {programs.map((p) => (
                    <option key={p.value} value={p.value}>{p.label}</option>
                  ))}
                </select>
              </label>
              <label className="text-sm text-slate-700">
                กลุ่มเรียน *
                <select
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  value={form.class_group}
                  onChange={(e) => setForm((f) => ({ ...f, class_group: e.target.value }))}
                  required
                >
                  <option value="">— เลือก —</option>
                  {classGroups.map((cg) => (
                    <option key={cg.value} value={cg.value}>{cg.label}</option>
                  ))}
                </select>
              </label>
              <label className="text-sm text-slate-700">
                ภาคเรียน *
                <select
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  value={form.academic_term}
                  onChange={(e) => setForm((f) => ({ ...f, academic_term: e.target.value }))}
                  required
                >
                  <option value="">— เลือก —</option>
                  {terms.map((t) => (
                    <option key={t.value} value={t.value}>{t.label}</option>
                  ))}
                </select>
              </label>
              <label className="text-sm text-slate-700">
                ชั้นปี *
                <input
                  type="number"
                  min={1}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  value={form.academic_year_level}
                  onChange={(e) => setForm((f) => ({ ...f, academic_year_level: e.target.value }))}
                  required
                />
              </label>
              <label className="text-sm text-slate-700 md:col-span-2">
                ชื่อกลุ่ม *
                <input
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  value={form.group_name}
                  onChange={(e) => setForm((f) => ({ ...f, group_name: e.target.value }))}
                  placeholder="เช่น ที่ปรึกษา ปวส.1/1"
                  required
                />
              </label>
              <label className="text-sm text-slate-700 md:col-span-2 lg:col-span-3">
                หมายเหตุ
                <input
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  value={form.note}
                  onChange={(e) => setForm((f) => ({ ...f, note: e.target.value }))}
                />
              </label>
              <div className="md:col-span-2 lg:col-span-3">
                <button type="submit" className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800">
                  สร้างกลุ่ม
                </button>
              </div>
            </form>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="mb-3 flex flex-col gap-2 md:flex-row md:items-center md:justify-between">
              <h2 className="text-sm font-semibold text-slate-800">รายการกลุ่ม</h2>
              <input
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm md:w-64"
                placeholder="ค้นหาชื่อ/หลักสูตร/กลุ่มเรียน…"
                value={q}
                onChange={(e) => setQ(e.target.value)}
              />
            </div>
            {loading ? (
              <p className="animate-pulse py-8 text-center text-sm text-slate-500">กำลังโหลด…</p>
            ) : filtered.length === 0 ? (
              <p className="py-8 text-center text-sm text-slate-500">ไม่พบข้อมูล</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 text-xs text-slate-500">
                    <tr>
                      <th className="px-2 py-2">ชื่อกลุ่ม</th>
                      <th className="px-2 py-2">หลักสูตร</th>
                      <th className="px-2 py-2">กลุ่มเรียน</th>
                      <th className="px-2 py-2">ปี/ภาค</th>
                      <th className="px-2 py-2">สถานะ</th>
                      <th className="px-2 py-2"></th>
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.map((r) => (
                      <tr key={r.id} className="border-b border-slate-100 last:border-0">
                        <td className="px-2 py-2 font-medium text-slate-800">{r.group_name}</td>
                        <td className="px-2 py-2 text-slate-600">{(r.program_name && String(r.program_name).trim()) || "—"}</td>
                        <td className="px-2 py-2 text-slate-600">{(r.class_group_name && String(r.class_group_name).trim()) || "—"}</td>
                        <td className="px-2 py-2 text-slate-600">
                          ชั้นปี {r.academic_year_level} / {(r.academic_term_label && String(r.academic_term_label).trim()) || "—"}
                        </td>
                        <td className="px-2 py-2"><StatusBadge status={r.status} /></td>
                        <td className="px-2 py-2">
                          <Link href={`/admin/advisor-groups/${r.id}`} className="text-blue-700 hover:underline">
                            จัดการ
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </AppShell>
  );
}
