# Backlog

Status of the NIBE S325 local monitor project. See `README.md` for usage,
`CLAUDE.md` for architecture/conventions.

## Done

- Core monitor: polls `getDevice` / `getPoints` / `getNotifications` every
  30 min, stores history in SQLite, emails on:
  - device unreachable for 2 consecutive polls (~1h), and recovery
  - new notification/alarm appearing
  - any point's `isOk` flipping from true to false
- Web dashboard: live status banner, active notifications, filterable points
  table, per-point 24h history chart (click a row), aid/smart mode toggles
- **Read-only mode by default** — mode-change buttons disabled in the UI,
  `/api/mode/*` endpoints return 403 unless `READ_ONLY_MODE=false`
- `run_local.py` — interactive launcher for local testing: prompts for NIBE +
  Gmail credentials each run (never written to disk), auto-discovers the
  device from a live list, loads `.env` for convenience (real IP only, no
  secrets)
- `scripts/discover_device.py` / `scripts/probe_api.py` — one-off, read-only
  diagnostic tools the owner runs directly
- Docker + Compose setup for Raspberry Pi 3 deployment, with log rotation
- Test suite (`pytest` + `respx`) covering the poller's alerting logic
  against a mocked API — no real device contact in tests
- Bugs found and fixed during live testing against the real device:
  - Starlette's `TemplateResponse` signature changed in newer versions
    (`request` must be the first positional arg) — was causing a 500 on
    every dashboard load
  - `python-dotenv` was missing from `requirements.txt`, needed for `.env`
    support
  - `Store` didn't create the SQLite file's parent directory, breaking local
    (non-Docker) runs
- Confirmed working end-to-end against the real device on the LAN:
  `getDevice`/`getPoints`/`getNotifications` all return 200 OK, dashboard
  renders live data

## Known issues

- **Points table shows blank/null values for almost every point.** Confirmed
  via the dashboard's own `/api/points` output, but that's post-processing —
  root cause needs the *raw* `getPoints` response (via `scripts/probe_api.py`)
  to see whether the real API's field names differ from `app/store.py`'s
  assumption (`datavalue.integerValue` / `datavalue.stringValue`). **Top
  priority for next session.**
- Once real values are visible, still need to confirm whether raw integer
  values need dividing by `metadata.divisor` (e.g. temperature scaling) —
  not currently applied anywhere.
- `getNotifications`'s real shape was observed once as `{"alarms": []}` —
  matches the normalizer's fallback, but not yet verified with an actual
  active alarm present.
- Gmail SMTP alerting hasn't been confirmed to actually deliver an email
  end-to-end (only the failure path was tested, against a placeholder SMTP
  host).

## Not started

- Deployment to the actual Raspberry Pi 3 (only run via `run_local.py` on
  Windows so far)
- Optional: [healthchecks.io](https://healthchecks.io) dead-man's-switch
  ping, for the case where the Pi itself goes down and can't email about its
  own death
- Optional: Tailscale for remote dashboard access without exposing port 8080

## Next steps, in order

1. Get a raw `getPoints` sample via `scripts/probe_api.py`, fix
   `app/store.py`'s value parsing
2. Apply `metadata.divisor` scaling if the raw values turn out to need it
3. Trigger a real alert and confirm the Gmail email actually arrives
4. Deploy to the Raspberry Pi 3 per `README.md`'s deployment section, verify
   reboot resilience
5. Optional hardening: healthchecks.io, Tailscale
