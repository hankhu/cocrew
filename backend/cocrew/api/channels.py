import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from cocrew.core.auth import get_current_member
from cocrew.core.database import get_db
from cocrew.core.events import event_bus
from cocrew.engine.router import ensure_channel_membership, resolve_channel
from cocrew.models.db import Channel, ChannelMember, Member, Message
from cocrew.models.schemas import ChannelCreateRequest, ChannelOut, MemberOut, MessageOut

router = APIRouter(prefix="/channels", tags=["channels"])


@router.get("", response_model=list[ChannelOut])
async def list_channels(
    _current: Member = Depends(get_current_member),
    db: AsyncSession = Depends(get_db),
):
    rows = list(
        (await db.scalars(select(Channel).order_by(Channel.created_at.asc()))).all()
    )
    return [ChannelOut.model_validate(c) for c in rows]


@router.post("", response_model=ChannelOut, status_code=status.HTTP_201_CREATED)
async def create_channel(
    payload: ChannelCreateRequest,
    current_member: Member = Depends(get_current_member),
    db: AsyncSession = Depends(get_db),
):
    existing = await db.scalar(select(Channel).where(Channel.slug == payload.slug))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Channel #{payload.slug} already exists",
        )

    channel = Channel(
        slug=payload.slug,
        name=payload.name,
        description=payload.description,
        is_dm=payload.is_dm,
    )
    db.add(channel)
    await db.flush()

    if payload.is_dm:
        db.add(ChannelMember(channel_id=channel.id, member_id=current_member.id))
    else:
        members = list((await db.scalars(select(Member))).all())
        for m in members:
            db.add(ChannelMember(channel_id=channel.id, member_id=m.id))

    await db.commit()
    await db.refresh(channel)

    ch_out = ChannelOut.model_validate(channel)
    await event_bus.publish_all(
        "CHANNEL_CREATED", {"channel": ch_out.model_dump(mode="json")}
    )
    return ch_out


@router.get("/{channel_ref}/members", response_model=list[MemberOut])
async def get_channel_members(
    channel_ref: str,
    _current: Member = Depends(get_current_member),
    db: AsyncSession = Depends(get_db),
):
    channel = await resolve_channel(db, channel_ref)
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
    return [MemberOut.model_validate(m) for m in rows]


@router.post("/{channel_ref}/join", status_code=status.HTTP_204_NO_CONTENT)
async def join_channel(
    channel_ref: str,
    current_member: Member = Depends(get_current_member),
    db: AsyncSession = Depends(get_db),
):
    channel = await resolve_channel(db, channel_ref)
    await ensure_channel_membership(db, channel.id, current_member.id)
    await db.commit()


@router.get("/{channel_ref}/messages", response_model=list[MessageOut])
async def get_channel_messages(
    channel_ref: str,
    limit: int = Query(default=50, ge=1, le=200),
    thread_id: uuid.UUID | None = Query(default=None),
    _current: Member = Depends(get_current_member),
    db: AsyncSession = Depends(get_db),
):
    channel = await resolve_channel(db, channel_ref)
    stmt = select(Message).where(Message.channel_id == channel.id)
    if thread_id is not None:
        stmt = stmt.where(
            (Message.thread_id == thread_id) | (Message.id == thread_id)
        )
    stmt = stmt.order_by(desc(Message.created_at)).limit(limit)
    rows = list((await db.scalars(stmt)).all())
    rows.reverse()
    return [MessageOut.model_validate(m) for m in rows]
