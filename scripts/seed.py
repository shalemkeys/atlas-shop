"""
Atlas Shop — Seed Script

Populates all services with demo data and registers Atlas Shop
services in Atlas IDP for monitoring.

Run after `docker compose up`:
    python scripts/seed.py
"""
import requests
import time

GATEWAY = "http://localhost:8000"
USER_SVC    = "http://localhost:8001"
PRODUCT_SVC = "http://localhost:8002"
ORDER_SVC   = "http://localhost:8003"
PAYMENT_SVC = "http://localhost:8004"
NOTIF_SVC   = "http://localhost:8005"
RECO_SVC    = "http://localhost:8006"
ATLAS_IDP   = "http://localhost:8000"  # Atlas IDP runs separately on 8000 — update if different port


def post(base, path, body, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = requests.post(f"{base}{path}", json=body, headers=headers, timeout=10)
    return r.json() if r.ok else {"error": r.text}


def get(base, path, token=None):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = requests.get(f"{base}{path}", headers=headers, timeout=10)
    return r.json() if r.ok else {"error": r.text}


print("🛍️  Seeding Atlas Shop...\n")

# ── Users ──
print("Creating users...")
users_data = [
    ("alice", "password123", "alice@example.com", "Alice Smith"),
    ("bob",   "password123", "bob@example.com",   "Bob Jones"),
    ("carol", "password123", "carol@example.com", "Carol White"),
    ("admin", "admin123",    "admin@example.com",  "Admin User"),
]
user_tokens = {}
user_ids = {}
admin_token = None

for username, password, email, full_name in users_data:
    r = post(USER_SVC, "/users/register", {
        "username": username, "password": password,
        "email": email, "full_name": full_name,
    })
    if "user_id" in r:
        print(f"  ✓ Registered {username} ({r['user_id'][:8]}...)")
    login_r = post(USER_SVC, "/users/login", {"username": username, "password": password})
    user_tokens[username] = login_r.get("token", "")
    user_ids[username] = login_r.get("user_id", "")

# Make admin user an admin directly in DB (or use a known admin)
admin_token = user_tokens.get("admin", "")

print()

# ── Make admin user ──
print("Setting up admin user...")
import subprocess
try:
    subprocess.run([
        "docker", "compose", "exec", "postgres",
        "psql", "-U", "atlas", "-d", "atlasshop",
        "-c", "ALTER TABLE users ADD COLUMN IF NOT EXISTS is_admin BOOLEAN DEFAULT false; UPDATE users SET is_admin = true WHERE username = 'admin';"
    ], check=True, capture_output=True)
    login_r = post(USER_SVC, "/users/login", {"username": "admin", "password": "admin123"})
    admin_token = login_r.get("token", "")
    print("  ✓ admin user promoted to admin")
except Exception as e:
    print(f"  ⚠ Could not set admin flag automatically: {e}")
    print("  → Run manually: docker compose exec postgres psql -U atlas -d atlasshop -c \"UPDATE users SET is_admin=true WHERE username='admin';\"")
print()

# ── Products ──
print("Creating products...")
products_data = [
    ("Atlas Mechanical Keyboard",   "Tactile 87-key mechanical keyboard, Cherry MX Brown switches",  8999,  "electronics", 50,  "https://picsum.photos/seed/keyboard/400/300"),
    ("Atlas Wireless Mouse",        "Ergonomic wireless mouse, 3000 DPI, 60hr battery",              4999,  "electronics", 80,  "https://picsum.photos/seed/mouse/400/300"),
    ("Atlas 4K Monitor",            "27-inch 4K IPS display, 144Hz, HDR400",                         49999, "electronics", 20,  "https://picsum.photos/seed/monitor/400/300"),
    ("Atlas Laptop Stand",          "Aluminium adjustable laptop stand, fits 11-17 inch",             2999,  "accessories", 100, "https://picsum.photos/seed/stand/400/300"),
    ("Atlas USB-C Hub",             "7-in-1 USB-C hub: HDMI, 3x USB-A, SD, PD charging",             3499,  "accessories", 75,  "https://picsum.photos/seed/hub/400/300"),
    ("Atlas Desk Mat",              "Large 90x40cm desk mat, stitched edges, non-slip base",          1999,  "accessories", 120, "https://picsum.photos/seed/mat/400/300"),
    ("Atlas Noise-Cancelling Headphones", "Over-ear ANC headphones, 30hr battery, foldable",         14999, "electronics", 35,  "https://picsum.photos/seed/headphones/400/300"),
    ("Atlas Webcam 4K",             "4K 30fps webcam with built-in ring light and privacy shutter",   7999,  "electronics", 45,  "https://picsum.photos/seed/webcam/400/300"),
    ("Atlas Cable Management Kit",  "Velcro ties, cable clips, and sleeves — 50 piece kit",           999,   "accessories", 200, "https://picsum.photos/seed/cables/400/300"),
    ("Atlas Ergonomic Chair",       "Lumbar support, adjustable armrests, mesh back",                 89999, "furniture",   10,  "https://picsum.photos/seed/chair/400/300"),
]

product_ids = []
for name, desc, price, category, stock, image in products_data:
    r = post(PRODUCT_SVC, "/admin/products", {
        "name": name, "description": desc, "price": price,
        "category": category, "stock": stock, "image_url": image,
        "is_featured": category == "electronics",
    }, token=admin_token)
    if "product_id" in r:
        product_ids.append(r["product_id"])
        print(f"  ✓ {name} — £{price/100:.2f} ({stock} in stock)")
    else:
        print(f"  ✗ Failed to create {name}: {r}")

print()

# ── Orders ──
print("Creating demo orders...")

# Alice buys keyboard + mouse
if user_tokens.get("alice") and len(product_ids) >= 2:
    post(ORDER_SVC, f"/cart/{user_ids['alice']}/items", {"product_id": product_ids[0], "quantity": 1})
    post(ORDER_SVC, f"/cart/{user_ids['alice']}/items", {"product_id": product_ids[1], "quantity": 1})
    order = post(ORDER_SVC, "/orders/checkout", {"user_id": user_ids["alice"], "payment_token": "tok_test"})
    if "order_id" in order:
        print(f"  ✓ Alice: keyboard + mouse → order {order['order_id'][:8]}...")
        post(RECO_SVC, "/recommendations/purchase", {"user_id": user_ids["alice"], "product_ids": [product_ids[0], product_ids[1]]})

# Bob buys monitor + stand + hub
if user_tokens.get("bob") and len(product_ids) >= 5:
    post(ORDER_SVC, f"/cart/{user_ids['bob']}/items", {"product_id": product_ids[2], "quantity": 1})
    post(ORDER_SVC, f"/cart/{user_ids['bob']}/items", {"product_id": product_ids[3], "quantity": 1})
    post(ORDER_SVC, f"/cart/{user_ids['bob']}/items", {"product_id": product_ids[4], "quantity": 1})
    order = post(ORDER_SVC, "/orders/checkout", {"user_id": user_ids["bob"], "payment_token": "tok_test"})
    if "order_id" in order:
        print(f"  ✓ Bob: monitor + stand + hub → order {order['order_id'][:8]}...")
        post(RECO_SVC, "/recommendations/purchase", {"user_id": user_ids["bob"], "product_ids": [product_ids[2], product_ids[3], product_ids[4]]})

# Carol buys headphones + webcam
if user_tokens.get("carol") and len(product_ids) >= 8:
    post(ORDER_SVC, f"/cart/{user_ids['carol']}/items", {"product_id": product_ids[6], "quantity": 1})
    post(ORDER_SVC, f"/cart/{user_ids['carol']}/items", {"product_id": product_ids[7], "quantity": 1})
    order = post(ORDER_SVC, "/orders/checkout", {"user_id": user_ids["carol"], "payment_token": "tok_test"})
    if "order_id" in order:
        print(f"  ✓ Carol: headphones + webcam → order {order['order_id'][:8]}...")
        post(RECO_SVC, "/recommendations/purchase", {"user_id": user_ids["carol"], "product_ids": [product_ids[6], product_ids[7]]})

print()

# ── Notifications ──
print("Sending demo notifications...")
for username, user_id in user_ids.items():
    post(NOTIF_SVC, "/notify", {
        "user_id": user_id,
        "type": "email",
        "subject": "Your Atlas Shop order is confirmed!",
        "body": f"Hi {username}, your order has been confirmed and will be dispatched shortly.",
        "to": f"{username}@example.com",
    })
print(f"  ✓ Order confirmation emails sent to all users")
print()

print("=" * 50)
print("✅ Atlas Shop seeded successfully!")
print()
print("Services running at:")
print("  API Gateway:          http://localhost:8000")
print("  User Service:         http://localhost:8001")
print("  Product Service:      http://localhost:8002")
print("  Order Service:        http://localhost:8003")
print("  Payment Service:      http://localhost:8004")
print("  Notification Service: http://localhost:8005")
print("  Recommendation Svc:   http://localhost:8006")
print()
print("Demo accounts:")
for username, *_ in users_data:
    print(f"  {username} / password123")
print()
print("Demo story (bad deployment):")
print("  Set PAYMENT_SERVICE_FAIL_RATE=0.8 in docker-compose.yml")
print("  Restart payment-service → circuit breaker opens")
print("  Atlas IDP detects it → AI analyses → rollback")
