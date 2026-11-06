"""Synthetic banking source export: one deterministic daily document built from a fixture.

Shared by the local source container (app/source.py) and the cloud Manifest Lambda, so both
serve byte-identical exports for the same fixture and day. No CRM database or HTTP imports.
"""
import hashlib
import json
from datetime import date

SCHEMA_VERSION = 1
MAX_EXPORT_BYTES = 10 * 1024 * 1024
# Cloud: the fixture object is fixtures/<FIXTURE_ID> in B02 (source-s3); a fixed server-owned key.
FIXTURE_ID = "5f0c6a2e-8d3b-4c1a-9e7f-2b6d4a8c0e11"
FIXTURE_PREFIX = "fixtures/"
# Cloud: one operator-placed object per export day, exports/<YYYY-MM-DD>, in the same shape as the fixture.
# A day with no object exports no transactions.
EXPORT_PREFIX = "exports/"
EMPTY_FIXTURE = {"transactions": [], "balances": []}


def check_fixture(fixture):
    if (not isinstance(fixture, dict) or set(fixture) != {"transactions", "balances"}
            or not isinstance(fixture["transactions"], list) or not isinstance(fixture["balances"], list)
            or not all(isinstance(b, dict) for b in fixture["balances"])):
        raise ValueError("Source fixture must hold only transactions and balances lists.")
    return fixture


def export_bytes(fixture, day):
    """The export document for one day. Balances are snapshotted at that day's start (UTC)."""
    day = date.fromisoformat(str(day))
    balances = [{**b, "snapshotTimestamp": f"{day}T00:00:00+00:00"} for b in fixture["balances"]]
    return json.dumps({"schemaVersion": SCHEMA_VERSION, "exportDate": str(day), **fixture, "balances": balances},
                      sort_keys=True).encode()


def manifest(data, day, base_url, provider, source=None):
    """Metadata a caller checks before trusting the bytes; the download URL is never redirected.

    `source` optionally names the stored object the export was built from (sourceObject,
    sourceObjectVersionId; both None for a day with no object). Callers only check the other keys.
    """
    version = str(date.fromisoformat(str(day)))
    result = {"schemaVersion": SCHEMA_VERSION, "version": version, "sizeBytes": len(data),
              "sha256": hashlib.sha256(data).hexdigest(), "downloadUrl": f"{base_url}/objects/{version}/{version}",
              "provider": provider}
    if source is not None:
        result.update(source)
    return result
