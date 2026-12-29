"use client";

import { useState, type FormEvent, type ReactNode } from "react";
import Link from "next/link";
import ActionCard, { ActionStatus, actionTitle, formatValue, UNKNOWN_OUTCOME } from "@/components/ActionCard";
import CalendarWidget from "@/components/CalendarWidget";
import DocumentListWidget from "@/components/DocumentListWidget";
import WeeklyActivity from "@/components/WeeklyActivity";
import { ErrorNotice, LastUpdated, Page, PageHeader, ResourceView, Section, SkeletonRows } from "@/components/ui";
import type { AgentAction, TaskStatus } from "@/lib/api";
import { formatDateTime, formatDay, parseTimestamp } from "@/lib/format";
import { useApi, useResource, useSubmit } from "@/lib/hooks";

const TASK_STATUS: Record<TaskStatus, { label: string; tone: string }> = {
  TODO: { label: "To do", tone: "text-muted" },
  IN_PROGRESS: { label: "In progress", tone: "text-info" },
  DONE: { label: "Done", tone: "text-success" },
};
const MAX_MEMORY_CHARS = 10000;

function Actions({ children }: { children: ReactNode }) {
  const pending = useResource("actions:pending", (api) => api.actions("pending", 20), 15000);
  const recent = useResource("actions:all", (api) => api.actions("all", 10), 15000);
  const [decided, setDecided] = useState<AgentAction | null>(null);

  const announce = (action: AgentAction) => {
    if (action.status === "executing") return `${actionTitle(action)}. ${UNKNOWN_OUTCOME}`;
    const reason = action.status === "failed" && action.result != null ? `. ${formatValue(action.result)}` : "";
    return `${actionTitle(action)}: ${action.status}${reason}`;
  };

  const handleDecided = (action: AgentAction) => {
    setDecided(action);
    pending.reload();
    recent.reload();
  };

  return (
    <>
      <Section title="Pending approvals" aside={<LastUpdated at={pending.updatedAt} />}>
        <p
          role="status"
          className={`text-sm [overflow-wrap:anywhere] empty:hidden ${
            decided?.status === "failed" ? "text-danger" : "text-secondary"
          }`}
        >
          {decided && announce(decided)}
        </p>
        <ResourceView
          resource={pending}
          skeleton={<SkeletonRows rows={1} height="h-18" />}
          isEmpty={(data) => data.items.length === 0}
          empty="Nothing is waiting for your approval."
        >
          {(data) =>
            data.items.map((action) => <ActionCard key={action.id} action={action} onDecided={handleDecided} />)
          }
        </ResourceView>
      </Section>

      {children}

      <Section title="Agent activity" aside={<LastUpdated at={recent.updatedAt} />}>
        <ResourceView
          resource={recent}
          isEmpty={(data) => data.items.length === 0}
          empty="No agent actions yet. Turn on Agent in Chat to propose one."
        >
          {(data) => (
            <ul className="rows border-y border-subtle">
              {data.items.map((action) => (
                <li key={action.id} className="flex items-start justify-between gap-2 py-2">
                  <div className="min-w-0">
                    <p className="text-sm">{actionTitle(action)}</p>
                    <p className="font-mono text-xs text-muted">
                      {action.tool}
                      {action.created_at ? ` · ${formatDateTime(parseTimestamp(action.created_at))}` : ""}
                    </p>
                    {action.status === "failed" && action.result != null && (
                      <p className="text-xs text-danger [overflow-wrap:anywhere]">{formatValue(action.result)}</p>
                    )}
                    {action.status === "executing" && <p className="text-xs text-warning">{UNKNOWN_OUTCOME}</p>}
                  </div>
                  <ActionStatus status={action.status} />
                </li>
              ))}
            </ul>
          )}
        </ResourceView>
      </Section>
    </>
  );
}

