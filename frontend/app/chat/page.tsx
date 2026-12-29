import type { Metadata } from "next";
import ChatView from "./ChatView";

export const metadata: Metadata = {
  title: "Chat",
  description: "Chat with Nova and approve the actions it proposes.",
};

export default function ChatPage() {
  return <ChatView />;
}
