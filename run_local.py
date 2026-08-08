"""Interactive local launcher.

Prompts for your NIBE username/password (hidden input, kept only in this
process's memory — never written to .env or disk), fetches the live device
list so you can pick the right one without a separate discovery step, fills
in local-only placeholder defaults for anything else required to boot
(email/dashboard-login), and starts the dashboard at http://127.0.0.1:8080.

This DOES talk to the real device: once up front to list devices, then every
POLL_INTERVAL_SECONDS after that via the normal background poller. Ctrl+C
to stop.

Usage:
    python run_local.py
"""

import asyncio
import getpass
import os

import httpx
from dotenv import load_dotenv

DEFAULT_BASE_URL = "https://192.168.1.100:8443"

# Loads a local, gitignored .env if present — handy for keeping your real
# NIBE_BASE_URL around between runs without typing it every time. Never
# committed; see .gitignore.
load_dotenv()


async def _list_devices(base_url: str, username: str, password: str) -> list[dict]:
    async with httpx.AsyncClient(base_url=base_url, auth=(username, password), verify=False, timeout=10) as client:
        resp = await client.get("/api/v1/devices")
        resp.raise_for_status()
        return resp.json().get("devices", [])


def main() -> None:
    default_base_url = os.environ.get("NIBE_BASE_URL", DEFAULT_BASE_URL)
    base_url = input(f"NIBE base URL [{default_base_url}]: ").strip() or default_base_url
    username = input("NIBE username: ").strip()
    password = getpass.getpass("NIBE password: ")

    print("\nContacting the device once to list available devices...")
    try:
        devices = asyncio.run(_list_devices(base_url, username, password))
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 401:
            print("401 Unauthorized — username or password is wrong (Basic Auth is case-sensitive).")
        elif exc.response.status_code == 403:
            print("403 Forbidden — credentials were accepted but access was denied.")
        else:
            print(f"Device responded with {exc.response.status_code}: {exc.response.text}")
        return
    except httpx.ConnectError as exc:
        print(f"Could not connect to {base_url} — is the URL/IP correct and the device reachable? ({exc})")
        return

    if not devices:
        print("No devices returned — check the URL/credentials and try again.")
        return

    if len(devices) == 1:
        device = devices[0]
        print(f"Using the only device found: {device['product']['serialNumber']} ({device['product']['name']})")
    else:
        for i, d in enumerate(devices):
            print(f"  [{i}] {d['product']['serialNumber']} — {d['product']['name']}")
        device = devices[int(input("Pick a device index: ").strip())]

    device_id = device["product"]["serialNumber"]
    poll_interval = input("Poll interval in seconds [1800]: ").strip() or "1800"

    print("\nEmail alerts via Gmail need an App Password (requires 2FA on the account):")
    print("  https://myaccount.google.com/apppasswords")
    gmail_address = input("Gmail address to send alerts from (blank to skip email): ").strip()
    if gmail_address:
        gmail_app_password = getpass.getpass("Gmail app password: ")
        mail_to = input(f"Send alerts to [{gmail_address}]: ").strip() or gmail_address
        smtp_env = {
            "SMTP_HOST": "smtp.gmail.com",
            "SMTP_PORT": "587",
            "SMTP_USERNAME": gmail_address,
            "SMTP_PASSWORD": gmail_app_password,
            "SMTP_USE_STARTTLS": "true",
            "MAIL_FROM": gmail_address,
            "MAIL_TO": mail_to,
        }
    else:
        # Placeholder — email will just fail silently in the background.
        smtp_env = {
            "SMTP_HOST": "localhost",
            "MAIL_FROM": "test@localhost",
            "MAIL_TO": "test@localhost",
        }

    os.environ.update(
        {
            "NIBE_BASE_URL": base_url,
            "NIBE_USERNAME": username,
            "NIBE_PASSWORD": password,
            "NIBE_DEVICE_ID": device_id,
            "NIBE_VERIFY_TLS": "false",
            "POLL_INTERVAL_SECONDS": poll_interval,
            "FAILURE_THRESHOLD": os.environ.get("FAILURE_THRESHOLD", "2"),
            **smtp_env,
            "WEBUI_USERNAME": os.environ.get("WEBUI_USERNAME", "admin"),
            "WEBUI_PASSWORD": os.environ.get("WEBUI_PASSWORD", "admin"),
            "DB_PATH": os.environ.get("DB_PATH", "data/nibe.db"),
        }
    )

    print("\nDashboard: http://127.0.0.1:8080  (login: admin / admin — local placeholder only)")
    print("Starting... Ctrl+C to stop.\n")

    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8080)


if __name__ == "__main__":
    main()
