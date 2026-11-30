import { startJob, waitForJob } from "./jobs";
import { errorText } from "./api";

export type StepTool =
  | "subfinder"
  | "amass"
  | "naabu"
  | "httpx"
  | "gau"
  | "waybackurls"
  | "katana"
  | "secretfinder"
  | "nuclei"
  | "nmap";

export interface CatalogEntry {
  tool: StepTool;
  profile?: string;
  label: string;
  stage: string;
  implemented: boolean;
}

export const CATALOG: CatalogEntry[] = [
  { tool: "subfinder", label: "Subfinder", stage: "Subdomain enum", implemented: false },
  { tool: "amass", label: "Amass", stage: "Subdomain enum", implemented: false },
  { tool: "naabu", label: "Naabu", stage: "Port scan (fast)", implemented: false },
  { tool: "nmap", profile: "top1000", label: "Nmap top 1000", stage: "Port scan + services", implemented: true },
  { tool: "nmap", profile: "quick", label: "Nmap quick", stage: "Port scan + services", implemented: true },
  { tool: "httpx", label: "Httpx", stage: "HTTP probing", implemented: false },
  { tool: "gau", label: "Gau", stage: "URL discovery", implemented: false },
  { tool: "waybackurls", label: "Waybackurls", stage: "URL discovery", implemented: false },
  { tool: "katana", label: "Katana", stage: "Crawling", implemented: false },
  { tool: "secretfinder", label: "SecretFinder", stage: "JS analysis", implemented: false },
  { tool: "nuclei", label: "Nuclei", stage: "Vulnerability scan", implemented: false },
];

export interface PipelineStep {
  uid: string;
  tool: StepTool;
  profile?: string;
}

export interface Pipeline {
  id: string;
  name: string;
  steps: PipelineStep[];
  builtIn?: boolean;
}

export const newUid = () => Math.random().toString(36).slice(2, 10);

export function catalogFor(step: { tool: StepTool; profile?: string }): CatalogEntry | undefined {
  return CATALOG.find((c) => c.tool === step.tool && c.profile === step.profile) ?? CATALOG.find((c) => c.tool === step.tool);
}

const step = (tool: StepTool, profile?: string): PipelineStep => ({ uid: newUid(), tool, profile });

export const TEMPLATES: Pipeline[] = [
  {
    id: "subdomain-to-nuclei",
    name: "Full Subdomain-to-Nuclei",
    builtIn: true,
    steps: [step("subfinder"), step("httpx"), step("katana"), step("nuclei")],
  },
  {
    id: "port-service-sweep",
    name: "Port & Service Sweep",
    builtIn: true,
    steps: [step("nmap", "top1000")],
  },
  {
    id: "passive-js-harvest",
    name: "Passive URL & JS Harvest",
    builtIn: true,
    steps: [step("gau"), step("waybackurls"), step("secretfinder")],
  },
];

export interface Asset {
  host: string;
  port?: number;
  protocol?: string;
  service?: string;
  source: string;
}

export interface PipelineRun {
  token: string;
  operator: string;
  scope: string[];
  steps: PipelineStep[];
  seeds: string[];
  log: (line: string) => void;
  isCancelled: () => boolean;
}

/**
 * Run the implemented steps in order. Each step's live hosts become the next step's targets.
 * Steps without a working backend wrapper are skipped and reported in the log.
 */
export async function runPipeline(run: PipelineRun): Promise<Asset[]> {
  const assets: Asset[] = [];
  let targets = [...new Set(run.seeds)];

  for (const pipelineStep of run.steps) {
    if (run.isCancelled()) break;
    const entry = catalogFor(pipelineStep);
    const label = entry?.label ?? pipelineStep.tool;
    if (!entry?.implemented) {
      run.log(`• ${label}: wrapper not implemented yet, skipped`);
      continue;
    }

    const next = new Set<string>();
    for (const target of targets) {
      if (run.isCancelled()) break;
      run.log(`▶ ${label} → ${target}`);
      try {
        const job = await startJob(run.token, {
          tool: pipelineStep.tool,
          profile: pipelineStep.profile ?? "quick",
          target,
          scope: run.scope,
          authorization_confirmed: true,
          operator: run.operator,
        });
        const final = await waitForJob(run.token, job.id, run.isCancelled);
        if (!final) break;
        run.log(`✔ ${label} ${final.status} (${target})`);
        for (const host of final.summary?.hosts ?? []) {
          next.add(host.address);
          for (const port of host.ports) {
            assets.push({ host: host.address, port: port.port, protocol: port.protocol, service: port.service, source: label });
          }
        }
      } catch (error) {
        run.log(`✖ ${label} → ${target}: ${errorText(error)}`);
      }
    }

    targets = [...next];
    if (targets.length === 0) {
      run.log("No live hosts found. Stopping pipeline.");
      break;
    }
  }
  return assets;
}

export function assetsToText(assets: Asset[]): string {
  return [...new Set(assets.map((a) => (a.port ? `${a.host}:${a.port}` : a.host)))].join("\n") + "\n";
}

export function assetsToJson(assets: Asset[]): string {
  return JSON.stringify({ generated_at: new Date().toISOString(), count: assets.length, assets }, null, 2);
}
