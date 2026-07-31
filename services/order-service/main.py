"""
Order Service — PostgreSQL, Redis cart, Saga pattern, order status tracking
"""
from __future__ import annotations
import json, os, uuid
from datetime import datetime, timezone
from typing import Optional

import httpx, redis
from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, String, Float, DateTime, JSON, text
from sqlalchemy.orm import declarative_base, sessionmaker
from jose import jwt, JWTError

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://atlas:atlas_secret@localhost:5432/atlasshop")
REDIS_URL    = os.getenv("REDIS_URL", "redis://localhost:6379")
PRODUCT_SVC  = os.getenv("PRODUCT_SERVICE_URL", "http://product-service:8002")
PAYMENT_SVC  = os.getenv("PAYMENT_SERVICE_URL", "http://payment-service:8004")
NOTIF_SVC    = os.getenv("NOTIFICATION_SERVICE_URL", "http://notification-service:8005")
JWT_SECRET   = os.getenv("JWT_SECRET", "atlas-shop-secret")

engine  = create_engine(DATABASE_URL, pool_pre_ping=True)
Session = sessionmaker(bind=engine)
Base    = declarative_base()
rdb     = redis.from_url(REDIS_URL, decode_responses=True)

app = FastAPI(title="order-service", version="3.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

SERVICE_NAME = "order-service"

@app.middleware("http")
async def telemetry_middleware(request, call_next):
    import telemetry, time as _time
    start = _time.time()
    response = await call_next(request)
    if request.url.path != "/health":
        latency = (_time.time() - start) * 1000
        telemetry.metric(SERVICE_NAME, "latency_ms", round(latency, 2))
        telemetry.metric(SERVICE_NAME, "request_count", 1)
        # Log key business events
        if response.status_code < 500:
            telemetry.log(SERVICE_NAME, "info",
                f"{request.method} {request.url.path} → {response.status_code} ({round(latency)}ms)")
        else:
            telemetry.metric(SERVICE_NAME, "error_rate", 1)
            telemetry.log(SERVICE_NAME, "error", f"{request.method} {request.url.path} → {response.status_code}")
    return response

ORDER_STATUSES = ["confirmed", "processing", "shipped", "delivered", "cancelled", "refunded"]


class Order(Base):
    __tablename__ = "orders"
    order_id         = Column(String, primary_key=True)
    user_id          = Column(String, nullable=False, index=True)
    items            = Column(JSON, nullable=False)
    total            = Column(Float, nullable=False)
    status           = Column(String, default="confirmed")
    payment_id       = Column(String)
    address_snapshot = Column(JSON)
    tracking_number  = Column(String, default="")
    notes            = Column(String, default="")
    created_at       = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at       = Column(DateTime, default=lambda: datetime.now(timezone.utc))


@app.on_event("startup")
def startup():
    Base.metadata.create_all(engine)


class AddToCartRequest(BaseModel):
    product_id: str
    quantity: int = 1

class CheckoutRequest(BaseModel):
    user_id: str
    payment_token: str = "tok_test"
    email: str = ""
    address_snapshot: dict = {}

class UpdateStatusRequest(BaseModel):
    status: str
    tracking_number: str = ""
    notes: str = ""


def _cart_key(user_id: str) -> str:
    return f"cart:{user_id}"

def _order_dict(o: Order) -> dict:
    return {
        "order_id": o.order_id, "user_id": o.user_id, "items": o.items,
        "total": o.total, "status": o.status, "payment_id": o.payment_id,
        "address_snapshot": o.address_snapshot or {},
        "tracking_number": o.tracking_number or "",
        "notes": o.notes or "",
        "created_at": o.created_at.timestamp() if o.created_at else None,
        "updated_at": o.updated_at.timestamp() if o.updated_at else None,
    }

def _require_admin(authorization: str):
    token = authorization.replace("Bearer ", "")
    try:
        claims = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        if not claims.get("is_admin"):
            raise HTTPException(403, "admin only")
        return claims
    except JWTError:
        raise HTTPException(401, "invalid token")


# ── Cart ─────────────────────────────────────────────────────────

@app.post("/cart/{user_id}/items", status_code=201)
def add_to_cart(user_id: str, req: AddToCartRequest):
    key = _cart_key(user_id)
    cart = json.loads(rdb.get(key) or "[]")
    for item in cart:
        if item["product_id"] == req.product_id:
            item["quantity"] += req.quantity
            rdb.setex(key, 86400, json.dumps(cart))
            return {"cart": cart}
    cart.append({"product_id": req.product_id, "quantity": req.quantity})
    rdb.setex(key, 86400, json.dumps(cart))
    return {"cart": cart}


@app.delete("/cart/{user_id}/items/{product_id}")
def remove_from_cart(user_id: str, product_id: str):
    key = _cart_key(user_id)
    cart = json.loads(rdb.get(key) or "[]")
    cart = [i for i in cart if i["product_id"] != product_id]
    rdb.setex(key, 86400, json.dumps(cart))
    return {"cart": cart}


@app.get("/cart/{user_id}")
def get_cart(user_id: str):
    return {"user_id": user_id, "items": json.loads(rdb.get(_cart_key(user_id)) or "[]")}


@app.delete("/cart/{user_id}")
def clear_cart(user_id: str):
    rdb.delete(_cart_key(user_id))
    return {"cleared": True}


# ── Checkout (Saga) ───────────────────────────────────────────────

@app.post("/orders/checkout", status_code=201)
def checkout(req: CheckoutRequest):
    cart = json.loads(rdb.get(_cart_key(req.user_id)) or "[]")
    if not cart:
        raise HTTPException(400, "cart is empty")

    order_id = str(uuid.uuid4())
    reserved: list[dict] = []
    total = 0.0

    # Step 1: fetch products and reserve stock
    try:
        with httpx.Client(timeout=5.0) as client:
            items_detail = []
            for item in cart:
                r = client.get(f"{PRODUCT_SVC}/products/{item['product_id']}")
                if r.status_code != 200:
                    raise HTTPException(400, f"product {item['product_id']} not found")
                product = r.json()
                total += product["price"] * item["quantity"]
                items_detail.append({**item, "price": product["price"], "name": product["name"], "version": product["version"], "image_url": product.get("image_url", "")})

            for item in items_detail:
                r = client.post(f"{PRODUCT_SVC}/products/{item['product_id']}/reserve", json={
                    "delta": -item["quantity"], "version": item["version"],
                })
                if r.status_code != 200:
                    for done in reserved:
                        client.post(f"{PRODUCT_SVC}/products/{done['product_id']}/reserve", json={
                            "delta": done["quantity"], "version": done["version"] + 1,
                        })
                    raise HTTPException(409, f"stock reservation failed: {r.json()}")
                reserved.append(item)
    except httpx.RequestError as e:
        raise HTTPException(503, f"product-service unavailable: {e}")

    # Step 2: charge payment
    try:
        with httpx.Client(timeout=10.0) as client:
            r = client.post(f"{PAYMENT_SVC}/payments/charge", json={
                "order_id": order_id, "user_id": req.user_id,
                "amount": int(total), "payment_token": req.payment_token,
            })
            if r.status_code != 200:
                with httpx.Client(timeout=5.0) as c2:
                    for item in reserved:
                        c2.post(f"{PRODUCT_SVC}/products/{item['product_id']}/reserve", json={
                            "delta": item["quantity"], "version": item["version"] + 1,
                        })
                raise HTTPException(402, f"payment failed: {r.json()}")
            payment = r.json()
    except httpx.RequestError as e:
        with httpx.Client(timeout=5.0) as c2:
            for item in reserved:
                c2.post(f"{PRODUCT_SVC}/products/{item['product_id']}/reserve", json={
                    "delta": item["quantity"], "version": item["version"] + 1,
                })
        raise HTTPException(503, f"payment-service unavailable: {e}")

    # Step 3: persist order
    with Session() as db:
        order = Order(
            order_id=order_id, user_id=req.user_id, items=reserved,
            total=total, status="confirmed", payment_id=payment.get("payment_id"),
            address_snapshot=req.address_snapshot,
        )
        db.add(order)
        db.commit()
        db.refresh(order)
        result = _order_dict(order)

    rdb.delete(_cart_key(req.user_id))

    # Step 4: send confirmation email
    if req.email:
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.post(f"{NOTIF_SVC}/notify/order-confirmation", json={
                    "user_id": req.user_id, "to": req.email, "username": req.email.split('@')[0] if req.email else req.user_id,
                    "order_id": order_id,
                    "items": [{"name": i["name"], "quantity": i["quantity"], "price": i["price"]} for i in reserved],
                    "total": total,
                })
                print(f"Email sent to {req.email}: {resp.status_code}")
        except Exception as e:
            print(f"Email failed: {e}")
    else:
        print(f"No email provided for order {order_id}")

    return result


# ── Order queries ─────────────────────────────────────────────────

@app.get("/orders/user/{user_id}")
def get_user_orders(user_id: str):
    with Session() as db:
        orders = db.query(Order).filter(Order.user_id == user_id).order_by(Order.created_at.desc()).all()
        return [_order_dict(o) for o in orders]


@app.get("/orders/{order_id}")
def get_order(order_id: str):
    with Session() as db:
        o = db.query(Order).filter(Order.order_id == order_id).first()
        if not o:
            raise HTTPException(404, "order not found")
        return _order_dict(o)


# ── Admin ─────────────────────────────────────────────────────────

@app.get("/admin/orders")
def admin_list_orders(authorization: str = Header(default="")):
    _require_admin(authorization)
    with Session() as db:
        orders = db.query(Order).order_by(Order.created_at.desc()).all()
        return [_order_dict(o) for o in orders]


@app.patch("/admin/orders/{order_id}/status")
def update_order_status(order_id: str, req: UpdateStatusRequest, authorization: str = Header(default="")):
    _require_admin(authorization)
    if req.status not in ORDER_STATUSES:
        raise HTTPException(400, f"invalid status. must be one of: {ORDER_STATUSES}")
    with Session() as db:
        o = db.query(Order).filter(Order.order_id == order_id).first()
        if not o:
            raise HTTPException(404, "order not found")
        o.status = req.status
        o.updated_at = datetime.now(timezone.utc)
        if req.tracking_number:
            o.tracking_number = req.tracking_number
        if req.notes:
            o.notes = req.notes
        db.commit()
        db.refresh(o)
        return _order_dict(o)


@app.get("/health")
def health():
    with Session() as db:
        db.execute(text("SELECT 1"))
    rdb.ping()
    return {"status": "ok", "service": "order-service", "db": "postgres", "cache": "redis"}
