"""RSA signatures/claims verified offline; no Cognito identity or MFA acceptance."""
import time
from dataclasses import asdict

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.aws.common import CloudConfigurationError
from app.aws.identity import CognitoAccessTokenValidator, InvalidAccessToken

POOL = "ap-southeast-1_DemoPool"
CLIENT = "democlient123"
SUBJECT = "10d3fc24-9b11-42e0-b852-b9eab411e302"
ORIGIN = "6c0b1f9e-2a51-4d47-9c1e-3f6f1f1f2a10"
JTI = "a4c1b7e3-63b2-4c55-8f2c-0f0d7f2c9b11"
ISSUER = "https://cognito-idp.ap-southeast-1.amazonaws.com/" + POOL


@pytest.fixture(scope="module")
def keys():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private, private.public_key()


def token(keys, **changes):
    now = int(time.time())
    claims = {"iss": ISSUER, "sub": SUBJECT, "client_id": CLIENT, "token_use": "access",
              "iat": now - 10, "exp": now + 600, "auth_time": now - 60, "origin_jti": ORIGIN, "jti": JTI,
              "cognito:groups": ["ROOT"], **changes}
    return jwt.encode(claims, keys[0], algorithm="RS256", headers={"kid": "known-key"})


def validator(keys):
    def resolve(kid):
        assert kid == "known-key"
        return keys[1]
    return CognitoAccessTokenValidator(POOL, CLIENT, key_resolver=resolve)


def test_identity_contains_no_authorization_from_token_groups(keys):
    identity = validator(keys).verify(token(keys))
    assert identity.subject == SUBJECT and identity.client_id == CLIENT
    assert set(asdict(identity)) == {"subject", "client_id", "issued_at", "expires_at",
                                     "auth_time", "origin_jti", "jti", "scopes", "provider"}
    assert identity.origin_jti == ORIGIN and identity.jti == JTI
    assert identity.provider == "staff"


def test_self_service_scopes_come_from_verified_claims(keys):
    identity = validator(keys).verify(token(keys, scope="openid aws.cognito.signin.user.admin"))
    assert identity.scopes == frozenset({"openid", "aws.cognito.signin.user.admin"})
    for scope in (None, ["aws.cognito.signin.user.admin"], "x" * 4097):
        with pytest.raises(InvalidAccessToken):
            validator(keys).verify(token(keys, scope=scope))


@pytest.mark.parametrize("changes", [
    {"iss": "https://attacker.invalid"}, {"client_id": "differentclient"},
    {"token_use": "id"}, {"exp": 1}, {"iat": int(time.time()) + 600},
    {"sub": CLIENT}, {"sub": ""}, {"sub": None}, {"iat": True}, {"exp": "9999999999"},
    {"auth_time": "1"}, {"auth_time": int(time.time()) + 600}, {"origin_jti": "not-a-uuid"},
    {"origin_jti": None}, {"jti": 7},
])
def test_wrong_claims_are_rejected(keys, changes):
    with pytest.raises(InvalidAccessToken, match="^Invalid access token\\.$"):
        validator(keys).verify(token(keys, **changes))


@pytest.mark.parametrize("missing", ["exp", "iat", "sub", "client_id", "token_use", "iss",
                                     "auth_time", "origin_jti", "jti"])
def test_required_claims(keys, missing):
    claims = jwt.decode(token(keys), keys[1], algorithms=["RS256"], options={"verify_aud": False})
    del claims[missing]
    encoded = jwt.encode(claims, keys[0], algorithm="RS256", headers={"kid": "known-key"})
    with pytest.raises(InvalidAccessToken):
        validator(keys).verify(encoded)


def test_bad_signature_and_algorithm_never_authenticate(keys):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    claims = jwt.decode(token(keys), keys[1], algorithms=["RS256"], options={"verify_aud": False})
    for encoded in (jwt.encode(claims, other, algorithm="RS256", headers={"kid": "known-key"}),
                    jwt.encode(claims, "test-only-hmac-key-32-bytes-long!", algorithm="HS256", headers={"kid": "known-key"})):
        with pytest.raises(InvalidAccessToken):
            validator(keys).verify(encoded)


def test_trusted_jwks_url_cache_timeout_and_header_url_ignored(monkeypatch, keys):
    calls = []
    class OfflineJWKS:
        def __init__(self, url, **kwargs):
            calls.append((url, kwargs))
        def get_signing_key(self, kid):
            assert kid == "known-key"
            return type("SigningKey", (), {"key": keys[1]})()
    monkeypatch.setenv("AWS_ADAPTERS_ENABLED", "1")
    monkeypatch.setattr(jwt, "PyJWKClient", OfflineJWKS)
    subject = CognitoAccessTokenValidator(POOL, CLIENT)
    claims = jwt.decode(token(keys), keys[1], algorithms=["RS256"], options={"verify_aud": False})
    encoded = jwt.encode(claims, keys[0], algorithm="RS256", headers={"kid": "known-key", "jku": "https://attacker.invalid/keys"})
    assert subject.verify(encoded).subject == SUBJECT
    assert calls == [(ISSUER + "/.well-known/jwks.json", {"cache_jwk_set": True, "lifespan": 300, "timeout": 3})]
    monkeypatch.setenv("AWS_ADAPTERS_ENABLED", "0")
    with pytest.raises(InvalidAccessToken):
        subject.verify(encoded)


def test_live_key_resolution_requires_explicit_opt_in(monkeypatch):
    monkeypatch.delenv("AWS_ADAPTERS_ENABLED", raising=False)
    with pytest.raises(CloudConfigurationError):
        CognitoAccessTokenValidator(POOL, CLIENT)


@pytest.mark.parametrize("pool,client", [("us-east-1_Example", CLIENT), ("https://attacker.invalid", CLIENT), (POOL, "https://attacker.invalid")])
def test_untrusted_configuration_rejected(pool, client):
    with pytest.raises(CloudConfigurationError):
        CognitoAccessTokenValidator(pool, client, key_resolver=lambda _: None)


@pytest.mark.parametrize("encoded", [None, "", "not.a.jwt", "x" * 16385])
def test_malformed_tokens_return_generic_errors(keys, encoded):
    with pytest.raises(InvalidAccessToken, match="^Invalid access token\\.$"):
        validator(keys).verify(encoded)


def test_two_pool_router_validates_signatures_and_client_before_assigning_provider(keys):
    from app.aws.identity import CognitoIdentityRouter
    second = CognitoAccessTokenValidator("ap-southeast-1_Assessment", "assessmentclient", key_resolver=lambda kid: keys[1])
    router = CognitoIdentityRouter(validator(keys), second)
    assert router.verify(token(keys)).provider == "staff"
    value = token(keys, iss=second.issuer, client_id="assessmentclient")
    assert router.verify(value).provider == "assessment"
    for invalid in [token(keys, iss="https://attacker.invalid"), token(keys, iss=second.issuer),
                    token(keys, client_id="assessmentclient"), "malformed"]:
        with pytest.raises(InvalidAccessToken):
            router.verify(invalid)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    claims = jwt.decode(value, options={"verify_signature": False})
    forged = jwt.encode(claims, other, algorithm="RS256", headers={"kid":"known-key"})
    with pytest.raises(InvalidAccessToken):
        router.verify(forged)
