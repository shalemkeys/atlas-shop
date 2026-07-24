# Atlas Shop

Real microservices e-commerce platform managed by [Atlas IDP](../atlas-idp).

## Services

| Service | Port | Responsibility |
|---|---|---|
| api-gateway | 8000 | Auth, rate limiting, circuit breaker, reverse proxy |
| user-service | 8001 | Registration, login, JWT tokens |
| product-service | 8002 | Catalogue, inventory, optimistic locking |
| order-service | 8003 | Cart, checkout, Saga pattern |
| payment-service | 8004 | Stripe test mode, circuit breaker |
| notification-service | 8005 | Email/SMS (AWS SES/SNS in prod) |
| recommendation-service | 8006 | Collaborative filtering |

## Quick Start

```bash
# Start all services
docker compose up --build

# Seed demo data (in a new terminal)
pip install requests
python scripts/seed.py

# Open the frontend
start frontend/index.html
```

## Demo Accounts

| Username | Password |
|---|---|
| alice | password123 |
| bob | password123 |
| carol | password123 |

## Demo Story (Atlas IDP incident)

Simulate a bad payment-service deployment:

1. In `docker-compose.yml`, set `PAYMENT_SERVICE_FAIL_RATE=0.8` for payment-service
2. `docker compose up -d --no-deps --build payment-service`
3. Try to checkout — circuit breaker opens after 5 failures
4. Open Atlas IDP → AI Analyse → "why is payment-service failing?"
5. Atlas IDP identifies the bad deployment and recommends rollback
6. Set `PAYMENT_SERVICE_FAIL_RATE=0.0`, redeploy → service recovers

## Engineering Highlights

- **Saga pattern** — order-service coordinates stock reservation + payment with compensating transactions on failure
- **Optimistic locking** — product-service uses version numbers to prevent overselling under concurrent load
- **Circuit breaker** — api-gateway tracks per-service failure counts, opens circuit after threshold
- **Rate limiting** — sliding window counter per user, 60 req/min default
- **Collaborative filtering** — recommendation-service builds user-item matrix from purchase history, cosine similarity for neighbours
