# Mini PC deployment

The target host is a Pop!_OS 24.04 mini PC with Docker Engine, Docker Compose,
and Tailscale already installed. The repository is cloned at
`~/calorie-tracker`.

## Verified live deployment

The complete personal deployment was verified on 27 July 2026:

- image `calorie-tracker:local` built successfully
- container `calorie-tracker-app-1` is healthy and restart-enabled
- `GET http://127.0.0.1:8000/health` returns
  `{"status":"ok","storage":"supabase"}`
- Tailscale Funnel publishes only port 10000 to the loopback container
- the host's existing tailnet-only routes on 443 and 8443 were preserved
- the public MCP endpoint requires OAuth and advertises the correct protected
  resource metadata
- ChatGPT is connected as `sergiodev00@gmail.com` through Supabase OAuth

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

The additive integrity migration at
`supabase/migrations/20260727070000_phase2_food_entries_integrity.sql` is also
applied. Public and anonymous signup are disabled, dynamic OAuth client
registration is enabled, and the project uses only its publishable key in the
application.

## Verified E2E evidence

The real test used the live mini-PC process and Supabase database:

- goal: 2,200 kcal, 160 g protein, 220 g carbohydrates, 70 g fat
- entry: 200 g white bread
- source basis: FatSecret España, per 100 g
- calculated result: 532 kcal
- remaining result: 1,668 kcal
- the goal and entry remained after recreating the container
- an unauthenticated publishable-key query returned no owner rows
- the dashboard displayed the same values
- ChatGPT web called `get_daily_status` and returned the exact goal, logged,
  remaining, and 200 g quantity values

The ChatGPT verification conversation is:

```text
https://chatgpt.com/c/6a6703a5-86e0-83eb-ad8e-92b4282afee3
```

## Current safety boundary

Supabase mode fails at startup unless all owner, HTTPS, and encrypted-session
settings exist. Memory mode is still an unauthenticated development mode and
must not be exposed publicly.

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

## Configure durable owner mode

Create exactly one Supabase Auth user for the owner, disable new signups, enable
the Supabase OAuth 2.1 server with dynamic client registration, and set its
authorization path to `/oauth/consent`. Use the stable Funnel origin as the
Supabase Site URL.

Generate the cookie-encryption key locally:

```bash
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Configure the mini PC's ignored `.env`:

```dotenv
TRACKER_STORAGE=supabase
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_PUBLISHABLE_KEY=sb_publishable_...
APP_OWNER_ID=<the auth.users UUID>
APP_SESSION_ENCRYPTION_KEY=<generated Fernet key>
APP_PUBLIC_ORIGIN=https://pop-os.<tailnet>.ts.net:10000
MCP_PUBLIC_HOST=pop-os.<tailnet>.ts.net:10000
```

Never use a Supabase secret or service-role key. The app forwards the verified
owner's normal access token so row-level security remains authoritative.

## Authenticated Funnel

Tailscale Funnel provides public HTTPS and supports only ports 443, 8443, and
10000. Because 443 and 8443 are already assigned on this host, this project will
use port 10000.

The verified public endpoints are:

```text
https://pop-os.<tailnet>.ts.net:10000/mcp
https://pop-os.<tailnet>.ts.net:10000/
```

The activation command proxies the public port to the loopback-only container:

```bash
sudo tailscale funnel --bg --https=10000 http://127.0.0.1:8000
```

For a fresh deployment, enable this only after the database and Auth checks
pass. Then verify:

- unauthenticated `/mcp` returns an OAuth challenge
- `/.well-known/oauth-protected-resource/mcp` advertises Supabase Auth
- dashboard login rejects any non-owner
- setting a goal and logging an entry survive a container restart
- changing 150 g to 200 g recalculates from immutable label facts
- ChatGPT presents the explicit allow/deny consent page

Supabase authorization IDs are opaque URL-safe values, not UUIDs. Do not
coerce them before calling the authorization-details or consent endpoints.

References:

- [OpenAI: deploy an MCP endpoint](https://developers.openai.com/plugins/build/mcp-server#deploy-the-endpoint)
- [Supabase OAuth server flow](https://supabase.com/docs/guides/auth/oauth-server/oauth-flows)
- [Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel)
- [Tailscale Funnel CLI](https://tailscale.com/docs/reference/tailscale-cli/funnel)
