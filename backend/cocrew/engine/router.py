import re
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cocrew.core.config import settings
from cocrew.core.events import event_bus
from cocrew.models.db import Channel, ChannelMember, Member, Message
from cocrew.models.schemas import MessageOut, normalize_handle

MENTION_RE = re.compile(r"@([A-Za-z0-9_-]{1,62})")


def serialize_message(msg: Message) -> dict[str, Any]:
    return MessageOut.model_validate(msg).model_dump(mode="json")


def extract_mentions(
    content_text: str, explicit_mentions: list[str] | None = None
) -> list[str]:
    found: list[str] = []
    seen_lower: set[str] = set()

    def _add(raw: str) -> None:
        try:
            normalized = normalize_handle(raw)
        except ValueError:
            return
        key = normalized.lower()
        if key not in seen_lower:
            seen_lower.add(key)
            found.append(normalized)

    for m in MENTION_RE.findall(content_text or ""):
        _add(m)
    for raw in explicit_mentions or []:
        _add(raw)
    return found


async def resolve_channel(db: AsyncSession, channel_ref: str) -> Channel:
    ref = channel_ref.strip()
    channel: Channel | None = None
    try:
        uid = uuid.UUID(ref)
        channel = await db.scalar(select(Channel).where(Channel.id == uid))
    except ValueError:
        pass
    if channel is None:
        slug = ref.lower().lstrip("#")
        channel = await db.scalar(select(Channel).where(Channel.slug == slug))
    if channel is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Channel '{channel_ref}' not found",
        )
    return channel


async def get_channel_member_ids(
    db: AsyncSession, channel_id: uuid.UUID
) -> list[uuid.UUID]:
    rows = await db.scalars(
        select(ChannelMember.member_id).where(ChannelMember.channel_id == channel_id)
    )
    member_ids = list(rows.all())
    if not member_ids:
        # Fallback to all workspace members if channel has no explicit membership rows
        all_rows = await db.scalars(select(Member.id))
        member_ids = list(all_rows.all())
    return member_ids


async def ensure_channel_membership(
    db: AsyncSession, channel_id: uuid.UUID, member_id: uuid.UUID
) -> None:
    existing = await db.scalar(
        select(ChannelMember).where(
            ChannelMember.channel_id == channel_id,
            ChannelMember.member_id == member_id,
        )
    )
    if existing is None:
        db.add(ChannelMember(channel_id=channel_id, member_id=member_id))


