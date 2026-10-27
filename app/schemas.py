"""Explicit HTTP request and response schemas."""

from datetime import datetime
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .order import OrderStatus, Side


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class OrderCreate(RequestModel):
    symbol: str = Field(min_length=1, max_length=8)
    side: Side
    price_ticks: int = Field(gt=0, strict=True, le=9_223_372_036_854_775_807)
    quantity: int = Field(gt=0, strict=True, le=9_223_372_036_854_775_807)


class OrderResponse(ResponseModel):
    order_id: str
    symbol: str
    side: Side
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
