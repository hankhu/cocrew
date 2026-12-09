import asyncio
import json

import httpx


async def _read_sse_events(
    stream_resp: httpx.Response, expected_events: set[str], collected: list[dict]
) -> None:
    current_event = "message"
    async for line in stream_resp.aiter_lines():
        if line.startswith("event:"):
            current_event = line[len("event:") :].strip()
        elif line.startswith("data:"):
            raw = line[len("data:") :].strip()
            if not raw:
                continue
            data = json.loads(raw)
            collected.append({"event": current_event, "data": data})
            if current_event in expected_events:
                return


async def _setup_workspace(client: httpx.AsyncClient) -> dict:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "handle": "alice",
            "display_name": "Alice",
            "password": "secret-password",
            "role_tag": "Product Manager",
        },
    )
    assert reg.status_code == 201, reg.text
    human_jwt = reg.json()["access_token"]
    human_member = reg.json()["member"]

    agent_a_res = await client.post(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {human_jwt}"},
        json={
            "handle": "AgentA",
            "display_name": "Agent A",
            "role_tag": "Data Analyst",
        },
    )
    assert agent_a_res.status_code == 201, agent_a_res.text
    agent_a_token = agent_a_res.json()["token"]
    assert agent_a_token.startswith("cc_agent_")

    agent_b_res = await client.post(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {human_jwt}"},
        json={
            "handle": "AgentB",
            "display_name": "Agent B",
            "role_tag": "Risk Reviewer",
        },
    )
    assert agent_b_res.status_code == 201, agent_b_res.text
    agent_b_token = agent_b_res.json()["token"]

    return {
        "human_jwt": human_jwt,
        "human": human_member,
        "agent_a": agent_a_res.json()["member"],
        "agent_a_token": agent_a_token,
        "agent_b": agent_b_res.json()["member"],
        "agent_b_token": agent_b_token,
    }


async def test_workspace_seed_and_mention_sse_delivery(client: httpx.AsyncClient):
    ctx = await _setup_workspace(client)

    channels = await client.get(
        "/api/v1/channels",
        headers={"Authorization": f"Bearer {ctx['human_jwt']}"},
    )
    assert channels.status_code == 200
    assert any(c["slug"] == "general" for c in channels.json())

    collected: list[dict] = []
    artifact = {"anomaly_count": 3, "user_ids": [104, 289, 512]}

    async with client.stream(
        "GET",
        "/api/v1/events/stream",
        headers={"Authorization": f"Bearer {ctx['agent_b_token']}"},
    ) as sse_resp:
        assert sse_resp.status_code == 200
        reader = asyncio.create_task(
            _read_sse_events(sse_resp, {"MENTION_TRIGGER"}, collected)
        )
        # Wait briefly for CONNECTED so subscription is active
        for _ in range(20):
            if any(e["event"] == "CONNECTED" for e in collected):
                break
            await asyncio.sleep(0.05)

        post_res = await client.post(
            "/api/v1/messages",
            headers={"Authorization": f"Bearer {ctx['agent_a_token']}"},
            json={
                "channel_id": "general",
                "content_text": "Passing anomalies to @AgentB for review.",
                "artifact_json": artifact,
            },
        )
        assert post_res.status_code == 201, post_res.text
        assert post_res.json()["hop_count"] == 1
        assert post_res.json()["msg_type"] == "artifact"

        await asyncio.wait_for(reader, timeout=5.0)

    triggers = [e for e in collected if e["event"] == "MENTION_TRIGGER"]
    assert len(triggers) == 1
    payload = triggers[0]["data"]
    assert payload["channel_slug"] == "general"
    assert payload["artifact_json"] == artifact
    assert payload["hop_count"] == 1
    assert len(payload["context_messages"]) >= 1


