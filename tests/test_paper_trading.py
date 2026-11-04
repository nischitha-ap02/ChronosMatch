from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from app.paper_trading import PaperTradingError, PaperTradingService


class MemoryPaperRepository:
    def __init__(self):
        self.accounts = {}
        self.orders_by_id = {}
        self.orders_by_key = {}
        self.transactions_by_id = {}
        self.events = []

    def get_paper_account(self, user_id, currency):
        item = self.accounts.get((user_id, currency))
        return dict(item) if item else None

    def get_paper_order_by_idempotency(self, user_id, key):
        item = self.orders_by_key.get((user_id, key))
        return dict(item) if item else None

    def get_paper_order(self, user_id, order_id):
        item = self.orders_by_id.get(order_id)
        return dict(item) if item and item["user_id"] == user_id else None

    def list_paper_orders(self, user_id, limit=100):
        return [dict(item) for item in self.orders_by_id.values() if item["user_id"] == user_id][:limit]

    def list_paper_transactions(self, user_id, limit=100):
        return [dict(item) for item in self.transactions_by_id.values() if item["user_id"] == user_id][:limit]

    def list_open_paper_orders(self, user_id, currency, symbol):
        return [dict(item) for item in self.orders_by_id.values()
                if item["user_id"] == user_id and item["currency"] == currency
                and item["symbol"] == symbol and item["status"] == "OPEN"]

    def list_open_paper_account_orders(self, user_id, currency):
        return [dict(item) for item in self.orders_by_id.values()
                if item["user_id"] == user_id and item["currency"] == currency and item["status"] == "OPEN"]

    def list_paper_account_events(self, user_id, currency, limit=2000):
        return [deepcopy(event) for event in self.events if event["account"]["user_id"] == user_id and event["account"]["currency"] == currency][:limit]

    def commit_paper_operation(self, *, account, order=None, transaction=None, kind):
        self.accounts[(account["user_id"], account["currency"])] = dict(account)
        self.events.append({"account": deepcopy(account), "created_at": datetime.now(timezone.utc), "kind": kind, "sequence": len(self.events) + 1})
        if order:
            self.orders_by_id[order["order_id"]] = dict(order)
            self.orders_by_key[(order["user_id"], order["idempotency_key"])] = dict(order)
        if transaction:
            self.transactions_by_id[transaction["transaction_id"]] = dict(transaction)


def fresh():
    return datetime.now(timezone.utc)


def service(balance=100_000):
    return PaperTradingService(MemoryPaperRepository(), starting_balance_inr=balance, starting_balance_usd=100_000)


def test_account_created_once_and_currency_isolated():
    paper = service()
    inr = paper.get_account("u1", "INR")
    usd = paper.get_account("u1", "USD")
    assert inr["initial_balance"] == 100_000
    assert usd["currency"] == "USD"
    assert paper.get_account("u1", "INR")["version"] == 1


def test_market_long_open_mark_and_partial_close_realizes_pnl():
    paper = service()
    order = paper.submit_order(
        user_id="u1", symbol="RELIANCE", currency="INR", action="OPEN_LONG", quantity=2,
        order_type="MARKET", idempotency_key="client-order-key-0001", reference_price=100,
        source_timestamp=fresh(),
    )
    assert order["status"] == "FILLED"
    account = paper.get_account("u1", "INR")
    assert account["available_cash"] == 99_800
    position = account["positions"][0]
    paper.process_market_price("u1", "RELIANCE", "INR", 120, fresh())
    account = paper.get_account("u1", "INR")
    assert account["unrealized_pnl"] == 40
    close = paper.close_position(
        user_id="u1", position_id=position["position_id"], quantity=1,
        reference_price=110, source_timestamp=fresh(),
    )
    assert close["realized_pnl"] == 10
    account = paper.get_account("u1", "INR")
    assert account["realized_pnl"] == 10
    assert account["positions"][0]["quantity"] == 1
    assert account["available_cash"] == 99_910


def test_short_open_collateral_mark_and_partial_close():
    paper = service()
    paper.submit_order(
        user_id="u2", symbol="AAPL", currency="USD", action="OPEN_SHORT", quantity=5,
        order_type="MARKET", idempotency_key="client-order-key-0002", reference_price=100,
        source_timestamp=fresh(),
    )
    account = paper.get_account("u2", "USD")
    position = account["positions"][0]
    assert account["collateral"] == 750
    assert account["short_liability"] == 500
    assert account["total_equity"] == 100_000
    paper.process_market_price("u2", "AAPL", "USD", 80, fresh())
    assert paper.get_account("u2", "USD")["unrealized_pnl"] == 100
    close = paper.close_position(
        user_id="u2", position_id=position["position_id"], quantity=2,
        reference_price=80, source_timestamp=fresh(),
    )
    assert close["realized_pnl"] == 40
    account = paper.get_account("u2", "USD")
    assert account["positions"][0]["quantity"] == 3
    assert account["collateral"] == 450
    assert account["realized_pnl"] == 40


