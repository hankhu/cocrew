from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cocrew.core.auth import (
    create_access_token,
    get_current_member,
    hash_password,
    verify_password,
)
from cocrew.core.database import get_db
from cocrew.core.events import event_bus
from cocrew.models.db import Channel, ChannelMember, Member
from cocrew.models.schemas import AuthResponse, LoginRequest, MemberOut, RegisterRequest

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)):
    existing = await db.scalar(
        select(Member).where(func.lower(Member.handle) == payload.handle.lower())
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Handle {payload.handle} is already taken",
        )

    member = Member(
        handle=payload.handle,
        display_name=payload.display_name,
        member_type="human",
        role_tag=payload.role_tag,
        bio=payload.bio,
        status="idle",
        password_hash=hash_password(payload.password),
    )
    db.add(member)
    await db.flush()

    public_channels = list(
        (await db.scalars(select(Channel).where(Channel.is_dm.is_(False)))).all()
    )
    for ch in public_channels:
        db.add(ChannelMember(channel_id=ch.id, member_id=member.id))

    await db.commit()
    await db.refresh(member)

    member_out = MemberOut.model_validate(member)
    await event_bus.publish_all(
        "MEMBER_CREATED", {"member": member_out.model_dump(mode="json")}
    )

    token = create_access_token(member.id, member.member_type)
    return AuthResponse(access_token=token, member=member_out)


@router.post("/login", response_model=AuthResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)):
    member = await db.scalar(
        select(Member).where(func.lower(Member.handle) == payload.handle.lower())
    )
    if (
        member is None
        or member.member_type != "human"
        or not member.password_hash
        or not verify_password(payload.password, member.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid handle or password",
        )

    if member.status == "offline":
        member.status = "idle"
        await db.commit()
        await db.refresh(member)

    token = create_access_token(member.id, member.member_type)
    return AuthResponse(access_token=token, member=MemberOut.model_validate(member))


@router.get("/me", response_model=MemberOut)
async def me(current_member: Member = Depends(get_current_member)):
    return MemberOut.model_validate(current_member)
