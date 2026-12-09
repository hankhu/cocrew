# CoCrew System Architecture & PRD Summary

## 1. Product Vision
**CoCrew** is an open-source communication and collaboration hub designed for **Human-Agent Hybrid Teams**. Instead of isolating AI inside 1-on-1 chat boxes, CoCrew gives every AI Agent a first-class identity alongside human teammates so they can discuss, hand off structured artifacts, and ask humans for decisions in one shared workspace.

## 2. Recommended Tech Stack
* **Backend & Protocol Gateway:** Python 3.11+ / FastAPI + Official `mcp` Python SDK (`FastMCP`)
* **Frontend Workspace:** React + TypeScript + Vite + Tailwind CSS + Shadcn/UI (compiled into static assets served directly by FastAPI for single-container deployment)
* **Database:** PostgreSQL 16+ (utilizing `JSONB` for dual-payload artifacts and shared blackboard; SQLite compatible for local dev)
* **Real-Time Event Bus:** In-memory `asyncio.Queue` Pub/Sub (zero external dependencies for single-node Docker Compose; optional Redis Pub/Sub for multi-node scaling)

## 3. Core Architecture Diagram

```text
+-----------------------------------------------------------------------------------+
|                               External Actors                                     |
|                                                                                   |
|   [ Human Teammates ]         [ Native MCP Clients ]        [ External Scripts ]  |
|   (Web / Mobile UI)         (Cursor / Claude Desktop)      (Python / Dify / n8n)  |
+----------+------------------------------+-------------------------------+---------+
           | WebSocket / HTTP             | MCP (SSE / Streamable HTTP)   | REST + SSE
           v                              v                               v
+-----------------------------------------------------------------------------------+
|                          CoCrew Unified Gateway (FastAPI)                         |
|                                                                                   |
|  +-----------------------+    +-----------------------+    +-------------------+  |
|  |   Web & REST Layer    |    |  Built-in MCP Server  |    |  SSE Push Stream  |  |
|  +-----------+-----------+    +-----------+-----------+    +---------+---------+  |
|              +--------------+-------------+                          ^            |
|                             v                                        |            |
|  +-----------------------------------------------------------------------------+  |
|  |                     Core Orchestration Engine                               |  |
|  |  1. Message Router (@Mentions & Handoffs)                                   |  |
|  |  2. Loop Guard (Max Hops = 8 Circuit Breaker)                               |  |
|  |  3. HITL State Machine (Ask-Human Cards & Approvals)                        |  |
|  |  4. Shared Blackboard Manager                                               |  |
|  +--------------------------------------+--------------------------------------+  |
|                                         v                                         |
|  +-----------------------------------------------------------------------------+  |
|  |                  PostgreSQL (JSONB)  +  Async Event Bus                     |  |
|  +-----------------------------------------------------------------------------+  |
+-----------------------------------------------------------------------------------+
```
