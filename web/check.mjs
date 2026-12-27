// Real CLI, browser and loopback HTTP. Workspaces and generated passwords are disposable.
import assert from "node:assert/strict";
import { spawn, execFileSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { once } from "node:events";
import { mkdtempSync, realpathSync, readFileSync, writeFileSync, rmSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { createInterface } from "node:readline";
import { chromium } from "playwright-core";

const root = fileURLToPath(new URL("../", import.meta.url));
const dir = realpathSync(mkdtempSync(join(tmpdir(), "company-browser-")));
const env = { PATH: process.env.PATH, HOME: dir, TMPDIR: dir, COMPANY_AGENT_HOME: dir, LANG: "en_US.UTF-8" };
const cmd = join(root, "companyagents");
const run = (args, data) =>
  JSON.parse(
    execFileSync(cmd, args, {
      cwd: root,
      env,
      encoding: "utf8",
      input: data && JSON.stringify(data),
      timeout: 35000,
    }),
  );
const setupPrompt = execFileSync(cmd, ["prompt"], { env, cwd: root, encoding: "utf8" }).trim();
const apps = [];
const errors = [];
let browser;
let stage = "initialization";
const button = (p, name) => p.getByRole("button", { name, exact: true });
const heading = (p, name) => p.getByRole("heading", { name, exact: true });
const widths = [320, 360, 390, 430, 640, 768, 930, 1024, 1280, 1440];
const out = process.env.COMPANY_TEST_ARTIFACTS;
const axe = readFileSync(new URL("./node_modules/axe-core/axe.min.js", import.meta.url), "utf8");

async function listen(command, args, match) {
  const proc = spawn(command, args, { cwd: root, env, stdio: ["ignore", "pipe", "pipe"] });
  apps.push(proc);
  proc.stderr.resume();
  const lines = createInterface({ input: proc.stdout });
  const timer = setTimeout(() => proc.kill(), 20000);
  try {
    for await (const line of lines) if (match(line)) return line;
    throw new Error("Local server failed to start.");
  } finally {
    clearTimeout(timer);
  }
}
async function page() {
  const c = await browser.newContext({ viewport: { width: 390, height: 844 }, bypassCSP: false });
  await c.route("**/*", (route) => {
    const host = new URL(route.request().url()).hostname;
    if (host === "127.0.0.1" || host === "localhost") return route.continue();
    errors.push("external request");
    return route.abort();
  });
  const p = await c.newPage();
  p.setDefaultTimeout(5000);
  p.on("pageerror", () => errors.push("uncaught browser error"));
  return p;
}
async function check(p, name, { all = true, accessibility = true } = {}) {
  stage = name;
  for (const width of all ? widths : [390, 1280]) {
    await p.setViewportSize({ width, height: width < 440 ? 740 : 855 });
    await p.evaluate(() => window.scrollTo(0, 0));
    await p.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r()))));
    const overflow = await p.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
    assert(!overflow, name + " overflows at " + width);
    if (out && [390, 1280].includes(width))
      await p.screenshot({
        path: join(out, name + "-" + width + ".png"),
        animations: "disabled",
        fullPage: true,
      });
    if (accessibility && [390, 1280].includes(width)) {
      if (!(await p.evaluate(() => !!window.axe))) await p.evaluate(axe);
      const issues = await p.evaluate(async () =>
        (
          await window.axe.run(document, {
            runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
          })
        ).violations.map((v) => [v.id, v.nodes.slice(0, 3).map((n) => n.target)]),
      );
      if (issues.length) errors.push(name + " " + width + " " + JSON.stringify(issues));
    }
  }
  console.log("Checked " + name);
}

