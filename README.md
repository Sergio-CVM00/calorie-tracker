# Calorie Tracker

A small personal calorie and nutrition tracker operated through ordinary
ChatGPT conversations, powered by MCP.

The project began as a proof of concept to answer one question:

> Can ChatGPT discover a private MCP tool, call it from natural language,
> persist the result in a Python process, and use that result in a later turn?

Yes. On 26 July 2026, the complete flow was verified with ChatGPT web:

```text
ChatGPT
  -> public HTTPS MCP endpoint
  -> Python FastMCP server
  -> in-memory calorie log
  -> structured result
  -> ChatGPT response
```

The verified conversation logged a 350 kcal sandwich, added a 105 kcal banana,
and correctly returned a total of 455 kcal.

## Current status

Phase 1 is complete:

- ChatGPT discovers the MCP server.
- ChatGPT selects tools from natural-language requests.
- Tools receive typed arguments and return structured results.
- Entries can be created, read, and cleared.
- Destructive and read-only actions advertise accurate MCP safety annotations.
- Unit tests and MCP Inspector validation pass.

The current data store is deliberately in memory. Restarting the server deletes
the log. The temporary tunnel has no authentication and is for fake test data
only.

## Product direction

The intended personal product should let a user:

1. Save a daily calorie and macro goal.
2. Ask ChatGPT what they can eat given the remaining daily budget.
3. Create, read, update, and delete food-log entries through ChatGPT.
4. Review the same log through a simple web page without asking ChatGPT.
5. Resolve nutritional values from attributable sources such as FatSecret or a
   real product label, including Mercadona labels.

These requirements are being refined through a design interview. Open decisions
are recorded in [the product brief](docs/PRODUCT.md).

## Keep the architecture small

The recommended MVP is one deployable Python application:

```text
ChatGPT MCP tools ─┐
                   ├─> application services -> SQLite
Simple web pages ──┘             |
                                 └-> nutrition-source adapters
```

The MCP interface and web interface share the same application services. They
do not implement calorie logic separately.

See:

- [Product brief](docs/PRODUCT.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md)
- [Development guide](docs/DEVELOPMENT.md)

## Run the proof of concept

Requirements:

- Python 3.11–3.14
- [`uv`](https://docs.astral.sh/uv/)

Install and test:

```bash
uv sync
uv run pytest
```

Run the local MCP server:

```bash
uv run python server.py
```

Its streamable HTTP endpoint is:

```text
http://localhost:8000/mcp
```

Validate it with MCP Inspector:

```bash
npx -y @modelcontextprotocol/inspector@latest
```

Choose `Streamable HTTP` and connect to `http://localhost:8000/mcp`.

For the complete temporary-tunnel and ChatGPT developer-mode procedure, see the
[development guide](docs/DEVELOPMENT.md).

## Safety

Do not use the current POC for real health information:

- It has no authentication.
- A temporary tunnel URL effectively acts as its credential.
- The in-memory store is not durable.
- It accepts calories supplied by the user; it does not yet validate nutrition.
- This project is a tracking tool, not medical or dietary advice.

## License

[MIT](LICENSE)
