import type {
  AgentCreateResponse,
  AuthResponse,
  BlackboardEntry,
  Channel,
  Member,
  MemberStatus,
  Message,
} from "./types";

const TOKEN_KEY = "cocrew_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  tokenOverride?: string | null
): Promise<T> {
  const token = tokenOverride ?? getStoredToken();
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (typeof errBody?.detail === "string") {
        detail = errBody.detail;
      } else if (Array.isArray(errBody?.detail)) {
        detail = errBody.detail.map((e: { msg?: string }) => e.msg ?? "").join(", ");
      }
    } catch {
      // ignore json parse error
    }
    throw new Error(detail);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const api = {
  register(payload: {
    handle: string;
    display_name: string;
    password: string;
    role_tag?: string;
    bio?: string;
  }): Promise<AuthResponse> {
    return request<AuthResponse>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  login(payload: { handle: string; password: string }): Promise<AuthResponse> {
    return request<AuthResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  me(): Promise<Member> {
    return request<Member>("/api/v1/auth/me");
  },

  listMembers(): Promise<Member[]> {
    return request<Member[]>("/api/v1/members");
  },

  createAgent(payload: {
    handle: string;
    display_name: string;
    role_tag: string;
    bio: string;
  }): Promise<AgentCreateResponse> {
    return request<AgentCreateResponse>("/api/v1/agents", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateStatus(status: MemberStatus): Promise<Member> {
    return request<Member>("/api/v1/members/me/status", {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
  },

  listChannels(): Promise<Channel[]> {
    return request<Channel[]>("/api/v1/channels");
  },

  createChannel(payload: {
    slug: string;
    name: string;
    description: string;
  }): Promise<Channel> {
    return request<Channel>("/api/v1/channels", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getMessages(channelRef: string, limit = 100): Promise<Message[]> {
    return request<Message[]>(
      `/api/v1/channels/${encodeURIComponent(channelRef)}/messages?limit=${limit}`
    );
  },

  sendMessage(payload: {
    channel_id: string;
    content_text: string;
    artifact_json?: Record<string, unknown> | null;
    mentions?: string[];
  }): Promise<Message> {
    return request<Message>("/api/v1/messages", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  resolveAskHuman(
    messageId: string,
    payload: { option?: string; reply_text?: string }
  ): Promise<Message> {
    return request<Message>(`/api/v1/messages/${messageId}/resolve`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  replayMessage(
    messageId: string,
    payload: {
      artifact_json: Record<string, unknown>;
      content_text?: string;
      mentions?: string[];
    }
  ): Promise<Message> {
    return request<Message>(`/api/v1/messages/${messageId}/replay`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  listBlackboard(channelRef: string): Promise<BlackboardEntry[]> {
    return request<BlackboardEntry[]>(
      `/api/v1/channels/${encodeURIComponent(channelRef)}/blackboard`
    );
  },

  writeBlackboard(
    channelRef: string,
    key: string,
    value_json: Record<string, unknown>
  ): Promise<BlackboardEntry> {
    return request<BlackboardEntry>(
      `/api/v1/channels/${encodeURIComponent(channelRef)}/blackboard/${encodeURIComponent(key)}`,
      {
        method: "PUT",
        body: JSON.stringify({ value_json }),
      }
    );
  },

  deleteBlackboard(channelRef: string, key: string): Promise<void> {
    return request<void>(
      `/api/v1/channels/${encodeURIComponent(channelRef)}/blackboard/${encodeURIComponent(key)}`,
      { method: "DELETE" }
    );
  },
};
