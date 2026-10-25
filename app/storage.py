"""PyMongo persistence for simulator state, trades, and benchmarks.

Each order mutation is first written as one atomic MongoDB operation document.
The ``orders`` and ``trades`` collections are indexed projections of that log,
which lets the app recover cleanly on startup even on a standalone local server
that does not support multi-document transactions.
"""

import logging
from datetime import datetime, timezone
from threading import RLock
from typing import Any
from uuid import uuid4

from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument
from pymongo.collection import Collection
from pymongo.errors import PyMongoError

from .order import Order, OrderStatus, Side, Trade


logger = logging.getLogger(__name__)


class MongoRepository:
    """Persist canonical change records and rebuild MongoDB read collections."""

    def __init__(
        self,
        uri: str,
        database_name: str,
        client: MongoClient | None = None,
        server_selection_timeout_ms: int = 1_500,
    ) -> None:
        if database_name.lower() in {"admin", "config", "local"}:
            raise ValueError("system MongoDB databases cannot be used by ChronosMatch")
        self._owns_client = client is None
        self.client = client or MongoClient(
            uri,
            serverSelectionTimeoutMS=server_selection_timeout_ms,
            tz_aware=True,
        )
        self.database = self.client[database_name]
        self.orders: Collection = self.database["orders"]
        self.trades: Collection = self.database["trades"]
        self.benchmarks: Collection = self.database["benchmark_runs"]
        self.operations: Collection = self.database["operations"]
        self.users: Collection = self.database["users"]
        self.sessions: Collection = self.database["sessions"]
        self._lock = RLock()
        self._initialized = False

    def initialize(self) -> None:
        """Create indexes and recover the projections from the operation log."""
        with self._lock:
            self.orders.create_index([("symbol", ASCENDING), ("status", ASCENDING), ("arrival_sequence", ASCENDING)])
            self.trades.create_index([("symbol", ASCENDING), ("sequence", DESCENDING)])
            self.operations.create_index([("sequence", ASCENDING)], unique=True)
            self.benchmarks.create_index([("created_sequence", DESCENDING)])
            self.users.create_index([("email", ASCENDING)], unique=True)
            self.sessions.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)
            self._rebuild_projections()
            self._initialized = True

    def create_user(self, display_name: str, email: str, password_hash: str) -> dict[str, str]:
        user_id = uuid4().hex
        document = {
            "_id": user_id,
            "display_name": display_name,
            "email": email,
            "password_hash": password_hash,
            "created_at": datetime.now(timezone.utc),
        }
        self.users.insert_one(document)
        return {"user_id": user_id, "display_name": display_name, "email": email}

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        return self.users.find_one({"email": email})

    def create_session(self, user_id: str, token_hash: str, expires_at: datetime) -> None:
        self.sessions.insert_one(
            {"_id": token_hash, "user_id": user_id, "expires_at": expires_at}
        )

    def get_session_user(self, token_hash: str) -> dict[str, str] | None:
        now = datetime.now(timezone.utc)
        session = self.sessions.find_one(
            {"_id": token_hash, "expires_at": {"$gt": now}}
        )
        if session is None:
            return None
        user = self.users.find_one({"_id": session["user_id"]})
        if user is None:
            return None
        return {
            "user_id": user["_id"],
            "display_name": user["display_name"],
            "email": user["email"],
        }

    def delete_session(self, token_hash: str) -> None:
        self.sessions.delete_one({"_id": token_hash})

    def save_changes(self, orders: tuple[Order, ...], trades: tuple[Trade, ...]) -> None:
        """Commit one engine mutation through an atomic append-only record."""
        with self._lock:
            event = {
                "kind": "changes",
                "orders": [self._order_document(order) for order in orders],
                "trades": [self._trade_document(trade) for trade in trades],
            }
            self._append_event(event)
            try:
                for document in event["orders"]:
                    self.orders.replace_one({"_id": document["_id"]}, document, upsert=True)
                for document in event["trades"]:
                    self.trades.replace_one({"_id": document["_id"]}, document, upsert=True)
            except PyMongoError:
                # The event record is the commit point. Replaying it at startup
                # repairs these derived collections without losing the order.
                logger.exception("Could not update MongoDB read projections; startup replay will repair them")

    def load_state(self) -> tuple[tuple[Order, ...], tuple[Trade, ...]]:
        """Load canonical engine state by replaying the recent change records."""
        orders_by_id: dict[str, dict[str, Any]] = {}
        trades_by_id: dict[str, dict[str, Any]] = {}
        for event in self.operations.find().sort("sequence", ASCENDING):
            if event["kind"] == "reset":
                orders_by_id.clear()
                trades_by_id.clear()
                continue
            for document in event.get("orders", []):
                orders_by_id[document["order_id"]] = document
            for document in event.get("trades", []):
                trades_by_id[document["trade_id"]] = document

        orders = tuple(
            self._order_from_document(document)
            for document in sorted(orders_by_id.values(), key=lambda item: item["arrival_sequence"])
        )
        trades = tuple(
            self._trade_from_document(document)
            for document in sorted(trades_by_id.values(), key=lambda item: item["sequence"])
        )
        return orders, trades

    def save_benchmark(
        self,
        run_id: str,
        created_at: datetime,
        order_count: int,
        parser_iterations: int,
        results: dict[str, Any],
    ) -> None:
        with self._lock:
            self.benchmarks.insert_one(
                {
                    "_id": run_id,
                    "run_id": run_id,
                    "created_at": created_at,
                    "created_sequence": self._next_sequence(),
                    "order_count": order_count,
                    "parser_iterations": parser_iterations,
                    "results": results,
                }
            )

    def latest_benchmark(self) -> dict[str, Any] | None:
        reset_sequence = self._latest_reset_sequence()
        document = self.benchmarks.find_one(
            {"created_sequence": {"$gt": reset_sequence}},
            sort=[("created_sequence", DESCENDING)],
        )
        if document is None:
            return None
        return {
            "run_id": document["run_id"],
            "created_at": document["created_at"],
            "order_count": document["order_count"],
            "parser_iterations": document["parser_iterations"],
            "results": document["results"],
        }

    def reset(self) -> None:
        """Atomically mark a logical reset, then clear replayable projections."""
        with self._lock:
            sequence = self._append_event({"kind": "reset"})
            try:
                self.orders.delete_many({})
                self.trades.delete_many({})
                self.benchmarks.delete_many({"created_sequence": {"$lte": sequence}})
                self.operations.delete_many({"sequence": {"$lt": sequence}})
            except PyMongoError:
                # The reset event is durable; the next startup will apply it
                # and discard any stale projection documents.
                logger.exception("Could not finish MongoDB reset cleanup; startup replay will repair it")

    def check(self) -> bool:
        try:
            self.client.admin.command("ping")
            return True
        except PyMongoError:
            return False

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def _append_event(self, event: dict[str, Any]) -> int:
        operation_id = uuid4().hex
        sequence = self._next_sequence()
        document = {"_id": operation_id, "operation_id": operation_id, "sequence": sequence, **event}
        try:
            self.operations.insert_one(document)
        except PyMongoError:
            # A timeout can occur after MongoDB accepted an insert. Check its
            # idempotency key before deciding that the mutation did not commit.
            if self.operations.find_one({"_id": operation_id}) is None:
                raise
        return sequence

    def _next_sequence(self) -> int:
        counter = self.database["counters"].find_one_and_update(
            {"_id": "sequence"},
            {"$inc": {"value": 1}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return int(counter["value"])

    def _latest_reset_sequence(self) -> int:
        reset = self.operations.find_one({"kind": "reset"}, sort=[("sequence", DESCENDING)])
        return int(reset["sequence"]) if reset else 0

    def _rebuild_projections(self) -> None:
        orders, trades = self.load_state()
        self.orders.delete_many({})
        self.trades.delete_many({})
        if orders:
            self.orders.insert_many([self._order_document(order) for order in orders])
        if trades:
            self.trades.insert_many([self._trade_document(trade) for trade in trades])
        latest_reset = self._latest_reset_sequence()
        if latest_reset:
            self.operations.delete_many({"sequence": {"$lt": latest_reset}})
            self.benchmarks.delete_many({"created_sequence": {"$lte": latest_reset}})

    @staticmethod
    def _order_document(order: Order) -> dict[str, Any]:
        return {
            "_id": order.order_id,
            "order_id": order.order_id,
            "symbol": order.symbol,
            "side": order.side.value,
            "price_ticks": order.price_ticks,
            "original_quantity": order.original_quantity,
            "filled_quantity": order.filled_quantity,
            "remaining_quantity": order.remaining_quantity,
            "arrival_sequence": order.arrival_sequence,
            "status": order.status.value,
            "created_at": order.created_at,
            "updated_at": order.updated_at,
        }

    @staticmethod
    def _trade_document(trade: Trade) -> dict[str, Any]:
        return {
            "_id": trade.trade_id,
            "trade_id": trade.trade_id,
            "symbol": trade.symbol,
            "maker_order_id": trade.maker_order_id,
            "taker_order_id": trade.taker_order_id,
            "price_ticks": trade.price_ticks,
            "quantity": trade.quantity,
            "taker_side": trade.taker_side.value,
            "sequence": trade.sequence,
            "timestamp": trade.timestamp,
        }

    @staticmethod
    def _order_from_document(document: dict[str, Any]) -> Order:
        return Order(
            order_id=document["order_id"],
            symbol=document["symbol"],
            side=Side(document["side"]),
            price_ticks=document["price_ticks"],
            original_quantity=document["original_quantity"],
            filled_quantity=document["filled_quantity"],
            remaining_quantity=document["remaining_quantity"],
            arrival_sequence=document["arrival_sequence"],
            status=OrderStatus(document["status"]),
            created_at=document["created_at"],
            updated_at=document["updated_at"],
        )

    @staticmethod
    def _trade_from_document(document: dict[str, Any]) -> Trade:
        return Trade(
            trade_id=document["trade_id"],
            symbol=document["symbol"],
            maker_order_id=document["maker_order_id"],
            taker_order_id=document["taker_order_id"],
            price_ticks=document["price_ticks"],
            quantity=document["quantity"],
            taker_side=Side(document["taker_side"]),
            sequence=document["sequence"],
            timestamp=document["timestamp"],
        )
