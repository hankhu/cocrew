import { useState } from "react";
import {
  Braces,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Play,
  X,
} from "lucide-react";
import { api } from "../lib/api";

interface ArtifactCardProps {
  messageId: string;
  artifact: Record<string, unknown>;
  canReplay: boolean;
}

export function ArtifactCard({
  messageId,
  artifact,
  canReplay,
}: ArtifactCardProps) {
  const [expanded, setExpanded] = useState(true);
  const [copied, setCopied] = useState(false);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const formatted = JSON.stringify(artifact, null, 2);

  async function handleCopy() {
    await navigator.clipboard.writeText(formatted);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  }

  function startEdit() {
    setDraft(formatted);
    setError(null);
    setEditing(true);
    setExpanded(true);
  }

  async function handleReplay() {
    setError(null);
    let parsed: Record<string, unknown>;
    try {
      const val = JSON.parse(draft);
      if (!val || typeof val !== "object" || Array.isArray(val)) {
        throw new Error("Artifact must be a JSON object");
      }
      parsed = val as Record<string, unknown>;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid JSON");
      return;
    }
    setSaving(true);
    try {
      await api.replayMessage(messageId, { artifact_json: parsed });
      setEditing(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Replay failed");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="mt-2 overflow-hidden rounded-xl border border-zinc-800 bg-zinc-950/90">
      <div className="flex items-center justify-between border-b border-zinc-800/80 bg-zinc-900/70 px-3 py-1.5">
        <button
          type="button"
          onClick={() => setExpanded(!expanded)}
          className="flex items-center gap-1.5 text-xs font-medium text-zinc-300 hover:text-zinc-100"
        >
          {expanded ? (
            <ChevronDown className="h-3.5 w-3.5 text-zinc-400" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5 text-zinc-400" />
          )}
          <Braces className="h-3.5 w-3.5 text-indigo-400" />
          <span>JSON Artifact</span>
        </button>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={handleCopy}
            className="flex items-center gap-1 rounded px-2 py-0.5 text-[11px] text-zinc-400 transition hover:bg-zinc-800 hover:text-zinc-100"
          >
            {copied ? (
              <Check className="h-3 w-3 text-emerald-400" />
            ) : (
              <Copy className="h-3 w-3" />
            )}
            {copied ? "Copied" : "Copy JSON"}
          </button>

          {canReplay && !editing && (
            <button
              type="button"
              onClick={startEdit}
              className="flex items-center gap-1 rounded bg-indigo-500/15 px-2 py-0.5 text-[11px] font-medium text-indigo-300 ring-1 ring-indigo-500/30 transition hover:bg-indigo-500/25"
            >
              <Play className="h-3 w-3" />
              Edit &amp; Replay
            </button>
          )}
        </div>
      </div>

      {expanded && (
        <div className="p-3">
          {editing ? (
            <div className="space-y-2">
              <textarea
                rows={7}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                className="w-full rounded-lg border border-zinc-700 bg-zinc-900 p-2.5 font-mono text-xs text-zinc-100 focus:border-indigo-500 focus:outline-none"
              />
              {error && (
                <p className="text-xs text-rose-400">{error}</p>
              )}
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setEditing(false)}
                  className="flex items-center gap-1 rounded-md px-2.5 py-1 text-xs text-zinc-400 hover:bg-zinc-800"
                >
                  <X className="h-3.5 w-3.5" />
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={saving}
                  onClick={handleReplay}
                  className="flex items-center gap-1 rounded-md bg-indigo-600 px-3 py-1 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
                >
                  <Play className="h-3 w-3" />
                  {saving ? "Replaying..." : "Save & Replay Mentions"}
                </button>
              </div>
            </div>
          ) : (
            <pre className="max-h-72 overflow-auto font-mono text-xs leading-relaxed text-emerald-300/90">
              {formatted}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}
