"""
Product Service — PostgreSQL, optimistic locking, reviews, ratings, admin CRUD
"""
from __future__ import annotations
import os, uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, String, Integer, Float, DateTime, Boolean, text, or_
from sqlalchemy.orm import declarative_base, sessionmaker
from jose import jwt, JWTError

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://atlas:atlas_secret@localhost:5432/atlasshop")
JWT_SECRET   = os.getenv("JWT_SECRET", "atlas-shop-secret")

engine  = create_engine(DATABASE_URL, pool_pre_ping=True)
Session = sessionmaker(bind=engine)
Base    = declarative_base()

app = FastAPI(title="product-service", version="3.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

SERVICE_NAME = "product-service"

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
            telemetry.log(SERVICE_NAME, "error", f"{request.method} {request.url.path} → {response.status_code}")
    return response


class Product(Base):
    __tablename__ = "products"
    product_id   = Column(String, primary_key=True)
    name         = Column(String, nullable=False)
    description  = Column(String, default="")
    price        = Column(Float, nullable=False)
    category     = Column(String, default="")
    stock        = Column(Integer, default=0)
    image_url    = Column(String, default="")
    images       = Column(String, default="")   # comma-separated extra images
    brand        = Column(String, default="")
    sku          = Column(String, default="")
    is_featured  = Column(Boolean, default=False)
    is_active    = Column(Boolean, default=True)
    version      = Column(Integer, default=1)
    avg_rating   = Column(Float, default=0.0)
    review_count = Column(Integer, default=0)
    created_at   = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class Review(Base):
    __tablename__ = "reviews"
    review_id  = Column(String, primary_key=True)
    product_id = Column(String, nullable=False, index=True)
    user_id    = Column(String, nullable=False)
    username   = Column(String, nullable=False)
    rating     = Column(Integer, nullable=False)   # 1-5
    title      = Column(String, default="")
    body       = Column(String, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


@app.on_event("startup")
def startup():
    Base.metadata.create_all(engine)


def _auth(authorization: str) -> dict:
    token = authorization.replace("Bearer ", "")
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except JWTError:
        raise HTTPException(401, "invalid token")

def _require_admin(authorization: str):
    claims = _auth(authorization)
    if not claims.get("is_admin"):
        raise HTTPException(403, "admin only")
    return claims

def _row(p: Product) -> dict:
    return {
        "product_id": p.product_id, "name": p.name, "description": p.description,
        "price": p.price, "category": p.category, "stock": p.stock,
        "image_url": p.image_url, "images": [i for i in (p.images or "").split(",") if i],
        "brand": p.brand, "sku": p.sku, "is_featured": p.is_featured,
        "version": p.version, "avg_rating": round(p.avg_rating, 1),
        "review_count": p.review_count,
    }


class ProductRequest(BaseModel):
    name: str
    description: str = ""
    price: float
    category: str
    stock: int = 0
    image_url: str = ""
    images: list[str] = []
    brand: str = ""
    sku: str = ""
    is_featured: bool = False

class UpdateStockRequest(BaseModel):
    delta: int
    version: int

class ReviewRequest(BaseModel):
    rating: int
    title: str = ""
    body: str = ""
    username: str = ""


# ── Public routes ─────────────────────────────────────────────────

@app.get("/products")
def list_products(
    category: Optional[str] = None,
    q: Optional[str] = None,
    featured: Optional[str] = None,  # accept as string to handle 'true'/'false'
):
    with Session() as db:
        query = db.query(Product).filter(Product.is_active == True)
        if category:
            query = query.filter(Product.category == category)
        if q:
            # search name AND description
            query = query.filter(
                or_(Product.name.ilike(f"%{q}%"), Product.description.ilike(f"%{q}%"))
            )
        if featured and featured.lower() == 'true':
            query = query.filter(Product.is_featured == True)
        return [_row(p) for p in query.order_by(Product.is_featured.desc(), Product.created_at.desc()).all()]


@app.get("/products/categories")
def get_categories():
    with Session() as db:
        rows = db.execute(text("SELECT DISTINCT category FROM products WHERE is_active = true ORDER BY category")).fetchall()
        return [r[0] for r in rows if r[0]]


@app.get("/products/{product_id}")
def get_product(product_id: str):
    with Session() as db:
        p = db.query(Product).filter(Product.product_id == product_id, Product.is_active == True).first()
        if not p:
            raise HTTPException(404, "product not found")
        return _row(p)


@app.post("/products/{product_id}/reserve")
def reserve_stock(product_id: str, req: UpdateStockRequest):
    with Session() as db:
        result = db.execute(text("""
            UPDATE products SET stock = stock + :delta, version = version + 1
            WHERE product_id = :pid AND version = :ver AND stock + :delta >= 0
        """), {"delta": req.delta, "pid": product_id, "ver": req.version})
        db.commit()
        if result.rowcount == 0:
            p = db.query(Product).filter(Product.product_id == product_id).first()
            if not p:
                raise HTTPException(404, "product not found")
            if p.version != req.version:
                raise HTTPException(409, f"version conflict")
            raise HTTPException(409, "insufficient stock")
        p = db.query(Product).filter(Product.product_id == product_id).first()
        return {"product_id": product_id, "stock": p.stock, "version": p.version}


# ── Reviews ───────────────────────────────────────────────────────

@app.get("/products/{product_id}/reviews")
def get_reviews(product_id: str):
    with Session() as db:
        reviews = db.query(Review).filter(Review.product_id == product_id).order_by(Review.created_at.desc()).all()
        return [{
            "review_id": r.review_id, "user_id": r.user_id, "username": r.username,
            "rating": r.rating, "title": r.title, "body": r.body,
            "created_at": r.created_at.isoformat(),
        } for r in reviews]


@app.post("/products/{product_id}/reviews", status_code=201)
def add_review(product_id: str, req: ReviewRequest, authorization: str = Header(default="")):
    claims = _auth(authorization)
    user_id = claims["sub"]
    if not 1 <= req.rating <= 5:
        raise HTTPException(400, "rating must be 1-5")
    with Session() as db:
        p = db.query(Product).filter(Product.product_id == product_id).first()
        if not p:
            raise HTTPException(404, "product not found")
        # One review per user per product
        existing = db.query(Review).filter(Review.product_id == product_id, Review.user_id == user_id).first()
        if existing:
            existing.rating = req.rating
            existing.title  = req.title
            existing.body   = req.body
        else:
            db.add(Review(
                review_id=str(uuid.uuid4()), product_id=product_id,
                user_id=user_id, username=req.username or claims.get("username", ""),
                rating=req.rating, title=req.title, body=req.body,
            ))
        # Recalculate avg
        db.flush()
        reviews = db.query(Review).filter(Review.product_id == product_id).all()
        p.avg_rating   = sum(r.rating for r in reviews) / len(reviews)
        p.review_count = len(reviews)
        db.commit()
        return {"message": "review saved"}


# ── Admin routes ──────────────────────────────────────────────────

@app.post("/admin/products", status_code=201)
def create_product(req: ProductRequest, authorization: str = Header(default="")):
    _require_admin(authorization)
    with Session() as db:
        p = Product(
            product_id=str(uuid.uuid4()), name=req.name, description=req.description,
            price=req.price, category=req.category, stock=req.stock,
            image_url=req.image_url, images=",".join(req.images),
            brand=req.brand, sku=req.sku, is_featured=req.is_featured,
        )
        db.add(p)
        db.commit()
        db.refresh(p)
        return _row(p)


@app.put("/admin/products/{product_id}")
def update_product(product_id: str, req: ProductRequest, authorization: str = Header(default="")):
    _require_admin(authorization)
    with Session() as db:
        p = db.query(Product).filter(Product.product_id == product_id).first()
        if not p:
            raise HTTPException(404, "product not found")
        for k, v in req.model_dump().items():
            if k == "images":
                p.images = ",".join(v)
            else:
                setattr(p, k, v)
        db.commit()
        db.refresh(p)
        return _row(p)


@app.delete("/admin/products/{product_id}", status_code=204)
def delete_product(product_id: str, authorization: str = Header(default="")):
    _require_admin(authorization)
    with Session() as db:
        p = db.query(Product).filter(Product.product_id == product_id).first()
        if not p:
            raise HTTPException(404, "product not found")
        p.is_active = False
        db.commit()


@app.get("/admin/products")
def admin_list_products(authorization: str = Header(default="")):
    _require_admin(authorization)
    with Session() as db:
        return [_row(p) for p in db.query(Product).order_by(Product.created_at.desc()).all()]


@app.get("/health")
def health():
    with Session() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "product-service", "db": "postgres"}
