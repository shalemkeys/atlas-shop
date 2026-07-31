"""
Atlas IDP Telemetry Client

Emits structured logs and metrics from Atlas Shop services to Atlas IDP.
Fire-and-forget — never blocks the main request path.
"""
from __future__ import annotations
import os, time, threading
import httpx

ATLAS_IDP_URL   = os.getenv("ATLAS_IDP_URL", "http://localhost:9001")
ATLAS_IDP_TOKEN = os.getenv("ATLAS_IDP_TOKEN", "")
ENABLED         = os.getenv("ATLAS_IDP_TELEMETRY", "true").lower() == "true"


def _fire(method: str, path: str, body: dict) -> None:
    """Send to Atlas IDP in a background thread — never blocks."""
    if not ENABLED:
        return
    def _send():
        try:
            headers = {"Content-Type": "application/json"}
            if ATLAS_IDP_TOKEN:
                headers["Authorization"] = f"Bearer {ATLAS_IDP_TOKEN}"
            httpx.request(method, f"{ATLAS_IDP_URL}{path}",
                          json=body, headers=headers,
                          timeout=2.0, verify=False)
        except Exception as e:
            pass  # never let telemetry break the service
    threading.Thread(target=_send, daemon=True).start()


def log(service: str, level: str, message: str,
        deployment_id: str = "", commit_sha: str = "", metadata: dict = None) -> None:
    _fire("POST", "/observability/logs", {
        "service": service,
        "level": level,
        "message": message,
        "deployment_id": deployment_id,
        "commit_sha": commit_sha,
        "metadata": metadata or {},
    })


def metric(service: str, name: str, value: float, labels: dict = None) -> None:
    _fire("POST", "/observability/metrics", {
        "service": service,
        "name": name,
        "value": value,
        "labels": labels or {},
    })


def record_deployment(service: str, version: str, commit_sha: str = "",
                      token: str = "") -> str:
    """Register a deployment in Atlas IDP. Returns deployment_id."""
    try:
        headers = {"Content-Type": "application/json",
                   "Authorization": f"Bearer {token or ATLAS_IDP_TOKEN}"}
        r = httpx.post(f"{ATLAS_IDP_URL}/deployments",
                       json={"service_name": service, "version": version, "commit_sha": commit_sha},
                       headers=headers, timeout=5.0, verify=False)
        if r.status_code in (200, 201, 202):
            return r.json().get("deployment_id", "")
    except Exception:
        pass
    return ""
