"""Cognito access-token verification only; SQL staff/owner authorization stays separate.

No sign-in, MFA enrollment, role mapping, token revocation lookup or local-session
replacement is implemented here. A valid JWT alone must never authorize a CRM
request: the integration must resolve its subject to a currently active staff row.
"""
import os
import re
from dataclasses import dataclass
from uuid import UUID

import jwt

from .common import CloudConfigurationError, require_live_opt_in


class InvalidAccessToken(ValueError):
    """Missing/untrusted identity; safe to translate to a generic HTTP 401."""


@dataclass(frozen=True)
class VerifiedIdentity:
    subject: str
    client_id: str
    issued_at: int
    expires_at: int
    auth_time: int
    origin_jti: str
    jti: str
    scopes: frozenset[str] = frozenset()
    provider: str = "staff"


class CognitoAccessTokenValidator:
    def __init__(self, pool_id, client_id, *, key_resolver=None):
        if not isinstance(pool_id, str) or not re.fullmatch(r"ap-southeast-1_[A-Za-z0-9]{1,55}", pool_id):
            raise CloudConfigurationError("Configure a Singapore Cognito user pool ID.")
        if not isinstance(client_id, str) or not re.fullmatch(r"[a-z0-9]{1,128}", client_id):
            raise CloudConfigurationError("Configure a Cognito application client ID.")
        self.issuer = "https://cognito-idp.ap-southeast-1.amazonaws.com/" + pool_id
        self.client_id = client_id
        self.jwks_url = self.issuer + "/.well-known/jwks.json"
        if key_resolver is None:
            require_live_opt_in()
            # URL is derived only from trusted configuration, never JWT jku/x5u.
            jwks = jwt.PyJWKClient(self.jwks_url, cache_jwk_set=True, lifespan=300, timeout=3)
            def key_resolver(kid):
                require_live_opt_in()
                return jwks.get_signing_key(kid).key
        self._key_resolver = key_resolver

    @classmethod
    def from_env(cls):
        require_live_opt_in()
        primary = cls(os.getenv("COGNITO_USER_POOL_ID", ""), os.getenv("COGNITO_CLIENT_ID", ""))
        pool, client = os.getenv("ASSESSMENT_USER_POOL_ID", ""), os.getenv("ASSESSMENT_CLIENT_ID", "")
        if not pool and not client:
            return primary
        secondary = cls(pool, client)
        if secondary.issuer == primary.issuer:
            raise CloudConfigurationError("Assessment identity must use a separate user pool.")
        return CognitoIdentityRouter(primary, secondary)

    def verify(self, token):
        """Return identity, not token roles/groups or proof of current employment/MFA."""
        if not isinstance(token, str) or not 1 <= len(token) <= 16384:
            raise InvalidAccessToken("Invalid access token.")
        try:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if header.get("alg") != "RS256" or not isinstance(kid, str) or not re.fullmatch(r"[A-Za-z0-9_+/=-]{1,256}", kid):
                raise InvalidAccessToken("Invalid access token.")
            claims = jwt.decode(token, self._key_resolver(kid), algorithms=["RS256"], issuer=self.issuer,
                                options={"verify_aud": False,
                                         "require": ["iss", "exp", "iat", "sub", "client_id", "token_use",
                                                     "auth_time", "origin_jti", "jti"]})
            if claims["token_use"] != "access" or claims["client_id"] != self.client_id:
                raise InvalidAccessToken("Invalid access token.")
            if type(claims["iat"]) is not int or type(claims["exp"]) is not int or claims["exp"] <= claims["iat"]:
                raise InvalidAccessToken("Invalid access token.")
            # auth_time is the sign-in (password + MFA) time; refreshes keep it and origin_jti.
            if type(claims["auth_time"]) is not int or claims["auth_time"] > claims["iat"]:
                raise InvalidAccessToken("Invalid access token.")
            for name in ("origin_jti", "jti"):
                if not isinstance(claims[name], str):
                    raise InvalidAccessToken("Invalid access token.")
                UUID(claims[name])
            # Staff subjects are user UUIDs; do not accept client-credentials M2M subjects.
            if not isinstance(claims["sub"], str):
                raise InvalidAccessToken("Invalid access token.")
            UUID(claims["sub"])
            scope = claims.get("scope", "")
            if not isinstance(scope, str) or len(scope) > 4096:
                raise InvalidAccessToken("Invalid access token.")
            return VerifiedIdentity(claims["sub"], claims["client_id"], claims["iat"], claims["exp"],
                                    claims["auth_time"], claims["origin_jti"], claims["jti"], frozenset(scope.split()))
        except (jwt.PyJWTError, ValueError, TypeError, KeyError, OSError):
            # Never include the original token/provider exception in client-visible errors.
            raise InvalidAccessToken("Invalid access token.") from None


class CognitoIdentityRouter:
    """Unverified issuer selects a configured verifier only; that verifier authenticates."""
    def __init__(self, primary, assessment):
        self.verifiers = {primary.issuer: ("staff", primary),
                          assessment.issuer: ("assessment", assessment)}

    def verify(self, token):
        from dataclasses import replace
        try:
            if not isinstance(token, str) or not 1 <= len(token) <= 16384:
                raise ValueError()
            issuer = jwt.decode(token, options={"verify_signature": False}).get("iss")
            provider, verifier = self.verifiers[issuer]
        except (jwt.PyJWTError, KeyError, TypeError, ValueError):
            raise InvalidAccessToken("Invalid access token.") from None
        return replace(verifier.verify(token), provider=provider)
