"""Thread-safe deterministic price-time priority matching engine."""

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import RLock

from .order import (
    ACTIVE_STATUSES,
    BookSnapshot,
    CancelResult,
    NewOrder,
    Order,
    OrderStatus,
    OrderType,
    PriceLevel,
    Side,
    SubmitResult,
    Trade,
)


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


@dataclass(slots=True)
class _BookOrder:
    """Mutable order state owned by the engine."""

    order_id: str
    symbol: str
    side: Side
    price_ticks: int
    original_quantity: int
    filled_quantity: int
    arrival_sequence: int
    status: OrderStatus
    created_at: datetime
    updated_at: datetime
    order_type: OrderType = OrderType.LIMIT

    @property
    def remaining_quantity(self) -> int:
        return self.original_quantity - self.filled_quantity

    @classmethod
    def from_request(
        cls, request: NewOrder, arrival_sequence: int, timestamp: datetime
    ) -> "_BookOrder":
        return cls(
            order_id=request.order_id,
            symbol=request.symbol,
            side=request.side,
            price_ticks=request.price_ticks,
            original_quantity=request.quantity,
            filled_quantity=0,
            arrival_sequence=arrival_sequence,
            status=OrderStatus.OPEN,
            created_at=timestamp,
            updated_at=timestamp,
            order_type=request.order_type,
        )

    @classmethod
    def from_snapshot(cls, order: Order) -> "_BookOrder":
        return cls(
            order_id=order.order_id,
            symbol=order.symbol,
            side=order.side,
            price_ticks=order.price_ticks,
            original_quantity=order.original_quantity,
            filled_quantity=order.filled_quantity,
            arrival_sequence=order.arrival_sequence,
            status=order.status,
            created_at=order.created_at,
            updated_at=order.updated_at,
            order_type=order.order_type,
        )

    def snapshot(self) -> Order:
        return Order(
            order_id=self.order_id,
            symbol=self.symbol,
            side=self.side,
            price_ticks=self.price_ticks,
            original_quantity=self.original_quantity,
            filled_quantity=self.filled_quantity,
            remaining_quantity=self.remaining_quantity,
            arrival_sequence=self.arrival_sequence,
            status=self.status,
            created_at=self.created_at,
            updated_at=self.updated_at,
            order_type=self.order_type,
        )


@dataclass(slots=True)
class _SymbolBook:
    """Independent FIFO price levels for one symbol."""

    bids: dict[int, deque[_BookOrder]] = field(default_factory=dict)
    asks: dict[int, deque[_BookOrder]] = field(default_factory=dict)

    def levels_for(self, side: Side) -> dict[int, deque[_BookOrder]]:
        return self.bids if side is Side.BUY else self.asks

    def opposite_levels_for(self, side: Side) -> dict[int, deque[_BookOrder]]:
        return self.asks if side is Side.BUY else self.bids

    def add(self, order: _BookOrder) -> None:
        self.levels_for(order.side).setdefault(order.price_ticks, deque()).append(order)

    def remove(self, order: _BookOrder) -> None:
        levels = self.levels_for(order.side)
        queue = levels[order.price_ticks]
        queue.remove(order)
        if not queue:
            del levels[order.price_ticks]


