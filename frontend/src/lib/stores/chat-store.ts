import { create } from "zustand";
import type { ChatMessage } from "@/types";

interface ChatState {
  messages: ChatMessage[];
  conversationId: string | null;
  isStreaming: boolean;
  useRerank: boolean;
  addUserMessage: (content: string) => void;
  startAssistantMessage: () => string;
  appendToAssistant: (id: string, chunk: string) => void;
  setStreaming: (v: boolean) => void;
  setConversationId: (id: string) => void;
  setUseRerank: (v: boolean) => void;
  clearChat: () => void;
  loadConversation: (id: string, messages: ChatMessage[]) => void;
}

function genId(): string {
  return (
    Math.random().toString(36).slice(2, 11) +
    Date.now().toString(36)
  );
}

export const useChatStore = create<ChatState>((set) => ({
  messages: [],
  conversationId: null,
  isStreaming: false,
  useRerank: true,

  addUserMessage: (content) =>
    set((s) => ({
      messages: [...s.messages, { id: genId(), role: "user", content }],
    })),

  startAssistantMessage: () => {
    const id = genId();
    set((s) => ({
      messages: [...s.messages, { id, role: "assistant", content: "" }],
    }));
    return id;
  },

  appendToAssistant: (id, chunk) =>
    set((s) => ({
      messages: s.messages.map((m) =>
        m.id === id ? { ...m, content: m.content + chunk } : m,
      ),
    })),

  setStreaming: (v) => set({ isStreaming: v }),
  setConversationId: (id) => set({ conversationId: id }),
  setUseRerank: (v) => set({ useRerank: v }),
  clearChat: () =>
    set((s) => ({
      messages: [],
      conversationId: null,
      isStreaming: false,
      useRerank: s.useRerank,
    })),
  loadConversation: (id, messages) =>
    set({
      conversationId: id,
      messages: messages.map((m) => ({
        ...m,
        id: m.id || genId(),
      })),
      isStreaming: false,
    }),
}));
