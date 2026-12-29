"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { UserButton } from "@clerk/nextjs";
import { BarChart3, CalendarDays, CheckSquare, LayoutDashboard, LogOut, MessageSquare } from "lucide-react";
import { useAppAuth } from "@/lib/auth";
import ThemeToggle from "./ThemeToggle";

const NAV_ITEMS = [
  { name: "Chat", href: "/chat", icon: MessageSquare },
  { name: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
  { name: "Tasks", href: "/tasks", icon: CheckSquare },
  { name: "Routines", href: "/routines", icon: CalendarDays },
  { name: "Progress", href: "/progress", icon: BarChart3 },
];

interface SidebarProps {
  collapsed?: boolean;
  onNavigate?: () => void;
}

export default function Sidebar({ collapsed = false, onNavigate }: SidebarProps) {
  const pathname = usePathname();
  const { mode, signOut, openAccount } = useAppAuth();

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-2">
      <nav aria-label="Main">
        <ul className="flex flex-col gap-1">
          {NAV_ITEMS.map((item) => {
            const active = pathname === item.href;
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  title={collapsed ? item.name : undefined}
                  className={`flex min-h-11 items-center gap-3 rounded-md text-sm font-medium hover:bg-elevated ${
                    collapsed ? "justify-center" : "px-3"
                  } ${active ? "bg-elevated text-primary shadow-[inset_2px_0_0_var(--accent)]" : "text-secondary"}`}
                >
                  <item.icon aria-hidden className="size-4 shrink-0" />
                  <span className={collapsed ? "sr-only" : ""}>{item.name}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className={`mt-auto flex flex-col gap-2 ${collapsed ? "items-center" : ""}`}>
        <ThemeToggle compact={collapsed} />
        {mode === "clerk" ? (
          <div className={`flex items-center gap-2 ${collapsed ? "flex-col" : "px-3"}`}>
            {/* Clerk's popover would render beneath the modal drawer, so the drawer opens the profile instead. */}
            {onNavigate ? (
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => {
                  onNavigate();
                  openAccount?.();
                }}
              >
                Account
              </button>
            ) : (
              <UserButton
                appearance={{ elements: { userButtonTrigger: { minWidth: 44, minHeight: 44, justifyContent: "center" } } }}
              />
            )}
            <button
              type="button"
              className={`btn btn-ghost ${collapsed ? "btn-icon" : ""}`}
              onClick={() => signOut?.()}
              aria-label="Sign out"
            >
              <LogOut aria-hidden className="size-4" />
              {!collapsed && "Sign out"}
            </button>
          </div>
        ) : (
          <p className={collapsed ? "text-xs text-warning" : "px-3 text-xs text-muted"}>
            {collapsed ? (
              <span title="Local mode: sign-in is off">Local</span>
            ) : (
              <>
                <span className="chip text-warning">Local mode</span>
                <span className="mt-1 block">Sign-in is off. The server decides what to accept.</span>
              </>
            )}
          </p>
        )}
      </div>
    </div>
  );
}
