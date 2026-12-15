"""Request/response schemas for the REST API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from services.security import NODE_USERNAME_PATTERN


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_max_length=4096)


class RefreshIn(StrictModel):
    refresh_token: str = Field(min_length=20, max_length=2048)


class EmailRequestIn(StrictModel):
    email: str = Field(min_length=3, max_length=254)


class EmailVerifyIn(StrictModel):
    email: str = Field(min_length=3, max_length=254)
    code: str = Field(min_length=6, max_length=6)


class LogoutIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    refresh_token: str | None = Field(default=None, max_length=2048)


class PaymentCreateIn(StrictModel):
    # The billing service checks the period against the tier's price table.
    months: int = Field(ge=1, le=12, strict=True)
    # Telegram Stars are sold only inside the bot, never through this API.
    method: Literal["sbp", "usdt"]
    tier: Literal["standard", "basic", "complete", "prime"] = "standard"
    # Receipt email (54-ФЗ) for YooKassa; saved to the profile when given.
    email: str | None = Field(default=None, max_length=254)
    # Where the bank app returns the payer after a successful payment on the
    # site. Only our own HTTPS origins are accepted; otherwise the default
    # YOOKASSA_RETURN_URL is used.
    return_url: str | None = Field(default=None, max_length=500)


class PaymentInBotIn(StrictModel):
    # Payment happens in the bot chat; tier and period only pre-select its menu.
    tier: Literal["standard", "basic", "complete", "prime"] | None = None
    months: int | None = Field(default=None, ge=1, le=12, strict=True)


class PushKeys(StrictModel):
    p256dh: str = Field(min_length=16, max_length=256)
    auth: str = Field(min_length=8, max_length=64)


class PushSubscribeIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    endpoint: HttpUrl
    keys: PushKeys


class PushUnsubscribeIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    endpoint: HttpUrl | None = None


class AbuseReportIn(StrictModel):
    node_username: str = Field(pattern=NODE_USERNAME_PATTERN)
    kinds: list[str] = Field(min_length=1, max_length=10)
    source: str = Field(default="ids", max_length=64)
    detail: str | None = Field(default=None, max_length=1000)
