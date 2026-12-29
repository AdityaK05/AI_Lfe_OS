"use client";

import { formatEventStart } from "@/lib/format";
import { useResource } from "@/lib/hooks";
import { LastUpdated, ResourceView, Section } from "./ui";

export default function CalendarWidget() {
  const calendar = useResource("events", (api) => api.events(7), 60000);

  return (
    <Section title="Calendar, next 7 days" aside={<LastUpdated at={calendar.data?.fetched_at} />}>
      <ResourceView
        resource={calendar}
        isEmpty={(data) => data.events.length === 0}
        empty="No events in the next 7 days."
      >
        {(data) => (
          <ul className="rows border-y border-subtle">
            {data.events.map((event) => (
              <li key={event.id} className="py-2">
                <p className="text-sm">{event.summary}</p>
                <p className="text-xs text-muted">{formatEventStart(event.start)}</p>
              </li>
            ))}
          </ul>
        )}
      </ResourceView>
    </Section>
  );
}
