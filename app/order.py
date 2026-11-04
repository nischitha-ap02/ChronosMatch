"""Public order, trade, and result types for ChronosMatch."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class Side(str, Enum):
    """The direction of a limit order."""

    BUY = "buy"
    SELL = "sell"


class OrderType(str, Enum):
    """How an order is priced: at a limit or at whatever the book offers."""

    LIMIT = "limit"
    MARKET = "market"


class OrderStatus(str, Enum):
    """Lifecycle state of an accepted order."""

    OPEN = "open"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELED = "canceled"


ACTIVE_STATUSES = (OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED)


@dataclass(frozen=True, slots=True)
class NewOrder:
    """A limit order request with price expressed as integer ticks."""

    order_id: str
    side: Side
    price_ticks: int
    quantity: int
    symbol: str = "DEFAULT"
    order_type: OrderType = OrderType.LIMIT


@dataclass(frozen=True, slots=True)
class Order:
    """Read-only snapshot of an accepted order's current state."""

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
    order_type: OrderType = OrderType.LIMIT


@dataclass(frozen=True, slots=True)
class Trade:
    """A fill between a resting maker and an incoming taker order."""

    trade_id: str
    symbol: str
    maker_order_id: str
    taker_order_id: str
    price_ticks: int
    quantity: int
    taker_side: Side
    sequence: int
    timestamp: datetime


@dataclass(frozen=True, slots=True)
class SubmitResult:
    """The resulting order snapshot and trades from one submission."""

    order: Order
    trades: tuple[Trade, ...]


@dataclass(frozen=True, slots=True)
class CancelResult:
    """Outcome of an order cancellation request."""

    canceled: bool
    order: Order | None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class PriceLevel:
    """One aggregated price level with its FIFO order IDs."""

    price_ticks: int
    total_quantity: int
    order_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class BookSnapshot:
    """Read-only view of one symbol's book, best price first."""

    symbol: str
    bids: tuple[PriceLevel, ...]
    asks: tuple[PriceLevel, ...]
