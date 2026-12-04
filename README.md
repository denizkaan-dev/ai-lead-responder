# AI Lead Responder

[![CI](https://github.com/denizkaan-dev/ai-lead-responder/actions/workflows/ci.yml/badge.svg)](https://github.com/denizkaan-dev/ai-lead-responder/actions/workflows/ci.yml)

> **Demo project.** A public, trimmed-down version of a lead-response service for small businesses. The demo company, *Northside Heating & Air*, is fictional.

Answers every inbound lead in under a minute. A website form posts a lead. An LLM triages it (emergency, quote, existing customer or spam) and drafts a reply in the business's voice and the customer's language. Then the service:

- emails the reply from the business's own address over SMTP, or, in **safe mode**, sends the draft to the owner for approval
- logs every lead, spam included, to a Google Sheet with the response time
- alerts the owner on Telegram for urgent leads, or when any step fails

One server handles any number of businesses: each one is a YAML file in `clients/`.

## Demo

<!-- Replace these placeholders with real media (keep the files in docs/media/). -->

> **Video / GIF (placeholder):** a 60-second recording of the five demo leads going through the system.
>
> **Screenshot (placeholder):** the Google Sheet log and a Telegram alert for the urgent lead.

Output of `scripts/send_test_leads.py` in mock and dry-run mode (first lead and the spam lead shown; the full run also covers a quote, an existing customer and a Spanish-language request):

```
=== Jenny Park (0.0s round trip)
category=emergency urgency=3 language=en action=replied
--- reply ---
Hi Jenny,

I'm sorry you're dealing with this. Please call our 24/7 line at (555) 010-0000 right now so we can get a technician moving. If you smell gas or a CO alarm is sounding, leave the house first and call 911 from outside.

This reply was sent automatically so you're not kept waiting. A team member will follow up.

=== Growth Team (0.0s round trip)
category=spam urgency=1 language=en action=ignored_spam
```

In mock mode the replies come from keyword rules and templates, not from a model.

## Architecture

```mermaid
flowchart LR
    F[Website form<br/>JSON or form-encoded] -->|POST /lead/client_id| A[FastAPI app]
    M[Inbox via IMAP<br/>production version only] -.-> P
    A --> P[Pipeline]
    P --> T[LLM triage and reply draft<br/>Anthropic, OpenAI or mock]
    T --> D{Category and mode}
    D -- spam --> L
    D -- safe mode --> O[Draft to owner<br/>on Telegram]
    D -- normal --> R[Reply to customer<br/>by SMTP]
    O --> L[Google Sheet row<br/>every lead, with response time]
    R --> L
    L --> U{Urgent, or<br/>a step failed?}
    U -- yes --> TG[Telegram alert<br/>to owner]
```

Design choices that matter in production:

- **No lead is dropped.** If the model call fails, the lead is still logged and the owner is alerted. Each channel (email, sheet, Telegram) runs in isolation, so one failing channel does not stop the others.
- **Secrets stay out of config.** Client YAML files name an environment variable (`password_env`) instead of holding passwords.
- **Untrusted model output is validated.** Categories and urgency are checked against an allow-list, and JSON is recovered even when the model wraps it in code fences or adds chatter.
- **Webhooks are protected** by a per-client key, and client IDs from the URL are checked so they cannot be used for path tricks.
- **Safe rollout.** `DRY_RUN=1` prints every email, sheet row and Telegram message instead of sending it, and channels with no config keep logging, so you can switch them on one at a time.

## Try it in two minutes (no keys needed)

Requires Python 3.10+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # LLM_PROVIDER=mock, DRY_RUN=1
uvicorn leadresponder.app:app --env-file .env --reload
# in a second terminal:
python scripts/send_test_leads.py
```

`mock` uses keyword rules instead of a model. `DRY_RUN=1` prints emails, sheet rows and Telegram messages to the server log instead of sending them.

Run the tests:

```bash
pip install pytest
python -m pytest -q
```

## Turn on the real pieces, one at a time

| Step | In `.env` / client YAML | How |
| --- | --- | --- |
| Real model | `LLM_PROVIDER=anthropic` or `openai`, `LLM_API_KEY`, `LLM_MODEL` | Use a small, fast model from the provider's current list |
| Real email | `DRY_RUN=0`, `smtp:` block, `SMTP_PASSWORD_<CLIENT>` | Your own domain's mailbox, or Gmail with an app password |
| Sheet log | `GOOGLE_SERVICE_ACCOUNT_FILE`, `sheets.spreadsheet_id` | Create a Google Cloud service account, enable the Sheets API, share the sheet with the service account's email as Editor |
| Telegram | `TELEGRAM_BOT_TOKEN`, `telegram.chat_id` | Create a bot with @BotFather, message it once, read `chat.id` from the bot's `getUpdates` |

Never commit `.env` or the service-account JSON file. Both are in `.gitignore`, and CI fails if a file like that is ever tracked.

To add a business, copy `clients/northside.yaml` to `clients/<client-id>.yaml`, fill in their facts, FAQ and tone examples, set a long random `webhook_key`, and point their form's webhook (server-side) to `https://your-server/lead/<client-id>?key=<webhook_key>`. Common form-plugin field names (`your-name`, `your-email`, `your-message`, ...) are mapped automatically.

## Deploy

```bash
docker build -t lead-responder .
docker run -d --restart unless-stopped --env-file .env -p 8000:8000 \
  -v "$(pwd)/clients:/app/clients" -v "$(pwd)/service-account.json:/app/service-account.json:ro" \
  lead-responder
```

Put it behind HTTPS (for example Caddy as a reverse proxy) before pointing real forms at it.

## This repo vs. the production version

This repository is a showcase. The production version is private.

| | This repo (public demo) | Production version (private) |
| --- | --- | --- |
| Webhook intake (JSON and form-encoded, plugin field names) | Yes | Yes |
| LLM triage and reply draft (Anthropic, OpenAI, mock) | Yes | Yes |
| System prompt | Short, simplified prompt | Full prompt with industry-specific safety rules |
| SMTP replies, Google Sheets log, Telegram alerts, safe mode | Yes | Yes |
| Email intake (IMAP inbox polling) | Stub only: raises `NotImplementedError` | Yes |
| Multi-client YAML config, Docker image, automated tests | Yes | Yes |

The simplified prompt in `leadresponder/llm.py` is fine for trying the pipeline, but it should not answer real customers as-is.

If you want this running for your business, contact me through [Upwork](https://www.upwork.com/freelancers/~01a046d88ffa561df2).

## Status

Demo / prototype.

- **Verified (11 automated tests):** in mock and dry-run mode: webhook intake (JSON and form-encoded), key and client-ID checks, triage and routing of the five demo leads, JSON recovery and output validation, and app startup with the demo config. CI also starts the server and replays the quick start on every push.
- **Included but not exercised by the tests:** the real Anthropic / OpenAI calls, SMTP sending, Google Sheets writes and Telegram messages. They need your own accounts.

## Tech stack

Python, FastAPI, Uvicorn, httpx, PyYAML, gspread (Google Sheets), SMTP (standard library), Telegram Bot API, Anthropic / OpenAI APIs, Docker, pytest, GitHub Actions.

## Project structure

```
leadresponder/
  app.py            # FastAPI: POST /lead/<client_id>, GET /health
  pipeline.py       # triage -> reply or draft -> sheet log -> alert
  llm.py            # prompt, Anthropic / OpenAI calls, JSON recovery, mock provider
  channels.py       # SMTP, Google Sheets, Telegram (all honour DRY_RUN)
  config.py         # settings from env, per-client YAML
  models.py         # Lead and Triage data objects, output validation
  imap_poller.py    # stub: email intake is in the production version
clients/northside.yaml   # fictional demo business
scripts/send_test_leads.py
tests/
```

## License

MIT. See [LICENSE](LICENSE).
