# Atlas Shop — Full Project Summary
*Last updated: July 2026*

---

## Who You Are

- Final year BEng AI student
- BT Software Engineering placement
- Targeting Google, Meta, Amazon, Microsoft
- Languages: Python (strongest), Go, C#, Java
- Machine: Windows / HP
- GitHub: https://github.com/shalemkeys
- AWS Region: eu-west-2 (London)

---

## The Full Portfolio (all projects)

| Project | Status | Language | Tests |
|---|---|---|---|
| atlas-database-engine | Complete | Python | 150 passing |
| atlas-scheduler | Complete | Go | 32 passing |
| atlas-llm-inference | Complete | Python | 35 passing |
| atlas-idp | Substantially complete | Python (FastAPI) | Unit tests exist |
| atlas-shop | In progress | Python (FastAPI) + React | 78 passing |
| engineering-playbook | Exists | Markdown | — |
| interview-notes | Exists | Markdown | — |

---

## Atlas IDP — What It Is

Atlas IDP is an Internal Developer Platform built from scratch. It is the platform that manages Atlas Shop.

**Services inside Atlas IDP:**
- `services/auth/auth.py` — JWT auth (HS256), RBAC (admin/deployer/viewer), org management
- `services/deployment/engine.py` — Deployment state machine: PENDING→BUILDING→TESTING→DEPLOYING→HEALTHY/ROLLING_BACK→ROLLED_BACK/FAILED. Injectable stages, health checks, auto-rollback
- `services/catalog/catalog.py` — DependencyGraph (BFS/DFS/cycle detection), DocumentIndex (TF-IDF search), ServiceCatalog unified interface
- `services/observability/pipeline.py` — RingBuffer (O(1) write), InvertedIndex (AND search), MetricsStore (time-series)
- `services/ai_engine/analysis.py` — RAG incident analysis. Uses Groq with llama-3.1-8b-instant. Prompt is query-specific. Timestamps formatted as HH:MM:SS
- `services/gateway/app.py` — FastAPI gateway exposing all routes

**Running Atlas IDP:**
```bash
cd C:\PROJECTS\atlas-idp
python -m uvicorn services.gateway.app:app --reload --port 8000
python scripts/seed_demo.py
```

**Key facts:**
- Groq API working with `llama-3.1-8b-instant`, requires `User-Agent: python-requests/2.31.0` header
- Gemini quota hit — not usable
- All data is in-memory — lost on restart (SQLite persistence discussed but not implemented)
- GROQ_API_KEY and RESEND_API_KEY stored in `.env`, never committed

**Atlas IDP Demo Story:**
payment-service v3.1.1 deployed → DB connection pool exhausted → charges failing → circuit breaker opened → service marked unhealthy. AI correctly identifies this from logs+deployments+metrics.

---

## Atlas Shop — What It Is

Atlas Shop is a real consumer-facing e-commerce platform. It is the live production system that Atlas IDP was built to manage. It gives Atlas IDP a real system to monitor, deploy, and analyse incidents against.

**The demo story:**
> Deploy Atlas Shop → something breaks in payment-service → Atlas IDP detects it → AI explains why → rollback triggered

---

## Atlas Shop — Architecture

### Services (all Python/FastAPI)

| Service | Port | Responsibility |
|---|---|---|
| api-gateway | 8000 | Rate limiting (sliding window), per-service circuit breakers, reverse proxy |
| user-service | 8001 | Registration, login, JWT, profiles, addresses, wishlist, Google OAuth stub |
| product-service | 8002 | Catalogue, inventory, optimistic locking, reviews, ratings, admin CRUD |
| order-service | 8003 | Cart (Redis), checkout (Saga pattern), order tracking |
| payment-service | 8004 | Stripe test mode, circuit breaker, PAYMENT_SERVICE_FAIL_RATE for demo |
| notification-service | 8005 | Real email via Resend API (working, delivers to shalemkeys@gmail.com) |
| recommendation-service | 8006 | Collaborative filtering, cosine similarity, purchase history in Redis |

### Infrastructure
- **PostgreSQL** — users, products, orders, payments (persists across restarts)
- **Redis** — cart, recommendation history (persists across restarts)
- **Docker Compose** — all services + postgres + redis in one command

### Frontend
- React + Vite
- Apple-style minimal design
- Pages: Home, Products, ProductDetail, Cart, Checkout, Orders, OrderDetail, Profile, Wishlist, Admin, Login, OAuthCallback, NotFound
- Runs on `localhost:5173`

