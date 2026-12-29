// Test double for the Ollama /api/chat API: deterministic replies, no real model.
import { createServer } from "node:http";

const PORT = 11500;

createServer((req, res) => {
  let body = "";
  req.on("data", (chunk) => (body += chunk));
  req.on("end", () => {
    if (req.url !== "/api/chat") {
      res.writeHead(404).end();
      return;
    }
    const { model, messages, tools = [] } = JSON.parse(body);
    const last = messages.at(-1);
    const system = messages.find((m) => m.role === "system")?.content ?? "";
    const users = messages.filter((m) => m.role === "user");
    const has = (name) => tools.some((tool) => tool.function.name === name);
    res.writeHead(200, { "Content-Type": "application/x-ndjson" });
    const send = (message, done = false) =>
      res.write(
        JSON.stringify({
          model,
          created_at: new Date().toISOString(),
          message: { role: "assistant", content: "", ...message },
          done,
          ...(done ? { done_reason: "stop" } : {}),
        }) + "\n",
      );

    let call;
    if (last.role === "user") {
      if (/email/i.test(last.content) && has("gmail_send_email"))
        call = ["gmail_send_email", { to: "e2e@example.com", subject: "E2E subject", body: "E2E body" }];
      else if (/add a task/i.test(last.content) && has("create_task"))
        call = ["create_task", { title: "Task created by agent" }];
      else if (/document/i.test(last.content) && has("search_knowledge_base"))
        call = ["search_knowledge_base", { query: "codeword" }];
    }
    if (call) {
      send({ tool_calls: [{ function: { name: call[0], arguments: call[1] } }] });
    } else {
      const text =
        last.role === "tool"
          ? `Tool result: ${String(last.content).slice(0, 300)}`
          : `Stub reply to "${last.content}" (user turns: ${users.length}; context has codeword: ${/ZEBRA-42/.test(system)})`;
      for (const piece of text.match(/.{1,12}/gs)) send({ content: piece });
    }
    send({}, true);
    res.end();
  });
}).listen(PORT, "127.0.0.1", () => console.log(`stub ollama on ${PORT}`));
