"use client";
/** Instructor/advisor support cases (Reporting Phase 4). */
import AppShell from "@/components/AppShell";
import InterventionPanel from "@/components/InterventionPanel";
import { useRequireRole } from "@/lib/auth-context";

export default function InstructorInterventionsPage() {
  const user = useRequireRole(["instructor"]);
  return (
    <AppShell title="เคสช่วยเหลือในความดูแล">
      {!user && null}
      <InterventionPanel />
    </AppShell>
  );
}
