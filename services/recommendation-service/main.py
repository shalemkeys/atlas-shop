"""
Recommendation Service — purchase history in Redis, collaborative filtering
"""
from __future__ import annotations
import math, os
from collections import defaultdict

import redis
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
rdb = redis.from_url(REDIS_URL, decode_responses=True)

app = FastAPI(title="recommendation-service", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class RecordPurchaseRequest(BaseModel):
    user_id: str
    product_ids: list[str]


def _purchase_key(user_id: str) -> str:
    return f"purchases:{user_id}"


def _cosine(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / (math.sqrt(len(a)) * math.sqrt(len(b)))


@app.post("/recommendations/purchase")
def record_purchase(req: RecordPurchaseRequest):
    rdb.sadd(_purchase_key(req.user_id), *req.product_ids)
    return {"recorded": len(req.product_ids)}


@app.get("/recommendations/{user_id}")
def get_recommendations(user_id: str, limit: int = 5):
    user_products = rdb.smembers(_purchase_key(user_id))

    # Get all user keys
    all_keys = rdb.keys("purchases:*")
    if len(all_keys) < 2:
        return {"user_id": user_id, "recommendations": [], "reason": "not enough data"}

    similarities = []
    for key in all_keys:
        other_id = key.split(":", 1)[1]
        if other_id == user_id:
            continue
        other_products = rdb.smembers(key)
        sim = _cosine(user_products, other_products)
        if sim > 0:
            similarities.append((sim, other_products))

    similarities.sort(reverse=True)

    candidates: dict[str, float] = defaultdict(float)
    for sim, products in similarities[:3]:
        for pid in products - user_products:
            candidates[pid] += sim

    ranked = sorted(candidates.items(), key=lambda x: x[1], reverse=True)[:limit]
    return {
        "user_id": user_id,
        "recommendations": [{"product_id": pid, "score": round(score, 3)} for pid, score in ranked],
        "based_on_users": len(similarities),
    }


@app.get("/health")
def health():
    rdb.ping()
    return {"status": "ok", "service": "recommendation-service", "cache": "redis"}
