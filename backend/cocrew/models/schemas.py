import re
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

HANDLE_RE = re.compile(r"^@[A-Za-z0-9_-]{1,62}$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")

MemberType = Literal["human", "agent"]
MemberStatus = Literal["idle", "working", "blocked", "offline"]
MessageType = Literal["text", "artifact", "ask_human", "system"]
ApprovalState = Literal["none", "pending", "approved", "rejected", "answered"]


def normalize_handle(raw: str) -> str:
    cleaned = raw.strip()
    if not cleaned:
        raise ValueError("Handle cannot be empty")
    if not cleaned.startswith("@"):
        cleaned = f"@{cleaned}"
    if not HANDLE_RE.match(cleaned):
        raise ValueError(
            "Handle must contain only letters, numbers, underscores, or hyphens (1-62 chars)"
        )
    return cleaned


class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    handle: str
    display_name: str
    member_type: MemberType
    role_tag: str
    bio: str
    status: MemberStatus
    created_at: datetime


class RegisterRequest(BaseModel):
    handle: str
    display_name: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=4, max_length=128)
    role_tag: str = Field(default="Team Member", max_length=128)
    bio: str = Field(default="", max_length=1000)

    @field_validator("handle")
    @classmethod
    def _val_handle(cls, v: str) -> str:
        return normalize_handle(v)


class LoginRequest(BaseModel):
    handle: str
    password: str

    @field_validator("handle")
    @classmethod
    def _val_handle(cls, v: str) -> str:
        return normalize_handle(v)


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    member: MemberOut


class AgentCreateRequest(BaseModel):
    handle: str
    display_name: str = Field(min_length=1, max_length=128)
    role_tag: str = Field(default="AI Agent", max_length=128)
    bio: str = Field(default="", max_length=1000)

    @field_validator("handle")
    @classmethod
    def _val_handle(cls, v: str) -> str:
        return normalize_handle(v)


class AgentCreateResponse(BaseModel):
    member: MemberOut
    token: str


class StatusUpdateRequest(BaseModel):
    status: MemberStatus


class ChannelCreateRequest(BaseModel):
    slug: str = Field(min_length=1, max_length=63)
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=1000)
    is_dm: bool = False

    @field_validator("slug")
    @classmethod
    def _val_slug(cls, v: str) -> str:
        s = v.strip().lower().lstrip("#")
        if not SLUG_RE.match(s):
            raise ValueError("Slug must start with alphanumeric and contain [a-z0-9_-]")
        return s


class ChannelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    name: str
    description: str
    is_dm: bool
    created_at: datetime


class MessageCreateRequest(BaseModel):
    channel_id: str | None = None
    channel_slug: str | None = None
    thread_id: uuid.UUID | None = None
    parent_message_id: uuid.UUID | None = None
    content_text: str | None = None
    text: str | None = None
    artifact_json: dict[str, Any] | None = None
    artifact: dict[str, Any] | None = None
    mentions: list[str] = Field(default_factory=list)
    msg_type: MessageType | None = None
    approval_options: list[str] | None = None
    target_human_handle: str | None = None

    @model_validator(mode="after")
    def _resolve_aliases(self) -> "MessageCreateRequest":
        if not self.channel_id and self.channel_slug:
            self.channel_id = self.channel_slug
        if not self.channel_id:
            raise ValueError("channel_id or channel_slug is required")
        if self.content_text is None and self.text is not None:
            self.content_text = self.text
        if self.content_text is None:
            self.content_text = ""
        if self.artifact_json is None and self.artifact is not None:
            self.artifact_json = self.artifact
        return self


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    channel_id: uuid.UUID
    thread_id: uuid.UUID | None
    sender_id: uuid.UUID
    sender: MemberOut | None = None
    msg_type: MessageType
    content_text: str
    artifact_json: dict[str, Any] | None
    mentions: list[str]
    hop_count: int
    approval_state: ApprovalState
    approval_options: list[str] | None
    approval_response: dict[str, Any] | None
    created_at: datetime


class ResolveAskHumanRequest(BaseModel):
    option: str | None = None
    reply_text: str | None = None

    @model_validator(mode="after")
    def _ensure_input(self) -> "ResolveAskHumanRequest":
        if not (self.option and self.option.strip()) and not (
            self.reply_text and self.reply_text.strip()
        ):
            raise ValueError("Either option or reply_text must be provided")
        return self


class ReplayMessageRequest(BaseModel):
    artifact_json: dict[str, Any] | None = None
    content_text: str | None = None
    mentions: list[str] | None = None


class BlackboardWriteRequest(BaseModel):
    value_json: dict[str, Any]


class BlackboardEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    channel_id: uuid.UUID
    key: str
    value_json: dict[str, Any]
    updated_by: uuid.UUID | None
    updated_at: datetime