async def get_recent_context(
    db: AsyncSession,
    channel_id: uuid.UUID,
    thread_id: uuid.UUID | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    stmt = select(Message).where(Message.channel_id == channel_id)
    if thread_id is not None:
        stmt = stmt.where(
            (Message.thread_id == thread_id) | (Message.id == thread_id)
        )
    stmt = stmt.order_by(desc(Message.created_at)).limit(limit)
    rows = list((await db.scalars(stmt)).all())
    rows.reverse()
    return [serialize_message(m) for m in rows]


async def _compute_agent_hop_count(
    db: AsyncSession,
    channel_id: uuid.UUID,
    thread_id: uuid.UUID | None,
    parent_message_id: uuid.UUID | None,
) -> int:
    parent_hop = 0
    if parent_message_id is not None:
        parent = await db.scalar(
            select(Message).where(
                Message.id == parent_message_id, Message.channel_id == channel_id
            )
        )
        if parent is not None:
            parent_hop = parent.hop_count
    else:
        stmt = select(Message).where(Message.channel_id == channel_id)
        if thread_id is not None:
            stmt = stmt.where(
                (Message.thread_id == thread_id) | (Message.id == thread_id)
            )
        else:
            stmt = stmt.where(Message.thread_id.is_(None))
        latest = await db.scalar(stmt.order_by(desc(Message.created_at)).limit(1))
        if latest is not None:
            parent_hop = latest.hop_count
    return parent_hop + 1 if parent_hop > 0 else 1


async def _emit_mention_triggers(
    db: AsyncSession,
    channel: Channel,
    msg: Message,
    mentioned_handles: list[str],
) -> None:
    if not mentioned_handles:
        return
    lower_handles = [h.lower() for h in mentioned_handles]
    mentioned_members = list(
        (
            await db.scalars(
                select(Member).where(func.lower(Member.handle).in_(lower_handles))
            )
        ).all()
    )
    targets = [
        m
        for m in mentioned_members
        if m.id != msg.sender_id and m.member_type == "agent"
    ]
    if not targets:
        return

    context_messages = await get_recent_context(
        db, channel.id, thread_id=msg.thread_id, limit=10
    )
    msg_data = serialize_message(msg)
    for target in targets:
        await event_bus.publish_to_member(
            target.id,
            "MENTION_TRIGGER",
            {
                "channel_id": str(channel.id),
                "channel_slug": channel.slug,
                "thread_id": str(msg.thread_id) if msg.thread_id else None,
                "target_handle": target.handle,
                "message": msg_data,
                "artifact_json": msg.artifact_json,
                "hop_count": msg.hop_count,
                "context_messages": context_messages,
            },
        )


async def create_message(
    db: AsyncSession,
    sender: Member,
    channel: Channel,
    content_text: str,
    artifact_json: dict[str, Any] | None = None,
    mentions: list[str] | None = None,
    thread_id: uuid.UUID | None = None,
    msg_type: str | None = None,
    approval_options: list[str] | None = None,
    parent_message_id: uuid.UUID | None = None,
) -> Message:
    await ensure_channel_membership(db, channel.id, sender.id)

    parsed_mentions = extract_mentions(content_text, mentions)

    if sender.member_type == "human":
        hop_count = 0
    else:
        hop_count = await _compute_agent_hop_count(
            db, channel.id, thread_id, parent_message_id
        )

    loop_guard_triggered = (
        sender.member_type == "agent" and hop_count > settings.max_agent_hops
    )

    if loop_guard_triggered:
        resolved_msg_type = "system"
        warning_banner = (
            f"\n\n⚠️ Loop Guard triggered: Agent-to-agent relay paused after "
            f"{settings.max_agent_hops} hops. Human intervention required."
        )
        final_text = f"{content_text.rstrip()}{warning_banner}".strip()
    else:
        if msg_type in ("text", "artifact", "ask_human", "system"):
            resolved_msg_type = msg_type
        elif artifact_json is not None:
            resolved_msg_type = "artifact"
        else:
            resolved_msg_type = "text"
        final_text = content_text

    msg = Message(
        channel_id=channel.id,
        thread_id=thread_id,
        sender_id=sender.id,
        msg_type=resolved_msg_type,
        content_text=final_text,
        artifact_json=artifact_json,
        mentions=parsed_mentions,
        hop_count=hop_count,
        approval_state="pending" if resolved_msg_type == "ask_human" else "none",
        approval_options=approval_options,
    )
    db.add(msg)
    await db.commit()
    await db.refresh(msg)

    member_ids = await get_channel_member_ids(db, channel.id)
    msg_payload = serialize_message(msg)

    if loop_guard_triggered:
        await event_bus.publish_to_members(
            member_ids,
            "MESSAGE_CREATED",
            {"channel_slug": channel.slug, "message": msg_payload},
            humans_only=True,
        )
        return msg

    await event_bus.publish_to_members(
        member_ids,
        "MESSAGE_CREATED",
        {"channel_slug": channel.slug, "message": msg_payload},
        humans_only=False,
    )
    await _emit_mention_triggers(db, channel, msg, parsed_mentions)
    return msg


async def replay_message(
    db: AsyncSession,
    actor_human: Member,
    message_id: uuid.UUID,
    artifact_json: dict[str, Any] | None = None,
    mentions: list[str] | None = None,
    content_text: str | None = None,
) -> Message:
    msg = await db.scalar(select(Message).where(Message.id == message_id))
    if msg is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Message not found"
        )
    channel = await db.scalar(select(Channel).where(Channel.id == msg.channel_id))
    if channel is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found"
        )

    if artifact_json is not None:
        msg.artifact_json = artifact_json
    if content_text is not None:
        msg.content_text = content_text
    if mentions is not None:
        msg.mentions = extract_mentions(msg.content_text, mentions)
    else:
        msg.mentions = extract_mentions(msg.content_text, msg.mentions)

    msg.hop_count = 0
    if msg.msg_type == "system" and msg.artifact_json is not None:
        msg.msg_type = "artifact"

    await db.commit()
    await db.refresh(msg)

    member_ids = await get_channel_member_ids(db, channel.id)
    await event_bus.publish_to_members(
        member_ids,
        "MESSAGE_UPDATED",
        {
            "channel_slug": channel.slug,
            "replayed_by": actor_human.handle,
            "message": serialize_message(msg),
        },
    )
    await _emit_mention_triggers(db, channel, msg, msg.mentions)
    return msg
