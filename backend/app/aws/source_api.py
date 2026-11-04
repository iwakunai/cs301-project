"""SigV4 GETs to the independent mock-source HTTP API (IAM authorization only).

Only the Fetch Lambda holds execute-api:Invoke on this API. No redirects are followed and
responses are bounded, so a source answer can never steer the caller elsewhere.
"""
import re

from .common import REGION, CloudConfigurationError, require_live_opt_in

MAX_RESPONSE_BYTES = 10 * 1024 * 1024 + 4096


class SourceTransportError(RuntimeError):
    """The source could not be reached or did not answer 200. status is the HTTP status, if any."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class SignedSourceClient:
    def __init__(self, base_url, *, credentials=None, http=None):
        if not isinstance(base_url, str) or not re.fullmatch(
                rf"https://[a-z0-9]{{10}}\.execute-api\.{re.escape(REGION)}\.amazonaws\.com", base_url):
            raise CloudConfigurationError("Expected the Singapore source HTTP API endpoint (no path).")
        self.base_url = base_url
        if credentials is None:
            require_live_opt_in()
            import boto3
            credentials = boto3.Session().get_credentials()
            if credentials is None:
                raise CloudConfigurationError("No execution-role credentials are available.")
        self.credentials = credentials
        if http is None:
            import httpx
            http = httpx.Client(timeout=10, follow_redirects=False)
        self.http = http

    def get(self, url):
        if not isinstance(url, str) or not url.startswith(self.base_url + "/"):
            raise ValueError("Only the configured source API may be called.")
        from botocore.auth import SigV4Auth
        from botocore.awsrequest import AWSRequest
        request = AWSRequest(method="GET", url=url)
        # Frozen per request so a mid-call role-credential refresh cannot mix keys.
        SigV4Auth(self.credentials.get_frozen_credentials(), "execute-api", REGION).add_auth(request)
        try:
            with self.http.stream("GET", url, headers=dict(request.headers.items())) as response:
                if response.status_code != 200:
                    raise SourceTransportError(f"Source answered HTTP {response.status_code}.", response.status_code)
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > MAX_RESPONSE_BYTES:
                        raise SourceTransportError("Source response exceeds the export bound.")
                return bytes(data)
        except SourceTransportError:
            raise
        except Exception as error:
            # httpx transport errors; provider text stays out of logs and results.
            raise SourceTransportError("Source could not be reached.") from error