class MatchingEngine:
    """Match limit and market orders independently per symbol.

    Matching is protected by a re-entrant lock. Prices are positive integer
    ticks, and executions use the resting maker order's price.
    """

    def __init__(self, supported_symbols: set[str] | frozenset[str] | None = None) -> None:
        self._supported_symbols = (
            frozenset(supported_symbols) if supported_symbols is not None else None
        )
        self._lock = RLock()
        self._books: dict[str, _SymbolBook] = {}
        self._orders: dict[str, _BookOrder] = {}
        self._trades: list[Trade] = []
        self._next_order_sequence = 1
        self._next_trade_sequence = 1

    @property
    def supported_symbols(self) -> frozenset[str] | None:
        return self._supported_symbols

    def submit_order(self, request: NewOrder) -> SubmitResult:
        """Accept and match an order atomically with respect to other calls."""
        self._validate_request(request)
        self._validate_symbol(request.symbol)
        with self._lock:
            if request.order_id in self._orders:
                raise ValueError(f"order_id {request.order_id!r} has already been used")

            timestamp = utc_now()
            book = self._books.setdefault(request.symbol, _SymbolBook())
            order = _BookOrder.from_request(request, self._next_order_sequence, timestamp)
            self._next_order_sequence += 1
            self._orders[order.order_id] = order

            trades: list[Trade] = []
            opposite_levels = book.opposite_levels_for(order.side)
            while order.remaining_quantity > 0 and opposite_levels:
                best_price = self._best_opposite_price(opposite_levels, order.side)
                if not self._crosses(order, best_price):
                    break

                resting_queue = opposite_levels[best_price]
                maker = resting_queue[0]
                fill_quantity = min(order.remaining_quantity, maker.remaining_quantity)
                timestamp = utc_now()
                maker.filled_quantity += fill_quantity
                order.filled_quantity += fill_quantity
                maker.updated_at = timestamp
                order.updated_at = timestamp
                maker.status = (
                    OrderStatus.FILLED
                    if maker.remaining_quantity == 0
                    else OrderStatus.PARTIALLY_FILLED
                )
                order.status = (
                    OrderStatus.FILLED
                    if order.remaining_quantity == 0
                    else OrderStatus.PARTIALLY_FILLED
                )

                trade = Trade(
                    trade_id=f"T{self._next_trade_sequence:08d}",
                    symbol=order.symbol,
                    maker_order_id=maker.order_id,
                    taker_order_id=order.order_id,
                    price_ticks=maker.price_ticks,
                    quantity=fill_quantity,
                    taker_side=order.side,
                    sequence=self._next_trade_sequence,
                    timestamp=timestamp,
                )
                self._next_trade_sequence += 1
                trades.append(trade)
                self._trades.append(trade)

                if maker.remaining_quantity == 0:
                    resting_queue.popleft()
                    if not resting_queue:
                        del opposite_levels[best_price]

            if order.remaining_quantity > 0:
                if order.order_type is OrderType.MARKET:
                    # A market order has no price to rest at. Whatever the book could
                    # not fill is canceled instead of joining the book.
                    order.status = OrderStatus.CANCELED
                    order.updated_at = utc_now()
                else:
                    order.status = (
                        OrderStatus.PARTIALLY_FILLED
                        if order.filled_quantity > 0
                        else OrderStatus.OPEN
                    )
                    book.add(order)

            return SubmitResult(order=order.snapshot(), trades=tuple(trades))

    def cancel_order(self, order_id: str) -> CancelResult:
        """Cancel an active resting order; terminal and unknown IDs are no-ops."""
        with self._lock:
            order = self._orders.get(order_id)
            if order is None:
                return CancelResult(canceled=False, order=None, reason="unknown_order")
            if order.status not in ACTIVE_STATUSES:
                return CancelResult(
                    canceled=False,
                    order=order.snapshot(),
                    reason="order_not_active",
                )

            self._books[order.symbol].remove(order)
            order.status = OrderStatus.CANCELED
            order.updated_at = utc_now()
            return CancelResult(canceled=True, order=order.snapshot())

    def get_order(self, order_id: str) -> Order | None:
        """Return an immutable snapshot of an accepted order, if known."""
        with self._lock:
            order = self._orders.get(order_id)
            return order.snapshot() if order is not None else None

    def list_orders(self, symbol: str | None = None, active_only: bool = False) -> tuple[Order, ...]:
        """Return accepted orders in arrival order, optionally filtered."""
        with self._lock:
            return tuple(
                order.snapshot()
                for order in sorted(
                    self._orders.values(), key=lambda item: item.arrival_sequence
                )
                if (symbol is None or order.symbol == symbol)
                and (not active_only or order.status in ACTIVE_STATUSES)
            )

    def list_trades(self, symbol: str | None = None, limit: int = 100) -> tuple[Trade, ...]:
        """Return the most recent trades first."""
        with self._lock:
            trades = [
                trade
                for trade in reversed(self._trades)
                if symbol is None or trade.symbol == symbol
            ]
            return tuple(trades[:limit])

    def snapshot(self, symbol: str = "DEFAULT") -> BookSnapshot:
        """Return one symbol's aggregated book, best price first."""
        with self._lock:
            book = self._books.get(symbol, _SymbolBook())
            bids = tuple(
                self._price_level(price, queue)
                for price, queue in sorted(book.bids.items(), reverse=True)
            )
            asks = tuple(
                self._price_level(price, queue) for price, queue in sorted(book.asks.items())
            )
            return BookSnapshot(symbol=symbol, bids=bids, asks=asks)

    def metrics(self, symbol: str) -> dict[str, object]:
        """Return real counts and best prices for one symbol."""
        with self._lock:
            orders = [order for order in self._orders.values() if order.symbol == symbol]
            trades = [trade for trade in self._trades if trade.symbol == symbol]
            active = [order for order in orders if order.status in ACTIVE_STATUSES]
            book = self._books.get(symbol, _SymbolBook())
            last_trade = trades[-1] if trades else None
            return {
                "symbol": symbol,
                "submitted_orders": len(orders),
                "active_buy_orders": sum(order.side is Side.BUY for order in active),
                "active_sell_orders": sum(order.side is Side.SELL for order in active),
                "executed_trade_count": len(trades),
                "total_traded_quantity": sum(trade.quantity for trade in trades),
                "best_bid_ticks": max(book.bids) if book.bids else None,
                "best_ask_ticks": min(book.asks) if book.asks else None,
                "last_trade_price_ticks": last_trade.price_ticks if last_trade else None,
                "last_trade_at": last_trade.timestamp if last_trade else None,
            }

    def symbols(self) -> tuple[str, ...]:
        """Return configured symbols, or symbols that have seen orders."""
        with self._lock:
            if self._supported_symbols is not None:
                return tuple(sorted(self._supported_symbols))
            return tuple(sorted({order.symbol for order in self._orders.values()}))

    def clone(self) -> "MatchingEngine":
        """Copy all state for persistence-before-publish transactions."""
        with self._lock:
            clone = MatchingEngine(self._supported_symbols)
            clone._restore_state_unlocked(
                tuple(order.snapshot() for order in self._orders.values()), tuple(self._trades)
            )
            return clone

    def restore_state(self, orders: tuple[Order, ...], trades: tuple[Trade, ...]) -> None:
        """Rebuild history and active queues from persisted immutable records."""
        with self._lock:
            self._restore_state_unlocked(orders, trades)

    def _restore_state_unlocked(
        self, orders: tuple[Order, ...], trades: tuple[Trade, ...]
    ) -> None:
        self._books.clear()
        self._orders.clear()
        for order in sorted(orders, key=lambda item: item.arrival_sequence):
            if order.order_id in self._orders:
                raise ValueError(f"duplicate persisted order ID: {order.order_id}")
            book_order = _BookOrder.from_snapshot(order)
            self._orders[order.order_id] = book_order
            if book_order.status in ACTIVE_STATUSES:
                self._books.setdefault(book_order.symbol, _SymbolBook()).add(book_order)
        self._trades = sorted(trades, key=lambda item: item.sequence)
        self._next_order_sequence = max(
            (order.arrival_sequence for order in orders), default=0
        ) + 1
        self._next_trade_sequence = max((trade.sequence for trade in trades), default=0) + 1

    def reset(self) -> None:
        """Clear in-memory order and trade history."""
        with self._lock:
            self._books.clear()
            self._orders.clear()
            self._trades.clear()
            self._next_order_sequence = 1
            self._next_trade_sequence = 1

    @staticmethod
    def _validate_request(request: NewOrder) -> None:
        if not isinstance(request, NewOrder):
            raise TypeError("request must be a NewOrder")
        if not isinstance(request.order_id, str) or not request.order_id.strip():
            raise ValueError("order_id must be a non-empty string")
        if not isinstance(request.symbol, str) or not request.symbol.strip():
            raise ValueError("symbol must be a non-empty string")
        if not isinstance(request.side, Side):
            raise ValueError("side must be Side.BUY or Side.SELL")
        if not isinstance(request.order_type, OrderType):
            raise ValueError("order_type must be OrderType.LIMIT or OrderType.MARKET")
        if request.order_type is OrderType.MARKET:
            if type(request.price_ticks) is not int or request.price_ticks != 0:
                raise ValueError("market orders do not take a price (use price_ticks=0)")
        elif type(request.price_ticks) is not int or request.price_ticks <= 0:
            raise ValueError("price_ticks must be a positive integer")
        if type(request.quantity) is not int or request.quantity <= 0:
            raise ValueError("quantity must be a positive integer")

    def _validate_symbol(self, symbol: str) -> None:
        if self._supported_symbols is not None and symbol not in self._supported_symbols:
            raise ValueError(f"unsupported symbol: {symbol}")

    @staticmethod
    def _best_opposite_price(levels: dict[int, deque[_BookOrder]], side: Side) -> int:
        return min(levels) if side is Side.BUY else max(levels)

    @staticmethod
    def _crosses(order: _BookOrder, opposite_price: int) -> bool:
        if order.order_type is OrderType.MARKET:
            return True
        if order.side is Side.BUY:
            return opposite_price <= order.price_ticks
        return opposite_price >= order.price_ticks

    @staticmethod
    def _price_level(price_ticks: int, queue: deque[_BookOrder]) -> PriceLevel:
        orders = tuple(queue)
        return PriceLevel(
            price_ticks=price_ticks,
            total_quantity=sum(order.remaining_quantity for order in orders),
            order_ids=tuple(order.order_id for order in orders),
        )
