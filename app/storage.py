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
        self._order_owners: dict[str, str] = {}

    def initialize(self) -> None:
        """Create indexes and recover the projections from the operation log."""
        with self._lock:
            self.orders.create_index([("symbol", ASCENDING), ("status", ASCENDING), ("arrival_sequence", ASCENDING)])
            self.orders.create_index([("owner_id", ASCENDING), ("arrival_sequence", DESCENDING)])
            self.trades.create_index([("symbol", ASCENDING), ("sequence", DESCENDING)])
            self.trades.create_index([("owner_ids", ASCENDING), ("sequence", DESCENDING)])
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

    def save_changes(
        self,
        orders: tuple[Order, ...],
        trades: tuple[Trade, ...],
        *,
        owner_id: str | None = None,
        owned_order_ids: tuple[str, ...] = (),
    ) -> None:
        """Commit one engine mutation through an atomic append-only record."""
        with self._lock:
            order_owners = dict(self._order_owners)
            if owner_id is not None:
                order_owners.update({order_id: owner_id for order_id in owned_order_ids})
            order_documents = []
            for order in orders:
                document = self._order_document(order)
                current_owner = order_owners.get(order.order_id)
                if current_owner is not None:
                    document["owner_id"] = current_owner
                order_documents.append(document)
            trade_documents = []
            for trade in trades:
                participants = {
                    order_owners[order_id]
                    for order_id in (trade.maker_order_id, trade.taker_order_id)
                    if order_id in order_owners
                }
                document = self._trade_document(trade)
                if participants:
                    document["owner_ids"] = sorted(participants)
                trade_documents.append(document)
            event = {
                "kind": "changes",
                "orders": order_documents,
                "trades": trade_documents,
            }
            self._append_event(event)
            self._order_owners = order_owners
            try:
                for document in event["orders"]:
                    self.orders.replace_one({"_id": document["_id"]}, document, upsert=True)
                for document in event["trades"]:
                    self.trades.replace_one({"_id": document["_id"]}, document, upsert=True)
            except PyMongoError:
                # The event record is the commit point. Replaying it at startup
                # repairs these derived collections without losing the order.
                logger.exception("Could not update MongoDB read projections; startup replay will repair them")

    def get_order_owner(self, order_id: str) -> str | None:
        return self._order_owners.get(order_id)

    def list_customer_orders(
        self,
        owner_id: str,
        symbol: str | None = None,
        status: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"owner_id": owner_id}
        if symbol is not None:
            query["symbol"] = symbol
        if status is not None:
            query["status"] = status
        return list(
            self.orders.find(query, {"_id": 0})
            .sort("arrival_sequence", DESCENDING)
            .limit(limit)
        )

    def list_customer_trades(
        self, owner_id: str, symbol: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"owner_ids": owner_id}
        if symbol is not None:
            query["symbol"] = symbol
        return list(
            self.trades.find(query, {"_id": 0, "owner_ids": 0})
            .sort("sequence", DESCENDING)
            .limit(limit)
        )

    def customer_summary(self, owner_id: str, symbol: str | None = None) -> dict[str, int]:
        order_query: dict[str, Any] = {"owner_id": owner_id}
        if symbol is not None:
            order_query["symbol"] = symbol
        statuses = ("open", "partially_filled", "filled", "canceled")
        counts = {
            value: self.orders.count_documents({**order_query, "status": value})
            for value in statuses
        }
        trade_query: dict[str, Any] = {"owner_ids": owner_id}
        if symbol is not None:
            trade_query["symbol"] = symbol
        total_traded_quantity = sum(
            int(document["quantity"])
            for document in self.trades.find(trade_query, {"_id": 0, "quantity": 1})
        )
        return {
            "order_count": sum(counts.values()),
            "open_orders": counts["open"],
            "partially_filled_orders": counts["partially_filled"],
            "filled_orders": counts["filled"],
            "canceled_orders": counts["canceled"],
            "trade_count": self.trades.count_documents(trade_query),
            "total_traded_quantity": total_traded_quantity,
        }

    def load_state(self) -> tuple[tuple[Order, ...], tuple[Trade, ...]]:
        """Load canonical engine state by replaying the recent change records."""
        orders_by_id, trades_by_id = self._load_snapshots()
        self._order_owners = {
            order_id: document["owner_id"]
            for order_id, document in orders_by_id.items()
            if document.get("owner_id") is not None
        }
        orders = tuple(
            self._order_from_document(document)
            for document in sorted(orders_by_id.values(), key=lambda item: item["arrival_sequence"])
        )
        trades = tuple(
            self._trade_from_document(document)
            for document in sorted(trades_by_id.values(), key=lambda item: item["sequence"])
        )
        return orders, trades

    def _load_snapshots(self) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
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
        return orders_by_id, trades_by_id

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
            self._order_owners.clear()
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
        order_documents, trade_documents = self._load_snapshots()
        self._order_owners = {
            order_id: document["owner_id"]
            for order_id, document in order_documents.items()
            if document.get("owner_id") is not None
        }
        self.orders.delete_many({})
        self.trades.delete_many({})
        if order_documents:
            self.orders.insert_many(list(order_documents.values()))
        if trade_documents:
            self.trades.insert_many(list(trade_documents.values()))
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
