# Mini PC deployment

The target host is a Pop!_OS 24.04 mini PC with Docker Engine, Docker Compose,
and Tailscale already installed. The repository is cloned at
`~/calorie-tracker`.

## Verified host

The local-only deployment was verified on 27 July 2026:

- image `calorie-tracker:local` built successfully
- container `calorie-tracker-app-1` started successfully
- Docker health status was `healthy`
- `GET http://127.0.0.1:8000/health` returned HTTP 200
- response was `{"status":"ok","storage":"memory"}`

No Funnel or public application route was enabled.

## Supabase foundation

The existing `calories-diary` Supabase project was restored and configured on
27 July 2026. It remains on the free plan.

The migration at
`supabase/migrations/20260727060000_initial_schema.sql` was applied successfully.
It creates:

- `nutrition_goals`, including calorie and optional macro targets
- `food_entries`, including quantities, recalculated totals, and source
  attribution
- `updated_at` triggers
- owner-only row level security policies on both tables

A read-only post-migration check confirmed that both tables have row level
security enabled and exactly one owner policy each. No API secret is stored in
Git.

The Docker application still reports `"storage":"memory"` until the Supabase
repository and authentication flow are implemented.

## Current safety boundary

The current server is still an in-memory, unauthenticated proof of concept.
Running it locally in Docker is safe for fake data. Do **not** enable Funnel or
connect a stable public URL until Supabase persistence and OAuth have been
implemented and verified.

The mini PC already uses Tailscale Serve on ports 443 and 8443. Do not replace,
reset, or modify those routes for this project.

## Start the local-only container

From the repository:

```bash
cp .env.example .env
docker compose up --build -d
docker compose ps
curl http://127.0.0.1:8000/health
```

Expected health result:

```json
{"status":"ok","storage":"memory"}
```

The container binds only to the host loopback interface. Other devices cannot
reach port 8000 directly.

Inspect logs:

```bash
docker compose logs --tail=100 app
```

Stop it:

```bash
docker compose down
```

Restart behavior is `unless-stopped`, so Docker brings the application back
after a host reboot unless it was deliberately stopped.

## Update from GitHub

Only update a clean checkout:

```bash
cd ~/calorie-tracker
git status --short
git pull --ff-only
docker compose up --build -d
docker compose ps
```

Never store `.env` in Git. It is ignored by both Git and the Docker build
context.

## Future authenticated Funnel

Tailscale Funnel provides public HTTPS and supports only ports 443, 8443, and
10000. Because 443 and 8443 are already assigned on this host, this project will
use port 10000.

After OAuth is complete, the intended public endpoint will look like:

```text
https://pop-os.<tailnet>.ts.net:10000/mcp
```

The eventual activation command will proxy the public port to the loopback-only
container:

```bash
sudo tailscale funnel --bg --https=10000 http://127.0.0.1:8000
```

Before running it, set the exact public host in `.env`:

```dotenv
MCP_PUBLIC_HOST=pop-os.<tailnet>.ts.net:10000
```

Then restart the container. The final command and URL must be verified against
the installed Tailscale version before activation.

References:

- [OpenAI: deploy an MCP endpoint](https://developers.openai.com/plugins/build/mcp-server#deploy-the-endpoint)
- [Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel)
- [Tailscale Funnel CLI](https://tailscale.com/docs/reference/tailscale-cli/funnel)
