"""Explicit Aurora Data API transactions; not a drop-in for app.db.

SQL must use named :parameters and PostgreSQL syntax. Current repositories use
question-mark parameters and still require a deliberate conversion before wiring
this adapter. Runtime DDL/schema migrations are intentionally not supported here.
Timestamp parameters are timezone-aware and normalized to UTC; cloud schema and
database-session timezone must use UTC. Use bounded LIMIT/keyset queries: this
adapter also rejects oversized responses, rather than silently truncating rows.
Money must use Decimal, not float. Lists/dicts are JSON, never SQL array bindings.
No request or transaction is automatically retried, especially uncertain commits.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
import base64
import json
import math
import os
import re
from uuid import UUID

from .common import CloudConfigurationError, make_client, require_sg_arn


class DataAPIError(RuntimeError):
    """Invalid adapter contract/result, without SQL or parameter values in text."""

    sqlstate_class = None
    sqlstate = None  # five-character PostgreSQL code, when the provider message ended with one

    def __init__(self, message, *, code=None, http_status=None):
        super().__init__(message)
        self.code, self.http_status = code, http_status


class CommitOutcomeUnknown(DataAPIError):
    """Commit may have succeeded: reconcile by durable business identity."""


class DuplicateKey(DataAPIError):
    """Unique constraint violation; the statement failed and the transaction rolls back."""


_UNIQUE_VIOLATION = "duplicate key value violates unique constraint"
# Assumed Data API format: "ERROR: ...; SQLState: 42601". Anchored to the end so text
# quoted from a row earlier in the message cannot be read as the code.
_SQLSTATE = re.compile(r"(?:^|[;\s])SQLState:\s*([0-9A-Z]{5})\s*$")


def _safe_sdk_error(message, error, error_type=DataAPIError):
    response = getattr(error, "response", {})
    response = response if isinstance(response, dict) else {}
    details = response.get("Error", {})
    metadata = response.get("ResponseMetadata", {})
    code = details.get("Code") if isinstance(details, dict) else None
    if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", code):
        code = type(error).__name__[:80]
    status = metadata.get("HTTPStatusCode") if isinstance(metadata, dict) else None
    if isinstance(status, bool) or not isinstance(status, int) or not 100 <= status <= 599:
        status = None
    # Classify only; the provider message can quote key values and is never kept.
    provider_message = details.get("Message") if isinstance(details, dict) else None
    sqlstate_class = ("UNIQUE_VIOLATION" if isinstance(provider_message, str)
                      and _UNIQUE_VIOLATION in provider_message else None)
    if sqlstate_class == "UNIQUE_VIOLATION" and error_type is DataAPIError:
        error_type = DuplicateKey
    result = error_type(message, code=code, http_status=status)
    result.sqlstate_class = sqlstate_class
    sqlstate = _SQLSTATE.search(provider_message) if isinstance(provider_message, str) else None
    result.sqlstate = sqlstate.group(1) if sqlstate else None
    if sqlstate_class == "UNIQUE_VIOLATION":
        constraint = re.search(r'duplicate key value violates unique constraint "([^"]+)"', provider_message)
        # Keep only an allowlisted field, never the provider's key value/detail.
        result.identity_field = {"client_identities_email_key": "email", "client_identities_phone_key": "phone"}.get(
            constraint.group(1) if constraint else None)
    return result


def identifier(value):
    """Validate one configured SQL identifier; this is not SQL escaping."""
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", value):
        raise CloudConfigurationError("Invalid database/SQL identifier.")
    return value


def _parameter(name, value):
    identifier(name)
    hint = None
    if value is None:
        item = {"isNull": True}
    elif isinstance(value, bool):
        item = {"booleanValue": value}
    elif isinstance(value, int):
        if not -(2 ** 63) <= value < 2 ** 63:
            raise DataAPIError("Integer parameter exceeds signed 64-bit range; use Decimal.")
        item = {"longValue": value}
    elif isinstance(value, Decimal):
        if not value.is_finite():
            raise DataAPIError("Non-finite decimal parameter.")
        item, hint = {"stringValue": str(value)}, "DECIMAL"
    elif isinstance(value, float):
        if not math.isfinite(value):
            raise DataAPIError("Non-finite floating-point parameter.")
        item = {"doubleValue": value}
    elif isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise DataAPIError("Datetime parameters must have a timezone.")
        stamp = value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")
        item, hint = {"stringValue": stamp}, "TIMESTAMP"
    elif isinstance(value, date):
        item, hint = {"stringValue": value.isoformat()}, "DATE"
    elif isinstance(value, UUID):
        item, hint = {"stringValue": str(value)}, "UUID"
    elif isinstance(value, (dict, list)):
        try:
            serialized = json.dumps(value, allow_nan=False, separators=(",", ":"))
        except (TypeError, ValueError) as exc:
            raise DataAPIError("JSON parameters must contain finite JSON-native values.") from exc
        item, hint = {"stringValue": serialized}, "JSON"
    elif isinstance(value, (bytes, bytearray)):
        item = {"blobValue": bytes(value)}
    elif isinstance(value, str):
        item = {"stringValue": value}
    else:
        raise DataAPIError("Unsupported parameter type.")
    result = {"name": name, "value": item}
    if hint:
        result["typeHint"] = hint
    return result


def _json_size(value):
    def encode(item):
        if isinstance(item, (bytes, bytearray)):
            return base64.b64encode(item).decode("ascii")
        raise TypeError("Unexpected SDK response type")
    return len(json.dumps(value, default=encode, separators=(",", ":")).encode("utf-8"))


def _value(item, metadata):
    if not isinstance(item, dict) or len(item) != 1:
        raise DataAPIError("Invalid Data API field.")
    key, value = next(iter(item.items()))
    if key == "isNull" and value is True:
        return None
    if key not in {"stringValue", "longValue", "doubleValue", "booleanValue", "blobValue"}:
        raise DataAPIError("Unsupported Data API field; cast arrays/unsupported SQL types explicitly.")
    type_name = metadata.get("typeName", "").lower()
    if type_name in {"numeric", "decimal"}:
        if key not in {"stringValue", "longValue"}:
            raise DataAPIError("Exact decimal column was not returned as a precise value.")
        return Decimal(value)
    if key == "stringValue":
        if type_name in {"json", "jsonb"}:
            return json.loads(value, parse_float=Decimal)
        if type_name == "date":
            return date.fromisoformat(value)
        if type_name in {"timestamp", "timestamptz", "timestamp without time zone", "timestamp with time zone"}:
            stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return (stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None
                    else stamp.astimezone(timezone.utc))
    return value


@dataclass
class Result:
    rows: list
    rowcount: int
    columns: tuple
    _position: int = field(default=0, init=False, repr=False)

    def fetchone(self):
        if self._position >= len(self.rows):
            return None
        row = self.rows[self._position]
        self._position += 1
        return row

    def fetchall(self):
        rows = self.rows[self._position:]
        self._position = len(self.rows)
        return rows


class DataAPI:
    """No database socket pool; each operation is a signed HTTPS SDK request."""

    def __init__(self, resource_arn, secret_arn, database, *, client=None,
                 max_rows=1000, max_response_bytes=512 * 1024):
        self.resource_arn = require_sg_arn(resource_arn, "rds", "cluster:")
        self.secret_arn = require_sg_arn(secret_arn, "secretsmanager", "secret:")
        if self.resource_arn.split(":")[4] != self.secret_arn.split(":")[4]:
            raise CloudConfigurationError("Cluster and database secret must be in the same account.")
        self.database = identifier(database)
        if isinstance(max_rows, bool) or not isinstance(max_rows, int) or not 1 <= max_rows <= 10000:
            raise CloudConfigurationError("max_rows must be between 1 and 10000.")
        if (isinstance(max_response_bytes, bool) or not isinstance(max_response_bytes, int)
                or not 1024 <= max_response_bytes <= 1024 * 1024):
            raise CloudConfigurationError("max_response_bytes must be between 1024 and 1048576.")
        self.max_rows, self.max_response_bytes = max_rows, max_response_bytes
        self.client = client if client is not None else make_client("rds-data", read_timeout=50)

    @classmethod
    def from_env(cls, *, client=None):
        return cls(os.getenv("AURORA_CLUSTER_ARN", ""), os.getenv("AURORA_SECRET_ARN", ""),
                   os.getenv("AURORA_DATABASE", ""), client=client)

    @property
    def _credentials(self):
        return {"resourceArn": self.resource_arn, "secretArn": self.secret_arn}

    @contextmanager
    def transaction(self):
        try:
            response = self.client.begin_transaction(**self._credentials, database=self.database)
        except Exception as exc:
            raise _safe_sdk_error("Data API begin failed; no transaction is available.", exc) from None
        transaction_id = response.get("transactionId")
        if not isinstance(transaction_id, str) or not transaction_id or len(transaction_id) > 192:
            raise DataAPIError("BeginTransaction returned no valid transaction ID.")
        tx = Transaction(self, transaction_id)
        try:
            yield tx
            if tx._failed:
                raise DataAPIError("Transaction statement failed; commit is forbidden.")
        except BaseException as original:
            if tx.state == "ACTIVE":
                try:
                    tx.rollback()
                except BaseException:
                    # Keep the actual business/statement failure, not the cleanup error.
                    original.add_note("Data API rollback failed; transaction outcome requires reconciliation.")
            raise
        else:
            # Deliberately outside the rollback handler: a lost commit acknowledgement
            # must not cause rollback/reexecution or be represented as a failed write.
            if tx.state == "ACTIVE":
                tx.commit()

    def _result(self, response):
        if _json_size(response) > self.max_response_bytes:
            raise DataAPIError("Data API response exceeds the application byte limit; paginate/cast SQL.")
        records = response.get("records", [])
        if len(records) > self.max_rows:
            raise DataAPIError("Data API row limit exceeded; use bounded SQL pagination.")
        metadata = response.get("columnMetadata", [])
        columns = tuple(column.get("label") or column.get("name") for column in metadata)
        if any(not isinstance(name, str) or not name for name in columns) or len(set(columns)) != len(columns):
            raise DataAPIError("Returned columns must have distinct explicit names/aliases.")
        rows = []
        for record in records:
            if len(record) != len(columns):
                raise DataAPIError("Data API columns and row fields disagree.")
            rows.append({name: _value(value, column)
                         for name, value, column in zip(columns, record, metadata)})
        return Result(rows, response.get("numberOfRecordsUpdated", 0), columns)


class Transaction:
    postgres = True

    def __init__(self, api, transaction_id):
        self.api, self.transaction_id = api, transaction_id
        self.state, self._failed = "ACTIVE", False

    def _require_active(self):
        if self.state != "ACTIVE" or self._failed:
            raise DataAPIError("Transaction is not active or has a failed statement.")

    def execute(self, sql, parameters=None):
        self._require_active()
        # Conservative single-statement contract, not a SQL parser: literal
        # semicolons/question marks must use parameters instead of SQL literals.
        single_statement = sql.strip().removesuffix(";") if isinstance(sql, str) else ""
        if (not isinstance(sql, str) or not sql.strip() or len(sql.encode("utf-8")) > 65536
                or "?" in sql or "%s" in sql or ";" in single_statement):
            raise DataAPIError("Use one bounded PostgreSQL statement with named :parameters only.")
        if not re.match(r"^\s*(SELECT|INSERT|UPDATE|DELETE|WITH)\b", sql, flags=re.IGNORECASE):
            raise DataAPIError("Runtime adapter only supports SELECT/INSERT/UPDATE/DELETE/WITH.")
        if parameters is None:
            parameters = {}
        if not isinstance(parameters, dict) or len(parameters) > 1000:
            raise DataAPIError("Parameters must be a dictionary with at most 1000 names.")
        request = dict(self.api._credentials, database=self.api.database,
                       transactionId=self.transaction_id, sql=sql,
                       parameters=[_parameter(name, value) for name, value in parameters.items()],
                       includeResultMetadata=True, continueAfterTimeout=False,
                       resultSetOptions={"decimalReturnType": "STRING", "longReturnType": "LONG"})
        if _json_size(request) > 512 * 1024:
            raise DataAPIError("Data API request exceeds the application byte limit.")
        try:
            return self.api._result(self.api.client.execute_statement(**request))
        except DataAPIError:
            self._failed = True
            raise
        except Exception as exc:
            self._failed = True
            raise _safe_sdk_error("Data API statement/result failed; transaction must be rolled back.", exc) from None
        except BaseException:
            self._failed = True
            raise

    def commit(self):
        self._require_active()
        try:
            response = self.api.client.commit_transaction(**self.api._credentials,
                                                         transactionId=self.transaction_id)
            if response.get("transactionStatus") != "Transaction Committed":
                raise DataAPIError("Commit returned no explicit committed status.")
        except BaseException as exc:
            self.state = "UNKNOWN"
            raise _safe_sdk_error("Commit outcome UNKNOWN; reconcile durable business identity before retry.",
                                  exc, CommitOutcomeUnknown) from None
        self.state = "COMMITTED"

    def rollback(self):
        if self.state != "ACTIVE":
            raise DataAPIError("Only an active transaction can be rolled back.")
        try:
            response = self.api.client.rollback_transaction(**self.api._credentials,
                                                           transactionId=self.transaction_id)
            if response.get("transactionStatus") != "Rollback Complete":
                raise DataAPIError("Rollback returned no explicit completed status.")
        except Exception as exc:
            self.state = "UNKNOWN"
            raise _safe_sdk_error("Data API rollback failed; outcome requires reconciliation.", exc) from None
        except BaseException:
            self.state = "UNKNOWN"
            raise
        self.state = "ROLLED_BACK"