async function setup() {
  stage = "local operator";
  const url = await listen(
    cmd,
    ["serve", "--no-browser"],
    (s) => s.startsWith("http://127.0.0.1:") && s.includes("#session="),
  );
  const p = await page();
  await p.goto(url);
  const modal = p.getByRole("dialog");
  await heading(modal, "Getting started").waitFor();
  assert.equal(await p.locator("html").getAttribute("data-theme"), "dark");
  assert.equal(new URL(p.url()).hash, "");
  await check(p, "tutorial");
  const chapters = [
    "Overview",
    "Company agent setup",
    "Capabilities",
    "Inbox",
    "Connections",
    "History",
    "Settings",
    "Going live",
  ];
  const toc = modal.getByRole("navigation", { name: "Tutorial chapters" });
  assert.deepEqual(
    await toc.locator("button").allTextContents(),
    chapters.map((name, i) => i + 1 + name),
  );
  for (const [index, chapter] of chapters.entries()) {
    if (index) await button(modal, "Next").click();
    assert.equal(await modal.locator(".tour-select select").inputValue(), chapter);
    await modal.locator(".tutorial h3").filter({ hasText: chapter }).waitFor();
    assert((await modal.locator(".tour-steps li").count()) >= 3);
    await button(modal, "Try an example").click();
    assert(await modal.locator(".tour-example h4").evaluate((el) => el === document.activeElement));
    for (const choice of await modal.locator(".tour-options button").all()) {
      await choice.click();
      assert.equal(await choice.getAttribute("aria-pressed"), "true");
      assert((await modal.getByRole("status").innerText()).length > 40);
    }
    await modal.locator(".tour-more summary").click();
    await modal.locator(".tour-more p").waitFor();
    assert.equal(
      await modal.locator(".tour-more p").evaluate((el) => el.scrollWidth > el.clientWidth + 1),
      false,
    );
    if (chapter === "Capabilities") {
      await button(modal, "Run sample test").click();
      await modal.getByText(/One projector is available/).waitFor();
      await check(p, "tutorial-example");
    }
  }
  await button(modal, "Back").click();
  await button(toc, "Inbox").click();
  await p.setViewportSize({ width: 320, height: 568 });
  await modal.getByLabel("Choose a tutorial chapter").selectOption("Going live");
  await button(modal, "Try an example").click();
  await button(modal, "Staff receipt").click();
  await p.waitForFunction(() => {
    const el = document.querySelector('.tour-example [role="status"]');
    const body = el.closest(".tutorial").getBoundingClientRect();
    const reply = el.getBoundingClientRect();
    return reply.height > 0 && reply.top >= body.top - 1 && reply.bottom <= body.bottom + 1;
  });
  await p.setViewportSize({ width: 640, height: 360 });
  await modal.getByLabel("Choose a tutorial chapter").selectOption("Settings");
  await button(modal, "Next").click();
  await button(modal, "Finish").click();
  await check(p, "welcome");
  await p.getByText("Read instructions", { exact: true }).click();
  assert.equal((await p.locator("pre").innerText()).trim(), setupPrompt);
  await check(p, "instructions");
  await button(p, "Replay tutorial").click();
  await button(modal, "Skip").click();
  await button(p, "Set up here").click();
  await modal.getByLabel("Business domain", { exact: false }).fill("https://www.studio.example/contact");
  await modal.getByLabel("Business name").fill("Example Workshop");
  await modal.getByText("Advanced settings", { exact: true }).click();
  await modal.getByText("https://www.studio.example/agent", { exact: true }).waitFor();
  await modal.getByText("https://www.studio.example/.well-known/agent-card.json", { exact: true }).waitFor();
  assert.equal(await modal.getByText(/poppy\/conversations/).count(), 0);
  await modal.getByText("Set up with a coding agent", { exact: true }).click();
  await modal.getByLabel("Workspace ID").fill("workshop");
  for (const suffix of ["local", "localhost", "internal", "onion"]) {
    await modal.getByLabel("Business domain").fill("studio." + suffix);
    assert.equal(await modal.locator(".routes").count(), 0);
    assert.equal((await modal.locator(".snippet pre").innerText()).trim(), setupPrompt);
  }
  await modal.getByLabel("Business domain").fill("www.studio.example");
  for (const host of [
    "admin.www.studio.example",
    "https://user:example@agent.www.studio.example/",
    "sk-" + "x".repeat(16) + ".www.studio.example",
  ]) {
    await modal.getByLabel("Company agent host").fill(host);
    assert.equal(await modal.locator(".routes").count(), 0);
    assert.equal((await modal.locator(".snippet pre").innerText()).trim(), setupPrompt);
  }
  await modal.getByLabel("Company agent host").fill("agent.www.studio.example");
  const handoff = await modal.locator(".snippet pre").innerText();
  assert(handoff.startsWith(setupPrompt));
  for (const fact of ["workshop", "agent.www.studio.example", "Example Workshop"])
    assert(handoff.includes(fact));
  await check(p, "handoff");
  await button(modal, "Create workspace").click();
  await heading(p, "Company agent setup").waitFor();
  await p.reload();
  await heading(p, "Company agent setup").waitFor();
  assert.equal(await modal.count(), 0);
  await check(p, "new-request");
  await p.setViewportSize({ width: 390, height: 740 });
  await p.locator("#brief").fill("Let customers check stock and request a quote.");
  await p.locator(".suggestions").getByText("Check stock", { exact: true }).waitFor();
  await p.locator(".suggestions").getByText("Quotes", { exact: true }).waitFor();
  await p.waitForFunction(
    () => {
      const action = document.querySelector(".prompt-box .primary").getBoundingClientRect();
      return action.bottom <= document.querySelector(".quick-nav").getBoundingClientRect().top;
    },
    null,
    { timeout: 3000 },
  );
  await check(p, "setup");
  await p.locator("#brief").fill("What is your email address?");
  await p.locator(".suggestions").getByText("Contact details", { exact: true }).waitFor();
  await p.locator("#brief").fill("");
  await button(p, "Leave a message").click();
  assert.match(await p.locator("#brief").inputValue(), /message/i);
  await button(p, "Create request").click();
  await heading(modal, "Continue with your coding agent").waitFor();
  await check(p, "assistant-request");
  assert.equal(await modal.getByRole("button", { name: "Claude Code" }).count(), 0);
  await modal.getByText("Read instructions", { exact: true }).click();
  const instructions = await modal.locator(".handoff pre").innerText();
  const w = ["-w", "workshop"];
  const pending = run([...w, "briefs"]);
  assert.equal(pending.length, 1);
  assert(instructions.includes("./companyagents -w workshop brief " + pending[0].id));
  const context = run([...w, "brief", pending[0].id]);
  const proposal = run([...w, "setup", "-"], {
    domain: context.business.domain,
    revision: context.revision,
    request: context.request.id,
    request_version: context.request.version,
    tasks: [{ template: "leave_message" }],
  });
  assert.equal(proposal.request, pending[0].id);
  assert.equal(run([...w, "briefs"]).length, 1);
  assert.deepEqual(run([...w, "tools"]), []);
  await heading(modal, "Review proposal").waitFor({ timeout: 15000 });
  await check(p, "review");
  await button(modal, "Approve and enable").click();
  await button(modal, "Confirm and enable").click();
  await modal.waitFor({ state: "hidden" });
  await check(p, "capabilities");
  assert.deepEqual(run(["status"]).customer_tools, ["leave_message", "request_status"]);
  const plan = run([...w, "hosting", "--expose", "leave_message", "--accept-requests"]);
  await button(p.getByRole("navigation", { name: "Workspace" }), "Settings").click();
  await p.getByText(plan.addresses.guide, { exact: true }).waitFor();
  await p.getByText(plan.addresses.agent_card, { exact: true }).waitFor();
  assert.equal(await p.getByText(/poppy\/conversations/).count(), 0);
  await checkMaintenance(p, w);
  await button(p, "Review connections").click();
  await heading(p, "Connections").waitFor();
  const proposed = p.locator("section").filter({ has: heading(p, "Website access") });
  await proposed.getByText("For AI assistants", { exact: true }).waitFor();
  await button(proposed, "Copy request for coding agent").waitFor();
  await proposed.getByText("Read instructions", { exact: true }).click();
  const request = await proposed.locator("pre:visible").innerText();
  for (const part of [
    "./companyagents -w workshop hosting --reuse DIR",
    "--expose once per selected tool",
    "--agent-path",
    "--list-agent",
    "--allow-actions",
    "--accept-requests",
    "./companyagents -w workshop readiness --check-site",
    plan.addresses.agent_card,
    plan.website_link,
    "Wait for my approval",
  ])
    assert(request.includes(part));
  assert.doesNotMatch(request, /admin\.|poppy\/conversations|#session|#enroll/);
  await proposed.getByText("Read instructions", { exact: true }).click();
  await proposed.getByText("Website files and A2A", { exact: true }).click();
  for (const key of ["manifest", "ard", "ai_catalog", "customer_messages", "json_rpc"]) {
    await proposed.getByText(plan.addresses[key], { exact: true }).waitFor();
  }
  const links = await proposed.locator(".site-files pre").allTextContents();
  assert.deepEqual(links, [plan.discovery.html_head, plan.website_link]);
  await check(p, "website");
  await proposed.getByText("Website files and A2A", { exact: true }).click();
  await p.getByText("Approved and enabled locally", { exact: true }).waitFor({ state: "hidden" });
  await check(p, "connections");
  await p.reload();
  await heading(p, "Company agent setup").waitFor();
  await button(p, "Review connections").waitFor();
  await check(p, "overview");
  await button(p, "Switch to light mode").first().click();
  await check(p, "light", { all: false });
  stage = "historical proposal";
  await p.route(
    new URL("/api/workshop/briefs/" + pending[0].id, p.url()).href,
    async (route) => {
      // Older evidence has no access or memory policy. Never rewrite the stored proposal.
      const response = await route.fetch({ maxRedirects: 0 });
      const data = await response.json();
      const previous = data.proposal.plan.changes[0].capability;
      previous.kind = "connected";
      previous.mode = "read";
      delete previous.access;
      delete previous.memory;
      await route.fulfill({ response, json: data });
    },
    { times: 1 },
  );
  await p.getByText("Completed requests (1)", { exact: true }).click();
  await p.locator(".completed .brief-card").click();
  await modal.getByText(/older proposal does not show all access/).waitFor();
  assert.equal(await button(modal, "Approve and enable").count(), 0);
  await button(modal, "Done").click();
  await connectionLabels(p);
  await modelDialog(p);
  await p.context().close();
}

async function modelDialog(p) {
  stage = "guest model preview";
  // The fake provider is restricted to this browser test. No question leaves the browser.
  const url = (part) => new URL("/api/" + part, p.url()).href;
  const session = { active: true, model: "test-model", remote: true, limit: 3, remaining: 1, service: true };
  await p.route(url("workspaces"), async (route) => {
    const response = await route.fetch({ maxRedirects: 0 });
    await route.fulfill({ response, json: { ...(await response.json()), modelWorkspaces: ["workshop"] } });
  });
  await p.route(url("workshop/model"), (route) => route.fulfill({ json: session }));
  const calls = [];
  await p.route(url("workshop/query"), async (route) => {
    calls.push(route.request().postDataJSON());
    session.remaining = 0;
    await route.fulfill({
      json: {
        ...session,
        status: "preview",
        title: "Test preview",
        text: "No request submitted.",
        usage: { input: 7, output: 4 },
      },
    });
  });
  await p.reload();
  const nav = p.getByRole("navigation", { name: "Workspace" });
  const modal = p.getByRole("dialog");
  await button(nav, "Settings").click();
  await p.getByText(/1 of 3 calls left/).waitFor();
  await button(p, "Try a question").click();
  await modal.getByText(/including unpublished services/).waitFor();
  await modal.getByText("Guest services in this preview (1)", { exact: true }).click();
  await modal.getByText("leave_message", { exact: true }).waitFor();
  const question = "Can I leave a message?";
  await modal.getByLabel("Customer question").fill(question);
  assert.equal(calls.length, 0);
  await button(modal, "Ask DeepSeek").click();
  await modal.getByText("No request submitted.", { exact: true }).waitFor();
  await modal.getByText(/Model limit reached/).waitFor();
  assert.deepEqual(calls, [
    {
      question,
      revision: run(["-w", "workshop", "export"]).revision,
      confirm_paid: true,
      expected_provider: "deepseek",
      expected_model: session.model,
      expected_service: { model: session.model, limit: session.limit },
    },
  ]);
  await button(modal, "Done").click();
  await p.getByText(/0 of 3 calls left/).waitFor();
}

async function connectionLabels(p) {
  stage = "connection labels";
  // Overlay read-only fixtures for display tests. No adapter or second workspace is created.
  const display = (path, add) =>
    p.route(
      new URL("/api/" + path, p.url()).href,
      async (route) => {
        const response = await route.fetch({ maxRedirects: 0 });
        const data = await response.json();
        add(data);
        await route.fulfill({ response, json: data });
      },
      { times: 1 },
    );
  await display("workspaces", (data) => {
    data.workspaces.push({ ...data.workspaces[0], workspace: "other", name: "Other workshop" });
  });
  await display("workshop/details", (data) => {
    for (const access of ["guest", "verified_contact", "signed_in"]) {
      const readOnly = access !== "signed_in";
      data.tools.push({
        name: access,
        title: access,
        access,
        readOnly,
        connected: readOnly ? "read" : "action",
        inputSchema: {},
      });
    }
    data.config.capabilities.push({
      kind: "connected",
      id: "request_lookup",
      name: "Request lookup",
      description: "Check a private request.",
      mode: "read",
      access: "verified_contact",
      fields: [],
      outputs: ["status"],
      enabled: false,
      connector: "staff",
      memory: { carry_from: {}, preferences: [], request_hours: 0, request_fields: [] },
      build: "a".repeat(64),
    });
    data.tested.push("request_lookup");
  });
  await p.reload();
  await button(p.getByRole("navigation", { name: "Workspace" }), "Connections").click();
  for (const label of [
    "Read only · Guest",
    "Read only · Verified contact",
    "Action after confirmation · Signed-in customer",
    "Staff review",
  ])
    await p.getByText(label, { exact: true }).first().waitFor();
  await button(p.getByRole("navigation", { name: "Workspace" }), "Capabilities").click();
  await button(p, "Actions for Request lookup").click();
  await button(p, "Enable locally").click();
  const modal = p.getByRole("dialog");
  await modal.getByText(/verify the customer’s contact details through A2A/).waitFor();
  assert.equal(await modal.getByText(/Connected apps on this computer/).count(), 0);
  await button(modal, "Cancel").click();
  await p.getByRole("button", { name: /Switch workspace/ }).click();
  await button(p, "New workspace").click();
  await modal.getByLabel("Business domain").fill("www.studio.example");
  await modal.getByText("Set up with a coding agent", { exact: true }).click();
  await modal.getByText(/Several workspaces/).waitFor();
  assert.equal((await modal.locator(".snippet pre").innerText()).trim(), setupPrompt);
}

async function privateAdminSetup() {
  stage = "private account handoff";
  const key = ["-w", "second"];
  run([...key, "setup", "-"], { domain: "second.example" });
  const source =
    "import sys,webbrowser; from company_runtime.cli import main; webbrowser.open=lambda url: print(url,flush=True) or True; sys.exit(main())";
  const url = await listen(
    join(root, ".venv/bin/python"),
    ["-B", "-c", source, ...key, "admin", "setup"],
    (s) => s.startsWith("http://localhost:") && s.includes("#enroll="),
  );
  const proc = apps.at(-1);
  const exited = once(proc, "exit");
  const p = await page();
  await p.goto(url);
  await heading(p, "Create your admin account").waitFor();
  await p.getByText("second.example", { exact: true }).waitFor();
  await check(p, "private-admin");
  const password = randomBytes(28).toString("base64url");
  await p.locator('[name="email"]').fill("owner@second.example");
  await p.locator('[name="password"]').fill(password);
  await p.locator('[name="confirmation"]').fill(password);
  await button(p, "Create admin account").click();
  await heading(p, "Admin account ready").waitFor();
  assert.equal(await p.locator("input").count(), 0);
  assert.equal(await p.evaluate(() => sessionStorage.getItem("company-local-enrollment")), null);
  assert.equal((await p.context().cookies()).filter((c) => c.httpOnly).length, 0);
  const timer = setTimeout(() => proc.kill(), 10000);
  const [code] = await exited;
  clearTimeout(timer);
  assert.equal(code, 0);
  assert.equal(run([...key, "admin", "plan"]).local_url, null);
  assert.deepEqual(run([...key, "admin", "setup"]), {
    workspace: "second",
    owner_set: true,
    created: false,
    open: "./companyagents -w second admin open",
  });
  await check(p, "private-admin-done", { all: false });
  await p.context().close();
  console.log("Private admin enrollment returned to the coding agent and stopped its listener.");
}

async function admin() {
  stage = "local admin enrollment";
  // Route the browser launch to Playwright without exposing the one-time link in logs.
  const source =
    "import sys,webbrowser; from company_runtime.cli import main; webbrowser.open=lambda url: print(url,flush=True) or True; sys.exit(main())";
  const url = await listen(
    join(root, ".venv/bin/python"),
    ["-B", "-c", source, "admin", "open"],
    (s) => s.startsWith("http://localhost:") && s.includes("#enroll="),
  );
  const p = await page();
  const cdp = await p.context().newCDPSession(p);
  await cdp.send("WebAuthn.enable");
  await cdp.send("WebAuthn.addVirtualAuthenticator", {
    options: {
      protocol: "ctap2",
      transport: "internal",
      hasResidentKey: true,
      hasUserVerification: true,
      isUserVerified: true,
      automaticPresenceSimulation: true,
    },
  });
  await p.goto(url);
  const email = "owner@studio.example";
  const password = randomBytes(28).toString("base64url");
  await heading(p, "Create your admin account").waitFor();
  assert.equal(new URL(p.url()).hash, "");
  await p.reload();
  await heading(p, "Create your admin account").waitFor();
  await check(p, "admin");
  await p.locator('[name="email"]').fill(email);
  await p.locator('[name="password"]').fill(password);
  await p.locator('[name="confirmation"]').fill(password);
  await button(p, "Create account and sign in").click();
  await button(p, "Skip").click();
  assert.equal(await p.evaluate(() => sessionStorage.getItem("company-local-enrollment")), null);
  await heading(p, "Company agent setup").waitFor();
  const plan = run(["admin"]);
  assert(plan.owner_set && plan.local_url === new URL(url).origin + "/");
  assert(!JSON.stringify(plan).includes("enroll"));
  stage = "passkey registration";
  const modal = p.getByRole("dialog");
  await button(p, "Admin access").first().click();
  await button(modal, "Add passkey").click();
  await modal.locator('[name="label"]').fill("Test device");
  await modal.locator('[name="password"]').fill(password);
  await button(modal, "Create passkey").click();
  await modal.getByText("Test device", { exact: true }).waitFor();
  await button(modal, "Done").click();
  await button(p, "Sign out").first().click();
  await heading(p, "Sign in").waitFor();
  await check(p, "login", { all: false });
  stage = "passkey sign-in";
  await button(p, "Sign in with a passkey").click();
  await heading(p, "Company agent setup").waitFor();
  await button(p, "Sign out").first().click();
  await heading(p, "Sign in").waitFor();
  stage = "password sign-in";
  await p.locator('[name="email"]').fill(email);
  await p.locator('[name="password"]').fill(password);
  await button(p, "Sign in").click();
  await heading(p, "Company agent setup").waitFor();
  await ownerWorkflows(p);
  await p.context().close();
  console.log("Admin enrollment, password and virtual passkey passed.");
}

async function ownerWorkflows(p) {
  const nav = p.getByRole("navigation", { name: "Workspace" });
  const modal = p.getByRole("dialog");
  const w = ["-w", "workshop"];
  stage = "owner settings and local testing";
  await button(nav, "Settings").click();
  await heading(p, "AI model").waitFor();
  await button(p, "Open quick guide").click();
  await modal.getByText("Explain this page", { exact: true }).click();
  await modal.locator(".tutorial h3").filter({ hasText: "Settings" }).waitFor();
  await p.keyboard.press("Escape");
  await modal.waitFor({ state: "hidden" });
  await heading(p, "AI model").waitFor();
  assert(await p.getByLabel("Business domain").isDisabled());
  await p.getByText("Advanced settings", { exact: true }).click();
  assert(await p.getByLabel("Company agent host").isEnabled());
  await p.getByLabel("Business name").fill("Revised Workshop");
  await p
    .locator("form")
    .getByText(/Is this agent live/)
    .waitFor();
  await check(p, "owner-settings");
  await button(nav, "Connections").click();
  await heading(p, "Business systems").waitFor();
  assert.equal(await heading(p, "Local MCP client").count(), 0);
  await check(p, "owner-connections");
  await button(nav, "Capabilities").click();
  await button(p, "Run test").click();
  await button(p, "Send to inbox").click();
  await button(p, "Confirm").click();
  await button(p, "Open inbox").click();
  const paths = [];
  p.on("request", (r) => {
    if (r.method() !== "GET" && r.url().includes("/inbox/")) paths.push(new URL(r.url()).pathname);
  });
  await p.getByLabel("Reply", { exact: true }).fill("Thanks. We can help.");
  await button(p, "Save reply").click();
  await button(modal, "Save reply").click();
  await button(p, "Remove request").click();
  await modal.getByText(/linked conversation/).waitFor();
  await button(modal, "Remove request").click();
  await heading(p, "No requests yet").waitFor();
  assert.deepEqual(paths, ["/api/workshop/inbox/reply", "/api/workshop/inbox/remove"]);
  assert.equal(run([...w, "inbox"]).length, 0);

  stage = "paused staff requests";
  await button(nav, "Capabilities").click();
  for (const action of ["Pause", "Resume"]) {
    await button(p, "Actions for Leave a message").click();
    await button(p, action + " requests").click();
    await button(modal, action).click();
    await modal.waitFor({ state: "hidden" });
    if (action === "Pause") {
      assert.deepEqual(run([...w, "status"]).customer_tools, ["request_status"]);
      await button(p, "Review website").click();
      await p.getByText(/New requests are paused/).waitFor();
      await button(p, "Copy request for coding agent").waitFor();
      await button(nav, "Capabilities").click();
    }
  }
  assert.deepEqual(run([...w, "status"]).customer_tools, ["leave_message", "request_status"]);

  stage = "connected staff and customer policies";
  // Use the real configuration and field checks. No business adapter is contacted.
  const snapshot = run([...w, "export"]);
  const file = join(dir, "test-config.json");
  const fields = [
    {
      key: "branch",
      label: "Branch",
      example: "East",
      choices: ["East", "West"],
      aliases: { "East side": "East" },
    },
    { key: "quantity", label: "Quantity", format: "quantity", example: "2" },
    { key: "start", label: "Start date", format: "date", example: "2027-05-04" },
    { key: "pickup", label: "Pickup time", format: "time", example: "12:00" },
  ];
  const cap = {
    kind: "connected",
    name: "Reserve equipment",
    id: "reserve",
    description: "Reserve equipment for collection.",
    connector: "warehouse",
    build: "d".repeat(64),
    enabled: true,
    mode: "action",
    access: "signed_in",
    fields,
    outputs: ["amount", "pickup_time"],
    memory: { request_fields: ["quantity", "branch"], request_hours: 12, preferences: ["branch"] },
  };
  snapshot.config.capabilities.push(cap);
  writeFileSync(file, JSON.stringify(snapshot), { mode: 0o600 });
  assert(run([...w, "check", file]).tests.every((test) => test.passed));
  assert(run([...w, "apply", file, "--save"]).changed);
  const before = run([...w, "export"]);
  await p.reload();
  await heading(p, "Company agent setup").waitFor();
  await button(nav, "Connections").click();
  await p.getByText("warehouse", { exact: true }).click();
  await button(p, "Reserve equipment · Enabled").click();
  await heading(p, "Reserve equipment").waitFor();
  await p.getByText(/Signed-in customers/).waitFor();
  await p.getByText("Customer data and memory", { exact: true }).click();
  await p.getByText(/for up to 12 hours/).waitFor();
  await p.getByText(/90 days/).waitFor();
  await p.getByText("Customer data and memory", { exact: true }).click();
  await p.getByText("Connection details", { exact: true }).click();
  await p.getByText("East side → East", { exact: true }).waitFor();
  await p.getByText("Connection details", { exact: true }).click();
  await p.getByRole("combobox", { name: "Branch", exact: true }).selectOption("West");
  await p.getByLabel("Start date").fill("2027-05-09");
  await p.getByLabel("Pickup time").fill("11:30");
  await p.getByLabel("Quantity").fill("3");
  await button(p, "Check fields").click();
  await p.getByText("Fields checked", { exact: true }).waitFor();
  await p.locator(".reply p").filter({ hasText: "did not contact the business system" }).waitFor();
  assert.equal(run([...w, "inbox"]).length, 0);
  await check(p, "connected");
  const updated = run([...w, "export"]);
  assert.deepEqual(updated, before);
  assert.equal(updated.revision, snapshot.revision + 1);
  const preview = run([
    ...w,
    "restore",
    String(snapshot.revision),
    "--revision",
    String(updated.revision),
    "--preview",
  ]);
  assert.equal(preview.service_effect, "restart");
  assert.equal(preview.preview, true);
  await button(nav, "History").click();
  await button(
    p.locator(".version").filter({ hasText: "Version " + snapshot.revision + " ·" }),
    "Restore",
  ).click();
  await modal.getByText(/Plan a restart before approval/).waitFor();
  assert.equal(run([...w, "export"]).revision, updated.revision);
  await button(modal, "Restore settings").click();
  await button(p, "Review website").click();
  await heading(p, "Website access").waitFor();
  assert.deepEqual(run([...w, "status"]).customer_tools, ["leave_message", "request_status"]);
  console.log("Owner domain lock, inbox, field checks, retention, history and website handoff passed.");
}

async function checkMaintenance(p, w) {
  stage = "software and action status";
  const cached = run([...w, "updates"]);
  const panel = p.getByRole("region", { name: "Software updates" });
  await panel.getByText("Company Agents " + cached.installed, { exact: true }).waitFor();
  assert.equal(cached.enabled, false);
  const requests = [];
  let state = { ...cached };
  let pending = 0;
  const reports = "**/api/workshop/{details,status}";
  const updates = "**/api/workshop/updates";
  // Only the update notice is simulated. Never let the server make a release request from this test.
  await p.route(reports, async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    await route.fulfill({ response, json: { ...data, updates: state, unresolved_actions: pending } });
  });
  await p.route(updates, async (route) => {
    const { action } = route.request().postDataJSON();
    requests.push(action);
    state =
      action === "disable"
        ? cached
        : {
            ...cached,
            latest: "v9.0.0",
            checked_at: 1700000000,
            available: true,
            enabled: action === "enable",
            status: action === "enable" ? "unavailable" : "available",
            releases: "https://github.com/ferdinandobons/company-agents/releases/tag/v9.0.0",
          };
    await route.fulfill({ json: state });
  });
  try {
    const original = await panel.elementHandle();
    await button(panel, "Check now").click();
    await button(panel, "Copy update request").waitFor();
    assert(await original.evaluate((el) => el.isConnected));
    assert.equal(await panel.locator("a").getAttribute("href"), state.releases);
    await check(p, "software");
    await button(panel, "Enable daily checks").click();
    await panel.getByText(/Couldn’t check GitHub/).waitFor();
    await panel.getByText(/Last successful check/).waitFor();
    const nav = p.getByRole("navigation", { name: "Workspace" });
    await button(nav, "Company agent setup").click();
    await button(p, "Review update").click();
    await p.locator("#software-heading:focus").waitFor();
    pending = 2;
    await button(panel, "Turn off daily checks").click();
    await panel.getByText(/No saved release check/).waitFor();
    assert.deepEqual(requests, ["check", "enable", "disable"]);
    await p.evaluate(() => window.dispatchEvent(new Event("focus")));
    await button(p, "Review actions").click();
    await p.locator("#actions-heading:focus").waitFor();
    const outcomes = p.locator("section").filter({ hasText: "Actions awaiting a result" });
    assert.match(await outcomes.locator("pre").first().textContent(), /-w workshop operations/);
    await check(p, "unresolved", { all: false });
    await button(nav, "Settings").click();
  } finally {
    await p.unroute(updates);
    await p.unroute(reports);
  }
}

