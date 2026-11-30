"use client";

import { useEffect, useState } from "react";
import { Play, Lock } from "lucide-react";
import { Badge, Button, Card, statusTone } from "../ui";
import { PRESETS, type Preset } from "@/lib/presets";
import { getJob, listJobs, startJob } from "@/lib/jobs";
import { errorText } from "@/lib/api";
import { isTerminal, type AppContext, type Job } from "@/lib/types";

const MAX_TARGETS_PER_PRESET = 5;

export default function DashboardTab({ ctx, onOpenJob }: { ctx: AppContext; onOpenJob: (id: string) => void }) {
  const [runs, setRuns] = useState<Job[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const ready = ctx.authorized && ctx.token.length > 0 && ctx.scope.length > 0;

  // Load recent jobs when the token is available.
  useEffect(() => {
    if (!ctx.token) return;
    let cancelled = false;
    listJobs(ctx.token)
      .then((jobs) => !cancelled && setRuns(jobs))
      .catch((error) => !cancelled && setMessage(errorText(error)));
    return () => {
      cancelled = true;
    };
  }, [ctx.token]);

  // Poll only while something is still running.
  const activeKey = runs.filter((j) => !isTerminal(j.status)).map((j) => j.id).join(",");
  useEffect(() => {
    if (!activeKey || !ctx.token) return;
    const ids = activeKey.split(",");
    const timer = setInterval(async () => {
      const updates = await Promise.all(ids.map((id) => getJob(ctx.token, id).catch(() => null)));
      setRuns((prev) => prev.map((job) => updates.find((u) => u?.id === job.id) ?? job));
    }, 2000);
    return () => clearInterval(timer);
  }, [activeKey, ctx.token]);

  const launch = async (preset: Preset) => {
    setMessage(null);
    if (!preset.implemented || !preset.profile) {
      setMessage(`${preset.label} needs the ${preset.missing ?? "backend wrapper"}. Not available yet.`);
      return;
    }
    const targets = ctx.scope.filter((entry) => !entry.includes("*")).slice(0, MAX_TARGETS_PER_PRESET);
    if (targets.length === 0) {
      setMessage("Add at least one concrete target to the scope (wildcards cannot be scanned directly).");
      return;
    }
    setBusy(true);
    try {
      const started: Job[] = [];
      for (const target of targets) {
        started.push(
          await startJob(ctx.token, {
            tool: preset.tool,
            profile: preset.profile,
            target,
            scope: ctx.scope,
            authorization_confirmed: true,
            operator: ctx.operator,
          }),
        );
      }
      setRuns((prev) => [...started, ...prev]);
      if (targets.length < ctx.scope.length) {
        setMessage(`Started ${targets.length} job(s). Limited to ${MAX_TARGETS_PER_PRESET} targets per preset.`);
      }
    } catch (error) {
      setMessage(errorText(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <section>
        <div className="mb-3 flex items-end justify-between gap-4">
          <div>
            <h1 className="text-lg font-semibold text-zinc-100">Quick actions</h1>
            <p className="text-sm text-zinc-500">Launch a preset against every concrete entry in the scope.</p>
          </div>
          {!ready && (
            <Badge tone="amber">
              <Lock className="mr-1 size-3" />
              {!ctx.token ? "set API token" : !ctx.authorized ? "confirm authorization" : "add a scope"}
            </Badge>
          )}
        </div>
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {PRESETS.map((preset) => (
            <div
              key={preset.id}
              className="group flex flex-col justify-between rounded-xl border border-edge bg-panel/80 p-4 transition hover:border-neon/40"
            >
              <div>
                <div className="flex items-center justify-between">
                  <h2 className="font-semibold text-zinc-100">{preset.label}</h2>
                  {!preset.implemented && <Badge>coming soon</Badge>}
                </div>
                <p className="mt-1.5 text-sm text-zinc-500">{preset.description}</p>
              </div>
              <Button
                className="mt-4 w-full"
                variant={preset.implemented ? "primary" : "ghost"}
                disabled={!ready || busy || !preset.implemented}
                onClick={() => launch(preset)}
              >
                <Play className="size-3.5" />
                {preset.implemented ? "Launch" : "Unavailable"}
              </Button>
            </div>
          ))}
        </div>
        {message && <p className="mt-3 text-sm text-amber-300">{message}</p>}
      </section>

      <Card title="Recent jobs">
        {runs.length === 0 ? (
          <p className="text-sm text-zinc-500">No jobs yet. Launch a preset or start a scan from the Vulnerability tab.</p>
        ) : (
          <ul className="divide-y divide-edge">
            {runs.map((job) => (
              <li key={job.id} className="flex flex-wrap items-center gap-3 py-3">
                <Badge tone={statusTone(job.status)}>{job.status}</Badge>
                <span className="font-mono text-sm text-zinc-200">
                  {job.tool} · {job.profile}
                </span>
                <span className="font-mono text-sm text-neon/80">{job.target}</span>
                <span className="text-xs text-zinc-500">{new Date(job.created_at).toLocaleString()}</span>
                <Button variant="ghost" className="ml-auto px-2.5 py-1 text-xs" onClick={() => onOpenJob(job.id)}>
                  Open
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
