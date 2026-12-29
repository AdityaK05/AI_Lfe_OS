"use client";

import { useEffect, useRef, useState, type ChangeEvent, type KeyboardEvent } from "react";
import { ArrowUp, Paperclip, Square } from "lucide-react";
import { MAX_MESSAGE_CHARS, UPLOAD_ACCEPT, validateUpload } from "@/lib/api";
import { useApi, useSubmit } from "@/lib/hooks";
import { useChatStore } from "@/store/chatStore";
import { ErrorNotice } from "./ui";

interface ChatInputProps {
  onSend: (message: string) => void;
  onStop: () => void;
  isStreaming: boolean;
  canSend: boolean;
}

export default function ChatInput({ onSend, onStop, isStreaming, canSend }: ChatInputProps) {
  const api = useApi();
  const draft = useChatStore((state) => state.draft);
  const setDraft = useChatStore((state) => state.setDraft);
  const upload = useSubmit();
  const [uploaded, setUploaded] = useState<string | null>(null);
  const [invalidFile, setInvalidFile] = useState<string | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const element = textareaRef.current;
    if (!element) return;
    element.style.height = "auto";
    element.style.height = `${Math.min(element.scrollHeight + 2, 160)}px`;
  }, [draft]);

  const submit = () => {
    const text = draft.trim();
    if (!text || isStreaming || !canSend) return;
    setDraft("");
    onSend(text);
  };

  const handleKeyDown = (event: KeyboardEvent) => {
    if (event.key !== "Enter" || event.shiftKey) return;
    // keyCode 229 covers browsers that end IME composition before keydown.
    if (event.nativeEvent.isComposing || event.keyCode === 229) return;
    event.preventDefault();
    submit();
  };

  const handleFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const problem = validateUpload(file);
    setInvalidFile(problem);
    setUploaded(null);
    upload.clearError();
    if (problem) return;
    void upload.run(async () => {
      const result = await api.uploadDocument(file);
      const hint = useChatStore.getState().useAgent ? "Agent can search it." : "Turn on Context to use it in Chat.";
      setUploaded(`Added ${result.title}. ${hint}`);
    });
  };

  return (
    <div className="flex flex-col gap-2">
      {upload.busy && (
        <p role="status" className="text-sm text-muted">
          Uploading document…
        </p>
      )}
      {uploaded && (
        <p role="status" className="text-sm text-success">
          {uploaded}
        </p>
      )}
      {invalidFile && (
        <p role="alert" className="text-sm text-danger">
          {invalidFile}
        </p>
      )}
      {upload.error && <ErrorNotice error={upload.error} />}

      <form
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
        className="flex items-end gap-2"
      >
        <input ref={fileRef} type="file" accept={UPLOAD_ACCEPT} onChange={handleFile} className="hidden" />
        <button
          type="button"
          className="btn btn-ghost btn-icon"
          onClick={() => fileRef.current?.click()}
          disabled={upload.busy}
          aria-label="Upload document"
          title="Upload document (PDF, TXT or MD, up to 10 MB)"
        >
          <Paperclip aria-hidden className="size-5" />
        </button>
        <textarea
          ref={textareaRef}
          id="chat-input"
          aria-label="Message"
          className="field max-h-40 flex-1 resize-none"
          rows={1}
          maxLength={MAX_MESSAGE_CHARS}
          placeholder="Ask Nova"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={handleKeyDown}
        />
        {isStreaming ? (
          <button type="button" className="btn btn-secondary btn-icon" onClick={onStop} aria-label="Stop generating">
            <Square aria-hidden className="size-4" />
          </button>
        ) : (
          <button
            type="submit"
            className="btn btn-primary btn-icon"
            disabled={!draft.trim() || !canSend}
            aria-label="Send message"
          >
            <ArrowUp aria-hidden className="size-5" />
          </button>
        )}
      </form>
    </div>
  );
}
