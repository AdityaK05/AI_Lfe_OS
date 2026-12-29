"use client";

import { createContext, useContext } from "react";

export interface AppAuth {
  mode: "clerk" | "local";
  isLoaded: boolean;
  isSignedIn: boolean;
  userId: string | null;
  getToken: () => Promise<string | null>;
  signOut: (() => void) | null;
  openAccount: (() => void) | null;
}

export const AppAuthContext = createContext<AppAuth | null>(null);

export function useAppAuth(): AppAuth {
  const auth = useContext(AppAuthContext);
  if (!auth) throw new Error("useAppAuth must be used inside AuthProvider");
  return auth;
}
