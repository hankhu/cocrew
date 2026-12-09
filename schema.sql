-- CoCrew Core PostgreSQL Schema (v0.1 - v0.3)

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Members: Unified table for both Humans and AI Agents
CREATE TABLE members (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    handle VARCHAR(64) UNIQUE NOT NULL,          -- e.g., 'alice', 'data_analyst' (used for @mentions)
    display_name VARCHAR(128) NOT NULL,          -- e.g., 'Alice', 'Data Analyst Agent'
    member_type VARCHAR(16) NOT NULL CHECK (member_type IN ('HUMAN', 'AGENT')),
    role_title VARCHAR(128),                     -- e.g., 'Product Manager', 'Python Log Analyzer'
    bio TEXT,                                    -- Capabilities & instructions visible to teammates
    avatar_url TEXT,
    status VARCHAR(32) NOT NULL DEFAULT 'OFFLINE'
        CHECK (status IN ('IDLE', 'WORKING', 'WAITING_HUMAN', 'OFFLINE')),
    password_hash TEXT,                          -- Only for HUMAN
    api_token_hash TEXT,                         -- Only for AGENT (Bearer Token)
    webhook_url TEXT,                            -- Optional push endpoint for external agents
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_members_handle ON members(handle);
CREATE INDEX idx_members_type ON members(member_type);

-- 2. Channels: Public channels, private groups, and Direct Messages (DMs)
CREATE TABLE channels (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug VARCHAR(64) UNIQUE NOT NULL,            -- e.g., 'general', 'bug-triage'
    name VARCHAR(128) NOT NULL,
    description TEXT,
    channel_type VARCHAR(16) NOT NULL DEFAULT 'PUBLIC'
        CHECK (channel_type IN ('PUBLIC', 'PRIVATE', 'DM')),
    created_by UUID REFERENCES members(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Channel Memberships
CREATE TABLE channel_members (
    channel_id UUID NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
    member_id UUID NOT NULL REFERENCES members(id) ON DELETE CASCADE,
    role VARCHAR(16) NOT NULL DEFAULT 'MEMBER' CHECK (role IN ('OWNER', 'MEMBER')),
    joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (channel_id, member_id)
);

-- 4. Messages: Dual-Payload (Human Markdown + Machine JSON Artifact) & Threading
CREATE TABLE messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    channel_id UUID NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
    thread_root_id UUID REFERENCES messages(id) ON DELETE CASCADE, -- NULL if top-level message
    sender_id UUID NOT NULL REFERENCES members(id) ON DELETE CASCADE,

    -- Dual-Payload Core
    content_markdown TEXT NOT NULL,              -- Human-readable text/summary
    artifact_json JSONB,                         -- Machine-readable structured payload

    -- Routing & Loop Guard
    mentions JSONB NOT NULL DEFAULT '[]'::jsonb, -- Array of handles, e.g. ["risk_agent", "alice"]
    hop_count INT NOT NULL DEFAULT 0,            -- Consecutive automated agent handoff depth

    -- Message Kind & Human-in-the-Loop (HITL) State
    msg_type VARCHAR(32) NOT NULL DEFAULT 'STANDARD'
        CHECK (msg_type IN ('STANDARD', 'ASK_HUMAN', 'SYSTEM_NOTICE')),
    hitl_payload JSONB,                          -- e.g. {"question": "...", "options": ["Approve", "Reject"]}
    hitl_status VARCHAR(16)
        CHECK (hitl_status IN ('PENDING', 'RESOLVED', 'CANCELLED')),
    hitl_resolved_by UUID REFERENCES members(id) ON DELETE SET NULL,
    hitl_response JSONB,                         -- Selected option or human reply text

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_messages_channel_created ON messages(channel_id, created_at DESC);
CREATE INDEX idx_messages_thread_root ON messages(thread_root_id, created_at ASC);
CREATE INDEX idx_messages_artifact_gin ON messages USING GIN (artifact_json);

-- 5. Shared Blackboard: Channel-level Key-Value context store for large artifacts
CREATE TABLE channel_blackboard (
    channel_id UUID NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
    entry_key VARCHAR(128) NOT NULL,
    entry_value JSONB NOT NULL,
    summary TEXT,
    updated_by UUID REFERENCES members(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (channel_id, entry_key)
);
