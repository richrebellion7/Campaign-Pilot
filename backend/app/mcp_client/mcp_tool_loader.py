"""
Loads LangChain tools from CampaignPilot stdio MCP servers with least-privilege filtering.

Role in the system : Bridges LangGraph agents to isolated FastMCP tool servers.
Read this after    : backend/app/mcp_servers/ads_data_server.py
Key functions      : build_server_connections, open_tools_for_agent, MCPServerPool
Design notes       : Reuses persistent stdio ClientSessions via MCPServerPool during FastAPI runtime
                     (or per-run AsyncExitStack sessions via open_tools_for_agent) to avoid cold
                     subprocess startups on every tool invocation, while preserving role allowlists.
"""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

AgentRole = Literal["analyst", "recommender", "reporter"]

SERVER_MODULES: dict[str, str] = {
    "ads_data": "app.mcp_servers.ads_data_server",
    "memory": "app.mcp_servers.memory_server",
    "actions": "app.mcp_servers.actions_server",
    "reporting": "app.mcp_servers.reporting_server",
}

ROLE_SERVER_ALLOWLIST: dict[AgentRole, tuple[str, ...]] = {
    "analyst": ("ads_data", "memory"),
    "recommender": ("ads_data", "memory", "actions"),
    "reporter": ("reporting", "ads_data", "memory"),
}


def _backend_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _validate_servers(role: AgentRole, servers: tuple[str, ...] | None) -> tuple[str, ...]:
    allowed_servers = ROLE_SERVER_ALLOWLIST[role]
    selected = servers if servers is not None else allowed_servers
    for srv in selected:
        if srv not in allowed_servers:
            raise PermissionError(f"Role '{role}' is not allowed to access MCP server '{srv}'.")
    return selected


def build_server_connections(
    servers: tuple[str, ...],
    env_overrides: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build stdio connection configs for the requested MCP servers."""
    base_env = dict(os.environ)
    if env_overrides:
        base_env.update(env_overrides)
    backend_dir = str(_backend_root())

    connections: dict[str, Any] = {}
    for name in servers:
        module_path = SERVER_MODULES.get(name)
        if module_path is None:
            raise ValueError(f"Unknown MCP server: {name}")
        connections[name] = {
            "command": sys.executable,
            "args": ["-m", module_path],
            "cwd": backend_dir,
            "env": base_env,
            "transport": "stdio",
        }
    return connections


class _ServerWorker:
    """Owns a single MCP stdio session inside one dedicated asyncio task."""

    def __init__(self, server_name: str) -> None:
        self.server_name = server_name
        self.tools: list[BaseTool] = []
        self._stop_event = asyncio.Event()
        self._ready: asyncio.Future[list[BaseTool]] = asyncio.get_running_loop().create_future()
        self._task = asyncio.create_task(self._run(), name=f"mcp-{server_name}")

    async def _run(self) -> None:
        connections = build_server_connections((self.server_name,))
        client = MultiServerMCPClient(connections=connections, tool_name_prefix=False)
        try:
            async with client.session(self.server_name) as session:
                tools = await load_mcp_tools(
                    session,
                    server_name=self.server_name,
                    tool_name_prefix=False,
                )
                self.tools = tools
                if not self._ready.done():
                    self._ready.set_result(tools)
                await self._stop_event.wait()
        except Exception as exc:
            if not self._ready.done():
                self._ready.set_exception(exc)

    async def get_tools(self) -> list[BaseTool]:
        """Wait until this server's session is initialized and return its tools."""
        return await self._ready

    def is_alive(self) -> bool:
        """Return True if the owning task has not exited or stopped."""
        return not self._task.done() and not self._stop_event.is_set()

    async def close(self) -> None:
        """Signal the owner task to exit cleanly inside its own context."""
        self._stop_event.set()
        if not self._ready.done():
            self._ready.cancel()
        await asyncio.gather(self._task, return_exceptions=True)


class MCPServerPool:
    """Maintains warm stdio MCP ClientSessions across requests to avoid per-call cold starts."""

    def __init__(self) -> None:
        self._enabled = False
        self._lock = asyncio.Lock()
        self._workers: dict[str, _ServerWorker] = {}

    @property
    def enabled(self) -> bool:
        """Whether the warm pool is active for request handling."""
        return self._enabled

    def enable(self) -> None:
        """Enable persistent session reuse."""
        self._enabled = True

    async def _get_or_spawn_worker(self, server_name: str) -> _ServerWorker:
        async with self._lock:
            worker = self._workers.get(server_name)
            if worker is None or not worker.is_alive():
                worker = _ServerWorker(server_name)
                self._workers[server_name] = worker
            return worker

    async def get_tools(self, servers: tuple[str, ...]) -> list[BaseTool]:
        """Return warm MCP tools for the requested servers, starting any missing ones."""
        workers = [await self._get_or_spawn_worker(srv) for srv in servers]
        tool_lists = await asyncio.gather(*(w.get_tools() for w in workers))
        collected: list[BaseTool] = []
        for tool_list in tool_lists:
            collected.extend(tool_list)
        return collected

    async def warm_up(self, servers: tuple[str, ...] | None = None) -> None:
        """Pre-start the specified MCP servers (defaults to all known servers)."""
        target = servers if servers is not None else tuple(SERVER_MODULES.keys())
        await self.get_tools(target)

    async def close_all(self) -> None:
        """Close all warm MCP stdio sessions and reset pool state."""
        async with self._lock:
            self._enabled = False
            workers = list(self._workers.values())
            self._workers.clear()
        await asyncio.gather(*(w.close() for w in workers), return_exceptions=True)


_SERVER_POOL = MCPServerPool()


def get_mcp_server_pool() -> MCPServerPool:
    """Return the process-wide warm MCP server pool."""
    return _SERVER_POOL


@asynccontextmanager
async def open_tools_for_agent(
    role: AgentRole,
    servers: tuple[str, ...] | None = None,
    env_overrides: dict[str, str] | None = None,
) -> AsyncIterator[list[BaseTool]]:
    """Provide LangChain tools backed by persistent stdio MCP ClientSessions.

    Why: Keeps stdio subprocesses alive for the duration of an agent run (or across FastAPI
    requests when the warm pool is enabled) while enforcing least-privilege server allowlists.
    """
    selected = _validate_servers(role, servers)

    if _SERVER_POOL.enabled and not env_overrides:
        yield await _SERVER_POOL.get_tools(selected)
        return

    connections = build_server_connections(selected, env_overrides=env_overrides)
    client = MultiServerMCPClient(connections=connections, tool_name_prefix=False)
    async with AsyncExitStack() as stack:
        collected: list[BaseTool] = []
        for srv in selected:
            session = await stack.enter_async_context(client.session(srv))
            collected.extend(await load_mcp_tools(session, server_name=srv, tool_name_prefix=False))
        yield collected


async def load_tools_for_agent(
    role: AgentRole,
    servers: tuple[str, ...] | None = None,
    env_overrides: dict[str, str] | None = None,
) -> list[BaseTool]:
    """Spawn allowed MCP servers over stdio and return LangChain BaseTool wrappers.

    Why: Preserved as a compatibility helper for standalone callers and tests.
    """
    selected = _validate_servers(role, servers)
    connections = build_server_connections(selected, env_overrides=env_overrides)
    client = MultiServerMCPClient(connections=connections, tool_name_prefix=False)
    tools: list[BaseTool] = await client.get_tools()
    return tools
