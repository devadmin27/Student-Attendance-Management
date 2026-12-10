"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import AppShell from "@/components/AppShell";
import { StatusBadge } from "@/components/ui";
import { useRequireRole } from "@/lib/auth-context";
import { ApiError, samsRequest } from "@/lib/api";
import { toastSuccess } from "@/lib/swal";
import { loadOptions, type Option } from "@/lib/options";

type GroupRow = {
  id: string;
  group_name: string;
  status: string;
  academic_year_level: number;
  note?: string;
};

export default function InstructorAdvisorGroupsPage() {
  const user = useRequireRole(["instructor"]);
  const [rows, setRows] = useState<GroupRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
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

  async function load() {
    setLoading(true);
    try {
      const { data } = await samsRequest<GroupRow[]>({
        url: "/advisor-management/groups/",
        method: "GET",
      });
      setRows(Array.isArray(data) ? data : []);
    } catch {
      setRows([]);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!user) return;
    void load();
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
        // best effort
      }
    })();
  }, [user]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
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
      await toastSuccess("สร้างกลุ่มแล้ว (คุณเป็นที่ปรึกษาหลักโดยอัตโนมัติ)");
      setShowForm(false);
      setForm({ ...form, group_name: "", note: "" });
      await load();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "สร้างกลุ่มไม่สำเร็จ";
      alert(msg);
    }
  }

  return (
    <AppShell title="จัดการกลุ่มที่ปรึกษา (อาจารย์)">
      {!user ? null : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-slate-600">กลุ่มที่ปรึกษาที่คุณดูแล/อยู่ในกลุ่ม (สร้างกลุ่มใหม่ได้ที่นี่)</p>
            <button
              type="button"
              onClick={() => setShowForm((v) => !v)}
              className="rounded-lg bg-blue-700 px-4 py-2 text-sm text-white hover:bg-blue-800"
            >
              {showForm ? "ปิดฟอร์ม" : "สร้างกลุ่มใหม่"}
            </button>
          </div>

          {showForm && (
            <form onSubmit={onSubmit} className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm md:grid-cols-2">
              <label className="text-sm text-slate-700">
                หลักสูตร
                <select
                  required
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  value={form.program}
                  onChange={(e) => setForm((f) => ({ ...f, program: e.target.value }))}
                >
                  <option value="">— เลือก —</option>
                  {programs.map((p) => (
                    <option key={p.value} value={p.value}>
                      {p.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-sm text-slate-700">
                กลุ่มเรียน
                <select
                  required
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  value={form.class_group}
                  onChange={(e) => setForm((f) => ({ ...f, class_group: e.target.value }))}
                >
                  <option value="">— เลือก —</option>
                  {classGroups.map((cg) => (
                    <option key={cg.value} value={cg.value}>
                      {cg.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-sm text-slate-700">
                ชั้นปี
                <input
                  required
                  type="number"
                  min={1}
                  max={6}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  value={form.academic_year_level}
                  onChange={(e) => setForm((f) => ({ ...f, academic_year_level: e.target.value }))}
                />
              </label>
              <label className="text-sm text-slate-700">
                ภาคการศึกษา
                <select
                  required
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  value={form.academic_term}
                  onChange={(e) => setForm((f) => ({ ...f, academic_term: e.target.value }))}
                >
                  <option value="">— เลือก —</option>
                  {terms.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-sm text-slate-700 md:col-span-2">
                ชื่อกลุ่ม
                <input
                  required
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  value={form.group_name}
                  onChange={(e) => setForm((f) => ({ ...f, group_name: e.target.value }))}
                />
              </label>
              <label className="text-sm text-slate-700 md:col-span-2">
                หมายเหตุ
                <textarea
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  rows={2}
                  value={form.note}
                  onChange={(e) => setForm((f) => ({ ...f, note: e.target.value }))}
                />
              </label>
              <div className="md:col-span-2">
                <button type="submit" className="rounded-lg bg-emerald-700 px-4 py-2 text-sm text-white hover:bg-emerald-800">
                  บันทึกกลุ่ม
                </button>
              </div>
            </form>
          )}

          {loading ? (
            <p className="text-sm text-slate-500">กำลังโหลด…</p>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
              <table className="w-full text-left text-sm">
                <thead className="border-b bg-slate-50 text-xs text-slate-500">
                  <tr>
                    <th className="px-3 py-2">ชื่อกลุ่ม</th>
                    <th className="px-3 py-2">ชั้นปี</th>
                    <th className="px-3 py-2">สถานะ</th>
                    <th className="px-3 py-2" />
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.id} className="border-b border-slate-100 last:border-0">
                      <td className="px-3 py-2 font-medium text-slate-900">{r.group_name}</td>
                      <td className="px-3 py-2">{r.academic_year_level}</td>
                      <td className="px-3 py-2">
                        <StatusBadge status={r.status} />
                      </td>
                      <td className="px-3 py-2">
                        <Link href={`/instructor/advisor/groups/${r.id}`} className="text-blue-700 hover:underline">
                          เปิดจัดการ
                        </Link>
                      </td>
                    </tr>
                  ))}
                  {rows.length === 0 && (
                    <tr>
                      <td colSpan={4} className="px-3 py-4 text-center text-slate-500">
                        ยังไม่มีกลุ่มที่คุณดูแล
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
}