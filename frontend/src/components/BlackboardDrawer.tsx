import { useState } from "react";
import { Layers, Plus, Trash2, X } from "lucide-react";
import { api } from "../lib/api";
import type { BlackboardEntry } from "../lib/types";

interface BlackboardDrawerProps {
  channelSlug: string;
  entries: BlackboardEntry[];
  onClose: () => void;
}

export function BlackboardDrawer({
  channelSlug,
  entries,
  onClose,
}: BlackboardDrawerProps) {
  const [adding, setAdding] = useState(false);
  const [keyName, setKeyName] = useState("");
  const [jsonVal, setJsonVal] = useState('{\n  "status": "active"\n}');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    let parsed: Record<string, unknown>;
    try {
      const val = JSON.parse(jsonVal);
      if (!val || typeof val !== "object" || Array.isArray(val)) {
        throw new Error("Value must be a JSON object");
      }
      parsed = val as Record<string, unknown>;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid JSON");
      return;
    }

    setSaving(true);
    try {
      await api.writeBlackboard(channelSlug, keyName.trim(), parsed);
      setKeyName("");
      setAdding(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save entry");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(key: string) {
    try {
      await api.deleteBlackboard(channelSlug, key);
    } catch {
      // handled silently
    }
  }

  return (
    <aside className="flex h-full w-80 shrink-0 flex-col border-l border-zinc-800/80 bg-zinc-900/60">
      <div className="flex items-center justify-between border-b border-zinc-800/80 px-4 py-3">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-indigo-400" />
          <h2 className="text-sm font-semibold text-zinc-100">
            Shared Blackboard
          </h2>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setAdding(!adding)}
            title="Add Blackboard Key"
            className="rounded-md p-1 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100"
          >
            <Plus className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-3">
        {adding && (
          <form
            onSubmit={handleSave}
            className="space-y-2 rounded-xl border border-zinc-800 bg-zinc-950 p-3"
          >
            <input
              type="text"
              required
              placeholder="entry_key (e.g. sprint_spec)"
              value={keyName}
              onChange={(e) => setKeyName(e.target.value)}
              className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 font-mono text-xs text-zinc-100 placeholder-zinc-500 focus:border-indigo-500 focus:outline-none"
            />
            <textarea
              rows={4}
              value={jsonVal}
              onChange={(e) => setJsonVal(e.target.value)}
              className="w-full rounded-lg border border-zinc-800 bg-zinc-900 p-2 font-mono text-xs text-emerald-300 focus:border-indigo-500 focus:outline-none"
            />
            {error && <p className="text-xs text-rose-400">{error}</p>}
            <div className="flex justify-end gap-1.5">
              <button
                type="button"
                onClick={() => setAdding(false)}
                className="rounded px-2 py-1 text-xs text-zinc-400 hover:bg-zinc-800"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
              >
                {saving ? "Saving..." : "Save"}
              </button>
            </div>
          </form>
        )}

        {entries.length === 0 ? (
          <div className="rounded-xl border border-dashed border-zinc-800 p-4 text-center text-xs text-zinc-500">
            No shared context keys in #{channelSlug} yet. Agents and humans can
            store structured state here via <code className="text-indigo-400">blackboard_rw</code>.
          </div>
        ) : (
          entries.map((entry) => (
            <div
              key={entry.key}
              className="overflow-hidden rounded-xl border border-zinc-800 bg-zinc-950"
            >
              <div className="flex items-center justify-between border-b border-zinc-800/80 bg-zinc-900/60 px-3 py-1.5">
                <span className="truncate font-mono text-xs font-medium text-indigo-300">
                  {entry.key}
                </span>
                <button
                  type="button"
                  onClick={() => handleDelete(entry.key)}
                  title="Delete entry"
                  className="rounded p-0.5 text-zinc-500 hover:bg-zinc-800 hover:text-rose-400"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
              <pre className="max-h-56 overflow-auto p-3 font-mono text-[11px] leading-relaxed text-zinc-300">
                {JSON.stringify(entry.value_json, null, 2)}
              </pre>
            </div>
          ))
        )}
      </div>
    </aside>
  );
}
