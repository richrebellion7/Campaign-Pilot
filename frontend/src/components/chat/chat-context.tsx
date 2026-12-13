/**
 * Persistent React context holding Analyst Chat state and active SSE streams across navigation.
 *
 * Purpose : Keeps in-flight streams and chat results alive when navigating between App Router pages.
 * Props   : children (ReactNode)
 * Used by : frontend/src/app/layout.tsx, frontend/src/app/chat/page.tsx
 */

"use client";

import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { listClients, streamChat } from "@/lib/api/client";
import type { ClientSummary, FinalAnswerPayload, TraceEvent } from "@/lib/api/types";

const STORAGE_KEY = "campaignpilot.chatState.v1";

interface PersistedChatState {
  clientId: string;
  question: string;
  events: TraceEvent[];
  finalPayload: FinalAnswerPayload | null;
  error: string | null;
}

interface ChatContextValue extends PersistedChatState {
  clients: ClientSummary[];
  loading: boolean;
  setClientId: (clientId: string) => void;
  setQuestion: (question: string) => void;
  submitPrompt: (promptText: string, overrideClientId?: string) => Promise<void>;
  resetChat: () => void;
}

const ChatContext = createContext<ChatContextValue | null>(null);

export function ChatProvider({ children }: { children: ReactNode }) {
  const [clients, setClients] = useState<ClientSummary[]>([]);
  const [clientId, setClientId] = useState<string>("");
  const [question, setQuestion] = useState<string>("");
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [finalPayload, setFinalPayload] = useState<FinalAnswerPayload | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [hydrated, setHydrated] = useState<boolean>(false);
  const inFlightRef = useRef<boolean>(false);

  useEffect(() => {
    listClients()
      .then(setClients)
      .catch(() => setClients([]));

    try {
      const raw = window.sessionStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as Partial<PersistedChatState>;
        if (typeof parsed.clientId === "string") setClientId(parsed.clientId);
        if (typeof parsed.question === "string") setQuestion(parsed.question);
        if (Array.isArray(parsed.events)) setEvents(parsed.events);
        if (parsed.finalPayload !== undefined) setFinalPayload(parsed.finalPayload);
        if (typeof parsed.error === "string" || parsed.error === null) {
          setError(parsed.error ?? null);
        }
      }
    } catch {
      // Ignore malformed sessionStorage data and start with clean state.
    } finally {
      setHydrated(true);
    }
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    const snapshot: PersistedChatState = {
      clientId,
      question,
      events,
      finalPayload,
      error,
    };
    try {
      window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(snapshot));
    } catch {
      // Ignore storage quota errors cleanly.
    }
  }, [hydrated, clientId, question, events, finalPayload, error]);

  const submitPrompt = useCallback(
    async (promptText: string, overrideClientId?: string) => {
      if (!promptText.trim() || inFlightRef.current) return;
      const activeClient = overrideClientId ?? clientId;
      inFlightRef.current = true;
      setLoading(true);
      setError(null);
      setEvents([]);
      setFinalPayload(null);

      try {
        await streamChat(
          promptText.trim(),
          activeClient ? Number(activeClient) : null,
          (evt) => setEvents((prev) => [...prev, evt]),
          (payload) => setFinalPayload(payload)
        );
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to stream answer.");
      } finally {
        inFlightRef.current = false;
        setLoading(false);
      }
    },
    [clientId]
  );

  const resetChat = useCallback(() => {
    if (inFlightRef.current) return;
    setQuestion("");
    setEvents([]);
    setFinalPayload(null);
    setError(null);
    try {
      window.sessionStorage.removeItem(STORAGE_KEY);
    } catch {
      // Ignore storage removal errors cleanly.
    }
  }, []);

  const value = useMemo<ChatContextValue>(
    () => ({
      clients,
      clientId,
      question,
      events,
      finalPayload,
      loading,
      error,
      setClientId,
      setQuestion,
      submitPrompt,
      resetChat,
    }),
    [clients, clientId, question, events, finalPayload, loading, error, submitPrompt, resetChat]
  );

  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
}

export function useChatContext(): ChatContextValue {
  const ctx = useContext(ChatContext);
  if (!ctx) {
    throw new Error("useChatContext must be used inside a ChatProvider");
  }
  return ctx;
}
