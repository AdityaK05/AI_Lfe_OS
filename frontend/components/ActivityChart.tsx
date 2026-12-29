"use client";

import { Bar, BarChart, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { ProgressDay } from "@/lib/api";
import { formatDay } from "@/lib/format";

const tick = { fill: "var(--text-muted)", fontSize: 12 };
const weekday = (date: string) => formatDay(date, { weekday: "short" });

export default function ActivityChart({ days }: { days: ProgressDay[] }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={days} margin={{ top: 8, right: 8, bottom: 16, left: 0 }}>
        <XAxis
          dataKey="date"
          tickFormatter={weekday}
          tick={tick}
          stroke="var(--border-strong)"
          label={{ value: "Date", position: "insideBottom", offset: -12, ...tick }}
        />
        <YAxis
          allowDecimals={false}
          width={40}
          tick={tick}
          stroke="var(--border-strong)"
          label={{ value: "Completed", angle: -90, position: "insideLeft", offset: 12, ...tick }}
        />
        <Tooltip
          cursor={{ fill: "var(--border-subtle)" }}
          labelFormatter={(date) => formatDay(String(date), { weekday: "short", month: "short", day: "numeric" })}
          contentStyle={{
            background: "var(--bg-elevated)",
            border: "1px solid var(--border-subtle)",
            borderRadius: 8,
            color: "var(--text-primary)",
          }}
        />
        <Legend verticalAlign="top" height={24} />
        <Bar dataKey="tasks_completed" name="Tasks" fill="var(--accent)" isAnimationActive={false} />
        <Bar dataKey="routines_completed" name="Routines" fill="var(--border-strong)" isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}
