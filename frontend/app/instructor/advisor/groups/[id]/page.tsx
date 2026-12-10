"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import AppShell from "@/components/AppShell";
import { StatusBadge } from "@/components/ui";
import { useRequireRole } from "@/lib/auth-context";
import { ApiError, samsRequest } from "@/lib/api";
import { alertError, confirmDelete, toastSuccess } from "@/lib/swal";
import { loadInstructors, loadStudents, type Option } from "@/lib/options";

type AdvisorLink = {
  id: string;
  instructor: string;
  instructor_name: string;
  role_in_group: string;
  assigned_at: string;
  ended_at: string | null;
};

type MemberRow = {
  id: string;
  student: string;
  student_code: string;
  student_name?: string | null;
  full_name?: string | null;
  first_name?: string | null;
  last_name?: string | null;
  student_full_name?: string | null;
  is_primary: boolean;
  joined_at: string;
  ended_at: string | null;
  note: string;
};

function getMemberDisplayName(m: MemberRow) {
  const anyM = m as any;
  const direct =
    (m.student_name && String(m.student_name).trim()) ||
    (m.full_name && String(m.full_name).trim()) ||
    (m.student_full_name && String(m.student_full_name).trim());
  if (direct) return direct;
  const fn = (m.first_name && String(m.first_name).trim()) || (anyM.student?.first_name && String(anyM.student.first_name).trim());
  const ln = (m.last_name && String(m.last_name).trim()) || (anyM.student?.last_name && String(anyM.student.last_name).trim());
  const combined = [fn, ln].filter(Boolean).join(" ").trim();
  if (combined) return combined;
  const nested = anyM.student?.full_name || anyM.student?.user?.full_name || anyM.student?.name;
  if (nested && String(nested).trim()) return String(nested).trim();
  return "-";
}

type GroupDetail = {
  id: string;
  program_name?: string | null;
  class_group_name?: string | null;
  academic_term_label?: string | null;
  academic_year_level: number;
  group_name: string;
  status: string;
  note?: string;
  advisor_links: AdvisorLink[];
  memberships: MemberRow[];
  my_role_in_group?: "admin" | "owner" | "co_advisor" | null;
  can_manage_status?: boolean;
  can_manage_advisors?: boolean;
  can_manage_members?: boolean;
};

type GroupOption = {
  id: string;
  group_name: string;
  program_name?: string | null;
  class_group_name?: string | null;
  academic_term_label?: string | null;
  status?: string;
};

