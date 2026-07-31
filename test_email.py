import httpx, urllib3, os
from dotenv import load_dotenv
load_dotenv()
urllib3.disable_warnings()

key = os.getenv('RESEND_API_KEY')
print(f"Key: {key[:15]}...")

r = httpx.post(
    'https://api.resend.com/emails',
    headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'},
    json={
        'from': 'Atlas Shop <onboarding@resend.dev>',
        'to': ['shalemkeys@gmail.com'],
        'subject': 'Atlas Shop — test email',
        'html': '<h1>It works!</h1><p>Your order confirmation emails are working.</p>'
    },
    verify=False,
    timeout=10
)
print(f"Status: {r.status_code}")
print(f"Response: {r.text}")
