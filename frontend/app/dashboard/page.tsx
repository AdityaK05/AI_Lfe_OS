import type { Metadata } from "next";
import DashboardView from "./DashboardView";

export const metadata: Metadata = {
  title: "Dashboard",
  description: "Pending approvals, schedule, tasks and documents.",
};

export default function DashboardPage() {
  return <DashboardView />;
}
