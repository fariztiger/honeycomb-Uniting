/** Thin REST client. Requests go to same-origin `/api`, which Next.js rewrites to the backend. */

export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

interface RequestOptions {
  token: string;
  method?: "GET" | "POST";
  body?: unknown;
}

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

export async function api<T>(path: string, { token, method = "GET", body }: RequestOptions): Promise<T> {
  const response = await fetch(`${API_BASE}/api${path}`, {
    method,
    cache: "no-store",
    headers: {
      Authorization: `Bearer ${token}`,
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    let detail = response.statusText || `HTTP ${response.status}`;
    try {
      const payload = (await response.json()) as { detail?: unknown };
      if (typeof payload.detail === "string") detail = payload.detail;
      else if (payload.detail) detail = JSON.stringify(payload.detail);
    } catch {
      /* keep the status text */
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

export function errorText(error: unknown): string {
  return error instanceof Error ? error.message : "Unexpected error";
}
