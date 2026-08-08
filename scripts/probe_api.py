"""One-off, READ-ONLY probe against the real NIBE local API.

Makes exactly three GET requests — getDevice, getPoints, getNotifications —
once each, prints the raw JSON, and checks it against the shape app/poller.py
and app/store.py currently assume. No loop, no retries, no writes, no mode
changes. Run this yourself, whenever you choose to.

Usage:
    python scripts/probe_api.py
(reads NIBE_BASE_URL / NIBE_USERNAME / NIBE_PASSWORD / NIBE_DEVICE_ID from the
environment if set, otherwise prompts for them)
"""

import asyncio
import json
import os

import httpx


def _normalize_notifications(raw):
    """Mirrors app/poller.py::_normalize_notifications — keep in sync manually."""
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, dict):
        items = raw.get("notifications") or raw.get("alarms") or ([raw] if raw else [])
    else:
        items = []
    result = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        key = str(item.get("id") or item.get("alarmNumber") or item.get("title") or item)
        result[key] = item
    return result


def _check(label, condition):
    print(f"  [{'OK' if condition else 'MISMATCH'}] {label}")
    return condition


async def main() -> None:
    base_url = os.environ.get("NIBE_BASE_URL") or input("Base URL (e.g. https://192.168.1.100:8443): ")
    username = os.environ.get("NIBE_USERNAME") or input("Username: ")
    password = os.environ.get("NIBE_PASSWORD") or input("Password: ")
    device_id = os.environ.get("NIBE_DEVICE_ID") or input("Device ID (serial or index): ")

    async with httpx.AsyncClient(base_url=base_url, auth=(username, password), verify=False, timeout=10) as client:
        print("\n=== getDevice ===")
        resp = await client.get(f"/api/v1/devices/{device_id}")
        resp.raise_for_status()
        device = resp.json()
        print(json.dumps(device, indent=2))
        print("Checks:")
        _check("has aidMode", "aidMode" in device)
        _check("has smartMode", "smartMode" in device)
        _check("has product.serialNumber", "serialNumber" in (device.get("product") or {}))

        print("\n=== getPoints ===")
        resp = await client.get(f"/api/v1/devices/{device_id}/points")
        resp.raise_for_status()
        points = resp.json()
        print(f"({len(points)} points returned; showing first 3)")
        for k in list(points)[:3]:
            print(json.dumps({k: points[k]}, indent=2))
        print("Checks:")
        sample_key = next(iter(points), None)
        if sample_key is not None:
            sample = points[sample_key]
            datavalue = sample.get("datavalue") or {}
            metadata = sample.get("metadata") or {}
            _check("point has 'title'", "title" in sample)
            _check("point has 'datavalue'", "datavalue" in sample)
            _check("datavalue has 'isOk'", "isOk" in datavalue)
            _check(
                "datavalue has integerValue or stringValue",
                "integerValue" in datavalue or "stringValue" in datavalue,
            )
            _check("metadata has 'unit'", "unit" in metadata)
        else:
            print("  [WARN] no points returned at all")

        print("\n=== getNotifications ===")
        resp = await client.get(f"/api/v1/devices/{device_id}/notifications")
        resp.raise_for_status()
        notifications = resp.json()
        print(f"Raw response type: {type(notifications).__name__}")
        print(json.dumps(notifications, indent=2))
        normalized = _normalize_notifications(notifications)
        print(f"\nOur normalizer extracted {len(normalized)} notification(s) with keys: {list(normalized)}")
        print(
            "If that count/keys don't match what's actually active on the unit right now, "
            "app/poller.py::_normalize_notifications needs adjusting to match this real shape."
        )

    print("\nDone. Only 3 GET requests were made — no polling loop, no writes, no mode changes.")


if __name__ == "__main__":
    asyncio.run(main())
