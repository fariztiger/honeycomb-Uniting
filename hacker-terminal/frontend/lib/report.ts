import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Job } from "./types";

export interface ReportInput {
  title: string;
  operator: string;
  engagementId: string;
  scope: string[];
  generatedAt: Date;
  jobs: Job[];
  notes: string;
  redact: boolean;
}

/** Masks values that commonly leak in notes and tool output. Keeps the structure readable. */
const SECRET_PATTERNS: [RegExp, string][] = [
  [/eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}/g, "[REDACTED-JWT]"],
  [/((?:set-cookie|cookie|authorization)\s*:\s*)[^\n]+/gi, "$1[REDACTED]"],
  [/(bearer\s+)[A-Za-z0-9._~+/=-]{8,}/gi, "$1[REDACTED]"],
];

export function redactSecrets(text: string): string {
  return SECRET_PATTERNS.reduce((out, [pattern, replacement]) => out.replace(pattern, replacement), text);
}

const cell = (value: unknown) => String(value ?? "—").replace(/\|/g, "\\|").replace(/\r?\n/g, " ");

export function buildMarkdownReport(input: ReportInput): string {
  const hosts = new Set<string>();
  let ports = 0;
  const notable: { target: string; address: string; port: number; protocol: string; service: string; severity: string; reason: string }[] = [];

  for (const job of input.jobs) {
    for (const host of job.summary?.hosts ?? []) {
      hosts.add(host.address);
      ports += host.ports.length;
    }
    for (const item of job.summary?.notable ?? []) {
      notable.push({ target: job.target, ...item });
    }
  }

  const lines: string[] = [
    `# ${input.title}`,
    "",
    `- **Generated:** ${input.generatedAt.toISOString()}`,
    `- **Operator:** ${input.operator || "unspecified"}`,
    `- **Engagement:** ${input.engagementId || "—"}`,
    `- **Scope:** ${input.scope.join(", ") || "—"}`,
    "",
    "> Authorised testing only. Findings are leads that must be verified before they are reported.",
    "",
    "## Summary",
    "",
    "| Metric | Value |",
    "|---|---|",
    `| Jobs | ${input.jobs.length} |`,
    `| Hosts observed | ${hosts.size} |`,
    `| Open ports | ${ports} |`,
    `| Notable exposures | ${notable.length} |`,
    "",
    "## Notable exposures",
    "",
  ];

  if (notable.length === 0) {
    lines.push("None recorded.", "");
  } else {
    lines.push("| Target | Address | Port | Service | Severity | Reason |", "|---|---|---|---|---|---|");
    for (const n of notable) {
      lines.push(`| ${cell(n.target)} | ${cell(n.address)} | ${n.port}/${cell(n.protocol)} | ${cell(n.service)} | ${cell(n.severity)} | ${cell(n.reason)} |`);
    }
    lines.push("");
  }

  lines.push("## Scan results", "");
  for (const job of input.jobs) {
    lines.push(
      `### ${job.tool} · ${job.profile} → ${job.target}`,
      "",
      `- **Status:** ${job.status}${job.exit_code !== null ? ` (exit ${job.exit_code})` : ""}${job.reason ? ` — ${job.reason}` : ""}`,
      `- **Started:** ${job.started_at ?? "—"} · **Finished:** ${job.finished_at ?? "—"}`,
      "",
      "```",
      job.command.join(" "),
      "```",
      "",
    );
    const hostRows = (job.summary?.hosts ?? []).flatMap((host) => host.ports.map((p) => ({ host: host.address, ...p })));
    if (hostRows.length === 0) {
      lines.push("_No open ports recorded._", "");
    } else {
      lines.push("| Address | Port | Service | Version |", "|---|---|---|---|");
      for (const row of hostRows) {
        lines.push(`| ${cell(row.host)} | ${row.port}/${cell(row.protocol)} | ${cell(row.service)} | ${cell([row.product, row.version].filter(Boolean).join(" "))} |`);
      }
      lines.push("");
    }
  }

  lines.push("## Analyst notes", "", input.notes.trim() || "_No notes._", "");
  const markdown = lines.join("\n");
  return input.redact ? redactSecrets(markdown) : markdown;
}

const DOCUMENT_STYLE = `
body{background:#050706;color:#cfeedd;font:15px/1.6 system-ui,sans-serif;max-width:920px;margin:40px auto;padding:0 20px}
h1,h2,h3{color:#3dff6e}h1{border-bottom:1px solid #17301f;padding-bottom:8px}
table{border-collapse:collapse;width:100%;margin:12px 0;font-size:13px}
th,td{border:1px solid #17301f;padding:6px 8px;text-align:left}th{background:#0a0f0c}
code,pre{font-family:ui-monospace,Menlo,Consolas,monospace;background:#0a0f0c;border-radius:6px}
pre{padding:12px;overflow:auto}code{padding:1px 5px}blockquote{border-left:3px solid #3dff6e;margin:0;padding:4px 14px;color:#9bd3ad}
`;

/** Standalone HTML version of the report (rendered with the same safe Markdown pipeline). */
export function buildHtmlReport(markdown: string, title: string): string {
  const body = renderToStaticMarkup(createElement(ReactMarkdown, { remarkPlugins: [remarkGfm] }, markdown));
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="robots" content="noindex"><title>${title}</title><style>${DOCUMENT_STYLE}</style></head><body>${body}</body></html>`;
}

export function download(filename: string, content: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