async function checkWorkspaceSwitch(save) {
  stage = save ? "late settings save" : "late release response";
  const url = await listen(
    cmd,
    ["-w", "workshop", "serve", "--no-browser"],
    (s) => s.startsWith("http://127.0.0.1:") && s.includes("#session="),
  );
  const p = await page();
  await p.setViewportSize({ width: 1280, height: 800 });
  await p.goto(url);
  await button(p.getByRole("dialog"), "Skip").click();
  await button(p.getByRole("navigation", { name: "Workspace" }), "Settings").click();
  const path = save ? "**/api/workshop/config" : "**/api/workshop/updates";
  let release;
  const pending = new Promise((resolve) => {
    release = resolve;
  });
  await p.route(path, async (route) => {
    await pending;
    await route.fulfill({
      json: save
        ? { service_effect: "restart" }
        : { ...run(["-w", "workshop", "updates"]), available: true, latest: "v9.0.0" },
    });
  });
  const request = p.waitForRequest(path);
  if (save) {
    await p.getByLabel("Business name", { exact: true }).fill("Workshop edit");
    await button(p, "Save settings").click();
  } else {
    await button(p, "Check now").click();
  }
  await request;
  await p.getByRole("button", { name: /Switch workspace/ }).click();
  await p.locator(".workspaces button").filter({ hasText: "second" }).click();
  await p.locator(".workspace-name").getByText("second.example", { exact: true }).waitFor();
  const draft = p.locator("#brief");
  await draft.fill("A private draft for the second business");
  const loads = [];
  p.on("request", (req) => {
    if (req.url().endsWith("/api/workspaces")) loads.push(req.url());
  });
  const response = p.waitForResponse(path);
  release();
  await (await response).finished();
  await p.evaluate(
    () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))),
  );
  assert.equal(loads.length, 0);
  assert.equal(await p.evaluate(() => sessionStorage.getItem("operator-workspace")), "second");
  assert.equal(await draft.inputValue(), "A private draft for the second business");
  assert.equal(await button(p, "Review update").count(), 0);
  await p.context().close();
  console.log("Kept the selected business and draft after a " + stage + ".");
}