---

## Atlas Shop — Key Engineering Features

### 1. Saga Pattern (order-service)
Order creation spans order-service and payment-service. If payment fails, compensating transactions release reserved stock. If stock reservation fails, already-reserved items are released.

### 2. Optimistic Locking (product-service)
Stock updates use atomic SQL with version numbers:
```sql
UPDATE products SET stock = stock + :delta, version = version + 1
WHERE product_id = :pid AND version = :ver AND stock + :delta >= 0
```
Two concurrent buyers on the last item — one wins, one gets a 409 conflict.

### 3. Circuit Breaker (payment-service)
- Tracks failure count globally
- Opens after 5 consecutive failures
- Resets after 30 seconds
- `PAYMENT_SERVICE_FAIL_RATE=0.8` env var simulates a bad deployment
- Health endpoint exposes circuit breaker state — Atlas IDP reads this

### 4. Rate Limiting (api-gateway)
Sliding window counter per user, 60 req/min default, stored in memory.

### 5. Collaborative Filtering (recommendation-service)
- Builds user-item matrix from purchase history in Redis sets
- Cosine similarity between users
- Recommends products bought by similar users but not yet by this user

### 6. Real Email (notification-service)
- Resend API via httpx with `verify=False` (SSL fix for Docker)
- Beautiful HTML order confirmation email
- Delivers to shalemkeys@gmail.com confirmed working
- Free tier limitation: can only send to the Resend signup email

---

## Atlas Shop — Frontend Features

- **Home** — hero section, category strip, featured products, free delivery banner
- **Products** — sidebar category filter, search, product grid with skeleton loading
- **Product Detail** — image, stock status, add to bag, wishlist toggle, reviews + star rating form
- **Cart** — item list, quantity, remove, order summary, proceed to checkout
- **Checkout** — Amazon-style: default address auto-selected, "Change" link, new address form, order summary, place order button (yellow Amazon-style)
- **Orders** — order list with status badges, "View →" link per order
- **Order Detail** — visual status timeline (confirmed→processing→shipped→delivered), delivery address snapshot, items
- **Profile** — personal info (inline edit), addresses (add/edit/delete/set default), order history, login & security (change password)
- **Wishlist** — saved products, "Move to bag" button
- **Admin** — product management (add/edit/soft delete), order status management (dropdown per order)
- **Login** — username/password + Google OAuth button (requires VITE_GOOGLE_CLIENT_ID)

---

## Atlas Shop — API Structure

Frontend calls go through `api.js` which uses Vite proxy `/api/*` → api-gateway on port 8000.

```javascript
export const userApi    = buildApi('/api/users')    // → user-service:8001
export const productApi = buildApi('/api/products') // → product-service:8002
export const orderApi   = buildApi('/api')          // → order-service:8003
export const recoApi    = buildApi('/api/recommendations') // → recommendation-service:8006
```

**Important:** All userApi calls use paths WITHOUT `/users/` prefix since it's already in the base. e.g. `userApi.get('/${user_id}/addresses')` → `/api/users/${user_id}/addresses`

---

## Atlas Shop — Database Schema

### PostgreSQL tables
- `users` — user_id, username, email, full_name, phone, avatar_url, password_hash (bcrypt), google_id, is_admin
- `addresses` — address_id, user_id, label, full_name, line1, line2, city, county, postcode, country, phone, is_default
- `wishlist` — id, user_id, product_id
- `products` — product_id, name, description, price, category, stock, image_url, images, brand, sku, is_featured, is_active, version, avg_rating, review_count
- `reviews` — review_id, product_id, user_id, username, rating, title, body
- `orders` — order_id, user_id, items (JSON), total, status, payment_id, address_snapshot (JSON), tracking_number, notes
- `payments` — payment_id, order_id, user_id, amount, status

### Redis keys
- `cart:{user_id}` — JSON array of cart items, TTL 24h
- `purchases:{user_id}` — Redis set of product_ids bought

---

## Atlas Shop — Running Locally

```powershell
# Terminal 1 — backend
cd c:\PROJECTS\atlas-shop
docker compose up

# Terminal 2 — seed data (after all services healthy)
python scripts/seed.py

# Make yourself admin
docker compose exec postgres psql -U atlas -d atlasshop -c "UPDATE users SET is_admin = true WHERE username = 'your_username';"

# Terminal 3 — frontend
cd c:\PROJECTS\atlas-shop\frontend
npm run dev
```

