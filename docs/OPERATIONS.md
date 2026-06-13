# Operations notes

Practical setup for things the codebase supports but that need external
configuration on your side. Nothing here is required for local use; pick what
you need.

---

## 1 · Obsidian integration (bidirectional)

Stargraph can mirror your catalogue into an Obsidian vault and read your
annotations back into the chat.

### 1.1 Install the Local REST API plugin

In Obsidian: **Settings → Community plugins → Browse → "Local REST API"**.
Install and enable it. Open the plugin's settings page and copy the bearer
token (also note the HTTPS URL — default `https://127.0.0.1:27124`).

### 1.2 Backend environment

Add to `stargraph/backend/.env`:

```env
OBSIDIAN_VAULT_PATH=/absolute/path/to/your/Vault
OBSIDIAN_API_URL=https://127.0.0.1:27124
OBSIDIAN_API_TOKEN=<bearer token from the plugin>
OBSIDIAN_ROOT_FOLDER=Stargraph
```

`OBSIDIAN_VAULT_PATH` is optional — it lets the backend fall back to direct
filesystem writes if the plugin is unreachable.

### 1.3 Verify

Open `/obsidian` in the UI: the connection card should show `enabled: yes` and
the ping should return `ok`. From there you can:

- **Export the catalogue** — writes every repo to `Stargraph/Repos/owner__name.md`
  with frontmatter and wikilinks to related repos.
- **Sync annotations** — indexes any notes you've created under
  `Stargraph/Notes/` into Pinecone (namespace `obsidian`) so the chat can cite
  them.

The chat now retrieves with re-ranking enabled, so annotations win out over
raw vector similarity when they're more relevant.

---

## 2 · Sentry (error monitoring)

The code reads `SENTRY_DSN` from `.env` but does not initialize Sentry by
default. To enable:

### 2.1 Backend

```bash
pip install sentry-sdk[fastapi]
```

Add to `app/main.py` just before the FastAPI instance is built:

```python
import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration

settings = get_settings()
if settings.sentry_dsn:
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        integrations=[FastApiIntegration()],
        traces_sample_rate=0.1,
        send_default_pii=False,
    )
```

### 2.2 Frontend

```bash
cd frontend
npx @sentry/wizard@latest -i nextjs
```

Follow the prompts; the wizard writes `sentry.client.config.ts` and
`sentry.server.config.ts`. Add `NEXT_PUBLIC_SENTRY_DSN` to `.env.local`.

---

## 3 · Recurring sync (cron)

The backend exposes `POST /api/sync/trigger?incremental=true`. To run it on a
schedule, use your OS's cron (no extra deps required).

### 3.1 Local macOS / Linux

Edit your crontab with `crontab -e`:

```cron
# Every 6 hours, pull new starred repos.
0 */6 * * * curl -s -X POST "http://localhost:8000/api/sync/trigger?incremental=true" > /dev/null

# Once a week (Sunday 4am), full re-sync.
0 4 * * 0 curl -s -X POST "http://localhost:8000/api/sync/trigger?incremental=false" > /dev/null
```

### 3.2 Inside Docker

Add a sidecar to `docker-compose.yml`:

```yaml
  scheduler:
    image: alpine:3.20
    depends_on:
      backend:
        condition: service_healthy
    entrypoint: ["/bin/sh", "-c"]
    command:
      - |
        apk add --no-cache curl
        echo "0 */6 * * * curl -s -X POST 'http://backend:8000/api/sync/trigger?incremental=true' > /dev/null" \
          | crontab -
        crond -f -l 8
```

---

## 4 · GitHub webhook (real-time new-star events)

Cleaner than polling but requires a publicly reachable URL. Two options:

1. **Cloudflare Tunnel** — `cloudflared tunnel --url http://localhost:8000`.
   Free, no signup for ad-hoc tunnels.
2. **ngrok** — `ngrok http 8000`. Free tier OK.

Then in GitHub:

- **Settings → Developer settings → Personal access tokens** — confirm the
  token already has `read:user`.
- For *star* events on individual repos: **repo → Settings → Webhooks** is
  available, but for *your starring* a repo, GitHub does NOT emit a webhook to
  your own infrastructure. The reliable path remains polling (the cron above).

For starring activity inside your org/repos you control, the `star` event on
the repo's webhook is the right hook.

---

## 5 · CI/CD

`.github/workflows/ci.yml` runs four parallel jobs on push/PR to `main`:
- `backend-tests` — pytest with safe placeholder env vars
- `frontend-tests` — `npm test` (vitest)
- `frontend-build` — `npm run build`
- `frontend-lint` — `npm run lint`

To deploy from CI, add a `deploy` job that runs only on `main`:

```yaml
  deploy:
    needs: [backend-tests, frontend-tests, frontend-build]
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      # add your Fly.io / Railway / Vercel deploy step here
```

---

## 6 · TLS & loopback note

`backend/app/dependencies.py` skips TLS verification **only** for loopback
hosts (`localhost`, `127.0.0.1`, `::1`) when talking to the Obsidian Local
REST API. Any non-loopback target keeps verification on — provide a real
certificate there.

If you expose the Obsidian plugin on your LAN, install its certificate as a
trusted root on the backend host instead of disabling verification.
