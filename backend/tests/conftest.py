"""AWS adapter checks must never contact AWS, metadata or remote JWKS endpoints."""
import pytest


@pytest.fixture(autouse=True)
def offline_aws_tests(request, monkeypatch):
    if not request.node.path.name.startswith("test_aws"):
        return
    from botocore.endpoint import Endpoint
    import urllib.request
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "offline-test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "offline-test")
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.setenv("AWS_REGION", "ap-southeast-1")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-southeast-1")
    monkeypatch.setenv("AWS_ADAPTERS_ENABLED", "0")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.delenv("AWS_SESSION_TOKEN", raising=False)

    def forbidden(*args, **kwargs):
        raise AssertionError("Network is forbidden in AWS adapter unit tests.")

    # Stubber intercepts before Endpoint. A missed stub therefore cannot incur
    # charges or use a developer's actual credential chain.
    monkeypatch.setattr(Endpoint, "make_request", forbidden)
    monkeypatch.setattr(urllib.request, "urlopen", forbidden)
