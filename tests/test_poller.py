import httpx
import pytest
import respx

from app.config import Settings
from app.nibe_client import NibeClient
from app.notifier import Notifier
from app.poller import Poller
from app.store import Store

BASE_URL = "https://nibe.test:8443"
DEVICE_ID = "12345"


class FakeNotifier(Notifier):
    def __init__(self):
        self.sent = []

    async def send(self, subject, body):
        self.sent.append((subject, body))


def make_settings(**overrides):
    defaults = dict(
        nibe_base_url=BASE_URL,
        nibe_username="u",
        nibe_password="p",
        nibe_device_id=DEVICE_ID,
        nibe_verify_tls=False,
        poll_interval_seconds=1,
        failure_threshold=2,
        smtp_host="localhost",
        smtp_port=25,
        mail_from="a@a.com",
        mail_to="b@b.com",
        webui_password="secret",
        db_path=":memory:",
    )
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.fixture
async def store(tmp_path):
    s = Store(str(tmp_path / "test.db"))
    await s.connect()
    yield s
    await s.close()


@respx.mock
async def test_device_unreachable_triggers_alert_after_threshold(store):
    settings = make_settings()
    client = NibeClient(settings)
    notifier = FakeNotifier()
    poller = Poller(settings, client, store, notifier)

    respx.get(f"{BASE_URL}/api/v1/devices/{DEVICE_ID}").mock(side_effect=httpx.ConnectError("boom"))

    await poller.poll_once()
    assert notifier.sent == []  # below threshold (1 < 2)

    await poller.poll_once()
    assert len(notifier.sent) == 1
    assert "unreachable" in notifier.sent[0][0].lower()

    await client.aclose()


@respx.mock
async def test_recovery_after_outage_sends_email(store):
    settings = make_settings()
    client = NibeClient(settings)
    notifier = FakeNotifier()
    poller = Poller(settings, client, store, notifier)

    device_route = respx.get(f"{BASE_URL}/api/v1/devices/{DEVICE_ID}")
    respx.get(f"{BASE_URL}/api/v1/devices/{DEVICE_ID}/points").mock(return_value=httpx.Response(200, json={}))
    respx.get(f"{BASE_URL}/api/v1/devices/{DEVICE_ID}/notifications").mock(
        return_value=httpx.Response(200, json=[])
    )

    device_route.mock(side_effect=httpx.ConnectError("boom"))
    await poller.poll_once()
    await poller.poll_once()
    assert len(notifier.sent) == 1  # unreachable alert

    device_route.mock(return_value=httpx.Response(200, json={"aidMode": "off", "smartMode": "normal"}))
    await poller.poll_once()
    assert len(notifier.sent) == 2
    assert "reachable again" in notifier.sent[1][0].lower()

    await client.aclose()


@respx.mock
async def test_new_notification_triggers_alert(store):
    settings = make_settings()
    client = NibeClient(settings)
    notifier = FakeNotifier()
    poller = Poller(settings, client, store, notifier)

    respx.get(f"{BASE_URL}/api/v1/devices/{DEVICE_ID}").mock(
        return_value=httpx.Response(200, json={"aidMode": "off", "smartMode": "normal"})
    )
    respx.get(f"{BASE_URL}/api/v1/devices/{DEVICE_ID}/points").mock(return_value=httpx.Response(200, json={}))
    respx.get(f"{BASE_URL}/api/v1/devices/{DEVICE_ID}/notifications").mock(
        return_value=httpx.Response(200, json=[{"id": 42, "title": "Alarm: high pressure"}])
    )

    await poller.poll_once()

    assert len(notifier.sent) == 1
    assert "42" in notifier.sent[0][1] or "high pressure" in notifier.sent[0][1]

    await client.aclose()


@respx.mock
async def test_point_flip_to_not_ok_triggers_alert(store):
    settings = make_settings()
    client = NibeClient(settings)
    notifier = FakeNotifier()
    poller = Poller(settings, client, store, notifier)

    respx.get(f"{BASE_URL}/api/v1/devices/{DEVICE_ID}").mock(
        return_value=httpx.Response(200, json={"aidMode": "off", "smartMode": "normal"})
    )
    respx.get(f"{BASE_URL}/api/v1/devices/{DEVICE_ID}/notifications").mock(
        return_value=httpx.Response(200, json=[])
    )

    ok_points = {"40004": {"title": "Outdoor temp", "datavalue": {"isOk": True, "integerValue": 50}}}
    bad_points = {"40004": {"title": "Outdoor temp", "datavalue": {"isOk": False, "integerValue": 50}}}

    respx.get(f"{BASE_URL}/api/v1/devices/{DEVICE_ID}/points").mock(
        side_effect=[
            httpx.Response(200, json=ok_points),
            httpx.Response(200, json=bad_points),
        ]
    )

    await poller.poll_once()
    assert notifier.sent == []

    await poller.poll_once()
    assert len(notifier.sent) == 1
    assert "Outdoor temp" in notifier.sent[0][1]

    await client.aclose()