async function nativeWebMCP(guide) {
  stage = "native WebMCP";
  const p = await page();
  const cdp = await p.context().newCDPSession(p);
  const tools = new Map();
  cdp.on("WebMCP.toolsAdded", (event) => event.tools.forEach((t) => tools.set(t.name, t)));
  const supported = await cdp.send("WebMCP.enable").then(
    () => true,
    () => false,
  );
  await p.goto(guide);
  const available = await p.evaluate(() =>
    [window.toolManager, document.modelContext, navigator.modelContext].some(
      (context) => typeof context?.registerTool === "function",
    ),
  );
  if (!supported || !available) {
    console.log("Native WebMCP unavailable", {
      browser: browser.version(),
      cdp: supported,
      registration: available,
    });
    assert(!process.env.REQUIRE_WEBMCP, "This browser needs native WebMCP.");
    await p.context().close();
    return;
  }
  await p.waitForLoadState("networkidle");
  assert.deepEqual([...tools.keys()].sort(), ["confirm_staff_request", "leave_message", "request_status"]);
  const invoke = async (name, input) => {
    const tool = tools.get(name);
    const pending = once(cdp, "WebMCP.toolResponded", { signal: AbortSignal.timeout(6000) });
    const identity = tool.toolId ? { toolId: tool.toolId } : { toolName: tool.name };
    const { invocationId } = await cdp.send("WebMCP.invokeTool", {
      frameId: tool.frameId,
      ...identity,
      input,
    });
    const [result] = await pending;
    assert.equal(result.invocationId, invocationId);
    assert.equal(result.status, "Completed", result.errorText);
    return JSON.stringify(result.output);
  };
  const preview = await invoke("leave_message", { message: "Can you help with training?" });
  const code = preview.match(/OK-[0-9A-F]{16}/)?.[0];
  assert(code, "The native tool must return an explicit preview code");
  const size = () => run(["-w", "workshop", "inbox"]).length;
  assert.equal(size(), 1);
  let prompt;
  p.once("dialog", (dialog) => {
    prompt = dialog.message();
    return dialog.accept();
  });
  const output = await invoke("confirm_staff_request", { confirmation: code });
  assert(prompt?.includes("Can you help with training?") && !prompt.includes(code));
  assert.match(prompt, /Send this request to staff for review\?/);
  assert(output.includes("pending"));
  assert.equal(size(), 2);
  const reference = output.match(/req_[a-f0-9]{40}/)?.[0];
  assert(reference, "The customer needs the private receipt.");
  assert((await invoke("request_status", { reference })).includes("pending"));
  const reply = "Our next training session starts at 9 am on Saturday.";
  run(["-w", "workshop", "reply"], { reference, outcome: "answered", reply });
  assert((await invoke("request_status", { reference })).includes(reply));
  assert.equal(size(), 2);
  await p.context().close();
  console.log("Native WebMCP passed on", browser.version(), [...tools.keys()]);
}

