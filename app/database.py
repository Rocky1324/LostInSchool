"""Couche base de données unifiée : PostgreSQL (poolé) en production ou SQLite WAL en local."""

from __future__ import annotations

import os
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Sequence

from app.config import get_database_url

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = Path(__file__).resolve().parent / "static"
UPLOAD_DIR = STATIC_DIR / "uploads"

CAMPUS_ZONES = [
    "Cour principale",
    "Bâtiment Primaire",
    "Bâtiment Secondaire",
    "Cafétéria / Cantine",
    "Bibliothèque",
    "Terrain de sport",
    "Laboratoires & Sciences",
    "Salle informatique",
    "Entrée / Portail",
    "Dépôt principal",
]

ITEM_CATEGORIES = [
    "Uniformes & Vêtements",
    "Cahiers & Livres",
    "Gourdes & Boîtes à lunch",
    "Lunettes",
    "Clés & Badges",
    "Électronique & Calculatrices",
    "Sport & Accessoires",
    "Sacs & Trousses",
    "Autres",
]

CUSTODY_LOCATIONS = [
    "Dépôt principal",
    "Secrétariat",
    "Bureau de la Vie Scolaire",
    "Infirmerie",
    "Gardé temporairement par le trouveur",
]

_POOL_LOCK = threading.Lock()
_PG_POOL: Any = None
_PG_POOL_DSN: str = ""


def get_db_backend() -> str:
    """Retourne 'postgres' si DATABASE_URL est défini, sinon 'sqlite'."""
    return "postgres" if get_database_url() else "sqlite"


def get_db_path() -> Path:
    """Retourne le chemin vers la base SQLite locale."""
    env_path = os.environ.get("CATTS_DB_PATH")
    if env_path:
        return Path(env_path)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / "catts_lost_found.db"


def _to_pg_placeholders(sql: str) -> str:
    """Convertit les marqueurs '?' en '%s' hors chaînes SQL entre apostrophes."""
    out: list[str] = []
    in_quote = False
    i = 0
    while i < len(sql):
        ch = sql[i]
        if ch == "'":
            out.append(ch)
            if in_quote and i + 1 < len(sql) and sql[i + 1] == "'":
                out.append("'")
                i += 1
            else:
                in_quote = not in_quote
        elif ch == "?" and not in_quote:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


class DbConnection:
    """Façade commune pour exécuter des requêtes sur PostgreSQL ou SQLite."""

    def __init__(self, raw_conn: Any, backend: str) -> None:
        self._conn = raw_conn
        self.backend = backend

    def execute(self, sql: str, params: Sequence[Any] = ()) -> Any:
        if self.backend == "postgres":
            from psycopg2.extras import RealDictCursor

            cur = self._conn.cursor(cursor_factory=RealDictCursor)
            cur.execute(_to_pg_placeholders(sql), tuple(params))
            return cur
        return self._conn.execute(sql, tuple(params))

    def insert_returning_id(self, sql: str, params: Sequence[Any] = ()) -> int:
        if self.backend == "postgres":
            cur = self.execute(f"{sql.rstrip()} RETURNING id", params)
            row = cur.fetchone()
            return int(row["id"])
        cur = self.execute(sql, params)
        return int(cur.lastrowid)


def _get_pg_pool(dsn: str) -> Any:
    global _PG_POOL, _PG_POOL_DSN
    with _POOL_LOCK:
        if _PG_POOL is not None and _PG_POOL_DSN == dsn:
            return _PG_POOL
        if _PG_POOL is not None:
            _PG_POOL.closeall()
        from psycopg2.pool import ThreadedConnectionPool

        _PG_POOL = ThreadedConnectionPool(minconn=1, maxconn=10, dsn=dsn)
        _PG_POOL_DSN = dsn
        return _PG_POOL


@contextmanager
def get_connection() -> Iterator[DbConnection]:
    """Fournit une connexion transactionnelle (PostgreSQL poolé ou SQLite WAL)."""
    dsn = get_database_url()
    if dsn:
        pool = _get_pg_pool(dsn)
        raw = pool.getconn()
        db = DbConnection(raw, "postgres")
        try:
            yield db
            raw.commit()
        except Exception:
            raw.rollback()
            raise
        finally:
            pool.putconn(raw)
        return

    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    raw = sqlite3.connect(str(db_path), check_same_thread=False)
    raw.row_factory = sqlite3.Row
    raw.execute("PRAGMA foreign_keys = ON;")
    raw.execute("PRAGMA journal_mode = WAL;")
    raw.execute("PRAGMA synchronous = NORMAL;")
    raw.execute("PRAGMA busy_timeout = 5000;")
    raw.execute("PRAGMA temp_store = MEMORY;")
    db = DbConnection(raw, "sqlite")
    try:
        yield db
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()


