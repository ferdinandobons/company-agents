// Expose only published guest tools. Registration differs between Chrome and the WebMCP draft.
(() => {
  const base = document.currentScript?.dataset.agent;
  if (!base || !/^\/agent(?:\/[a-z][a-z0-9-]*)?$/.test(base)) return;
  const context = [window.toolManager, document.modelContext, navigator.modelContext].find(
    (candidate) => typeof candidate?.registerTool === "function",
  );
  if (!context) return;

  const previews = new Map();
  const outputSchema = {
    type: "object",
    properties: {
      content: { type: "array", items: { type: "object" } },
      structuredContent: { type: "object", properties: { confirmation: { type: "string" } } },
    },
    required: ["content", "structuredContent"],
  };

  async function send(part, signal, preview) {
    signal?.throwIfAborted();
    const message = {
      messageId: preview?.id ?? crypto.randomUUID(),
      role: "ROLE_USER",
      contextId: preview?.context,
      parts: [part],
    };
    const result = await fetch(base + "/message:send", {
      method: "POST",
      credentials: "omit",
      redirect: "error",
      signal,
      headers: { "Content-Type": "application/json", "A2A-Version": "1.0", "X-Company-WebMCP": "1" },
      body: JSON.stringify({ message }),
    });
    const data = await result.json();
    if (!result.ok) {
      if (preview && [400, 401, 403, 404, 409].includes(result.status)) previews.delete(preview.confirmation);
      throw new Error(data.error?.message ?? "Check the request and its fields.");
    }
    const { contextId, metadata, parts } = data.message;
    const text = parts[0].text;
    if (metadata.status === "awaiting_confirmation") {
      const { confirmation, customer_summary: summary, expires_in_seconds: seconds, expires_at: deadline } = metadata;
      if (
        !contextId ||
        !confirmation ||
        typeof text !== "string" ||
        !text.trim() ||
        (summary !== undefined &&
          (typeof summary !== "string" || !summary.trim() || !text.startsWith(summary + "\n\n"))) ||
        !Number.isSafeInteger(seconds) ||
        seconds <= 0 ||
        (deadline !== undefined && !Number.isSafeInteger(deadline))
      )
        throw new Error("The business did not return a complete preview.");
      // Replaying the same message returns the original offer and its original lifetime.
      const now = Date.now();
      const expires = Math.min(now + seconds * 1000, deadline === undefined ? Infinity : deadline * 1000);
      if (expires <= now) throw new Error("Ask the business for a new preview.");
      previews.set(confirmation, {
        confirmation,
        context: contextId,
        action: metadata.effect === "action",
        // Old previews only carry text. Never accept a summary from the calling agent.
        details: summary ?? text,
        id: crypto.randomUUID(),
        expires,
        timer: setTimeout(() => previews.delete(confirmation), expires - now),
      });
    }
    return { content: [{ type: "text", text }], structuredContent: metadata };
  }

  function confirmationTool(action) {
    return {
      name: action ? "confirm_operation" : "confirm_staff_request",
      description: action
        ? "With the customer's express approval, submit the exact offer. This can change business records."
        : "After customer approval, submit the exact staff request preview from this page. A receipt means pending review.",
      inputSchema: {
        type: "object",
        properties: { confirmation: { type: "string", pattern: "^OK-[A-F0-9]{16}$" } },
        required: ["confirmation"],
        additionalProperties: false,
      },
      annotations: { readOnlyHint: false, consequentialHint: true, untrustedContentHint: true },
      async execute({ confirmation }, client) {
        const preview = previews.get(confirmation);
        if (!preview || preview.action !== action || preview.busy)
          throw new Error("Review the current request on this page first.");
        const signal = client?.signal;
        const check = () => {
          signal?.throwIfAborted();
          if (!preview.submitted && Date.now() >= preview.expires)
            throw new Error("Ask the business for a new preview.");
        };
        let approved = false;
        const ask = () => {
          check();
          const question = action ? "Approve this action with the business?" : "Send this request to staff for review?";
          approved = window.confirm?.(preview.details + "\n\n" + question) === true;
          return approved;
        };
        preview.busy = true;
        try {
          check();
          const consent = client?.requestUserInteraction ? await client.requestUserInteraction(ask) : ask();
          if (!approved || consent !== true) throw new Error("The request was not sent.");
          check();
          // A lost response must be retried with the same id, even after the offer expires.
          clearTimeout(preview.timer);
          preview.submitted = true;
          const result = await send({ text: "Confirm " + confirmation }, signal, preview);
          previews.delete(confirmation);
          return result;
        } finally {
          preview.busy = false;
        }
      },
    };
  }

  async function registerTools() {
    const response = await fetch(base + "/tools", { credentials: "omit", redirect: "error" });
    if (!response.ok) return;
    const catalog = await response.json();
    const guest = catalog.tools.filter(
      (tool) => tool.access === "guest" || (!tool.connected && tool.access === undefined),
    );
    const actions = guest.some((tool) => tool.connected === "action");
    const tools = guest
      .filter((tool) => tool.name !== "operation_status" || actions)
      .map((tool) => ({
        name: tool.name,
        description: tool.description,
        inputSchema: tool.inputSchema,
        annotations: { readOnlyHint: tool.readOnly, untrustedContentHint: true },
        execute: (inputs, client) => send({ data: { tool: tool.name, inputs } }, client?.signal),
      }));
    if (guest.some((tool) => !tool.readOnly && !tool.connected)) tools.push(confirmationTool(false));
    if (actions) tools.push(confirmationTool(true));

    // A rejected or unsupported schema must not prevent registration of unrelated tools.
    await Promise.allSettled(
      tools.map(async ({ name, execute, ...properties }) => {
        const metadata = { ...properties, outputSchema };
        return context.registerTool(
          context === window.toolManager
            ? { name, execute, naturalLanguageProperties: metadata }
            : { name, execute, ...metadata },
        );
      }),
    );
  }

  // Announce the pending work synchronously, before even starting the catalog fetch.
  const { promise, resolve } = Promise.withResolvers();
  try {
    context.waitForToolsUntil?.(promise);
  } catch {
    // The browser denied access. Leave the guide available without fetching the catalog.
    resolve();
    return;
  }
  registerTools().then(resolve, resolve);
})();
