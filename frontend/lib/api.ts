export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");

export const MAX_MESSAGE_CHARS = 32000;
export const MAX_HISTORY = 20;
// Stays under the server's 1 MiB JSON limit.
const MAX_CHAT_BYTES = 900_000;
export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
export const UPLOAD_ACCEPT = ".pdf,.txt,.md";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
    readonly requestId?: string,
    readonly retryAfter?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error;
  return new ApiError(error instanceof Error ? error.message : "Unexpected error", 0, "unknown");
}

export interface OutgoingMessage {
  role: "user" | "assistant";
  content: string;
}

export interface AgentAction {
  id: string | number;
  tool: string;
  summary: string;
  args: Record<string, unknown>;
  status: "pending" | "executing" | "executed" | "failed" | "rejected";
  result?: unknown;
  created_at?: string | null;
  decided_at?: string | null;
}

export interface ModelInfo {
  id: string;
  provider: string;
  model_id: string;
  available: boolean;
}

export type TaskStatus = "TODO" | "IN_PROGRESS" | "DONE";

export interface Task {
  id: number | string;
  title: string;
  description: string | null;
  status: TaskStatus;
  due_date: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface Routine {
  id: number | string;
  title: string;
  frequency: "daily" | "weekly";
  time_of_day: string | null;
  completed_today: boolean;
}

export interface ProgressDay {
  date: string;
  tasks_completed: number;
  routines_completed: number;
}

export interface Progress {
  tasks_completed_today: number;
  tasks_open: number;
  tasks_total: number;
  routines_completed_today: number;
  routines_total: number;
  days: ProgressDay[];
  generated_at: string;
}

export interface Email {
  id: string;
  sender: string;
  subject: string;
  snippet: string;
  date: string;
}

export interface CalendarEvent {
  id: string;
  summary: string;
  start: string;
  end: string;
}

export interface DocumentInfo {
  doc_id: string;
  title: string;
  source: string;
  chunks: number;
}

export interface UploadResult {
  doc_id: string;
  title: string;
  source: string;
  chunks_added: number;
  total_chars: number;
}

export interface Memory {
  id: string;
  text: string;
}

export interface StreamEvent {
  token?: string;
  done: boolean;
  action?: AgentAction;
  model?: string;
  error?: string;
  request_id?: string;
}

export function validateUpload(file: File): string | null {
  if (!/\.(pdf|txt|md)$/i.test(file.name)) return "Only PDF, TXT and MD files are supported. Choose a different file.";
  if (file.size > MAX_UPLOAD_BYTES) return "That file is larger than 10 MB. Choose a smaller file.";
  return null;
}

type TokenGetter = () => Promise<string | null>;

async function errorFrom(response: Response): Promise<ApiError> {
  let body: { detail?: unknown; code?: unknown; request_id?: unknown } = {};
  try {
    body = (await response.json()) ?? {};
  } catch {
    // Non-JSON error body (proxy page, empty response).
  }
  const retryAfter = Number(response.headers.get("Retry-After"));
  return new ApiError(
    typeof body.detail === "string" ? body.detail : "",
    response.status,
    typeof body.code === "string" ? body.code : "http_error",
    typeof body.request_id === "string" ? body.request_id : undefined,
    retryAfter > 0 ? retryAfter : undefined,
  );
}

async function* parseSSE(body: ReadableStream<Uint8Array>): AsyncGenerator<StreamEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let data: string[] = [];

  function* consume(lines: string[]): Generator<StreamEvent> {
    for (const line of lines) {
      if (line.startsWith("data:")) {
        data.push(line.slice(5).replace(/^ /, ""));
      } else if (line === "" && data.length) {
        const payload = data.join("\n");
        data = [];
        try {
          yield JSON.parse(payload) as StreamEvent;
        } catch {
          // A malformed event is skipped; a lost final event surfaces as a truncated stream.
        }
      }
    }
  }

  try {
    for (;;) {
      const { done, value } = await reader.read();
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
      const lines = buffer.split(/\r?\n/);
      buffer = done ? "" : (lines.pop() ?? "");
      if (done) lines.push("");
      yield* consume(lines);
      if (done) return;
    }
  } finally {
    reader.cancel().catch(() => {});
  }
}

