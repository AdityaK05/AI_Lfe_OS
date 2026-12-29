import type { Metadata } from "next";
import TasksView from "./TasksView";

export const metadata: Metadata = {
  title: "Tasks",
  description: "Add, complete and delete your tasks.",
};

export default function TasksPage() {
  return <TasksView />;
}
