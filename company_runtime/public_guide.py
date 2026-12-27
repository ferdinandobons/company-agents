"""A server-rendered contact page. Everything here must also be public in discovery."""

from __future__ import annotations

import json
from html import escape

from .discovery import Routes
from .models import Json
from .protocols import MANIFEST

ACCESS = {"guest": "No sign-in", "verified_contact": "Verified contact", "signed_in": "Sign-in required"}


def _departments(origin: str, routes: Routes) -> str:
    if routes.agent_path:
        return '<a href="/agent">All customer services</a>'
    if not routes.listed:
        return ""
    rows = "".join(
        f'<li><a href="{escape(link["guide"])}">{escape(link["name"])}</a>'
        f' · <a type="application/json" href="{escape(link["agent_card"])}">{escape(link["name"])} Agent Card</a></li>'
        for link in routes.links(origin)
    )
    return f"""<section><h2>Other agents at this business</h2>
<p>Choose the agent that handles the request. Start a new conversation there.
Keep credentials, private references and conversation IDs with the original agent.</p>
<ul>{rows}</ul></section>"""


def _service(tool: Json) -> str:
    fields = ", ".join(tool["inputSchema"]["properties"])
    access = ACCESS[tool.get("access", "guest")]
    if tool["name"] == "operation_status":
        access = "Same access as the original action"
    note = f"Fields include {escape(fields)}." if fields else "No fields needed."
    if policy := tool.get("requestMemory"):
        note += f" With permission, save {escape(', '.join(policy['fields']))} for up to {policy['hours']} hours."
    if choices := tool.get("customerPreferences"):
        note += f" Optional preferences for {escape(', '.join(choices))}."
    return f"""<li><strong>{escape(tool["title"])}</strong> · {access}
<br>{escape(tool["description"])}<br><small><code>{escape(tool["name"])}</code> {note}</small></li>"""


def _example(tools: list[Json]) -> str:
    # Prefer a public read that a client can try without credentials or any customer details.
    first = min(
        tools,
        key=lambda t: (
            t["name"] in ("request_status", "operation_status"),
            t.get("access", "guest") != "guest",
            not t["readOnly"],
            len(t["inputSchema"]["required"]),
        ),
    )
    inputs = dict.fromkeys(first["inputSchema"]["required"], "<value>")
    part = {"data": {"tool": first["name"], "inputs": inputs}}
    body = {"message": {"messageId": "<fresh UUID>", "role": "ROLE_USER", "parts": [part]}}
    return escape(json.dumps(body, indent=2))


def _instructions(tools: list[Json]) -> str:
    names = {t["name"] for t in tools}
    sections = []
    if any(t.get("access", "guest") != "guest" for t in tools):
        sections.append("""<p>For protected services, use the business’s verification or sign-in process.
Send the business-issued bearer credential in <code>Authorization</code> and the protected tool name in
<code>X-Company-Tool</code> on each A2A message over HTTPS. Keep credentials out of message text and data.</p>""")
    if any(not t["readOnly"] for t in tools):
        sections.append("""<h3>Before you confirm</h3><p>Show the customer all details and terms in
<code>message.metadata.customer_summary</code>. Keep the confirmation code with the assistant.
Only after approval, send <code>Confirm OK-…</code> as the next text part with the exact code,
the same <code>contextId</code> and a new <code>messageId</code>. If anything changes, ask for a new preview.</p>""")
    if "request_status" in names:
        sections.append(
            """<p>Staff requests are pending review. Use <code>request_status</code> with the private reference to read the reply.</p>"""
        )
    if "operation_status" in names:
        sections.append("""<p>A connected action can change business records. Only <code>confirmed</code> means success.
For <code>verifying</code>, check <code>operation_status</code> with the private reference.
For protected actions, keep the original action name in <code>X-Company-Tool</code>. Do not start a second order.</p>""")
    if any(t.get("requestMemory") for t in tools):
        sections.append("""<p>With permission, send <code>{"memory":"save_request"}</code> as a data part in the current conversation.
Keep the private reference. Use <code>{"memory":"resume_request","reference":"..."}</code> once in a new conversation
or use <code>forget_request</code> with the reference to discard it. Review current terms again.</p>""")
    if any(t.get("customerPreferences") for t in tools):
        sections.append("""<p>For signed-in customers, start a new conversation without a <code>contextId</code> for each preference command.
In a data part, include <code>tool</code> and set <code>memory</code> to <code>show_preferences</code>,
<code>forget_preferences</code> or, with permission, <code>set_preferences</code>. Include only approved <code>inputs</code> when saving.</p>""")
    return "".join(sections)


def render(
    name: str, origin: str, routes: Routes, tools: list[Json], notice: str, signed: bool, publisher: str
) -> str:
    base = routes.guide
    name = escape(name)
    signed_link = f' · <a href="{MANIFEST}">Poppy sessions</a>' if signed else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{name} · For AI assistants</title>
{routes.head(publisher, origin + routes.card)}
<link rel="stylesheet" href="{base}/guide.css">
<script defer data-agent="{base}" src="{base}/webmcp.js"></script></head>
<body><main>
<header><p>For AI assistants</p><h1>{name}</h1>
<p>Contact this business directly over A2A 1.0.
Use the <a type="application/json" href="{routes.card}">Agent Card</a> and
<a type="application/json" href="{base}/tools">tool definitions</a>{signed_link}.</p></header>
{_departments(origin, routes)}
<section><h2>What this agent can do</h2><ul>{"".join(_service(t) for t in tools)}</ul></section>
<section><h2>Send a request</h2>
<p>POST to <code>{escape(origin)}{routes.send}</code> with <code>A2A-Version: 1.0</code> and
<code>Content-Type: application/json</code>. Send one text or data part.
Use a fresh UUID for each message. Repeat it only for identical retries.</p>
<p>{escape(notice)} Keep personal details and credentials out of requests.</p>
<p>Replace the placeholders in this example. For a follow-up, include the returned
<code>contextId</code> inside <code>message</code>.</p>
<pre>{_example(tools)}</pre>
<p>Read <code>message.metadata.status</code> before reporting a result. For JSON-RPC 2.0,
POST to <code>{escape(origin)}{routes.rpc}</code> with the same headers, an ID, method
<code>SendMessage</code> and the example above as <code>params</code>. Read <code>result.message</code>.</p>
{_instructions(tools)}
<p>Browsers with WebMCP support can use the listed guest services.</p></section>
</main></body></html>"""
