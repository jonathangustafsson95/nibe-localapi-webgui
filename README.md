# NIBE S325 local monitor

## Overview

Self-hosted monitoring for a NIBE S325 heat pump, talking directly to its
**local** REST API instead of relying on myUplink's cloud service. Built
after myUplink connectivity was lost and couldn't be quickly restored — this
gives an independent, always-on way to see the heat pump's status and get
emailed if something goes wrong, without depending on NIBE's cloud at all.

It's **read-only by default**: it only ever reads sensor/status data from the
device and never changes settings unless you explicitly opt in
(`READ_ONLY_MODE=false`).

What it does:
- Polls the heat pump every 30 minutes (device status, every sensor/setting
  point, active alarms) — deliberately gentle, no reason to poll a heat pump
  any faster.
- Keeps a local history in SQLite.
- Serves a small web dashboard: live status, active alarms, a searchable
  table of every sensor/setting value, and a 24h history chart per point
  (click a row).
- Emails you when: the device becomes unreachable (and again once it
  recovers), a new alarm appears, or a sensor reports a fault (`isOk: false`).

## How to use it

**Try it locally first** — talks to the real device once you give it
credentials, but nothing is written to disk:
```bash
pip install -r requirements.txt
python run_local.py
```
This prompts for your NIBE username/password (hidden input), picks the
device from a live list, optionally asks for Gmail credentials for email
alerts, and starts the dashboard at `http://127.0.0.1:8080` (login
`admin`/`admin` — a local-only placeholder, not for real deployment).

