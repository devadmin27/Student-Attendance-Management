"use client";
/** Admin at-risk students (Reporting Phase 4 — computed from real records). */
import AppShell from "@/components/AppShell";
import RiskPanel from "@/components/RiskPanel";
import { useRequireRole } from "@/lib/auth-context";

export default function AdminRiskPage() {
  const user = useRequireRole(["admin"]);
  return (
    <AppShell title="นักศึกษาเสี่ยงและเกณฑ์ประเมิน">
      {!user && null}
      <RiskPanel isAdmin />
    </AppShell>
  );
}
