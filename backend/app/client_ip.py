"""Source IP for audit events. Never reads X-Forwarded-For.

Behind CloudFront, the address API Gateway sees is the edge. CloudFront's `CloudFront-Viewer-Address`
is trusted only when the request also carries the shared edge key that CloudFront adds to the origin
(`X-CRM-Edge-Key`); otherwise a direct caller of the API hostname could write any IP into the audit log.
`EDGE_ORIGIN_KEY` unset in Core leaves the feature off: every cloud event stays NOT_CAPTURED.
"""
import hmac
import ipaddress
import os

from . import runtime

NOT_CAPTURED = ("NOT_CAPTURED", "NOT_CAPTURED")
LOCAL = ("LOCAL", "LOCAL")


def _valid(value):
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return None


def parse_viewer_address(value):
    """`ip:port`, `[ipv6]:port` or unbracketed `ipv6:port`: split at the last colon and validate."""
    if not isinstance(value, str):
        return None
    host, sep, port = value.strip().rpartition(":")
    if not sep or not (port.isascii() and port.isdigit()) or not 0 < int(port) <= 65535:
        return None
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    return _valid(host)


def resolve(request):
    """(ip, source) for this request: LOCAL, EDGE, API_GATEWAY or NOT_CAPTURED."""
    if not runtime.is_cloud():
        return LOCAL
    key = os.getenv("EDGE_ORIGIN_KEY", "")
    if not key:
        return NOT_CAPTURED
    supplied = request.headers.get("X-CRM-Edge-Key", "")
    if supplied and hmac.compare_digest(supplied.encode(), key.encode()):
        ip = parse_viewer_address(request.headers.get("CloudFront-Viewer-Address"))
        # Came through CloudFront but the viewer address is unusable: the peer is the edge, not the user.
        return (ip, "EDGE") if ip else NOT_CAPTURED
    # No proof of the CloudFront hop: a direct call, so API Gateway's source address is the caller.
    ip = _valid(request.client.host) if request.client else None
    return (ip, "API_GATEWAY") if ip else NOT_CAPTURED
