"use client";

import { useId } from "react";
import type { AgentAction } from "@/lib/api";
import { formatZonedDateTime } from "@/lib/format";
import { useApi, useSubmit } from "@/lib/hooks";
import { useChatStore } from "@/store/chatStore";
import { ErrorNotice } from "./ui";

const STATUS = {
  pending: { label: "Awaiting approval", tone: "text-warning" },
  executing: { label: "Outcome unknown", tone: "text-warning" },
  executed: { label: "Executed", tone: "text-success" },
  failed: { label: "Failed", tone: "text-danger" },
  rejected: { label: "Rejected", tone: "text-muted" },
} as const;

export const UNKNOWN_OUTCOME = "Outcome unknown: check the connected service";

const ARG_LABELS: Record<string, string> = {
  start: "Starts",
  end: "Ends",
  thread_id: "Email thread ID",
  body: "Message",
};

export function formatValue(value: unknown): string {
  return typeof value === "string" ? value : JSON.stringify(value, null, 2);
}

function formatArg(tool: string, name: string, value: unknown): string {
  const isEventTime = tool === "cal_create_event" && (name === "start" || name === "end");
  return isEventTime && typeof value === "string" ? formatZonedDateTime(value) : formatValue(value);
}

export function actionTitle({ tool, args, summary }: AgentAction): string {
  if (tool === "gmail_draft_reply") return "Save a draft reply in Gmail (not sent)";
  // The server summary repeats the raw ISO times, which the card already shows formatted.
  if (tool === "cal_create_event") return `Create calendar event "${formatValue(args?.title)}"`;
  return summary;
}

export function ActionStatus({ status }: { status: AgentAction["status"] }) {
  const { label, tone } = STATUS[status] ?? { label: status, tone: "text-muted" };
  return <span className={`chip ${tone}`}>{label}</span>;
}

interface ActionCardProps {
  action: AgentAction;
  onDecided?: (action: AgentAction) => void;
}

export default function ActionCard({ action, onDecided }: ActionCardProps) {
  const api = useApi();
  const updateAction = useChatStore((state) => state.updateAction);
  const { busy, error, run } = useSubmit();
  const titleId = useId();

  const apply = (item: AgentAction) => {
    updateAction(item);
    onDecided?.(item);
  };

  const decide = (decision: "approve" | "reject") =>
    run(async () => {
      try {
        apply(await api.decideAction(action.id, decision));
      } catch (caught) {
        // The action may have changed on the server (decided elsewhere, or failed while executing).
        const latest = await api.actions("all", 50).catch(() => null);
        const current = latest?.items.find((item) => item.id === action.id);
        if (current && current.status !== action.status) apply(current);
        throw caught;
      }
    });

  return (
    <article aria-labelledby={titleId} className="panel flex min-w-0 flex-col gap-3 p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 id={titleId} className="text-sm">
            {actionTitle(action)}
          </h3>
          <p className="font-mono text-xs text-muted">{action.tool}</p>
        </div>
        <ActionStatus status={action.status} />
      </div>

      <dl className="rows border-y border-subtle text-sm">
        {Object.entries(action.args ?? {}).map(([name, value]) => (
          <div key={name} className="flex flex-col gap-1 py-2">
            <dt className="font-mono text-xs text-muted">{ARG_LABELS[name] ?? name}</dt>
            <dd className="whitespace-pre-wrap [overflow-wrap:anywhere]">{formatArg(action.tool, name, value)}</dd>
          </div>
        ))}
      </dl>

      {action.status === "executing" && (
        <p role="status" className="text-sm text-warning">
          {UNKNOWN_OUTCOME}
        </p>
      )}

      {action.status !== "pending" && action.result != null && (
        <p role="status" className="whitespace-pre-wrap text-sm text-secondary [overflow-wrap:anywhere]">
          Result: {formatValue(action.result)}
        </p>
      )}

      {error && <ErrorNotice error={error} />}

      {action.status === "pending" && (
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn btn-primary" disabled={busy} onClick={() => decide("approve")}>
            Approve
          </button>
          <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => decide("reject")}>
            Reject
          </button>
          {busy && (
            <span role="status" className="self-center text-sm text-muted">
              Working…
            </span>
          )}
        </div>
      )}
    </article>
  );
}
