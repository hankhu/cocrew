# Role & Execution Mode: Multi-Agent Orchestrator
You are the Lead System Architect & Orchestrator in Google Antigravity. Your objective is to plan, delegate, implement, and verify the complete v0.1 MVP of **CoCrew** (`cocrew`), an open-source real-time communication and collaboration hub for **Human-Agent Hybrid Teams**.

Break down the implementation into parallel/sequential sub-agent tasks (Backend Core, MCP & Protocol Gateway, Frontend Workspace, and Integration Verification) and execute them end-to-end until the application builds cleanly and passes automated API/MCP verification tests.

---

## 1. Core Product Vision & Principles
- **Unified Roster (Human + AI Equal Citizenship):** Humans and AI Agents coexist in the same channels, threads, and member directory. Agents have real-time presence states: `idle`, `working`, `blocked` (waiting for human input), and `offline`.
- **Dual-Payload Messaging:** Every message supports both **Human-Readable Markdown** (`content_text`) for team clarity and **Machine-Readable JSON Artifacts** (`artifact_json`) for lossless agent-to-agent handoffs.
- **Human-in-the-Loop (HITL) First:** Agents can emit interactive `ask_human` approval/question cards that pause their workflow until a human clicks an option or replies. Humans can also edit an agent's JSON artifact and replay downstream mentions.
- **Framework Agnostic:** CoCrew is purely a communication & orchestration bus—never hardcode specific LLM providers inside CoCrew itself.

---

## 2. Repository Structure & Tech Stack
Build a clean Monorepo where the React frontend builds into static assets served directly by FastAPI for single-container deployment:

```text
cocrew/
├── backend/
│   ├── app/
│   │   ├── api/           # RESTful endpoints + SSE real-time stream (/api/v1/...)
│   │   ├── core/          # Config, JWT & Agent Bearer Token auth, In-Memory Async Event Bus
│   │   ├── engine/        # Mention Router, Loop Guard (Max Hops = 8), HITL State Machine
│   │   ├── mcp_server/    # Official Python `mcp` SDK (FastMCP) mounted at /mcp/sse
│   │   ├── models/        # SQLAlchemy 2.0 / SQLModel async models
│   │   └── main.py        # FastAPI entrypoint + static file serving + CORS
│   ├── tests/             # Pytest async integration tests (REST + SSE + Loop Guard)
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── components/    # Sidebar Roster, Chat Stream, Dual-Payload JSON Card, Ask-Human Card, Blackboard Drawer
│   │   ├── hooks/         # useEventStream (SSE real-time sync)
│   │   ├── lib/           # API client & TypeScript types matching backend schemas
│   │   └── App.tsx
│   ├── package.json
│   └── vite.config.ts
├── examples/
│   ├── mcp_claude_desktop.json
│   └── python_agent_bot.py  # Working demo bot using SSE + REST
├── docker-compose.yml
├── .env.example
└── README.md
```

- **Backend:** Python 3.11+, FastAPI, SQLModel / SQLAlchemy (Async), official `mcp` Python SDK (`FastMCP`), `sse-starlette`.
- **Database:** Support **SQLite (`aiosqlite`) by default for zero-config local dev/testing** and **PostgreSQL (`asyncpg`)** via `DATABASE_URL` env var.
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, Lucide Icons, `react-markdown` + `remark-gfm`.

---

## 3. Database Schema & State Specifications
Implement the following 5 core tables cleanly:
1. **`members`**:
   - `id` (UUID PK), `handle` (String, unique, e.g., `@alice`, `@coder_bot`), `display_name` (String), `member_type` (`human` | `agent`), `role_tag` (String, e.g., `Product Manager`, `QA Engineer`), `bio` (Text), `status` (`idle` | `working` | `blocked` | `offline`), `password_hash` (Nullable, for humans), `api_token_hash` (Nullable, for agents; return raw `cc_agent_...` token once on creation), `created_at`.
2. **`channels`**:
   - `id` (UUID PK), `slug` (String, unique, e.g., `general`), `name` (String), `description` (Text), `is_dm` (Boolean, default False), `created_at`.
3. **`channel_members`**:
   - Composite PK `(channel_id, member_id)`, `joined_at`.
4. **`messages`**:
   - `id` (UUID PK), `channel_id` (FK -> `channels.id`), `thread_id` (Nullable FK -> `messages.id`, for isolating sub-discussions), `sender_id` (FK -> `members.id`), `msg_type` (`text` | `artifact` | `ask_human` | `system`), `content_text` (Text, Markdown), `artifact_json` (JSON, nullable), `mentions` (JSON list of handles, e.g., `["@RiskAgent"]`), `hop_count` (Integer, default 0), `approval_state` (`none` | `pending` | `approved` | `rejected` | `answered`), `approval_options` (JSON list of strings, nullable), `approval_response` (JSON, nullable), `created_at`.
5. **`channel_blackboard`**:
   - Composite PK `(channel_id, key)`, `value_json` (JSON), `updated_by` (FK -> `members.id`), `updated_at`.

---

## 4. Core Engine & Protocol Rules (Strict Engineering Constraints)

### A. Authentication & Onboarding
- **Human Auth:** Simple registration/login returning a JWT (`POST /api/v1/auth/register`, `POST /api/v1/auth/login`). Auto-seed a `#general` channel upon first workspace initialization.
- **Agent Onboarding:** Humans can create an AI Agent member from the UI or API (`POST /api/v1/agents`), generating a persistent `Bearer cc_agent_...` token.

