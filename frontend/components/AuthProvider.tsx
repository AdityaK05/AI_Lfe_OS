import type { ReactNode } from "react";
import { ClerkProvider } from "@clerk/nextjs";
import { ClerkAuthBridge, LocalAuthBridge } from "./AuthBridges";

const appearance = {
  variables: {
    colorPrimary: "var(--accent)",
    colorPrimaryForeground: "var(--on-accent)",
    colorBackground: "var(--bg-elevated)",
    colorForeground: "var(--text-primary)",
    colorMutedForeground: "var(--text-muted)",
    colorInput: "var(--bg-surface)",
    colorInputForeground: "var(--text-primary)",
    colorNeutral: "var(--text-primary)",
    colorDanger: "var(--danger)",
    borderRadius: "8px",
    fontFamily: "var(--font-inter)",
  },
};

export default function AuthProvider({ children }: { children: ReactNode }) {
  if (!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) return <LocalAuthBridge>{children}</LocalAuthBridge>;
  return (
    <ClerkProvider appearance={appearance}>
      <ClerkAuthBridge>{children}</ClerkAuthBridge>
    </ClerkProvider>
  );
}
