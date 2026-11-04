"""Application services that coordinate engine state and MongoDB persistence."""

from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4

from .benchmark import run_benchmarks
from .engine import MatchingEngine
from .order import CancelResult, NewOrder, Order, OrderType, Side, SubmitResult, Trade
from .storage import MongoRepository


class SimulatorService:
    """Serialize in-process writes and publish only after MongoDB commits an event."""

    def __init__(self, database: MongoRepository, supported_symbols: set[str]) -> None:
        self.database = database
        self.supported_symbols = frozenset(supported_symbols)
        if not self.supported_symbols:
            raise ValueError("at least one supported symbol is required")
        self._lock = RLock()
        self._engine = MatchingEngine(self.supported_symbols)
        self.database.initialize()
        orders, trades = self.database.load_state()
        self._engine.restore_state(orders, trades)

    def submit_order(self, request: NewOrder, owner_id: str | None = None) -> SubmitResult:
        with self._lock:
            candidate = self._engine.clone()
            result = candidate.submit_order(request)
            self._persist_engine_changes(candidate, result.order.order_id, result.trades, owner_id)
            self._engine = candidate
            return result

    def place_order(
        self,
        symbol: str,
        side: Side,
        price_ticks: int | None,
        quantity: int,
        owner_id: str | None = None,
        order_type: OrderType = OrderType.LIMIT,
    ) -> SubmitResult:
        request = NewOrder(
            order_id=f"O-{uuid4().hex}",
            symbol=symbol,
            side=side,
            price_ticks=0 if order_type is OrderType.MARKET else price_ticks,
            quantity=quantity,
            order_type=order_type,
        )
        return self.submit_order(request, owner_id=owner_id)

    def cancel_order(
        self,
        order_id: str,
        expected_symbol: str | None = None,
        owner_id: str | None = None,
    ) -> CancelResult:
        with self._lock:
            current = self._engine.get_order(order_id)
            if owner_id is not None and self.database.get_order_owner(order_id) != owner_id:
                reason = "unknown_order" if current is None else "not_owner"
                return CancelResult(False, current, reason)
            if current is not None and expected_symbol is not None:
                if current.symbol != expected_symbol:
                    return CancelResult(False, current, "symbol_mismatch")

            candidate = self._engine.clone()
            result = candidate.cancel_order(order_id)
            if result.canceled and result.order is not None:
                self.database.save_changes((result.order,), ())
                self._engine = candidate
            return result

    def get_order(self, order_id: str) -> Order | None:
        return self._engine.get_order(order_id)

    def list_orders(self, symbol: str | None = None, active_only: bool = False) -> tuple[Order, ...]:
        return self._engine.list_orders(symbol=symbol, active_only=active_only)

    def list_trades(self, symbol: str | None = None, limit: int = 100) -> tuple[Trade, ...]:
        return self._engine.list_trades(symbol=symbol, limit=limit)

    def book(self, symbol: str):
        return self._engine.snapshot(symbol)

    def metrics(self, symbol: str) -> dict[str, object]:
        return self._engine.metrics(symbol)

    def load_demo_data(self, symbol: str, owner_id: str | None = None) -> dict[str, object]:
        """Add three real synthetic orders, producing two trades and resting depth."""
        with self._lock:
            candidate = self._engine.clone()
            touched_ids: set[str] = set()
            new_trades: list[Trade] = []
            requests = (
                NewOrder(f"DEMO-{uuid4().hex}", Side.SELL, 10_100, 10, symbol),
                NewOrder(f"DEMO-{uuid4().hex}", Side.SELL, 10_125, 5, symbol),
                NewOrder(f"DEMO-{uuid4().hex}", Side.BUY, 10_125, 12, symbol),
            )
            for request in requests:
                result = candidate.submit_order(request)
                touched_ids.add(result.order.order_id)
                new_trades.extend(result.trades)
                touched_ids.update(trade.maker_order_id for trade in result.trades)
            changed_orders = tuple(
                order
                for order_id in touched_ids
                if (order := candidate.get_order(order_id)) is not None
            )
            self.database.save_changes(
                changed_orders,
                tuple(new_trades),
                owner_id=owner_id,
                owned_order_ids=tuple(request.order_id for request in requests) if owner_id else (),
            )
            self._engine = candidate
            return {
                "submitted_order_ids": [request.order_id for request in requests],
                "new_trade_ids": [trade.trade_id for trade in new_trades],
                "book": candidate.snapshot(symbol),
            }

    def reset(self) -> None:
        """Clear persistent state first, then replace the in-memory engine."""
        with self._lock:
            self.database.reset()
            self._engine = MatchingEngine(self.supported_symbols)

    def run_benchmark(self, order_count: int, parser_iterations: int) -> dict[str, object]:
        result = run_benchmarks(order_count, parser_iterations)
        run_id = f"B-{uuid4().hex}"
        created_at = datetime.now(timezone.utc)
        self.database.save_benchmark(
            run_id=run_id,
            created_at=created_at,
            order_count=order_count,
            parser_iterations=parser_iterations,
            results=result,
        )
        return {
            "run_id": run_id,
            "created_at": created_at,
            "order_count": order_count,
            "parser_iterations": parser_iterations,
            "results": result,
        }

    def latest_benchmark(self) -> dict[str, object] | None:
        return self.database.latest_benchmark()

    def _persist_engine_changes(
        self,
        candidate: MatchingEngine,
        taker_order_id: str,
        new_trades: tuple[Trade, ...],
        owner_id: str | None,
    ) -> None:
        affected_ids = {taker_order_id}
        affected_ids.update(trade.maker_order_id for trade in new_trades)
        changed_orders = tuple(
            order
            for order_id in affected_ids
            if (order := candidate.get_order(order_id)) is not None
        )
        self.database.save_changes(
            changed_orders,
            new_trades,
            owner_id=owner_id,
            owned_order_ids=(taker_order_id,) if owner_id is not None else (),
        )
