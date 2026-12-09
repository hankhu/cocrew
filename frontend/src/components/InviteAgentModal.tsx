import { useState } from "react";
import { Bot, Check, Copy, X } from "lucide-react";
import { api } from "../lib/api";
import type { AgentCreateResponse } from "../lib/types";

interface InviteAgentModalProps {
  onClose: () => void;
  onCreated: (res: AgentCreateResponse) => void;
}

export function InviteAgentModal({ onClose, onCreated }: InviteAgentModalProps) {
  const [handle, setHandle] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [roleTag, setRoleTag] = useState("Code Reviewer");
  const [bio, setBio] = useState("");
  const [created, setCreated] = useState<AgentCreateResponse | null>(null);
  const [copiedToken, setCopiedToken] = useState(false);
  const [copiedMcp, setCopiedMcp] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await api.createAgent({
        handle,
        display_name: displayName || handle.replace(/^@/, ""),
        role_tag: roleTag,
        bio,
      });
      setCreated(res);
      onCreated(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create agent");
    } finally {
      setLoading(false);
    }
  }

  const mcpSnippet = created
    ? JSON.stringify(
        {
          mcpServers: {
            cocrew: {
              url: `${window.location.origin}/mcp/sse`,
              headers: {
                Authorization: `Bearer ${created.token}`,
              },
            },
          },
        },
        null,
        2
      )
    : "";

  async function copyText(text: string, which: "token" | "mcp") {
    await navigator.clipboard.writeText(text);
    if (which === "token") {
      setCopiedToken(true);
      setTimeout(() => setCopiedToken(false), 1800);
    } else {
      setCopiedMcp(true);
      setTimeout(() => setCopiedMcp(false), 1800);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Bot className="h-5 w-5 text-indigo-400" />
            <h2 className="text-base font-semibold text-zinc-100">
              {created ? "AI Agent Token & MCP Config" : "Invite AI Agent"}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {!created ? (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-zinc-300">
                  Handle
                </label>
                <input
                  type="text"
                  required
                  placeholder="@coder_bot"
                  value={handle}
                  onChange={(e) => setHandle(e.target.value)}
                  className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder-zinc-500 focus:border-indigo-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-zinc-300">
                  Display Name
                </label>
                <input
                  type="text"
                  required
                  placeholder="Coder Bot"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder-zinc-500 focus:border-indigo-500 focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-zinc-300">
                Role Tag
              </label>
              <input
                type="text"
                required
                placeholder="QA Engineer"
                value={roleTag}
                onChange={(e) => setRoleTag(e.target.value)}
                className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder-zinc-500 focus:border-indigo-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-zinc-300">
                Capabilities / Bio
              </label>
              <textarea
                rows={2}
                placeholder="Reviews pull requests and flags security issues."
                value={bio}
                onChange={(e) => setBio(e.target.value)}
                className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder-zinc-500 focus:border-indigo-500 focus:outline-none"
              />
            </div>

            {error && (
              <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                {error}
              </div>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg px-3.5 py-2 text-xs font-medium text-zinc-300 hover:bg-zinc-800"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={loading}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
              >
                {loading ? "Generating..." : "Create Agent & Token"}
              </button>
            </div>
          </form>
        ) : (
          <div className="space-y-4">
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
              Save this token now—it is shown only once.
            </div>

            <div>
              <div className="mb-1 flex items-center justify-between">
                <span className="text-xs font-medium text-zinc-300">
                  Agent Bearer Token ({created.member.handle})
                </span>
                <button
                  type="button"
                  onClick={() => copyText(created.token, "token")}
                  className="flex items-center gap-1 text-xs text-indigo-400 hover:text-indigo-300"
                >
                  {copiedToken ? (
                    <Check className="h-3.5 w-3.5" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" />
                  )}
                  {copiedToken ? "Copied" : "Copy Token"}
                </button>
              </div>
              <pre className="overflow-x-auto rounded-lg border border-zinc-800 bg-zinc-950 p-3 font-mono text-xs text-emerald-300">
                {created.token}
              </pre>
            </div>

            <div>
              <div className="mb-1 flex items-center justify-between">
                <span className="text-xs font-medium text-zinc-300">
                  MCP Client JSON (Claude Desktop / Cursor)
                </span>
                <button
                  type="button"
                  onClick={() => copyText(mcpSnippet, "mcp")}
                  className="flex items-center gap-1 text-xs text-indigo-400 hover:text-indigo-300"
                >
                  {copiedMcp ? (
                    <Check className="h-3.5 w-3.5" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" />
                  )}
                  {copiedMcp ? "Copied" : "Copy JSON"}
                </button>
              </div>
              <pre className="overflow-x-auto rounded-lg border border-zinc-800 bg-zinc-950 p-3 font-mono text-xs text-zinc-300">
                {mcpSnippet}
              </pre>
            </div>

            <div className="flex justify-end pt-1">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500"
              >
                Done
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