async function browserAdapter(p, api) {
  await p.addInitScript((api) => {
    window.registered = {};
    window.calls = [];
    const fetch = window.fetch.bind(window);
    window.fetch = (url, options) => {
      window.calls.push({ url, signal: options.signal === window.expectedSignal });
      return fetch(url, options);
    };
    const context = {
      waitForToolsUntil(promise) {
        window.announcedBeforeFetch = !window.calls.length;
        if (api === "blocked") throw new DOMException("Permission denied", "NotAllowedError");
        promise.then(() => (window.ready = Object.keys(window.registered).sort()));
      },
      registerTool(tool) {
        if (tool.name === "unsupported") throw new Error("Unsupported schema.");
        if (tool.name === "denied") return Promise.reject(new Error("Registration denied."));
        return new Promise((resolve) =>
          setTimeout(() => {
            window.registered[tool.name] = tool;
            resolve();
          }, 10),
        );
      },
    };
    const fallback = { registerTool: () => (window.wrongAPI = true) };
    Object.defineProperty(window, "toolManager", {
      value: ["manager", "blocked"].includes(api) ? context : {},
    });
    Object.defineProperty(document, "modelContext", {
      value: api === "document" ? context : api === "navigator" ? {} : fallback,
    });
    Object.defineProperty(navigator, "modelContext", { value: api === "navigator" ? context : fallback });
  }, api);
}

