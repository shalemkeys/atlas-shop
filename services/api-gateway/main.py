"""
API Gateway — single entry point for Atlas Shop
"""
from __future__ import annotations
import os, time, json, base64, hmac, hashlib
from collections import defaultdict, deque
import httpx
from fastapi import FastAPI, HTTPException, Request, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

app = FastAPI(title="api-gateway", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

USER_SVC      = os.getenv("USER_SERVICE_URL",           "http://user-service:8001")
PRODUCT_SVC   = os.getenv("PRODUCT_SERVICE_URL",        "http://product-service:8002")
ORDER_SVC     = os.getenv("ORDER_SERVICE_URL",          "http://order-service:8003")
PAYMENT_SVC   = os.getenv("PAYMENT_SERVICE_URL",        "http://payment-service:8004")
NOTIF_SVC     = os.getenv("NOTIFICATION_SERVICE_URL",   "http://notification-service:8005")
RECO_SVC      = os.getenv("RECOMMENDATION_SERVICE_URL", "http://recommendation-service:8006")
JWT_SECRET    = os.getenv("JWT_SECRET", "atlas-shop-secret").encode()

RATE_LIMIT    = int(os.getenv("RATE_LIMIT_PER_MINUTE", "120"))
CB_THRESHOLD  = int(os.getenv("CB_THRESHOLD", "5"))
CB_RESET_SECS = float(os.getenv("CB_RESET_SECS", "30"))


# ── JWT validation (local — no HTTP call) ─────────────────────────
def _decode_jwt(token: str) -> dict | None:
    """Validate HS256 JWT locally. Returns payload or None."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode()
        expected = hmac.new(JWT_SECRET, signing_input, hashlib.sha256).digest()
        actual = base64.urlsafe_b64decode(sig_b64 + "==")
        if not hmac.compare_digest(expected, actual):
            return None
        payload = json.loads(base64.urlsafe_b64decode(payload_b64 + "=="))
        if time.time() > payload.get("exp", 0):
            return None
        return payload
    except Exception:
        return None


def _get_client_id(authorization: str) -> str:
    """Extract user_id from token for rate limiting. No HTTP call."""
    if not authorization:
        return "anonymous"
    token = authorization.replace("Bearer ", "")
    payload = _decode_jwt(token)
    return payload.get("sub", "anonymous") if payload else "anonymous"


# ── Rate limiter ──────────────────────────────────────────────────
_rate_windows: dict[str, deque] = defaultdict(deque)

def _check_rate_limit(client_id: str):
    now = time.time()
    window = _rate_windows[client_id]
    while window and window[0] < now - 60:
        window.popleft()
    if len(window) >= RATE_LIMIT:
        raise HTTPException(429, f"rate limit exceeded: {RATE_LIMIT} req/min")
    window.append(now)


# ── Circuit breakers ──────────────────────────────────────────────
class CircuitBreaker:
    def __init__(self, name: str):
        self.name = name
        self.failures = 0
        self.open = False
        self.open_since = 0.0

    def check(self):
        if self.open:
            if time.time() - self.open_since > CB_RESET_SECS:
                self.open = False
                self.failures = 0
            else:
                raise HTTPException(503, f"circuit breaker OPEN for {self.name}")

    def record_failure(self):
        self.failures += 1
        if self.failures >= CB_THRESHOLD:
            self.open = True
            self.open_since = time.time()

    def record_success(self):
        self.failures = max(0, self.failures - 1)


_breakers: dict[str, CircuitBreaker] = {
    "user":           CircuitBreaker("user-service"),
    "product":        CircuitBreaker("product-service"),
    "order":          CircuitBreaker("order-service"),
    "payment":        CircuitBreaker("payment-service"),
    "notification":   CircuitBreaker("notification-service"),
    "recommendation": CircuitBreaker("recommendation-service"),
}


# ── Core proxy ────────────────────────────────────────────────────
async def _proxy(request: Request, upstream: str, breaker_key: str, strip_prefix: str = ""):
    cb = _breakers[breaker_key]
    cb.check()

    path = request.url.path
    if strip_prefix:
        path = path[len(strip_prefix):]
    if not path:
        path = "/"
    if request.url.query:
        path = f"{path}?{request.url.query}"

    body = await request.body()
    headers = {k: v for k, v in request.headers.items() if k.lower() != "host"}

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.request(
                method=request.method,
                url=f"{upstream}{path}",
                headers=headers,
                content=body,
            )
        if r.status_code >= 500:
            cb.record_failure()
        else:
            cb.record_success()

        if not r.content:
            return Response(status_code=r.status_code)

        content_type = r.headers.get("content-type", "")
        if "application/json" in content_type:
            return JSONResponse(status_code=r.status_code, content=r.json())
        return Response(content=r.content, status_code=r.status_code, media_type=content_type)

    except httpx.RequestError as e:
        cb.record_failure()
        raise HTTPException(503, f"{breaker_key} unavailable: {e}")


# ── Routes ────────────────────────────────────────────────────────

@app.api_route("/api/users/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def users(request: Request, path: str, authorization: str = Header(default="")):
    _check_rate_limit(_get_client_id(authorization))
    return await _proxy(request, USER_SVC, "user", strip_prefix="/api")

@app.api_route("/api/auth/{path:path}", methods=["GET", "POST"])
async def auth(request: Request, path: str):
    return await _proxy(request, USER_SVC, "user", strip_prefix="/api")

@app.api_route("/api/products", methods=["GET"])
async def products_list(request: Request, authorization: str = Header(default="")):
    _check_rate_limit(_get_client_id(authorization))
    return await _proxy(request, PRODUCT_SVC, "product", strip_prefix="/api")

@app.api_route("/api/products/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def products(request: Request, path: str, authorization: str = Header(default="")):
    _check_rate_limit(_get_client_id(authorization))
    return await _proxy(request, PRODUCT_SVC, "product", strip_prefix="/api")

@app.api_route("/api/admin/products", methods=["GET", "POST"])
async def admin_products(request: Request, authorization: str = Header(default="")):
    _check_rate_limit(_get_client_id(authorization))
    return await _proxy(request, PRODUCT_SVC, "product", strip_prefix="/api")

@app.api_route("/api/admin/products/{path:path}", methods=["GET", "PUT", "DELETE"])
async def admin_products_detail(request: Request, path: str, authorization: str = Header(default="")):
    _check_rate_limit(_get_client_id(authorization))
    return await _proxy(request, PRODUCT_SVC, "product", strip_prefix="/api")

@app.api_route("/api/cart/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def cart(request: Request, path: str, authorization: str = Header(default="")):
    _check_rate_limit(_get_client_id(authorization))
    return await _proxy(request, ORDER_SVC, "order", strip_prefix="/api")

@app.api_route("/api/orders", methods=["GET", "POST"])
async def orders_root(request: Request, authorization: str = Header(default="")):
    _check_rate_limit(_get_client_id(authorization))
    return await _proxy(request, ORDER_SVC, "order", strip_prefix="/api")

@app.api_route("/api/orders/{path:path}", methods=["GET", "POST", "PATCH"])
async def orders(request: Request, path: str, authorization: str = Header(default="")):
    _check_rate_limit(_get_client_id(authorization))
    return await _proxy(request, ORDER_SVC, "order", strip_prefix="/api")

@app.api_route("/api/admin/orders", methods=["GET"])
async def admin_orders(request: Request, authorization: str = Header(default="")):
    _check_rate_limit(_get_client_id(authorization))
    return await _proxy(request, ORDER_SVC, "order", strip_prefix="/api")

@app.api_route("/api/admin/orders/{path:path}", methods=["GET", "PATCH"])
async def admin_orders_detail(request: Request, path: str, authorization: str = Header(default="")):
    _check_rate_limit(_get_client_id(authorization))
    return await _proxy(request, ORDER_SVC, "order", strip_prefix="/api")

@app.api_route("/api/recommendations/{path:path}", methods=["GET", "POST"])
async def recommendations(request: Request, path: str, authorization: str = Header(default="")):
    _check_rate_limit(_get_client_id(authorization))
    return await _proxy(request, RECO_SVC, "recommendation", strip_prefix="/api")

@app.api_route("/api/notify/{path:path}", methods=["GET", "POST"])
async def notify(request: Request, path: str, authorization: str = Header(default="")):
    _check_rate_limit(_get_client_id(authorization))
    return await _proxy(request, NOTIF_SVC, "notification", strip_prefix="/api")

@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "api-gateway",
        "circuit_breakers": {
            k: {"open": cb.open, "failures": cb.failures}
            for k, cb in _breakers.items()
        },
    }
