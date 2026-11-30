"use client";

import { useMemo, useState } from "react";
import Sidebar, { type TabId } from "./Sidebar";
import Header from "./Header";
import DashboardTab from "./tabs/DashboardTab";
import VulnTab from "./tabs/VulnTab";
import ReconTab from "./tabs/ReconTab";
import WorkspaceTab from "./tabs/WorkspaceTab";
import { usePersistentState } from "@/lib/usePersistentState";
import type { AppContext } from "@/lib/types";

export function parseScope(text: string): string[] {
  return [...new Set(text.split(/[\s,]+/).map((s) => s.trim()).filter(Boolean))];
}

export default function AppShell() {
  const [tab, setTab] = usePersistentState<TabId>("ht.tab", "dashboard");
  const [scopeText, setScopeText] = usePersistentState("ht.scope", "");
  const [authorized, setAuthorized] = usePersistentState("ht.authorized", false);
  const [operator, setOperator] = usePersistentState("ht.operator", "analyst");
  const [token, setToken] = usePersistentState("ht.token", "", "session");
  const [jobId, setJobId] = useState<string | null>(null);

  const scope = useMemo(() => parseScope(scopeText), [scopeText]);
  const ctx: AppContext = { token, operator, scope, authorized };

  const openJob = (id: string) => {
    setJobId(id);
    setTab("vuln");
  };

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <Sidebar active={tab} onChange={setTab} />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header
          scopeText={scopeText}
          onScopeChange={setScopeText}
          authorized={authorized}
          onAuthorizedChange={setAuthorized}
          token={token}
          onTokenChange={setToken}
          operator={operator}
          onOperatorChange={setOperator}
          scopeCount={scope.length}
        />
        <main className="flex-1 space-y-6 p-4 md:p-6">
          {tab === "dashboard" && <DashboardTab ctx={ctx} onOpenJob={openJob} />}
          {tab === "vuln" && <VulnTab ctx={ctx} jobId={jobId} onJobChange={setJobId} />}
          {tab === "recon" && <ReconTab ctx={ctx} />}
          {tab === "workspace" && <WorkspaceTab ctx={ctx} />}
        </main>
      </div>
    </div>
  );
}
