"""
Loads LangChain tools from CampaignPilot stdio MCP servers with least-privilege filtering.

Role in the system : Bridges LangGraph agents to isolated FastMCP tool servers.
Read this after    : backend/app/mcp_servers/ads_data_server.py
Key functions      : build_server_connections, load_tools_for_agent
Design notes       : Uses langchain-mcp-adapters MultiServerMCPClient (instantiated directly,
                     without async-with) and restricts each agent role to its allowed server set.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Literal

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient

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


async def load_tools_for_agent(
    role: AgentRole,
    servers: tuple[str, ...] | None = None,
    env_overrides: dict[str, str] | None = None,
) -> list[BaseTool]:
    """Spawn allowed MCP servers over stdio and return LangChain BaseTool wrappers.

    Why: Enforces least-privilege tool access per agent role so, for example, Analyst
    never receives `propose_action` and no agent ever receives an apply tool.
    """
    allowed_servers = ROLE_SERVER_ALLOWLIST[role]
    selected = servers if servers is not None else allowed_servers
    for srv in selected:
        if srv not in allowed_servers:
            raise PermissionError(f"Role '{role}' is not allowed to access MCP server '{srv}'.")

    connections = build_server_connections(selected, env_overrides=env_overrides)
    client = MultiServerMCPClient(connections=connections, tool_name_prefix=False)
    tools: list[BaseTool] = await client.get_tools()
    return tools
