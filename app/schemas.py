"""Explicit HTTP request and response schemas."""

from datetime import date, datetime
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .auth import UserRole
from .order import OrderStatus, OrderType, Side


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class OrderCreate(RequestModel):
    symbol: str = Field(min_length=1, max_length=8)
    side: Side
    order_type: OrderType = OrderType.LIMIT
    price_ticks: int | None = Field(default=None, gt=0, strict=True, le=9_223_372_036_854_775_807)
    quantity: int = Field(gt=0, strict=True, le=9_223_372_036_854_775_807)

    @model_validator(mode="after")
    def _price_matches_order_type(self) -> "OrderCreate":
        if self.order_type is OrderType.LIMIT and self.price_ticks is None:
            raise ValueError("price_ticks is required for a limit order")
        if self.order_type is OrderType.MARKET and self.price_ticks is not None:
            raise ValueError("a market order does not take price_ticks")
        return self


class OrderResponse(ResponseModel):
    order_id: str
    symbol: str
    side: Side
    order_type: OrderType = OrderType.LIMIT
    price_ticks: int
    original_quantity: int
    filled_quantity: int
    remaining_quantity: int
    arrival_sequence: int
    status: OrderStatus
    created_at: datetime
    updated_at: datetime


class TradeResponse(ResponseModel):
    trade_id: str
    symbol: str
    maker_order_id: str
    taker_order_id: str
    price_ticks: int
    quantity: int
    taker_side: Side
    sequence: int
    timestamp: datetime


class SubmitResponse(ResponseModel):
    order: OrderResponse
    trades: list[TradeResponse]


class CancelResponse(ResponseModel):
    canceled: bool
    order: OrderResponse | None
    reason: str | None = None


class PriceLevelResponse(ResponseModel):
    price_ticks: int
    total_quantity: int
    order_ids: tuple[str, ...]


class BookResponse(ResponseModel):
    symbol: str
    bids: tuple[PriceLevelResponse, ...]
    asks: tuple[PriceLevelResponse, ...]


class MetricsResponse(ResponseModel):
    symbol: str
    submitted_orders: int
    active_buy_orders: int
    active_sell_orders: int
    executed_trade_count: int
    total_traded_quantity: int
    best_bid_ticks: int | None
    best_ask_ticks: int | None
    last_trade_price_ticks: int | None
    last_trade_at: datetime | None


class CustomerSummaryResponse(ResponseModel):
    order_count: int
    open_orders: int
    partially_filled_orders: int
    filled_orders: int
    canceled_orders: int
    trade_count: int
    total_traded_quantity: int


class CustomerSideActivityResponse(ResponseModel):
    orders: int
    executions: int
    executed_quantity: int


class CustomerVolumeBucketResponse(ResponseModel):
    bucket_start: date
    trade_count: int
    traded_quantity: int


class CustomerAnalyticsResponse(ResponseModel):
    symbol: str | None
    period_start: datetime
    period_end: datetime
    interval: Literal["day", "week"]
    summary: CustomerSummaryResponse
    order_status_distribution: dict[str, int]
    side_activity: dict[Literal["buy", "sell"], CustomerSideActivityResponse]
    volume_series: list[CustomerVolumeBucketResponse]
    recent_orders: list[OrderResponse]
    recent_trades: list[TradeResponse]


class AdminSummaryResponse(ResponseModel):
    customer_accounts: int
    suspended_customers: int = 0
    admin_accounts: int
    total_orders: int
    active_orders: int
    total_trades: int
    filled_orders: int
    canceled_orders: int
    database_connected: bool
    engine_ready: bool
    supported_symbols: list[str]


class AdminPageResponse(ResponseModel):
    items: list[dict[str, Any]]
    total: int
    page: int
    page_size: int


class HealthResponse(ResponseModel):
    connected: bool
    database_connected: bool
    supported_symbols: list[str]
    message: str


class BenchmarkRequest(RequestModel):
    order_count: int = Field(default=1_000, ge=1, le=20_000, strict=True)
    parser_iterations: int = Field(default=10_000, ge=1, le=100_000, strict=True)


