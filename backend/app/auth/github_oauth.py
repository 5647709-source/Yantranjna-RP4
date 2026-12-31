"""GitHub OAuth 2.0 sign-in with stateless Fernet-encrypted HttpOnly cookies.

- The GitHub access token is signed and encrypted inside the cookie using SESSION_SECRET
  (never stored in PostgreSQL and never requires sticky in-memory server state).
- The OAuth CSRF `state` nonce is also sealed in a short-lived HttpOnly cookie so callbacks
  succeed across Vercel serverless invocations.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import secrets
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlencode

import requests
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse

from app.config import Settings, settings

logger = logging.getLogger("verity.auth")

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_API = "https://api.github.com"
STATE_COOKIE = "verity_oauth_state"
STATE_TTL_SECONDS = 600
_LOCAL_DEV_SECRET = "verity-local-dev-session-secret-do-not-use-in-prod"
_dev_secret_warned = False


def github_headers(token: Optional[str] = None) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "VERITY-App",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


@dataclass
class GitHubSession:
    token: str
    username: str
    avatar_url: str
    name: Optional[str]


def _derive_fernet_key(secret: str) -> bytes:
    return base64.urlsafe_b64encode(hashlib.sha256(secret.encode("utf-8")).digest())


def _get_fernet(cfg: Settings | None = None, *, required: bool = True) -> Optional[Fernet]:
    global _dev_secret_warned
    cfg = cfg or settings
    if cfg.session_secret:
        return Fernet(_derive_fernet_key(cfg.session_secret))
    if cfg.is_vercel:
        logger.error("SESSION_SECRET is required when running on Vercel.")
        if required:
            raise HTTPException(
                status_code=503,
                detail="SESSION_SECRET is not configured on the server.",
            )
        return None
    if not _dev_secret_warned:
        logger.warning(
            "SESSION_SECRET is not set; using local development fallback key. "
            "Set SESSION_SECRET before deploying to production."
        )
        _dev_secret_warned = True
    return Fernet(_derive_fernet_key(_LOCAL_DEV_SECRET))


def _use_secure_cookie(request: Request | None = None, cfg: Settings | None = None) -> bool:
    cfg = cfg or settings
    if cfg.cookie_secure or cfg.is_vercel:
        return True
    if request is not None:
        if request.url.scheme == "https":
            return True
        proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
        if proto == "https":
            return True
    return False


def encode_session(
    token: str,
    username: str,
    avatar_url: str,
    name: Optional[str],
    cfg: Settings | None = None,
) -> str:
    fernet = _get_fernet(cfg, required=True)
    assert fernet is not None
    payload = json.dumps(
        {"t": token, "u": username, "a": avatar_url, "n": name},
        separators=(",", ":"),
    ).encode("utf-8")
    return fernet.encrypt(payload).decode("ascii")


def decode_session(cookie_value: Optional[str], cfg: Settings | None = None) -> Optional[GitHubSession]:
    if not cookie_value:
        return None
    cfg = cfg or settings
    fernet = _get_fernet(cfg, required=False)
    if fernet is None:
        return None
    try:
        raw = fernet.decrypt(cookie_value.encode("ascii"), ttl=cfg.session_ttl_seconds)
        data = json.loads(raw.decode("utf-8"))
        token = data.get("t")
        if not isinstance(token, str) or not token:
            return None
        return GitHubSession(
            token=token,
            username=str(data.get("u") or ""),
            avatar_url=str(data.get("a") or ""),
            name=data.get("n"),
        )
    except (InvalidToken, ValueError, UnicodeEncodeError, TypeError, AttributeError):
        return None


def encode_oauth_state(nonce: str, cfg: Settings | None = None) -> str:
    fernet = _get_fernet(cfg, required=True)
    assert fernet is not None
    return fernet.encrypt(nonce.encode("utf-8")).decode("ascii")


def verify_oauth_state(
    query_state: Optional[str],
    cookie_token: Optional[str],
    cfg: Settings | None = None,
) -> bool:
    if not query_state or not cookie_token:
        return False
    fernet = _get_fernet(cfg, required=False)
    if fernet is None:
        return False
    try:
        expected = fernet.decrypt(cookie_token.encode("ascii"), ttl=STATE_TTL_SECONDS).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeEncodeError):
        return False
    return secrets.compare_digest(query_state, expected)


def current_session(request: Request) -> Optional[GitHubSession]:
    return decode_session(request.cookies.get(settings.session_cookie_name))


def require_session(request: Request) -> GitHubSession:
    sess = current_session(request)
    if sess is None:
        raise HTTPException(status_code=401, detail="Sign in with GitHub to continue.")
    return sess


router = APIRouter(prefix="/api/auth", tags=["auth"])


def _frontend_redirect(**params: str) -> RedirectResponse:
    query = f"?{urlencode(params)}" if params else ""
    return RedirectResponse(f"{settings.frontend_url}/{query}", status_code=302)


@router.get("/github/login")
def github_login(request: Request) -> RedirectResponse:
    if not settings.github_oauth_configured:
        raise HTTPException(
            status_code=503,
            detail="GitHub OAuth is not configured. Set GITHUB_CLIENT_ID and "
            "GITHUB_CLIENT_SECRET in backend/.env.",
        )
    nonce = secrets.token_urlsafe(32)
    sealed_state = encode_oauth_state(nonce)
    query = urlencode(
        {
            "client_id": settings.github_client_id,
            "redirect_uri": settings.github_redirect_uri,
            "scope": settings.github_oauth_scope,
            "state": nonce,
            "allow_signup": "false",
        }
    )
    response = RedirectResponse(f"{GITHUB_AUTHORIZE_URL}?{query}", status_code=302)
    response.set_cookie(
        STATE_COOKIE,
        sealed_state,
        path="/",
        max_age=STATE_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=_use_secure_cookie(request),
    )
    return response


@router.get("/github/callback")
def github_callback(
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
) -> RedirectResponse:
    secure = _use_secure_cookie(request)
    if error:
        resp = _frontend_redirect(auth_error=error)
        resp.delete_cookie(STATE_COOKIE, path="/", httponly=True, samesite="lax", secure=secure)
        return resp
    if not code or not verify_oauth_state(state, request.cookies.get(STATE_COOKIE)):
        resp = _frontend_redirect(auth_error="invalid_oauth_state")
        resp.delete_cookie(STATE_COOKIE, path="/", httponly=True, samesite="lax", secure=secure)
        return resp

    try:
        token_res = requests.post(
            GITHUB_TOKEN_URL,
            data={
                "client_id": settings.github_client_id,
                "client_secret": settings.github_client_secret,
                "code": code,
                "redirect_uri": settings.github_redirect_uri,
            },
            headers={"Accept": "application/json", "User-Agent": "VERITY-App"},
            timeout=10,
        )
        token = token_res.json().get("access_token") if token_res.ok else None
        if not token:
            return _frontend_redirect(auth_error="token_exchange_failed")

        user_res = requests.get(f"{GITHUB_API}/user", headers=github_headers(token), timeout=10)
        if user_res.status_code != 200:
            return _frontend_redirect(auth_error="github_user_fetch_failed")
        user = user_res.json()
    except (requests.RequestException, ValueError):
        return _frontend_redirect(auth_error="github_unreachable")

    sealed_session = encode_session(
        token=token,
        username=user.get("login", ""),
        avatar_url=user.get("avatar_url", ""),
        name=user.get("name"),
    )
    response = _frontend_redirect(auth="success")
    response.delete_cookie(STATE_COOKIE, path="/", httponly=True, samesite="lax", secure=secure)
    response.set_cookie(
        settings.session_cookie_name,
        sealed_session,
        path="/",
        max_age=settings.session_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=secure,
    )
    return response


@router.get("/github/me")
def github_me(request: Request) -> dict:
    sess = current_session(request)
    if sess is None:
        return {
            "authenticated": False,
            "oauth_configured": settings.github_oauth_configured,
        }
    return {
        "authenticated": True,
        "oauth_configured": True,
        "username": sess.username,
        "avatar_url": sess.avatar_url,
        "name": sess.name,
    }


@router.get("/github/repos")
def github_repos(request: Request) -> list[dict]:
    sess = require_session(request)
    repos: list[dict] = []
    try:
        for page in range(1, 4):  # up to 300 repositories
            res = requests.get(
                f"{GITHUB_API}/user/repos",
                headers=github_headers(sess.token),
                params={
                    "per_page": 100,
                    "page": page,
                    "sort": "updated",
                    "affiliation": "owner,collaborator,organization_member",
                },
                timeout=10,
            )
            if res.status_code == 401:
                raise HTTPException(status_code=401, detail="GitHub session expired.")
            if res.status_code != 200:
                raise HTTPException(
                    status_code=502,
                    detail=f"GitHub repositories API returned HTTP {res.status_code}.",
                )
            batch = res.json()
            for r in batch:
                repos.append(
                    {
                        "id": r.get("id"),
                        "full_name": r.get("full_name"),
                        "owner": (r.get("owner") or {}).get("login"),
                        "name": r.get("name"),
                        "private": bool(r.get("private")),
                        "description": r.get("description"),
                        "language": r.get("language"),
                        "updated_at": r.get("updated_at"),
                        "html_url": r.get("html_url"),
                    }
                )
            if len(batch) < 100:
                break
    except requests.RequestException:
        raise HTTPException(status_code=502, detail="Could not reach GitHub.")
    return repos


@router.post("/logout")
def logout(request: Request) -> JSONResponse:
    sess = current_session(request)
    if sess and settings.github_oauth_configured:
        # Best-effort revocation of the OAuth token so nothing lingers on GitHub's side.
        try:
            requests.delete(
                f"{GITHUB_API}/applications/{settings.github_client_id}/token",
                auth=(settings.github_client_id, settings.github_client_secret),
                json={"access_token": sess.token},
                headers=github_headers(),
                timeout=5,
            )
        except requests.RequestException:
            pass
    response = JSONResponse({"authenticated": False})
    response.delete_cookie(
        settings.session_cookie_name,
        path="/",
        httponly=True,
        samesite="lax",
        secure=_use_secure_cookie(request),
    )
    return response