async function departmentTools() {
  stage = "department WebMCP";
  const { guide } = JSON.parse(
    await listen(
      cmd,
      ["-w", "workshop", "gateway", "--port", "0", "--accept-requests", "--agent-path", "sales"],
      (s) => s.startsWith("{"),
    ),
  );
  const base = "/agent/sales";
  const confirmation = "OK-1234567890ABCDEF";
  const details = "Two projectors, May 4. Total EUR 30, payable at pickup.";
  for (const api of ["blocked", "navigator", "manager"]) {
    const p = await page();
    await browserAdapter(p, api);
    if (api === "blocked") {
      await p.goto(guide);
      assert(await p.evaluate(() => window.announcedBeforeFetch && !window.calls.length && !window.wrongAPI));
      await p.context().close();
      continue;
    }
    // Keep the real department page and script. Only the test adapter has a fictional offer.
    const guest = api === "manager";
    if (guest) await p.clock.install();
    await p.route("**" + base + "/tools", (route) => {
      const tools = [
        { name: "unsupported" },
        { name: "denied" },
        { name: "signed_in_only", connected: "action", access: "signed_in", readOnly: false },
        { name: "contact_only", connected: "read", access: "verified_contact" },
        { name: "lookup" },
        { name: "operation_status" },
      ];
      if (guest) tools.push({ name: "rent", connected: "action", access: "guest", readOnly: false });
      return route.fulfill({
        json: {
          tools: tools.map((tool) => ({
            description: "Test " + tool.name,
            inputSchema: { type: "object" },
            readOnly: true,
            ...tool,
          })),
        },
      });
    });
    const messages = [];
    let response;
    await p.route("**" + base + "/message:send", (route) => {
      const req = route.request();
      const { message } = req.postDataJSON();
      messages.push({ headers: req.headers(), message });
      const preview = !!message.parts[0].data;
      if (!preview && response === "lost") return route.abort("failed");
      if (!preview && response === "expired")
        return route.fulfill({ status: 409, json: { error: { message: "Offer expired." } } });
      return route.fulfill({
        json: {
          message: {
            contextId: "sales-test",
            metadata: preview
              ? {
                  status: "awaiting_confirmation",
                  effect: "action",
                  customer_summary: response === "mismatch" ? "A different offer." : details,
                  confirmation,
                  expires_in_seconds: 60,
                  expires_at: response === "old-preview" ? 1 : undefined,
                }
              : { status: "confirmed" },
            parts: [{ text: preview ? details + "\n\nConfirm " + confirmation : "Confirmed." }],
          },
        },
      });
    });
    await p.goto(guide);
    await p.waitForFunction(() => window.ready);
    assert.deepEqual(
      await p.evaluate(() => window.ready),
      guest ? ["confirm_operation", "lookup", "operation_status", "rent"] : ["lookup"],
    );
    assert(await p.evaluate(() => window.announcedBeforeFetch && !window.wrongAPI));
    if (!guest) {
      assert(await p.evaluate(() => window.registered.lookup.annotations.readOnlyHint));
      await p.context().close();
      continue;
    }

    const properties = await p.evaluate(() => window.registered.confirm_operation.naturalLanguageProperties);
    assert.equal(properties.annotations.consequentialHint, true);
    assert.equal(properties.annotations.readOnlyHint, false);
    assert.deepEqual(properties.outputSchema.required, ["content", "structuredContent"]);
    assert.deepEqual(properties.inputSchema.required, ["confirmation"]);
    assert(properties.description.includes("approval"));
    const offer = () =>
      p.evaluate(() => {
        window.expectedSignal = new AbortController().signal;
        return window.registered.rent.execute({ quantity: 2 }, { signal: window.expectedSignal });
      });
    const confirm = (mode) =>
      p.evaluate(
        async ({ mode, confirmation }) => {
          const original = window.confirm;
          const controller = new AbortController();
          const client = { signal: controller.signal };
          window.expectedSignal = client.signal;
          if (mode === "no-dialog") window.confirm = undefined;
          if (mode === "no-callback") client.requestUserInteraction = () => true;
          if (mode === "abort") controller.abort();
          if (mode === "abort-after-dialog")
            client.requestUserInteraction = (ask) => {
              const answer = ask();
              controller.abort();
              return answer;
            };
          try {
            return await window.registered.confirm_operation.execute({ confirmation }, client);
          } finally {
            window.confirm = original;
          }
        },
        { mode, confirmation },
      );
    assert.equal((await offer()).structuredContent.confirmation, confirmation);
    await p.clock.fastForward(61000);
    await assert.rejects(confirm("expired"), /Review the current request/);
    assert.equal((await offer()).structuredContent.confirmation, confirmation);
    await assert.rejects(confirm("no-dialog"), /not sent/);
    await assert.rejects(confirm("no-callback"), /not sent/);
    await assert.rejects(confirm("abort"), /abort/i);
    p.once("dialog", (dialog) => dialog.accept());
    await assert.rejects(confirm("abort-after-dialog"), /abort/i);
    assert.equal(messages.length, 2);
    let prompt;
    p.once("dialog", (dialog) => {
      prompt = dialog.message();
      return dialog.accept();
    });
    response = "lost";
    await assert.rejects(confirm("lost-response"), /Failed to fetch/);
    assert.equal(prompt, details + "\n\nApprove this action with the business?");
    await p.clock.fastForward(61000);
    response = "confirmed";
    p.once("dialog", (dialog) => dialog.accept());
    assert.equal((await confirm("retry")).structuredContent.status, "confirmed");
    await assert.rejects(confirm("repeat"), /Review the current request/);
    assert.equal(messages.length, 4);
    assert.deepEqual(messages[0].message.parts, [{ data: { tool: "rent", inputs: { quantity: 2 } } }]);
    assert.deepEqual(messages[2].message.parts, [{ text: "Confirm " + confirmation }]);
    assert.equal(messages[2].message.contextId, "sales-test");
    assert.deepEqual(messages[3].message, messages[2].message);
    response = "expired";
    await offer();
    p.once("dialog", (dialog) => dialog.accept());
    await assert.rejects(confirm("server-expired"), /Offer expired/);
    await assert.rejects(confirm("repeat"), /Review the current request/);
    assert.equal(messages.length, 6);
    response = "old-preview";
    await assert.rejects(offer(), /new preview/);
    await assert.rejects(confirm("repeat"), /Review the current request/);
    response = "mismatch";
    await assert.rejects(offer(), /complete preview/);
    await assert.rejects(confirm("repeat"), /Review the current request/);
    assert.equal(messages.length, 8);
    for (const { headers } of messages) {
      assert.equal(headers["a2a-version"], "1.0");
      assert.equal(headers["x-company-webmcp"], "1");
    }
    const calls = await p.evaluate(() => window.calls);
    assert.equal(calls.length, 1 + messages.length);
    assert.equal(calls[0].url, base + "/tools");
    assert(calls.slice(1).every((entry) => entry.signal && entry.url === base + "/message:send"));
    await p.context().close();
  }
  console.log("WebMCP toolManager and navigator adapters, permissions, consent and cancellation passed.");
}

