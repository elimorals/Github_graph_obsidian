import { describe, it, expect, beforeEach } from "vitest";
import { useChatStore } from "./chat-store";

beforeEach(() => {
  // Reset store between tests
  useChatStore.setState({
    messages: [],
    conversationId: null,
    isStreaming: false,
  });
});

describe("chat-store", () => {
  it("addUserMessage appends with role=user and a fresh id", () => {
    const { addUserMessage } = useChatStore.getState();
    addUserMessage("hello");
    const { messages } = useChatStore.getState();
    expect(messages).toHaveLength(1);
    expect(messages[0].role).toBe("user");
    expect(messages[0].content).toBe("hello");
    expect(messages[0].id).toBeTruthy();
  });

  it("startAssistantMessage returns the id of the appended placeholder", () => {
    const { startAssistantMessage } = useChatStore.getState();
    const id = startAssistantMessage();
    const { messages } = useChatStore.getState();
    expect(messages).toHaveLength(1);
    expect(messages[0].id).toBe(id);
    expect(messages[0].role).toBe("assistant");
    expect(messages[0].content).toBe("");
  });

  it("appendToAssistant only touches the matching id", () => {
    const { startAssistantMessage, appendToAssistant, addUserMessage } =
      useChatStore.getState();

    addUserMessage("hi");
    const id1 = startAssistantMessage();
    addUserMessage("again");
    const id2 = startAssistantMessage();

    appendToAssistant(id1, "first ");
    appendToAssistant(id1, "answer");
    appendToAssistant(id2, "second");

    const messages = useChatStore.getState().messages;
    const m1 = messages.find((m) => m.id === id1)!;
    const m2 = messages.find((m) => m.id === id2)!;
    expect(m1.content).toBe("first answer");
    expect(m2.content).toBe("second");
  });

  it("clearChat resets everything", () => {
    const { addUserMessage, setStreaming, setConversationId, clearChat } =
      useChatStore.getState();
    addUserMessage("x");
    setStreaming(true);
    setConversationId("conv-1");
    clearChat();
    const s = useChatStore.getState();
    expect(s.messages).toEqual([]);
    expect(s.conversationId).toBeNull();
    expect(s.isStreaming).toBe(false);
  });

  it("setConversationId persists the new id", () => {
    useChatStore.getState().setConversationId("abc-123");
    expect(useChatStore.getState().conversationId).toBe("abc-123");
  });
});
