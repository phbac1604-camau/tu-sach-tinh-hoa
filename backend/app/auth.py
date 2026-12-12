# -*- coding: utf-8 -*-
"""Authentication helpers for Audio Proxy & privileged actions."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Optional

from fastapi import Header, HTTPException, Query, Request, status

from backend.app.config import get_config


def issue_stream_token(podcast_id: str, user_id: str = "local_owner", ttl_sec: int = 7200) -> str:
    """Create HMAC-SHA256 signed playback token valid for a single podcast_id."""
    cfg = get_config()
    exp = int(time.time()) + ttl_sec
    payload = f"{podcast_id}:{user_id}:{exp}"
    sig = hmac.new(cfg.api_auth_token.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{exp}.{user_id}.{sig}"


def verify_stream_token(token: str, podcast_id: str) -> Optional[str]:
    cfg = get_config()
    parts = (token or "").split(".", 2)
    if len(parts) != 3:
        return None
    exp_s, user_id, sig = parts
    try:
        exp = int(exp_s)
    except ValueError:
        return None
    if exp < int(time.time()):
        return None
    payload = f"{podcast_id}:{user_id}:{exp}"
    expected = hmac.new(cfg.api_auth_token.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if hmac.compare_digest(sig, expected):
        return user_id
    return None


def verify_api_credentials(token: Optional[str]) -> bool:
    if not token:
        return False
    cfg = get_config()
    return secrets.compare_digest(token.strip(), cfg.api_auth_token)


def require_audio_auth(
    request: Request,
    podcast_id: str,
    authorization: Optional[str] = Header(default=None),
    x_api_token: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
    stream_token: Optional[str] = Query(default=None),
) -> str:
    """
    Authenticate audio streaming / download requests.
    Accepts:
      1) Authorization: Bearer <API_AUTH_TOKEN>
      2) X-API-Token: <API_AUTH_TOKEN>
      3) ?token=<API_AUTH_TOKEN> or cookie ts_session=<API_AUTH_TOKEN>
      4) Signed short-lived ?stream_token=<exp.user.sig> bound to podcast_id
    Rejects all unauthenticated requests with HTTP 401.
    """
    bearer = ""
    if authorization and authorization.lower().startswith("bearer "):
        bearer = authorization[7:].strip()

    cookie_token = request.cookies.get("ts_session", "").strip()
    for cand in (bearer, x_api_token, token, cookie_token):
        if cand and verify_api_credentials(cand):
            return "local_owner"

    if stream_token:
        uid = verify_stream_token(stream_token, podcast_id)
        if uid:
            return uid

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Yêu cầu xác thực hợp lệ để truy cập luồng audio.",
        headers={"WWW-Authenticate": "Bearer"},
    )
