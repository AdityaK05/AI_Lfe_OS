// Browser tests against a running frontend (:3000), backend (:8000, AUTH_DEV_MODE) and stub-ollama.
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { AxeBuilder } from "@axe-core/playwright";
import { chromium } from "playwright-core";

const UI = "http://localhost:3000";
const results = join(dirname(fileURLToPath(import.meta.url)), "results");
const shots = join(results, "shots");
mkdirSync(shots, { recursive: true });
const notes = join(results, "notes.txt");
writeFileSync(notes, "Project notes. The codeword for this document is ZEBRA-42.\n");

const browser = await chromium.launch({ channel: process.env.E2E_BROWSER_CHANNEL || "chrome" });
const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, timezoneId: "Asia/Kolkata" });
const page = await context.newPage();
page.setDefaultTimeout(15000);

// Integrations are deliberately unconfigured, and one route deliberately does not exist.
const expectedFailure = (status, url) =>
  (status === 503 && /\/(api\/emails|calendar\/events)/.test(url)) || (status === 404 && url.includes("/does-not-exist"));
const unexpected = new Set();
const watch = (target) => {
  target.on("pageerror", (error) => unexpected.add(`pageerror: ${error.message.slice(0, 240)}`));
  target.on("response", (response) => {
    if (response.status() >= 400 && !expectedFailure(response.status(), response.url()))
      unexpected.add(`${response.status()} ${response.request().method()} ${response.url()}`);
  });
  target.on("console", (message) => {
    if (message.type() === "error" && !message.text().startsWith("Failed to load resource"))
      unexpected.add(`console: ${message.text().slice(0, 240)}`);
  });
};
watch(page);

let failed = 0;
async function step(name, run) {
  try {
    await run();
    console.log("PASS", name);
  } catch (error) {
    failed++;
    console.log("FAIL", name, "::", error.message.split("\n").slice(0, 3).join(" | "));
    await page.screenshot({ path: join(shots, `fail-${failed}.png`) }).catch(() => {});
  }
}
const see = (text, timeout) => page.getByText(text).first().waitFor({ timeout });
const nav = (label) => page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: label }).click();
const say = async (text) => {
  await page.getByRole("textbox", { name: "Message", exact: true }).fill(text);
  await page.getByRole("button", { name: "Send message" }).click();
};
const lastEmailCard = () => page.getByRole("article").filter({ hasText: "gmail_send_email" }).last();

