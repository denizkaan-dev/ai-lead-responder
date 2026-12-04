"""HTTP entry point.

POST /lead/<client_id>?key=<webhook_key>     JSON or form-encoded
     add &wait=1 to process inline and get the result back (handy for testing)
GET  /health
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from .config import get_settings, load_all_clients, load_client
from .imap_poller import start_pollers
from .models import Lead
from .pipeline import process_lead

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

# Common field names used by form plugins (WPForms, Contact Form 7, Webflow, etc.)
FIELD_ALIASES = {
    "name": ("name", "full_name", "fullname", "your-name", "first_name"),
    "email": ("email", "e-mail", "your-email", "email_address"),
    "phone": ("phone", "tel", "telephone", "your-phone", "phone_number"),
    "message": ("message", "your-message", "comments", "comment", "details", "inquiry", "body"),
}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if os.getenv("DISABLE_IMAP") != "1":
        start_pollers(load_all_clients())
    yield


app = FastAPI(title="Lead Responder", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    s = get_settings()
    return {"ok": True, "provider": s.llm_provider, "dry_run": s.dry_run}


@app.post("/lead/{client_id}")
async def receive_lead(client_id: str, request: Request, background: BackgroundTasks,
                       key: str = "", wait: int = 0):
    settings = get_settings()
    client = load_client(client_id, settings)
    if client is None:
        raise HTTPException(404, "unknown client")
    if client.webhook_key and key != client.webhook_key:
        raise HTTPException(403, "bad key")

    if "application/json" in request.headers.get("content-type", ""):
        data = await request.json()
    else:
        data = dict(await request.form())
    fields = _normalize(data)
    if not fields["message"]:
        raise HTTPException(422, "message is required")

    lead = Lead(client_id=client_id, message=fields["message"], name=fields["name"],
                email=fields["email"], phone=fields["phone"], source="webhook")

    if wait:
        return await run_in_threadpool(process_lead, client, lead, settings)
    background.add_task(process_lead, client, lead, settings)
    return {"accepted": True, "lead_id": lead.lead_id}


def _normalize(data: dict) -> dict:
    lower = {str(k).strip().lower(): v for k, v in data.items()}
    out = {}
    for field, aliases in FIELD_ALIASES.items():
        out[field] = next((str(lower[a]).strip() for a in aliases if lower.get(a)), "")
    return out