function Tasks() {
  const tasks = useResource(
    "tasks:dashboard",
    async (api) => {
      const [active, todo] = await Promise.all([
        api.tasks({ status: "IN_PROGRESS", limit: 6 }),
        api.tasks({ status: "TODO", limit: 6 }),
      ]);
      return [...active.items, ...todo.items].slice(0, 6);
    },
    30000,
  );

  return (
    <Section title="Open tasks" aside={<LastUpdated at={tasks.updatedAt} />}>
      {/* Reserves room for six rows so later sections don't move when data arrives. */}
      <div className="min-h-64">
        <ResourceView resource={tasks} isEmpty={(items) => items.length === 0} empty="No open tasks.">
          {(items) => (
            <ul className="rows border-y border-subtle">
              {items.map((task) => (
                <li key={task.id} className="flex items-start justify-between gap-2 py-2">
                  <div className="min-w-0">
                    <p className="text-sm">{task.title}</p>
                    {task.due_date && <p className="text-xs text-muted">Due {formatDay(task.due_date)}</p>}
                  </div>
                  <span className={`chip ${TASK_STATUS[task.status]?.tone ?? "text-muted"}`}>
                    {TASK_STATUS[task.status]?.label ?? task.status}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </ResourceView>
      </div>
      <Link href="/tasks" className="btn btn-ghost self-start">
        Open Tasks
      </Link>
    </Section>
  );
}

function Emails() {
  const emails = useResource("emails", (api) => api.emails(), 60000);

  return (
    <Section title="Email" aside={<LastUpdated at={emails.data?.fetched_at} />}>
      <ResourceView resource={emails} isEmpty={(data) => data.emails.length === 0} empty="No new email.">
        {(data) => (
          <ul className="rows border-y border-subtle">
            {data.emails.map((email) => (
              <li key={email.id}>
                <a
                  href={`https://mail.google.com/mail/u/0/#inbox/${encodeURIComponent(email.id)}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="block py-2 hover:bg-elevated"
                >
                  <span className="block truncate text-sm font-medium">
                    {email.sender.replace(/<.*>/, "").replace(/"/g, "").trim() || email.sender}
                  </span>
                  <span className="block text-sm">{email.subject || "(no subject)"}</span>
                  <span className="line-clamp-2 text-xs text-muted">{email.snippet}</span>
                  <span className="sr-only">(opens Gmail in a new tab)</span>
                </a>
              </li>
            ))}
          </ul>
        )}
      </ResourceView>
    </Section>
  );
}

function Activity() {
  const progress = useResource("progress", (api) => api.progress(), 60000);

  return (
    <Section title="Last 7 days" aside={<LastUpdated at={progress.updatedAt} />}>
      <ResourceView
        resource={progress}
        skeleton={<div role="status" aria-label="Loading" className="skeleton h-80" />}
        isEmpty={(data) => !data.days.some((day) => day.tasks_completed || day.routines_completed)}
        empty="Nothing completed in the last 7 days."
      >
        {(data) => <WeeklyActivity days={data.days} />}
      </ResourceView>
    </Section>
  );
}

function MemoryPanel() {
  const api = useApi();
  const memories = useResource("memory", (client) => client.memories(), 60000);
  const save = useSubmit();
  const [text, setText] = useState("");
  const [saved, setSaved] = useState(false);

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const value = text.trim();
    if (!value) return;
    setSaved(false);
    void save.run(async () => {
      await api.storeMemory(value);
      setText("");
      setSaved(true);
      void memories.reload();
    });
  };

  return (
    <Section title="Memory" aside={<LastUpdated at={memories.updatedAt} />}>
      <form onSubmit={handleSubmit} className="flex flex-col gap-2">
        <label className="flex flex-col gap-1 text-sm font-medium">
          Save to memory
          <textarea
            className="field resize-y font-normal"
            rows={2}
            maxLength={MAX_MEMORY_CHARS}
            value={text}
            readOnly={save.busy}
            onChange={(event) => {
              setText(event.target.value);
              setSaved(false);
            }}
          />
        </label>
        <button type="submit" className="btn btn-secondary self-start" disabled={save.busy || !text.trim()}>
          {save.busy ? "Saving…" : "Save"}
        </button>
        <p role="status" className="text-sm text-success empty:hidden">
          {saved && "Saved to memory. It may not appear in the list below."}
        </p>
        {save.error && <ErrorNotice error={save.error} />}
      </form>
      <p className="text-sm text-secondary">
        The list shows memories related to your goals and plans, not necessarily the most recent.
      </p>
      <ResourceView
        resource={memories}
        isEmpty={(data) => data.results.length === 0}
        empty="No memories related to goals and plans yet."
      >
        {(data) => (
          <ul className="rows border-y border-subtle">
            {data.results.slice(0, 5).map((memory) => (
              <li key={memory.id} className="py-2">
                <p className="line-clamp-3 text-sm text-secondary">{memory.text}</p>
              </li>
            ))}
          </ul>
        )}
      </ResourceView>
    </Section>
  );
}

export default function DashboardView() {
  return (
    <Page wide>
      <PageHeader title="Dashboard" description="Approvals, schedule, tasks and documents." />
      <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-8">
          <Actions>
            <Tasks />
            <Activity />
          </Actions>
        </div>
        <div className="flex min-w-0 flex-col gap-8">
          <CalendarWidget />
          <Emails />
          <DocumentListWidget />
          <MemoryPanel />
        </div>
      </div>
    </Page>
  );
}
