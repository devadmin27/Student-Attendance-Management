"""Temporary OIDC state/nonce/verifier storage in a signed cookie.

The previous implementation used Django's default LocMemCache, which is
per-process. With multiple Gunicorn workers (or Coolify replicas) the login
request and the callback can land on different processes, making the state
disappear and producing KEYCLOAK_INVALID_STATE. A signed, short-lived cookie
travels with the browser instead, so no shared cache service is required.
"""
from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.core import signing
from django.http import HttpRequest, HttpResponse

SALT = "sams.oidc.state"
COOKIE_PREFIX = "sams_oidc_"
COOKIE_PATH = "/api/v1/auth/keycloak/"
MAX_AGE = 300  # seconds — same lifetime as the previous cache TTL


@dataclass
class OidcFlowState:
    state: str
    nonce: str
    code_verifier: str
    next_path: str | None = None


def _cookie_name(state: str) -> str:
    # `state` is urlsafe (A-Z a-z 0-9 _ -) so it is a valid cookie-name suffix.
    return f"{COOKIE_PREFIX}{state}"


def create_flow_state(next_path: str | None) -> OidcFlowState:
    """Create the OIDC flow values. Caller must attach the cookie to its
    redirect response via `set_flow_state_cookie`."""
    return OidcFlowState(
        state=secrets.token_urlsafe(32),
        nonce=secrets.token_urlsafe(32),
        code_verifier=secrets.token_urlsafe(64),
        next_path=next_path if (next_path and next_path.startswith("/")) else None,
    )


def set_flow_state_cookie(response: HttpResponse, flow: OidcFlowState) -> None:
    """Store a signed, tamper-evident copy of the flow state on the browser."""
    value = signing.dumps(flow.__dict__, salt=SALT)
    response.set_cookie(
        _cookie_name(flow.state),
        value,
        max_age=MAX_AGE,
        httponly=True,
        secure=not settings.DEBUG,
        samesite="Lax",
        path=COOKIE_PATH,
    )


def pop_flow_state(request: HttpRequest, state: str) -> dict[str, Any] | None:
    """Read and validate the flow state matching `state` from the cookie.

    Caller must remove it with `delete_flow_state_cookie` once the callback
    response is built (including error redirects) so it cannot be replayed.
    """
    if not state:
        return None
    raw = request.COOKIES.get(_cookie_name(state))
    if not raw:
        return None
    try:
        data = signing.loads(raw, salt=SALT, max_age=MAX_AGE)
    except signing.BadSignature:
        return None
    if not isinstance(data, dict) or data.get("state") != state:
        return None
    return data


def delete_flow_state_cookie(response: HttpResponse, state: str) -> None:
    if not state:
        return
    response.delete_cookie(_cookie_name(state), path=COOKIE_PATH, samesite="Lax")
