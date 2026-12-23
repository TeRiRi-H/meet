import httpx

from app.core.config import Settings
from app.main import create_app
from app.models import Base
from app.providers.factory import ProviderBundle
from app.providers.mock import DemoMockProvider


async def test_weather_analysis_and_late_or_withdraw_recompute() -> None:
    cfg = Settings(
        app_env="test",
        database_url="sqlite+aiosqlite:///:memory:",
        map_provider_mode="mock",
        allow_insecure_cookies=True,
        enable_cleanup_scheduler=False,
    )
    app = create_app(cfg)
    rain_mock = DemoMockProvider(
        city_hubs=app.state.city_hubs,
        mock_weather_condition="中雨",
        mock_weather_temp_c=12.0,
        mock_weather_wind_level=6,
    )
    app.state.providers = ProviderBundle(
        mode="mock",
        location=rain_mock,
        routing=rain_mock,
        weather=rain_mock,
        quota=app.state.providers.quota,
        cache=app.state.providers.cache,
    )
    app.state.gathering_service._providers = app.state.providers
    app.state.weather_service._providers = app.state.providers

    async with app.state.db_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            created = (
                await client.post(
                    "/api/v1/gatherings",
                    json={
                        "title": "雨天晚饭",
                        "mode": "collab",
                        "city": "beijing",
                        "target_time": "2026-12-25T19:00:00+08:00",
                        "participants": [
                            {
                                "display_name": "我",
                                "role": "host",
                                "origin": {"label": "通州北苑站", "lng": 116.647, "lat": 39.903},
                                "earliest_departure_at": "2026-12-25T18:10:00+08:00",
                                "travel_mode": "bicycling",
                            }
                        ],
                    },
                )
            ).json()
            gid = created["id"]
            share_code = created["share_code"]
            host_secret = created["host_secret"]

            weather_resp = await client.get(
                f"/api/v1/gatherings/{gid}/weather-analysis",
                headers={"X-Host-Secret": host_secret},
            )
            assert weather_resp.status_code == 200
            data = weather_resp.json()
            assert data["is_severe"] is True
            assert data["impacted"] is True
            assert data["mode_alternatives"]
            assert "通州北苑站" not in weather_resp.text
            assert data["shelter_restaurants"]
            assert "中雨" in (data["weather_group_message"] or "")

            # Participant late_by_minutes & withdraw recompute immediately.
            inv = (
                await client.post(
                    f"/api/v1/gatherings/{gid}/invite/toggle",
                    headers={"X-Host-Secret": host_secret},
                    json={"action": "enable"},
                )
            ).json()
            j = (
                await client.post(
                    f"/api/v1/g/{share_code}/participants",
                    json={
                        "invite_token": inv["invite_token"],
                        "display_name": "阿哲",
                        "origin_label": "望京站",
                        "origin_lng": 116.4694,
                        "origin_lat": 39.9985,
                        "earliest_departure_at": "2026-12-25T18:10:00+08:00",
                    },
                )
            ).json()
            az_token = j["participant_token"]
            rev_before = j["revision"]

            late_resp = await client.patch(
                f"/api/v1/g/{share_code}/me",
                headers={"X-Participant-Token": az_token},
                json={"late_by_minutes": 25},
            )
            assert late_resp.status_code == 200
            assert late_resp.json()["revision"] == rev_before + 1
            assert late_resp.json()["group_message_draft"]

            wd_resp = await client.patch(
                f"/api/v1/g/{share_code}/me",
                headers={"X-Participant-Token": az_token},
                json={"status": "withdrawn", "withdraw_reason": "临时开会"},
            )
            assert wd_resp.status_code == 200
            assert wd_resp.json()["revision"] == rev_before + 2
