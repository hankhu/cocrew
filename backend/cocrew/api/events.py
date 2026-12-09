import asyncio
import json

from fastapi import APIRouter, Depends, Request
from sse_starlette.sse import EventSourceResponse

from cocrew.core.auth import get_current_member
from cocrew.core.events import event_bus
from cocrew.models.db import Member

router = APIRouter(prefix="/events", tags=["events"])


@router.get("/stream")
async def event_stream(
    request: Request,
    current_member: Member = Depends(get_current_member),
):
    subscriber = event_bus.subscribe(current_member)

    async def generator():
        try:
            yield {
                "event": "CONNECTED",
                "data": json.dumps(
                    {
                        "event": "CONNECTED",
                        "member_id": str(current_member.id),
                        "handle": current_member.handle,
                        "member_type": current_member.member_type,
                    }
                ),
            }
            while True:
                if await request.is_disconnected():
                    break
                try:
                    item = await asyncio.wait_for(subscriber.queue.get(), timeout=1.0)
                    yield item
                except asyncio.TimeoutError:
                    continue
        finally:
            event_bus.unsubscribe(subscriber)

    return EventSourceResponse(generator(), ping=15)
