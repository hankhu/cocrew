from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cocrew.core.auth import generate_agent_token, get_current_member, require_human
from cocrew.core.database import get_db
from cocrew.core.events import event_bus
from cocrew.models.db import Channel, ChannelMember, Member
from cocrew.models.schemas import (
    AgentCreateRequest,
    AgentCreateResponse,
    MemberOut,
    StatusUpdateRequest,
)

router = APIRouter(tags=["members"])


@router.post(
    "/agents", response_model=AgentCreateResponse, status_code=status.HTTP_201_CREATED
)
async def create_agent(
    payload: AgentCreateRequest,
    _human: Member = Depends(require_human),
    db: AsyncSession = Depends(get_db),
):
    existing = await db.scalar(
        select(Member).where(func.lower(Member.handle) == payload.handle.lower())
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Handle {payload.handle} already exists",
        )

    raw_token, token_hash = generate_agent_token()
    agent = Member(
        handle=payload.handle,
        display_name=payload.display_name,
        member_type="agent",
        role_tag=payload.role_tag,
        bio=payload.bio,
        status="idle",
        api_token_hash=token_hash,
    )
    db.add(agent)
    await db.flush()

    public_channels = list(
        (await db.scalars(select(Channel).where(Channel.is_dm.is_(False)))).all()
    )
    for ch in public_channels:
        db.add(ChannelMember(channel_id=ch.id, member_id=agent.id))

    await db.commit()
    await db.refresh(agent)

    agent_out = MemberOut.model_validate(agent)
    await event_bus.publish_all(
        "MEMBER_CREATED", {"member": agent_out.model_dump(mode="json")}
    )
    return AgentCreateResponse(member=agent_out, token=raw_token)


@router.get("/members", response_model=list[MemberOut])
async def list_members(
    _current: Member = Depends(get_current_member),
    db: AsyncSession = Depends(get_db),
):
    rows = list((await db.scalars(select(Member).order_by(Member.created_at.asc()))).all())
    return [MemberOut.model_validate(m) for m in rows]


@router.patch("/members/me/status", response_model=MemberOut)
async def update_my_status(
    payload: StatusUpdateRequest,
    current_member: Member = Depends(get_current_member),
    db: AsyncSession = Depends(get_db),
):
    current_member.status = payload.status
    await db.commit()
    await db.refresh(current_member)

    await event_bus.publish_all(
        "PRESENCE_CHANGED",
        {
            "member_id": str(current_member.id),
            "handle": current_member.handle,
            "status": current_member.status,
        },
    )
    return MemberOut.model_validate(current_member)
