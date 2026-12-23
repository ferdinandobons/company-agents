// Expose the published tools only when this browser implements WebMCP.
(async () => {
  const context = document.modelContext ?? navigator.modelContext;
  if (!context?.registerTool) return;

  const response = await fetch("/agent/tools", { credentials: "omit", redirect: "error" });
  if (!response.ok) return;
  const { tools } = await response.json();
  const previews = new Map();

  async function send(part, contextId, messageId = crypto.randomUUID()) {
    const result = await fetch("/agent/message:send", {
      method: "POST",
      credentials: "omit",
      redirect: "error",
      headers: { "Content-Type": "application/json", "A2A-Version": "1.0", "X-Company-WebMCP": "1" },
      body: JSON.stringify({ message: { messageId, role: "ROLE_USER", contextId, parts: [part] } }),
    });
    const data = await result.json();
    if (!result.ok) throw new Error(data.message ?? "Check the request and its fields.");
    const { message } = data;
    const metadata = message.metadata;
    if (metadata.status === "awaiting_confirmation") {
      previews.set(metadata.confirmation, {
        context: message.contextId,
        action: metadata.effect === "action",
        details: message.parts[0].text,
        id: crypto.randomUUID(),
      });
    }
    return { content: [{ type: "text", text: message.parts[0].text }], structuredContent: metadata };
  }

  for (const tool of tools) {
    await context.registerTool({
      name: tool.name,
      description: tool.description,
      inputSchema: tool.inputSchema,
      annotations: { readOnlyHint: tool.readOnly },
      execute: (inputs) => send({ data: { tool: tool.name, inputs } }),
    });
  }

  for (const action of [false, true]) {
    if (!tools.some((tool) => !tool.readOnly && (tool.connected === "action") === action)) continue;
    await context.registerTool({
      name: action ? "confirm_operation" : "confirm_staff_request",
      description: action ? "With the customer's express approval, submit the exact offer. This can change business records." :
        "After customer approval, submit the exact staff request preview from this page. A receipt means pending review.",
      inputSchema: {
        type: "object",
        properties: { confirmation: { type: "string", pattern: "^OK-[A-F0-9]{16}$" } },
        required: ["confirmation"],
        additionalProperties: false,
      },
      annotations: { readOnlyHint: false },
      async execute({ confirmation }, client) {
        const preview = previews.get(confirmation);
        if (!preview || preview.action !== action) throw new Error("Review the current request on this page first.");
        if (action && !client?.requestUserInteraction) throw new Error("This action requires an interactive customer confirmation.");
        if (client?.requestUserInteraction) {
          const approved = await client.requestUserInteraction(() =>
            window.confirm(preview.details + (action ? "\n\nApprove this action with the business?" : "\n\nSend this request to staff?")),
          );
          if (!approved) throw new Error("The request was not sent.");
        }
        const result = await send({ text: "Confirm " + confirmation }, preview.context, preview.id);
        previews.delete(confirmation);
        return result;
      },
    });
  }
})().catch(() => {
  // The page and the direct protocol remain usable when the browser denies registration.
});
