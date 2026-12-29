import type { Metadata } from "next";
import RoutinesView from "./RoutinesView";

export const metadata: Metadata = {
  title: "Routines",
  description: "Track daily and weekly routines.",
};

export default function RoutinesPage() {
  return <RoutinesView />;
}
