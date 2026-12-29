"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import { Menu, PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import { useAppAuth } from "@/lib/auth";
import { useOnline } from "@/lib/hooks";
import Sidebar from "./Sidebar";

export default function LayoutWrapper({ children }: { children: ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const { mode } = useAppAuth();
  const online = useOnline();
  const pathname = usePathname();
  const drawerRef = useRef<HTMLDialogElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const closeDrawer = () => drawerRef.current?.close();

  useEffect(() => {
    drawerRef.current?.close();
  }, [pathname]);

  useEffect(() => {
    // A modal drawer hidden by the desktop layout would leave the page inert.
    const desktop = window.matchMedia("(min-width: 48rem)");
    const onChange = () => desktop.matches && drawerRef.current?.close();
    desktop.addEventListener("change", onChange);
    return () => desktop.removeEventListener("change", onChange);
  }, []);

  return (
    <div className="flex h-dvh flex-col overflow-hidden pr-[env(safe-area-inset-right)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)] md:flex-row">
      <header className="flex shrink-0 items-center gap-2 border-b border-subtle px-2 pt-[env(safe-area-inset-top)] md:hidden">
        <button
          ref={triggerRef}
          type="button"
          className="btn btn-ghost btn-icon my-1 min-h-11 min-w-11"
          onClick={() => drawerRef.current?.showModal()}
          aria-label="Open navigation"
          aria-haspopup="dialog"
        >
          <Menu aria-hidden className="size-5" />
        </button>
        <span className="font-semibold">Nova</span>
        {mode === "local" && <span className="chip ml-auto text-warning">Local mode</span>}
      </header>

      <aside
        aria-label="Sidebar"
        className={`hidden shrink-0 flex-col border-r border-subtle bg-surface pt-[env(safe-area-inset-top)] md:flex ${
          collapsed ? "w-16" : "w-60"
        }`}
      >
        <div className={`flex items-center gap-2 p-2 ${collapsed ? "justify-center" : "justify-between pl-5"}`}>
          {!collapsed && <span className="font-semibold">Nova</span>}
          <button
            type="button"
            className="btn btn-ghost btn-icon"
            onClick={() => setCollapsed(!collapsed)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
          >
            {collapsed ? <PanelLeftOpen aria-hidden className="size-4" /> : <PanelLeftClose aria-hidden className="size-4" />}
          </button>
        </div>
        <Sidebar collapsed={collapsed} />
      </aside>

      <dialog
        ref={drawerRef}
        aria-label="Navigation"
        onClose={() => triggerRef.current?.focus()}
        onClick={(event) => event.target === event.currentTarget && closeDrawer()}
        className="drawer m-0 h-dvh max-h-dvh w-72 max-w-[85vw] border-r border-subtle md:hidden"
      >
        <div className="flex h-full flex-col pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)]">
          <div className="flex items-center justify-between p-2 pl-5">
            <span className="font-semibold">Nova</span>
            <button type="button" className="btn btn-ghost btn-icon" onClick={closeDrawer} aria-label="Close navigation">
              <X aria-hidden className="size-5" />
            </button>
          </div>
          <Sidebar onNavigate={closeDrawer} />
        </div>
      </dialog>

      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        {!online && (
          <p role="status" className="border-b border-subtle bg-elevated px-4 py-2 text-sm text-warning">
            You are offline. Changes can&apos;t be saved until your connection returns.
          </p>
        )}
        <main id="main" tabIndex={-1} className="min-h-0 flex-1 overflow-y-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
