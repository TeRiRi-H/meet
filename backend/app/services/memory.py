from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.security import (
    FieldEncryptor,
    generate_recovery_code,
    generate_secret_token,
    hash_token,
)
from app.models.memory import MemoryProfile


class MemoryPreferences(BaseModel):
    default_city: str | None = None
    default_origin_label: str | None = None
    default_origin_lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    default_origin_lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    default_travel_mode: str = "transit"
    default_budget_max: int | None = Field(default=None, ge=1, le=10000)
    dietary_tags: list[str] = Field(default_factory=list)
    favorite_poi_ids: list[str] = Field(default_factory=list)
    blocked_poi_ids: list[str] = Field(default_factory=list)


class UpdateMemoryRequest(BaseModel):
    memory_opt_in: bool
    preferences: MemoryPreferences | None = None
    generate_recovery_code: bool = False


class RecoverMemoryRequest(BaseModel):
    recovery_code: str = Field(min_length=8, max_length=32)


MEMORY_STALE_DAYS = 90


def _staleness_meta(updated_at: datetime | None) -> tuple[int, bool]:
    if updated_at is None:
        return 0, False
    ref = updated_at if updated_at.tzinfo is not None else updated_at.replace(tzinfo=UTC)
    days = max(0, (datetime.now(UTC) - ref.astimezone(UTC)).days)
    return days, days >= MEMORY_STALE_DAYS


class MemoryService:
    """Zero-login authorized local preference memory with optional recovery code."""

    def __init__(self, encryptor: FieldEncryptor) -> None:
        self._encryptor = encryptor

    async def get_profile(
        self,
        session: AsyncSession,
        raw_token: str | None,
    ) -> dict[str, Any]:
        if not raw_token:
            return {
                "memory_opt_in": False,
                "has_recovery_code": False,
                "preferences": None,
                "stale_days": 0,
                "needs_reconfirm": False,
            }
        profile = (
            await session.execute(
                select(MemoryProfile).where(
                    MemoryProfile.memory_token_hash == hash_token(raw_token)
                )
            )
        ).scalar_one_or_none()
        if profile is None or not profile.memory_opt_in:
            return {
                "memory_opt_in": False,
                "has_recovery_code": False,
                "preferences": None,
                "stale_days": 0,
                "needs_reconfirm": False,
            }
        prefs = (
            self._encryptor.decrypt_json(profile.preferences_encrypted)
            if profile.preferences_encrypted
            else None
        )
        stale_days, needs_reconfirm = _staleness_meta(profile.updated_at)
        return {
            "memory_opt_in": True,
            "has_recovery_code": bool(profile.recovery_code_hash),
            "preferences": prefs,
            "updated_at": profile.updated_at.isoformat(),
            "stale_days": stale_days,
            "needs_reconfirm": needs_reconfirm,
        }

    async def confirm_profile(
        self,
        session: AsyncSession,
        raw_token: str | None,
    ) -> dict[str, Any]:
        if not raw_token:
            raise NotFoundError("未找到可确认的偏好记忆")
        profile = (
            await session.execute(
                select(MemoryProfile).where(
                    MemoryProfile.memory_token_hash == hash_token(raw_token)
                )
            )
        ).scalar_one_or_none()
        if profile is None or not profile.memory_opt_in:
            raise NotFoundError("未找到可确认的偏好记忆")
        profile.updated_at = datetime.now(UTC)
        await session.commit()
        prefs = (
            self._encryptor.decrypt_json(profile.preferences_encrypted)
            if profile.preferences_encrypted
            else None
        )
        return {
            "memory_opt_in": True,
            "has_recovery_code": bool(profile.recovery_code_hash),
            "preferences": prefs,
            "updated_at": profile.updated_at.isoformat(),
            "stale_days": 0,
            "needs_reconfirm": False,
        }

    async def upsert_profile(
        self,
        session: AsyncSession,
        raw_token: str | None,
        req: UpdateMemoryRequest,
    ) -> tuple[str | None, dict[str, Any]]:
        profile: MemoryProfile | None = None
        if raw_token:
            profile = (
                await session.execute(
                    select(MemoryProfile).where(
                        MemoryProfile.memory_token_hash == hash_token(raw_token)
                    )
                )
            ).scalar_one_or_none()

        # Opting out never stores new preferences; wipes any existing encrypted blob.
        if not req.memory_opt_in:
            if profile is not None:
                profile.memory_opt_in = False
                profile.preferences_encrypted = None
                profile.updated_at = datetime.now(UTC)
                await session.commit()
            return None, {"memory_opt_in": False, "has_recovery_code": False, "preferences": None}

        new_token: str | None = None
        if profile is None:
            new_token = generate_secret_token(32)
            profile = MemoryProfile(
                memory_token_hash=hash_token(new_token),
                memory_opt_in=True,
            )
            session.add(profile)

        profile.memory_opt_in = True
        if req.preferences is not None:
            profile.preferences_encrypted = self._encryptor.encrypt_json(
                req.preferences.model_dump()
            )
        plain_recovery_code: str | None = None
        if req.generate_recovery_code:
            plain_recovery_code = generate_recovery_code()
            profile.recovery_code_hash = hash_token(plain_recovery_code)
        profile.updated_at = datetime.now(UTC)
        await session.commit()

        prefs = (
            self._encryptor.decrypt_json(profile.preferences_encrypted)
            if profile.preferences_encrypted
            else None
        )
        return new_token or raw_token, {
            "memory_opt_in": True,
            "has_recovery_code": bool(profile.recovery_code_hash),
            "recovery_code": plain_recovery_code,
            "preferences": prefs,
            "updated_at": profile.updated_at.isoformat(),
            "stale_days": 0,
            "needs_reconfirm": False,
        }

    async def recover(
        self,
        session: AsyncSession,
        recovery_code: str,
    ) -> tuple[str, dict[str, Any]]:
        normalized = recovery_code.strip().upper()
        profile = (
            await session.execute(
                select(MemoryProfile).where(
                    MemoryProfile.recovery_code_hash == hash_token(normalized)
                )
            )
        ).scalar_one_or_none()
        if profile is None or not profile.memory_opt_in:
            raise NotFoundError("恢复码无效或该记忆已停用")

        rotated_token = generate_secret_token(32)
        profile.memory_token_hash = hash_token(rotated_token)
        profile.updated_at = datetime.now(UTC)
        await session.commit()
        prefs = (
            self._encryptor.decrypt_json(profile.preferences_encrypted)
            if profile.preferences_encrypted
            else None
        )
        return rotated_token, {
            "memory_opt_in": True,
            "has_recovery_code": True,
            "preferences": prefs,
            "updated_at": profile.updated_at.isoformat(),
            "stale_days": 0,
            "needs_reconfirm": False,
        }

    async def delete_profile(self, session: AsyncSession, raw_token: str | None) -> bool:
        if not raw_token:
            return False
        profile = (
            await session.execute(
                select(MemoryProfile).where(
                    MemoryProfile.memory_token_hash == hash_token(raw_token)
                )
            )
        ).scalar_one_or_none()
        if profile is None:
            return False
        await session.delete(profile)
        await session.commit()
        return True
