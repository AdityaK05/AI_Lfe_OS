"use client";

import { useId, useRef, useState, type FormEvent } from "react";
import { Check, Undo2 } from "lucide-react";
import { ErrorNotice, Page, PageHeader, ResourceView } from "@/components/ui";
import type { Routine } from "@/lib/api";
import { useApi, useResource, useSubmit } from "@/lib/hooks";

function RoutineRow({ routine, onChanged }: { routine: Routine; onChanged: () => Promise<unknown> }) {
  const api = useApi();
  const { busy, error, run } = useSubmit();
  const done = routine.completed_today;

  const toggle = () =>
    run(async () => {
      await (done ? api.undoRoutine(routine.id) : api.completeRoutine(routine.id));
      await onChanged();
    });

  return (
    <li className="flex flex-col gap-2 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 flex-1 basis-40">
          <p>{routine.title}</p>
          <p className="text-xs text-muted">
            {routine.frequency === "weekly" ? "Weekly" : "Daily"}
            {routine.time_of_day ? ` at ${routine.time_of_day.slice(0, 5)}` : ""}
          </p>
        </div>
        {done && <span className="chip text-success">Done today</span>}
        <button
          type="button"
          className={`btn ${done ? "btn-ghost" : "btn-secondary"}`}
          onClick={toggle}
          aria-disabled={busy}
          aria-label={done ? `Undo: ${routine.title}` : `Mark done: ${routine.title}`}
        >
          {done ? <Undo2 aria-hidden className="size-4" /> : <Check aria-hidden className="size-4" />}
          {busy ? "Saving…" : done ? "Undo" : "Mark done"}
        </button>
      </div>
      {error && <ErrorNotice error={error} onRetry={toggle} />}
    </li>
  );
}

export default function RoutinesView() {
  const api = useApi();
  const [title, setTitle] = useState("");
  const [frequency, setFrequency] = useState<Routine["frequency"]>("daily");
  const [time, setTime] = useState("");
  const [invalid, setInvalid] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const errorId = useId();
  const add = useSubmit();
  const routines = useResource("routines", (client) => client.routines());

  const handleAdd = (event: FormEvent) => {
    event.preventDefault();
    const trimmed = title.trim();
    if (!trimmed) {
      setInvalid(true);
      inputRef.current?.focus();
      return;
    }
    void add.run(async () => {
      await api.createRoutine({ title: trimmed, frequency, time_of_day: time.slice(0, 5) || null });
      setTitle("");
      setTime("");
      routines.reload();
    });
  };

  return (
    <Page>
      <PageHeader title="Routines" description="Track what you do every day or week." />

      <form onSubmit={handleAdd} noValidate className="flex flex-col gap-2">
        <div className="flex flex-wrap items-end gap-2">
          <label className="flex min-w-0 flex-1 basis-48 flex-col gap-1 text-sm font-medium">
            New routine
            <input
              ref={inputRef}
              className="field font-normal"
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
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium">
            Frequency
            <select
              className="field font-normal"
              value={frequency}
              onChange={(event) => setFrequency(event.target.value as Routine["frequency"])}
            >
              <option value="daily">Daily</option>
              <option value="weekly">Weekly</option>
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium">
            Time (optional)
            <input type="time" className="field font-normal" value={time} onChange={(event) => setTime(event.target.value)} />
          </label>
          <button type="submit" className="btn btn-primary" disabled={add.busy}>
            {add.busy ? "Adding…" : "Add routine"}
          </button>
        </div>
        {invalid && (
          <p id={errorId} role="alert" className="text-sm text-danger">
            Enter a title for the routine.
          </p>
        )}
        {add.error && <ErrorNotice id={errorId} error={add.error} />}
      </form>

      <ResourceView
        resource={routines}
        isEmpty={(data) => data.length === 0}
        empty="No routines yet. Add your first routine above."
      >
        {(data) => (
          <ul className="rows border-y border-subtle">
            {data.map((routine) => (
              <RoutineRow key={routine.id} routine={routine} onChanged={routines.reload} />
            ))}
          </ul>
        )}
      </ResourceView>
    </Page>
  );
}
