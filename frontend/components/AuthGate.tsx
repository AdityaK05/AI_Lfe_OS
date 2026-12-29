"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { ClerkFailed, SignIn } from "@clerk/nextjs";
import { SWRConfig } from "swr";
import { useAppAuth } from "@/lib/auth";
import { useChatStore } from "@/store/chatStore";

export default function AuthGate({ children }: { children: ReactNode }) {
  const { isLoaded, isSignedIn, userId } = useAppAuth();
  const owner = isSignedIn ? userId : null;
  const previousOwner = useRef(owner);

  useEffect(() => {
    if (previousOwner.current === owner) return;
    if (previousOwner.current !== null) useChatStore.getState().reset();
    previousOwner.current = owner;
  }, [owner]);

  if (!isLoaded) {
    return (
      <main id="main" tabIndex={-1} className="mx-auto flex min-h-dvh w-full max-w-sm flex-col justify-center gap-3 p-4">
        <h1 className="sr-only">Loading Nova</h1>
        <div role="status" aria-label="Loading" className="skeleton h-96" />
        <ClerkFailed>
          <p role="alert" className="text-sm text-danger">
            Sign-in could not load. Check your connection, then reload the page.
          </p>
        </ClerkFailed>
      </main>
    );
  }

  if (!isSignedIn) {
    return (
      <main id="main" tabIndex={-1} className="flex min-h-dvh flex-col items-center justify-center gap-4 p-4">
        <p className="text-lg font-semibold">Nova</p>
        <SignIn routing="hash" />
      </main>
    );
  }

  // A new owner gets a new SWR cache.
  return (
    <SWRConfig key={owner ?? "local"} value={{ provider: () => new Map() }}>
      {children}
    </SWRConfig>
  );
}
