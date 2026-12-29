import { create } from "zustand";
import {
  ApiError,
  MAX_HISTORY,
  MAX_MESSAGE_CHARS,
  toApiError,
  type AgentAction,
  type Api,
  type OutgoingMessage,
} from "@/lib/api";

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  model?: string;
  actions: AgentAction[];
  error?: ApiError;
  stopped?: boolean;
}

interface ChatState {
  messages: Message[];
  draft: string;
  currentModel: string;
  useRag: boolean;
  useAgent: boolean;
  isStreaming: boolean;
  controller: AbortController | null;

  setDraft: (draft: string) => void;
  setModel: (model: string) => void;
  toggleRag: () => void;
  toggleAgent: () => void;
  send: (api: Api, content: string, model: string) => Promise<void>;
  retry: (api: Api, model: string) => Promise<void>;
  stop: () => void;
  updateAction: (action: AgentAction) => void;
  clear: () => void;
  reset: () => void;
}

const initialState = {
  messages: [] as Message[],
  draft: "",
  currentModel: "groq/llama-3.3-70b-versatile",
  useRag: false,
  useAgent: false,
  isStreaming: false,
  controller: null as AbortController | null,
};

const newMessage = (role: Message["role"], content: string): Message => ({
  id: crypto.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`,
  role,
  content,
  actions: [],
});

export const useChatStore = create<ChatState>((set, get) => ({
  ...initialState,

  setDraft: (draft) => set({ draft }),
  setModel: (currentModel) => set({ currentModel }),
  toggleRag: () => set((state) => ({ useRag: !state.useRag })),
  toggleAgent: () => set((state) => ({ useAgent: !state.useAgent })),

  send: async (api, content, model) => {
    const { isStreaming, messages, useRag, useAgent } = get();
    const text = content.trim().slice(0, MAX_MESSAGE_CHARS);
    if (isStreaming || !text) return;

    const user = newMessage("user", text);
    const reply = newMessage("assistant", "");
    const history: OutgoingMessage[] = [...messages, user]
      .filter((message) => message.content.trim())
      .slice(-MAX_HISTORY)
      .map(({ role, content }) => ({ role, content: content.slice(0, MAX_MESSAGE_CHARS) }));
    const controller = new AbortController();
    set({ messages: [...messages, user, reply], isStreaming: true, controller });

    const patch = (change: (message: Message) => Partial<Message>) =>
      set((state) => ({
        messages: state.messages.map((message) =>
          message.id === reply.id ? { ...message, ...change(message) } : message,
        ),
      }));

    let received = false;
    const fail = (error: ApiError) => {
      patch(() => ({ error }));
      // Give the text back for editing when nothing came of it.
      if (!received && !get().draft) set({ draft: text });
    };

    try {
      const stream = api.streamChat({
        messages: history,
        model,
        useRag,
        agent: useAgent,
        signal: controller.signal,
      });
      for await (const event of stream) {
        if (event.error) {
          fail(new ApiError(event.error, 200, "stream_error", event.request_id));
          break;
        }
        const { token, action } = event;
        if (token) {
          received = true;
          patch((message) => ({ content: message.content + token }));
        }
        if (action) {
          received = true;
          patch((message) => ({ actions: [...message.actions, action] }));
        }
        if (event.done && event.model) patch(() => ({ model: event.model }));
      }
    } catch (error) {
      if (controller.signal.aborted) patch(() => ({ stopped: true }));
      else fail(toApiError(error));
    } finally {
      if (get().controller === controller) set({ isStreaming: false, controller: null });
    }
  },

  retry: async (api, model) => {
    const { messages, draft, isStreaming } = get();
    const failed = messages[messages.length - 1];
    const user = messages[messages.length - 2];
    // Resending a reply that queued actions would queue them again.
    if (isStreaming || !failed?.error || failed.actions.length || user?.role !== "user") return;
    set({ messages: messages.slice(0, -2), draft: draft === user.content ? "" : draft });
    await get().send(api, user.content, model);
  },

  stop: () => get().controller?.abort(),

  updateAction: (action) =>
    set((state) => ({
      messages: state.messages.map((message) =>
        message.actions.some((item) => item.id === action.id)
          ? { ...message, actions: message.actions.map((item) => (item.id === action.id ? action : item)) }
          : message,
      ),
    })),

  clear: () => {
    if (!get().isStreaming) set({ messages: [] });
  },

  reset: () => {
    get().controller?.abort();
    set(initialState);
  },
}));
