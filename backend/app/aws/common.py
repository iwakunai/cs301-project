"""Explicit Singapore-only clients with bounded calls and no hidden write retries."""
import os
import re

REGION = "ap-southeast-1"


class CloudConfigurationError(ValueError):
    """Invalid server-owned configuration; contains no credential values."""


def require_sg_arn(value, service, resource_prefix=""):
    if not isinstance(value, str) or not re.fullmatch(
        rf"arn:aws:{re.escape(service)}:{REGION}:\d{{12}}:{re.escape(resource_prefix)}[A-Za-z0-9_./+=,@!:-]+", value
    ):
        raise CloudConfigurationError(f"Expected a Singapore {service} ARN with the configured resource type.")
    return value


def require_live_opt_in():
    if os.getenv("AWS_ADAPTERS_ENABLED", "0") != "1":
        raise CloudConfigurationError("AWS calls are disabled. Explicitly enable adapters in an authorized test environment.")
    if os.getenv("AWS_REGION", REGION) != REGION or os.getenv("AWS_DEFAULT_REGION", REGION) != REGION:
        raise CloudConfigurationError("This project requires Singapore AWS clients.")


def make_client(service, *, read_timeout=20):
    require_live_opt_in()
    if service not in {"rds-data", "s3", "sqs", "sesv2", "cognito-idp", "bedrock-runtime", "textract", "transcribe", "lambda",
                       "secretsmanager", "sts"}:
        raise CloudConfigurationError("AWS service is outside the reviewed adapter set.")
    if not 1 <= read_timeout <= 180:
        raise CloudConfigurationError("AWS read timeout must be bounded between 1 and 180 seconds.")
    import boto3
    from botocore.config import Config
    # Standard SDK credential chain only; never take keys in application config.
    # Ambiguous writes are reconciled by durable application state, not retried here.
    return boto3.client(service, region_name=REGION, config=Config(
        connect_timeout=3, read_timeout=read_timeout, ignore_configured_endpoint_urls=True,
        retries={"mode": "standard", "total_max_attempts": 1},
        **({"signature_version": "s3v4"} if service == "s3" else {})))
