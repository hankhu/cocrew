from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cocrew.core.auth import get_current_member
from cocrew.core.database import get_db
from cocrew.core.events import event_bus
from cocrew.engine.router import get_channel_member_ids, resolve_channel
from cocrew.models.db import ChannelBlackboard, Member, utcnow
from cocrew.models.schemas import BlackboardEntryOut, BlackboardWriteRequest

router = APIRouter(prefix="/channels", tags=["blackboard"])


@router.get("/{channel_ref}/blackboard", response_model=list[BlackboardEntryOut])
async def list_blackboard(
    channel_ref: str,
    _current: Member = Depends(get_current_member),
    db: AsyncSession = Depends(get_db),
):
    channel = await resolve_channel(db, channel_ref)
    rows = list(
        (
            await db.scalars(
                select(ChannelBlackboard)
                .where(ChannelBlackboard.channel_id == channel.id)
                .order_by(ChannelBlackboard.updated_at.desc())
            )
        ).all()
    )
    return [BlackboardEntryOut.model_validate(r) for r in rows]


@router.put("/{channel_ref}/blackboard/{key}", response_model=BlackboardEntryOut)
async def write_blackboard(
    channel_ref: str,
    key: str,
    payload: BlackboardWriteRequest,
    current_member: Member = Depends(get_current_member),
    db: AsyncSession = Depends(get_db),
):
    channel = await resolve_channel(db, channel_ref)
    entry = await db.scalar(
        select(ChannelBlackboard).where(
            ChannelBlackboard.channel_id == channel.id,
            ChannelBlackboard.key == key,
        )
    )
    if entry is None:
        entry = ChannelBlackboard(
            channel_id=channel.id,
            key=key,
            value_json=payload.value_json,
            updated_by=current_member.id,
            updated_at=utcnow(),
        )
        db.add(entry)
    else:
        entry.value_json = payload.value_json
        entry.updated_by = current_member.id
        entry.updated_at = utcnow()

    await db.commit()
    await db.refresh(entry)

    out = BlackboardEntryOut.model_validate(entry)
    member_ids = await get_channel_member_ids(db, channel.id)
    await event_bus.publish_to_members(
        member_ids,
        "BLACKBOARD_UPDATED",
        {
            "channel_slug": channel.slug,
            "action": "upsert",
            "entry": out.model_dump(mode="json"),
        },
    )
    return out


@router.delete("/{channel_ref}/blackboard/{key}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_blackboard(
    channel_ref: str,
    key: str,
    _current: Member = Depends(get_current_member),
    db: AsyncSession = Depends(get_db),
):
    channel = await resolve_channel(db, channel_ref)
    entry = await db.scalar(
        select(ChannelBlackboard).where(
            ChannelBlackboard.channel_id == channel.id,
            ChannelBlackboard.key == key,
        )
    )
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Blackboard key not found"
        )
    await db.delete(entry)
    await db.commit()

    member_ids = await get_channel_member_ids(db, channel.id)
    await event_bus.publish_to_members(
        member_ids,
        "BLACKBOARD_UPDATED",
        {
            "channel_slug": channel.slug,
            "channel_id": str(channel.id),
            "action": "delete",
            "key": key,
        },
    )
