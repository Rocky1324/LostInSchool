"""Configuration partagée et chargement du fichier .env local."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"


def load_local_env() -> None:
    """Charge les variables d'un éventuel fichier .env sans écraser l'environnement existant."""
    if not ENV_PATH.exists():
        return
    for raw_line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def get_database_url() -> str:
    """Retourne DATABASE_URL si configuré (PostgreSQL), sinon chaîne vide (SQLite WAL)."""
    load_local_env()
    return os.environ.get("DATABASE_URL", "").strip()
