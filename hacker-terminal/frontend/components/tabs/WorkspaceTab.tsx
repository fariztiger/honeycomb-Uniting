"use client";

import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { FileText, FileCode, Eraser, Wand2 } from "lucide-react";
import { Badge, Button, Card, Toggle } from "../ui";
import { usePersistentState } from "@/lib/usePersistentState";
import { errorText } from "@/lib/api";
import { getJob, listJobs } from "@/lib/jobs";
import { buildHtmlReport, buildMarkdownReport, download } from "@/lib/report";
import type { AppContext, Job } from "@/lib/types";

const SNIPPETS: { label: string; text: string }[] = [
  { label: "Finding", text: "\n## Finding: <title>\n- **Severity:** \n- **Affected:** \n- **Evidence:** \n- **Impact:** \n- **Remediation:** \n" },
  { label: "Credentials", text: "\n### Credentials (redact before sharing)\n- user: `<user>`\n- password: `<password>`\n" },
  { label: "Cookie", text: "\n### Session cookie\n```\nCookie: session=<value>\n```\n" },
  { label: "JWT", text: "\n### JWT\n- alg: \n- claims: \n```\n<token>\n```\n" },
];

export default function WorkspaceTab({ ctx }: { ctx: AppContext }) {
  const [notes, setNotes] = usePersistentState("ht.notes", "# Session notes\n\nTrack findings, cookies, and JWTs here.\n");
  const [engagement, setEngagement] = usePersistentState("ht.engagement", "");
  const [redact, setRedact] = usePersistentState("ht.redact", true);
  const [report, setReport] = useState<string | null>(null);
  const [jobCount, setJobCount] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const insert = (text: string) => setNotes((prev) => `${prev}${text}`);

  const generate = async () => {
    setBusy(true);
    setError(null);
    try {
      const listed = (await listJobs(ctx.token)).filter((j) => j.status !== "running" && j.status !== "queued");
      const detailed: Job[] = [];
      for (const job of listed.slice(0, 50)) {
        detailed.push(await getJob(ctx.token, job.id));
      }
      setJobCount(detailed.length);
      setReport(
        buildMarkdownReport({
          title: `Security assessment${engagement ? ` · ${engagement}` : ""}`,
          operator: ctx.operator,
          engagementId: engagement,
          scope: ctx.scope,
          generatedAt: new Date(),
          jobs: detailed,
          notes,
          redact,
        }),
      );
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const stamp = new Date().toISOString().slice(0, 10);

  return (
    <div className="grid gap-6 xl:grid-cols-2">
      <Card
        title="Notes & scratchpad"
        actions={
          <>
            {SNIPPETS.map((s) => (
              <Button key={s.label} variant="ghost" className="px-2 py-1 text-xs" onClick={() => insert(s.text)}>
                + {s.label}
              </Button>
            ))}
            <Button variant="danger" className="px-2 py-1 text-xs" onClick={() => setNotes("")} aria-label="Clear notes">
              <Eraser className="size-3.5" />
            </Button>
          </>
        }
      >
        <textarea
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          spellCheck={false}
          className="h-[520px] w-full resize-y rounded-md border border-edge bg-black/60 p-3 font-mono text-sm leading-relaxed text-zinc-100 focus:border-neon/60 focus:outline-none"
        />
        <p className="mt-2 text-xs text-zinc-500">
          Saved in this browser (localStorage). Markdown is rendered without raw HTML, so pasted tags stay inert.
        </p>
      </Card>

      <div className="min-w-0 space-y-6">
        <Card title="Preview">
          <div className="md-preview h-[260px] overflow-auto pr-2">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{notes || "_Empty._"}</ReactMarkdown>
          </div>
        </Card>

        <Card
          title="Report generator"
          actions={report ? <Badge tone="green">{jobCount} job(s)</Badge> : undefined}
        >
          <div className="grid gap-4 md:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-xs font-medium tracking-wide text-zinc-400 uppercase">Engagement ID</span>
              <input
                className="w-full rounded-md border border-edge bg-black/60 px-3 py-2 font-mono text-sm text-zinc-100 focus:border-neon/60 focus:outline-none"
                value={engagement}
                onChange={(e) => setEngagement(e.target.value.replace(/[^A-Za-z0-9_-]/g, "").slice(0, 64))}
                placeholder="ENG-2026-014"
              />
            </label>
            <div className="flex items-end">
              <Toggle checked={redact} onChange={setRedact} label="Redact JWTs, cookies, bearer tokens" />
            </div>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button onClick={generate} disabled={!ctx.token || busy}>
              <Wand2 className="size-4" />
              {busy ? "Compiling…" : "Compile report from jobs"}
            </Button>
            <Button variant="ghost" disabled={!report} onClick={() => report && download(`report-${stamp}.md`, report, "text/markdown")}>
              <FileText className="size-4" />
              Markdown
            </Button>
            <Button
              variant="ghost"
              disabled={!report}
              onClick={() => report && download(`report-${stamp}.html`, buildHtmlReport(report, "Security report"), "text/html")}
            >
              <FileCode className="size-4" />
              HTML
            </Button>
          </div>
          {error && <p className="mt-3 text-sm text-red-300">{error}</p>}
          {report ? (
            <div className="md-preview mt-4 max-h-[420px] overflow-auto rounded-md border border-edge bg-black/40 p-4">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{report}</ReactMarkdown>
            </div>
          ) : (
            <p className="mt-4 text-sm text-zinc-500">
              Combines completed jobs (Vulnerability and Recon tabs), your notes, and the scope into one document.
            </p>
          )}
        </Card>
      </div>
    </div>
  );
}
