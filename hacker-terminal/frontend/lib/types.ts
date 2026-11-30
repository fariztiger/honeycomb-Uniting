export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "timed_out" | "cancelled";

export interface ToolProfile {
  key: string;
  label: string;
  description: string;
  requires_privilege: boolean;
}

export interface ToolInfo {
  name: string;
  label: string;
  accepted_targets: string[];
  profiles: ToolProfile[];
}

export interface PortInfo {
  port: number;
  protocol: string;
  service: string;
  product: string | null;
  version: string | null;
}

export interface HostInfo {
  address: string;
  ports: PortInfo[];
}

export interface NotableFinding extends PortInfo {
  address: string;
  severity: "high" | "medium";
  reason: string;
}

export interface Summary {
  tool: string;
  hosts_up: number;
  open_ports: number;
  hosts: HostInfo[];
  notable: NotableFinding[];
  error?: string;
}

export interface Job {
  id: string;
  tool: string;
  profile: string;
  target: string;
  target_kind: string;
  status: JobStatus;
  operator: string;
  engagement_id: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  exit_code: number | null;
  reason: string | null;
  command: string[];
  summary?: Summary | null;
}

export type StreamEvent =
  | { type: "status"; status: JobStatus }
  | { type: "output"; stream: "stdout" | "stderr"; data: string }
  | { type: "notice"; level: string; message: string }
  | { type: "exit"; status: JobStatus; exit_code: number | null; reason: string | null }
  | { type: "summary"; data: Summary }
  | { type: "end" }
  | { type: "error"; message: string };

/** Shared, per-session context passed down from the app shell. */
export interface AppContext {
  token: string;
  operator: string;
  scope: string[];
  authorized: boolean;
}

export const TERMINAL_STATUSES: JobStatus[] = ["succeeded", "failed", "timed_out", "cancelled"];
export const isTerminal = (status: JobStatus) => TERMINAL_STATUSES.includes(status);
