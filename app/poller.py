import json
import logging

from .config import Settings
from .nibe_client import NibeClient
from .notifier import Notifier
from .store import Store

logger = logging.getLogger("nibe.poller")


def _normalize_notifications(raw) -> dict[str, dict]:
    """The documented schema for getNotifications is an opaque object, so we
    normalize whatever shape comes back into {stable_key: payload} for diffing.
    Adjust this once you've seen a real response if the shape differs."""
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, dict):
        items = raw.get("notifications") or raw.get("alarms") or ([raw] if raw else [])
    else:
        items = []

    result: dict[str, dict] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        key = str(item.get("id") or item.get("alarmNumber") or item.get("title") or item)
        result[key] = item
    return result


class Poller:
    def __init__(self, settings: Settings, client: NibeClient, store: Store, notifier: Notifier):
        self._settings = settings
        self._client = client
        self._store = store
        self._notifier = notifier
        self._consecutive_failures = 0

    @property
    def consecutive_failures(self) -> int:
        return self._consecutive_failures

    async def poll_once(self) -> None:
        s = self._settings
        try:
            device = await self._client.get_device(s.nibe_device_id)
        except Exception as exc:
            await self._handle_unreachable(exc)
            return

        await self._handle_reachable(device)

        try:
            points = await self._client.get_points(s.nibe_device_id)
            await self._check_points(points)
            await self._store.record_points(points)
        except Exception:
            logger.exception("Failed to fetch/process points")

        try:
            notifications = await self._client.get_notifications(s.nibe_device_id)
            await self._check_notifications(notifications)
        except Exception:
            logger.exception("Failed to fetch/process notifications")

    async def _handle_unreachable(self, exc: Exception) -> None:
        self._consecutive_failures += 1
        await self._store.record_device_status(reachable=False, error=str(exc))
        logger.warning("Device unreachable (%s consecutive failures): %s", self._consecutive_failures, exc)

        if self._consecutive_failures >= self._settings.failure_threshold:
            already_alerted = await self._store.get_state("unreachable_alerted")
            if already_alerted != "1":
                await self._notifier.send(
                    "Heat pump unreachable",
                    f"Could not reach the NIBE S325 local API for {self._consecutive_failures} "
                    f"consecutive polls.\nLast error: {exc}",
                )
                await self._store.set_state("unreachable_alerted", "1")

    async def _handle_reachable(self, device: dict) -> None:
        was_alerted = await self._store.get_state("unreachable_alerted")
        if self._consecutive_failures > 0 and was_alerted == "1":
            await self._notifier.send(
                "Heat pump reachable again",
                f"The NIBE S325 local API responded again after {self._consecutive_failures} failed polls.",
            )
            await self._store.set_state("unreachable_alerted", "0")

        self._consecutive_failures = 0
        await self._store.record_device_status(
            reachable=True,
            aid_mode=device.get("aidMode"),
            smart_mode=device.get("smartMode"),
        )

    async def _check_points(self, points: dict) -> None:
        previous_raw = await self._store.get_state("point_ok_flags")
        previous = json.loads(previous_raw) if previous_raw else {}
        current = {}
        newly_bad = []

        for variable_id, point in points.items():
            is_ok = bool((point.get("datavalue") or {}).get("isOk", True))
            current[variable_id] = is_ok
            if previous.get(variable_id, True) and not is_ok:
                newly_bad.append(point.get("title") or variable_id)

        await self._store.set_state("point_ok_flags", json.dumps(current))

        if newly_bad:
            await self._notifier.send(
                "Heat pump sensor reporting not-OK",
                "The following point(s) flipped to isOk=false:\n" + "\n".join(f"- {t}" for t in newly_bad),
            )

    async def _check_notifications(self, raw_notifications) -> None:
        current = _normalize_notifications(raw_notifications)
        current_keys = set(current.keys())
        previous_keys = await self._store.active_notification_keys()

        new_keys = current_keys - previous_keys
        resolved_keys = previous_keys - current_keys

        await self._store.record_notifications(current)
        await self._store.set_active_notification_keys(current_keys)

        if new_keys:
            details = "\n\n".join(json.dumps(current[k], indent=2) for k in new_keys)
            await self._notifier.send(
                "New heat pump alarm/notification",
                f"{len(new_keys)} new notification(s) on the NIBE S325:\n\n{details}",
            )

        if resolved_keys:
            logger.info("Notifications resolved: %s", resolved_keys)
