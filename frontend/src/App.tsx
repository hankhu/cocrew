import { useCallback, useEffect, useState } from "react";
import { AuthScreen } from "./components/AuthScreen";
import { BlackboardDrawer } from "./components/BlackboardDrawer";
import { ChatStream } from "./components/ChatStream";
import { CreateChannelModal } from "./components/CreateChannelModal";
import { InviteAgentModal } from "./components/InviteAgentModal";
import { Sidebar } from "./components/Sidebar";
import { useEventStream } from "./hooks/useEventStream";
import { api, getStoredToken, setStoredToken } from "./lib/api";
import type { BlackboardEntry, Channel, Member, Message } from "./lib/types";

export default function App() {
  const [token, setToken] = useState<string | null>(() => getStoredToken());
  const [currentUser, setCurrentUser] = useState<Member | null>(null);
  const [authChecked, setAuthChecked] = useState(false);

  const [channels, setChannels] = useState<Channel[]>([]);
  const [activeChannelSlug, setActiveChannelSlug] = useState<string>("general");
  const [members, setMembers] = useState<Member[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [blackboard, setBlackboard] = useState<BlackboardEntry[]>([]);

  const [blackboardOpen, setBlackboardOpen] = useState(true);
  const [showInviteModal, setShowInviteModal] = useState(false);
  const [showCreateChannel, setShowCreateChannel] = useState(false);

  const handleLogout = useCallback(() => {
    setStoredToken(null);
    setToken(null);
    setCurrentUser(null);
    setChannels([]);
    setMembers([]);
    setMessages([]);
    setBlackboard([]);
  }, []);

  // Verify stored token & load initial workspace metadata
  useEffect(() => {
    if (!token) {
      setAuthChecked(true);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const [me, chs, mems] = await Promise.all([
          api.me(),
          api.listChannels(),
          api.listMembers(),
        ]);
        if (cancelled) return;
        setCurrentUser(me);
        setChannels(chs);
        setMembers(mems);
        if (chs.length > 0 && !chs.some((c) => c.slug === activeChannelSlug)) {
          setActiveChannelSlug(chs[0].slug);
        }
      } catch {
        if (!cancelled) handleLogout();
      } finally {
        if (!cancelled) setAuthChecked(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token, handleLogout]);

  // Load channel messages & blackboard when activeChannelSlug or currentUser changes
  useEffect(() => {
    if (!currentUser || !activeChannelSlug) return;
    let cancelled = false;
    (async () => {
      try {
        const [msgs, bb] = await Promise.all([
          api.getMessages(activeChannelSlug, 100),
          api.listBlackboard(activeChannelSlug),
        ]);
        if (!cancelled) {
          setMessages(msgs);
          setBlackboard(bb);
        }
      } catch {
        // ignore transient load error
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [currentUser, activeChannelSlug]);

  const { connected } = useEventStream(currentUser ? token : null, {
    onMessageCreated: (channelSlug, msg) => {
      if (channelSlug !== activeChannelSlug) return;
      setMessages((prev) =>
        prev.some((m) => m.id === msg.id) ? prev : [...prev, msg]
      );
    },
    onMessageUpdated: (channelSlug, msg) => {
      if (channelSlug !== activeChannelSlug) return;
      setMessages((prev) => prev.map((m) => (m.id === msg.id ? msg : m)));
    },
    onPresenceChanged: (memberId, status) => {
      setMembers((prev) =>
        prev.map((m) => (m.id === memberId ? { ...m, status } : m))
      );
      setCurrentUser((prev) =>
        prev && prev.id === memberId ? { ...prev, status } : prev
      );
    },
    onBlackboardUpdated: (channelSlug, action, entry, deletedKey) => {
      if (channelSlug !== activeChannelSlug) return;
      if (action === "delete" && deletedKey) {
        setBlackboard((prev) => prev.filter((e) => e.key !== deletedKey));
      } else if (action === "upsert" && entry) {
        setBlackboard((prev) => {
          const exists = prev.some((e) => e.key === entry.key);
          if (exists) {
            return prev.map((e) => (e.key === entry.key ? entry : e));
          }
          return [entry, ...prev];
        });
      }
    },
    onMemberCreated: (member) => {
      setMembers((prev) =>
        prev.some((m) => m.id === member.id) ? prev : [...prev, member]
      );
    },
    onChannelCreated: (channel) => {
      setChannels((prev) =>
        prev.some((c) => c.id === channel.id) ? prev : [...prev, channel]
      );
    },
  });

  if (!authChecked) {
    return (
      <div className="flex h-screen items-center justify-center bg-zinc-950 text-sm text-zinc-400">
        Loading workspace...
      </div>
    );
  }

  if (!token || !currentUser) {
    return (
      <AuthScreen
        onAuthenticated={(newToken, member) => {
          setStoredToken(newToken);
          setToken(newToken);
          setCurrentUser(member);
        }}
      />
    );
  }

  const activeChannel = channels.find((c) => c.slug === activeChannelSlug);

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-zinc-950 text-zinc-100">
      <Sidebar
        currentUser={currentUser}
        channels={channels}
        activeChannelSlug={activeChannelSlug}
        members={members}
        connected={connected}
        onSelectChannel={setActiveChannelSlug}
        onOpenCreateChannel={() => setShowCreateChannel(true)}
        onOpenInviteAgent={() => setShowInviteModal(true)}
        onLogout={handleLogout}
      />

      <ChatStream
        channel={activeChannel}
        messages={messages}
        members={members}
        currentUser={currentUser}
        blackboardOpen={blackboardOpen}
        blackboardCount={blackboard.length}
        onToggleBlackboard={() => setBlackboardOpen((v) => !v)}
      />

      {blackboardOpen && (
        <BlackboardDrawer
          channelSlug={activeChannelSlug}
          entries={blackboard}
          onClose={() => setBlackboardOpen(false)}
        />
      )}

      {showInviteModal && (
        <InviteAgentModal
          onClose={() => setShowInviteModal(false)}
          onCreated={(res) => {
            setMembers((prev) =>
              prev.some((m) => m.id === res.member.id)
                ? prev
                : [...prev, res.member]
            );
          }}
        />
      )}

      {showCreateChannel && (
        <CreateChannelModal
          onClose={() => setShowCreateChannel(false)}
          onCreated={(ch) => {
            setChannels((prev) =>
              prev.some((c) => c.id === ch.id) ? prev : [...prev, ch]
            );
            setActiveChannelSlug(ch.slug);
          }}
        />
      )}
    </div>
  );
}
