import contextvars
import uuid
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy import desc, select
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from cocrew.core import database as db_module
from cocrew.core.auth import authenticate_token
from cocrew.core.events import event_bus
from cocrew.engine.hitl import create_ask_human as engine_create_ask_human
from cocrew.engine.router import (
    create_message as engine_create_message,
    get_channel_member_ids,
    resolve_channel,
)
from cocrew.models.db import ChannelBlackboard, ChannelMember, Member, Message, utcnow

current_mcp_member_id: contextvars.ContextVar[uuid.UUID | None] = (
    contextvars.ContextVar("current_mcp_member_id", default=None)
)

mcp = FastMCP(
    "CoCrew",
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


def _parse_optional_uuid(raw: str | None, field_name: str) -> uuid.UUID | None:
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned or cleaned.lower() in ("null", "none"):
        return None
    try:
        return uuid.UUID(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid {field_name} UUID: '{raw}'") from exc


async def _get_calling_member() -> Member:
    member_id = current_mcp_member_id.get()
    if member_id is None:
        raise ValueError("Unauthenticated MCP request: missing agent context")
    async with db_module.async_session_factory() as db:
        member = await db.scalar(select(Member).where(Member.id == member_id))
        if member is None:
            raise ValueError("Authenticated member no longer exists")
        return member


@mcp.tool()
async def list_team_members(channel_slug: str) -> list[dict[str, Any]]:
    """Return all humans & agents in the channel with handle, role_tag, bio, and live status."""
    async with db_module.async_session_factory() as db:
        channel = await resolve_channel(db, channel_slug)
        rows = list(
            (
                await db.scalars(
                    select(Member)
                    .join(ChannelMember, ChannelMember.member_id == Member.id)
                    .where(ChannelMember.channel_id == channel.id)
                    .order_by(Member.created_at.asc())
                )
            ).all()
        )
        if not rows:
            rows = list(
                (await db.scalars(select(Member).order_by(Member.created_at.asc()))).all()
            )
        return [
            {
                "id": str(m.id),
                "handle": m.handle,
                "display_name": m.display_name,
                "member_type": m.member_type,
                "role_tag": m.role_tag,
                "bio": m.bio,
                "status": m.status,
            }
            for m in rows
        ]


@mcp.tool()
async def read_channel_history(
    channel_slug: str, limit: int = 20, thread_id: str | None = None
) -> list[dict[str, Any]]:
    """Read recent messages including content_text, artifact_json, and approval_state."""
    clamped_limit = max(1, min(limit, 100))
    parsed_thread_id = _parse_optional_uuid(thread_id, "thread_id")

    async with db_module.async_session_factory() as db:
        channel = await resolve_channel(db, channel_slug)
        stmt = select(Message).where(Message.channel_id == channel.id)
        if parsed_thread_id is not None:
            stmt = stmt.where(
                (Message.thread_id == parsed_thread_id)
                | (Message.id == parsed_thread_id)
            )
        stmt = stmt.order_by(desc(Message.created_at)).limit(clamped_limit)
        rows = list((await db.scalars(stmt)).all())
        rows.reverse()
        return [
            {
                "id": str(m.id),
                "channel_id": str(m.channel_id),
                "thread_id": str(m.thread_id) if m.thread_id else None,
                "sender_handle": m.sender.handle if m.sender else None,
                "sender_type": m.sender.member_type if m.sender else None,
                "msg_type": m.msg_type,
                "content_text": m.content_text,
                "artifact_json": m.artifact_json,
                "mentions": m.mentions,
                "hop_count": m.hop_count,
                "approval_state": m.approval_state,
                "approval_options": m.approval_options,
                "approval_response": m.approval_response,
                "created_at": m.created_at.isoformat(),
            }
            for m in rows
        ]


@mcp.tool()
async def send_message(
    channel_slug: str,
    text: str,
    mentions: list[str] = [],
    artifact: dict[str, Any] | None = None,
    thread_id: str | None = None,
) -> dict[str, Any]:
    """Post a dual-payload message (Markdown + optional JSON artifact) and trigger mentioned teammates."""
    caller = await _get_calling_member()
    parsed_thread_id = _parse_optional_uuid(thread_id, "thread_id")

    async with db_module.async_session_factory() as db:
        sender = await db.scalar(select(Member).where(Member.id == caller.id))
        if sender is None:
            raise ValueError("Calling member not found")
        channel = await resolve_channel(db, channel_slug)
        msg = await engine_create_message(
            db=db,
            sender=sender,
            channel=channel,
            content_text=text,
            artifact_json=artifact,
            mentions=mentions,
            thread_id=parsed_thread_id,
        )
        return {
            "message_id": str(msg.id),
            "channel_slug": channel.slug,
            "msg_type": msg.msg_type,
            "hop_count": msg.hop_count,
            "mentions": msg.mentions,
            "created_at": msg.created_at.isoformat(),
        }


@mcp.tool()
async def ask_human(
    channel_slug: str,
    question: str,
    target_human_handle: str,
    options: list[str] = ["Approve", "Reject"],
) -> dict[str, Any]:
    """Send an interactive ask_human card, set agent status to blocked, and return message_id."""
    caller = await _get_calling_member()

    async with db_module.async_session_factory() as db:
        agent = await db.scalar(select(Member).where(Member.id == caller.id))
        if agent is None:
            raise ValueError("Calling member not found")
        channel = await resolve_channel(db, channel_slug)
        msg = await engine_create_ask_human(
            db=db,
            agent=agent,
            channel=channel,
            question=question,
            target_human_handle=target_human_handle,
            options=options,
        )
        return {
            "message_id": str(msg.id),
            "approval_state": msg.approval_state,
            "agent_status": agent.status,
            "options": msg.approval_options,
        }


@mcp.tool()
async def blackboard_rw(
    channel_slug: str,
    action: Literal["read", "write"],
    key: str,
    value: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Read or update shared JSON context for the channel."""
    caller = await _get_calling_member()

    async with db_module.async_session_factory() as db:
        channel = await resolve_channel(db, channel_slug)
        entry = await db.scalar(
            select(ChannelBlackboard).where(
                ChannelBlackboard.channel_id == channel.id,
                ChannelBlackboard.key == key,
            )
        )
        if action == "read":
            if entry is None:
                return {"found": False, "channel_slug": channel.slug, "key": key, "value": None}
            return {
                "found": True,
                "channel_slug": channel.slug,
                "key": entry.key,
                "value": entry.value_json,
                "updated_at": entry.updated_at.isoformat(),
            }

        if value is None:
            raise ValueError("value must be provided when action='write'")

        if entry is None:
            entry = ChannelBlackboard(
                channel_id=channel.id,
                key=key,
                value_json=value,
                updated_by=caller.id,
                updated_at=utcnow(),
            )
            db.add(entry)
        else:
            entry.value_json = value
            entry.updated_by = caller.id
            entry.updated_at = utcnow()

        await db.commit()
        await db.refresh(entry)

        member_ids = await get_channel_member_ids(db, channel.id)
        await event_bus.publish_to_members(
            member_ids,
            "BLACKBOARD_UPDATED",
            {
                "channel_slug": channel.slug,
                "action": "upsert",
                "entry": {
                    "channel_id": str(entry.channel_id),
                    "key": entry.key,
                    "value_json": entry.value_json,
                    "updated_by": str(entry.updated_by) if entry.updated_by else None,
                    "updated_at": entry.updated_at.isoformat(),
                },
            },
        )
        return {
            "found": True,
            "channel_slug": channel.slug,
            "key": entry.key,
            "value": entry.value_json,
            "updated_at": entry.updated_at.isoformat(),
        }


class MCPBearerAuthMiddleware:
    """ASGI middleware authenticating Bearer tokens on the mounted MCP SSE app."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        auth_bytes = headers.get(b"authorization", b"")
        auth_header = auth_bytes.decode("latin-1").strip()

        raw_token = ""
        if auth_header.lower().startswith("bearer "):
            raw_token = auth_header[7:].strip()

        if not raw_token:
            res = JSONResponse(
                {"detail": "Missing Authorization: Bearer <AGENT_TOKEN> header"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await res(scope, receive, send)
            return

        async with db_module.async_session_factory() as db:
            member = await authenticate_token(db, raw_token)

        if member is None:
            res = JSONResponse(
                {"detail": "Invalid or expired MCP Bearer token"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await res(scope, receive, send)
            return

        token_ctx = current_mcp_member_id.set(member.id)
        try:
            await self.app(scope, receive, send)
        finally:
            current_mcp_member_id.reset(token_ctx)


def create_mcp_asgi_app() -> ASGIApp:
    # FastAPI app.mount("/mcp", ...) sets scope["root_path"] = "/mcp",
    # and SseServerTransport prepends root_path to message_path automatically.
    return MCPBearerAuthMiddleware(mcp.sse_app(mount_path="/"))
