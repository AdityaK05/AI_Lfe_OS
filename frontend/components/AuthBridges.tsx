"use client";

import { useCallback, useMemo, type ReactNode } from "react";
import { useAuth, useClerk } from "@clerk/nextjs";
import { AppAuthContext, type AppAuth } from "@/lib/auth";

const localAuth: AppAuth = {
  mode: "local",
  isLoaded: true,
  isSignedIn: true,
  userId: null,
  getToken: async () => null,
  signOut: null,
  openAccount: null,
};

export function LocalAuthBridge({ children }: { children: ReactNode }) {
  return <AppAuthContext.Provider value={localAuth}>{children}</AppAuthContext.Provider>;
}

export function ClerkAuthBridge({ children }: { children: ReactNode }) {
  const { isLoaded, isSignedIn, userId, getToken } = useAuth();
  const clerk = useClerk();
  const token = useCallback(() => getToken(), [getToken]);
  const signOut = useCallback(() => void clerk.signOut({ redirectUrl: "/" }), [clerk]);
  const openAccount = useCallback(() => clerk.openUserProfile(), [clerk]);

  const value = useMemo<AppAuth>(
    () => ({
      mode: "clerk",
      isLoaded,
      isSignedIn: Boolean(isSignedIn),
      userId: userId ?? null,
      getToken: token,
      signOut,
      openAccount,
    }),
    [isLoaded, isSignedIn, userId, token, signOut, openAccount],
  );

  return <AppAuthContext.Provider value={value}>{children}</AppAuthContext.Provider>;
}
