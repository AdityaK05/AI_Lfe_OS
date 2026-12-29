"use client";

import { Monitor, Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { useMounted } from "@/lib/hooks";

const THEMES = [
  { value: "system", label: "System", icon: Monitor },
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
];

export default function ThemeToggle({ compact }: { compact?: boolean }) {
  const { theme, setTheme } = useTheme();
  const mounted = useMounted();
  const index = Math.max(0, THEMES.findIndex((item) => item.value === (mounted ? theme : "system")));

  if (compact) {
    const current = THEMES[index];
    const next = THEMES[(index + 1) % THEMES.length];
    const label = `Theme: ${current.label}. Switch to ${next.label}`;
    return (
      <button type="button" className="btn btn-ghost btn-icon" onClick={() => setTheme(next.value)} aria-label={label} title={label}>
        <current.icon aria-hidden className="size-4" />
      </button>
    );
  }

  return (
    <label className="flex items-center justify-between gap-2 px-3 text-sm text-secondary">
      Theme
      <select className="field" value={THEMES[index].value} onChange={(event) => setTheme(event.target.value)}>
        {THEMES.map((item) => (
          <option key={item.value} value={item.value}>
            {item.label}
          </option>
        ))}
      </select>
    </label>
  );
}
