"use client";

import { useEffect, useState } from "react";
import AppShell from "@/components/AppShell";
import { useRequireRole } from "@/lib/auth-context";
import {
  getAdminAuthSettings,
  updateAdminAuthSettings,
  type AuthSettingAdminResponse,
} from "@/lib/api";
import { alertError, toastSuccess } from "@/lib/swal";

const emptyForm: AuthSettingAdminResponse = {
  enable_local_login: true,
  enable_keycloak_login: true,
  keycloak_button_label: "เข้าสู่ระบบด้วยบัญชีสถาบัน",
  keycloak_auto_link_enabled: true,
  keycloak_auto_link_by: "email",
  keycloak_default_auto_provision: true,
  allow_superuser_local_login: true,
  disabled_login_message: "ช่องทางการเข้าสู่ระบบนี้ถูกปิดใช้งานชั่วคราว",
  updated_at: "",
  updated_by: null,
};

export default function AdminAuthSettingsPage() {
  useRequireRole(["admin"]);
  const [form, setForm] = useState<AuthSettingAdminResponse>(emptyForm);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    void (async () => {
      try {
        const data = await getAdminAuthSettings();
        setForm(data);
      } catch (e) {
        await alertError(e instanceof Error ? e.message : "โหลดการตั้งค่าไม่สำเร็จ");
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const setField = <K extends keyof AuthSettingAdminResponse>(
    key: K,
    value: AuthSettingAdminResponse[K],
  ) => {
    setForm((prev) => ({ ...prev, [key]: value }));
  };

  const onSave = async () => {
    if (!form.enable_local_login && !form.enable_keycloak_login) {
      await alertError("ต้องเปิดอย่างน้อยหนึ่งช่องทาง: Local Login หรือ Keycloak Login");
      return;
    }
    setSaving(true);
    try {
      const payload = {
        enable_local_login: form.enable_local_login,
        enable_keycloak_login: form.enable_keycloak_login,
        keycloak_button_label: form.keycloak_button_label,
        keycloak_auto_link_enabled: form.keycloak_auto_link_enabled,
        keycloak_auto_link_by: form.keycloak_auto_link_by,
        keycloak_default_auto_provision: form.keycloak_default_auto_provision,
        allow_superuser_local_login: form.allow_superuser_local_login,
        disabled_login_message: form.disabled_login_message,
      };
      const data = await updateAdminAuthSettings(payload);
      setForm(data);
      await toastSuccess("บันทึกการตั้งค่าเรียบร้อย");
    } catch (e) {
      await alertError(e instanceof Error ? e.message : "บันทึกไม่สำเร็จ");
    } finally {
      setSaving(false);
    }
  };

  return (
    <AppShell role="admin">
      <div className="space-y-4">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">ตั้งค่าการเข้าสู่ระบบ</h1>
          <p className="text-sm text-slate-600">จัดการช่องทางเข้าสู่ระบบและนโยบาย Auto-Link Keycloak</p>
        </div>

        {loading ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500">กำลังโหลด...</div>
        ) : (
          <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-4">
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={form.enable_local_login}
                onChange={(e) => setField("enable_local_login", e.target.checked)}
              />
              เปิด Local Login
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={form.enable_keycloak_login}
                onChange={(e) => setField("enable_keycloak_login", e.target.checked)}
              />
              เปิด Keycloak Login
            </label>

            <div className="flex flex-col gap-1">
              <label className="text-sm font-medium text-slate-700">ข้อความปุ่ม Keycloak</label>
              <input
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                value={form.keycloak_button_label}
                onChange={(e) => setField("keycloak_button_label", e.target.value)}
              />
            </div>

            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={form.keycloak_auto_link_enabled}
                onChange={(e) => setField("keycloak_auto_link_enabled", e.target.checked)}
              />
              เปิด Auto-Link เมื่อ Login ครั้งแรก (ตามเงื่อนไข)
            </label>

            <div className="flex flex-col gap-1">
              <label className="text-sm font-medium text-slate-700">เกณฑ์จับคู่ Auto-Link</label>
              <select
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                value={form.keycloak_auto_link_by}
                onChange={(e) => setField("keycloak_auto_link_by", e.target.value as "email" | "username")}
              >
                <option value="email">Email (รองรับในระบบปัจจุบัน)</option>
                <option value="username">Username (ยังไม่เปิดใช้งานเต็มรูปแบบ)</option>
              </select>
            </div>

            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={form.keycloak_default_auto_provision}
                onChange={(e) => setField("keycloak_default_auto_provision", e.target.checked)}
              />
              ค่าเริ่มต้น Checkbox “Auto-Provision ไป Keycloak”
            </label>

            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={form.allow_superuser_local_login}
                onChange={(e) => setField("allow_superuser_local_login", e.target.checked)}
              />
              อนุญาต Superuser ใช้ Local Login แม้ปิด Local สำหรับผู้ใช้ทั่วไป
            </label>

            <div className="flex flex-col gap-1">
              <label className="text-sm font-medium text-slate-700">ข้อความเมื่อปิดช่องทาง Login</label>
              <input
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                value={form.disabled_login_message}
                onChange={(e) => setField("disabled_login_message", e.target.value)}
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => void onSave()}
                disabled={saving || (!form.enable_local_login && !form.enable_keycloak_login)}
                className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800 disabled:opacity-50"
              >
                {saving ? "กำลังบันทึก..." : "บันทึกการตั้งค่า"}
              </button>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
