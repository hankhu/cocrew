export type MemberType = "human" | "agent";
export type MemberStatus = "idle" | "working" | "blocked" | "offline";
export type MessageType = "text" | "artifact" | "ask_human" | "system";
export type ApprovalState = "none" | "pending" | "approved" | "rejected" | "answered";

export interface Member {
  id: string;
  handle: string;
  display_name: string;
  member_type: MemberType;
  role_tag: string;
  bio: string;
  status: MemberStatus;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  member: Member;
}

export interface AgentCreateResponse {
  member: Member;
  token: string;
}

export interface Channel {
  id: string;
  slug: string;
  name: string;
  description: string;
  is_dm: boolean;
  created_at: string;
}

export interface ApprovalResponse {
  option: string | null;
  reply_text: string | null;
  resolved_by: string;
  resolved_by_id: string;
  resolved_at: string;
}

export interface Message {
  id: string;
  channel_id: string;
  thread_id: string | null;
  sender_id: string;
  sender: Member | null;
  msg_type: MessageType;
  content_text: string;
  artifact_json: Record<string, unknown> | null;
  mentions: string[];
  hop_count: number;
  approval_state: ApprovalState;
  approval_options: string[] | null;
  approval_response: ApprovalResponse | null;
  created_at: string;
}

export interface BlackboardEntry {
  channel_id: string;
  key: string;
  value_json: Record<string, unknown>;
  updated_by: string | null;
  updated_at: string;
}
