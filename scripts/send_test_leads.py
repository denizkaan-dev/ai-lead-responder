"""Send the 5 demo inquiries to a running server and print what happened.

    python scripts/send_test_leads.py                      # localhost, northside
    python scripts/send_test_leads.py --base https://your-server --key change-me-northside
    python scripts/send_test_leads.py --to you@yourmail.com  # get the real replies in your inbox
"""
from __future__ import annotations

import argparse
import time

import httpx

TEST_LEADS = [
    {"name": "Jenny Park", "phone": "555-0142",
     "message": "Our furnace stopped working tonight and it's 18 degrees outside. "
                "We have two little kids. Can someone come out? 412 Maple St."},
    {"name": "Mark Ellis",
     "message": "Looking to replace our 20-year-old furnace this winter. 2,000 sq ft house. "
                "What would that cost roughly?"},
    {"name": "Dave Ruiz",
     "message": "You did our tune-up in October and I think I was double charged on the invoice. "
                "Can someone check?"},
    {"name": "Growth Team",
     "message": "Hi! We help HVAC companies rank #1 on Google. Can I send you a proposal?"},
    {"name": "Carlos Mendoza", "phone": "555-0199",
     "message": "Hola, la calefacción hace un ruido muy fuerte y no calienta bien. "
                "¿Pueden venir esta semana?"},
]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://localhost:8000")
    p.add_argument("--client", default="northside")
    p.add_argument("--key", default="change-me-northside")
    p.add_argument("--to", default="demo-customer@example.com",
                   help="email address the replies go to (use your own for the video)")
    args = p.parse_args()

    url = f"{args.base}/lead/{args.client}"
    for lead in TEST_LEADS:
        payload = {**lead, "email": args.to}
        started = time.time()
        r = httpx.post(url, params={"key": args.key, "wait": 1}, json=payload, timeout=60)
        r.raise_for_status()
        res = r.json()
        print(f"\n=== {lead['name']} ({time.time() - started:.1f}s round trip)")
        print(f"category={res['category']} urgency={res['urgency']} "
              f"language={res['language']} action={res['action']}")
        if res.get("reply_text"):
            print("--- reply ---\n" + res["reply_text"])
        if res.get("errors"):
            print("ERRORS:", res["errors"])


if __name__ == "__main__":
    main()
