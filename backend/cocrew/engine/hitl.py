import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cocrew.core.events import event_bus
from cocrew.engine.router import (
    ensure_channel_membership,
    extract_mentions,
    get_channel_member_ids,
    serialize_message,
)
from cocrew.models.db import Channel, Member, Message
from cocrew.models.schemas import normalize_handle


async def create_ask_human(
    db: AsyncSession,
    agent: Member,
    channel: Channel,
    question: str,
    target_human_handle: str,
    options: list[str] | None = None,
    artifact_json: dict[str, Any] | None = None,
    thread_id: uuid.UUID | None = None,
) -> Message:
    await ensure_channel_membership(db, channel.id, agent.id)
    resolved_options = options if options else ["Approve", "Reject"]
    normalized_target = normalize_handle(target_human_handle)
    mentions = extract_mentions(question, [normalized_target])

    msg = Message(
        channel_id=channel.id,
        thread_id=thread_id,
        sender_id=agent.id,
        msg_type="ask_human",
        content_text=question,
        artifact_json=artifact_json,
        mentions=mentions,
        hop_count=0,
        approval_state="pending",
        approval_options=resolved_options,
    )
    db.add(msg)

    agent.status = "blocked"
    await db.commit()
    await db.refresh(msg)
    await db.refresh(agent)

    member_ids = await get_channel_member_ids(db, channel.id)
    await event_bus.publish_to_members(
        member_ids,
        "MESSAGE_CREATED",
        {"channel_slug": channel.slug, "message": serialize_message(msg)},
    )
    await event_bus.publish_all(
        "PRESENCE_CHANGED",
        {
            "member_id": str(agent.id),
            "handle": agent.handle,
            "status": agent.status,
        },
    )
    return msg


async def resolve_ask_human(
    db: AsyncSession,
    human: Member,
    message_id: uuid.UUID,
    option: str | None = None,
    reply_text: str | None = None,
) -> Message:
    msg = await db.scalar(select(Message).where(Message.id == message_id))
    if msg is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Message not found"
        )
    if msg.msg_type != "ask_human":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Target message is not an ask_human card",
        )
    if msg.approval_state != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"ask_human card is already resolved ({msg.approval_state})",
        )

    channel = await db.scalar(select(Channel).where(Channel.id == msg.channel_id))
    if channel is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found"
        )

    opt_clean = option.strip() if option else None
    opt_lower = opt_clean.lower() if opt_clean else ""
    if opt_lower in ("approve", "approved"):
        new_state = "approved"
    elif opt_lower in ("reject", "rejected"):
        new_state = "rejected"
    else:
        new_state = "answered"

    msg.approval_state = new_state
    msg.approval_response = {
        "option": opt_clean,
        "reply_text": reply_text.strip() if reply_text else None,
        "resolved_by": human.handle,
        "resolved_by_id": str(human.id),
        "resolved_at": datetime.now(timezone.utc).isoformat(),
    }
    msg.hop_count = 0

    waiting_agent = await db.scalar(select(Member).where(Member.id == msg.sender_id))
    if waiting_agent is not None:
        waiting_agent.status = "idle"

    await db.commit()
    await db.refresh(msg)
    if waiting_agent is not None:
        await db.refresh(waiting_agent)

    msg_payload = serialize_message(msg)
    member_ids = await get_channel_member_ids(db, channel.id)

    await event_bus.publish_to_members(
        member_ids,
        "MESSAGE_UPDATED",
        {"channel_slug": channel.slug, "message": msg_payload},
    )
    if waiting_agent is not None:
        await event_bus.publish_all(
            "PRESENCE_CHANGED",
            {
                "member_id": str(waiting_agent.id),
                "handle": waiting_agent.handle,
                "status": waiting_agent.status,
            },
        )
        await event_bus.publish_to_member(
            waiting_agent.id,
            "APPROVAL_RESOLVED",
            {
                "channel_id": str(channel.id),
                "channel_slug": channel.slug,
                "message_id": str(msg.id),
                "approval_state": msg.approval_state,
                "approval_response": msg.approval_response,
                "message": msg_payload,
            },
        )
    return msg
