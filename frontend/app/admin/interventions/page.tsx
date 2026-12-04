"use client";
/** Admin student support cases (Reporting Phase 4). */
import AppShell from "@/components/AppShell";
import InterventionPanel from "@/components/InterventionPanel";
import { useRequireRole } from "@/lib/auth-context";

export default function AdminInterventionsPage() {
  const user = useRequireRole(["admin"]);
  return (
    <AppShell title="เคสช่วยเหลือนักศึกษา">
      {!user && null}
      <InterventionPanel isAdmin />
    </AppShell>
  );
}
