"""End-to-end tests: REST -> job runner -> WebSocket stream, using the local (no-Docker) backend."""

import time

import pytest
from conftest import TOKEN
from fastapi.testclient import TestClient

ORIGIN = {"origin": "http://localhost:3000"}


def job_body(target="10.0.0.5", profile="quick", **extra):
    body = {
        "tool": "nmap",
        "profile": profile,
        "target": target,
        "scope": ["10.0.0.0/24"],
        "authorization_confirmed": True,
        "operator": "tester",
    }
    body.update(extra)
    return body


def read_until_end(ws, limit=200):
    events = []
    for _ in range(limit):
        event = ws.receive_json()
        events.append(event)
        if event["type"] == "end":
            break
    return events


def wait_for_status(client, job_id, headers, statuses, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{job_id}", headers=headers).json()
        if job["status"] in statuses:
            return job
        time.sleep(0.05)
    raise AssertionError(f"job never reached {statuses}")


def test_health_is_public_but_tools_require_token(app_factory, auth_headers):
    with TestClient(app_factory()) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/tools").status_code == 401
        assert client.get("/api/tools", headers={"Authorization": "Bearer nope"}).status_code == 401
        tools = client.get("/api/tools", headers=auth_headers).json()
        assert tools[0]["name"] == "nmap"
        assert {p["key"] for p in tools[0]["profiles"]} == {"quick", "top1000", "aggressive_os", "udp"}


@pytest.mark.parametrize(
    "mutation",
    [
        lambda b: b.pop("authorization_confirmed"),
        lambda b: b.update(authorization_confirmed=False),
        lambda b: b.update(authorization_confirmed="yes"),
        lambda b: b.update(args=["--script=evil"]),  # raw flags are not accepted
        lambda b: b.update(target="10.0.0.5;id"),
        lambda b: b.update(target="-oX /tmp/x"),
        lambda b: b.update(profile="--privileged"),
        lambda b: b.update(tool="bash"),
    ],
)
def test_invalid_requests_are_rejected_before_anything_runs(app_factory, auth_headers, mutation):
    body = job_body()
    mutation(body)
    with TestClient(app_factory()) as client:
        response = client.post("/api/jobs", json=body, headers=auth_headers)
        assert response.status_code in (422, 400), response.text
        assert client.get("/api/jobs", headers=auth_headers).json() == []


def test_out_of_scope_is_forbidden_and_audited(app_factory, auth_headers, make_settings):
    app = app_factory()
    with TestClient(app) as client:
        response = client.post("/api/jobs", json=job_body(target="10.9.9.9"), headers=auth_headers)
        assert response.status_code == 403
    audit = app.state.ctx.settings.audit_log_path.read_text()
    assert '"event": "job_rejected"' in audit
    assert TOKEN not in audit


def test_full_run_streams_output_and_summary_over_websocket(app_factory, auth_headers):
    app = app_factory()
    with TestClient(app) as client:
        job = client.post("/api/jobs", json=job_body(), headers=auth_headers)
        assert job.status_code == 202
        job_id = job.json()["id"]

        with client.websocket_connect(f"/ws/jobs/{job_id}", headers=ORIGIN) as ws:
            ws.send_json({"type": "auth", "token": TOKEN})
            events = read_until_end(ws)

        text = "".join(e["data"] for e in events if e["type"] == "output")
        assert "Starting Nmap (fake)" in text
        assert "Nmap done" in text
        # Escape sequences from the "target" are stripped; line endings are CRLF for xterm.js.
        assert "\x1b" not in text and "\x07" not in text
        assert "\r\n" in text
        exit_event = next(e for e in events if e["type"] == "exit")
        assert exit_event["status"] == "succeeded" and exit_event["exit_code"] == 0
        summary = next(e for e in events if e["type"] == "summary")["data"]
        assert summary["open_ports"] == 2
        assert any(n["port"] == 6379 for n in summary["notable"])

        final = client.get(f"/api/jobs/{job_id}", headers=auth_headers).json()
        assert final["status"] == "succeeded"
        assert final["command"][-1] == "10.0.0.5"

    audit_text = app.state.ctx.settings.audit_log_path.read_text()
    assert '"event": "job_created"' in audit_text and '"event": "job_finished"' in audit_text
    assert TOKEN not in audit_text


def test_websocket_requires_token_as_first_message(app_factory, auth_headers):
    with TestClient(app_factory()) as client:
        job_id = client.post("/api/jobs", json=job_body(), headers=auth_headers).json()["id"]
        with client.websocket_connect(f"/ws/jobs/{job_id}", headers=ORIGIN) as ws:
            ws.send_json({"type": "auth", "token": "wrong"})
            assert ws.receive_json()["type"] == "error"


def test_websocket_rejects_foreign_origin(app_factory, auth_headers):
    with TestClient(app_factory()) as client:
        job_id = client.post("/api/jobs", json=job_body(), headers=auth_headers).json()["id"]
        with pytest.raises(Exception):
            with client.websocket_connect(f"/ws/jobs/{job_id}", headers={"origin": "https://evil.example"}) as ws:
                ws.send_json({"type": "auth", "token": TOKEN})
                ws.receive_json()


def test_failed_tool_reports_failed_status(app_factory, auth_headers):
    with TestClient(app_factory()) as client:
        job_id = client.post("/api/jobs", json=job_body(target="10.0.0.97"), headers=auth_headers).json()["id"]
        final = wait_for_status(client, job_id, auth_headers, {"failed", "succeeded"})
        assert final["status"] == "failed" and final["exit_code"] == 1


def test_cancel_stops_a_running_job_and_closes_the_stream(app_factory, auth_headers):
    with TestClient(app_factory()) as client:
        job_id = client.post("/api/jobs", json=job_body(target="10.0.0.99"), headers=auth_headers).json()["id"]
        wait_for_status(client, job_id, auth_headers, {"running"})
        assert client.post(f"/api/jobs/{job_id}/cancel", headers=auth_headers).status_code == 200
        final = wait_for_status(client, job_id, auth_headers, {"cancelled"})
        assert final["reason"] == "cancelled"


def test_output_limit_kills_flooding_tool(make_settings, fake_nmap, local_backend, auth_headers):
    from app.main import create_app

    app = create_app(make_settings(max_output_bytes=4096), backend=local_backend, nmap_binary=fake_nmap)
    with TestClient(app) as client:
        job_id = client.post("/api/jobs", json=job_body(target="10.0.0.98"), headers=auth_headers).json()["id"]
        final = wait_for_status(client, job_id, auth_headers, {"failed", "succeeded"})
        assert final["status"] == "failed"
        assert final["reason"] == "output_limit_exceeded"


def test_missing_binary_fails_cleanly(make_settings, local_backend, auth_headers, tmp_path):
    from app.main import create_app

    app = create_app(make_settings(), backend=local_backend, nmap_binary=str(tmp_path / "no-such-nmap"))
    with TestClient(app) as client:
        job_id = client.post("/api/jobs", json=job_body(), headers=auth_headers).json()["id"]
        final = wait_for_status(client, job_id, auth_headers, {"failed"})
        assert final["reason"] == "tool_unavailable"
