import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cocrew.core.config import settings
from cocrew.core.database import get_db
from cocrew.models.db import Member

AGENT_TOKEN_PREFIX = "cc_agent_"
bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return f"{salt.hex()}:{dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, dk_hex = stored_hash.split(":", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
    except ValueError:
        return False
    actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return hmac.compare_digest(actual, expected)


def generate_agent_token() -> tuple[str, str]:
    raw_token = f"{AGENT_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
    return raw_token, hash_api_token(raw_token)


def hash_api_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(member_id: uuid.UUID, member_type: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(member_id),
        "member_type": member_type,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(
            token, settings.secret_key, algorithms=[settings.jwt_algorithm]
        )
    except jwt.PyJWTError:
        return None


async def authenticate_token(db: AsyncSession, token: str) -> Member | None:
    if not token:
        return None
    if token.startswith(AGENT_TOKEN_PREFIX):
        token_hash = hash_api_token(token)
        return await db.scalar(
            select(Member).where(Member.api_token_hash == token_hash)
        )
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        return None
    try:
        member_id = uuid.UUID(payload["sub"])
    except ValueError:
        return None
    return await db.scalar(select(Member).where(Member.id == member_id))


async def _resolve_member_or_401(
    db: AsyncSession, raw_token: str | None
) -> Member:
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    member = await authenticate_token(db, raw_token)
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return member


async def get_current_member(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> Member:
    raw_token = (
        credentials.credentials
        if credentials and credentials.scheme.lower() == "bearer"
        else None
    )
    return await _resolve_member_or_401(db, raw_token)


async def get_stream_member(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    token: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> Member:
    """Allow ?token= fallback solely for SSE EventSource connections."""
    raw_token: str | None = None
    if credentials and credentials.scheme.lower() == "bearer":
        raw_token = credentials.credentials
    elif token:
        raw_token = token
    return await _resolve_member_or_401(db, raw_token)


async def require_human(
    current_member: Member = Depends(get_current_member),
) -> Member:
    if current_member.member_type != "human":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Human authorization required for this action",
        )
    return current_member
