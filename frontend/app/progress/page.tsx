import type { Metadata } from "next";
import ProgressView from "./ProgressView";

export const metadata: Metadata = {
  title: "Progress",
  description: "Completed tasks and routines, today and over the last week.",
};

export default function ProgressPage() {
  return <ProgressView />;
}