class BenchmarkResponse(ResponseModel):
    run_id: str
    created_at: datetime
    order_count: int
    parser_iterations: int
    results: dict[str, Any]


class DemoResponse(ResponseModel):
    submitted_order_ids: list[str]
    new_trade_ids: list[str]
    book: BookResponse


class BinaryIngestResponse(ResponseModel):
    message_type: Literal["new_order", "cancel_order"]
    submit_result: SubmitResponse | None = None
    cancel_result: CancelResponse | None = None


class ConfirmationRequest(RequestModel):
    confirmation: str


def _normalize_email(value: str) -> str:
    normalized = value.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
        raise ValueError("Enter a valid email address")
    return normalized


class SignupRequest(RequestModel):
    display_name: str = Field(min_length=2, max_length=50)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128, repr=False)

    @field_validator("display_name")
    @classmethod
    def clean_display_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Name must contain at least 2 characters")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)


class LoginRequest(RequestModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128, repr=False)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)


class AuthUserResponse(ResponseModel):
    user_id: str
    display_name: str
    email: str
    role: UserRole
    created_at: datetime | None = None


class ProfileUpdate(RequestModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=50)
    email: str | None = Field(default=None, min_length=5, max_length=254)
    current_password: str | None = Field(default=None, min_length=8, max_length=128, repr=False)

    @field_validator("display_name")
    @classmethod
    def clean_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Name must contain at least 2 characters")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        return _normalize_email(value) if value is not None else None

    @model_validator(mode="after")
    def require_supported_values(self):
        profile_fields = self.model_fields_set & {"display_name", "email"}
        if not profile_fields:
            raise ValueError("Provide a display_name or email to update")
        if any(getattr(self, name) is None for name in self.model_fields_set):
            raise ValueError("Profile fields cannot be null")
        if "email" in profile_fields and not self.current_password:
            raise ValueError("Enter your current password to change your email")
        if "current_password" in self.model_fields_set and "email" not in profile_fields:
            raise ValueError("Current password is only used to confirm an email change")
        return self


class PaperOrderCreate(RequestModel):
    symbol: str = Field(min_length=1, max_length=12)
    action: Literal["OPEN_LONG", "OPEN_SHORT"]
    order_type: Literal["MARKET", "LIMIT"]
    quantity: int = Field(gt=0, strict=True, le=1_000_000)
    limit_price: float | None = Field(default=None, gt=0, le=1_000_000_000_000, allow_inf_nan=False)
    idempotency_key: str = Field(min_length=16, max_length=80)

    @model_validator(mode="after")
    def validate_price_for_order_type(self):
        if self.order_type == "LIMIT" and self.limit_price is None:
            raise ValueError("limit_price is required for a limit order")
        if self.order_type == "MARKET" and self.limit_price is not None:
            raise ValueError("market orders must not include limit_price")
        return self


class PaperPositionClose(RequestModel):
    quantity: int = Field(gt=0, strict=True, le=1_000_000)
    idempotency_key: str = Field(min_length=16, max_length=80)


class WatchlistItemCreate(RequestModel):
    symbol: str = Field(min_length=1, max_length=12)


class PaperStartingBalancesUpdate(RequestModel):
    inr: float = Field(gt=0, le=1_000_000_000_000_000, allow_inf_nan=False)
    usd: float = Field(gt=0, le=1_000_000_000_000_000, allow_inf_nan=False)


class PaperAccountResponse(ResponseModel):
    account_id: str
    account_type: Literal["PAPER"]
    currency: Literal["INR", "USD"]
    initial_balance: float
    available_cash: float
    reserved_cash: float
    collateral: float
    long_market_value: float
    short_liability: float
    total_equity: float
    realized_pnl: float
    unrealized_pnl: float
    total_pnl: float
    positions: list[dict[str, Any]]
    version: int
    created_at: datetime
    updated_at: datetime
    execution_model: str
