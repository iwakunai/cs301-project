#!/usr/bin/env python3
"""Put the mock bank's source fixture into B02 (source-s3) for the Manifest Lambda (operator laptop).

  upload-source-fixture.py --bucket <B02 bucket> --kms-key-arn <bucket KMS key ARN> [--fixture <path>]
  upload-source-fixture.py ... --day YYYY-MM-DD --fixture <path> [--replace]

Without --day: writes fixtures/<FIXTURE_ID> once, SSE-KMS, with a stored SHA-256 checksum (conditional
create). That single fixture is the legacy source; the Manifest Lambda no longer reads it.
With --day: writes exports/<day>, the export file for that day (same shape as the fixture), the same way.
Re-running with identical bytes is a no-op that reports the existing version; different bytes are
refused rather than overwritten, unless --replace is given for a deliberate re-export of that day: it
adds a new version and reports the previous one, which stays in the versioned bucket. A day with no
file exports no transactions. Synthetic data only: the default fixture is the demo pack's source
(backend/fixtures/demo-source.json), whose accounts match scripts/seed-cloud.py --demo-data.
Needs AWS_ADAPTERS_ENABLED=1 and credentials allowed s3:PutObject/HeadObject on B02 and
kms:GenerateDataKey on the key. Run through scripts/upload-source-fixture.sh.
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "backend" / "fixtures" / "demo-source.json"


def prepare(path):
    sys.path.insert(0, str(ROOT / "backend"))
    from app import source_export
    data = Path(path).read_bytes()
    fixture = source_export.check_fixture(json.loads(data))
    if len(source_export.export_bytes(fixture, "2026-01-01")) > source_export.MAX_EXPORT_BYTES:
        raise SystemExit("Fixture exports would exceed the 10 MiB source bound.")
    return data, fixture


def upload(bucket, kms_key_arn, data, store=None, day=None, replace=False):
    from app import source_export
    from app.aws.storage import ExportObjects, ObjectIntegrityError, S3PrivateObjects
    if day is None:
        store = store or S3PrivateObjects(bucket, source_export.FIXTURE_PREFIX, kms_key_arn)
        try:
            return store.write_once(source_export.FIXTURE_ID, data)
        except ObjectIntegrityError:
            raise SystemExit("A different fixture is already stored. It is not overwritten; review the existing "
                             "object's versions in B02 before replacing it deliberately.") from None
    store = store or ExportObjects(bucket, source_export.EXPORT_PREFIX, kms_key_arn)
    try:
        return store.write_once(day, data)
    except ObjectIntegrityError:
        if not replace:
            raise SystemExit(f"A different export for {day} is already stored. It is not overwritten. "
                             "Add --replace to store a new version (the previous one stays in the bucket).") from None
    previous = store.current_version_if_present(day)
    receipt = store.put_version(day, data)
    return {**receipt, "previousVersionId": previous["versionId"] if previous else None}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--kms-key-arn", required=True)
    parser.add_argument("--fixture", default=str(DEFAULT))
    parser.add_argument("--day", help="export day YYYY-MM-DD: write exports/<day> instead of the legacy fixture")
    parser.add_argument("--replace", action="store_true", help="with --day: add a new version of an existing day")
    args = parser.parse_args(argv)
    if args.replace and not args.day:
        parser.error("--replace needs --day.")
    if args.day:
        if args.fixture == str(DEFAULT):
            parser.error("--day needs --fixture <that day's file>; the demo fixture is not a day export.")
        try:
            args.day = date.fromisoformat(args.day).isoformat()
        except ValueError:
            parser.error("--day must be a calendar date, YYYY-MM-DD.")
    data, fixture = prepare(args.fixture)
    receipt = upload(args.bucket, args.kms_key_arn, data, day=args.day, replace=args.replace)
    previous = f" (previous version {receipt['previousVersionId']})" if receipt.get("previousVersionId") else ""
    print(f"{'Export' if args.day else 'Fixture'} {receipt['key']} version {receipt['versionId']}{previous} "
          f"sha256 {receipt['sha256']} ({len(fixture['transactions'])} transactions, {len(fixture['balances'])} balances).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