await step("tasks: add", async () => {
  await page.goto(`${UI}/tasks`);
  for (const title of ["Buy groceries", "Write report"]) {
    await page.getByLabel("New task").fill(title);
    await page.getByRole("button", { name: "Add task" }).click();
    await see(title);
  }
});
await step("tasks: complete", async () => {
  await page.getByRole("checkbox", { name: /Buy groceries/ }).click();
  await page.waitForFunction(() =>
    [...document.querySelectorAll("li")].some((li) => li.textContent.includes("Buy groceries") && li.querySelector("input").checked),
  );
});
await step("tasks: delete asks for confirmation", async () => {
  await page.getByRole("button", { name: "Delete task: Buy groceries" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await page.getByRole("checkbox", { name: /Buy groceries/ }).waitFor({ state: "detached" });
});
await step("tasks: empty title rejected", async () => {
  await page.getByLabel("New task").fill("   ");
  await page.getByRole("button", { name: "Add task" }).click();
  await see("Enter a title for the task.");
});
await step("routines: add, done, undo, done", async () => {
  await nav("Routines");
  await page.getByLabel("New routine").fill("Read 20 pages");
  await page.getByRole("button", { name: "Add routine" }).click();
  await page.getByRole("button", { name: "Mark done: Read 20 pages" }).click();
  await see("Done today");
  await page.getByRole("button", { name: "Undo: Read 20 pages" }).click();
  await page.getByRole("button", { name: "Mark done: Read 20 pages" }).click();
  await see("Done today");
});
await step("progress: real counts", async () => {
  await nav("Progress");
  await see("Routines done today");
  await page.waitForFunction(() => /Routines done today\s*1\s*\/\s*1/.test(document.querySelector("main").innerText));
});
await step("dashboard: upload document", async () => {
  await nav("Dashboard");
  await page.locator('input[type="file"]').setInputFiles(notes);
  await see("Added notes", 180000);
});
await step("dashboard: save and recall memory", async () => {
  await page.getByLabel("Save to memory").fill("My goal is to plan a launch in March.");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await see("Saved to memory", 60000);
  await page.locator("li", { hasText: "plan a launch" }).first().waitFor({ timeout: 30000 });
});
await step("dashboard: unconfigured integrations say so", async () => {
  await see("isn't configured on the server");
});
await step("chat: reply streams via fallback model", async () => {
  await nav("Chat");
  await say("hello there");
  await see('Stub reply to "hello there" (user turns: 1', 30000);
  await see("Answered by ollama/llama3");
});
await step("chat: history not duplicated", async () => {
  await say("second message");
  await see('"second message" (user turns: 2;', 30000);
});
await step("chat: clear really clears", async () => {
  await page.getByRole("button", { name: "Clear chat" }).click();
  await say("after clear");
  await see('"after clear" (user turns: 1;', 30000);
});
await step("chat: Context toggle retrieves the document", async () => {
  await page.getByRole("button", { name: "Context" }).click();
  await say("what is the codeword");
  await see('"what is the codeword" (user turns: 2; context has codeword: true)', 60000);
});
await step("agent: creates a task visible in Tasks", async () => {
  await page.getByRole("button", { name: "Clear chat" }).click();
  await page.getByRole("button", { name: "Agent" }).click();
  await say("please add a task");
  await see("Tool result:", 45000);
  await nav("Tasks");
  await see("Task created by agent");
  await nav("Chat");
});
await step("agent: searches the uploaded document", async () => {
  await say("search my document");
  await page.getByText(/Tool result:.*(ZEBRA|notes)/s).first().waitFor({ timeout: 45000 });
});
await step("agent: email waits for approval, approve reports failure", async () => {
  await say("send an email please");
  await lastEmailCard().getByText("e2e@example.com").first().waitFor({ timeout: 45000 });
  await lastEmailCard().getByRole("button", { name: "Approve" }).click();
  await lastEmailCard().getByText("Failed", { exact: true }).waitFor();
});
await step("agent: second email can be rejected", async () => {
  await say("send another email");
  await lastEmailCard().getByRole("button", { name: "Reject" }).click();
  await lastEmailCard().getByText("Rejected", { exact: true }).waitFor();
});
await context.close();

await step("mobile: drawer opens, navigates, Escape restores focus", async () => {
  const phone = await browser.newPage({ viewport: { width: 360, height: 780 }, hasTouch: true });
  watch(phone);
  await phone.goto(`${UI}/chat`);
  const open = phone.getByRole("button", { name: "Open navigation" });
  await open.click();
  await phone.getByRole("dialog").getByRole("link", { name: "Tasks" }).click();
  await phone.waitForURL("**/tasks");
  await phone.getByRole("dialog").waitFor({ state: "hidden" });
  await open.click();
  await phone.keyboard.press("Escape");
  await phone.getByRole("dialog").waitFor({ state: "hidden" });
  const focused = await phone.evaluate(() => document.activeElement?.getAttribute("aria-label"));
  if (focused !== "Open navigation") throw new Error("focus not restored");
  await phone.close();
});

// Layout and accessibility sweep over every route, using the data created above.
const problems = [];
let views = 0;
for (const scheme of ["light", "dark"]) {
  for (const width of [320, 360, 768, 1280, 1920]) {
    const sweep = await browser.newContext({
      viewport: { width, height: width < 768 ? 780 : 900 },
      colorScheme: scheme,
      hasTouch: width < 768,
    });
    const view = await sweep.newPage();
    watch(view);
    for (const route of ["chat", "dashboard", "tasks", "routines", "progress", "does-not-exist"]) {
      await view.goto(`${UI}/${route}`);
      await view.waitForTimeout(1300);
      await view.screenshot({ path: join(shots, `${route}-${width}-${scheme}.png`) });
      const facts = await view.evaluate(() => {
        const vw = document.documentElement.clientWidth;
        const controls = [...document.querySelectorAll("button,a,input:not([type=file]),textarea,select")].filter(
          (element) => element.getClientRects().length && !element.closest(".sr-only"),
        );
        const box = (element) =>
          (element.type === "checkbox" ? (element.closest("label") ?? element) : element).getBoundingClientRect();
        return {
          h1: document.querySelectorAll("h1").length,
          main: document.querySelectorAll("main").length,
          hScroll: document.documentElement.scrollWidth > vw + 1,
          clipped: controls.filter((e) => box(e).right > vw + 1 || box(e).left < -1).length,
          small: controls
            .filter((e) => box(e).height > 1 && (box(e).height < 44 || box(e).width < 44))
            .map((e) => (e.getAttribute("aria-label") || e.textContent || e.tagName).trim().slice(0, 30)),
        };
      });
      const axe =
        width === 360 || width === 1280
          ? (await new AxeBuilder({ page: view }).analyze()).violations.map((v) => `${v.id}x${v.nodes.length}`)
          : [];
      const small = width < 768 ? facts.small : [];
      views++;
      if (facts.h1 !== 1 || facts.main !== 1 || facts.hScroll || facts.clipped || small.length || axe.length)
        problems.push({ route, width, scheme, ...facts, small, axe });
    }
    await sweep.close();
  }
}
await browser.close();

console.log(`sweep: ${views} views, ${problems.length} with problems`);
for (const problem of problems) console.log(JSON.stringify(problem));
for (const line of unexpected) console.log("UNEXPECTED", line);
console.log(`flow failures: ${failed}, unexpected errors: ${unexpected.size}`);
process.exitCode = failed || problems.length || unexpected.size ? 1 : 0;