def now_iso() -> str:
    """Retourne l'horodatage UTC ISO-8601 courant."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


_PUBLIC_ID_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def generate_public_id(length: int = 12) -> str:
    """Génère un identifiant public aléatoire non devinable pour les URLs."""
    return "".join(secrets.choice(_PUBLIC_ID_ALPHABET) for _ in range(length))


def _backfill_public_ids(conn: DbConnection) -> None:
    rows = conn.execute(
        "SELECT id FROM items WHERE public_id IS NULL OR public_id = ''"
    ).fetchall()
    for row in rows:
        item_id = int(row["id"] if isinstance(row, dict) else row[0])
        conn.execute(
            "UPDATE items SET public_id = ? WHERE id = ?",
            (generate_public_id(), item_id),
        )


def _init_schema_postgres(conn: DbConnection) -> None:
    statements = [
        """
        CREATE TABLE IF NOT EXISTS items (
            id SERIAL PRIMARY KEY,
            public_id TEXT UNIQUE,
            report_type TEXT NOT NULL DEFAULT 'found' CHECK(report_type IN ('found', 'lost')),
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            zone TEXT NOT NULL,
            location_detail TEXT NOT NULL DEFAULT '',
            map_x DOUBLE PRECISION,
            map_y DOUBLE PRECISION,
            custody_location TEXT NOT NULL DEFAULT 'Dépôt principal',
            secret_detail TEXT NOT NULL DEFAULT '',
            photo_url TEXT NOT NULL DEFAULT '',
            reporter_name TEXT NOT NULL DEFAULT '',
            reporter_role TEXT NOT NULL DEFAULT 'Responsable dépôt',
            status TEXT NOT NULL DEFAULT 'available'
                CHECK(status IN ('pending_review', 'available', 'claimed', 'returned', 'searching', 'resolved')),
            returned_to TEXT NOT NULL DEFAULT '',
            returned_at TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS claims (
            id SERIAL PRIMARY KEY,
            item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            claim_code TEXT NOT NULL UNIQUE,
            claimant_name TEXT NOT NULL,
            claimant_class TEXT NOT NULL,
            claimant_contact TEXT NOT NULL DEFAULT '',
            proof_description TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK(status IN ('pending', 'approved', 'rejected', 'completed')),
            email_status TEXT NOT NULL DEFAULT 'pending',
            admin_note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
        "ALTER TABLE items ADD COLUMN IF NOT EXISTS public_id TEXT",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_items_public_id ON items(public_id)",
        "CREATE INDEX IF NOT EXISTS idx_items_status ON items(status)",
        "CREATE INDEX IF NOT EXISTS idx_items_zone ON items(zone)",
        "CREATE INDEX IF NOT EXISTS idx_items_category ON items(category)",
        "CREATE INDEX IF NOT EXISTS idx_claims_item ON claims(item_id)",
    ]
    for stmt in statements:
        conn.execute(stmt)
    _backfill_public_ids(conn)


def _init_schema_sqlite(conn: DbConnection) -> None:
    conn._conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            public_id TEXT UNIQUE,
            report_type TEXT NOT NULL DEFAULT 'found' CHECK(report_type IN ('found', 'lost')),
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            zone TEXT NOT NULL,
            location_detail TEXT NOT NULL DEFAULT '',
            map_x REAL,
            map_y REAL,
            custody_location TEXT NOT NULL DEFAULT 'Dépôt principal',
            secret_detail TEXT NOT NULL DEFAULT '',
            photo_url TEXT NOT NULL DEFAULT '',
            reporter_name TEXT NOT NULL DEFAULT '',
            reporter_role TEXT NOT NULL DEFAULT 'Responsable dépôt',
            status TEXT NOT NULL DEFAULT 'available'
                CHECK(status IN ('pending_review', 'available', 'claimed', 'returned', 'searching', 'resolved')),
            returned_to TEXT NOT NULL DEFAULT '',
            returned_at TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS claims (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            claim_code TEXT NOT NULL UNIQUE,
            claimant_name TEXT NOT NULL,
            claimant_class TEXT NOT NULL,
            claimant_contact TEXT NOT NULL DEFAULT '',
            proof_description TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK(status IN ('pending', 'approved', 'rejected', 'completed')),
            email_status TEXT NOT NULL DEFAULT 'pending',
            admin_note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_items_status ON items(status);
        CREATE INDEX IF NOT EXISTS idx_items_zone ON items(zone);
        CREATE INDEX IF NOT EXISTS idx_items_category ON items(category);
        CREATE INDEX IF NOT EXISTS idx_claims_item ON claims(item_id);
        """
    )
    item_cols = {row[1] for row in conn.execute("PRAGMA table_info(items)").fetchall()}
    if "public_id" not in item_cols:
        conn.execute("ALTER TABLE items ADD COLUMN public_id TEXT")
    _backfill_public_ids(conn)
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_items_public_id ON items(public_id)")

    claim_cols = {row[1] for row in conn.execute("PRAGMA table_info(claims)").fetchall()}
    if "email_status" not in claim_cols:
        conn.execute("ALTER TABLE claims ADD COLUMN email_status TEXT NOT NULL DEFAULT 'pending'")


def init_db() -> None:
    """Initialise les tables et les index de la base de données (vide par défaut)."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    with get_connection() as conn:
        if conn.backend == "postgres":
            _init_schema_postgres(conn)
        else:
            _init_schema_sqlite(conn)
