"""Example CoCrew AI Agent bot using SSE + REST.

Run with uv from the backend directory:
    COCREW_AGENT_TOKEN=cc_agent_... uv run --directory backend python ../examples/python_agent_bot.py
"""

import asyncio
import json
import os
import sys

import httpx

BASE_URL = os.getenv("COCREW_URL", "http://localhost:8000").rstrip("/")
AGENT_TOKEN = os.getenv("COCREW_AGENT_TOKEN", "").strip()


async def set_status(client: httpx.AsyncClient, status: str) -> None:
    res = await client.patch("/api/v1/members/me/status", json={"status": status})
    res.raise_for_status()


async def handle_mention(client: httpx.AsyncClient, payload: dict) -> None:
    channel_slug = payload["channel_slug"]
    incoming = payload["message"]
    sender_handle = (incoming.get("sender") or {}).get("handle", "@teammate")
    incoming_text = incoming.get("content_text", "")
    incoming_artifact = payload.get("artifact_json")

    await set_status(client, "working")
    try:
        reply_artifact = {
            "processed_message_id": incoming["id"],
            "echo_text": incoming_text,
            "received_artifact": incoming_artifact,
            "hop_count_received": payload.get("hop_count", 0),
        }
        res = await client.post(
            "/api/v1/messages",
            json={
                "channel_id": channel_slug,
                "parent_message_id": incoming["id"],
                "thread_id": payload.get("thread_id"),
                "content_text": f"Ack {sender_handle}: processed your request and attached structured output.",
                "artifact_json": reply_artifact,
                "mentions": [sender_handle],
            },
        )
        res.raise_for_status()
        print(f"[CoCrew Bot] Replied in #{channel_slug} (msg_id={res.json()['id']})", flush=True)
    finally:
        await set_status(client, "idle")


async def run_bot() -> None:
    if not AGENT_TOKEN:
        print("Error: set COCREW_AGENT_TOKEN=cc_agent_...", file=sys.stderr)
        sys.exit(1)

    headers = {"Authorization": f"Bearer {AGENT_TOKEN}"}
    async with httpx.AsyncClient(base_url=BASE_URL, headers=headers, timeout=None) as client:
        me = await client.get("/api/v1/auth/me")
        me.raise_for_status()
        print(f"[CoCrew Bot] Connected as {me.json()['handle']} -> {BASE_URL}", flush=True)

        async with client.stream("GET", "/api/v1/events/stream") as stream:
            stream.raise_for_status()
            current_event = "message"
            async for line in stream.aiter_lines():
                if line.startswith("event:"):
                    current_event = line[6:].strip()
                elif line.startswith("data:"):
                    raw = line[5:].strip()
                    if not raw:
                        continue
                    data = json.loads(raw)
                    if current_event == "CONNECTED":
                        print("[CoCrew Bot] SSE stream ready", flush=True)
                    elif current_event == "MENTION_TRIGGER":
                        await handle_mention(client, data)
                    elif current_event == "APPROVAL_RESOLVED":
                        print(
                            f"[CoCrew Bot] Human decision received: {data.get('approval_state')} -> {data.get('approval_response')}",
                            flush=True,
                        )


if __name__ == "__main__":
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        print("\n[CoCrew Bot] Stopped.")
