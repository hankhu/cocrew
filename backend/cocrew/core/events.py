import asyncio
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from cocrew.models.db import Member


@dataclass
class Subscriber:
    member_id: uuid.UUID
    member_type: str
    handle: str
    queue: asyncio.Queue[dict[str, Any]] = field(default_factory=asyncio.Queue)


class EventBus:
    """In-memory asyncio.Queue Pub/Sub bus keyed by member_id."""

    def __init__(self) -> None:
        self._subscribers: dict[uuid.UUID, list[Subscriber]] = {}

    def subscribe(self, member: Member) -> Subscriber:
        sub = Subscriber(
            member_id=member.id,
            member_type=member.member_type,
            handle=member.handle,
        )
        self._subscribers.setdefault(member.id, []).append(sub)
        return sub

    def unsubscribe(self, sub: Subscriber) -> None:
        subs = self._subscribers.get(sub.member_id)
        if not subs:
            return
        try:
            subs.remove(sub)
        except ValueError:
            pass
        if not subs:
            self._subscribers.pop(sub.member_id, None)

    def reset(self) -> None:
        self._subscribers.clear()

    @staticmethod
    def _build_envelope(event_type: str, data: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "event": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **data,
        }
        return {"event": event_type, "data": json.dumps(payload, default=str)}

    async def publish_to_member(
        self, member_id: uuid.UUID, event_type: str, data: dict[str, Any]
    ) -> None:
        envelope = self._build_envelope(event_type, data)
        for sub in list(self._subscribers.get(member_id, [])):
            await sub.queue.put(envelope)

    async def publish_to_members(
        self,
        member_ids: list[uuid.UUID],
        event_type: str,
        data: dict[str, Any],
        humans_only: bool = False,
    ) -> None:
        envelope = self._build_envelope(event_type, data)
        seen: set[uuid.UUID] = set()
        for mid in member_ids:
            if mid in seen:
                continue
            seen.add(mid)
            for sub in list(self._subscribers.get(mid, [])):
                if humans_only and sub.member_type != "human":
                    continue
                await sub.queue.put(envelope)

    async def publish_all(
        self, event_type: str, data: dict[str, Any], humans_only: bool = False
    ) -> None:
        envelope = self._build_envelope(event_type, data)
        for subs in list(self._subscribers.values()):
            for sub in list(subs):
                if humans_only and sub.member_type != "human":
                    continue
                await sub.queue.put(envelope)


event_bus = EventBus()
