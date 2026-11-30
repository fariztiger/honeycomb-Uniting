"use client";

import { Badge, Card, type Tone } from "./ui";
import type { Summary } from "@/lib/types";

const SEVERITY_TONE: Record<string, Tone> = { high: "red", medium: "amber" };

export default function SummaryPanel({ summary, status }: { summary: Summary | null; status: string }) {
  if (!summary) {
    return (
      <Card title="Summary">
        <p className="text-sm text-zinc-500">
          {status === "idle" ? "Run a scan to see parsed findings here." : "Waiting for parsed results…"}
        </p>
      </Card>
    );
  }
  if (summary.error) {
    return (
      <Card title="Summary">
        <p className="text-sm text-red-300">{summary.error}</p>
      </Card>
    );
  }
  return (
    <Card title="Summary" actions={<Badge tone="green">{summary.tool}</Badge>}>
      <div className="grid grid-cols-3 gap-3 text-center">
        <Stat label="Hosts up" value={summary.hosts_up} />
        <Stat label="Open ports" value={summary.open_ports} />
        <Stat label="Notable" value={summary.notable.length} tone={summary.notable.length ? "text-amber-300" : undefined} />
      </div>

      <h3 className="mt-5 mb-2 text-xs font-semibold tracking-wide text-zinc-400 uppercase">Notable exposures</h3>
      {summary.notable.length === 0 ? (
        <p className="text-sm text-zinc-500">No commonly risky services exposed.</p>
      ) : (
        <ul className="space-y-2">
          {summary.notable.map((item) => (
            <li key={`${item.address}:${item.port}`} className="rounded-md border border-edge bg-black/40 p-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-sm text-zinc-100">
                  {item.address}:{item.port}/{item.protocol}
                </span>
                <Badge tone={SEVERITY_TONE[item.severity] ?? "neutral"}>{item.severity}</Badge>
              </div>
              <p className="mt-1 text-xs text-zinc-400">{item.reason}</p>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-3 text-[11px] text-zinc-600">Findings are leads to verify manually, not confirmed vulnerabilities.</p>

      <h3 className="mt-5 mb-2 text-xs font-semibold tracking-wide text-zinc-400 uppercase">Open ports</h3>
      <div className="max-h-72 space-y-3 overflow-auto pr-1">
        {summary.hosts.map((host) => (
          <div key={host.address}>
            <div className="font-mono text-xs text-neon">{host.address}</div>
            <table className="mt-1 w-full font-mono text-xs">
              <tbody>
                {host.ports.map((port) => (
                  <tr key={`${port.port}/${port.protocol}`} className="border-t border-edge/60">
                    <td className="py-1 pr-3 text-zinc-300">
                      {port.port}/{port.protocol}
                    </td>
                    <td className="py-1 pr-3 text-zinc-400">{port.service}</td>
                    <td className="py-1 text-zinc-500">{[port.product, port.version].filter(Boolean).join(" ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </div>
    </Card>
  );
}

function Stat({ label, value, tone }: { label: string; value: number; tone?: string }) {
  return (
    <div className="rounded-md border border-edge bg-black/40 py-3">
      <div className={`font-mono text-2xl font-semibold ${tone ?? "text-neon"}`}>{value}</div>
      <div className="mt-1 text-[11px] tracking-wide text-zinc-500 uppercase">{label}</div>
    </div>
  );
}