Open `http://localhost:5173`

**Demo accounts:** alice / password123, bob / password123, carol / password123, admin / admin123

**Note:** postgres runs on port 5433 (not 5432) because local PostgreSQL was already using 5432.

---

## Atlas Shop — Tests

**78 tests passing, 0 failures**

```
tests/unit/test_user_service.py        — 26 tests
tests/unit/test_product_service.py     — 17 tests
tests/unit/test_payment_service.py     — 12 tests
tests/unit/test_notification_service.py — 12 tests
tests/integration/test_checkout_saga.py — 11 tests
```

**Run tests:**
```powershell
cd c:\PROJECTS\atlas-shop
python -m pytest tests/ -v
```

**Test design:**
- No real database needed — SQLite in-memory with shared connection
- No real Redis needed — fakeredis
- No real HTTP calls — httpx.Client patched at constructor level
- Each service loaded via importlib to avoid sys.path conflicts
- Unique usernames per test (uuid suffix) to avoid shared DB state

---

## Atlas Shop — AWS Infrastructure (written, not yet deployed)

### Files created
- `infra/terraform/main.tf` — provider, S3 backend
- `infra/terraform/variables.tf` — all variables
- `infra/terraform/networking.tf` — VPC, subnets, security groups (NO NAT Gateway — saves ~£32/month)
- `infra/terraform/database.tf` — RDS PostgreSQL db.t3.micro, ElastiCache Redis cache.t3.micro
- `infra/terraform/ecr.tf` — ECR repos for all 7 services, lifecycle policy (keep last 5 images)
- `infra/terraform/ecs.tf` — ECS cluster, task definitions, services (0.25 vCPU, 512MB each)
- `infra/terraform/alb.tf` — ALB with path-based routing to all services
- `infra/terraform/outputs.tf` — ALB DNS, ECR base URL, RDS endpoint
- `infra/terraform/terraform.tfvars.example` — template for secrets
- `infra/bootstrap.py` — creates S3 bucket for Terraform state, IAM user for GitHub Actions
- `.github/workflows/ci-cd.yml` — GitHub Actions: test → build → push ECR → deploy ECS via Atlas IDP

### Estimated cost
- ~£5-10/month while running
- £0 when torn down (`terraform destroy`)

### NOT yet done
- Terraform has not been applied
- AWS CLI not yet configured
- Bootstrap script not yet run
- GitHub Actions secrets not yet added

---

## What Needs To Happen Next (in order)

### Step 1 — Wire Atlas Shop into Atlas IDP locally
Atlas IDP needs to know about Atlas Shop. Currently they are completely separate.

What this means:
1. Register all 7 Atlas Shop services in Atlas IDP's service catalog
2. Atlas Shop services emit logs and metrics TO Atlas IDP's observability pipeline on every request
3. When a deployment happens, Atlas IDP's deployment engine tracks it
4. Demo: set PAYMENT_SERVICE_FAIL_RATE=0.8 → circuit breaker opens → Atlas IDP detects it → AI analyses it → rollback

### Step 2 — Test the full demo story locally
Before touching AWS, the complete demo must work end to end on localhost:
- Atlas IDP running on a different port (not 8000 — conflicts with Atlas Shop api-gateway)
- Atlas Shop services sending telemetry to Atlas IDP
- Atlas IDP AI correctly identifying the payment-service incident

### Step 3 — Deploy Atlas IDP to AWS first
Atlas IDP needs a public URL so GitHub Actions can call it. Deploy Atlas IDP to ECS Fargate first.

### Step 4 — Deploy Atlas Shop to AWS
With Atlas IDP live, deploy Atlas Shop. GitHub Actions pipeline:
1. Runs 78 tests
2. Builds 7 Docker images
3. Pushes to ECR
4. Calls Atlas IDP `/deployments` API
5. Updates ECS services
6. Waits for services to stabilise

### Step 5 — End to end demo
- Live URL for Atlas Shop (ALB DNS name)
- Live URL for Atlas IDP
- Push a bad commit → pipeline runs → Atlas IDP detects failure → AI analyses → rollback

---

## Known Issues / Technical Debt

1. **Atlas IDP port conflict** — Atlas IDP runs on 8000, same as Atlas Shop api-gateway. Need to move Atlas IDP to 9000 before running both simultaneously.

