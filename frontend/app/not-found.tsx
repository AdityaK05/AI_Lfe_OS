import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Page not found",
  description: "This page does not exist.",
};

export default function NotFound() {
  return (
    <div className="mx-auto flex max-w-3xl flex-col items-start gap-3 p-4 md:p-8">
      <h1 className="text-xl">Page not found</h1>
      <p className="text-sm text-secondary">The address may be wrong, or the page has moved.</p>
      <Link href="/chat" className="btn btn-primary">
        Go to Chat
      </Link>
    </div>
  );
}
