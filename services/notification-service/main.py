"""
Notification Service — real email via Resend API
"""
from __future__ import annotations
import os, time, uuid
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv()

RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
FROM_EMAIL = os.getenv("FROM_EMAIL", "Atlas Shop <onboarding@resend.dev>")


def _send_email(to: str, subject: str, html: str) -> dict:
    """Call Resend API. Returns {status, error}."""
    if not RESEND_API_KEY:
        return {"status": "skipped", "error": "RESEND_API_KEY not set"}
    if not to:
        return {"status": "skipped", "error": "no recipient"}

    import httpx
    try:
        r = httpx.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {RESEND_API_KEY}",
                "Content-Type": "application/json",
            },
            json={"from": FROM_EMAIL, "to": [to], "subject": subject, "html": html},
            verify=False,
            timeout=10.0,
        )
        if r.status_code in (200, 201):
            print(f"Email delivered to {to}: {r.text}")
            return {"status": "delivered", "error": None}
        else:
            print(f"Email failed to {to}: {r.status_code} {r.text}")
            return {"status": f"failed:{r.status_code}", "error": r.text}
    except Exception as e:
        print(f"Email exception to {to}: {e}")
        return {"status": "error", "error": str(e)}


app = FastAPI(title="notification-service", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

_sent: list[dict] = []
MAX_HISTORY = 1000


class NotifyRequest(BaseModel):
    user_id: str
    type: str
    subject: str = ""
    body: str
    to: str = ""


class OrderConfirmRequest(BaseModel):
    user_id: str
    to: str
    username: str
    order_id: str
    items: list[dict]
    total: float


@app.post("/notify", status_code=202)
def notify(req: NotifyRequest):
    result = {"status": "queued", "error": None}
    if req.type == "email" and req.to:
        result = _send_email(req.to, req.subject, f"<p>{req.body}</p>")

    record = {
        "notification_id": str(uuid.uuid4()),
        "user_id": req.user_id,
        "type": req.type,
        "subject": req.subject,
        "to": req.to,
        "status": result["status"],
        "error": result["error"],
        "created_at": time.time(),
    }
    _sent.append(record)
    if len(_sent) > MAX_HISTORY:
        _sent.pop(0)
    return {"notification_id": record["notification_id"], "status": result["status"], "error": result["error"]}


@app.post("/notify/order-confirmation", status_code=202)
def order_confirmation(req: OrderConfirmRequest):
    items_html = "".join(
        f"<tr>"
        f"<td style='padding:8px 0;border-bottom:1px solid #f0f0f0'>{i['name']}</td>"
        f"<td style='padding:8px 0;border-bottom:1px solid #f0f0f0;text-align:center'>×{i['quantity']}</td>"
        f"<td style='padding:8px 0;border-bottom:1px solid #f0f0f0;text-align:right'>£{i['price']/100:.2f}</td>"
        f"</tr>"
        for i in req.items
    )
    total_pence = req.total
    delivery = 0 if total_pence >= 5000 else 499
    grand_total = total_pence + delivery

    html = f"""
    <!DOCTYPE html>
    <html>
    <body style="margin:0;padding:0;background:#f5f5f7;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif">
      <div style="max-width:560px;margin:40px auto;background:#fff;border-radius:16px;overflow:hidden;box-shadow:0 2px 20px rgba(0,0,0,0.08)">

        <div style="background:#0071e3;padding:32px;text-align:center">
          <h1 style="color:#fff;font-size:24px;font-weight:700;margin:0;letter-spacing:-0.5px">AtlasShop</h1>
        </div>

        <div style="padding:32px">
          <h2 style="font-size:22px;font-weight:700;margin:0 0 8px;color:#1d1d1f">Your order is confirmed ✓</h2>
          <p style="color:#6e6e73;margin:0 0 24px">Hi {req.username}, thanks for your order.</p>

          <div style="background:#f5f5f7;border-radius:10px;padding:16px 20px;margin-bottom:24px">
            <p style="font-size:12px;text-transform:uppercase;letter-spacing:0.08em;color:#aeaeb2;margin:0 0 4px">Order number</p>
            <p style="font-weight:700;font-family:monospace;font-size:16px;margin:0;color:#1d1d1f">#{req.order_id[:8].upper()}</p>
          </div>

          <table style="width:100%;border-collapse:collapse;margin-bottom:20px">
            <thead>
              <tr>
                <th style="text-align:left;padding-bottom:10px;font-size:11px;color:#aeaeb2;font-weight:600;text-transform:uppercase;letter-spacing:0.06em;border-bottom:2px solid #f0f0f0">Item</th>
                <th style="text-align:center;padding-bottom:10px;font-size:11px;color:#aeaeb2;font-weight:600;text-transform:uppercase;letter-spacing:0.06em;border-bottom:2px solid #f0f0f0">Qty</th>
                <th style="text-align:right;padding-bottom:10px;font-size:11px;color:#aeaeb2;font-weight:600;text-transform:uppercase;letter-spacing:0.06em;border-bottom:2px solid #f0f0f0">Price</th>
              </tr>
            </thead>
            <tbody>{items_html}</tbody>
            <tfoot>
              <tr>
                <td colspan="2" style="padding-top:12px;font-size:13px;color:#6e6e73">Delivery</td>
                <td style="padding-top:12px;font-size:13px;color:#6e6e73;text-align:right">{'Free' if delivery == 0 else '£4.99'}</td>
              </tr>
              <tr>
                <td colspan="2" style="padding-top:8px;font-weight:700;font-size:15px;color:#1d1d1f">Total</td>
                <td style="padding-top:8px;font-weight:700;font-size:15px;color:#1d1d1f;text-align:right">£{grand_total/100:.2f}</td>
              </tr>
            </tfoot>
          </table>

          <p style="color:#6e6e73;font-size:14px;line-height:1.6;margin-bottom:24px">
            We'll send you a shipping update when your order is on its way. Estimated delivery: 3–5 working days.
          </p>

          <div style="text-align:center">
            <a href="http://localhost:5173/orders" style="display:inline-block;background:#0071e3;color:#fff;padding:12px 28px;border-radius:980px;text-decoration:none;font-weight:500;font-size:15px">
              Track your order
            </a>
          </div>
        </div>

        <div style="padding:20px 32px;border-top:1px solid #f0f0f0;text-align:center">
          <p style="color:#aeaeb2;font-size:12px;margin:0">© Atlas Shop · This is a demo store. No real payment was taken.</p>
        </div>
      </div>
    </body>
    </html>
    """

    result = _send_email(
        req.to,
        f"Your Atlas Shop order #{req.order_id[:8].upper()} is confirmed",
        html,
    ) if req.to else {"status": "skipped", "error": "no email provided"}

    record = {
        "notification_id": str(uuid.uuid4()),
        "user_id": req.user_id,
        "type": "email",
        "subject": "Order confirmation",
        "to": req.to,
        "status": result["status"],
        "error": result["error"],
        "created_at": time.time(),
    }
    _sent.append(record)
    if len(_sent) > MAX_HISTORY:
        _sent.pop(0)
    return {"notification_id": record["notification_id"], "status": result["status"], "error": result["error"]}


@app.get("/notify/history/{user_id}")
def history(user_id: str):
    return [n for n in _sent if n["user_id"] == user_id]


@app.get("/notify/test")
def test_email(to: str = ""):
    """
    Diagnostic endpoint — call GET /notify/test?to=your@email.com
    to verify Resend is configured and working.
    """
    if not to:
        return {
            "resend_configured": bool(RESEND_API_KEY),
            "from_email": FROM_EMAIL,
            "key_prefix": RESEND_API_KEY[:8] + "..." if RESEND_API_KEY else "not set",
            "usage": "Add ?to=your@email.com to send a test email",
        }
    result = _send_email(to, "Atlas Shop — test email", "<h1>It works!</h1><p>Your notification service is configured correctly.</p>")
    return {"to": to, **result}


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "notification-service",
        "resend_configured": bool(RESEND_API_KEY),
        "from_email": FROM_EMAIL,
        "sent_count": len(_sent),
    }
