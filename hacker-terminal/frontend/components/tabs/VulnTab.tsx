"use client";

import { useEffect, useRef, useState } from "react";
import { Ban, Radar, Lock } from "lucide-react";
import TerminalPane, { type TerminalHandle } from "../TerminalPane";
import SummaryPanel from "../SummaryPanel";
import { Badge, Button, Card, Field, inputClass } from "../ui";
import { api, errorText } from "@/lib/api";
import { attachStream, cancelJob, startJob } from "@/lib/jobs";
import type { AppContext, StreamEvent, Summary, ToolInfo } from "@/lib/types";

const PLANNED_TOOLS = [
  { name: "Nikto", desc: "Web server misconfigurations and outdated software" },
  { name: "Nuclei", desc: "Template-based scanning (cve, misconfig, default-logins)" },
  { name: "SQLMap", desc: "Read-only SQLi detection" },
];

export default function VulnTab({
  ctx,
  jobId,
  onJobChange,
}: {
  ctx: AppContext;
  jobId: string | null;
  onJobChange: (id: string | null) => void;
}) {
  const terminal = useRef<TerminalHandle>(null);
  const [tools, setTools] = useState<ToolInfo[]>([]);
  const [target, setTarget] = useState(ctx.scope[0] ?? "");
  const [profile, setProfile] = useState("quick");
  const [status, setStatus] = useState("idle");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const ready = ctx.authorized && ctx.token.length > 0 && ctx.scope.length > 0;

  const nmap = tools.find((t) => t.name === "nmap");

  useEffect(() => {
    if (!ctx.token) return;
    api<ToolInfo[]>("/tools", { token: ctx.token })
      .then(setTools)
      .catch((err) => setError(errorText(err)));
  }, [ctx.token]);

  // Attach to the job's stream. The server replays earlier output, so reopening a job shows its full log.
  useEffect(() => {
    if (!jobId || !ctx.token) return;
    let active = true;
    terminal.current?.clear();
    setSummary(null);
    setStatus("connecting");

    const onEvent = (event: StreamEvent) => {
      if (!active) return;
      switch (event.type) {
        case "output":
          terminal.current?.write(event.data);
          break;
        case "notice":
          terminal.current?.write(`\r\n\x1b[33m[${event.level}] ${event.message}\x1b[0m\r\n`);
          break;
        case "status":
          setStatus(event.status);
          break;
        case "exit":
          setStatus(event.status);
          terminal.current?.write(
            `\r\n\x1b[1m[exit] ${event.status}${event.exit_code !== null ? ` code=${event.exit_code}` : ""}${
              event.reason ? ` (${event.reason})` : ""
            }\x1b[0m\r\n`,
          );
          break;
        case "summary":
          setSummary(event.data);
          break;
        case "error":
          setError(event.message);
          break;
        case "end":
          break;
      }
    };

    const stream = attachStream(jobId, ctx.token, onEvent);
    return () => {
      active = false;
      stream.close();
    };
  }, [jobId, ctx.token]);

  const run = async () => {
    setError(null);
    setBusy(true);
    try {
      const job = await startJob(ctx.token, {
        tool: "nmap",
        profile,
        target: target.trim(),
        scope: ctx.scope,
        authorization_confirmed: true,
        operator: ctx.operator,
      });
      onJobChange(job.id);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const stop = async () => {
    if (!jobId || !ctx.token) return;
    try {
      await cancelJob(ctx.token, jobId);
    } catch (err) {
      setError(errorText(err));
    }
  };

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_380px]">
      <div className="min-w-0 space-y-6">
        <Card title="Target & scan">
          <div className="grid gap-4 md:grid-cols-[1fr_auto] md:items-end">
            <Field label="Target" hint="IP, CIDR, or http(s) URL. Must fall inside the scope.">
              <input
                className={inputClass}
                list="scope-entries"
                value={target}
                onChange={(e) => setTarget(e.target.value)}
                placeholder="10.0.0.5 or 10.0.0.0/30"
                spellCheck={false}
              />
              <datalist id="scope-entries">
                {ctx.scope.map((entry) => (
                  <option key={entry} value={entry} />
                ))}
              </datalist>
            </Field>
            <div className="flex gap-2">
              <Button onClick={run} disabled={!ready || busy || !target.trim()}>
                <Radar className="size-4" />
                Run Nmap
              </Button>
              <Button variant="danger" onClick={stop} disabled={!jobId || busy || status !== "running"}>
                <Ban className="size-4" />
                Stop
              </Button>
            </div>
          </div>

          {!ready && (
            <p className="mt-3 flex items-center gap-2 text-xs text-amber-300">
              <Lock className="size-3.5" />
              Set the API token, add a scope, and confirm authorization in the header to run scans.
            </p>
          )}

          <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {(nmap?.profiles ?? []).map((p) => (
              <button
                key={p.key}
                type="button"
                onClick={() => setProfile(p.key)}
                aria-pressed={profile === p.key}
                className={`rounded-lg border p-3 text-left transition ${
                  profile === p.key ? "border-neon/60 bg-neon/10" : "border-edge bg-black/30 hover:border-neon/30"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium text-zinc-100">{p.label}</span>
                  {p.requires_privilege && <Badge tone="amber">root</Badge>}
                </div>
                <p className="mt-1 text-xs text-zinc-500">{p.description}</p>
              </button>
            ))}
          </div>

          <div className="mt-5 flex flex-wrap items-center gap-2 border-t border-edge pt-4">
            <span className="mr-1 text-xs text-zinc-500">Planned wrappers:</span>
            {PLANNED_TOOLS.map((tool) => (
              <Badge key={tool.name} tone="neutral">
                {tool.name} · soon
              </Badge>
            ))}
          </div>
        </Card>

        <Card
          title="Live output"
          actions={
            <>
              {jobId && <Badge tone={status === "succeeded" ? "green" : status === "failed" ? "red" : "blue"}>{status}</Badge>}
              {jobId && <span className="hidden font-mono text-[11px] text-zinc-600 md:inline">job {jobId.slice(0, 8)}</span>}
            </>
          }
        >
          {error && <p className="mb-3 text-sm text-red-300">{error}</p>}
          <TerminalPane ref={terminal} className="h-[460px]" />
        </Card>
      </div>

      <div className="min-w-0">
        <SummaryPanel summary={summary} status={status} />
      </div>
    </div>
  );
}
