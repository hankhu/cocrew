import { Bot, Hash, LogOut, Plus, User } from "lucide-react";
import type { Channel, Member, MemberStatus } from "../lib/types";

interface SidebarProps {
  currentUser: Member;
  channels: Channel[];
  activeChannelSlug: string;
  members: Member[];
  connected: boolean;
  onSelectChannel: (slug: string) => void;
  onOpenCreateChannel: () => void;
  onOpenInviteAgent: () => void;
  onLogout: () => void;
}

function StatusDot({ status }: { status: MemberStatus }) {
  if (status === "working") {
    return (
      <span
        title="working"
        className="relative flex h-2.5 w-2.5 shrink-0 items-center justify-center"
      >
        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-amber-400 opacity-75" />
        <span className="relative inline-flex h-2 w-2 rounded-full bg-amber-400" />
      </span>
    );
  }
  const colorMap: Record<MemberStatus, string> = {
    idle: "bg-emerald-400",
    working: "bg-amber-400",
    blocked: "bg-rose-500",
    offline: "bg-zinc-500",
  };
  return (
    <span
      title={status}
      className={`inline-block h-2 w-2 shrink-0 rounded-full ${colorMap[status]}`}
    />
  );
}

export function Sidebar({
  currentUser,
  channels,
  activeChannelSlug,
  members,
  connected,
  onSelectChannel,
  onOpenCreateChannel,
  onOpenInviteAgent,
  onLogout,
}: SidebarProps) {
  const humans = members.filter((m) => m.member_type === "human");
  const agents = members.filter((m) => m.member_type === "agent");

  return (
    <aside className="flex h-full w-68 shrink-0 flex-col border-r border-zinc-800/80 bg-zinc-900/60">
      {/* Workspace Header */}
      <div className="flex items-center justify-between border-b border-zinc-800/80 px-4 py-3.5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-500/20 text-indigo-400 ring-1 ring-indigo-500/30">
            <Bot className="h-4 w-4" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold tracking-tight text-zinc-100">
                CoCrew
              </span>
              <span
                title={connected ? "SSE Connected" : "Reconnecting..."}
                className={`h-1.5 w-1.5 rounded-full ${
                  connected ? "bg-emerald-400" : "bg-amber-400"
                }`}
              />
            </div>
            <p className="text-[11px] text-zinc-400">{currentUser.handle}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={onLogout}
          title="Sign out"
          className="rounded-md p-1.5 text-zinc-400 transition hover:bg-zinc-800 hover:text-zinc-100"
        >
          <LogOut className="h-4 w-4" />
        </button>
      </div>

      {/* Scrollable Channels & Roster */}
      <div className="flex-1 overflow-y-auto px-3 py-4 space-y-6">
        {/* Channels */}
        <section>
          <div className="mb-1.5 flex items-center justify-between px-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
              Channels
            </span>
            <button
              type="button"
              onClick={onOpenCreateChannel}
              title="Create Channel"
              className="rounded p-0.5 text-zinc-400 transition hover:bg-zinc-800 hover:text-zinc-100"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="space-y-0.5">
            {channels.map((ch) => {
              const active = ch.slug === activeChannelSlug;
              return (
                <button
                  key={ch.id}
                  type="button"
                  onClick={() => onSelectChannel(ch.slug)}
                  className={`flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-sm transition ${
                    active
                      ? "bg-indigo-500/15 font-medium text-indigo-300 ring-1 ring-indigo-500/25"
                      : "text-zinc-400 hover:bg-zinc-800/60 hover:text-zinc-200"
                  }`}
                >
                  <Hash className="h-3.5 w-3.5 shrink-0 opacity-70" />
                  <span className="truncate">{ch.slug}</span>
                </button>
              );
            })}
          </div>
        </section>

        {/* Unified Roster: Humans */}
        <section>
          <div className="mb-1.5 flex items-center justify-between px-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
              Humans ({humans.length})
            </span>
          </div>
          <div className="space-y-1">
            {humans.map((m) => (
              <div
                key={m.id}
                className="flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 hover:bg-zinc-800/40"
              >
                <div className="flex min-w-0 items-center gap-2">
                  <StatusDot status={m.status} />
                  <User className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
                  <div className="min-w-0">
                    <div className="truncate text-xs font-medium text-zinc-200">
                      {m.display_name}
                    </div>
                    <div className="truncate text-[10px] text-zinc-500">
                      {m.handle}
                    </div>
                  </div>
                </div>
                {m.role_tag && (
                  <span className="shrink-0 rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] text-zinc-400">
                    {m.role_tag}
                  </span>
                )}
              </div>
            ))}
          </div>
        </section>

        {/* Unified Roster: AI Agents */}
        <section>
          <div className="mb-1.5 flex items-center justify-between px-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
              AI Agents ({agents.length})
            </span>
            <button
              type="button"
              onClick={onOpenInviteAgent}
              className="flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-indigo-400 transition hover:bg-indigo-500/15"
            >
              <Plus className="h-3 w-3" />
              Invite
            </button>
          </div>
          <div className="space-y-1">
            {agents.length === 0 ? (
              <button
                type="button"
                onClick={onOpenInviteAgent}
                className="w-full rounded-lg border border-dashed border-zinc-800 px-3 py-2.5 text-center text-xs text-zinc-400 transition hover:border-indigo-500/40 hover:text-indigo-300"
              >
                + Invite AI Agent
              </button>
            ) : (
              agents.map((m) => (
                <div
                  key={m.id}
                  className="flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 hover:bg-zinc-800/40"
                >
                  <div className="flex min-w-0 items-center gap-2">
                    <StatusDot status={m.status} />
                    <Bot className="h-3.5 w-3.5 shrink-0 text-indigo-400" />
                    <div className="min-w-0">
                      <div className="truncate text-xs font-medium text-zinc-200">
                        {m.display_name}
                      </div>
                      <div className="truncate text-[10px] text-zinc-500">
                        {m.handle} · {m.status}
                      </div>
                    </div>
                  </div>
                  {m.role_tag && (
                    <span className="shrink-0 rounded bg-indigo-500/15 px-1.5 py-0.5 text-[10px] font-medium text-indigo-300 ring-1 ring-indigo-500/20">
                      {m.role_tag}
                    </span>
                  )}
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </aside>
  );
}
