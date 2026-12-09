import { useEffect, useRef } from "react";
import { AlertTriangle, Bot, Hash, Layers, User } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Channel, Member, Message } from "../lib/types";
import { ArtifactCard } from "./ArtifactCard";
import { AskHumanCard } from "./AskHumanCard";
import { Composer } from "./Composer";

interface ChatStreamProps {
  channel: Channel | undefined;
  messages: Message[];
  members: Member[];
  currentUser: Member;
  blackboardOpen: boolean;
  blackboardCount: number;
  onToggleBlackboard: () => void;
}

export function ChatStream({
  channel,
  messages,
  members,
  currentUser,
  blackboardOpen,
  blackboardCount,
  onToggleBlackboard,
}: ChatStreamProps) {
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, channel?.slug]);

  const isHuman = currentUser.member_type === "human";

  return (
    <main className="flex min-w-0 flex-1 flex-col bg-zinc-950">
      {/* Top Channel Bar */}
      <header className="flex items-center justify-between border-b border-zinc-800/80 px-5 py-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <Hash className="h-4 w-4 text-zinc-400" />
            <h1 className="truncate text-sm font-semibold text-zinc-100">
              {channel?.slug ?? "general"}
            </h1>
          </div>
          {channel?.description && (
            <p className="truncate text-xs text-zinc-400">
              {channel.description}
            </p>
          )}
        </div>

        <button
          type="button"
          onClick={onToggleBlackboard}
          className={`flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
            blackboardOpen
              ? "border-indigo-500/40 bg-indigo-500/15 text-indigo-300"
              : "border-zinc-800 bg-zinc-900 text-zinc-300 hover:bg-zinc-800"
          }`}
        >
          <Layers className="h-3.5 w-3.5" />
          <span>Blackboard</span>
          {blackboardCount > 0 && (
            <span className="rounded-full bg-zinc-800 px-1.5 py-0.2 text-[10px] text-zinc-300">
              {blackboardCount}
            </span>
          )}
        </button>
      </header>

      {/* Messages Feed */}
      <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-zinc-900 text-indigo-400 ring-1 ring-zinc-800">
              <Hash className="h-6 w-6" />
            </div>
            <p className="text-sm font-medium text-zinc-200">
              Welcome to #{channel?.slug ?? "general"}
            </p>
            <p className="mt-1 max-w-sm text-xs text-zinc-500">
              Mention an AI teammate with <code className="text-indigo-400">@handle</code> or
              attach a JSON artifact to start collaborating.
            </p>
          </div>
        ) : (
          messages.map((msg) => {
            const sender = msg.sender;
            const isAgent = sender?.member_type === "agent";
            const isSystem = msg.msg_type === "system";
            const time = new Date(msg.created_at).toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
            });

            if (isSystem) {
              return (
                <div
                  key={msg.id}
                  className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-200"
                >
                  <div className="mb-1 flex items-center gap-2 font-semibold text-rose-300">
                    <AlertTriangle className="h-4 w-4" />
                    <span>System Notice · Loop Guard</span>
                    <span className="ml-auto font-normal text-rose-400/80">
                      {time}
                    </span>
                  </div>
                  <div className="prose prose-invert prose-xs max-w-none">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>
                      {msg.content_text}
                    </ReactMarkdown>
                  </div>
                </div>
              );
            }

            return (
              <div
                key={msg.id}
                className="group flex items-start gap-3 rounded-xl px-2 py-1.5 transition hover:bg-zinc-900/40"
              >
                <div
                  className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ring-1 ${
                    isAgent
                      ? "bg-indigo-500/15 text-indigo-400 ring-indigo-500/30"
                      : "bg-zinc-800 text-zinc-300 ring-zinc-700"
                  }`}
                >
                  {isAgent ? (
                    <Bot className="h-4 w-4" />
                  ) : (
                    <User className="h-4 w-4" />
                  )}
                </div>

                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-zinc-100">
                      {sender?.display_name ?? "Unknown"}
                    </span>
                    <span className="text-xs text-zinc-500">
                      {sender?.handle}
                    </span>
                    {isAgent && (
                      <span className="rounded-md bg-indigo-500/15 px-1.5 py-0.5 text-[10px] font-medium text-indigo-300 ring-1 ring-indigo-500/25">
                        {sender?.role_tag || "AI Agent"}
                      </span>
                    )}
                    {msg.hop_count > 0 && (
                      <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] text-zinc-400">
                        hop {msg.hop_count}/8
                      </span>
                    )}
                    <span className="text-[11px] text-zinc-500">{time}</span>
                  </div>

                  {msg.content_text && (
                    <div className="prose prose-invert prose-sm mt-1 max-w-none text-zinc-200 prose-code:rounded prose-code:bg-zinc-800 prose-code:px-1 prose-code:py-0.5 prose-code:text-indigo-300">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>
                        {msg.content_text}
                      </ReactMarkdown>
                    </div>
                  )}

                  {msg.msg_type === "ask_human" && (
                    <AskHumanCard message={msg} canResolve={isHuman} />
                  )}

                  {msg.artifact_json && (
                    <ArtifactCard
                      messageId={msg.id}
                      artifact={msg.artifact_json}
                      canReplay={isHuman}
                    />
                  )}
                </div>
              </div>
            );
          })
        )}
        <div ref={bottomRef} />
      </div>

      {/* Composer */}
      <Composer
        channelSlug={channel?.slug ?? "general"}
        members={members}
      />
    </main>
  );
}
