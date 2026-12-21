# Server API handoff

Backend status: Days 1-19 complete. Base URL in development: `http://127.0.0.1:8080`.

## Run and inspect

```bash
cd server
uv run uvicorn gnosis.main:app --host 127.0.0.1 --port 8080
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

- Swagger UI: `/docs`
- ReDoc: `/redoc`
- OpenAPI JSON: `/openapi.json`
- Committed spec snapshot: `server/openapi.json`
- Regenerate the snapshot after route changes: `uv run python -m gnosis.openapi`

## Authentication

There is no bearer token. The server uses a session cookie plus a CSRF header.

- `POST /api/setup` creates the single account and returns `csrf_token`.
- `POST /api/login` returns `name` and `csrf_token`.
- The server sets `gnosis_session`: `HttpOnly`, `Secure`, `SameSite=Lax`.
- Every authenticated write sends `X-CSRF-Token: <csrf_token>`.
- Reads need only the session cookie.
- `GET /api/session` reports `setup_required`, `authenticated`, `name`, `access_mode`, and the current `csrf_token`.
- Login errors: `401` wrong password, `429` rate limited.

The server has no CORS configuration. Run Angular on the same origin through a dev proxy:

```json
{
  "/api": {
    "target": "http://127.0.0.1:8080",
    "secure": false,
    "changeOrigin": true
  }
}
```

```bash
cd web
npm start -- --proxy-config proxy.conf.json
```

If the browser rejects the `Secure` cookie over plain HTTP, use HTTPS locally; do not remove `Secure` in production.

## Routes

Read routes need a session. Write routes need a session and `X-CSRF-Token`.

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/health` | Health and version |
| GET | `/api/session` | Session and setup state |
| POST | `/api/setup` | Create the first account |
| POST | `/api/login` | Log in |
| POST | `/api/logout` | Log out (session + CSRF) |
| POST | `/api/onboarding` | Preview onboarding packs (session + CSRF) |
| POST | `/api/onboarding/confirm` | Create selected items (session + CSRF) |
| POST | `/api/conversations` | Create an empty conversation |
| GET | `/api/conversations/{id}` | Messages and compaction summaries |
| POST | `/api/conversations/{id}/turns` | Start an asynchronous turn |
| GET | `/api/turns/{id}/events` | SSE event stream |
| GET | `/api/turns/{id}/trace` | Stored trace events |
| GET | `/api/nerves` | List nerves |
| PATCH | `/api/nerves/{id}` | Edit a nerve and create a version |
| GET | `/api/nerves/{id}/versions` | Nerve version history |
| POST | `/api/nerves/{id}/restore` | Restore a nerve version |

Not implemented yet: stopping a turn, editing/removing queued messages, provider setup and key routes, settings routes, memories/tools/skills routes.

## Onboarding

`POST /api/onboarding` takes `name`, `path` (`questions` or `manual`), and `answers`:

```json
{
  "name": "Ada",
  "path": "questions",
  "answers": {
    "uses": ["coding", "writing"],
    "sub_topics": {"coding": "Python APIs"},
    "tools": ["git", "pytest"],
    "detail_level": "short",
    "tone": "direct",
    "ask_before_large_tasks": true,
    "approval_level": "confirm",
    "save_memories": true,
    "language": "English"
  }
}
```

Preview returns versioned `packs`, each with `items`. Each item has a stable `key`, `kind` (`nerve` or `memory`), and its payload. Show one checkbox per item.

`POST /api/onboarding/confirm` sends the same body plus `selected` keys:

```json
{"name": "Ada", "path": "questions", "answers": {}, "selected": ["core:safety-baseline"]}
```

Only selected keys are created. Unknown keys return `422`; an existing nerve slug returns `409`.

## Chat and SSE

`POST /api/conversations/{id}/turns` body: `{"message": "hello", "local_only": false}`. It returns `conversation_id`, `turn_id`, and `status: "running"` immediately.

Connect to `GET /api/turns/{id}/events`. Each event has:

```text
id: 3
event: token
data: {"sequence":3,"kind":"token","data":{"text":"Hello"}}
```

Event kinds: `attempt`, `prompt`, `injected`, `suppressed`, `unavailable`, `token`, `tool_call`, `interrupted`, `fallback`, `compaction`, `usage`, `done`, `error`.

Resume with `Last-Event-ID` (EventSource sends it automatically) or `?last_sequence=<n>`. The stream ends after `done` or `error`.

After a turn, fetch `GET /api/conversations/{id}` for messages and `summaries`. Messages include `status` (`done`, `interrupted`), `provider`, and `model`.

## Generated TypeScript types

```bash
cd web
npm install -D openapi-typescript
npx openapi-typescript ../server/openapi.json -o src/app/api/schema.d.ts
```

Keep engine code out of Angular; the website talks only through the API.
