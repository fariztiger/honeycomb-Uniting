import { api } from "./api";
import { isTerminal, type Job, type StreamEvent } from "./types";

export interface JobRequest {
  tool: string;
  profile: string;
  target: string;
  scope: string[];
  authorization_confirmed: true;
  operator: string;
  engagement_id?: string;
}

export const startJob = (token: string, body: JobRequest) => api<Job>("/jobs", { token, method: "POST", body });
export const getJob = (token: string, id: string) => api<Job>(`/jobs/${id}`, { token });
export const listJobs = (token: string) => api<Job[]>("/jobs", { token });
export const cancelJob = (token: string, id: string) => api<Job>(`/jobs/${id}/cancel`, { token, method: "POST" });

function wsBase(): string {
  if (process.env.NEXT_PUBLIC_WS_BASE) return process.env.NEXT_PUBLIC_WS_BASE;
  const scheme = window.location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${window.location.host}`;
}

/**
 * Open the live stream for a job. The server replays everything emitted so far, then follows live output.
 * The token is sent as the first message (never in the URL).
 */
export function attachStream(jobId: string, token: string, onEvent: (event: StreamEvent) => void) {
  const socket = new WebSocket(`${wsBase()}/ws/jobs/${jobId}`);
  let finish: () => void = () => {};
  const done = new Promise<void>((resolve) => (finish = resolve));

  socket.onopen = () => socket.send(JSON.stringify({ type: "auth", token }));
  socket.onmessage = (message: MessageEvent<string>) => {
    let event: StreamEvent;
    try {
      event = JSON.parse(message.data) as StreamEvent;
    } catch {
      return;
    }
    onEvent(event);
    if (event.type === "end") finish();
  };
  socket.onclose = () => finish();

  return {
    done,
    close: () => socket.close(),
    cancel: () => {
      if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: "cancel" }));
    },
  };
}

/** Poll a job until it reaches a terminal state (or the caller asks to stop). */
export async function waitForJob(
  token: string,
  id: string,
  shouldStop: () => boolean = () => false,
  intervalMs = 1500,
): Promise<Job | null> {
  for (;;) {
    if (shouldStop()) return null;
    const job = await getJob(token, id);
    if (isTerminal(job.status)) return job;
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
}
