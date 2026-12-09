import { useEffect, useRef, useState } from "react";
import type { BlackboardEntry, Channel, Member, MemberStatus, Message } from "../lib/types";

export interface StreamHandlers {
  onMessageCreated?: (channelSlug: string, message: Message) => void;
  onMessageUpdated?: (channelSlug: string, message: Message) => void;
  onPresenceChanged?: (memberId: string, status: MemberStatus) => void;
  onBlackboardUpdated?: (
    channelSlug: string,
    action: "upsert" | "delete",
    entry?: BlackboardEntry,
    deletedKey?: string
  ) => void;
  onMemberCreated?: (member: Member) => void;
  onChannelCreated?: (channel: Channel) => void;
}

export function useEventStream(token: string | null, handlers: StreamHandlers) {
  const [connected, setConnected] = useState(false);
  const handlersRef = useRef(handlers);
  handlersRef.current = handlers;

  useEffect(() => {
    if (!token) {
      setConnected(false);
      return;
    }

    const url = `/api/v1/events/stream?token=${encodeURIComponent(token)}`;
    const es = new EventSource(url);

    es.addEventListener("CONNECTED", () => {
      setConnected(true);
    });

    es.addEventListener("MESSAGE_CREATED", (ev) => {
      const data = JSON.parse((ev as MessageEvent).data);
      if (data?.message) {
        handlersRef.current.onMessageCreated?.(data.channel_slug, data.message);
      }
    });

    es.addEventListener("MESSAGE_UPDATED", (ev) => {
      const data = JSON.parse((ev as MessageEvent).data);
      if (data?.message) {
        handlersRef.current.onMessageUpdated?.(data.channel_slug, data.message);
      }
    });

    es.addEventListener("PRESENCE_CHANGED", (ev) => {
      const data = JSON.parse((ev as MessageEvent).data);
      if (data?.member_id && data?.status) {
        handlersRef.current.onPresenceChanged?.(data.member_id, data.status);
      }
    });

    es.addEventListener("BLACKBOARD_UPDATED", (ev) => {
      const data = JSON.parse((ev as MessageEvent).data);
      handlersRef.current.onBlackboardUpdated?.(
        data.channel_slug,
        data.action,
        data.entry,
        data.key
      );
    });

    es.addEventListener("MEMBER_CREATED", (ev) => {
      const data = JSON.parse((ev as MessageEvent).data);
      if (data?.member) {
        handlersRef.current.onMemberCreated?.(data.member);
      }
    });

    es.addEventListener("CHANNEL_CREATED", (ev) => {
      const data = JSON.parse((ev as MessageEvent).data);
      if (data?.channel) {
        handlersRef.current.onChannelCreated?.(data.channel);
      }
    });

    es.onerror = () => {
      setConnected(false);
    };

    return () => {
      setConnected(false);
      es.close();
    };
  }, [token]);

  return { connected };
}
