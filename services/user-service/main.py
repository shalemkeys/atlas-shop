"""
User Service — PostgreSQL, bcrypt, JWT, Google OAuth, wishlists
"""
from __future__ import annotations
import os, uuid, httpx
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
import bcrypt
from jose import jwt, JWTError
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, String, DateTime, Boolean, text
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL   = os.getenv("DATABASE_URL", "postgresql://atlas:atlas_secret@localhost:5432/atlasshop")
JWT_SECRET     = os.getenv("JWT_SECRET", "atlas-shop-secret")
JWT_ALG        = "HS256"
GOOGLE_CLIENT_ID     = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
FRONTEND_URL   = os.getenv("FRONTEND_URL", "http://localhost:5173")

engine  = create_engine(DATABASE_URL, pool_pre_ping=True)
Session = sessionmaker(bind=engine)
Base    = declarative_base()

app = FastAPI(title="user-service", version="4.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

SERVICE_NAME = "user-service"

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


# ── Models ──────────────────────────────────────────────────────

class User(Base):
    __tablename__ = "users"
    user_id       = Column(String, primary_key=True)
    username      = Column(String, unique=True, nullable=False)
    email         = Column(String, unique=True, nullable=False)
    full_name     = Column(String, default="")
    phone         = Column(String, default="")
    avatar_url    = Column(String, default="")
    password_hash = Column(String, default="")   # empty for OAuth users
    google_id     = Column(String, unique=True, nullable=True)
    is_admin      = Column(Boolean, default=False)
    created_at    = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class Address(Base):
    __tablename__ = "addresses"
    address_id = Column(String, primary_key=True)
    user_id    = Column(String, nullable=False, index=True)
    label      = Column(String, default="Home")
    full_name  = Column(String, nullable=False)
    line1      = Column(String, nullable=False)
    line2      = Column(String, default="")
    city       = Column(String, nullable=False)
    county     = Column(String, default="")
    postcode   = Column(String, nullable=False)
    country    = Column(String, default="United Kingdom")
    phone      = Column(String, default="")
    is_default = Column(Boolean, default=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class WishlistItem(Base):
    __tablename__ = "wishlist"
    id         = Column(String, primary_key=True)
    user_id    = Column(String, nullable=False, index=True)
    product_id = Column(String, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


@app.on_event("startup")
def startup():
    Base.metadata.create_all(engine)


# ── Schemas ──────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    username: str
    password: str
    email: str
    full_name: str = ""

class LoginRequest(BaseModel):
    username: str
    password: str

class UpdateProfileRequest(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    avatar_url: str | None = None

class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str

class AddressRequest(BaseModel):
    label: str = "Home"
    full_name: str
    line1: str
    line2: str = ""
    city: str
    county: str = ""
    postcode: str
    country: str = "United Kingdom"
    phone: str = ""
    is_default: bool = False


# ── Helpers ──────────────────────────────────────────────────────

def _token(user: User) -> str:
    return jwt.encode(
        {"sub": user.user_id, "username": user.username, "email": user.email, "is_admin": user.is_admin},
        JWT_SECRET, algorithm=JWT_ALG
    )

def _auth(authorization: str) -> str:
    token = authorization.replace("Bearer ", "")
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])["sub"]
    except JWTError:
        raise HTTPException(401, "invalid or expired token")

def _user_dict(u: User) -> dict:
    return {
        "user_id": u.user_id, "username": u.username, "email": u.email,
        "full_name": u.full_name, "phone": u.phone, "avatar_url": u.avatar_url,
        "is_admin": u.is_admin, "has_password": bool(u.password_hash),
        "created_at": u.created_at.isoformat() if u.created_at else None,
    }

def _addr_dict(a: Address) -> dict:
    return {
        "address_id": a.address_id, "user_id": a.user_id, "label": a.label,
        "full_name": a.full_name, "line1": a.line1, "line2": a.line2,
        "city": a.city, "county": a.county, "postcode": a.postcode,
        "country": a.country, "phone": a.phone, "is_default": a.is_default,
    }


# ── Auth ─────────────────────────────────────────────────────────

@app.post("/users/register", status_code=201)
def register(req: RegisterRequest):
    with Session() as db:
        if db.query(User).filter(User.username == req.username).first():
            raise HTTPException(400, "username already taken")
        if db.query(User).filter(User.email == req.email).first():
            raise HTTPException(400, "email already registered")
        user = User(
            user_id=str(uuid.uuid4()), username=req.username, email=req.email,
            full_name=req.full_name,
            password_hash=bcrypt.hashpw(req.password.encode(), bcrypt.gensalt()).decode(),
        )
        db.add(user)
        db.commit()
        return {"user_id": user.user_id, "username": user.username}


@app.post("/users/login")
def login(req: LoginRequest):
    with Session() as db:
        user = db.query(User).filter(User.username == req.username).first()
        if not user or not user.password_hash or not bcrypt.checkpw(req.password.encode(), user.password_hash.encode()):
            raise HTTPException(401, "invalid credentials")
        return {**_user_dict(user), "token": _token(user)}


@app.get("/users/validate/{token}")
def validate_token(token: str):
    try:
        claims = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
        return {"valid": True, "user_id": claims["sub"], "username": claims["username"]}
    except JWTError:
        raise HTTPException(401, "invalid token")


# ── Google OAuth ─────────────────────────────────────────────────

@app.get("/auth/google")
def google_login():
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(503, "Google OAuth not configured")
    params = (
        f"client_id={GOOGLE_CLIENT_ID}"
        f"&redirect_uri={FRONTEND_URL.rstrip('/')}/auth/callback"
        f"&response_type=code"
        f"&scope=openid%20email%20profile"
        f"&access_type=offline"
    )
    return RedirectResponse(f"https://accounts.google.com/o/oauth2/v2/auth?{params}")


@app.post("/auth/google/callback")
async def google_callback(body: dict):
    """Exchange code for tokens, upsert user, return JWT."""
    code = body.get("code")
    if not code:
        raise HTTPException(400, "missing code")

    async with httpx.AsyncClient(verify=False) as client:
        # Exchange code for tokens
        token_resp = await client.post("https://oauth2.googleapis.com/token", data={
            "code": code,
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "redirect_uri": f"{FRONTEND_URL.rstrip('/')}/auth/callback",
            "grant_type": "authorization_code",
        })
        if token_resp.status_code != 200:
            raise HTTPException(400, f"Google token exchange failed: {token_resp.text}")
        tokens = token_resp.json()

        # Get user info
        info_resp = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {tokens['access_token']}"}
        )
        info = info_resp.json()

    google_id = info["id"]
    email     = info["email"]
    full_name = info.get("name", "")
    avatar    = info.get("picture", "")

    with Session() as db:
        user = db.query(User).filter(User.google_id == google_id).first()
        if not user:
            # Check if email already exists (link accounts)
            user = db.query(User).filter(User.email == email).first()
            if user:
                user.google_id  = google_id
                user.avatar_url = avatar or user.avatar_url
            else:
                username = email.split("@")[0].replace(".", "_")
                # Ensure unique username
                base = username
                i = 1
                while db.query(User).filter(User.username == username).first():
                    username = f"{base}{i}"
                    i += 1
                user = User(
                    user_id=str(uuid.uuid4()), username=username,
                    email=email, full_name=full_name,
                    avatar_url=avatar, google_id=google_id,
                )
                db.add(user)
        else:
            user.avatar_url = avatar or user.avatar_url
        db.commit()
        db.refresh(user)
        return {**_user_dict(user), "token": _token(user)}


# ── Profile ──────────────────────────────────────────────────────

@app.get("/users/{user_id}")
def get_user(user_id: str):
    with Session() as db:
        user = db.query(User).filter(User.user_id == user_id).first()
        if not user:
            raise HTTPException(404, "user not found")
        return _user_dict(user)


@app.patch("/users/{user_id}")
def update_profile(user_id: str, req: UpdateProfileRequest, authorization: str = Header(default="")):
    if _auth(authorization) != user_id:
        raise HTTPException(403, "forbidden")
    with Session() as db:
        user = db.query(User).filter(User.user_id == user_id).first()
        if not user:
            raise HTTPException(404, "user not found")
        if req.full_name is not None: user.full_name = req.full_name
        if req.phone is not None:     user.phone = req.phone
        if req.avatar_url is not None: user.avatar_url = req.avatar_url
        db.commit()
        db.refresh(user)
        return _user_dict(user)


@app.post("/users/{user_id}/change-password")
def change_password(user_id: str, req: ChangePasswordRequest, authorization: str = Header(default="")):
    if _auth(authorization) != user_id:
        raise HTTPException(403, "forbidden")
    with Session() as db:
        user = db.query(User).filter(User.user_id == user_id).first()
        if not user or not bcrypt.checkpw(req.current_password.encode(), user.password_hash.encode()):
            raise HTTPException(400, "current password is incorrect")
        user.password_hash = bcrypt.hashpw(req.new_password.encode(), bcrypt.gensalt()).decode()
        db.commit()
        return {"message": "password updated"}


# ── Addresses ────────────────────────────────────────────────────

@app.get("/users/{user_id}/addresses")
def list_addresses(user_id: str, authorization: str = Header(default="")):
    if _auth(authorization) != user_id:
        raise HTTPException(403, "forbidden")
    with Session() as db:
        addrs = db.query(Address).filter(Address.user_id == user_id).order_by(Address.is_default.desc(), Address.created_at).all()
        return [_addr_dict(a) for a in addrs]


@app.post("/users/{user_id}/addresses", status_code=201)
def add_address(user_id: str, req: AddressRequest, authorization: str = Header(default="")):
    if _auth(authorization) != user_id:
        raise HTTPException(403, "forbidden")
    with Session() as db:
        if req.is_default:
            db.query(Address).filter(Address.user_id == user_id).update({"is_default": False})
        addr = Address(address_id=str(uuid.uuid4()), user_id=user_id, **req.model_dump())
        db.add(addr)
        db.commit()
        db.refresh(addr)
        return _addr_dict(addr)


@app.put("/users/{user_id}/addresses/{address_id}")
def update_address(user_id: str, address_id: str, req: AddressRequest, authorization: str = Header(default="")):
    if _auth(authorization) != user_id:
        raise HTTPException(403, "forbidden")
    with Session() as db:
        addr = db.query(Address).filter(Address.address_id == address_id, Address.user_id == user_id).first()
        if not addr:
            raise HTTPException(404, "address not found")
        if req.is_default:
            db.query(Address).filter(Address.user_id == user_id).update({"is_default": False})
        for k, v in req.model_dump().items():
            setattr(addr, k, v)
        db.commit()
        db.refresh(addr)
        return _addr_dict(addr)


@app.delete("/users/{user_id}/addresses/{address_id}", status_code=204)
def delete_address(user_id: str, address_id: str, authorization: str = Header(default="")):
    if _auth(authorization) != user_id:
        raise HTTPException(403, "forbidden")
    with Session() as db:
        addr = db.query(Address).filter(Address.address_id == address_id, Address.user_id == user_id).first()
        if not addr:
            raise HTTPException(404, "address not found")
        db.delete(addr)
        db.commit()


@app.patch("/users/{user_id}/addresses/{address_id}/default")
def set_default(user_id: str, address_id: str, authorization: str = Header(default="")):
    if _auth(authorization) != user_id:
        raise HTTPException(403, "forbidden")
    with Session() as db:
        db.query(Address).filter(Address.user_id == user_id).update({"is_default": False})
        addr = db.query(Address).filter(Address.address_id == address_id, Address.user_id == user_id).first()
        if not addr:
            raise HTTPException(404, "address not found")
        addr.is_default = True
        db.commit()
        return {"message": "default updated"}


# ── Wishlist ─────────────────────────────────────────────────────

@app.get("/users/{user_id}/wishlist")
def get_wishlist(user_id: str, authorization: str = Header(default="")):
    if _auth(authorization) != user_id:
        raise HTTPException(403, "forbidden")
    with Session() as db:
        items = db.query(WishlistItem).filter(WishlistItem.user_id == user_id).all()
        return [{"product_id": i.product_id, "added_at": i.created_at.isoformat()} for i in items]


@app.post("/users/{user_id}/wishlist/{product_id}", status_code=201)
def add_to_wishlist(user_id: str, product_id: str, authorization: str = Header(default="")):
    if _auth(authorization) != user_id:
        raise HTTPException(403, "forbidden")
    with Session() as db:
        exists = db.query(WishlistItem).filter(WishlistItem.user_id == user_id, WishlistItem.product_id == product_id).first()
        if exists:
            return {"product_id": product_id}
        db.add(WishlistItem(id=str(uuid.uuid4()), user_id=user_id, product_id=product_id))
        db.commit()
        return {"product_id": product_id}


@app.delete("/users/{user_id}/wishlist/{product_id}", status_code=204)
def remove_from_wishlist(user_id: str, product_id: str, authorization: str = Header(default="")):
    if _auth(authorization) != user_id:
        raise HTTPException(403, "forbidden")
    with Session() as db:
        item = db.query(WishlistItem).filter(WishlistItem.user_id == user_id, WishlistItem.product_id == product_id).first()
        if item:
            db.delete(item)
            db.commit()


@app.get("/health")
def health():
    with Session() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "user-service", "db": "postgres"}
