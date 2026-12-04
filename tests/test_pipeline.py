"""End-to-end tests in dry-run mode with the mock model. Run: pytest -q"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.update(LLM_PROVIDER="mock", DRY_RUN="1", DISABLE_IMAP="1")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from leadresponder.app import app  # noqa: E402
from leadresponder.config import ClientConfig, load_all_clients  # noqa: E402
from leadresponder.imap_poller import parse_email, start_pollers  # noqa: E402
from leadresponder.llm import build_system_prompt, parse_json  # noqa: E402
from leadresponder.models import Triage  # noqa: E402
from scripts.send_test_leads import TEST_LEADS  # noqa: E402

client = TestClient(app)
URL = "/lead/northside"
KEY = {"key": "change-me-northside", "wait": 1}


def post(lead: dict, **extra):
    return client.post(URL, params={**KEY, **extra}, json={**lead, "email": "c@example.com"})


def test_health():
    assert client.get("/health").json()["ok"] is True


def test_five_demo_leads():
    results = [post(lead).json() for lead in TEST_LEADS]
    emergency, quote, existing, spam, spanish = results

    assert emergency["category"] == "emergency" and emergency["urgency"] == 3
    assert "call" in emergency["reply_text"].lower()
    assert quote["category"] == "quote" and "$" not in quote["reply_text"]
    assert existing["category"] == "existing_customer"
    assert spam["category"] == "spam" and spam["action"] == "ignored_spam" and not spam["reply_text"]
    assert spanish["language"] == "es" and spanish["reply_text"].startswith("Hola")
    for r in results:
        assert r["errors"] == []
        assert r["response_seconds"] < 60
    assert all(r["action"] == "replied" for r in (emergency, quote, existing, spanish))


def test_bad_key_and_unknown_client():
    assert client.post(URL, params={"key": "nope"}, json={"message": "hi"}).status_code == 403
    assert client.post("/lead/../etc", json={"message": "hi"}).status_code == 404
    assert client.post("/lead/nobody", json={"message": "hi"}).status_code == 404


def test_form_encoded_with_plugin_field_names():
    r = client.post(URL, params=KEY, data={"your-name": "Ann Lee", "your-email": "ann@example.com",
                                           "your-message": "Need a quote for a new AC install"})
    assert r.status_code == 200 and r.json()["category"] == "quote"


def test_message_required():
    assert client.post(URL, params=KEY, json={"name": "x"}).status_code == 422


def test_background_mode_accepts_immediately():
    r = client.post(URL, params={"key": "change-me-northside"}, json={"message": "Is my unit under warranty?"})
    assert r.json()["accepted"] is True


def test_parse_json_handles_fences_and_chatter():
    assert parse_json('```json\n{"category": "quote"}\n```')["category"] == "quote"
    assert parse_json('Sure! {"category": "spam"} hope that helps')["category"] == "spam"


def test_triage_sanitizes_model_output():
    t = Triage.from_dict({"category": "WEIRD", "urgency": "9"})
    assert t.category == "other" and t.urgency == 3


def test_app_starts_with_the_demo_config(monkeypatch):
    # Run the real startup hook, IMAP check included: the demo client has IMAP off.
    monkeypatch.delenv("DISABLE_IMAP")
    with TestClient(app) as started:
        assert started.get("/health").json()["dry_run"] is True
    assert start_pollers(load_all_clients()) == []


def test_email_intake_is_not_in_the_demo():
    with pytest.raises(NotImplementedError, match="production version"):
        parse_email("northside", b"Subject: hi\r\n\r\nNo heat since this morning!")
    imap_client = ClientConfig(client_id="inbox", raw={"imap": {"enabled": True}})
    with pytest.raises(NotImplementedError, match="production version"):
        start_pollers([imap_client])


def test_system_prompt_uses_client_facts():
    northside = next(c for c in load_all_clients() if c.client_id == "northside")
    prompt = build_system_prompt(northside)
    assert "Northside Heating & Air" in prompt and "(555) 010-0000" in prompt
    assert "{" not in prompt.split("Return one JSON object")[0]