def test_limit_buy_reserves_cash_fills_at_limit_and_cancel_releases_reservation():
    paper = service()
    pending = paper.submit_order(
        user_id="u3", symbol="TCS", currency="INR", action="OPEN_LONG", quantity=5,
        order_type="LIMIT", limit_price=100, idempotency_key="client-order-key-0003",
    )
    assert pending["status"] == "OPEN"
    account = paper.get_account("u3", "INR")
    assert account["available_cash"] == 99_500
    assert account["reserved_cash"] == 500
    paper.process_market_price("u3", "TCS", "INR", 95, fresh())
    order = paper.orders("u3")[0]
    assert order["status"] == "FILLED"
    assert order["fill_price"] == 100
    account = paper.get_account("u3", "INR")
    assert account["reserved_cash"] == 0
    assert account["positions"][0]["quantity"] == 5
    assert account["positions"][0]["mark_price"] == 95

    second = paper.submit_order(
        user_id="u3", symbol="TCS", currency="INR", action="OPEN_LONG", quantity=2,
        order_type="LIMIT", limit_price=90, idempotency_key="client-order-key-0004",
    )
    assert second["status"] == "OPEN"
    paper.cancel_order("u3", second["order_id"])
    account = paper.get_account("u3", "INR")
    assert account["reserved_cash"] == 0
    assert account["available_cash"] == 99_500


def test_idempotency_returns_existing_order_without_double_debit():
    paper = service()
    first = paper.submit_order(
        user_id="u4", symbol="INFY", currency="INR", action="OPEN_LONG", quantity=1,
        order_type="MARKET", idempotency_key="client-order-key-0005", reference_price=100,
        source_timestamp=fresh(),
    )
    second = paper.submit_order(
        user_id="u4", symbol="INFY", currency="INR", action="OPEN_LONG", quantity=1,
        order_type="MARKET", idempotency_key="client-order-key-0005", reference_price=100,
        source_timestamp=fresh(),
    )
    assert first["order_id"] == second["order_id"]
    assert paper.get_account("u4", "INR")["available_cash"] == 99_900


def test_insufficient_funds_are_persisted_as_rejected_and_stale_market_quotes_block():
    paper = service(balance=100)
    rejected = paper.submit_order(
        user_id="u5", symbol="RELIANCE", currency="INR", action="OPEN_LONG", quantity=2,
        order_type="MARKET", idempotency_key="client-order-key-0006", reference_price=100,
        source_timestamp=fresh(),
    )
    assert rejected["status"] == "REJECTED"
    assert "Insufficient" in rejected["rejection_reason"]
    assert paper.get_account("u5", "INR")["available_cash"] == 100
    assert paper.orders("u5")[0]["status"] == "REJECTED"
    with pytest.raises(PaperTradingError, match="older than 24 hours"):
        paper.submit_order(
            user_id="u5", symbol="RELIANCE", currency="INR", action="OPEN_LONG", quantity=1,
            order_type="MARKET", idempotency_key="client-order-key-0007", reference_price=10,
            source_timestamp=fresh() - timedelta(days=2),
        )


def test_customer_scoped_cancel_and_close_quantity_checks():
    paper = service()
    pending = paper.submit_order(
        user_id="owner", symbol="AAPL", currency="USD", action="OPEN_LONG", quantity=1,
        order_type="LIMIT", limit_price=50, idempotency_key="client-order-key-0008",
    )
    with pytest.raises(PaperTradingError, match="not found"):
        paper.cancel_order("intruder", pending["order_id"])
    paper.process_market_price("owner", "AAPL", "USD", 50, fresh())
    position = paper.get_account("owner", "USD")["positions"][0]
    with pytest.raises(PaperTradingError, match="exceeds"):
        paper.close_position(
            user_id="owner", position_id=position["position_id"], quantity=2,
            reference_price=50, source_timestamp=fresh(),
        )


def test_limit_short_reserves_margin_and_fills_only_after_quote_crosses():
    paper = service()
    order = paper.submit_order(
        user_id="u6", symbol="AAPL", currency="USD", action="OPEN_SHORT", quantity=10,
        order_type="LIMIT", limit_price=50, idempotency_key="client-order-key-0009",
    )
    account = paper.get_account("u6", "USD")
    assert order["status"] == "OPEN"
    assert account["available_cash"] == 99_750
    assert account["reserved_cash"] == 250
    paper.process_market_price("u6", "AAPL", "USD", 49.99, fresh())
    assert paper.orders("u6")[0]["status"] == "OPEN"
    paper.process_market_price("u6", "AAPL", "USD", 52, fresh())
    filled = paper.orders("u6")[0]
    assert filled["status"] == "FILLED"
    assert filled["fill_price"] == 50
    account = paper.get_account("u6", "USD")
    assert account["reserved_cash"] == 0
    assert account["collateral"] == 750
    assert account["short_liability"] == 520  # marked to the observed quote of 52
    assert account["total_equity"] == 99_980


