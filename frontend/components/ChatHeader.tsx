"use client";

import { Database, Trash2, Zap } from "lucide-react";
import type { ModelInfo } from "@/lib/api";
import { useChatStore } from "@/store/chatStore";
import ModelSelector from "./ModelSelector";

interface ChatHeaderProps {
  models: ModelInfo[] | undefined;
  model: string;
}

export default function ChatHeader({ models, model }: ChatHeaderProps) {
  const { useRag, useAgent, isStreaming, messages, toggleRag, toggleAgent, setModel, clear } = useChatStore();

  return (
    <header className="flex flex-wrap items-center gap-2 border-b border-subtle px-3 py-2 md:px-6">
      <h1 className="mr-auto text-lg">Chat</h1>
      {/* aria-disabled keeps the button focusable so the explanation can be reached. */}
      <button
        type="button"
        className="btn btn-secondary"
        aria-pressed={useAgent || useRag}
        aria-disabled={useAgent || undefined}
        aria-describedby={useAgent ? "context-locked" : undefined}
        onClick={useAgent ? undefined : toggleRag}
      >
        <Database aria-hidden className="size-4" />
        Context
      </button>
      <button type="button" className="btn btn-secondary" aria-pressed={useAgent} onClick={toggleAgent}>
        <Zap aria-hidden className="size-4" />
        Agent
      </button>
      {useAgent && (
        <p id="context-locked" className="basis-full text-xs text-muted">
          Context is locked while Agent is on: Agent searches Documents itself.
        </p>
      )}
      <div className="flex min-w-0 basis-full items-center gap-2 sm:basis-72">
        <div className="min-w-0 flex-1">
          <ModelSelector models={models} value={model} onSelect={setModel} disabled={isStreaming} />
        </div>
        <button
          type="button"
          className="btn btn-ghost btn-icon"
          onClick={clear}
          disabled={isStreaming || messages.length === 0}
          aria-label="Clear chat"
          title="Clear chat"
        >
          <Trash2 aria-hidden className="size-4" />
        </button>
      </div>
    </header>
  );
}
