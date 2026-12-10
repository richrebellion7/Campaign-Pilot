# backend/app/mcp_client

Client wrapper using `langchain-mcp-adapters` to spawn MCP servers over stdio and expose their tools to agents.
Connects `agents/` to `mcp_servers/` with per-agent least-privilege tool filtering.
