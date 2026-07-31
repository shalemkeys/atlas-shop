# Atlas Shop

Seven microservices implementing a complete e-commerce platform — Saga-pattern checkout, optimistic locking for inventory, circuit breaker per upstream, JWT auth, collaborative filtering recommendations, and real email delivery — demonstrating the distributed transaction, consistency, and resilience patterns common in production microservice architectures.

---

## Problem & Solution

E-commerce checkout is a distributed transaction: reserve stock, charge payment, confirm order. If payment fails after stock is reserved, the stock must be released. If the order service crashes mid-checkout, the system must be consistent on restart. This project implements the Saga pattern to coordinate these steps with compensating transactions on failure.

The payment service has a configurable fail rate (`PAYMENT_SERVICE_FAIL_RATE`) that simulates a bad deployment — circuit breaker opens after 5 consecutive failures, blocking further requests until the service recovers. Atlas IDP monitors all seven services, detects the degradation, and the AI incident analysis engine identifies the root cause.

---

## Architecture

```
Browser (React + Vite)
        │
        ▼
┌──────────────────────────────────────┐
│  API Gateway  (:8000)                │
│  Rate limiting (sliding window)      │
│  Circuit breaker per upstream        │
│  JWT validation                      │
│  Reverse proxy to services           │
└──────┬───────────────────────────────┘
       │
  ┌────┴──────────────────────────────────────┐
  │         │           │          │           │
  ▼         ▼           ▼          ▼           ▼
User     Product      Order     Payment   Notification
:8001    :8002        :8003      :8004      :8005
  │         │           │          │
  └────┬────┘           │          │
       │                │          │
       ▼                ▼          ▼
   PostgreSQL         Redis     PostgreSQL
   (users,           (cart,     (payments)
   products,         sessions)
   orders)
                  Recommendation
                      :8006
                  (Redis — user-item matrix)
```

---

## Engineering Highlights

**Saga pattern with compensating transactions** — checkout: (1) fetch products and reserve stock, (2) charge payment, (3) persist order, (4) clear cart. If payment fails at step 2, the order service calls the product service to release the reserved stock. If the order service crashes between steps, the stock remains reserved until a cleanup job runs. The saga is implemented in `services/order-service/main.py`.

**Optimistic locking for inventory** — the product service uses a `version` column. Stock reservation: `UPDATE products SET stock = stock - delta, version = version + 1 WHERE id = ? AND version = ?`. If the version doesn't match (concurrent buyer), the update affects 0 rows and returns 409 Conflict. The buyer retries with the new version. No locks held, no deadlocks possible.

**Circuit breaker in the API gateway** — tracks consecutive failures per upstream service. After `CB_THRESHOLD` (default 5) failures, opens the circuit and returns 503 immediately without calling the upstream. Resets after `CB_RESET_SECS` (default 30). The payment service health endpoint exposes circuit breaker state — Atlas IDP monitors this.

**Real email delivery** — the notification service calls the Resend API to send HTML order confirmation emails. The email template includes order ID, line items, totals, and delivery estimate. Falls back gracefully if no API key is configured.

**Collaborative filtering** — the recommendation service builds a user-item matrix in Redis (purchase history as sets). Cosine similarity between users to find neighbours. Recommends products bought by similar users but not yet by this user. Non-critical — degrades gracefully if unavailable.

---

## Design Decisions & Trade-offs

**Saga over 2PC (two-phase commit)** — 2PC requires all participants to hold locks during the prepare phase, which blocks under failure. Saga uses compensating transactions — each step is reversible. The trade-off is eventual consistency: there's a window between stock reservation and payment where the stock appears reserved but the order isn't confirmed. For e-commerce, this is acceptable — the window is milliseconds.

**Optimistic locking over pessimistic locking** — optimistic locking holds no locks, so there's no deadlock risk and reads are never blocked. The trade-off is that concurrent buyers on the same product will see conflicts and need to retry. For low-contention inventory (most products), optimistic locking is faster. For high-contention inventory (flash sales), a queue-based approach would be better.

