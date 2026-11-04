"""Aurora Data API connection shim for the existing `db.tx()` call sites (APP_ENV=aws).

Repositories keep writing `?` placeholders. This shim rewrites them to the named
`:pN` parameters that `aws.data_api.Transaction` requires, outside quoted literals,
quoted identifiers and comments, and fails closed when the count disagrees. SQL
built with f-strings is covered by that runtime check, not by the static inventory.

`identifier::type` casts become `CAST(identifier AS type)` so the Data API's
`:name` parameter parser never sees a bare `::`.
"""
import contextvars
import os
import re
import threading

from .aws.data_api import DataAPI

_CAST = re.compile(r"([A-Za-z_][A-Za-z0-9_.]*)::([A-Za-z_][A-Za-z0-9_]*)")

# Per-request Data API statement count (logged for load analysis); None outside a request.
request_calls = contextvars.ContextVar("data_api_calls", default=None)


class PlaceholderMismatch(ValueError):
    """SQL placeholder count differs from the supplied parameters; nothing was sent."""


def to_named(sql, parameters=()):
    """Return (named_sql, {"p0": ...}) without changing quoted text or comments."""
    if isinstance(parameters, dict):
        raise PlaceholderMismatch("Use positional ? parameters with this shim.")
    values = list(parameters or ())
    out, code, i, n, count = [], [], 0, len(sql), 0

    def flush():
        if code:
            out.append(_CAST.sub(r"CAST(\1 AS \2)", "".join(code)))
            code.clear()

    while i < n:
        ch = sql[i]
        if ch == "'" or ch == '"':
            flush()
            j = i + 1
            while j < n:
                if sql[j] == ch:
                    if j + 1 < n and sql[j + 1] == ch:  # doubled quote escape
                        j += 2
                        continue
                    break
                j += 1
            if j >= n:
                raise PlaceholderMismatch("Unterminated quoted SQL text.")
            out.append(sql[i:j + 1])
            i = j + 1
        elif sql.startswith("--", i):
            flush()
            j = sql.find("\n", i)
            j = n if j < 0 else j
            out.append(sql[i:j])
            i = j
        elif sql.startswith("/*", i):
            flush()
            j = sql.find("*/", i + 2)
            if j < 0:
                raise PlaceholderMismatch("Unterminated SQL comment.")
            out.append(sql[i:j + 2])
            i = j + 2
        elif ch == "?":
            code.append(f":p{count}")
            count += 1
            i += 1
        else:
            code.append(ch)
            i += 1
    flush()
    if count != len(values):
        raise PlaceholderMismatch(f"SQL has {count} placeholders but {len(values)} parameters were supplied.")
    return "".join(out), {f"p{k}": v for k, v in enumerate(values)}


class DataApiConnection:
    """Same surface as `db.Connection`: execute(), postgres flag, dict rows."""

    postgres = True

    def __init__(self, tx):
        self.tx, self.calls = tx, 0

    def execute(self, sql, parameters=()):
        named_sql, params = to_named(sql, parameters)
        self.calls += 1
        counter = request_calls.get()
        if counter is not None:
            counter[0] += 1
        return self.tx.execute(named_sql, params)


_api, _api_lock = None, threading.Lock()


def api():
    """One DataAPI client per warm Lambda environment."""
    global _api
    with _api_lock:
        if _api is None:
            _api = DataAPI(os.getenv("AURORA_CLUSTER_ARN", ""), os.getenv("AURORA_SECRET_ARN", ""),
                           os.getenv("AURORA_DATABASE", ""),
                           max_response_bytes=int(os.getenv("DATA_API_MAX_RESPONSE_BYTES", str(1024 * 1024))))
        return _api


def reset():
    """Tests only: drop the cached client."""
    global _api
    with _api_lock:
        _api = None
