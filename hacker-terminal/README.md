<p align="center">
  <img src="design/app-icon.png" width="128" alt="Hacker Terminal icon" />
</p>

<h1 align="center">Hacker Terminal &amp; Security Dashboard</h1>

<p align="center">
  A self-hosted, scope-enforcing web console for running security tools with live terminal output.<br/>
  <strong>For authorised testing only.</strong>
</p>

---

## What it does

| Area | Status |
|---|---|
| Dark, terminal-style dashboard (Next.js + Tailwind CSS 4) | ✅ |
| Global **Target / Scope** field and **Authorization Confirmed** gate | ✅ enforced by the API, not just the UI |
| Quick-action presets (Full Port Scan) | ✅ Nmap top 1000 |
| Quick Recon, Nuclei Default, Wayback Harvest presets | 🕒 shown, wrappers not built yet |
| Vulnerability tab: Nmap profiles (Quick, Top 1000, Aggressive OS, UDP) | ✅ |
| Live output in xterm.js over WebSocket, replayed on reconnect | ✅ |
| Parsed **Summary** panel with notable exposures (Docker API, Redis, RDP…) | ✅ |
| Nikto, Nuclei, SQLMap wrappers | 🕒 planned |
| Recon pipeline builder (save/load templates, run chain, export assets) | ✅ runs implemented steps, skips the rest with a log line |
| Subfinder, Amass, Naabu, Httpx, Gau, Waybackurls, Katana, SecretFinder wrappers | 🕒 planned (UI and pipeline already reserve them) |
| Notes scratchpad (Markdown, no raw HTML) | ✅ |
| Report generator (Markdown + standalone HTML, redacts JWTs/cookies/bearer tokens) | ✅ |

## Architecture

```
Browser ──► Reverse proxy (deploy/Caddyfile.example)
              ├─ /           ─► Next.js UI          (frontend/)
              ├─ /api/*      ─► FastAPI REST         (backend/app/api/routes.py)
              └─ /ws/jobs/…  ─► FastAPI WebSocket    (backend/app/api/ws.py)
                                   │
                                   ▼
                     Target validation ─► Scope & denylist policy ─► Tool profile (fixed argv)
                                                                          │
                                  ┌───────────────────────────────────────┴──────────────┐
                                  ▼                                                      ▼
                  DockerBackend: one throwaway container per job           LocalBackend (no Docker): host binary,
                  cap-drop ALL + NET_RAW, read-only FS, limits             scrubbed env, rlimits, dev/VM only
```

## Quick start

### Prerequisites
- Python 3.11+ and Node.js 20.9+
- **Either** Docker (recommended) **or** Nmap on the host (no-Docker mode, see below)
- No accounts or third-party services are needed.

### 1. Backend

```bash
cd backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt        # runtime + test tooling

cp .env.example .env
# Set a real token (required, the API refuses to start without one):
sed -i "s/^HT_API_TOKEN=.*/HT_API_TOKEN=$(openssl rand -hex 32)/" .env

pytest                                      # run the test suite
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

### 2. Tool execution: pick one

**Option A: Docker (recommended).** Build the sandboxed Nmap image once:

```bash
docker build -f docker/nmap.Dockerfile -t ht-nmap:latest docker/
```

Keep `HT_EXECUTION_BACKEND=docker` in `backend/.env`. Each scan runs in a container with dropped capabilities (only `NET_RAW`), a read-only root filesystem, `no-new-privileges`, and memory, CPU, and PID limits.

**Option B: No Docker.** Install Nmap on the host and set `HT_EXECUTION_BACKEND=local`. Tools then run directly on the host with a scrubbed environment and POSIX resource limits. **This is not a sandbox.** Use it only on a disposable VM, and run the API as an unprivileged user.

Raw-socket scans (SYN, `-A` OS detection, UDP) need root or `CAP_NET_RAW`. Without it, Nmap falls back to connect scans or reports an error.

### 3. Frontend

```bash
cd frontend
npm install
cp .env.example .env.local     # HT_BACKEND_URL points at the API
npm run dev                     # or: npm run build && npm start
```

Open http://localhost:3000, paste the API token into **API**, enter a scope (for example `10.0.0.0/24`), tick **Authorization confirmed**, and start scanning.

### 4. One origin in front of both (needed for live output)

Next.js proxies `/api` but **cannot proxy WebSockets**. For live terminal output, put a reverse proxy in front, such as the included Caddy example:

```bash
caddy run --config deploy/Caddyfile.example   # UI and API on http://localhost:8080
```

Alternatively, set `NEXT_PUBLIC_WS_BASE=ws://localhost:8000` in `frontend/.env.local` for local development.

## Configuration

All settings are `HT_*` environment variables (see `backend/.env.example`).

