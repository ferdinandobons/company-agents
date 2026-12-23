// Real CLI, browser and loopback HTTP. Workspaces and generated passwords are disposable.
import assert from "node:assert/strict";
import { spawn, execFileSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { once } from "node:events";
import { mkdtempSync, realpathSync, readFileSync, rmSync, existsSync } from "node:fs";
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
  await button(modal, "Next").click();
  await button(modal, "Next").click();
  await button(modal, "Run sample test").click();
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
  await modal.getByLabel("Company agent host").fill("agent.www.studio.example");
  await modal.getByLabel("Workspace ID").fill("workshop");
  await modal.getByText("Set up with a coding agent", { exact: true }).click();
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
  await p.reload();
  await heading(p, "Company agent setup").waitFor();
  await button(p, "Switch to light mode").first().click();
  await check(p, "light", { all: false });
  await p.context().close();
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
  await p.context().close();
  console.log("Admin enrollment, password and virtual passkey passed.");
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
  const available = await p.evaluate(() => !!(document.modelContext ?? navigator.modelContext)?.registerTool);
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
  p.on("dialog", (dialog) => dialog.accept());
  const output = await invoke("confirm_staff_request", { confirmation: code });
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

async function gateway() {
  stage = "customer web tools";
  const state = JSON.parse(
    await listen(cmd, ["-w", "workshop", "gateway", "--port", "0", "--accept-requests"], (s) =>
      s.startsWith("{"),
    ),
  );
  const p = await page();
  await p.addInitScript(() => {
    window.registered = {};
    const context = {
      registerTool: (tool) => {
        window.registered[tool.name] = tool;
      },
    };
    Object.defineProperty(document, "modelContext", { value: context });
  });
  await p.goto(state.guide);
  await p.waitForFunction(() => window.registered.confirm_staff_request);
  assert.equal(await p.locator("form").count(), 0);
  await check(p, "customer");
  const code = await p.evaluate(async () => {
    const r = await window.registered.leave_message.execute({ message: "What do you offer?" });
    return r.structuredContent.confirmation;
  });
  assert.match(code, /^OK-/);
  assert.equal(run(["-w", "workshop", "inbox"]).length, 0);
  const receipt = await p.evaluate(
    async (confirmation) =>
      (await window.registered.confirm_staff_request.execute({ confirmation })).structuredContent,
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
  if (!process.argv.includes("--tools-only")) await privateAdminSetup();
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