async function gateway() {
  stage = "customer web tools";
  const state = JSON.parse(
    await listen(cmd, ["-w", "workshop", "gateway", "--port", "0", "--accept-requests"], (s) =>
      s.startsWith("{"),
    ),
  );
  const p = await page();
  await browserAdapter(p, "document");
  await p.goto(state.guide);
  await p.waitForFunction(() => window.ready);
  assert.deepEqual(await p.evaluate(() => window.ready), [
    "confirm_staff_request",
    "leave_message",
    "request_status",
  ]);
  assert(
    await p.evaluate(
      () =>
        window.announcedBeforeFetch &&
        !window.wrongAPI &&
        window.registered.confirm_staff_request.annotations.consequentialHint,
    ),
  );
  assert.equal(await p.locator("form").count(), 0);
  await check(p, "customer");
  const preview = await p.evaluate(async () => {
    const r = await window.registered.leave_message.execute({ message: "What do you offer?" });
    return { code: r.structuredContent.confirmation, summary: r.structuredContent.customer_summary, text: r.content[0].text };
  });
  const { code } = preview;
  assert.match(code, /^OK-/);
  assert.equal(run(["-w", "workshop", "inbox"]).length, 0);
  let prompt;
  p.once("dialog", (dialog) => {
    prompt = dialog.message();
    return dialog.dismiss();
  });
  await assert.rejects(
    p.evaluate((confirmation) => window.registered.confirm_staff_request.execute({ confirmation }), code),
    /not sent/,
  );
  assert.equal(prompt, preview.summary + "\n\nSend this request to staff for review?");
  assert(preview.text.includes(code));
  assert(prompt.includes("What do you offer?") && !prompt.includes(code) && !prompt.includes("{"));
  assert.equal(run(["-w", "workshop", "inbox"]).length, 0);
  p.once("dialog", (dialog) => dialog.accept());
  const receipt = await p.evaluate(
    async (confirmation) =>
      (
        await window.registered.confirm_staff_request.execute(
          { confirmation },
          { requestUserInteraction: (ask) => ask() },
        )
      ).structuredContent,
    code,
  );
  assert.equal(receipt.status, "pending");
  assert.equal(run(["-w", "workshop", "inbox"])[0].channel, "WebMCP");
  const reply = "We offer training and equipment rentals.";
  run(["-w", "workshop", "reply"], { reference: receipt.reference, outcome: "answered", reply });
  const answer = await p.evaluate(
    async (reference) => (await window.registered.request_status.execute({ reference })).content[0].text,
    receipt.reference,
  );
  assert.equal(answer, reply);
  console.log("WebMCP registration and execution with a test browser adapter passed.");
  await p.context().close();
  await nativeWebMCP(state.guide);
  await departmentTools();
}

