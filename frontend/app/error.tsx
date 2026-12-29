"use client";

import { useEffect } from "react";

export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <div role="alert" className="mx-auto flex max-w-3xl flex-col items-start gap-3 p-4 md:p-8">
      <h1 className="text-xl">Something went wrong</h1>
      <p className="text-sm text-secondary">This page failed to display. Try again, or reload the app.</p>
      <button type="button" className="btn btn-primary" onClick={() => retry()}>
        Try again
      </button>
    </div>
  );
}
