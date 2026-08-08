"""One-off helper: run this yourself to look up the device ID/serial and
confirm your credentials before filling in .env. Makes a single request.

Usage:
    python scripts/discover_device.py
"""

import asyncio
import os

import httpx


async def main() -> None:
    base_url = os.environ.get("NIBE_BASE_URL") or input("Base URL (e.g. https://192.168.1.100:8443): ")
    username = os.environ.get("NIBE_USERNAME") or input("Username: ")
    password = os.environ.get("NIBE_PASSWORD") or input("Password: ")

    async with httpx.AsyncClient(base_url=base_url, auth=(username, password), verify=False, timeout=10) as client:
        resp = await client.get("/api/v1/devices")
        resp.raise_for_status()
        print(resp.json())


if __name__ == "__main__":
    asyncio.run(main())
