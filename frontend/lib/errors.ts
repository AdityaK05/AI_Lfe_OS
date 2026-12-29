import type { ApiError } from "./api";

export interface ErrorDescription {
  title: string;
  message: string;
  kind: "auth" | "forbidden" | "not_configured" | "error";
}

export function describeError(error: ApiError, mode: "clerk" | "local"): ErrorDescription {
  const failed = (message: string): ErrorDescription => ({ title: "Something went wrong", message, kind: "error" });

  switch (error.code) {
    case "network":
      return failed("Can't reach the server. Check your connection and that the backend is running, then retry.");
    case "auth_not_configured":
      return {
        title: "Sign-in not set up",
        message: "The server has no authentication configured. Ask the administrator to configure it, then retry.",
        kind: "not_configured",
      };
    case "rate_limited":
      return failed(
        `Too many requests. Wait ${error.retryAfter ? `${error.retryAfter} seconds` : "a moment"} and try again.`,
      );
    case "too_large":
      return failed("The server rejected this as too large. Use a smaller file or shorter message.");
    case "integration_forbidden":
      return {
        title: "No access",
        message: "Your account can't use this integration. Ask the owner for access.",
        kind: "forbidden",
      };
    case "integration_not_configured":
      return {
        title: "Not set up",
        message: "This integration isn't configured on the server. Ask the administrator to set it up.",
        kind: "not_configured",
      };
    case "integration_failed":
      return failed("The connected service didn't respond correctly. Try again shortly.");
    case "storage_unavailable":
      return failed(
        "Documents and Memory are unavailable: the server couldn't load its search model or storage. Check the server log, then retry.",
      );
    case "stream_truncated":
      return failed("The response was cut off before it finished. Retry to generate it again.");
    case "stream_error":
      return failed(`${error.message.replace(/\.?$/, ".")} Retry, or choose another model.`);
  }

  switch (error.status) {
    case 401:
      return {
        title: "Sign in again",
        message:
          mode === "clerk"
            ? "Your session has expired. Sign out, then sign in again."
            : "The server requires sign-in, but this app is in Local mode. Configure Clerk or enable local access on the server.",
        kind: "auth",
      };
    case 403:
      return { title: "No access", message: "You don't have permission to do this.", kind: "forbidden" };
    case 404:
      return failed("That item no longer exists. Refresh to see the current list.");
    case 409:
      return failed("This was already changed elsewhere. Refresh to see the latest state.");
  }

  if (error.status >= 500) return failed("The server had a problem. Try again shortly.");

  return failed(
    error.message
      ? `${error.message.replace(/\.?$/, ".")} Check the input and try again.`
      : `The request failed${error.status ? ` (HTTP ${error.status})` : ""}. Try again.`,
  );
}