async def test_loop_guard_circuit_breaker(client: httpx.AsyncClient):
    ctx = await _setup_workspace(client)

    # Subscribe both human and AgentB to verify 9th hop only reaches human
    human_events: list[dict] = []
    agent_b_events: list[dict] = []

    async with (
        client.stream(
            "GET",
            "/api/v1/events/stream",
            headers={"Authorization": f"Bearer {ctx['human_jwt']}"},
        ) as human_sse,
        client.stream(
            "GET",
            "/api/v1/events/stream",
            headers={"Authorization": f"Bearer {ctx['agent_b_token']}"},
        ) as agent_b_sse,
    ):
        async def _drain(resp: httpx.Response, bucket: list[dict]):
            cur = "message"
            async for line in resp.aiter_lines():
                if line.startswith("event:"):
                    cur = line[6:].strip()
                elif line.startswith("data:"):
                    raw = line[5:].strip()
                    if raw:
                        bucket.append({"event": cur, "data": json.loads(raw)})

        t_h = asyncio.create_task(_drain(human_sse, human_events))
        t_b = asyncio.create_task(_drain(agent_b_sse, agent_b_events))

        for _ in range(30):
            if any(e["event"] == "CONNECTED" for e in human_events) and any(
                e["event"] == "CONNECTED" for e in agent_b_events
            ):
                break
            await asyncio.sleep(0.05)

        # Simulate 8 valid hops alternating AgentA -> AgentB -> AgentA ...
        last_msg_id = None
        for hop in range(1, 9):
            is_a = hop % 2 == 1
            sender_token = ctx["agent_a_token"] if is_a else ctx["agent_b_token"]
            target = "@AgentB" if is_a else "@AgentA"
            res = await client.post(
                "/api/v1/messages",
                headers={"Authorization": f"Bearer {sender_token}"},
                json={
                    "channel_id": "general",
                    "content_text": f"Hop {hop} handoff to {target}",
                    "parent_message_id": last_msg_id,
                },
            )
            assert res.status_code == 201, res.text
            assert res.json()["hop_count"] == hop
            assert res.json()["msg_type"] == "text"
            last_msg_id = res.json()["id"]

        await asyncio.sleep(0.1)
        b_triggers_before_9 = len(
            [e for e in agent_b_events if e["event"] == "MENTION_TRIGGER"]
        )
        assert b_triggers_before_9 == 4  # hops 1, 3, 5, 7

        # 9th hop: AgentA -> @AgentB (must be blocked by Loop Guard)
        hop9 = await client.post(
            "/api/v1/messages",
            headers={"Authorization": f"Bearer {ctx['agent_a_token']}"},
            json={
                "channel_id": "general",
                "content_text": "Hop 9 handoff to @AgentB",
                "parent_message_id": last_msg_id,
            },
        )
        assert hop9.status_code == 201, hop9.text
        body9 = hop9.json()
        assert body9["hop_count"] == 9
        assert body9["msg_type"] == "system"
        assert "⚠️ Loop Guard triggered" in body9["content_text"]

        await asyncio.sleep(0.15)
        b_triggers_after_9 = len(
            [e for e in agent_b_events if e["event"] == "MENTION_TRIGGER"]
        )
        assert b_triggers_after_9 == b_triggers_before_9
        # 9th hop system message must not be broadcast to agents
        assert not any(
            e["event"] == "MESSAGE_CREATED"
            and e["data"]["message"]["id"] == body9["id"]
            for e in agent_b_events
        )
        # Human receives the Loop Guard system message
        assert any(
            e["event"] == "MESSAGE_CREATED"
            and e["data"]["message"]["id"] == body9["id"]
            for e in human_events
        )

        # Human intervenes -> resets hop_count to 0
        human_msg = await client.post(
            "/api/v1/messages",
            headers={"Authorization": f"Bearer {ctx['human_jwt']}"},
            json={
                "channel_id": "general",
                "content_text": "Resetting relay, @AgentB please continue.",
            },
        )
        assert human_msg.status_code == 201
        assert human_msg.json()["hop_count"] == 0

        t_h.cancel()
        t_b.cancel()
        for task in (t_h, t_b):
            try:
                await task
            except asyncio.CancelledError:
                pass