export function createApi(getToken: TokenGetter) {
  async function send(path: string, init: RequestInit = {}): Promise<Response> {
    const headers = new Headers(init.headers);
    let response: Response;
    try {
      const token = await getToken();
      if (token) headers.set("Authorization", `Bearer ${token}`);
      response = await fetch(`${API_BASE}${path}`, { ...init, headers });
    } catch (error) {
      if (init.signal?.aborted) throw error;
      throw new ApiError("", 0, "network");
    }
    if (!response.ok) throw await errorFrom(response);
    return response;
  }

  async function request<T>(path: string, init?: RequestInit): Promise<T> {
    const response = await send(path, init);
    const text = await response.text();
    if (!text) return undefined as T;
    try {
      return JSON.parse(text) as T;
    } catch {
      throw new ApiError("The server sent an unreadable response. Try again.", response.status, "bad_response");
    }
  }

  const json = (method: string, body: unknown): RequestInit => ({
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const id = (value: string | number) => encodeURIComponent(String(value));
  const tz = () => encodeURIComponent(Intl.DateTimeFormat().resolvedOptions().timeZone);

  return {
    models: () => request<{ models: ModelInfo[] }>("/models"),

    tasks: ({ limit = 50, offset = 0, status }: { limit?: number; offset?: number; status?: TaskStatus } = {}) =>
      request<{ items: Task[]; total: number }>(
        `/api/tasks?limit=${limit}&offset=${offset}${status ? `&status=${status}` : ""}`,
      ),
    createTask: (title: string) => request<Task>("/api/tasks", json("POST", { title })),
    updateTask: (taskId: Task["id"], patch: Partial<Pick<Task, "title" | "description" | "status" | "due_date">>) =>
      request<Task>(`/api/tasks/${id(taskId)}`, json("PUT", patch)),
    deleteTask: (taskId: Task["id"]) => request<{ ok: boolean }>(`/api/tasks/${id(taskId)}`, { method: "DELETE" }),

    routines: () => request<Routine[]>(`/api/routines?tz=${tz()}`),
    createRoutine: (routine: Pick<Routine, "title" | "frequency" | "time_of_day">) =>
      request<Routine>("/api/routines", json("POST", routine)),
    completeRoutine: (routineId: Routine["id"]) =>
      request<unknown>(`/api/routines/${id(routineId)}/log?tz=${tz()}`, { method: "POST" }),
    undoRoutine: (routineId: Routine["id"]) =>
      request<unknown>(`/api/routines/${id(routineId)}/log/today?tz=${tz()}`, { method: "DELETE" }),

    progress: () => request<Progress>(`/api/progress?tz=${tz()}`),

    actions: (status: "pending" | "all", limit = 20) =>
      request<{ items: AgentAction[] }>(`/api/actions?status=${status}&limit=${limit}`),
    decideAction: (actionId: AgentAction["id"], decision: "approve" | "reject") =>
      request<AgentAction>(`/api/actions/${id(actionId)}/${decision}`, { method: "POST" }),

    emails: () => request<{ emails: Email[]; fetched_at: string }>("/api/emails"),
    events: (days = 7) => request<{ events: CalendarEvent[]; fetched_at: string }>(`/calendar/events?days=${days}`),

    documents: () => request<{ documents: DocumentInfo[]; count: number }>("/documents/list"),
    uploadDocument: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return request<UploadResult>("/documents/upload", { method: "POST", body: form });
    },

    memories: () => request<{ results: Memory[]; count: number }>("/memory/recent"),
    storeMemory: (text: string) =>
      request<{ id: string; status: string }>("/memory/store", json("POST", { text, metadata: {} })),

    async *streamChat(options: {
      messages: OutgoingMessage[];
      model: string;
      useRag: boolean;
      agent: boolean;
      signal: AbortSignal;
    }): AsyncGenerator<StreamEvent> {
      const { messages, model, useRag, agent, signal } = options;
      const payload = {
        messages: [...messages],
        model,
        use_rag: useRag,
        ...(agent && { timezone: Intl.DateTimeFormat().resolvedOptions().timeZone }),
      };
      const encoder = new TextEncoder();
      while (payload.messages.length > 1 && encoder.encode(JSON.stringify(payload)).length > MAX_CHAT_BYTES) {
        payload.messages.shift();
      }
      const response = await send(agent ? "/agent/run" : "/chat", { ...json("POST", payload), signal });
      if (!response.body) throw new ApiError("", response.status, "stream_truncated");
      try {
        for await (const event of parseSSE(response.body)) {
          yield event;
          if (event.done) return;
        }
      } catch (error) {
        if (signal.aborted) throw error;
        throw new ApiError("", 0, "stream_truncated");
      }
      throw new ApiError("", 0, "stream_truncated");
    },
  };
}

export type Api = ReturnType<typeof createApi>;