function InstructorAdvisorGroupDetailContent() {
  const user = useRequireRole(["instructor"]);
  const params = useParams<{ id: string }>();
  const groupId = params?.id;

  const [group, setGroup] = useState<GroupDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [instructors, setInstructors] = useState<Option[]>([]);
  const [students, setStudents] = useState<Option[]>([]);
  const [advisorPick, setAdvisorPick] = useState("");
  const [advisorRole, setAdvisorRole] = useState("co_advisor");
  const [selectedStudentIds, setSelectedStudentIds] = useState<string[]>([]);
  const [studentPrimary, setStudentPrimary] = useState(false);
  const [moveTarget, setMoveTarget] = useState<Record<string, string>>({});
  const [otherGroups, setOtherGroups] = useState<GroupOption[]>([]);
  const [studentSearch, setStudentSearch] = useState("");

  const load = useCallback(async () => {
    if (!groupId) return;
    setLoading(true);
    try {
      const { data } = await samsRequest<GroupDetail>({
        url: `/advisor-management/groups/${groupId}/`,
        method: "GET",
      });
      setGroup(data);
    } catch (e) {
      await alertError("โหลดรายละเอียดกลุ่มไม่สำเร็จ", e instanceof ApiError ? e.message : undefined);
    } finally {
      setLoading(false);
    }
  }, [groupId]);

  useEffect(() => {
    if (!user || !groupId) return;
    void load();
    void (async () => {
      try {
        const [ins, st] = await Promise.all([loadInstructors(), loadStudents()]);
        setInstructors(ins);
        setStudents(st);
      } catch {
        // ignore
      }
      try {
        const res = await samsRequest<GroupOption[] | { data?: GroupOption[] }>({
          url: "/advisor-management/groups/",
          method: "GET",
        });
        const list = Array.isArray(res.data) ? res.data : (res.data?.data ?? []);
        setOtherGroups(list.filter((g) => g.id !== groupId));
      } catch {
        // ignore
      }
    })();
  }, [user, groupId, load]);

  async function addAdvisor() {
    if (!groupId || !advisorPick) return;
    try {
      await samsRequest({
        url: `/advisor-management/groups/${groupId}/advisors/`,
        method: "POST",
        data: { instructor: advisorPick, role_in_group: advisorRole },
      });
      await toastSuccess("เพิ่มอาจารย์ที่ปรึกษาแล้ว");
      setAdvisorPick("");
      await load();
    } catch (e) {
      await alertError("เพิ่มอาจารย์ไม่สำเร็จ", e instanceof ApiError ? e.message : undefined);
    }
  }

  async function endAdvisor(linkId: string) {
    if (!groupId) return;
    const ok = await confirmDelete("ต้องการสิ้นสุดบทบาทอาจารย์คนนี้ในกลุ่มหรือไม่?");
    if (!ok) return;
    try {
      await samsRequest({
        url: `/advisor-management/groups/${groupId}/advisors/${linkId}/end/`,
        method: "POST",
      });
      await toastSuccess("ดำเนินการแล้ว");
      await load();
    } catch (e) {
      await alertError("ดำเนินการไม่สำเร็จ", e instanceof ApiError ? e.message : undefined);
    }
  }

  async function addMembers() {
    if (!groupId || selectedStudentIds.length === 0) {
      await alertError("กรุณาเลือกนักศึกษาก่อน");
      return;
    }
    try {
      const { data } = await samsRequest<{ data?: MemberRow[]; errors?: { student_id: string; detail: string }[] }>({
        url: `/advisor-management/groups/${groupId}/members/`,
        method: "POST",
        data: { student_ids: selectedStudentIds, is_primary: studentPrimary },
      });
      const errs = (data as { errors?: { student_id: string; detail: string }[] })?.errors;
      if (errs && errs.length > 0) {
        const msg = errs.map((x) => x.detail).slice(0, 5).join("\n");
        await alertError("เพิ่มบางรายไม่สำเร็จ", msg);
      } else {
        await toastSuccess("เพิ่มนักศึกษาแล้ว");
      }
      setSelectedStudentIds([]);
      setStudentPrimary(false);
      await load();
    } catch (e) {
      await alertError("เพิ่มนักศึกษาไม่สำเร็จ", e instanceof ApiError ? e.message : undefined);
    }
  }

  async function endMember(membershipId: string) {
    if (!groupId) return;
    const ok = await confirmDelete("ต้องการลบนักศึกษาออกจากกลุ่ม (สิ้นสุดการอยู่กลุ่ม) หรือไม่?");
    if (!ok) return;
    try {
      await samsRequest({
        url: `/advisor-management/groups/${groupId}/members/${membershipId}/end/`,
        method: "POST",
      });
      await toastSuccess("ดำเนินการแล้ว");
      await load();
    } catch (e) {
      await alertError("ดำเนินการไม่สำเร็จ", e instanceof ApiError ? e.message : undefined);
    }
  }

  async function moveMember(membershipId: string) {
    if (!groupId) return;
    const target = moveTarget[membershipId];
    if (!target) {
      await alertError("กรุณาเลือกกลุ่มปลายทาง");
      return;
    }
    try {
      await samsRequest({
        url: `/advisor-management/groups/${groupId}/members/${membershipId}/move/`,
        method: "POST",
        data: { target_group: target, make_primary: false },
      });
      await toastSuccess("ย้ายนักศึกษาแล้ว");
      await load();
    } catch (e) {
      await alertError("ย้ายไม่สำเร็จ", e instanceof ApiError ? e.message : undefined);
    }
  }

  async function setStatus(next: string) {
    if (!groupId) return;
    try {
      await samsRequest({
        url: `/advisor-management/groups/${groupId}/set-status/`,
        method: "POST",
        data: { status: next },
      });
      await toastSuccess("เปลี่ยนสถานะแล้ว");
      await load();
    } catch (e) {
      await alertError("เปลี่ยนสถานะไม่สำเร็จ", e instanceof ApiError ? e.message : undefined);
    }
  }

  const activeAdvisors = group?.advisor_links?.filter((a) => !a.ended_at) ?? [];
  const activeMembers = group?.memberships?.filter((m) => !m.ended_at) ?? [];
  const canManageStatus = group?.can_manage_status === true;
  const canManageAdvisors = group?.can_manage_advisors === true;
  const canManageMembers = group?.can_manage_members === true;

  return (
    <AppShell title="รายละเอียดกลุ่มที่ปรึกษา">
      {!user ? null : loading || !group ? (
        <p className="animate-pulse text-slate-500">กำลังโหลด…</p>
      ) : (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <Link href="/instructor/advisor/groups" className="text-sm text-blue-700 hover:underline">
                ← กลับรายการ
              </Link>
              <h2 className="mt-1 text-lg font-semibold text-slate-900">{group.group_name}</h2>
              <p className="text-sm text-slate-600">
                {group.program_name ?? "-"} · {group.class_group_name ?? "-"} · ชั้นปี {group.academic_year_level} ·{" "}
                {group.academic_term_label ?? "-"}
              </p>
              <div className="mt-1 flex flex-wrap items-center gap-2">
                <StatusBadge status={group.status} />
                {group.my_role_in_group && (
                  <span className="text-xs text-slate-500">บทบาทของคุณ: {group.my_role_in_group}</span>
                )}
              </div>
            </div>
          </div>

          {canManageStatus && (
            <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <h3 className="mb-2 text-sm font-semibold text-slate-800">สถานะกลุ่ม</h3>
              <div className="flex flex-wrap gap-2">
                {["active", "inactive", "archived"].map((st) => (
                  <button
                    key={st}
                    type="button"
                    disabled={group.status === st}
                    onClick={() => setStatus(st)}
                    className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm disabled:opacity-50"
                  >
                    {st}
                  </button>
                ))}
              </div>
            </section>
          )}

          <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h3 className="mb-3 text-sm font-semibold text-slate-800">อาจารย์ที่ปรึกษาในกลุ่ม</h3>
            {canManageAdvisors ? (
              <div className="mb-3 flex flex-wrap gap-2">
                <select
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  value={advisorPick}
                  onChange={(e) => setAdvisorPick(e.target.value)}
                >
                  <option value="">— เลือกอาจารย์ —</option>
                  {instructors.map((i) => (
                    <option key={i.value} value={i.value}>
                      {i.label}
                    </option>
                  ))}
                </select>
                <select
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  value={advisorRole}
                  onChange={(e) => setAdvisorRole(e.target.value)}
                >
                  <option value="owner">owner</option>
                  <option value="co_advisor">co_advisor</option>
                </select>
                <button
                  type="button"
                  onClick={addAdvisor}
                  className="rounded-lg bg-blue-700 px-3 py-2 text-sm text-white hover:bg-blue-800"
                >
                  เพิ่ม
                </button>
              </div>
            ) : (
              <p className="mb-3 text-xs text-slate-500">โหมดดูอย่างเดียว (ผู้ช่วยที่ปรึกษา)</p>
            )}
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b text-xs text-slate-500">
                  <tr>
                    <th className="px-2 py-2">ชื่อ</th>
                    <th className="px-2 py-2">บทบาท</th>
                    {canManageAdvisors && <th className="px-2 py-2" />}
                  </tr>
                </thead>
                <tbody>
                  {activeAdvisors.map((a) => (
                    <tr key={a.id} className="border-b border-slate-100 last:border-0">
                      <td className="px-2 py-2">{(a.instructor_name && String(a.instructor_name).trim()) || "-"}</td>
                      <td className="px-2 py-2">{a.role_in_group}</td>
                      {canManageAdvisors && (
                        <td className="px-2 py-2">
                          <button
                            type="button"
                            onClick={() => endAdvisor(a.id)}
                            className="text-red-600 hover:underline"
                          >
                            สิ้นสุด
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                  {activeAdvisors.length === 0 && (
                    <tr>
                      <td colSpan={canManageAdvisors ? 3 : 2} className="px-2 py-3 text-slate-500">
                        ยังไม่มีอาจารย์ในกลุ่ม
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>

          {canManageMembers && (
            <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <h3 className="mb-3 text-sm font-semibold text-slate-800">นักศึกษาในกลุ่ม</h3>
              <div className="mb-3 space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <label className="flex items-center gap-1 text-sm text-slate-700">
                    <input
                      type="checkbox"
                      checked={studentPrimary}
                      onChange={(e) => setStudentPrimary(e.target.checked)}
                    />
                    เป็นที่ปรึกษาหลัก (primary) — ใช้กับรายการที่เลือก
                  </label>
                </div>
                <div className="space-y-2">
                  <label className="block text-sm text-slate-700">
                    ค้นหานักศึกษา
                    <input
                      type="text"
                      className="mt-1 w-full max-w-md rounded-lg border border-slate-300 px-3 py-2 text-sm"
                      placeholder="พิมพ์รหัสหรือชื่อ…"
                      value={studentSearch}
                      onChange={(e) => setStudentSearch(e.target.value)}
                    />
                  </label>
                  <div className="max-h-56 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50/50 p-2">
                    {(() => {
                      const q = studentSearch.trim().toLowerCase();
                      const filtered = q ? students.filter((s) => (s.label || "").toLowerCase().includes(q)) : students;
                      if (filtered.length === 0) {
                        return <p className="px-2 py-3 text-sm text-slate-500">ไม่พบนักศึกษาตามคำค้น</p>;
                      }
                      return (
                        <ul className="space-y-1">
                          {filtered.map((s) => {
                            const checked = selectedStudentIds.includes(s.value);
                            return (
                              <li key={s.value}>
                                <label className="flex cursor-pointer items-start gap-2 rounded px-2 py-1.5 text-sm hover:bg-white">
                                  <input
                                    type="checkbox"
                                    className="mt-0.5"
                                    checked={checked}
                                    onChange={() => {
                                      setSelectedStudentIds((prev) =>
                                        prev.includes(s.value)
                                          ? prev.filter((id) => id !== s.value)
                                          : [...prev, s.value],
                                      );
                                    }}
                                  />
                                  <span className="text-slate-800">{s.label}</span>
                                </label>
                              </li>
                            );
                          })}
                        </ul>
                      );
                    })()}
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        const q = studentSearch.trim().toLowerCase();
                        const filtered = q ? students.filter((s) => (s.label || "").toLowerCase().includes(q)) : students;
                        setSelectedStudentIds((prev) => {
                          const set = new Set(prev);
                          filtered.forEach((s) => set.add(s.value));
                          return Array.from(set);
                        });
                      }}
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
                    >
                      เลือกทั้งหมดที่แสดง
                    </button>
                    <button
                      type="button"
                      onClick={() => setSelectedStudentIds([])}
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
                    >
                      ล้างที่เลือก
                    </button>
                    <button
                      type="button"
                      onClick={addMembers}
                      className="rounded-lg bg-blue-700 px-3 py-2 text-sm text-white hover:bg-blue-800"
                    >
                      เพิ่มที่เลือก ({selectedStudentIds.length})
                    </button>
                  </div>
                </div>
              </div>
            </section>
          )}

          {!canManageMembers && (
            <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <h3 className="mb-3 text-sm font-semibold text-slate-800">นักศึกษาในกลุ่ม</h3>
              <p className="mb-3 text-xs text-slate-500">โหมดดูอย่างเดียว (ผู้ช่วยที่ปรึกษา)</p>
            </section>
          )}

          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <table className="w-full text-left text-sm">
              <thead className="border-b text-xs text-slate-500">
                <tr>
                  <th className="px-2 py-2">รหัส</th>
                  <th className="px-2 py-2">ชื่อ</th>
                  <th className="px-2 py-2">Primary</th>
                  {canManageMembers && <th className="px-2 py-2">ย้ายไปกลุ่ม</th>}
                  {canManageMembers && <th className="px-2 py-2" />}
                </tr>
              </thead>
              <tbody>
                {activeMembers.map((m) => (
                  <tr key={m.id} className="border-b border-slate-100 last:border-0">
                    <td className="px-2 py-2">{m.student_code}</td>
                    <td className="px-2 py-2">{getMemberDisplayName(m)}</td>
                    <td className="px-2 py-2">{m.is_primary ? "ใช่" : "—"}</td>
                    {canManageMembers && (
                      <td className="px-2 py-2">
                        <div className="flex flex-wrap items-center gap-1">
                          <select
                            className="max-w-[16rem] rounded border border-slate-300 px-2 py-1 text-xs"
                            value={moveTarget[m.id] ?? ""}
                            onChange={(e) => setMoveTarget((prev) => ({ ...prev, [m.id]: e.target.value }))}
                          >
                            <option value="">— เลือกกลุ่มปลายทาง —</option>
                            {otherGroups.map((g) => (
                              <option key={g.id} value={g.id}>
                                {g.group_name}
                                {g.program_name ? ` (${g.program_name})` : ""}
                                {g.class_group_name ? ` / ${g.class_group_name}` : ""}
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            onClick={() => moveMember(m.id)}
                            className="rounded bg-slate-700 px-2 py-1 text-xs text-white"
                          >
                            ย้าย
                          </button>
                        </div>
                      </td>
                    )}
                    {canManageMembers && (
                      <td className="px-2 py-2">
                        <button
                          type="button"
                          onClick={() => endMember(m.id)}
                          className="text-red-600 hover:underline"
                        >
                          ลบออก
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
                {activeMembers.length === 0 && (
                  <tr>
                    <td colSpan={canManageMembers ? 5 : 3} className="px-2 py-3 text-slate-500">
                      ยังไม่มีนักศึกษาในกลุ่ม
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
            {canManageMembers && (
              <p className="mt-2 text-xs text-slate-500">
                เลือกกลุ่มปลายทางจากรายการ (ยกเว้นกลุ่มปัจจุบัน) แล้วกด &quot;ย้าย&quot;
              </p>
            )}
          </div>
        </div>
      )}
    </AppShell>
  );
}

export default function Page() {
  return (
    <Suspense
      fallback={
        <AppShell title="รายละเอียดกลุ่มที่ปรึกษา">
          <p className="animate-pulse text-slate-500">กำลังโหลด…</p>
        </AppShell>
      }
    >
      <InstructorAdvisorGroupDetailContent />
    </Suspense>
  );
}
