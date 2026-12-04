"""Global settings (from the environment) and per-client configs (from YAML)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

DEFAULT_CLIENTS_DIR = Path(__file__).resolve().parent.parent / "clients"


@dataclass(frozen=True)
class Settings:
    llm_provider: str          # anthropic | openai | mock
    llm_api_key: str
    llm_model: str
    telegram_bot_token: str
    google_service_account_file: str
    dry_run: bool
    clients_dir: Path


def get_settings() -> Settings:
    """Read settings fresh from the environment (so tests and reloads pick up changes)."""
    return Settings(
        llm_provider=os.getenv("LLM_PROVIDER", "mock").strip().lower(),
        llm_api_key=os.getenv("LLM_API_KEY", ""),
        llm_model=os.getenv("LLM_MODEL", ""),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        google_service_account_file=os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", ""),
        dry_run=os.getenv("DRY_RUN", "1") == "1",
        clients_dir=Path(os.getenv("CLIENTS_DIR", str(DEFAULT_CLIENTS_DIR))),
    )


@dataclass
class ClientConfig:
    """One business we answer leads for. Loaded from clients/<id>.yaml."""

    client_id: str
    raw: dict[str, Any] = field(repr=False)

    # --- business facts the AI may use -----------------------------------
    @property
    def business(self) -> dict[str, Any]:
        return self.raw.get("business", {})

    @property
    def name(self) -> str:
        return self.business.get("name", self.client_id)

    @property
    def safe_mode(self) -> bool:
        """If true, replies are drafted and sent to the owner instead of the customer."""
        return bool(self.raw.get("safe_mode", False))

    @property
    def webhook_key(self) -> str:
        return str(self.raw.get("webhook_key", ""))

    # --- channels ---------------------------------------------------------
    def section(self, name: str) -> dict[str, Any]:
        return self.raw.get(name, {}) or {}

    def secret(self, section: str, key: str = "password_env") -> str:
        """Secrets never live in YAML: the YAML names an environment variable instead."""
        env_name = self.section(section).get(key, "")
        return os.getenv(env_name, "") if env_name else ""


def load_client(client_id: str, settings: Settings | None = None) -> ClientConfig | None:
    settings = settings or get_settings()
    if not client_id.replace("-", "").replace("_", "").isalnum():
        return None  # no path tricks via the URL
    path = settings.clients_dir / f"{client_id}.yaml"
    if not path.is_file():
        return None
    with path.open(encoding="utf-8") as fh:
        return ClientConfig(client_id=client_id, raw=yaml.safe_load(fh) or {})


def load_all_clients(settings: Settings | None = None) -> list[ClientConfig]:
    settings = settings or get_settings()
    clients = []
    for path in sorted(settings.clients_dir.glob("*.yaml")):
        client = load_client(path.stem, settings)
        if client:
            clients.append(client)
    return clients
