"""OIDC JWT auth. Keycloak JWKS when configured; a local HS256 secret in dev and tests."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from agentorch.settings import get_settings

ROLES = ("viewer", "operator", "approver", "admin")
REQUIRED = ["exp", "iss", "aud", "sub"]
_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class User:
    sub: str
    roles: frozenset[str]

    @property
    def primary_role(self) -> str:
        return "admin" if "admin" in self.roles else "operator"


@lru_cache
def _jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(get_settings().oidc_jwks_url)


def _claims(token: str) -> dict[str, Any]:
    s = get_settings()
    if s.oidc_jwks_url:
        key = _jwks().get_signing_key_from_jwt(token).key
        return jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=s.oidc_audience,
            issuer=s.oidc_issuer,
            options={"require": REQUIRED},
        )
    if not (s.dev_login and s.dev_jwt_secret):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "auth not configured")
    return jwt.decode(
        token,
        s.dev_jwt_secret,
        algorithms=["HS256"],
        audience=s.oidc_audience,
        issuer=s.oidc_issuer,
        options={"require": REQUIRED},
    )


def current_user(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    try:
        claims = _claims(creds.credentials)
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token") from exc
    roles = claims.get("realm_access", {}).get("roles", []) or claims.get("roles", [])
    return User(sub=str(claims["sub"]), roles=frozenset(r for r in roles if r in ROLES))


def require(*allowed: str) -> Callable[[User], User]:
    """Admin passes every check; otherwise one of `allowed` is needed.

    Any role implies viewer.
    """

    def dep(user: Annotated[User, Depends(current_user)]) -> User:
        ok = "admin" in user.roles or bool(user.roles & set(allowed))
        if "viewer" in allowed and user.roles:
            ok = True
        if not ok:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "role not allowed")
        return user

    return dep


def dev_token(sub: str, roles: list[str], ttl_s: int = 3600) -> str:
    """Issue a dev token with the same claims Keycloak would produce."""
    import time

    s = get_settings()
    now = int(time.time())
    return jwt.encode(
        {
            "sub": sub,
            "iss": s.oidc_issuer,
            "aud": s.oidc_audience,
            "iat": now,
            "exp": now + ttl_s,
            "realm_access": {"roles": roles},
        },
        s.dev_jwt_secret,
        algorithm="HS256",
    )
