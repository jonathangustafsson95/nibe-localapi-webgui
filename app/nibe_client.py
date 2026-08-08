import httpx

from .config import Settings


class NibeClient:
    """Thin async wrapper around the NIBE local REST API."""

    def __init__(self, settings: Settings):
        self._client = httpx.AsyncClient(
            base_url=settings.nibe_base_url,
            auth=(settings.nibe_username, settings.nibe_password),
            verify=settings.nibe_verify_tls,
            timeout=settings.nibe_request_timeout_seconds,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def get_device(self, device_id: str) -> dict:
        resp = await self._client.get(f"/api/v1/devices/{device_id}")
        resp.raise_for_status()
        return resp.json()

    async def get_points(self, device_id: str) -> dict:
        resp = await self._client.get(f"/api/v1/devices/{device_id}/points")
        resp.raise_for_status()
        return resp.json()

    async def get_notifications(self, device_id: str):
        resp = await self._client.get(f"/api/v1/devices/{device_id}/notifications")
        resp.raise_for_status()
        return resp.json()

    async def set_aid_mode(self, device_id: str, mode: str) -> None:
        resp = await self._client.post(f"/api/v1/devices/{device_id}/aidmode", json={"aidMode": mode})
        resp.raise_for_status()

    async def set_smart_mode(self, device_id: str, mode: str) -> None:
        resp = await self._client.post(f"/api/v1/devices/{device_id}/smartmode", json={"smartMode": mode})
        resp.raise_for_status()
