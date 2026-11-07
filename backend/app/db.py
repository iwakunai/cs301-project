"""Local SQL adapter. PostgreSQL in Compose; SQLite for portable development/tests.

With APP_ENV=aws, tx() yields app.db_dataapi.DataApiConnection over an explicit
Aurora Data API transaction instead; schema changes then come from versioned
backend/migrations, never initialize().
"""
import os
import sqlite3
import atexit
import threading
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_pool = None
_pool_url = None
_pool_lock = threading.Lock()


def close_pool():
    global _pool, _pool_url
    with _pool_lock:
        if _pool:_pool.close()
        _pool = _pool_url = None


atexit.register(close_pool)


def postgres_pool(url):
    global _pool, _pool_url
    from psycopg_pool import ConnectionPool
    from psycopg.rows import dict_row
    with _pool_lock:
        if _pool is None or _pool_url != url:
            if _pool:_pool.close()
            _pool = ConnectionPool(url, min_size=2, max_size=int(os.getenv("PG_POOL_SIZE","16")),
                                   timeout=10, kwargs={"row_factory":dict_row}, open=True)
            _pool_url = url
        return _pool


class Connection:
    def __init__(self, raw, postgres=False):
        self.raw, self.postgres = raw, postgres

    def execute(self, sql, parameters=()):
        return self.raw.execute(sql.replace("?", "%s") if self.postgres else sql, parameters)


@contextmanager
def tx():
    if os.getenv("APP_ENV", "local") == "aws":
        # Aurora Data API; app.runtime refuses DATABASE_URL/SQLITE_PATH on cloud.
        from . import db_dataapi
        with db_dataapi.api().transaction() as t:
            yield db_dataapi.DataApiConnection(t)
        return
    url = os.getenv("DATABASE_URL", "")
    if url.startswith("postgres"):
        # Local direct SQL only. Data API has its own transaction adapter;
        # this pool is not RDS Proxy or proof of Aurora connection capacity.
        with postgres_pool(url).connection() as raw:
            yield Connection(raw, True)
        return
    else:
        path = Path(os.getenv("SQLITE_PATH", str(ROOT / ".local" / "crm.db")))
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = sqlite3.connect(path, timeout=15)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA journal_mode=WAL")
        raw.execute("PRAGMA foreign_keys=ON")
        raw.execute("BEGIN IMMEDIATE")
        conn = Connection(raw)
    try:
        yield conn
        raw.commit()
    except BaseException:
        raw.rollback()
        raise
    finally:
        raw.close()


def initialize():
    with tx() as c:
        if c.postgres:
            c.execute("SELECT pg_advisory_xact_lock(30120261017)")
        for sql in SCHEMA:
            c.execute(sql)
        action = "(data::jsonb->>'action')" if c.postgres else "(json_extract(data,'$.action'))"
        c.execute(f"CREATE INDEX IF NOT EXISTS audit_events_action_actor ON audit_events({action}, actor_id, timestamp)")
        migrate_auth(c)
        migrate_revision_context(c)


def _columns(c, table):
    if c.postgres:
        return {r["column_name"] for r in c.execute("SELECT column_name FROM information_schema.columns WHERE table_schema=current_schema() AND table_name=?", (table,)).fetchall()}
    return {r["name"] for r in c.execute(f"PRAGMA table_info({table})").fetchall()}


def migrate_revision_context(c):
    """Existing local volumes: the audit context columns that cloud migration 0007 adds."""
    present = _columns(c, "revision_context")
    for name in ("action", "request_id", "ip_address", "ip_source"):
        if name not in present:
            c.execute(f"ALTER TABLE revision_context ADD COLUMN {name} TEXT")


def migrate_auth(c):
    """Forward migration for existing local volumes; never reset domain data."""
    if c.execute("SELECT version FROM schema_version WHERE version=2").fetchone():
        return
    additions = {
        "credentials": [("security_version", "BIGINT NOT NULL DEFAULT 1"), ("mfa_enrolled", "INTEGER NOT NULL DEFAULT 1")],
        "sessions": [("public_id", "TEXT"), ("created_at", "BIGINT NOT NULL DEFAULT 0"),
                     ("last_activity", "BIGINT NOT NULL DEFAULT 0"), ("mfa_at", "BIGINT NOT NULL DEFAULT 0")],
    }
    for table, columns in additions.items():
        if c.postgres:
            present = {r["column_name"] for r in c.execute("SELECT column_name FROM information_schema.columns WHERE table_schema=current_schema() AND table_name=?", (table,)).fetchall()}
        else:
            present = {r["name"] for r in c.execute(f"PRAGMA table_info({table})").fetchall()}
        for name, definition in columns:
            if name not in present:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
    # Existing sessions remain bounded by their original absolute expiry. Their
    # idle clock starts at upgrade; old sessions must reauthenticate for changes.
    import time
    import uuid
    c.execute("UPDATE sessions SET created_at=expires_at-3600,last_activity=? WHERE created_at=0", (int(time.time()),))
    for row in c.execute("SELECT digest FROM sessions WHERE public_id IS NULL").fetchall():
        c.execute("UPDATE sessions SET public_id=? WHERE digest=?", (uuid.uuid4().hex,row["digest"]))
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS sessions_public_id ON sessions(public_id)")
    c.execute("CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id,expires_at)")
    c.execute("INSERT INTO schema_version(version) VALUES(2)")