| Variable | Default | Purpose |
|---|---|---|
| `HT_API_TOKEN` | *(required, ≥32 chars)* | Bearer token for the API and WebSocket |
| `HT_ALLOWED_ORIGINS` | `["http://localhost:3000"]` | CORS and WebSocket origin allowlist (no `*`) |
| `HT_EXECUTION_BACKEND` | `docker` | `docker` or `local` |
| `HT_MAX_CONCURRENT_JOBS` | `2` | Tools running at once |
| `HT_JOB_TIMEOUT_SECONDS` | `1800` | Hard wall-clock limit per job |
| `HT_MAX_OUTPUT_BYTES` | `10000000` | Output cap per job (the tool is stopped beyond it) |
| `HT_MAX_CIDR_HOSTS` | `256` | Largest CIDR accepted as a target |
| `HT_DENIED_NETWORKS` | link-local and IMDS ranges | Extra networks that can never be targeted |
| `HT_AUDIT_LOG_PATH` | `./data/audit.jsonl` | Append-only JSON-lines audit trail (mode 0600) |

## Security model

- **Authorisation first.** The API rejects any job without `authorization_confirmed: true`. The request schema has `extra="forbid"`, so clients cannot smuggle in raw flags.
- **Scope enforcement.** A target must fall inside a declared scope entry: an IP or CIDR, an exact host, or `*.domain` for subdomains. A DNS name never authorises an IP. Out-of-scope requests return 403 and are audited.
- **Strict target parsing.** Only IP, CIDR, DNS name, and http(s) URL shapes are accepted. Leading `-`, shell metacharacters, credentials in URLs, and unusual schemes are rejected. Tools never receive raw user strings.
- **No shell, ever.** Commands are argv lists built from named profiles, and the target is always the last argument. Profile keys are allowlisted.
- **Denylists.** Link-local and cloud metadata ranges (169.254.0.0/16, `fd00:ec2::254`), multicast, and reserved ranges are always blocked. Domain targets are resolved and their answers checked.
- **Hostile output.** Tool output comes partly from the scanned target. ESC and other control characters are stripped before it reaches the terminal, which blocks terminal-escape and title-injection tricks.
- **Resource limits.** Concurrency cap, queue cap, wall-clock timeout, output byte cap, and kill of the whole process group on cancel.
- **Auth details.** The token is compared in constant time. The WebSocket takes it as its first message, not in the URL, so it stays out of logs. The WebSocket also checks the `Origin` header against the allowlist.
- **Audit trail.** Every job creation, rejection, and completion is logged with the claimed operator label, scope, target, and argv. The token is never logged.
- **Browser hardening.** CSP, `X-Frame-Options: DENY`, `no-referrer`, and `no-store` on API responses. Notes are rendered as Markdown without raw HTML.

**Known limitations (read before deploying):**
- Scope matching is by name for domains. DNS can change after the check. A domain in scope may resolve to an address you did not intend to scan.
- `HT_EXECUTION_BACKEND=local` provides no isolation beyond rlimits. Use a disposable VM.
- The Docker backend needs access to the Docker daemon, and that is effectively root on the host. Run the API on a dedicated host, or front the daemon with a restricted socket proxy.
- The operator label is self-declared. Add real authentication (SSO or a reverse proxy with client certificates) before sharing the instance.
- Keep the authorisation documentation for every engagement, and only test systems you own or are explicitly authorised to assess.

## API summary

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/api/health` | none | Liveness |
| GET | `/api/tools` | token | Tools, profiles, accepted target types |
| POST | `/api/jobs` | token | Start a job (202). Body: `tool`, `profile`, `target`, `scope[]`, `authorization_confirmed`, `operator`, optional `engagement_id` |
| GET | `/api/jobs` | token | Recent jobs |
| GET | `/api/jobs/{id}` | token | Job details and summary |
| POST | `/api/jobs/{id}/cancel` | token | Stop a job |
| WS | `/ws/jobs/{id}` | first message `{"type":"auth","token":…}` | Replay plus live events: `status`, `output`, `notice`, `exit`, `summary`, `end` |

## Running the checks

```bash
cd backend && .venv/bin/ruff check . && .venv/bin/pytest
cd frontend && npm run typecheck && npm run build
```

The backend tests run real subprocesses against a fake Nmap, so streaming, cancel, timeout, and output-cap behaviour is exercised without any scanning tool installed.

## Layout

```
hacker-terminal/
├── design/                 app icon (master PNG)
├── backend/                FastAPI service
│   ├── app/
│   │   ├── api/            REST routes, WebSocket endpoint, auth dependency
│   │   ├── security/       target parsing, scope policy, sanitising, audit log
│   │   ├── jobs/           job model, output history, subscribers, registry
│   │   ├── runner/         Docker and local backends, process executor
│   │   └── tools/          tool wrappers (Nmap); add new ones here
│   └── tests/
├── frontend/               Next.js + Tailwind + xterm.js
│   ├── app/                layout, icons, global styles
│   ├── components/         shell, header, sidebar, terminal, tabs
│   └── lib/                API and stream clients, pipelines, report builder
├── docker/nmap.Dockerfile  sandboxed Nmap image
└── deploy/Caddyfile.example
```

## Adding a tool

1. Create `backend/app/tools/<name>.py` with a `ToolSpec` subclass. Define named `ProfileSpec` entries with fixed args, a `plan()` method that places the validated target last, and a `summarize()` method that tolerates bad input.
2. Register it in `backend/app/tools/__init__.py` and add a container image for it in `build_registry`/`_build_backend`.
3. Flip the matching entry in `frontend/lib/presets.ts` or `frontend/lib/pipelines.ts` to `implemented: true`.
4. Add tests under `backend/tests/`, including the parser against sample output.
