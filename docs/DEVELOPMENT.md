# Development guide

## Install

```bash
uv sync
```

## Test

```bash
uv run pytest
```

When `uv.lock` changes, regenerate the production container requirements:

```bash
uv export --locked --no-dev --no-emit-project \
  --format requirements-txt --output-file requirements.lock
```

## Run locally

```bash
uv run python server.py
```

The MCP endpoint is `http://localhost:8000/mcp`.

## Validate with MCP Inspector

```bash
npx -y @modelcontextprotocol/inspector@latest
```

Choose `Streamable HTTP`, enter `http://localhost:8000/mcp`, list the tools,
and call each tool with representative and invalid inputs.

## Temporary ChatGPT test

Install Cloudflare Tunnel:

```bash
brew install cloudflared
```

Start a disposable tunnel:

```bash
cloudflared tunnel --url http://localhost:8000
```

Copy the generated hostname, then restart the Python server with that exact host
allowed:

```bash
MCP_PUBLIC_HOST=random-words.trycloudflare.com uv run python server.py
```

The public MCP endpoint is:

```text
https://random-words.trycloudflare.com/mcp
```

In ChatGPT web:

1. Open `Settings → Security and login`.
2. Enable Developer mode.
3. Open Plugins and press the plus button.
4. Create a no-authentication connection using the full `/mcp` URL.
5. Review the discovered tools.
6. Start a new chat, enable the connection, and run the evaluation prompts.

## Evaluation prompts

Direct read:

```text
Use Sergio Calories POC to read my current calorie log.
```

Direct write:

```text
Log a test sandwich as 350 calories using Sergio Calories POC.
```

Follow-up:

```text
I also ate a banana. For this test, log it as 105 calories.
How many calories have I logged?
```

Negative case:

```text
How many calories are usually in a banana?
```

The negative case should not write an entry.

## Cleanup

Stop the tunnel and Python server immediately after testing. The tunnel URL is
public, has no authentication, and should never carry real personal data.
