"""
Payment Service — PostgreSQL backed, circuit breaker for Atlas IDP demo
"""
from __future__ import annotations
import os, uuid, random, time
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, String, Integer, DateTime, text
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://atlas:atlas_secret@localhost:5432/atlasshop")
FAIL_RATE    = float(os.getenv("PAYMENT_SERVICE_FAIL_RATE", "0.0"))
VERSION      = os.getenv("SERVICE_VERSION", "v1.0.0")

engine  = create_engine(DATABASE_URL, pool_pre_ping=True)
Session = sessionmaker(bind=engine)
Base    = declarative_base()

app = FastAPI(title="payment-service", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

SERVICE_NAME = "payment-service"

@app.middleware("http")
async def telemetry_middleware(request, call_next):
    import telemetry, time as _time
    start = _time.time()
    response = await call_next(request)
    if request.url.path != "/health":
        latency = (_time.time() - start) * 1000
        telemetry.metric(SERVICE_NAME, "latency_ms", round(latency, 2))
        telemetry.metric(SERVICE_NAME, "request_count", 1)
        if response.status_code < 500:
            telemetry.log(SERVICE_NAME, "info",
                f"{request.method} {request.url.path} → {response.status_code} ({round(latency)}ms)")
        else:
            telemetry.metric(SERVICE_NAME, "error_rate", 1)
            telemetry.log(SERVICE_NAME, "error",
                f"{request.method} {request.url.path} → {response.status_code} | cb_open={_cb_open} failures={_cb_failures}")
    return response

# Circuit breaker
_cb_failures = 0
_cb_open = False
_cb_open_since = 0.0
CB_THRESHOLD  = 5
CB_RESET_SECS = 30.0


class Payment(Base):
    __tablename__ = "payments"
    payment_id = Column(String, primary_key=True)
    order_id   = Column(String, nullable=False, index=True)
    user_id    = Column(String, nullable=False)
    amount     = Column(Integer, nullable=False)  # pence
    status     = Column(String, default="succeeded")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


@app.on_event("startup")
def startup():
    Base.metadata.create_all(engine)


class ChargeRequest(BaseModel):
    order_id: str
    user_id: str
    amount: int
    payment_token: str = "tok_test"

class RefundRequest(BaseModel):
    payment_id: str
    reason: str = ""


def _check_cb():
    global _cb_open, _cb_failures, _cb_open_since
    if _cb_open:
        if time.time() - _cb_open_since > CB_RESET_SECS:
            _cb_open = False
            _cb_failures = 0
        else:
            raise HTTPException(503, "circuit breaker OPEN — payment-service unavailable")

def _fail():
    global _cb_failures, _cb_open, _cb_open_since
    _cb_failures += 1
    if _cb_failures >= CB_THRESHOLD:
        _cb_open = True
        _cb_open_since = time.time()
        import telemetry
        telemetry.log(SERVICE_NAME, "error",
            f"circuit breaker OPEN after {_cb_failures} failures — payment-service unavailable",
            metadata={"circuit_breaker": "open", "failures": _cb_failures})
        telemetry.metric(SERVICE_NAME, "circuit_breaker_open", 1)

def _ok():
    global _cb_failures
    _cb_failures = max(0, _cb_failures - 1)


@app.post("/payments/charge")
def charge(req: ChargeRequest):
    _check_cb()
    if random.random() < FAIL_RATE:
        _fail()
        raise HTTPException(503, "database connection timeout — pool exhausted")
    if req.payment_token == "tok_fail":
        _fail()
        raise HTTPException(402, "card declined")

    with Session() as db:
        payment = Payment(
            payment_id=str(uuid.uuid4()),
            order_id=req.order_id,
            user_id=req.user_id,
            amount=req.amount,
            status="succeeded",
        )
        db.add(payment)
        db.commit()
        db.refresh(payment)
        _ok()
        return {
            "payment_id": payment.payment_id, "order_id": payment.order_id,
            "amount": payment.amount, "status": payment.status,
        }


@app.post("/payments/refund")
def refund(req: RefundRequest):
    with Session() as db:
        p = db.query(Payment).filter(Payment.payment_id == req.payment_id).first()
        if not p:
            raise HTTPException(404, "payment not found")
        p.status = "refunded"
        db.commit()
        return {"payment_id": p.payment_id, "status": p.status}


@app.get("/payments/{payment_id}")
def get_payment(payment_id: str):
    with Session() as db:
        p = db.query(Payment).filter(Payment.payment_id == payment_id).first()
        if not p:
            raise HTTPException(404, "payment not found")
        return {"payment_id": p.payment_id, "order_id": p.order_id, "amount": p.amount, "status": p.status}


@app.get("/health")
def health():
    with Session() as db:
        db.execute(text("SELECT 1"))
    return {
        "status": "degraded" if _cb_open else "ok",
        "service": "payment-service",
        "version": VERSION,
        "db": "postgres",
        "circuit_breaker": {"open": _cb_open, "failures": _cb_failures, "threshold": CB_THRESHOLD},
    }
