"use client";

import { useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Bookmark, Download, Play, Square, Trash2 } from "lucide-react";
import TerminalPane, { type TerminalHandle } from "../TerminalPane";
import { Badge, Button, Card, Field, inputClass } from "../ui";
import { usePersistentState } from "@/lib/usePersistentState";
import {
  CATALOG,
  TEMPLATES,
  assetsToJson,
  assetsToText,
  catalogFor,
  newUid,
  runPipeline,
  type Asset,
  type Pipeline,
  type PipelineStep,
} from "@/lib/pipelines";
import { download } from "@/lib/report";
import type { AppContext } from "@/lib/types";

export default function ReconTab({ ctx }: { ctx: AppContext }) {
  const [steps, setSteps, stepsReady] = usePersistentState<PipelineStep[]>("ht.pipeline.steps", []);
  const [custom, setCustom] = usePersistentState<Pipeline[]>("ht.pipeline.templates", []);
  const [seedText, setSeedText] = usePersistentState("ht.pipeline.seeds", "");
  const [assets, setAssets] = useState<Asset[]>([]);
  const [running, setRunning] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const terminal = useRef<TerminalHandle>(null);
  const cancelled = useRef(false);

  const templates = useMemo(() => [...TEMPLATES, ...custom], [custom]);
  const seeds = useMemo(
    () => (seedText.trim() ? seedText.split(/[\s,]+/).filter(Boolean) : ctx.scope.filter((s) => !s.includes("*"))),
    [seedText, ctx.scope],
  );
  const ready = ctx.authorized && ctx.token.length > 0 && ctx.scope.length > 0 && steps.length > 0 && seeds.length > 0;

  const addStep = (tool: PipelineStep["tool"], profile?: string) =>
    setSteps((prev) => [...prev, { uid: newUid(), tool, profile }]);
  const move = (index: number, delta: -1 | 1) =>
    setSteps((prev) => {
      const next = [...prev];
      const swap = index + delta;
      if (swap < 0 || swap >= next.length) return prev;
      [next[index], next[swap]] = [next[swap], next[index]];
      return next;
    });
  const remove = (uid: string) => setSteps((prev) => prev.filter((s) => s.uid !== uid));

  const loadTemplate = (id: string) => {
    const template = templates.find((t) => t.id === id);
    if (!template) return;
    setSteps(template.steps.map((s) => ({ ...s, uid: newUid() })));
    setNotice(`Loaded "${template.name}".`);
  };

  const saveTemplate = () => {
    const name = window.prompt("Name for this pipeline template?")?.trim();
    if (!name || steps.length === 0) return;
    const template: Pipeline = {
      id: `custom-${newUid()}`,
      name: name.slice(0, 80),
      steps: steps.map(({ tool, profile }) => ({ uid: newUid(), tool, profile })),
    };
    setCustom((prev) => [...prev, template]);
    setNotice(`Saved "${template.name}".`);
  };

  const deleteTemplate = (id: string) => setCustom((prev) => prev.filter((t) => t.id !== id));

  const run = async () => {
    cancelled.current = false;
    setRunning(true);
    setAssets([]);
    setNotice(null);
    terminal.current?.clear();
    const result = await runPipeline({
      token: ctx.token,
      operator: ctx.operator,
      scope: ctx.scope,
      steps,
      seeds,
      log: (line) => terminal.current?.write(`${line}\r\n`),
      isCancelled: () => cancelled.current,
    });
    setAssets(result);
    setRunning(false);
    terminal.current?.write(`\r\n[pipeline] finished. ${result.length} asset row(s).\r\n`);
  };

  return (
    <div className="grid gap-6 xl:grid-cols-[260px_minmax(0,1fr)]">
      <Card title="Tool palette">
        <ul className="space-y-2">
          {CATALOG.map((entry) => (
            <li
              key={`${entry.tool}-${entry.profile ?? ""}`}
              className="flex items-center justify-between gap-2 rounded-lg border border-edge bg-black/30 px-3 py-2"
            >
              <div className="min-w-0">
                <div className="truncate text-sm text-zinc-100">{entry.label}</div>
                <div className="text-[11px] text-zinc-500">{entry.stage}</div>
              </div>
              {entry.implemented ? (
                <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => addStep(entry.tool, entry.profile)}>
                  Add
                </Button>
              ) : (
                <Badge>soon</Badge>
              )}
            </li>
          ))}
        </ul>
      </Card>

      <div className="min-w-0 space-y-6">
        <Card
          title="Pipeline builder"
          actions={
            <>
              <select
                aria-label="Load template"
                className={`${inputClass} w-auto py-1.5 text-xs`}
                defaultValue=""
                onChange={(e) => {
                  loadTemplate(e.target.value);
                  e.target.value = "";
                }}
              >
                <option value="" disabled>
                  Load template…
                </option>
                {templates.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
              <Button variant="ghost" onClick={saveTemplate} disabled={steps.length === 0}>
                <Bookmark className="size-3.5" />
                Save template
              </Button>
            </>
          }
        >
          {!stepsReady ? null : steps.length === 0 ? (
            <p className="text-sm text-zinc-500">Add tools from the palette, or load a template, to build a chain. Each step feeds its live hosts into the next.</p>
          ) : (
            <ol className="space-y-2">
              {steps.map((step, index) => {
                const entry = catalogFor(step);
                return (
                  <li key={step.uid} className="flex items-center gap-3 rounded-lg border border-edge bg-black/40 px-3 py-2">
                    <span className="font-mono text-xs text-neon">{String(index + 1).padStart(2, "0")}</span>
                    <span className="text-sm text-zinc-100">{entry?.label ?? step.tool}</span>
                    <span className="text-xs text-zinc-500">{entry?.stage}</span>
                    {!entry?.implemented && <Badge tone="amber">skipped until wrapper ships</Badge>}
                    <div className="ml-auto flex gap-1">
                      <Button variant="ghost" className="p-1.5" aria-label="Move up" onClick={() => move(index, -1)} disabled={index === 0}>
                        <ArrowUp className="size-3.5" />
                      </Button>
                      <Button variant="ghost" className="p-1.5" aria-label="Move down" onClick={() => move(index, 1)} disabled={index === steps.length - 1}>
                        <ArrowDown className="size-3.5" />
                      </Button>
                      <Button variant="danger" className="p-1.5" aria-label="Remove step" onClick={() => remove(step.uid)}>
                        <Trash2 className="size-3.5" />
                      </Button>
                    </div>
                  </li>
                );
              })}
            </ol>
          )}

          {custom.length > 0 && (
            <div className="mt-4 flex flex-wrap gap-2 border-t border-edge pt-3">
              <span className="text-xs text-zinc-500">Your templates:</span>
              {custom.map((t) => (
                <span key={t.id} className="inline-flex items-center gap-1 rounded border border-edge px-2 py-0.5 text-xs text-zinc-300">
                  {t.name}
                  <button type="button" aria-label={`Delete ${t.name}`} className="text-zinc-500 hover:text-red-300" onClick={() => deleteTemplate(t.id)}>
                    ×
                  </button>
                </span>
              ))}
            </div>
          )}
        </Card>

        <Card title="Run">
          <div className="grid gap-4 md:grid-cols-[1fr_auto] md:items-end">
            <Field label="Seed targets" hint={`Leave empty to use the scope (${seeds.length} seed${seeds.length === 1 ? "" : "s"}).`}>
              <input
                className={inputClass}
                value={seedText}
                onChange={(e) => setSeedText(e.target.value)}
                placeholder={ctx.scope.join(", ") || "10.0.0.0/24"}
                spellCheck={false}
              />
            </Field>
            <div className="flex gap-2">
              <Button onClick={run} disabled={!ready || running}>
                <Play className="size-4" />
                Run pipeline
              </Button>
              <Button variant="danger" onClick={() => (cancelled.current = true)} disabled={!running}>
                <Square className="size-4" />
                Stop
              </Button>
            </div>
          </div>
          {!ctx.authorized && <p className="mt-3 text-xs text-amber-300">Confirm authorization in the header to run pipelines.</p>}
          {notice && <p className="mt-3 text-xs text-zinc-400">{notice}</p>}
          <div className="mt-4">
            <TerminalPane ref={terminal} className="h-[300px]" banner="Pipeline log. Steps stream here as they run." />
          </div>
        </Card>

        <Card
          title={`Discovered assets (${assets.length})`}
          actions={
            <>
              <Button variant="ghost" disabled={assets.length === 0} onClick={() => download("assets.txt", assetsToText(assets), "text/plain")}>
                <Download className="size-3.5" />
                .txt
              </Button>
              <Button variant="ghost" disabled={assets.length === 0} onClick={() => download("assets.json", assetsToJson(assets), "application/json")}>
                <Download className="size-3.5" />
                .json
              </Button>
            </>
          }
        >
          {assets.length === 0 ? (
            <p className="text-sm text-zinc-500">Assets appear here when a pipeline finishes.</p>
          ) : (
            <div className="max-h-72 overflow-auto">
              <table className="w-full font-mono text-xs">
                <thead className="text-left text-zinc-500">
                  <tr>
                    <th className="py-1 pr-3">host</th>
                    <th className="py-1 pr-3">port</th>
                    <th className="py-1 pr-3">service</th>
                    <th className="py-1">source</th>
                  </tr>
                </thead>
                <tbody>
                  {assets.map((a, i) => (
                    <tr key={`${a.host}-${a.port}-${i}`} className="border-t border-edge/60 text-zinc-300">
                      <td className="py-1 pr-3 text-neon">{a.host}</td>
                      <td className="py-1 pr-3">{a.port ?? "—"}</td>
                      <td className="py-1 pr-3">{a.service ?? "—"}</td>
                      <td className="py-1 text-zinc-500">{a.source}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