SCHEMA = [
    """CREATE TABLE IF NOT EXISTS password_resets (
        id TEXT PRIMARY KEY, user_id TEXT NOT NULL, token_digest TEXT NOT NULL UNIQUE,
        expires_at BIGINT NOT NULL, used_at BIGINT, created_at TEXT NOT NULL)""",
    "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY)",
    "INSERT INTO schema_version(version) VALUES (1) ON CONFLICT DO NOTHING",
    """CREATE TABLE IF NOT EXISTS records (
        kind TEXT NOT NULL, id TEXT NOT NULL, client_id TEXT, owner_id TEXT,
        version INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(kind,id))""",
    "CREATE INDEX IF NOT EXISTS records_scope ON records(kind,client_id,owner_id)",
    "CREATE TABLE IF NOT EXISTS client_identities (id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, phone TEXT NOT NULL UNIQUE)",
    """CREATE TABLE IF NOT EXISTS revisions (
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, entity_id TEXT NOT NULL,
        actor_id TEXT, created_at TEXT NOT NULL, before_data TEXT, after_data TEXT NOT NULL)""",
    "CREATE TABLE IF NOT EXISTS revision_context (id TEXT PRIMARY KEY, actor_data TEXT NOT NULL, action TEXT, request_id TEXT, ip_address TEXT, ip_source TEXT)",
    "CREATE TABLE IF NOT EXISTS execution_results (id TEXT PRIMARY KEY, result TEXT NOT NULL)",
    """CREATE TABLE IF NOT EXISTS credentials (
        user_id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL, totp_secret TEXT NOT NULL, last_totp_step BIGINT NOT NULL DEFAULT -1)""",
    """CREATE TABLE IF NOT EXISTS sessions (
        digest TEXT PRIMARY KEY, user_id TEXT NOT NULL, csrf TEXT NOT NULL, expires_at BIGINT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS login_attempts (
        id TEXT PRIMARY KEY, attempts INTEGER NOT NULL, locked_until BIGINT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS auth_state (
        id TEXT PRIMARY KEY, state TEXT NOT NULL, updated_at BIGINT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS auth_challenges (
        digest TEXT PRIMARY KEY, user_id TEXT NOT NULL, security_version BIGINT NOT NULL,
        purpose TEXT NOT NULL, expires_at BIGINT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
        consumed_at BIGINT, setup_secret TEXT)""",
    "CREATE INDEX IF NOT EXISTS auth_challenges_user ON auth_challenges(user_id)",
    """CREATE TABLE IF NOT EXISTS auth_mfa_setup (
        session_digest TEXT PRIMARY KEY, user_id TEXT NOT NULL, security_version BIGINT NOT NULL,
        secret TEXT NOT NULL, expires_at BIGINT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS auth_recovery_codes (
        digest TEXT PRIMARY KEY, user_id TEXT NOT NULL, used_at BIGINT)""",
    "CREATE INDEX IF NOT EXISTS auth_recovery_user ON auth_recovery_codes(user_id)",
    """CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, client_id TEXT, payload TEXT NOT NULL,
        status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
        available_at BIGINT NOT NULL, lease_until BIGINT, result TEXT, error TEXT,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS jobs_ready ON jobs(status,available_at,lease_until)",
    """CREATE TABLE IF NOT EXISTS outbox (
        id TEXT PRIMARY KEY, job_id TEXT NOT NULL UNIQUE, status TEXT NOT NULL,
        created_at TEXT NOT NULL, published_at TEXT)""",
    """CREATE TABLE IF NOT EXISTS audit_events (
        id TEXT PRIMARY KEY, data TEXT NOT NULL, timestamp TEXT NOT NULL,
        actor_id TEXT NOT NULL, entity_id TEXT NOT NULL, outcome TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS audit_events_recent ON audit_events(timestamp DESC, id DESC)",
    "CREATE INDEX IF NOT EXISTS audit_events_actor ON audit_events(actor_id)",
    """CREATE TABLE IF NOT EXISTS idempotency (
        id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, response TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS uploads (
        id TEXT PRIMARY KEY, client_id TEXT NOT NULL, actor_id TEXT NOT NULL,
        kind TEXT NOT NULL, token_hash TEXT NOT NULL, expires_at BIGINT NOT NULL,
        expected_size BIGINT NOT NULL, mime TEXT NOT NULL, accepted_path TEXT,
        digest TEXT, accepted_at TEXT, job_id TEXT NOT NULL)""",
]
