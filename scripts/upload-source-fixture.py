#!/usr/bin/env python3
"""Put the mock bank's source fixture into B02 (source-s3) for the Manifest Lambda (operator laptop).

  upload-source-fixture.py --bucket <B02 bucket> --kms-key-arn <bucket KMS key ARN> [--fixture <path>]

Writes fixtures/<FIXTURE_ID> once, SSE-KMS, with a stored SHA-256 checksum (conditional create).
Re-running with identical bytes is a no-op that reports the existing version; different bytes
are refused rather than overwritten. Synthetic data only: the default is the demo pack's source
(backend/fixtures/demo-source.json), whose accounts match scripts/seed-cloud.py --demo-data.
Needs AWS_ADAPTERS_ENABLED=1 and credentials allowed s3:PutObject/HeadObject on B02 and
kms:GenerateDataKey on the key. Run through scripts/upload-source-fixture.sh.
"""
import argparse
import json
import sys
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


def upload(bucket, kms_key_arn, data, store=None):
    from app import source_export
    from app.aws.storage import ObjectIntegrityError, S3PrivateObjects
    store = store or S3PrivateObjects(bucket, source_export.FIXTURE_PREFIX, kms_key_arn)
    try:
        return store.write_once(source_export.FIXTURE_ID, data)
    except ObjectIntegrityError:
        raise SystemExit("A different fixture is already stored. It is not overwritten; review the existing "
                         "object's versions in B02 before replacing it deliberately.") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--kms-key-arn", required=True)
    parser.add_argument("--fixture", default=str(DEFAULT))
    args = parser.parse_args(argv)
    data, fixture = prepare(args.fixture)
    receipt = upload(args.bucket, args.kms_key_arn, data)
    print(f"Fixture {receipt['key']} version {receipt['versionId']} sha256 {receipt['sha256']} "
          f"({len(fixture['transactions'])} transactions, {len(fixture['balances'])} balances).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
