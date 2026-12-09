import { useState } from "react";
import { CheckCircle2, HelpCircle, Send, XCircle } from "lucide-react";
import { api } from "../lib/api";
import type { Message } from "../lib/types";

interface AskHumanCardProps {
  message: Message;
  canResolve: boolean;
}

export function AskHumanCard({ message, canResolve }: AskHumanCardProps) {
  const [replyText, setReplyText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isPending = message.approval_state === "pending";
  const options = message.approval_options ?? ["Approve", "Reject"];

  async function submitDecision(option?: string, customReply?: string) {
    setError(null);
    setSubmitting(true);
    try {
      await api.resolveAskHuman(message.id, {
        option,
        reply_text: customReply || undefined,
      });
      setReplyText("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit decision");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className={`mt-2 rounded-xl border p-3.5 ${
        isPending
          ? "border-amber-500/40 bg-amber-500/10"
          : "border-zinc-800 bg-zinc-900/70"
      }`}
    >
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-amber-300">
          <HelpCircle className="h-4 w-4" />
          <span>Human Decision Required</span>
        </div>

        {!isPending && (
          <span
            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
              message.approval_state === "rejected"
                ? "bg-rose-500/15 text-rose-300 ring-1 ring-rose-500/30"
                : "bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30"
            }`}
          >
            {message.approval_state === "rejected" ? (
              <XCircle className="h-3 w-3" />
            ) : (
              <CheckCircle2 className="h-3 w-3" />
            )}
            {message.approval_state}
          </span>
        )}
      </div>

      {isPending && canResolve ? (
        <div className="space-y-2.5">
          <div className="flex flex-wrap gap-2">
            {options.map((opt) => {
              const isReject = opt.toLowerCase().includes("reject");
              return (
                <button
                  key={opt}
                  type="button"
                  disabled={submitting}
                  onClick={() => submitDecision(opt, replyText)}
                  className={`rounded-lg px-3 py-1.5 text-xs font-medium transition disabled:opacity-50 ${
                    isReject
                      ? "bg-rose-500/20 text-rose-200 ring-1 ring-rose-500/30 hover:bg-rose-500/30"
                      : "bg-indigo-600 text-white hover:bg-indigo-500"
                  }`}
                >
                  {opt}
                </button>
              );
            })}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (replyText.trim()) {
                submitDecision(undefined, replyText.trim());
              }
            }}
            className="flex gap-2"
          >
            <input
              type="text"
              placeholder="Or type a custom response..."
              value={replyText}
              onChange={(e) => setReplyText(e.target.value)}
              className="flex-1 rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-1.5 text-xs text-zinc-100 placeholder-zinc-500 focus:border-amber-400 focus:outline-none"
            />
            <button
              type="submit"
              disabled={submitting || !replyText.trim()}
              className="flex items-center gap-1 rounded-lg bg-zinc-800 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-zinc-700 disabled:opacity-40"
            >
              <Send className="h-3 w-3" />
              Reply
            </button>
          </form>

          {error && <p className="text-xs text-rose-400">{error}</p>}
        </div>
      ) : (
        message.approval_response && (
          <div className="text-xs text-zinc-300">
            <span className="text-zinc-400">
              Resolved by {message.approval_response.resolved_by}:
            </span>{" "}
            {message.approval_response.option && (
              <span className="font-semibold text-zinc-100">
                [{message.approval_response.option}]{" "}
              </span>
            )}
            {message.approval_response.reply_text && (
              <span>{message.approval_response.reply_text}</span>
            )}
          </div>
        )
      )}
    </div>
  );
}