def test_idempotency_key_cannot_be_reused_for_a_different_order():
    paper = service()
    paper.submit_order(
        user_id="u7", symbol="INFY", currency="INR", action="OPEN_LONG", quantity=1,
        order_type="MARKET", idempotency_key="client-order-key-0010", reference_price=100,
        source_timestamp=fresh(),
    )
    with pytest.raises(PaperTradingError, match="different order"):
        paper.submit_order(
            user_id="u7", symbol="INFY", currency="INR", action="OPEN_LONG", quantity=2,
            order_type="MARKET", idempotency_key="client-order-key-0010", reference_price=100,
            source_timestamp=fresh(),
        )


def test_market_price_does_not_create_a_paper_account_by_itself():
    paper = service()
    paper.process_market_price("u8", "RELIANCE", "INR", 100, fresh())
    assert paper.repository.get_paper_account("u8", "INR") is None


def test_close_order_idempotency_prevents_a_second_close():
    paper = service()
    paper.submit_order(
        user_id="u9", symbol="RELIANCE", currency="INR", action="OPEN_LONG", quantity=2,
        order_type="MARKET", idempotency_key="client-order-key-0011", reference_price=100,
        source_timestamp=fresh(),
    )
    position = paper.get_account("u9", "INR")["positions"][0]
    first = paper.close_position(
        user_id="u9", position_id=position["position_id"], quantity=2,
        reference_price=110, source_timestamp=fresh(), idempotency_key="close-order-key-000001",
    )
    retry = paper.close_position(
        user_id="u9", position_id=position["position_id"], quantity=2,
        reference_price=111, source_timestamp=fresh(), idempotency_key="close-order-key-000001",
    )
    assert first["order_id"] == retry["order_id"]
    assert retry["realized_pnl"] == 20
    assert paper.get_account("u9", "INR")["positions"] == []


def test_limit_order_insufficient_reservation_is_persisted_as_rejected():
    paper = service(balance=100)
    rejected = paper.submit_order(
        user_id="u10", symbol="TCS", currency="INR", action="OPEN_LONG", quantity=2,
        order_type="LIMIT", limit_price=100, idempotency_key="client-order-key-0011",
    )
    assert rejected["status"] == "REJECTED"
    assert rejected["reserve_amount"] == 0
    account = paper.get_account("u10", "INR")
    assert account["available_cash"] == 100
    assert account["reserved_cash"] == 0


def test_market_short_insufficient_collateral_is_persisted_as_rejected():
    paper = PaperTradingService(
        MemoryPaperRepository(), starting_balance_inr=100, starting_balance_usd=50
    )
    rejected = paper.submit_order(
        user_id="u11", symbol="AAPL", currency="USD", action="OPEN_SHORT", quantity=2,
        order_type="MARKET", idempotency_key="client-order-key-0012", reference_price=100,
        source_timestamp=fresh(),
    )
    assert rejected["status"] == "REJECTED"
    assert "Insufficient" in rejected["rejection_reason"]
    account = paper.get_account("u11", "USD")
    assert account["positions"] == []
    assert account["collateral"] == 0


def test_portfolio_analytics_derive_from_account_snapshots_and_transactions():
    paper = service()
    paper.get_account("analytics-user", "INR")
    paper.submit_order(
        user_id="analytics-user", symbol="RELIANCE", currency="INR", action="OPEN_LONG", quantity=2,
        order_type="MARKET", idempotency_key="analytics-market-key-0001", reference_price=100,
        source_timestamp=fresh(),
    )
    paper.process_market_price("analytics-user", "RELIANCE", "INR", 115, fresh())
    position = paper.get_account("analytics-user", "INR")["positions"][0]
    paper.close_position(
        user_id="analytics-user", position_id=position["position_id"], quantity=1,
        reference_price=110, source_timestamp=fresh(), idempotency_key="analytics-close-key-0001",
    )
    result = paper.analytics("analytics-user", "INR")
    assert result["order_count"] == 2
    assert result["trade_count"] == 2
    assert result["account"]["realized_pnl"] == 10
    assert result["account"]["unrealized_pnl"] == 10
    assert result["equity_curve"]
    assert result["symbol_activity"][0]["symbol"] == "RELIANCE"
    assert result["daily_performance"]


def test_admin_reset_cancels_open_orders_and_preserves_initial_balance():
    paper = service(balance=5_000)
    pending = paper.submit_order(
        user_id="reset-user", symbol="TCS", currency="INR", action="OPEN_LONG", quantity=2,
        order_type="LIMIT", limit_price=100, idempotency_key="reset-limit-order-key-0001",
    )
    assert paper.get_account("reset-user", "INR")["reserved_cash"] == 200
    result = paper.reset_account("reset-user", "INR")
    assert result["available_cash"] == 5_000
    assert result["reserved_cash"] == 0
    assert result["positions"] == []
    assert result["reset_count"] == 1
    assert paper.orders("reset-user")[0]["status"] == "CANCELLED"
