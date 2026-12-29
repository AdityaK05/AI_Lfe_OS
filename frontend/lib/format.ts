// The server sends naive UTC timestamps.
export function parseTimestamp(value: string): Date {
  return new Date(/T[\d:.]+$/.test(value) ? `${value}Z` : value);
}

export function parseDateOnly(value: string): Date {
  const [year, month, day] = value.slice(0, 10).split("-").map(Number);
  return new Date(year, month - 1, day);
}

export function formatDay(value: string, options: Intl.DateTimeFormatOptions = { month: "short", day: "numeric" }) {
  const date = parseDateOnly(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString(undefined, options);
}

export function formatDateTime(date: Date): string {
  return date.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function formatZonedDateTime(value: string): string {
  const date = new Date(value);
  // Without an offset the instant is ambiguous, so show what was sent.
  if (!/[T ].*(Z|[+-]\d{2}:?\d{2})$/.test(value) || Number.isNaN(date.getTime())) {
    return `${value} (no time zone given)`;
  }
  return date.toLocaleString(undefined, {
    weekday: "short",
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  });
}

export function formatEventStart(value: string): string {
  if (value.length === 10) return `${formatDay(value)}, all day`;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : formatDateTime(date);
}
