import json
import logging

import httpx
import pytest

from app.core.config import Settings
from app.core.event_bus import BusEvent, InMemoryEventBus
from app.core.exceptions import DomainError
from app.core.logging import REDACTED, JsonFormatter, SensitiveDataFilter
from app.core.rate_limit import InMemorySlidingWindowRateLimiter
from app.core.security import (
    FieldEncryptor,
    constant_time_equals,
    generate_recovery_code,
    generate_secret_token,
    generate_share_code,
    hash_token,
)
from app.main import create_app


def test_field_encryptor_roundtrip_and_tamper() -> None:
    encryptor = FieldEncryptor("test-secret-key-for-unit-tests-123456")
    cipher = encryptor.encrypt_str("西桥站 A 口")
    assert cipher != "西桥站 A 口"
    assert encryptor.decrypt_str(cipher) == "西桥站 A 口"

    data = {"lng": 116.404, "lat": 39.915, "label": "国贸"}
    json_cipher = encryptor.encrypt_json(data)
    assert encryptor.decrypt_json(json_cipher) == data

    with pytest.raises(DomainError) as exc_info:
        encryptor.decrypt_str(cipher[:-4] + "AAAA")
    assert exc_info.value.code == "decryption_failed"


def test_tokens_hash_and_constant_time() -> None:
    raw = generate_secret_token()
    assert len(raw) >= 32
    assert hash_token(raw) == hash_token(raw)
    assert len(hash_token(raw)) == 64

    code = generate_share_code()
    assert len(code) == 8
    assert all(ch not in "0O1Il" for ch in code)

    recovery = generate_recovery_code()
    assert len(recovery.split("-")) == 3
    assert constant_time_equals("abc", "abc")
    assert not constant_time_equals("abc", "abd")


def test_sensitive_logging_redaction() -> None:
    record = logging.LogRecord(
        name="app.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=(
            "Header Bearer secret_tok_999 coord=116.40412,39.91523 "
            "url=https://restapi.amap.com/v5/direction/transit/integrated"
            "?origin=121.475100%2C31.232800&key=demo_amap_key_123"
        ),
        args=(),
        exc_info=None,
    )
    record.budget_max = 80
    record.origin_label = "国贸站"
    record.private_note = "想省点钱"
    record.participant_token = "tok_123"
    record.gathering_id = "g_1"

    filt = SensitiveDataFilter()
    assert filt.filter(record)
    formatted = JsonFormatter().format(record)
    parsed = json.loads(formatted)

    assert "secret_tok_999" not in formatted
    assert "demo_amap_key_123" not in formatted
    assert "121.475100%2C31.232800" not in formatted
    assert "116.40412,39.91523" not in formatted
    assert "国贸站" not in formatted
    assert "想省点钱" not in formatted
    assert "tok_123" not in formatted
    assert parsed["budget_max"] == REDACTED
    assert parsed["origin_label"] == REDACTED
    assert parsed["private_note"] == REDACTED
    assert parsed["participant_token"] == REDACTED
    assert parsed["gathering_id"] == "g_1"


async def test_sliding_window_rate_limiter() -> None:
    limiter = InMemorySlidingWindowRateLimiter()
    assert await limiter.allow("ip:1", max_requests=2, window_seconds=10.0)
    assert await limiter.allow("ip:1", max_requests=2, window_seconds=10.0)
    assert not await limiter.allow("ip:1", max_requests=2, window_seconds=10.0)
    assert await limiter.allow("ip:2", max_requests=2, window_seconds=10.0)


async def test_event_bus_subscribe_publish_cleanup() -> None:
    bus = InMemoryEventBus()
    assert await bus.subscriber_count("g1") == 0
    async with bus.subscribe("g1") as queue:
        assert await bus.subscriber_count("g1") == 1
        await bus.publish(
            "g1", BusEvent(event_type="snapshot_updated", payload={"rev": 2}, revision=2)
        )
        event = await queue.get()
        assert event.event_type == "snapshot_updated"
        assert event.revision == 2
    assert await bus.subscriber_count("g1") == 0


async def test_healthz_endpoint() -> None:
    cfg = Settings(
        app_env="test",
        database_url="sqlite+aiosqlite:///:memory:",
        enable_cleanup_scheduler=False,
    )
    app = create_app(cfg)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["map_provider_mode"] == "mock"
    assert resp.headers.get("X-Request-ID")