2. **Atlas IDP in-memory storage** — All Atlas IDP data is lost on restart. SQLite persistence was discussed but not implemented. Needs fixing before AWS deployment.

3. **Resend free tier limitation** — Can only send to the Resend signup email (shalemkeys@gmail.com). For production, need to verify a domain in Resend or switch to AWS SES.

4. **Google OAuth** — Frontend has the button and callback page. Backend has the `/auth/google/callback` endpoint. But GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are placeholder values. Needs a real Google Cloud project to work.

5. **Atlas Shop api-gateway** — Currently proxies to services by hostname (e.g. `http://user-service:8001`). On AWS, services need to communicate via service discovery or ALB internal routing.

6. **No HTTPS** — ALB currently only has HTTP listener on port 80. For production, need ACM certificate and HTTPS listener.

7. **Seed script** — Must be run after every restart since data is in PostgreSQL (persists) but the seed checks for existing data. Running seed twice creates duplicate products.

---

## Secrets and Credentials

| Secret | Location | Value |
|---|---|---|
| GROQ_API_KEY | c:\PROJECTS\atlas-idp\.env | Working, llama-3.1-8b-instant |
| RESEND_API_KEY | c:\PROJECTS\atlas-shop\.env | Working, delivers to shalemkeys@gmail.com |
| GOOGLE_CLIENT_ID | c:\PROJECTS\atlas-shop\.env | Placeholder — needs real Google Cloud project |
| GOOGLE_CLIENT_SECRET | c:\PROJECTS\atlas-shop\.env | Placeholder |
| DB password | docker-compose.yml | atlas_secret (local only) |
| JWT secret | docker-compose.yml | atlas-shop-secret (local only) |

---

## Interview Story

> "I built Atlas Shop — a real e-commerce platform with 7 microservices running on AWS, managed by Atlas IDP, the internal developer platform I built from scratch.
>
> The interesting engineering problems: the order service implements the Saga pattern for distributed transactions — if payment fails, compensating transactions automatically release reserved stock. The product service uses optimistic locking with version numbers to prevent overselling under concurrent load. The payment service has a circuit breaker that Atlas IDP monitors — when I deploy a bad version with PAYMENT_SERVICE_FAIL_RATE=0.8, the circuit breaker opens after 5 failures, Atlas IDP detects it, the AI engine analyses the logs and metrics and tells me exactly which deployment caused it, and I can trigger a rollback from the Atlas IDP dashboard.
>
> The whole thing is tested with 78 tests — unit tests for each service and integration tests for the full checkout saga including compensation."

---

## File Locations

```
c:\PROJECTS\
├── atlas-database-engine\     — Project 1 (complete)
├── atlas-scheduler\           — Project 2 (complete)
├── atlas-llm-inference\       — Project 3 (complete)
├── atlas-idp\                 — Project 5 (substantially complete)
│   ├── services\              — all 5 IDP services
│   ├── frontend\index.html    — IDP dashboard SPA
│   ├── scripts\seed_demo.py   — seeds IDP with Atlas Shop demo data
│   └── .env                   — GROQ_API_KEY, GEMINI_API_KEY
├── atlas-shop\                — Atlas Shop (in progress)
│   ├── services\              — 7 microservices
│   │   ├── api-gateway\
│   │   ├── user-service\
│   │   ├── product-service\
│   │   ├── order-service\
│   │   ├── payment-service\
│   │   ├── notification-service\
│   │   └── recommendation-service\
│   ├── frontend\              — React + Vite app
│   │   └── src\
│   │       ├── pages\         — all page components
│   │       ├── components\    — Navbar, Footer
│   │       ├── context\       — AuthContext, CartContext
│   │       └── api.js         — axios instances
│   ├── tests\
│   │   ├── unit\              — 67 unit tests
│   │   └── integration\       — 11 integration tests
│   ├── infra\
│   │   ├── terraform\         — all .tf files (not yet applied)
│   │   └── bootstrap.py       — creates S3 bucket + IAM user
│   ├── scripts\seed.py        — seeds Atlas Shop with demo data
│   ├── docker-compose.yml     — all services + postgres + redis
│   └── .env                   — RESEND_API_KEY, GOOGLE credentials
├── engineering-playbook\      — engineering philosophy docs
└── interview-notes\           — interview prep per project
```
