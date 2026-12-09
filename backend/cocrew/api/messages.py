import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from cocrew.core.auth import get_current_member, require_human
from cocrew.core.database import get_db
from cocrew.engine.hitl import create_ask_human, resolve_ask_human
from cocrew.engine.router import create_message, replay_message, resolve_channel
from cocrew.models.db import Member
from cocrew.models.schemas import (
    MessageCreateRequest,
    MessageOut,
    ReplayMessageRequest,
    ResolveAskHumanRequest,
)

router = APIRouter(prefix="/messages", tags=["messages"])


@router.post("", response_model=MessageOut, status_code=status.HTTP_201_CREATED)
async def post_message(
    payload: MessageCreateRequest,
    current_member: Member = Depends(get_current_member),
    db: AsyncSession = Depends(get_db),
):
    channel = await resolve_channel(db, payload.channel_id or "")

    if payload.msg_type == "ask_human":
        if not payload.target_human_handle:
            # Fallback to first @mention if present
            if payload.mentions:
                target = payload.mentions[0]
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="target_human_handle is required for ask_human messages",
                )
        else:
            target = payload.target_human_handle
        msg = await create_ask_human(
            db=db,
            agent=current_member,
            channel=channel,
            question=payload.content_text or "",
            target_human_handle=target,
            options=payload.approval_options,
            artifact_json=payload.artifact_json,
            thread_id=payload.thread_id,
        )
        return MessageOut.model_validate(msg)

    msg = await create_message(
        db=db,
        sender=current_member,
        channel=channel,
        content_text=payload.content_text or "",
        artifact_json=payload.artifact_json,
        mentions=payload.mentions,
        thread_id=payload.thread_id,
        msg_type=payload.msg_type,
        approval_options=payload.approval_options,
        parent_message_id=payload.parent_message_id,
    )
    return MessageOut.model_validate(msg)


@router.post("/{message_id}/resolve", response_model=MessageOut)
async def resolve_message(
    message_id: uuid.UUID,
    payload: ResolveAskHumanRequest,
    human: Member = Depends(require_human),
    db: AsyncSession = Depends(get_db),
):
    msg = await resolve_ask_human(
        db=db,
        human=human,
        message_id=message_id,
        option=payload.option,
        reply_text=payload.reply_text,
    )
    return MessageOut.model_validate(msg)


@router.patch("/{message_id}/replay", response_model=MessageOut)
async def replay_message_endpoint(
    message_id: uuid.UUID,
    payload: ReplayMessageRequest,
    human: Member = Depends(require_human),
    db: AsyncSession = Depends(get_db),
):
    msg = await replay_message(
        db=db,
        actor_human=human,
        message_id=message_id,
        artifact_json=payload.artifact_json,
        mentions=payload.mentions,
        content_text=payload.content_text,
    )
    return MessageOut.model_validate(msg)
