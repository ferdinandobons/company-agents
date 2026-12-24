"""Customer MCP tools use the same local permissions as the website."""

from __future__ import annotations

import asyncio
import sqlite3
from typing import Any

from mcp import stdio_server, types
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel import Server

from . import connectors, language
from .models import Connected, Json, Problem
from .runtime import tools
from .store import Store


def server(store: Store, *, with_model: bool = False) -> Server[Any]:
    async def list_tools(
        _context: ServerRequestContext[Any], _params: types.PaginatedRequestParams | None
    ) -> types.ListToolsResult:
        snapshot = await asyncio.to_thread(store.read)
        rows = tools(snapshot.config.capabilities)
        available = [
            types.Tool(
                name=item["name"],
                title=item["title"],
                description=item["description"],
                input_schema=item["inputSchema"],
                annotations=types.ToolAnnotations(
                    read_only_hint=item["readOnly"],
                    destructive_hint=False,
                    idempotent_hint=bool(item.get("idempotent", True)),
                    open_world_hint=bool(item.get("external") or item.get("connected")),
                ),
            )
            for item in rows
            if item.get("connected") != "action" and item.get("access", "guest") == "guest"
        ]
        if with_model and language.connected(store):
            available.append(
                types.Tool(
                    name=language.TOOL,
                    title=language.TITLE,
                    description=language.NOTICE,
                    input_schema=language.Question.model_json_schema(),
                    annotations=types.ToolAnnotations(
                        read_only_hint=True,
                        destructive_hint=False,
                        idempotent_hint=False,
                        open_world_hint=True,
                    ),
                )
            )
        return types.ListToolsResult(tools=available)

    async def call_tool(
        _context: ServerRequestContext[Any], params: types.CallToolRequestParams
    ) -> types.CallToolResult:
        try:
            if params.name == language.TOOL:
                if not with_model:
                    return failure("Use a direct tool. This client has no model access.")
                question = language.Question.model_validate(params.arguments or {})
                result: Json = await asyncio.to_thread(language.guest_preview, store, question)
            else:
                snapshot = await asyncio.to_thread(store.read)
                cap = next(
                    (c for c in snapshot.config.capabilities if c.id == params.name and c.enabled), None
                )
                if isinstance(cap, Connected):
                    if cap.access != "guest":
                        return failure("Use a customer conversation with business verification.")
                    if cap.mode != "read":
                        return failure(
                            "Use a customer conversation to review and confirm business actions."
                        )
                    result = await asyncio.to_thread(
                        connectors.preview, store, cap, params.arguments or {}
                    )
                    if (
                        await asyncio.to_thread(store.read)
                    ).service_revision != snapshot.service_revision:
                        return failure("Settings changed. Refresh the list of tools.")
                else:
                    result = await asyncio.to_thread(
                        store.invoke,
                        params.name,
                        params.arguments or {},
                        service_revision=snapshot.service_revision,
                    )
        except Problem as error:
            return failure(str(error))
        except (ValueError, sqlite3.Error, OSError, RecursionError):
            return failure(
                "The local operation could not be completed. Ask the operator to check the workspace."
            )
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=result["text"])],
            structured_content=result,
        )

    return Server(
        "company-agents",
        on_list_tools=list_tools,
        on_call_tool=call_tool,
        instructions="Use the enabled business tools. A request receipt is not a booking. Keep references private. Use ask_business only with consent. Get approval for paid sharing before DeepSeek calls. Never submit its preview without a separate confirmation.",
    )


def failure(message: str) -> types.CallToolResult:
    return types.CallToolResult(is_error=True, content=[types.TextContent(type="text", text=message)])


async def run(store: Store, *, with_model: bool = False) -> None:
    service = server(store, with_model=with_model)
    async with stdio_server() as (reader, writer):
        await service.run(reader, writer, service.create_initialization_options())
