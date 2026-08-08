# CLAUDE.md

Guidance for Claude Code (or any future assistant) working in this repo.

## What this is

A self-hosted monitor for a NIBE S325 heat pump, talking directly to its
local REST API (HTTP Basic auth, self-signed TLS, LAN-only) instead of
relying on myUplink's cloud service, which the owner lost connectivity to.
See `README.md` for user-facing docs, `BACKLOG.md` for current status and
what's left.

## Architecture

- `app/config.py` — pydantic-settings `Settings`, loaded from `.env`
  (gitignored) or process env vars. Nothing here should ever get a real
  default that reveals the owner's actual network/credentials — placeholders
  only.
- `app/nibe_client.py` — thin async httpx wrapper around the local API
  endpoints (`getDevice`, `getPoints`, `getNotifications`, `setAidMode`,
  `setSmartMode`; `patchPoints` unused).
- `app/store.py` — SQLite (aiosqlite) history plus a small key/value
  `alert_state` table used to track what's already been alerted on, so
  alerts fire once per state change, not once per poll.
- `app/poller.py` — the core logic: one `poll_once()` per interval, diffing
  against the previous state in `alert_state` to decide whether to email.
  This has the most test coverage (`tests/test_poller.py`) and is the most
  important piece to keep correct.
- `app/notifier.py` — SMTP email, run off the event loop via
  `asyncio.to_thread` since `smtplib` is blocking.
- `app/main.py` — FastAPI app: dashboard + JSON API, HTTP Basic auth
  (`WEBUI_*`), background poll loop started on startup.
- `app/templates/`, `app/static/` — plain Jinja2 + vanilla JS/CSS dashboard,
  no build step, no frontend framework.
- `run_local.py` — interactive launcher for testing against the real device
  without committing credentials; prompts for NIBE/Gmail creds each run,
  loads `NIBE_BASE_URL` from a local (gitignored) `.env` for convenience.
- `scripts/discover_device.py`, `scripts/probe_api.py` — one-off, read-only,
  user-run diagnostic tools. See below before touching these.

## Working against the real device

The owner has been explicit and repeated about this: **never call the real
NIBE API yourself.** All device-facing testing happens through scripts the
*owner* runs and pastes output back from (`run_local.py`,
`scripts/probe_api.py`, `scripts/discover_device.py`). When verifying code
changes, use `tests/test_poller.py`'s mocked-API pattern (`respx`) or
FastAPI's `TestClient` — never a live request to the device's IP.

## Conventions / decisions that shape this repo

- **Read-only by default** (`READ_ONLY_MODE=true`): the dashboard's
  mode-change buttons are disabled and the `/api/mode/*` endpoints 403
  unless explicitly turned off. Don't change this default without being
  asked.
- **Gentle polling**: 30 min interval, 2-strike failure threshold before
  alerting unreachable. Deliberate, to minimize load on the device's local
  API — don't tighten it without being asked.
- **Personal GitHub only**: this repo's remote must always be the owner's
  personal account, never a work/employer-owned org, even if the local
  environment's configured email is a work address.
- **No secrets, no real IPs/serials in committed files** — this is a public
  repo. `.env` is gitignored; only `.env.example` with placeholders is
  committed. Check `git status`/`git diff` before any commit for anything
  that looks like a real credential, IP, or device serial.
- Deployment target is a **Raspberry Pi 3** via Docker — keep the stack
  lightweight (no heavier frameworks, no build steps) with that in mind.
- No `Co-Authored-By` line in commits.

## Known open issue

The dashboard's points table currently shows `null`/blank values for almost
every point (see `BACKLOG.md`). Root cause not yet confirmed — `app/store.py`'s
assumption that `datavalue.integerValue`/`stringValue` holds the value may not
match the real API's actual field names. Needs a raw sample from the owner
(via `scripts/probe_api.py`) to fix.
