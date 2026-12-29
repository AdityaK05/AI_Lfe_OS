"use client";

import React from "react";
import CalendarWidget from "./CalendarWidget";
import DocumentListWidget from "./DocumentListWidget";

export default function Dashboard() {
  return (
    <div className="panel flex w-full max-w-sm flex-col overflow-y-auto">
      <div className="p-6 pb-2">
        <h2 className="text-base">Integrations</h2>
      </div>

      <div className="flex flex-col gap-6 p-6 pt-4">
        {}
        <section>
          <CalendarWidget />
        </section>

        {}
        <section>
          <DocumentListWidget />
        </section>
      </div>
    </div>
  );
}