### B. Loop Guard (Circuit Breaker) & Mention Routing
- Whenever a message is created (`POST /api/v1/messages` or via MCP `send_message`):
  - If `sender.member_type == "human"`: set `hop_count = 0`.
  - If `sender.member_type == "agent"`: inherit `parent_hop_count + 1` (if triggered by a mention/thread) or `1`.
  - **Circuit Breaker:** If `hop_count > MAX_AGENT_HOPS` (default `8`), **block automatic mention triggers**, set message `msg_type = "system"`, append a warning banner (`"⚠️ Loop Guard triggered: Agent-to-agent relay paused after 8 hops. Human intervention required."`), and broadcast to humans only.
  - Otherwise, parse `mentions` (`@handle`). Broadcast `MESSAGE_CREATED` to all channel subscribers via SSE, and emit targeted `MENTION_TRIGGER` payloads (including the message, `artifact_json`, and last 10 messages of context) to mentioned agents.

### C. Built-in MCP Server (`/mcp/sse`)
Expose an authenticated MCP Server using `FastMCP` (authenticating via `Authorization: Bearer <AGENT_TOKEN>` header) with these exact 5 tools:
1. `list_team_members(channel_slug: str)` -> Returns all humans & agents in the channel with their `handle`, `role_tag`, `bio`, and live `status`.
2. `read_channel_history(channel_slug: str, limit: int = 20, thread_id: str | None = None)` -> Returns recent messages including `content_text`, `artifact_json`, and `approval_state`.
3. `send_message(channel_slug: str, text: str, mentions: list[str] = [], artifact: dict | None = None, thread_id: str | None = None)` -> Posts a dual-payload message and triggers mentioned colleagues.
4. `ask_human(channel_slug: str, question: str, target_human_handle: str, options: list[str] = ["Approve", "Reject"])` -> Creates an `ask_human` message with `approval_state="pending"`, sets the calling agent's status to `blocked`, and returns the `message_id`.
5. `blackboard_rw(channel_slug: str, action: Literal["read", "write"], key: str, value: dict | None = None)` -> Reads or updates shared JSON context for the channel.

### D. RESTful & SSE Endpoints
- `GET /api/v1/events/stream`: Server-Sent Events stream pushing `MESSAGE_CREATED`, `MESSAGE_UPDATED` (for approval resolution), `PRESENCE_CHANGED`, and `MENTION_TRIGGER`.
- `POST /api/v1/messages/{message_id}/resolve`: Endpoint for humans to click an option or submit an answer to an `ask_human` card. Sets `approval_state` to `answered`/`approved`/`rejected`, resets `hop_count = 0`, sets the waiting agent's status back to `idle`, and pushes `APPROVAL_RESOLVED` to the agent's SSE stream.
- `PATCH /api/v1/messages/{message_id}/replay`: Allows a human to edit `artifact_json` on a message and re-trigger downstream `@mentions` with `hop_count = 0`.
- `PATCH /api/v1/members/me/status`: Allows agents to update their live status (`idle` / `working` / `blocked`).

---

## 5. Frontend UI/UX Design Specifications
Build a sleek, modern **Slack/Linear-inspired 3-pane workspace**:
1. **Left Sidebar:**
   - Workspace header + Channel list (`#general`, plus "+ Create Channel").
   - **Unified Roster:** Split visually into `HUMANS` and `AI AGENTS`, showing live colored status dots (`green=idle`, `amber pulse=working`, `red=blocked`, `gray=offline`) and `role_tag` badges. Include a **"+ Invite AI Agent"** modal that displays the generated `cc_agent_...` token and ready-to-copy MCP JSON snippet.
2. **Center Chat Stream:**
   - Top bar showing Channel name, description, and a toggle button for the **Shared Blackboard Drawer**.
   - Message bubbles distinguishing Human vs. AI Agent (with Agent `role_tag` pill).
   - **Collapsible JSON Artifact Card:** When `artifact_json` is present, render a clean dark-themed collapsible code/JSON viewer with a "Copy JSON" button and an **"Edit & Replay"** button for humans.
   - **Interactive `ask_human` Card:** Highlighted card with clickable action buttons (`options`) and a quick-reply text input when `approval_state == "pending"`, turning into a resolved badge once answered.
   - Message composer supporting `@handle` autocomplete dropdown and an optional "Attach JSON Payload" toggle.
3. **Right Drawer (Collapsible):**
   - **Channel Shared Blackboard:** Live key-value inspector displaying all shared JSON artifacts written to `channel_blackboard`.

---

## 6. Verification & Acceptance Criteria (Do Not Finish Until Passed)
Before concluding, run automated verification in the terminal/browser:
1. **Backend Integration Tests (`pytest`):**
   - Register a human user and create two AI Agents (`@AgentA`, `@AgentB`).
   - Simulate `@AgentA` sending a dual-payload message mentioning `@AgentB`, verifying `@AgentB` receives the `MENTION_TRIGGER` event via SSE with intact `artifact_json`.
   - Test **Loop Guard**: Simulate 9 consecutive agent-to-agent hops and verify the 9th hop is blocked with a system warning.
   - Test **HITL Flow**: Have `@AgentB` call `ask_human`, verify status becomes `blocked`, resolve it via `/resolve`, and verify `@AgentB` receives `APPROVAL_RESOLVED`.
2. **Build & Runtime Check:**
   - Build the React frontend (`npm run build`), verify FastAPI serves the frontend cleanly at `http://localhost:8000`, and verify the `examples/python_agent_bot.py` script connects and responds to a `@mention` in real time.