**PostgreSQL over NoSQL** — relational data (users, orders, products) with foreign key relationships and ACID transactions. The trade-off is that horizontal scaling requires sharding, which adds complexity. For an e-commerce platform at this scale, PostgreSQL is the right default.

**Redis for cart** — cart data is ephemeral (24h TTL), accessed frequently, and doesn't need ACID guarantees. Redis is faster than PostgreSQL for this access pattern. The trade-off is that cart data is lost if Redis restarts without persistence configured.

---

## API Reference

The API gateway proxies all requests. Key endpoints:

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/users/register` | None | Register user |
| POST | `/api/users/login` | None | Login, get JWT |
| GET | `/api/products` | None | List products |
| POST | `/api/products/{id}/reserve` | None | Reserve stock (optimistic lock) |
| POST | `/api/cart/{user_id}/items` | JWT | Add to cart |
| POST | `/api/orders/checkout` | JWT | Checkout (Saga) |
| GET | `/api/orders/user/{id}` | JWT | Order history |
| POST | `/api/admin/products` | JWT + admin | Create product |
| PATCH | `/api/admin/orders/{id}/status` | JWT + admin | Update order status |

```bash
# Register and login
curl -X POST http://localhost:8000/api/users/register \
  -d '{"username":"alice","password":"pass123","email":"alice@example.com","full_name":"Alice"}'

curl -X POST http://localhost:8000/api/users/login \
  -d '{"username":"alice","password":"pass123"}'
# {"token":"eyJ...","user_id":"..."}

# Add to cart and checkout
curl -X POST http://localhost:8000/api/cart/{user_id}/items \
  -H "Authorization: Bearer eyJ..." \
  -d '{"product_id":"prod-001","quantity":1}'

curl -X POST http://localhost:8000/api/orders/checkout \
  -H "Authorization: Bearer eyJ..." \
  -d '{"user_id":"...","payment_token":"tok_test"}'
# {"order_id":"...","status":"confirmed","total":8999}
```

---

## Demo: Bad Deployment Incident

Simulate a bad payment-service deployment and watch Atlas IDP detect it:

```bash
# 1. Set fail rate in docker-compose.yml
PAYMENT_SERVICE_FAIL_RATE=0.8

# 2. Redeploy payment-service
docker compose up -d --no-deps --build payment-service

# 3. Try to checkout — circuit breaker opens after 5 failures
# 4. Open Atlas IDP → POST /ai/analyse → "why is payment-service failing?"
# 5. Atlas IDP identifies the bad deployment

# 6. Fix: set PAYMENT_SERVICE_FAIL_RATE=0.0, redeploy
docker compose up -d --no-deps --build payment-service
```

---

## Stack

| Component | Technology |
|---|---|
| Language | Python 3.12 |
| Framework | FastAPI + uvicorn |
| Database | PostgreSQL 16 |
| Cache | Redis 7 |
| Auth | JWT HS256 (python-jose) |
| Email | Resend API |
| Frontend | React 19 + Vite |
| Infrastructure | Docker Compose |
| Tests | pytest, fakeredis |

---

## Running Locally

```bash
docker compose up --build
python scripts/seed.py        # seed users, products, orders
python scripts/seed_demo.py   # register services in Atlas IDP
```

Demo accounts: `alice / password123`, `bob / password123`, `admin / admin123`

---

## Tests

103 tests, all passing. Covers: user registration/login/JWT/profile/addresses/wishlist, product CRUD/stock reservation/optimistic locking/reviews/ratings, payment charge/circuit breaker/refund, notification email delivery/order confirmation/history, order cart operations/checkout saga/admin status updates, integration checkout flow/saga compensation/stock release on payment failure.

```bash
python -m pytest tests/ -v
```
