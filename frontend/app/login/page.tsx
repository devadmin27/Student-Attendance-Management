"use client";
/** Public login page — SweetAlert2 feedback, role routing after login. */
import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { useAuth, roleHome } from "@/lib/auth-context";
import { alertError } from "@/lib/swal";
import { apiBaseUrl, getAuthMethods } from "@/lib/api";

function LoginPageInner() {
  const { user, loading, login } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [methods, setMethods] = useState<{
    enable_local_login: boolean;
    enable_keycloak_login: boolean;
    keycloak_button_label: string;
    disabled_login_message: string;
  } | null>(null);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const m = await getAuthMethods();
        if (!cancelled) setMethods(m);
      } catch {
        if (!cancelled) {
          setMethods({
            enable_local_login: true,
            enable_keycloak_login: false,
            keycloak_button_label: "เข้าสู่ระบบด้วยบัญชีสถาบัน (Keycloak)",
            disabled_login_message: "ช่องทางการเข้าสู่ระบบนี้ถูกปิดใช้งานชั่วคราว",
          });
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!loading && user) {
      router.replace(roleHome(user.role));
    }
  }, [user, loading, router]);

  const showAdminEmergency = searchParams.get("admin") === "1";
  const localAllowed = (methods?.enable_local_login ?? true) || showAdminEmergency;
  const kcEnabled = methods?.enable_keycloak_login ?? false;

  const onSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    try {
      const loggedIn = await login(username, password);
      router.replace(roleHome(loggedIn.role));
    } catch (error) {
      await alertError(
        error instanceof Error && error.message ? error.message : "เข้าสู่ระบบไม่สำเร็จ",
      );
    } finally {
      setSubmitting(false);
    }
  };

  const startKeycloakLogin = () => {
    const base = apiBaseUrl();
    const next = encodeURIComponent("/student/dashboard");
    window.location.href = `${base}/auth/keycloak/login/?next=${next}`;
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-b from-blue-50 to-white px-4">
      <div className="w-full max-w-md">
        <div className="mb-6 text-center">
          <div className="text-2xl font-bold text-blue-900">SAMS</div>
          <div className="text-sm text-slate-500">
            Student Attendance Management System — เข้าสู่ระบบ
          </div>
        </div>
        <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-md">
          {!localAllowed && !kcEnabled && (
            <div className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
              {methods?.disabled_login_message || "ไม่มีช่องทางเข้าสู่ระบบที่เปิดใช้งาน"}
            </div>
          )}
          {localAllowed && (
            <form onSubmit={(e) => void onSubmit(e)} className="space-y-4">
              {!methods?.enable_local_login && showAdminEmergency && (
                <div className="rounded-lg bg-slate-100 px-3 py-2 text-xs text-slate-700">
                  โหมดฉุกเฉินผู้ดูแล (admin=1): เฉพาะบัญชีผู้ดูแลระบบที่ได้รับอนุญาตเท่านั้นที่เข้าสู่ระบบได้
                </div>
              )}
              <div className="flex flex-col gap-1">
                <label htmlFor="username" className="text-sm font-medium text-slate-700">
                  ชื่อผู้ใช้
                </label>
                <input
                  id="username"
                  name="username"
                  autoComplete="username"
                  required
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100"
                  placeholder="เช่น admin, instructor01, s650001"
                />
              </div>
              <div className="flex flex-col gap-1">
                <label htmlFor="password" className="text-sm font-medium text-slate-700">
                  รหัสผ่าน
                </label>
                <input
                  id="password"
                  name="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100"
                  placeholder="••••••••"
                />
              </div>
              <button
                type="submit"
                disabled={submitting || loading}
                className="w-full rounded-lg bg-blue-700 px-4 py-2.5 font-medium text-white hover:bg-blue-800 disabled:opacity-50"
              >
                {submitting ? "กำลังเข้าสู่ระบบ…" : "เข้าสู่ระบบด้วยบัญชี SAMS"}
              </button>
            </form>
          )}
          {kcEnabled && (
            <>
              {localAllowed && (
                <div className="relative flex items-center py-1">
                  <div className="flex-grow border-t border-slate-200" />
                  <span className="mx-2 flex-shrink text-xs text-slate-400">หรือ</span>
                  <div className="flex-grow border-t border-slate-200" />
                </div>
              )}
              <button
                type="button"
                onClick={startKeycloakLogin}
                className="w-full rounded-lg border border-slate-300 bg-white px-4 py-2.5 font-medium text-slate-800 hover:bg-slate-50"
              >
                {methods?.keycloak_button_label || "เข้าสู่ระบบด้วยบัญชีสถาบัน (Keycloak)"}
              </button>
            </>
          )}
          <div className="flex items-center justify-between text-xs text-slate-500">
            <Link href="/" className="hover:text-blue-700">
              ← กลับหน้าแรก
            </Link>
            <span>ปลอดภัยด้วย JWT · Refresh Token แบบ HttpOnly Cookie</span>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-500">
          กำลังโหลด...
        </div>
      }
    >
      <LoginPageInner />
    </Suspense>
  );
}
