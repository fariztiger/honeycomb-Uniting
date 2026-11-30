"use client";

import { Crosshair, LayoutDashboard, NotebookPen, TerminalSquare, Workflow, type LucideIcon } from "lucide-react";

export type TabId = "dashboard" | "vuln" | "recon" | "workspace";

const TABS: { id: TabId; label: string; hint: string; icon: LucideIcon }[] = [
  { id: "dashboard", label: "Dashboard", hint: "Quick actions", icon: LayoutDashboard },
  { id: "vuln", label: "Vuln Assessment", hint: "Active scanning", icon: Crosshair },
  { id: "recon", label: "Recon Arsenal", hint: "Pipelines & assets", icon: Workflow },
  { id: "workspace", label: "Workspace", hint: "Notes & report", icon: NotebookPen },
];

export default function Sidebar({ active, onChange }: { active: TabId; onChange: (tab: TabId) => void }) {
  return (
    <aside className="flex w-full shrink-0 flex-col border-b border-edge bg-black/50 md:w-60 md:border-r md:border-b-0">
      <div className="flex items-center gap-3 px-5 py-5">
        <div className="grid size-9 place-items-center rounded-lg border border-neon/40 bg-neon/10 text-neon glow">
          <TerminalSquare className="size-5" />
        </div>
        <div>
          <div className="font-mono text-sm font-semibold text-neon">hacker-terminal</div>
          <div className="text-[11px] text-zinc-500">security dashboard</div>
        </div>
      </div>
      <nav className="flex gap-1 overflow-x-auto px-3 pb-3 md:flex-col md:overflow-visible">
        {TABS.map((tab) => {
          const Icon = tab.icon;
          const selected = tab.id === active;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onChange(tab.id)}
              aria-current={selected ? "page" : undefined}
              className={`group flex min-w-fit items-center gap-3 rounded-lg px-3 py-2.5 text-left transition ${
                selected ? "bg-neon/10 text-neon ring-1 ring-neon/30" : "text-zinc-400 hover:bg-white/5 hover:text-zinc-100"
              }`}
            >
              <Icon className="size-4 shrink-0" />
              <span className="text-sm font-medium">{tab.label}</span>
              <span className="ml-auto hidden text-[10px] text-zinc-600 xl:block">{tab.hint}</span>
            </button>
          );
        })}
      </nav>
      <div className="mt-auto hidden px-5 py-4 text-[11px] leading-relaxed text-zinc-600 md:block">
        Only test systems you own or are explicitly authorised to assess.
      </div>
    </aside>
  );
}
