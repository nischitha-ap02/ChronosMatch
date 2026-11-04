"""Virtual-money paper ledger, kept separate from the exchange matching engine.

Execution model:
- Market orders fill at the latest server-fetched provider quote.
- Limit orders are checked when a fresh quote is fetched and fill at their
  limit price once eligible (buy <= limit, short-sell >= limit).
- Short collateral is 150% of opening notional; sale proceeds are credited
  to cash and the full collateral amount is locked.
- No fees, dividends, borrow charges, exchange execution or broker behavior
  are simulated in this milestone.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from threading import RLock
from typing import Any
from uuid import uuid4


CENT = Decimal("0.01")
SHORT_COLLATERAL_RATE = Decimal("1.50")


class PaperTradingError(ValueError):
    """A paper order or account mutation is invalid."""


class PaperTradingService:
    def __init__(
        self,
        repository: Any,
        *,
        starting_balance_inr: float = 1_000_000,
        starting_balance_usd: float = 100_000,
    ) -> None:
        self.repository = repository
        self.starting_balances = {
            "INR": self._money(starting_balance_inr),
            "USD": self._money(starting_balance_usd),
        }
        if any(value <= 0 for value in self.starting_balances.values()):
            raise ValueError("Paper starting balances must be positive")
        self._lock = RLock()

    @staticmethod
    def _money(value: Any) -> Decimal:
        try:
            number = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise PaperTradingError("Price or amount must be a valid number") from exc
        if not number.is_finite():
            raise PaperTradingError("Price or amount must be finite")
        try:
            rounded = number.quantize(CENT, rounding=ROUND_HALF_UP)
        except InvalidOperation as exc:
            raise PaperTradingError("Price or amount is outside the supported range") from exc
        if abs(rounded) > Decimal("100000000000000000000"):
            raise PaperTradingError("Price or amount is outside the supported range")
        return rounded

    @staticmethod
    def _float(value: Decimal) -> float:
        return float(value.quantize(CENT, rounding=ROUND_HALF_UP))

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    def _account(self, user_id: str, currency: str) -> dict[str, Any]:
        if currency not in self.starting_balances:
            raise PaperTradingError("Currency must be INR or USD")
        account = self.repository.get_paper_account(user_id, currency)
        if account is None:
            balance = self.starting_balances[currency]
            now = self._now()
            account = {
                "account_id": f"{user_id}:{currency}",
                "user_id": user_id,
                "currency": currency,
                "account_type": "PAPER",
                "initial_balance": self._float(balance),
                "available_cash": self._float(balance),
                "reserved_cash": 0.0,
                "collateral": 0.0,
                "realized_pnl": 0.0,
                "positions": [],
                "version": 1,
                "created_at": now,
                "updated_at": now,
            }
            self.repository.commit_paper_operation(account=account, kind="account_created")
            account = self.repository.get_paper_account(user_id, currency) or account
        return account

    def get_account(self, user_id: str, currency: str) -> dict[str, Any]:
        with self._lock:
            return self._snapshot(self._account(user_id, currency))

    def _snapshot(self, account: dict[str, Any]) -> dict[str, Any]:
        available = self._money(account["available_cash"])
        reserved = self._money(account.get("reserved_cash", 0))
        collateral = self._money(account.get("collateral", 0))
        realized = self._money(account.get("realized_pnl", 0))
        long_value = Decimal("0.00")
        short_liability = Decimal("0.00")
        unrealized = Decimal("0.00")
        positions = []
        for raw in account.get("positions", []):
            position = deepcopy(raw)
            average = self._money(position["average_entry_price"])
            mark = self._money(position.get("mark_price", average))
            quantity = int(position["quantity"])
            if position["direction"] == "LONG":
                market_value = mark * quantity
                basis = self._money(position["cost_basis"])
                pnl = market_value - basis
                long_value += market_value
            else:
                market_value = mark * quantity
                liability = market_value
                collateral_value = self._money(position["collateral"])
                pnl = average * quantity - market_value
                short_liability += liability
                position["collateral"] = self._float(collateral_value)
            unrealized += pnl
            position.update({
                "mark_price": self._float(mark),
                "market_value": self._float(market_value),
                "unrealized_pnl": self._float(pnl),
                "mark_status": "last_provider_quote" if position.get("mark_at") else "entry_price_fallback",
            })
            positions.append(position)
        equity = available + reserved + collateral + long_value - short_liability
        return {
            "account_id": account["account_id"],
            "account_type": "PAPER",
            "currency": account["currency"],
            "initial_balance": account["initial_balance"],
            "available_cash": self._float(available),
            "reserved_cash": self._float(reserved),
            "collateral": self._float(collateral),
            "long_market_value": self._float(long_value),
            "short_liability": self._float(short_liability),
            "total_equity": self._float(equity),
            "realized_pnl": self._float(realized),
            "unrealized_pnl": self._float(unrealized),
            "total_pnl": self._float(realized + unrealized),
            "positions": positions,
            "version": account.get("version", 1),
            "created_at": account["created_at"],
            "updated_at": account["updated_at"],
            "reset_count": account.get("reset_count", 0),
            "execution_model": "Provider quote reference; simulated fills only",
        }

    def submit_order(
        self,
        *,
        user_id: str,
        symbol: str,
        currency: str,
        action: str,
        quantity: int,
        order_type: str,
        idempotency_key: str,
        reference_price: float | None = None,
        source_timestamp: datetime | None = None,
        limit_price: float | None = None,
    ) -> dict[str, Any]:
        if action not in {"OPEN_LONG", "OPEN_SHORT"}:
            raise PaperTradingError("Supported opening actions are OPEN_LONG and OPEN_SHORT")
        if order_type not in {"MARKET", "LIMIT"}:
            raise PaperTradingError("Order type must be MARKET or LIMIT")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0 or quantity > 1_000_000:
            raise PaperTradingError("Quantity must be a whole number between 1 and 1,000,000")
        if not isinstance(idempotency_key, str) or not 16 <= len(idempotency_key) <= 80:
            raise PaperTradingError("A unique idempotency key of 16 to 80 characters is required")
        if order_type == "LIMIT":
            if limit_price is None:
                raise PaperTradingError("Limit price is required for a limit order")
            price = self._money(limit_price)
            if price <= 0 or price > Decimal("1000000000000"):
                raise PaperTradingError("Limit price must be positive and no greater than 1,000,000,000,000")
        else:
            price = None
        with self._lock:
            prior = self.repository.get_paper_order_by_idempotency(user_id, idempotency_key)
            if prior is not None:
                same_request = (
                    prior.get("symbol") == symbol
                    and prior.get("action") == action
                    and prior.get("quantity") == quantity
                    and prior.get("order_type") == order_type
                    and prior.get("limit_price") == (self._float(price) if order_type == "LIMIT" else None)
                )
                if not same_request:
                    raise PaperTradingError("Idempotency key has already been used for a different order")
                return prior
            if order_type == "MARKET":
                if reference_price is None:
                    raise PaperTradingError("A current provider quote is required for a market order")
                price = self._money(reference_price)
                if price <= 0 or price > Decimal("1000000000000"):
                    raise PaperTradingError("Market reference price is outside the supported range")
                self._validate_quote_time(source_timestamp)
            account = self._account(user_id, currency)
            order_id = uuid4().hex
            now = self._now()
            notional = price * quantity
            if action == "OPEN_LONG":
                reserve = notional
            else:
                reserve = (notional * (SHORT_COLLATERAL_RATE - Decimal("1"))).quantize(CENT)
            available = self._money(account["available_cash"])
            order = {
                "order_id": order_id,
                "idempotency_key": idempotency_key,
                "user_id": user_id,
                "currency": currency,
                "symbol": symbol,
                "action": action,
                "order_type": order_type,
                "quantity": quantity,
                "limit_price": self._float(price) if order_type == "LIMIT" else None,
                "status": "OPEN",
                "filled_quantity": 0,
                "fill_price": None,
                "reserve_amount": 0.0,
                "created_at": now,
                "updated_at": now,
                "fill_policy": "Market: latest provider quote; limit: first eligible quote, filled at limit price",
            }
            if order_type == "LIMIT":
                if available < reserve:
                    return self._record_rejected_order(
                        account, order, "Insufficient available virtual cash for this order reservation"
                    )
                account["available_cash"] = self._float(available - reserve)
                account["reserved_cash"] = self._float(self._money(account.get("reserved_cash", 0)) + reserve)
                order["reserve_amount"] = self._float(reserve)
                fill_now = False
                if reference_price is not None:
                    self._validate_quote_time(source_timestamp)
                    observed = self._money(reference_price)
                    fill_now = (action == "OPEN_LONG" and observed <= price) or (action == "OPEN_SHORT" and observed >= price)
            else:
                fill_now = True
            transaction = None
            if fill_now:
                execution_price = self._money(reference_price) if order_type == "MARKET" else price
                try:
                    transaction = self._apply_open_fill(
                        account, order, execution_price, reserve if order_type == "LIMIT" else Decimal("0.00")
                    )
                except PaperTradingError as exc:
                    if not str(exc).startswith("Insufficient"):
                        raise
                    return self._record_rejected_order(account, order, str(exc))
                order.update({"status": "FILLED", "filled_quantity": quantity, "fill_price": self._float(execution_price), "reserve_amount": 0.0, "updated_at": self._now()})
            account["version"] = int(account.get("version", 1)) + 1
            account["updated_at"] = self._now()
            self.repository.commit_paper_operation(account=account, order=order, transaction=transaction, kind="order_submitted")
            return order

    def _record_rejected_order(
        self, account: dict[str, Any], order: dict[str, Any], reason: str
    ) -> dict[str, Any]:
        """Persist risk-check rejections so order history reflects the outcome."""
        order.update({
            "status": "REJECTED",
            "filled_quantity": 0,
            "fill_price": None,
            "reserve_amount": 0.0,
            "rejection_reason": reason,
            "updated_at": self._now(),
        })
        account["version"] = int(account.get("version", 1)) + 1
        account["updated_at"] = self._now()
        self.repository.commit_paper_operation(
            account=account, order=order, kind="order_rejected"
        )
        return order

    def _apply_open_fill(
        self,
        account: dict[str, Any],
        order: dict[str, Any],
        execution_price: Decimal,
        reserved_amount: Decimal,
    ) -> dict[str, Any]:
        quantity = int(order["quantity"])
        notional = execution_price * quantity
        positions = account.setdefault("positions", [])
        direction = "LONG" if order["action"] == "OPEN_LONG" else "SHORT"
        position = next((item for item in positions if item["symbol"] == order["symbol"] and item["direction"] == direction), None)
        if direction == "LONG":
            if order["order_type"] == "MARKET":
                available = self._money(account["available_cash"])
                if available < notional:
                    raise PaperTradingError("Insufficient available virtual cash for this long position")
                account["available_cash"] = self._float(available - notional)
            else:
                account["reserved_cash"] = self._float(self._money(account.get("reserved_cash", 0)) - reserved_amount)
            if position is None:
                position = {
                    "position_id": uuid4().hex, "symbol": order["symbol"], "currency": order["currency"],
                    "direction": direction, "quantity": quantity, "average_entry_price": self._float(execution_price),
                    "cost_basis": self._float(notional), "collateral": 0.0, "mark_price": self._float(execution_price),
                    "mark_at": self._now(), "opened_at": self._now(),
                }
                positions.append(position)
            else:
                old_qty = int(position["quantity"])
                old_basis = self._money(position["cost_basis"])
                new_basis = old_basis + notional
                position["quantity"] = old_qty + quantity
                position["cost_basis"] = self._float(new_basis)
                position["average_entry_price"] = self._float(new_basis / (old_qty + quantity))
                position["mark_price"] = self._float(execution_price)
                position["mark_at"] = self._now()
        else:
            collateral = (notional * SHORT_COLLATERAL_RATE).quantize(CENT)
            if order["order_type"] == "LIMIT":
                account["reserved_cash"] = self._float(self._money(account.get("reserved_cash", 0)) - reserved_amount)
                # Reservation represented the margin shortfall before the sale proceeds existed.
                account["available_cash"] = self._float(self._money(account["available_cash"]) + reserved_amount + notional - collateral)
            else:
                available = self._money(account["available_cash"])
                if available + notional < collateral:
                    raise PaperTradingError("Insufficient virtual equity for 150% short collateral")
                account["available_cash"] = self._float(available + notional - collateral)
            account["collateral"] = self._float(self._money(account.get("collateral", 0)) + collateral)
            if position is None:
                position = {
                    "position_id": uuid4().hex, "symbol": order["symbol"], "currency": order["currency"],
                    "direction": direction, "quantity": quantity, "average_entry_price": self._float(execution_price),
                    "cost_basis": 0.0, "collateral": self._float(collateral), "mark_price": self._float(execution_price),
                    "mark_at": self._now(), "opened_at": self._now(),
                }
                positions.append(position)
            else:
                old_qty = int(position["quantity"])
                old_notional = self._money(position["average_entry_price"]) * old_qty
                position["quantity"] = old_qty + quantity
                position["average_entry_price"] = self._float((old_notional + notional) / (old_qty + quantity))
                position["collateral"] = self._float(self._money(position["collateral"]) + collateral)
                position["mark_price"] = self._float(execution_price)
                position["mark_at"] = self._now()
        account["positions"] = positions
        return {
            "transaction_id": uuid4().hex,
            "user_id": order["user_id"], "currency": order["currency"], "symbol": order["symbol"],
            "position_id": position["position_id"], "order_id": order["order_id"],
            "action": order["action"], "quantity": quantity, "price": self._float(execution_price),
            "notional": self._float(notional), "realized_pnl": 0.0, "created_at": self._now(),
        }

    def process_market_price(self, user_id: str, symbol: str, currency: str, price: float, source_timestamp: datetime | None) -> None:
        observed = self._money(price)
        self._validate_quote_time(source_timestamp)
        with self._lock:
            account = self.repository.get_paper_account(user_id, currency)
            if account is None:
                return
            changed = False
            now = self._now()
            for position in account.get("positions", []):
                if position["symbol"] == symbol:
                    position["mark_price"] = self._float(observed)
                    position["mark_at"] = source_timestamp or now
                    changed = True
            pending = self.repository.list_open_paper_orders(user_id, currency, symbol)
            for order in pending:
                limit = self._money(order["limit_price"])
                eligible = (order["action"] == "OPEN_LONG" and observed <= limit) or (order["action"] == "OPEN_SHORT" and observed >= limit)
                if not eligible:
                    continue
                reserved = self._money(order["reserve_amount"])
                execution_price = limit
                self._apply_open_fill(account, order, execution_price, reserved)
                for position in account.get("positions", []):
                    if position["symbol"] == symbol and position["direction"] == ("LONG" if order["action"] == "OPEN_LONG" else "SHORT"):
                        position["mark_price"] = self._float(observed)
                        position["mark_at"] = source_timestamp or now
                order.update({"status": "FILLED", "filled_quantity": order["quantity"], "fill_price": self._float(execution_price), "reserve_amount": 0.0, "updated_at": now})
                account["version"] = int(account.get("version", 1)) + 1
                account["updated_at"] = now
                self.repository.commit_paper_operation(
                    account=account, order=order,
                    transaction={
                        "transaction_id": uuid4().hex, "user_id": user_id, "currency": currency,
                        "symbol": symbol, "position_id": next((p["position_id"] for p in account["positions"] if p["symbol"] == symbol and p["direction"] == ("LONG" if order["action"] == "OPEN_LONG" else "SHORT")), None),
                        "order_id": order["order_id"], "action": order["action"], "quantity": order["quantity"],
                        "price": self._float(execution_price), "notional": self._float(execution_price * int(order["quantity"])),
                        "realized_pnl": 0.0, "created_at": now,
                    }, kind="limit_order_filled",
                )
                changed = False  # each commit already persisted the account snapshot
            if changed:
                account["version"] = int(account.get("version", 1)) + 1
                account["updated_at"] = now
                self.repository.commit_paper_operation(account=account, kind="position_marked")

    def cancel_order(self, user_id: str, order_id: str) -> dict[str, Any]:
        with self._lock:
            order = self.repository.get_paper_order(user_id, order_id)
            if order is None:
                raise PaperTradingError("Paper order not found")
            if order["status"] != "OPEN":
                raise PaperTradingError("Only an open limit order can be cancelled")
            account = self._account(user_id, order["currency"])
            reserve = self._money(order.get("reserve_amount", 0))
            account["reserved_cash"] = self._float(self._money(account.get("reserved_cash", 0)) - reserve)
            account["available_cash"] = self._float(self._money(account["available_cash"]) + reserve)
            order.update({"status": "CANCELLED", "reserve_amount": 0.0, "updated_at": self._now()})
            account["version"] = int(account.get("version", 1)) + 1
            account["updated_at"] = self._now()
            self.repository.commit_paper_operation(account=account, order=order, kind="order_cancelled")
            return order

    def close_position(
        self, *, user_id: str, position_id: str, quantity: int, reference_price: float,
        source_timestamp: datetime | None, idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise PaperTradingError("Close quantity must be a positive whole number")
        price = self._money(reference_price)
        if price <= 0:
            raise PaperTradingError("A positive provider quote is required to close a position")
        self._validate_quote_time(source_timestamp)
        key = idempotency_key or f"close:{uuid4().hex}"
        if not 16 <= len(key) <= 80:
            raise PaperTradingError("A unique idempotency key of 16 to 80 characters is required")
        with self._lock:
            prior = self.repository.get_paper_order_by_idempotency(user_id, key)
            if prior is not None:
                if prior.get("position_id") != position_id or prior.get("quantity") != quantity or not str(prior.get("action", "")).startswith("CLOSE_"):
                    raise PaperTradingError("Idempotency key has already been used for a different close")
                return prior
            account = None
            # position IDs are user-scoped and may exist in only one currency sub-account
            for currency in ("INR", "USD"):
                candidate = self.repository.get_paper_account(user_id, currency)
                if candidate and any(p["position_id"] == position_id for p in candidate.get("positions", [])):
                    account = candidate
                    break
            if account is None:
                raise PaperTradingError("Open paper position not found")
            position = next(p for p in account["positions"] if p["position_id"] == position_id)
            if quantity > int(position["quantity"]):
                raise PaperTradingError("Close quantity exceeds the open position quantity")
            direction = position["direction"]
            old_qty = int(position["quantity"])
            now = self._now()
            if direction == "LONG":
                current_basis = self._money(position["cost_basis"])
                released_basis = (current_basis * Decimal(quantity) / Decimal(old_qty)).quantize(CENT, rounding=ROUND_HALF_UP)
                proceeds = price * quantity
                pnl = proceeds - released_basis
                account["available_cash"] = self._float(self._money(account["available_cash"]) + proceeds)
                position["cost_basis"] = self._float(current_basis - released_basis)
            else:
                held_collateral = self._money(position["collateral"])
                released_collateral = (held_collateral * Decimal(quantity) / Decimal(old_qty)).quantize(CENT, rounding=ROUND_HALF_UP)
                cover_cost = price * quantity
                pnl = self._money(position["average_entry_price"]) * quantity - cover_cost
                account["collateral"] = self._float(self._money(account.get("collateral", 0)) - released_collateral)
                account["available_cash"] = self._float(self._money(account["available_cash"]) + released_collateral - cover_cost)
                position["collateral"] = self._float(held_collateral - released_collateral)
            remaining = old_qty - quantity
            if remaining == 0:
                account["positions"] = [p for p in account["positions"] if p["position_id"] != position_id]
            else:
                position["quantity"] = remaining
                if direction == "LONG":
                    position["average_entry_price"] = self._float(self._money(position["cost_basis"]) / remaining)
                position["mark_price"] = self._float(price)
                position["mark_at"] = source_timestamp or now
            account["realized_pnl"] = self._float(self._money(account.get("realized_pnl", 0)) + pnl)
            account["version"] = int(account.get("version", 1)) + 1
            account["updated_at"] = now
            order = {
                "order_id": uuid4().hex, "idempotency_key": key, "position_id": position_id,
                "user_id": user_id, "currency": account["currency"], "symbol": position["symbol"],
                "action": "CLOSE_LONG" if direction == "LONG" else "CLOSE_SHORT", "order_type": "MARKET",
                "quantity": quantity, "limit_price": None, "status": "FILLED", "filled_quantity": quantity,
                "fill_price": self._float(price), "reserve_amount": 0.0, "created_at": now, "updated_at": now,
                "realized_pnl": self._float(pnl), "remaining_quantity": remaining,
                "fill_policy": "Close filled at latest provider quote; simulated only",
            }
            transaction = {
                "transaction_id": uuid4().hex, "user_id": user_id, "currency": account["currency"],
                "symbol": position["symbol"], "position_id": position_id, "order_id": order["order_id"],
                "action": order["action"], "quantity": quantity, "price": self._float(price),
                "notional": self._float(price * quantity), "realized_pnl": self._float(pnl), "created_at": now,
            }
            self.repository.commit_paper_operation(account=account, order=order, transaction=transaction, kind="position_closed")
            return {**order, "realized_pnl": self._float(pnl), "remaining_quantity": remaining}

    def _validate_quote_time(self, source_timestamp: datetime | None) -> None:
        if source_timestamp is None:
            raise PaperTradingError("Provider quote timestamp is required for simulated execution")
        stamp = source_timestamp.replace(tzinfo=timezone.utc) if source_timestamp.tzinfo is None else source_timestamp.astimezone(timezone.utc)
        age = (self._now() - stamp).total_seconds()
        if age < -60:
            raise PaperTradingError("Provider quote timestamp is in the future")
        if age > 24 * 60 * 60:
            raise PaperTradingError("Provider quote is older than 24 hours; execution is blocked as stale")

    def configure_starting_balances(self, *, inr: float, usd: float) -> dict[str, float]:
        """Change defaults for accounts created in the future; existing accounts are untouched."""
        values = {"INR": self._money(inr), "USD": self._money(usd)}
        if any(value <= 0 or value > Decimal("1000000000000000") for value in values.values()):
            raise PaperTradingError("Starting balances must be positive and within the supported range")
        with self._lock:
            self.starting_balances = values
            return {currency: self._float(value) for currency, value in values.items()}

    def reset_account(self, user_id: str, currency: str) -> dict[str, Any]:
        """Reset the current account to its original starting balance, retaining the event history."""
        if currency not in self.starting_balances:
            raise PaperTradingError("Currency must be INR or USD")
        with self._lock:
            account = self.repository.get_paper_account(user_id, currency)
            if account is None:
                raise PaperTradingError("Paper account not found")
            initial = self._money(account["initial_balance"])
            now = self._now()
            account.update({
                "available_cash": self._float(initial),
                "reserved_cash": 0.0,
                "collateral": 0.0,
                "realized_pnl": 0.0,
                "positions": [],
                "reset_count": int(account.get("reset_count", 0)) + 1,
                "last_reset_at": now,
                "version": int(account.get("version", 1)) + 1,
                "updated_at": now,
            })
            pending = self.repository.list_open_paper_account_orders(user_id, currency)
            for order in pending:
                order.update({
                    "status": "CANCELLED", "reserve_amount": 0.0,
                    "cancel_reason": "Administrator reset of paper account",
                    "updated_at": now,
                })
                self.repository.commit_paper_operation(
                    account=account, order=order, kind="admin_reset_order_cancelled"
                )
            self.repository.commit_paper_operation(account=account, kind="admin_account_reset")
            return self._snapshot(account)

    def analytics(self, user_id: str, currency: str) -> dict[str, Any]:
        """Calculate portfolio analytics only from persisted account, order and transaction data."""
        with self._lock:
            account = self._account(user_id, currency)
            snapshot = self._snapshot(account)
            orders = self.repository.list_paper_orders(user_id, limit=5000)
            transactions = self.repository.list_paper_transactions(user_id, limit=5000)
            orders = [item for item in orders if item.get("currency") == currency]
            transactions = [item for item in transactions if item.get("currency") == currency]
            status_counts: dict[str, int] = {}
            for order in orders:
                status = str(order.get("status", "UNKNOWN"))
                status_counts[status] = status_counts.get(status, 0) + 1

            by_symbol: dict[str, dict[str, float | int]] = {}
            realized_by_day: dict[str, float] = {}
            activity_by_day: dict[str, int] = {}
            total_notional = Decimal("0.00")
            for transaction in transactions:
                symbol = str(transaction.get("symbol", "UNKNOWN"))
                stats = by_symbol.setdefault(symbol, {"symbol": symbol, "trade_count": 0, "quantity": 0, "notional": 0.0, "realized_pnl": 0.0})
                stats["trade_count"] += 1
                stats["quantity"] += int(transaction.get("quantity", 0))
                notional = self._money(transaction.get("notional", 0))
                total_notional += notional
                stats["notional"] = self._float(self._money(stats["notional"]) + notional)
                realized = self._money(transaction.get("realized_pnl", 0))
                stats["realized_pnl"] = self._float(self._money(stats["realized_pnl"]) + realized)
                stamp = transaction.get("created_at") or self._now()
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
                day = stamp.astimezone(timezone.utc).date().isoformat()
                realized_by_day[day] = self._float(self._money(realized_by_day.get(day, 0)) + realized)
                activity_by_day[day] = activity_by_day.get(day, 0) + 1

            events = self.repository.list_paper_account_events(user_id, currency, limit=2000)
            equity_curve: list[dict[str, Any]] = []
            daily_equity: dict[str, float] = {}
            monthly_equity: dict[str, float] = {}
            for event in events:
                event_account = event.get("account")
                stamp = event.get("created_at")
                if not event_account or stamp is None:
                    continue
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
                point = self._snapshot(event_account)
                iso = stamp.astimezone(timezone.utc).isoformat()
                equity = point["total_equity"]
                equity_curve.append({"timestamp": iso, "equity": equity, "kind": event.get("kind", "update")})
                day = stamp.astimezone(timezone.utc).date().isoformat()
                month = day[:7]
                daily_equity[day] = equity
                monthly_equity[month] = equity

            # Keep chart payload modest while retaining the latest point and the first observation.
            if len(equity_curve) > 250:
                stride = max(1, (len(equity_curve) - 1) // 249)
                equity_curve = equity_curve[::stride][:249] + [equity_curve[-1]]
            daily_rows = []
            prior_equity = None
            for day, equity in sorted(daily_equity.items()):
                change = 0.0 if prior_equity is None else self._float(self._money(equity) - self._money(prior_equity))
                daily_rows.append({"date": day, "equity": equity, "change": change, "realized_pnl": realized_by_day.get(day, 0.0), "trade_count": activity_by_day.get(day, 0)})
                prior_equity = equity
            monthly_rows = []
            prior_equity = None
            for month, equity in sorted(monthly_equity.items()):
                change = 0.0 if prior_equity is None else self._float(self._money(equity) - self._money(prior_equity))
                monthly_rows.append({"month": month, "equity": equity, "change": change})
                prior_equity = equity

            long_value = sum((Decimal(str(item["market_value"])) for item in snapshot["positions"] if item["direction"] == "LONG"), Decimal("0.00"))
            short_value = sum((Decimal(str(item["market_value"])) for item in snapshot["positions"] if item["direction"] == "SHORT"), Decimal("0.00"))
            initial = self._money(snapshot["initial_balance"])
            total_return = Decimal("0.00") if initial == 0 else (self._money(snapshot["total_pnl"]) / initial * Decimal("100"))
            return {
                "currency": currency,
                "account": snapshot,
                "return_percent": float(total_return.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "order_status_distribution": status_counts,
                "order_count": len(orders),
                "trade_count": len(transactions),
                "traded_notional": self._float(total_notional),
                "long_market_value": self._float(long_value),
                "short_market_value": self._float(short_value),
                "direction_distribution": {"LONG": self._float(long_value), "SHORT": self._float(short_value)},
                "asset_allocation": sorted(
                    [{"symbol": item["symbol"], "direction": item["direction"], "market_value": item["market_value"]} for item in snapshot["positions"]],
                    key=lambda item: item["market_value"], reverse=True,
                ),
                "symbol_activity": sorted(by_symbol.values(), key=lambda item: item["notional"], reverse=True),
                "equity_curve": equity_curve,
                "daily_performance": daily_rows,
                "monthly_performance": monthly_rows,
                "recent_orders": orders[:20],
                "recent_transactions": transactions[:20],
                "history_note": "Equity curve contains persisted account snapshots; unrealized P&L reflects the last provider quote received for each open position.",
            }

    def orders(self, user_id: str, limit: int = 100) -> list[dict[str, Any]]:
        return self.repository.list_paper_orders(user_id, limit=limit)

    def transactions(self, user_id: str, limit: int = 100) -> list[dict[str, Any]]:
        return self.repository.list_paper_transactions(user_id, limit=limit)
