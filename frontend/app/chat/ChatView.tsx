"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowDown } from "lucide-react";
import ChatHeader from "@/components/ChatHeader";
import ChatInput from "@/components/ChatInput";
import ChatMessage from "@/components/ChatMessage";
import WelcomeScreen from "@/components/WelcomeScreen";
import { ErrorNotice } from "@/components/ui";
import { useApi, useResource } from "@/lib/hooks";
import { useChatStore } from "@/store/chatStore";

export default function ChatView() {
  const api = useApi();
  const { messages, isStreaming, currentModel, send, retry, stop } = useChatStore();
  const models = useResource("models", (client) => client.models());
  const scrollRef = useRef<HTMLDivElement>(null);
  const followRef = useRef(true);
  const [isAway, setIsAway] = useState(false);

  const list = models.data?.models;
  const selected = list?.find((item) => item.id === currentModel);
  const model = selected?.available ? currentModel : (list?.find((item) => item.available)?.id ?? currentModel);
  const noneAvailable = list !== undefined && !list.some((item) => item.available);

  const scrollToBottom = () => {
    const element = scrollRef.current;
    if (element) element.scrollTop = element.scrollHeight;
  };

  useEffect(() => {
    if (followRef.current) scrollToBottom();
  }, [messages]);

  const handleScroll = () => {
    const element = scrollRef.current;
    if (!element) return;
    const atBottom = element.scrollHeight - element.scrollTop - element.clientHeight < 80;
    followRef.current = atBottom;
    setIsAway(!atBottom);
  };

  const follow = () => {
    followRef.current = true;
    setIsAway(false);
  };

  const handleSend = (content: string) => {
    follow();
    void send(api, content, model);
  };

  const handleRetry = () => {
    follow();
    void retry(api, model);
  };

  return (
    <div className="flex h-full min-w-0 flex-col">
      <ChatHeader models={list} model={model} />

      <div className="relative min-h-0 flex-1">
        <div ref={scrollRef} onScroll={handleScroll} className="h-full overflow-y-auto px-3 py-4 md:px-6">
          <div className="mx-auto flex max-w-3xl flex-col gap-4">
            {models.error && <ErrorNotice error={models.error} onRetry={models.reload} />}
            {noneAvailable && (
              <p role="alert" className="panel p-3 text-sm text-warning">
                No models are available. Ask the administrator to configure one, then reload.
              </p>
            )}
            {messages.length === 0 ? (
              <WelcomeScreen onSuggestion={handleSend} disabled={noneAvailable} />
            ) : (
              <ol className="flex flex-col gap-6">
                {messages.map((message, index) => {
                  const isLast = index === messages.length - 1;
                  return (
                    <ChatMessage
                      key={message.id}
                      message={message}
                      isStreaming={isStreaming && isLast}
                      onRetry={isLast ? handleRetry : undefined}
                    />
                  );
                })}
              </ol>
            )}
          </div>
        </div>
        {isAway && messages.length > 0 && (
          <button
            type="button"
            className="btn btn-secondary absolute bottom-2 left-1/2 -translate-x-1/2 bg-elevated"
            onClick={() => {
              follow();
              scrollToBottom();
            }}
          >
            <ArrowDown aria-hidden className="size-4" />
            Jump to latest
          </button>
        )}
      </div>

      <p role="status" className="sr-only">
        {isStreaming ? "Nova is responding" : ""}
      </p>

      <div className="border-t border-subtle px-3 py-2 md:px-6">
        <div className="mx-auto max-w-3xl">
          <ChatInput onSend={handleSend} onStop={stop} isStreaming={isStreaming} canSend={!noneAvailable} />
          <p className="mt-2 text-center text-xs text-muted">Nova can make mistakes. Check important information.</p>
        </div>
      </div>
    </div>
  );
}