try {
  const local = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
  browser = await chromium.launch({
    executablePath: process.env.CHROME_PATH || (existsSync(local) ? local : undefined),
    args: process.env.REQUIRE_WEBMCP ? ["--enable-features=WebMCP", "--enable-blink-features=WebMCP"] : [],
    headless: true,
  });
  if (process.argv.includes("--tools-only")) {
    const prepared = run(["-w", "workshop", "setup", "-"], {
      domain: "studio.example",
      tasks: [{ template: "leave_message" }],
    });
    run(["-w", "workshop", "decide", prepared.request, "approve", "--version", String(prepared.version)]);
  } else {
    await setup();
    await admin();
  }
  await gateway();
  if (!process.argv.includes("--tools-only")) {
    await privateAdminSetup();
    await checkWorkspaceSwitch(false);
    await checkWorkspaceSwitch(true);
  }
  if (errors.length) throw new Error("Accessibility or runtime checks failed.");
  console.log("Passed " + widths.length + " viewport widths and browser checks.");
} catch (error) {
  console.error(
    stage,
    String(error)
      .replace(/#(session|enroll)=[^\s]+/g, "[private]")
      .slice(0, 600),
    errors.slice(0, 6),
  );
  process.exitCode = 1;
} finally {
  if (browser) await browser.close();
  for (const proc of apps)
    if (proc.exitCode === null && proc.signalCode === null) {
      const done = once(proc, "exit");
      proc.kill();
      await done;
    }
  rmSync(dir, { recursive: true, force: true });
}
