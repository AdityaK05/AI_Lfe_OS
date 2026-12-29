"use client";

import { useId, useRef, useState, type FormEvent } from "react";
import { Trash2 } from "lucide-react";
import ConfirmDialog from "@/components/ConfirmDialog";
import { ErrorNotice, Page, PageHeader, ResourceView } from "@/components/ui";
import type { Task } from "@/lib/api";
import { formatDay } from "@/lib/format";
import { useApi, useResource, useSubmit } from "@/lib/hooks";

const PAGE_SIZE = 50;

interface TaskRowProps {
  task: Task;
  onChanged: () => Promise<unknown>;
  onDelete: () => void;
}

function TaskRow({ task, onChanged, onDelete }: TaskRowProps) {
  const api = useApi();
  const { busy, error, run } = useSubmit();
  const done = task.status === "DONE";

  const toggle = () =>
    run(async () => {
      await api.updateTask(task.id, { status: done ? "TODO" : "DONE" });
      await onChanged();
    });

  return (
    <li className="flex flex-col gap-2 py-2">
      <div className="flex items-center gap-2">
        <label className="flex min-h-11 min-w-0 flex-1 cursor-pointer items-center gap-3">
          <input
            type="checkbox"
            className="size-5 shrink-0 accent-accent"
            checked={done}
            aria-busy={busy}
            onChange={toggle}
          />
          <span className="min-w-0">
            <span className={`block ${done ? "text-muted line-through" : ""}`}>{task.title}</span>
            {task.description && <span className="block text-sm text-muted">{task.description}</span>}
            {task.due_date && <span className="block text-xs text-muted">Due {formatDay(task.due_date)}</span>}
          </span>
        </label>
        {task.status === "IN_PROGRESS" && <span className="chip text-info">In progress</span>}
        <button type="button" className="btn btn-ghost btn-icon" onClick={onDelete} aria-label={`Delete task: ${task.title}`}>
          <Trash2 aria-hidden className="size-4" />
        </button>
      </div>
      {error && <ErrorNotice error={error} onRetry={toggle} />}
    </li>
  );
}

export default function TasksView() {
  const api = useApi();
  const [offset, setOffset] = useState(0);
  const [title, setTitle] = useState("");
  const [invalid, setInvalid] = useState(false);
  const [deleting, setDeleting] = useState<Task | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const errorId = useId();
  const add = useSubmit();
  const remove = useSubmit();
  const tasks = useResource(`tasks:${offset}`, (client) => client.tasks({ limit: PAGE_SIZE, offset }));

  const handleAdd = (event: FormEvent) => {
    event.preventDefault();
    const trimmed = title.trim();
    if (!trimmed) {
      setInvalid(true);
      inputRef.current?.focus();
      return;
    }
    void add.run(async () => {
      await api.createTask(trimmed);
      setTitle("");
      tasks.reload();
    });
  };

  const closeDialog = () => {
    setDeleting(null);
    remove.clearError();
  };

  const confirmDelete = () => {
    if (!deleting) return;
    void remove.run(async () => {
      await api.deleteTask(deleting.id);
      setDeleting(null);
      tasks.reload();
      // The input stays inert until the modal dialog has closed.
      requestAnimationFrame(() => inputRef.current?.focus());
    });
  };

  return (
    <Page>
      <PageHeader title="Tasks" description="Add, complete and delete your tasks." />

      <form onSubmit={handleAdd} noValidate className="flex flex-col gap-2">
        <label htmlFor="new-task" className="text-sm font-medium">
          New task
        </label>
        <div className="flex flex-wrap gap-2">
          <input
            ref={inputRef}
            id="new-task"
            className="field flex-1 basis-48"
            maxLength={200}
            value={title}
            readOnly={add.busy}
            aria-invalid={invalid || add.error ? true : undefined}
            aria-describedby={invalid || add.error ? errorId : undefined}
            onChange={(event) => {
              setTitle(event.target.value);
              setInvalid(false);
            }}
          />
          <button type="submit" className="btn btn-primary" disabled={add.busy}>
            {add.busy ? "Adding…" : "Add task"}
          </button>
        </div>
        {invalid && (
          <p id={errorId} role="alert" className="text-sm text-danger">
            Enter a title for the task.
          </p>
        )}
        {add.error && <ErrorNotice id={errorId} error={add.error} />}
      </form>

      <ResourceView
        resource={tasks}
        isEmpty={(data) => data.total === 0}
        empty="No tasks yet. Add your first task above."
      >
        {({ items, total }) => (
          <div className="flex flex-col gap-3">
            <ul className="rows border-y border-subtle">
              {items.map((task) => (
                <TaskRow key={task.id} task={task} onChanged={tasks.reload} onDelete={() => setDeleting(task)} />
              ))}
            </ul>
            {(total > PAGE_SIZE || offset > 0) && (
              <nav aria-label="Task pages" className="flex flex-wrap items-center justify-between gap-2">
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                >
                  Previous
                </button>
                <p className="text-sm text-muted">
                  {items.length ? `${offset + 1}–${offset + items.length}` : "0"} of {total}
                </p>
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={offset + PAGE_SIZE >= total}
                  onClick={() => setOffset(offset + PAGE_SIZE)}
                >
                  Next
                </button>
              </nav>
            )}
          </div>
        )}
      </ResourceView>

      <ConfirmDialog
        open={deleting !== null}
        title="Delete task?"
        confirmLabel="Delete"
        busy={remove.busy}
        onConfirm={confirmDelete}
        onCancel={closeDialog}
      >
        <p>“{deleting?.title}” will be permanently deleted.</p>
        {remove.error && <ErrorNotice error={remove.error} />}
      </ConfirmDialog>
    </Page>
  );
}
