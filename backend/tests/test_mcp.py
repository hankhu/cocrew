import asyncio

import httpx
from mcp import ClientSession
from mcp.client.sse import sse_client
from mcp.server.fastmcp import FastMCP

from cocrew.core import database as db_module
from cocrew.mcp_server.server import (
    ask_human,
    blackboard_rw,
    current_mcp_member_id,
    list_team_members,
    mcp,
    read_channel_history,
    send_message,
)


async def test_mcp_sse_auth_and_endpoint_handshake(client: httpx.AsyncClient):
    # Unauthenticated request to /mcp/sse must return 401
    unauth = await client.get("/mcp/sse")
    assert unauth.status_code == 401

    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "handle": "alice",
            "display_name": "Alice",
            "password": "secret-password",
        },
    )
    human_jwt = reg.json()["access_token"]
    agent_res = await client.post(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {human_jwt}"},
        json={"handle": "McpBot", "display_name": "MCP Bot", "role_tag": "Assistant"},
    )
    agent_token = agent_res.json()["token"]

    # Verify authenticated /mcp/sse opens SSE and advertises /mcp/messages/
    assert isinstance(mcp, FastMCP)
    async with client.stream(
        "GET",
        "/mcp/sse",
        headers={"Authorization": f"Bearer {agent_token}"},
    ) as sse_resp:
        assert sse_resp.status_code == 200
        lines: list[str] = []

        async def _read_first_event():
            async for line in sse_resp.aiter_lines():
                lines.append(line)
                if line.startswith("data:") and "/mcp/messages/" in line:
                    return

        await asyncio.wait_for(_read_first_event(), timeout=5.0)
        joined = "\n".join(lines)
        assert "event: endpoint" in joined
        assert "/mcp/messages/" in joined
        assert "/mcp/mcp/messages/" not in joined

    # Verify full MCP ClientSession initialize() + list_tools() over /mcp/sse
    base = str(client.base_url).rstrip("/")
    async with sse_client(
        f"{base}/mcp/sse",
        headers={"Authorization": f"Bearer {agent_token}"},
    ) as (read, write):
        async with ClientSession(read, write) as session:
            init_res = await session.initialize()
            assert init_res.serverInfo.name == "CoCrew"
            tools_res = await session.list_tools()
            tool_names = {t.name for t in tools_res.tools}
            assert tool_names == {
                "list_team_members",
                "read_channel_history",
                "send_message",
                "ask_human",
                "blackboard_rw",
            }


async def test_mcp_all_five_tools(client: httpx.AsyncClient):
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "handle": "alice",
            "display_name": "Alice",
            "password": "secret-password",
            "role_tag": "Lead",
        },
    )
    human_jwt = reg.json()["access_token"]
    agent_res = await client.post(
        "/api/v1/agents",
        headers={"Authorization": f"Bearer {human_jwt}"},
        json={
            "handle": "CoderBot",
            "display_name": "Coder Bot",
            "role_tag": "Engineer",
        },
    )
    agent_id = agent_res.json()["member"]["id"]

    # Bind MCP contextvar to CoderBot as MCPBearerAuthMiddleware does
    import uuid

    ctx_token = current_mcp_member_id.set(uuid.UUID(agent_id))
    try:
        members = await list_team_members("general")
        handles = {m["handle"] for m in members}
        assert "@alice" in handles
        assert "@CoderBot" in handles

        sent = await send_message(
            channel_slug="general",
            text="Found bug in parser; notifying @alice",
            mentions=["@alice"],
            artifact={"file": "parser.py", "line": 42},
        )
        assert sent["channel_slug"] == "general"
        assert sent["msg_type"] == "artifact"
        assert sent["hop_count"] == 1

        history = await read_channel_history("general", limit=10, thread_id="null")
        assert len(history) == 1
        assert history[0]["artifact_json"] == {"file": "parser.py", "line": 42}

        bb_write = await blackboard_rw(
            channel_slug="general",
            action="write",
            key="release_plan",
            value={"target": "v0.1.0", "checks": ["pytest", "vite"]},
        )
        assert bb_write["found"] is True
        assert bb_write["value"]["target"] == "v0.1.0"

        bb_read = await blackboard_rw(
            channel_slug="general",
            action="read",
            key="release_plan",
        )
        assert bb_read["found"] is True
        assert bb_read["value"]["checks"] == ["pytest", "vite"]

        ask_res = await ask_human(
            channel_slug="general",
            question="Should I apply the parser patch?",
            target_human_handle="@alice",
            options=["Apply", "Skip"],
        )
        assert ask_res["approval_state"] == "pending"
        assert ask_res["agent_status"] == "blocked"
        assert "message_id" in ask_res
    finally:
        current_mcp_member_id.reset(ctx_token)


def test_bundled_skill_and_cli_export(tmp_path, monkeypatch):
    import sys

    from cocrew import cli

    assert cli.SKILL_FILE.is_file()
    assert "name: cocrew-worker" in cli.SKILL_FILE.read_text(encoding="utf-8")

    monkeypatch.setattr(sys, "argv", ["cocrew", "--export-skill", str(tmp_path)])
    cli.main()
    exported = tmp_path / "cocrew-worker" / "SKILL.md"
    assert exported.is_file()
    assert exported.read_text(encoding="utf-8") == cli.SKILL_FILE.read_text(encoding="utf-8")
