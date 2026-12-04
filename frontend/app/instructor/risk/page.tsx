"use client";
/** Instructor/advisor at-risk students (server scopes to own + assigned). */
import AppShell from "@/components/AppShell";
import RiskPanel from "@/components/RiskPanel";
import { useRequireRole } from "@/lib/auth-context";

export default function InstructorRiskPage() {
  const user = useRequireRole(["instructor"]);
  return (
    <AppShell title="นักศึกษาเสี่ยงในความดูแล">
      {!user && null}
      <RiskPanel />
    </AppShell>
  );
}
