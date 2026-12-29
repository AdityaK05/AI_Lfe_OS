"use client";

import { useId, type ReactNode } from "react";
import { AlertTriangle, Lock, Settings2 } from "lucide-react";
import type { ApiError } from "@/lib/api";
import { useAppAuth } from "@/lib/auth";
import { describeError } from "@/lib/errors";
import { parseTimestamp } from "@/lib/format";
import type { Resource } from "@/lib/hooks";

export function Page({ children, wide }: { children: ReactNode; wide?: boolean }) {
  return (
    <div className={`mx-auto flex w-full min-w-0 flex-col gap-8 p-4 md:p-8 ${wide ? "max-w-7xl" : "max-w-3xl"}`}>
      {children}
    </div>
  );
}

export function PageHeader({ title, description }: { title: string; description: string }) {
  return (
    <header className="border-b border-subtle pb-4">
      <h1 className="text-xl">{title}</h1>
      <p className="text-sm text-secondary">{description}</p>
    </header>
  );
}

export function Section({ title, aside, children }: { title: string; aside?: ReactNode; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="flex min-w-0 flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id={id} className="text-base">
          {title}
        </h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

export function SkeletonRows({ rows = 3, height = "h-14" }: { rows?: number; height?: string }) {
  return (
    <div role="status" aria-label="Loading" className="flex flex-col gap-2">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className={`skeleton ${height}`} />
      ))}
    </div>
  );
}

interface ErrorNoticeProps {
  error: ApiError;
  onRetry?: () => void;
  id?: string;
  message?: string;
}

export function ErrorNotice({ error, onRetry, id, message: override }: ErrorNoticeProps) {
  const { mode, signOut } = useAppAuth();
  const { title, message, kind } = describeError(error, mode);
  const Icon = kind === "forbidden" || kind === "auth" ? Lock : kind === "not_configured" ? Settings2 : AlertTriangle;
  const tone = kind === "error" ? "text-danger" : "text-warning";

  return (
    <div id={id} role="alert" className="panel flex flex-wrap items-start gap-3 p-3">
      <Icon aria-hidden className={`mt-1 size-4 shrink-0 ${tone}`} />
      <div className="min-w-0 flex-1 basis-48">
        <p className={`text-sm font-semibold ${tone}`}>{title}</p>
        <p className="text-sm text-secondary">{override ?? message}</p>
        {error.requestId && <p className="font-mono text-xs text-muted">Request ID: {error.requestId}</p>}
      </div>
      <div className="flex gap-2">
        {kind === "auth" && signOut && (
          <button type="button" className="btn btn-secondary" onClick={signOut}>
            Sign out
          </button>
        )}
        {onRetry && (
          <button type="button" className="btn btn-secondary" onClick={onRetry}>
            Retry
          </button>
        )}
      </div>
    </div>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return <p className="panel px-4 py-6 text-sm text-secondary">{children}</p>;
}

interface ResourceViewProps<T> {
  resource: Resource<T>;
  skeleton?: ReactNode;
  isEmpty?: (data: T) => boolean;
  empty?: ReactNode;
  children: (data: T) => ReactNode;
}

export function ResourceView<T>({ resource, skeleton, isEmpty, empty, children }: ResourceViewProps<T>) {
  const { data, error, reload } = resource;
  if (data === undefined) {
    return error ? <ErrorNotice error={error} onRetry={reload} /> : (skeleton ?? <SkeletonRows />);
  }
  return (
    <>
      {error && <ErrorNotice error={error} onRetry={reload} />}
      {isEmpty?.(data) ? <EmptyState>{empty}</EmptyState> : children(data)}
    </>
  );
}

export function LastUpdated({ at }: { at: Date | string | undefined }) {
  if (!at) return null;
  const date = typeof at === "string" ? parseTimestamp(at) : at;
  if (Number.isNaN(date.getTime())) return null;
  return (
    <p className="text-xs text-muted">
      Last updated <time dateTime={date.toISOString()}>{date.toLocaleTimeString()}</time>
    </p>
  );
}
