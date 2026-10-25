"""Deterministic synchronous price-time priority matching engine."""

from collections import deque
from dataclasses import dataclass, field

from .order import (
    BookSnapshot,
    CancelResult,
    NewOrder,
    Order,
    OrderStatus,
    PriceLevel,
    Side,
    SubmitResult,
    Trade,
)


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

    @property
    def remaining_quantity(self) -> int:
        return self.original_quantity - self.filled_quantity

    @classmethod
    def from_request(cls, request: NewOrder, arrival_sequence: int) -> "_BookOrder":
        return cls(
            order_id=request.order_id,
            symbol=request.symbol,
            side=request.side,
            price_ticks=request.price_ticks,
            original_quantity=request.quantity,
            filled_quantity=0,
            arrival_sequence=arrival_sequence,
            status=OrderStatus.OPEN,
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
    """Match limit orders independently for each symbol, entirely in memory."""

    def __init__(self) -> None:
        self._books: dict[str, _SymbolBook] = {}
        self._orders: dict[str, _BookOrder] = {}
        self._next_order_sequence = 1
        self._next_trade_sequence = 1

    def submit_order(self, request: NewOrder) -> SubmitResult:
        """Validate, accept, and match a limit order against its symbol's book.

        Trades execute at the resting maker order's price. Any unmatched
        quantity is added to the incoming order's side of the book.
        """
        self._validate_request(request)
        if request.order_id in self._orders:
            raise ValueError(f"order_id {request.order_id!r} has already been used")

        book = self._books.setdefault(request.symbol, _SymbolBook())
        order = _BookOrder.from_request(request, self._next_order_sequence)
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
            maker.filled_quantity += fill_quantity
            order.filled_quantity += fill_quantity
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

            trades.append(
                Trade(
                    trade_id=f"T{self._next_trade_sequence:08d}",
                    symbol=order.symbol,
                    maker_order_id=maker.order_id,
                    taker_order_id=order.order_id,
                    price_ticks=maker.price_ticks,
                    quantity=fill_quantity,
                    taker_side=order.side,
                    sequence=self._next_trade_sequence,
                )
            )
            self._next_trade_sequence += 1

            if maker.remaining_quantity == 0:
                resting_queue.popleft()
                if not resting_queue:
                    del opposite_levels[best_price]

        if order.remaining_quantity > 0:
            order.status = (
                OrderStatus.PARTIALLY_FILLED
                if order.filled_quantity > 0
                else OrderStatus.OPEN
            )
            book.add(order)

        return SubmitResult(order=order.snapshot(), trades=tuple(trades))

    def cancel_order(self, order_id: str) -> CancelResult:
        """Cancel an active resting order; terminal and unknown IDs are no-ops."""
        order = self._orders.get(order_id)
        if order is None:
            return CancelResult(canceled=False, order=None, reason="unknown_order")
        if order.status not in (OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED):
            return CancelResult(
                canceled=False,
                order=order.snapshot(),
                reason="order_not_active",
            )

        self._books[order.symbol].remove(order)
        order.status = OrderStatus.CANCELED
        return CancelResult(canceled=True, order=order.snapshot())

    def get_order(self, order_id: str) -> Order | None:
        """Return an immutable snapshot of an accepted order, if known."""
        order = self._orders.get(order_id)
        return order.snapshot() if order is not None else None

    def snapshot(self, symbol: str = "DEFAULT") -> BookSnapshot:
        """Return one symbol's aggregated book, best price first."""
        book = self._books.get(symbol, _SymbolBook())
        bids = tuple(
            self._price_level(price, queue)
            for price, queue in sorted(book.bids.items(), reverse=True)
        )
        asks = tuple(
            self._price_level(price, queue) for price, queue in sorted(book.asks.items())
        )
        return BookSnapshot(symbol=symbol, bids=bids, asks=asks)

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
        if type(request.price_ticks) is not int or request.price_ticks <= 0:
            raise ValueError("price_ticks must be a positive integer")
        if type(request.quantity) is not int or request.quantity <= 0:
            raise ValueError("quantity must be a positive integer")

    @staticmethod
    def _best_opposite_price(levels: dict[int, deque[_BookOrder]], side: Side) -> int:
        return min(levels) if side is Side.BUY else max(levels)

    @staticmethod
    def _crosses(order: _BookOrder, opposite_price: int) -> bool:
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
