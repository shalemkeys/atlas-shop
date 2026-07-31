# Atlas Shop — Project Plan

## What Is It

Atlas Shop is a real consumer-facing e-commerce platform built as microservices, hosted on AWS, and managed end-to-end by Atlas IDP. It is the live production system that Atlas IDP was built to manage — deployments, incident detection, AI analysis, and rollbacks all happen against real running services.

This is the capstone project that ties the entire Atlas portfolio together.

---

## Why It Exists

Every other Atlas project is an infrastructure tool. Atlas Shop answers the question: "What are you actually running this on?" It gives Atlas IDP a real system to manage, makes the portfolio tangible to interviewers, and demonstrates full-stack AWS deployment experience alongside the systems engineering work.

---

## Services

| Service | Language | Responsibility |
|---|---|---|
| api-gateway | Python (FastAPI) | Single entry point, auth, routing |
| user-service | Python (FastAPI) | Registration, login, JWT tokens |
| product-service | Python (FastAPI) | Catalogue, search, inventory |
| order-service | Python (FastAPI) | Cart, checkout, order lifecycle |
| payment-service | Python (FastAPI) | Payment processing (Stripe test mode) |
| notification-service | Python (FastAPI) | Email/SMS via AWS SES/SNS |
| recommendation-service | Python (FastAPI) | ML-based product recommendations |
| frontend | React (Vite) | Consumer-facing SPA |

Each service is independently deployable, has its own database, and emits logs and metrics that Atlas IDP ingests.

---

## AWS Architecture

```
Route 53
    └── CloudFront (CDN for frontend)
            └── ALB (Application Load Balancer)
                    ├── ECS Fargate — api-gateway
                    ├── ECS Fargate — user-service
                    ├── ECS Fargate — product-service
                    ├── ECS Fargate — order-service
                    ├── ECS Fargate — payment-service
                    ├── ECS Fargate — notification-service
                    └── ECS Fargate — recommendation-service

Databases:
    ├── RDS PostgreSQL — users, orders, payments
    ├── ElastiCache Redis — sessions, cart, rate limiting
    └── S3 — product images, static assets

Messaging:
    └── SQS — order events, payment events, notification triggers

Observability:
    ├── CloudWatch — logs and metrics
    └── Atlas IDP — deployment management, incident analysis, AI
```

---

## Atlas IDP Integration

Atlas Shop is the primary managed system for Atlas IDP:

- Every service deployment goes through Atlas IDP's deployment engine (PENDING → BUILDING → TESTING → DEPLOYING → HEALTHY)
- Logs from all services are ingested into Atlas IDP's observability pipeline
- Metrics (latency, error rate, throughput) feed Atlas IDP's metrics store
- When an incident occurs (e.g. payment-service DB pool exhausted), Atlas IDP's AI engine analyses logs + deployments + metrics and produces a root cause report
- Atlas IDP can trigger rollbacks against ECS Fargate deployments

Demo story: deploy Atlas Shop v2 → something breaks → Atlas IDP detects it → AI explains why → rollback triggered.

---

## Interesting Engineering Problems

These are the problems worth talking about in interviews:

1. **Distributed transactions** — order creation spans order-service and payment-service. Saga pattern with compensating transactions if payment fails.
2. **Inventory locking** — two users buying the last item simultaneously. Optimistic locking with version numbers in PostgreSQL.
3. **Recommendation service** — collaborative filtering on purchase history. Deployed as a separate service so it can be scaled independently.
4. **Rate limiting** — per-user rate limits enforced at the api-gateway using Redis sliding window counters.
5. **Circuit breaker** — if payment-service is slow, api-gateway opens a circuit breaker rather than letting requests queue up. This is the incident Atlas IDP detects.

---

## Tech Stack

| Layer | Choice | Reason |
|---|---|---|
| Services | Python / FastAPI | Consistent with Atlas IDP, fast to build |
| Frontend | React / Vite | Industry standard, fast dev experience |
| Databases | PostgreSQL + Redis | Production-grade, AWS-native (RDS + ElastiCache) |
| Containers | Docker + ECS Fargate | No cluster management, scales to zero |
| IaC | Terraform | Reproducible, FAANG-standard |
| CI/CD | GitHub Actions | Triggers Atlas IDP deployments |
| Payments | Stripe (test mode) | Real integration, no real money |
| Messaging | AWS SQS | Decouples order → payment → notification flow |

---

## Repository Structure

```
atlas-shop/
├── services/
│   ├── api-gateway/
│   ├── user-service/
│   ├── product-service/
│   ├── order-service/
│   ├── payment-service/
│   ├── notification-service/
│   └── recommendation-service/
├── frontend/
├── infra/
│   └── terraform/
├── docker-compose.yml
├── scripts/
│   └── seed.py
└── PLAN.md
```

---

## Build Order

1. **Local foundation** — docker-compose with all services, PostgreSQL, Redis. Each service has a health endpoint. Seed script loads demo data.
2. **Core flow** — user registers → browses products → adds to cart → checks out → payment processed → order confirmed → notification sent.
3. **Atlas IDP wiring** — services emit structured logs and metrics. Atlas IDP seed updated to include Atlas Shop services.
4. **Interesting problems** — saga pattern, inventory locking, rate limiting, circuit breaker.
5. **Recommendation service** — collaborative filtering model served via FastAPI.
6. **AWS deployment** — Terraform provisions infrastructure. GitHub Actions builds and pushes Docker images. ECS Fargate runs services.
7. **Demo story** — deploy bad version of payment-service → circuit breaker opens → Atlas IDP AI analyses and explains → rollback triggered.

---

## Demo Story (Interview / Dean)

> "Atlas Shop is a real e-commerce platform I built and deployed to AWS. It has 7 microservices — users, products, orders, payments, notifications, recommendations, and an API gateway. I manage all of it through Atlas IDP, the internal developer platform I built from scratch.
>
> Watch this: I deploy a bad version of the payment service. Atlas IDP detects the circuit breaker opening, ingests the logs, and the AI engine analyses the incident and tells me exactly what went wrong and which deployment caused it. Then I trigger a rollback from the Atlas IDP dashboard and the service recovers."

---

## Timeline Estimate

| Phase | Work |
|---|---|
| Week 1 | Local docker-compose, all services with health endpoints, seed data |
| Week 2 | Core user flow end-to-end (register → order → payment) |
| Week 3 | Atlas IDP integration, saga pattern, inventory locking, rate limiting |
| Week 4 | AWS deployment via Terraform + GitHub Actions |
| Week 5 | Recommendation service + demo story polish |
