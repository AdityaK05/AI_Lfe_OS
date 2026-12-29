"use client";

import type { Message } from "@/store/chatStore";
import ActionCard from "./ActionCard";
import Markdown from "./Markdown";
import { ErrorNotice } from "./ui";

interface ChatMessageProps {
  message: Message;
  isStreaming: boolean;
  onRetry?: () => void;
}

export default function ChatMessage({ message, isStreaming, onRetry }: ChatMessageProps) {
  const { role, content, actions, model, error, stopped } = message;

  if (role === "user") {
    return (
      <li className="flex justify-end">
        <div className="panel max-w-[85%] whitespace-pre-wrap px-4 py-2">
          <span className="sr-only">You: </span>
          {content}
        </div>
      </li>
    );
  }

  return (
    <li className="flex min-w-0 flex-col gap-3">
      <span className="sr-only">Nova: </span>
      {content && <Markdown content={content} />}
      {isStreaming && !content && <div aria-hidden className="skeleton h-6 w-32" />}
      {actions.map((action) => (
        <ActionCard key={action.id} action={action} />
      ))}
      {error && (
        <ErrorNotice
          error={error}
          onRetry={actions.length ? undefined : onRetry}
          message={
            actions.length
              ? "The reply didn't finish, but the action above was already queued. Check it before asking again."
              : undefined
          }
        />
      )}
      {stopped && <p className="text-sm text-muted">Stopped before the response finished.</p>}
      {model && <p className="font-mono text-xs text-muted">Answered by {model}</p>}
    </li>
  );
}
