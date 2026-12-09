import { useMemo, useState } from "react";
import { Braces, Send } from "lucide-react";
import { api } from "../lib/api";
import type { Member } from "../lib/types";

interface ComposerProps {
  channelSlug: string;
  members: Member[];
}

export function Composer({ channelSlug, members }: ComposerProps) {
  const [text, setText] = useState("");
  const [showJson, setShowJson] = useState(false);
  const [jsonText, setJsonText] = useState('{\n  "action": "review"\n}');
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  // Detect active @mention query at the end of input
  const mentionQuery = useMemo(() => {
    const match = text.match(/(?:^|\s)@([A-Za-z0-9_-]*)$/);
    return match ? match[1].toLowerCase() : null;
  }, [text]);

  const suggestions = useMemo(() => {
    if (mentionQuery === null) return [];
    return members
      .filter((m) =>
        m.handle.toLowerCase().replace(/^@/, "").includes(mentionQuery)
      )
      .slice(0, 6);
  }, [mentionQuery, members]);

  function applyMention(handle: string) {
    setText((prev) => prev.replace(/(^|\s)@[A-Za-z0-9_-]*$/, `$1${handle} `));
  }

  async function handleSubmit(e?: React.FormEvent) {
    e?.preventDefault();
    if (!text.trim() && !showJson) return;
    setError(null);

    let artifact: Record<string, unknown> | null = null;
    if (showJson && jsonText.trim()) {
      try {
        const parsed = JSON.parse(jsonText);
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
          throw new Error("Artifact payload must be a JSON object");
        }
        artifact = parsed as Record<string, unknown>;
      } catch (err) {
        setError(err instanceof Error ? err.message : "Invalid JSON payload");
        return;
      }
    }

    setSending(true);
    try {
      await api.sendMessage({
        channel_id: channelSlug,
        content_text: text.trim() || "Attached JSON artifact",
        artifact_json: artifact,
      });
      setText("");
      if (showJson) {
        setShowJson(false);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send message");
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="relative border-t border-zinc-800/80 bg-zinc-900/40 px-5 py-3.5">
      {/* @mention autocomplete dropdown */}
      {suggestions.length > 0 && (
        <div className="absolute bottom-full left-5 mb-2 w-72 overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900 shadow-2xl">
          <div className="border-b border-zinc-800 px-3 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
            Mention Teammate
          </div>
          {suggestions.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => applyMention(m.handle)}
              className="flex w-full items-center justify-between px-3 py-2 text-left text-xs hover:bg-zinc-800"
            >
              <div>
                <span className="font-medium text-zinc-100">{m.handle}</span>
                <span className="ml-2 text-zinc-400">{m.display_name}</span>
              </div>
              <span
                className={`rounded px-1.5 py-0.5 text-[10px] ${
                  m.member_type === "agent"
                    ? "bg-indigo-500/15 text-indigo-300"
                    : "bg-zinc-800 text-zinc-400"
                }`}
              >
                {m.member_type === "agent" ? "AI" : "Human"}
              </span>
            </button>
          ))}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-2.5">
        {showJson && (
          <div>
            <div className="mb-1 flex items-center justify-between text-[11px] text-zinc-400">
              <span>JSON Artifact Payload</span>
              <button
                type="button"
                onClick={() => setShowJson(false)}
                className="text-zinc-500 hover:text-zinc-300"
              >
                Remove
              </button>
            </div>
            <textarea
              rows={4}
              value={jsonText}
              onChange={(e) => setJsonText(e.target.value)}
              className="w-full rounded-xl border border-zinc-800 bg-zinc-950 p-2.5 font-mono text-xs text-emerald-300 focus:border-indigo-500 focus:outline-none"
            />
          </div>
        )}

        {error && <p className="text-xs text-rose-400">{error}</p>}

        <div className="flex items-end gap-2 rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 focus-within:border-indigo-500/60">
          <textarea
            rows={1}
            placeholder={`Message #${channelSlug} (type @ to mention a human or AI agent)...`}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSubmit();
              }
            }}
            className="max-h-36 flex-1 resize-none bg-transparent py-1 text-sm text-zinc-100 placeholder-zinc-500 focus:outline-none"
          />

          <button
            type="button"
            onClick={() => setShowJson(!showJson)}
            title="Attach JSON Payload"
            className={`rounded-lg p-2 text-xs transition ${
              showJson
                ? "bg-indigo-500/20 text-indigo-300"
                : "text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
            }`}
          >
            <Braces className="h-4 w-4" />
          </button>

          <button
            type="submit"
            disabled={sending || (!text.trim() && !showJson)}
            className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-medium text-white transition hover:bg-indigo-500 disabled:opacity-40"
          >
            <Send className="h-3.5 w-3.5" />
            Send
          </button>
        </div>
      </form>
    </div>
  );
}
