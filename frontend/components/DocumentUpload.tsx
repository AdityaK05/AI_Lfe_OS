"use client";

import { useState, type DragEvent } from "react";
import { Upload } from "lucide-react";
import { UPLOAD_ACCEPT, validateUpload, type UploadResult } from "@/lib/api";
import { useApi, useSubmit } from "@/lib/hooks";
import { ErrorNotice } from "./ui";

export default function DocumentUpload({ onUploadComplete }: { onUploadComplete?: (result: UploadResult) => void }) {
  const api = useApi();
  const upload = useSubmit();
  const [isDragging, setIsDragging] = useState(false);
  const [result, setResult] = useState<UploadResult | null>(null);
  const [invalid, setInvalid] = useState<string | null>(null);
  const [failedFile, setFailedFile] = useState<File | null>(null);
  const [skipped, setSkipped] = useState<string | null>(null);

  const send = async (file: File) => {
    if (upload.busy) {
      setSkipped(file.name);
      return;
    }
    setSkipped(null);
    const problem = validateUpload(file);
    setInvalid(problem);
    setResult(null);
    upload.clearError();
    if (problem) return;
    setFailedFile(file);
    await upload.run(async () => {
      const data = await api.uploadDocument(file);
      setResult(data);
      setFailedFile(null);
      onUploadComplete?.(data);
    });
  };

  const handleDrop = (event: DragEvent) => {
    event.preventDefault();
    setIsDragging(false);
    const file = event.dataTransfer.files[0];
    if (file) void send(file);
  };

  return (
    <div className="flex flex-col gap-2">
      <label
        onDragOver={(event) => {
          event.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        className={`flex cursor-pointer flex-col items-center gap-1 rounded-lg border border-dashed p-4 text-center focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-ring ${
          isDragging ? "border-accent bg-elevated" : "border-strong"
        }`}
      >
        <Upload aria-hidden className="size-5 text-muted" />
        <span className="text-sm font-medium">{upload.busy ? "Uploading…" : "Drop a file or choose one"}</span>
        <span className="text-xs text-muted">PDF, TXT or MD, up to 10 MB</span>
        <input
          type="file"
          className="sr-only"
          accept={UPLOAD_ACCEPT}
          disabled={upload.busy}
          aria-label="Upload document"
          aria-invalid={invalid ? true : undefined}
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (file) void send(file);
          }}
        />
      </label>
      {skipped && (
        <p role="alert" className="text-sm text-warning [overflow-wrap:anywhere]">
          {skipped} wasn&apos;t added because another upload was in progress. Add it again after that upload finishes.
        </p>
      )}
      {result && (
        <p role="status" className="text-sm text-success">
          Added {result.title} ({result.chunks_added} {result.chunks_added === 1 ? "chunk" : "chunks"}).
        </p>
      )}
      {invalid && (
        <p role="alert" className="text-sm text-danger">
          {invalid}
        </p>
      )}
      {upload.error && (
        <ErrorNotice error={upload.error} onRetry={failedFile ? () => void send(failedFile) : undefined} />
      )}
    </div>
  );
}
