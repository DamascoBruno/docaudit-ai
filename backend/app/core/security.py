import base64
import hashlib
import hmac
import json
import secrets
import time

from fastapi import Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.database import get_db
from app.models.document import User


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=2**14,
        r=8,
        p=1,
        dklen=32,
    )
    return f"scrypt${_b64url_encode(salt)}${_b64url_encode(derived)}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt_b64, hash_b64 = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = _b64url_decode(salt_b64)
        expected = _b64url_decode(hash_b64)
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=2**14,
            r=8,
            p=1,
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except (ValueError, TypeError):
        return False


def create_access_token(user_id: str, organization_id: str, email: str) -> str:
    settings = get_settings()
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "org": organization_id,
        "email": email,
        "iat": now,
        "exp": now + settings.auth_token_expire_hours * 3600,
    }
    signing_input = (
        f"{_b64url_encode(json.dumps(header, separators=(',', ':')).encode('utf-8'))}."
        f"{_b64url_encode(json.dumps(payload, separators=(',', ':')).encode('utf-8'))}"
    )
    sig = hmac.new(
        settings.auth_secret_key.encode("utf-8"),
        signing_input.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{signing_input}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict | None:
    settings = get_settings()
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        signing_input = f"{parts[0]}.{parts[1]}"
        expected_sig = hmac.new(
            settings.auth_secret_key.encode("utf-8"),
            signing_input.encode("ascii"),
            hashlib.sha256,
        ).digest()
        provided_sig = _b64url_decode(parts[2])
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None
        payload = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except (ValueError, TypeError, KeyError):
        return None


def _extract_bearer_token(request: Request, query_token: str | None = None) -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    if query_token and query_token.strip():
        return query_token.strip()
    return None


async def get_optional_user(
    request: Request,
    token: str | None = Query(None, include_in_schema=False),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    raw_token = _extract_bearer_token(request, token)
    if not raw_token:
        return None
    payload = decode_access_token(raw_token)
    if not payload or not payload.get("sub"):
        return None
    stmt = (
        select(User)
        .where(User.id == payload["sub"])
        .options(selectinload(User.organization))
    )
    return await db.scalar(stmt)


async def get_tenant_org_id(
    user: User | None = Depends(get_optional_user),
) -> str | None:
    """
    Returns the active organization_id for tenant isolation:
    - If authenticated, returns the user's organization_id.
    - If unauthenticated and AUTH_REQUIRED=true, raises 401.
    - If unauthenticated and AUTH_REQUIRED=false, returns None (public demo workspace).
    """
    if user is not None:
        return user.organization_id
    if get_settings().auth_required:
        raise HTTPException(
            status_code=401,
            detail="Autenticação obrigatória. Faça login para acessar seus documentos.",
        )
    return None