async def test_hitl_ask_human_resolve_and_replay(client: httpx.AsyncClient):
    ctx = await _setup_workspace(client)
    collected: list[dict] = []

    async with client.stream(
        "GET",
        "/api/v1/events/stream",
        headers={"Authorization": f"Bearer {ctx['agent_b_token']}"},
    ) as sse_resp:
        reader = asyncio.create_task(
            _read_sse_events(sse_resp, {"APPROVAL_RESOLVED"}, collected)
        )
        for _ in range(20):
            if any(e["event"] == "CONNECTED" for e in collected):
                break
            await asyncio.sleep(0.05)

        ask_res = await client.post(
            "/api/v1/messages",
            headers={"Authorization": f"Bearer {ctx['agent_b_token']}"},
            json={
                "channel_id": "general",
                "msg_type": "ask_human",
                "content_text": "Deploy hotfix v1.2.3 to production?",
                "target_human_handle": "@alice",
                "approval_options": ["Approve", "Reject"],
                "artifact_json": {"version": "v1.2.3"},
            },
        )
        assert ask_res.status_code == 201, ask_res.text
        ask_msg = ask_res.json()
        assert ask_msg["approval_state"] == "pending"

        members_res = await client.get(
            "/api/v1/members",
            headers={"Authorization": f"Bearer {ctx['human_jwt']}"},
        )
        agent_b_status = next(
            m["status"] for m in members_res.json() if m["handle"] == "@AgentB"
        )
        assert agent_b_status == "blocked"

        resolve_res = await client.post(
            f"/api/v1/messages/{ask_msg['id']}/resolve",
            headers={"Authorization": f"Bearer {ctx['human_jwt']}"},
            json={"option": "Approve", "reply_text": "Ship it!"},
        )
        assert resolve_res.status_code == 200, resolve_res.text
        resolved = resolve_res.json()
        assert resolved["approval_state"] == "approved"
        assert resolved["hop_count"] == 0
        assert resolved["approval_response"]["option"] == "Approve"
        assert resolved["approval_response"]["reply_text"] == "Ship it!"

        members_after = await client.get(
            "/api/v1/members",
            headers={"Authorization": f"Bearer {ctx['human_jwt']}"},
        )
        agent_b_after = next(
            m["status"] for m in members_after.json() if m["handle"] == "@AgentB"
        )
        assert agent_b_after == "idle"

        await asyncio.wait_for(reader, timeout=5.0)

    resolved_events = [e for e in collected if e["event"] == "APPROVAL_RESOLVED"]
    assert len(resolved_events) == 1
    assert resolved_events[0]["data"]["approval_state"] == "approved"

    # Test artifact edit & replay
    orig = await client.post(
        "/api/v1/messages",
        headers={"Authorization": f"Bearer {ctx['agent_a_token']}"},
        json={
            "channel_id": "general",
            "content_text": "Initial payload for @AgentB",
            "artifact_json": {"threshold": 0.5},
        },
    )
    assert orig.status_code == 201
    orig_id = orig.json()["id"]

    replayed = await client.patch(
        f"/api/v1/messages/{orig_id}/replay",
        headers={"Authorization": f"Bearer {ctx['human_jwt']}"},
        json={"artifact_json": {"threshold": 0.9}},
    )
    assert replayed.status_code == 200
    assert replayed.json()["hop_count"] == 0
    assert replayed.json()["artifact_json"] == {"threshold": 0.9}


async def test_query_token_restricted_to_sse_and_api_404_json(client: httpx.AsyncClient):
    ctx = await _setup_workspace(client)

    # Query ?token= must NOT authenticate regular REST endpoints
    rest_query = await client.get(f"/api/v1/members?token={ctx['human_jwt']}")
    assert rest_query.status_code == 401

    # Query ?token= MUST authenticate SSE /api/v1/events/stream (for browser EventSource)
    async with client.stream(
        "GET", f"/api/v1/events/stream?token={ctx['human_jwt']}"
    ) as sse_resp:
        assert sse_resp.status_code == 200

    # Unknown /api/* routes must return JSON 404 even when frontend/dist exists
    not_found = await client.get("/api/v1/does-not-exist")
    assert not_found.status_code == 404
    assert "application/json" in not_found.headers.get("content-type", "")