**Deploy it for real** (e.g. on a Raspberry Pi, running continuously) — uses
a proper `.env` file and Docker instead of interactive prompts. See
[Setup](#setup) and [Deploying on a Raspberry Pi 3](#deploying-on-a-raspberry-pi-3)
below.

## How it works

- A background poller hits `getDevice` (heartbeat), `getPoints`, and
  `getNotifications` every `POLL_INTERVAL_SECONDS` (default 1800s / 30 min).
- Every poll is written to SQLite (`point_history`, `device_status`,
  `notifications_log`).
- Email is sent when:
  - the device is **unreachable for `FAILURE_THRESHOLD` consecutive polls**
    (default 2, i.e. ~1 hour at the 30-min interval) — and again once it
    **recovers**,
  - a **new notification/alarm** appears that wasn't active on the previous poll,
  - any point's `isOk` flag **flips from true to false**.
- Resolved notifications are logged but don't send a second email by default
  (to avoid alert spam) — check `app/poller.py::_check_notifications` if you
  want that too.
- The web dashboard (`/`) shows live status, active notifications, current
  point values (filterable), a 24h history sparkline per point (click a row),
  and aid/smart mode toggles — **disabled by default** (`READ_ONLY_MODE=true`);
  the underlying API returns `403` even if called directly while this is on.

## Setup

1. **Find your device ID and confirm credentials** (one single, harmless
   request — run it yourself, not run for you):
   ```bash
   pip install httpx
   python scripts/discover_device.py
   ```
   This calls `GET /api/v1/devices` once and prints the result so you can grab
   the serial number / device index. (`run_local.py` does this automatically
   too, if you're just testing locally rather than setting up `.env`.)

2. **Copy `.env.example` to `.env`** and fill in:
   - `NIBE_*` — base URL, Basic Auth credentials, device ID.
   - `SMTP_*` / `MAIL_FROM` / `MAIL_TO` — your outgoing mail. Easiest options:
     - Gmail: create an [app password](https://myaccount.google.com/apppasswords),
       use `smtp.gmail.com:587`.
     - Office 365 / a company-style mailbox: `smtp.office365.com:587` with an
       app password if MFA is enabled, or check whether SMTP AUTH is allowed
       for your account.
   - `WEBUI_USERNAME` / `WEBUI_PASSWORD` — protects the dashboard.
   - `READ_ONLY_MODE` — leave `true` unless you specifically want the
     dashboard's mode toggles to be able to write to the device.

3. **Run it.**

   With Docker (recommended — this is how it's meant to run on the Pi):
   ```bash
   docker compose up -d --build
   ```
   Then visit `http://<host>:8080`.

   Locally without Docker (for dev/testing):
   ```bash
   pip install -r requirements.txt
   uvicorn app.main:app --host 0.0.0.0 --port 8080
   ```

## Deploying on a Raspberry Pi 3

1. Flash **Raspberry Pi OS Lite (64-bit)** with Raspberry Pi Imager, enabling
   SSH during setup.
2. SSH in, update, install Docker:
   ```bash
   sudo apt update && sudo apt full-upgrade -y
   curl -sSL https://get.docker.com | sh
   sudo usermod -aG docker $USER   # log out/in after this
   ```
   Docker enables itself at boot by default.
3. Get the code onto the Pi:
   ```bash
   git clone <this-repo-url>
   ```
4. On the Pi:
   ```bash
   cd nibe-localapi-webgui
   cp .env.example .env
   nano .env   # fill in real values
   docker compose up -d --build
   ```
5. Check it: `docker compose logs -f`, browse `http://<pi-ip>:8080`.
6. Reboot-test once: `sudo reboot`, then confirm `docker ps` shows the
   container running again on its own.

## Ongoing support

- **Updates**: edit locally, push to GitHub, `git pull` on the Pi, then
  `docker compose up -d --build`.
- **Logs**: `docker compose logs -f --tail=100`. `docker-compose.yml` already
  caps log file size (`max-size: 10m`, `max-file: 3`) so months of logs won't
  fill the SD card.
- **Crash/reboot resilience**: `restart: unless-stopped` already handles
  process crashes and Pi reboots.
- **SD card wear**: at 30-min polling that's ~48 writes/day — negligible, no
  need for USB/external storage.
- **Backups**: the SQLite file is just history, not config — skip backups
  unless you care about long-term trends.
- **The "who watches the watchdog" gap**: if the Pi itself loses power or the
  SD card dies, this app can't email you about its own death. Optional fix: a
  free [healthchecks.io](https://healthchecks.io) ping added to each poll
  loop — if pings stop, *they* email you instead. Not wired up yet.
- **Remote access** (optional): don't port-forward 8080 to the internet —
  install [Tailscale](https://tailscale.com) on the Pi instead for a private
  URL reachable from anywhere.

## Testing

Tests run entirely against a mocked API (`respx`) — nothing ever touches the
real device:
```bash
pip install -r requirements-dev.txt
pytest
```
Covers: unreachable-after-threshold alerting, recovery alerting, new-notification
alerting, and isOk-flip alerting.

## Utility scripts

All of these are meant to be run by you, never automated — each makes only a
small, fixed number of read-only requests:
- `run_local.py` — interactive local launcher (see [How to use it](#how-to-use-it)).
- `scripts/discover_device.py` — one GET request to list devices/serials.
- `scripts/probe_api.py` — one GET each against `getDevice`/`getPoints`/
  `getNotifications`, printing the raw response and checking it against what
  `app/poller.py`/`app/store.py` assume. Useful whenever something looks off
  in the dashboard and you want to see the real API shape.

## Notes / caveats

- `NIBE_VERIFY_TLS=false` is intentional — the local API almost certainly uses
  a self-signed cert. Fine on a trusted LAN; if you want stricter verification,
  pin the cert instead.
- The documented schema for `getNotifications` is unspecified (`{}` in the
  docs). `app/poller.py::_normalize_notifications` guesses at a reasonable
  shape (list of objects, or `{notifications: [...]}` / `{alarms: [...]}`) —
  adjust that function if a real response needs a different shape.
- Only exposes the dashboard on your LAN by default. If you want it reachable
  from outside, use Tailscale (see above) rather than exposing port 8080
  directly.
- Aid/smart mode changes are blocked entirely while `READ_ONLY_MODE=true`
  (the default) — both in the UI and at the API level.
- See `BACKLOG.md` for current known issues and what's left.
