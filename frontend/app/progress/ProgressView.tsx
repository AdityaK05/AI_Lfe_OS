"use client";

import WeeklyActivity from "@/components/WeeklyActivity";
import { LastUpdated, Page, PageHeader, ResourceView, Section } from "@/components/ui";
import { useResource } from "@/lib/hooks";

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="flex flex-col-reverse justify-end py-3 sm:px-3">
      <dt className="text-sm text-secondary">{label}</dt>
      <dd className="text-2xl font-semibold tabular-nums">{value}</dd>
    </div>
  );
}

export default function ProgressView() {
  const progress = useResource("progress", (api) => api.progress(), 60000);

  return (
    <Page>
      <PageHeader title="Progress" description="What you completed today and over the last week." />
      <ResourceView
        resource={progress}
        skeleton={
          <div role="status" aria-label="Loading" className="flex flex-col gap-8">
            <div className="skeleton h-24" />
            <div className="skeleton h-80" />
          </div>
        }
      >
        {(data) => (
          <>
            <dl className="grid grid-cols-1 divide-y divide-subtle border-y border-subtle sm:grid-cols-3 sm:divide-x sm:divide-y-0">
              <Stat label="Tasks completed today" value={data.tasks_completed_today} />
              <Stat label={`Open tasks of ${data.tasks_total}`} value={data.tasks_open} />
              <Stat label="Routines done today" value={`${data.routines_completed_today} / ${data.routines_total}`} />
            </dl>
            <Section title="Last 7 days" aside={<LastUpdated at={progress.updatedAt} />}>
              {data.days.some((day) => day.tasks_completed || day.routines_completed) ? (
                <WeeklyActivity days={data.days} />
              ) : (
                <p className="panel px-4 py-6 text-sm text-secondary">
                  Nothing completed in the last 7 days. Complete a task or routine to see it here.
                </p>
              )}
            </Section>
          </>
        )}
      </ResourceView>
    </Page>
  );
}
