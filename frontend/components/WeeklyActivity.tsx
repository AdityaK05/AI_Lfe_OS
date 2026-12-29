"use client";

import dynamic from "next/dynamic";
import type { ProgressDay } from "@/lib/api";
import { formatDay } from "@/lib/format";

const ActivityChart = dynamic(() => import("./ActivityChart"), {
  ssr: false,
  loading: () => <div role="status" aria-label="Loading chart" className="skeleton h-full" />,
});

export default function WeeklyActivity({ days }: { days: ProgressDay[] }) {
  return (
    <figure className="panel flex min-w-0 flex-col gap-2 p-3">
      <figcaption className="text-sm text-secondary">Completed per day, last 7 days</figcaption>
      <div className="h-64 min-w-0">
        <ActivityChart days={days} />
      </div>
      <details>
        <summary className="flex min-h-11 cursor-pointer items-center text-sm font-medium">View as table</summary>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <caption className="sr-only">Completed tasks and routines per day</caption>
            <thead>
              <tr className="border-b border-subtle">
                <th scope="col" className="py-2 font-medium">Date</th>
                <th scope="col" className="py-2 text-right font-medium">Tasks</th>
                <th scope="col" className="py-2 text-right font-medium">Routines</th>
              </tr>
            </thead>
            <tbody className="rows">
              {days.map((day) => (
                <tr key={day.date}>
                  <th scope="row" className="py-2 font-normal">{formatDay(day.date)}</th>
                  <td className="py-2 text-right tabular-nums">{day.tasks_completed}</td>
                  <td className="py-2 text-right tabular-nums">{day.routines_completed}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}
