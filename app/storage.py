"""PyMongo persistence for simulator state, trades, and benchmarks.

Each order mutation is first written as one atomic MongoDB operation document.
The ``orders`` and ``trades`` collections are indexed projections of that log,
which lets the app recover cleanly on startup even on a standalone local server
that does not support multi-document transactions.
"""

import logging
import re
from datetime import date, datetime, timedelta, timezone
from threading import RLock
from typing import Any
from uuid import uuid4

from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument
from pymongo.collection import Collection
from pymongo.errors import PyMongoError

from .order import Order, OrderStatus, OrderType, Side, Trade


logger = logging.getLogger(__name__)


class InitialAdminAlreadyProvisioned(Exception):
    """Raised when the one-time local administrator setup has already run."""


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
        self.admin_audit: Collection = self.database["admin_audit"]
        self.admin_datasets: Collection = self.database["admin_datasets"]
        self.paper_accounts: Collection = self.database["paper_accounts"]
        self.paper_orders: Collection = self.database["paper_orders"]
        self.paper_transactions: Collection = self.database["paper_transactions"]
        self.paper_operations: Collection = self.database["paper_operations"]
        self.watchlists: Collection = self.database["watchlists"]
        self.application_settings: Collection = self.database["application_settings"]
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
            self.users.create_index([("admin_slot", ASCENDING)], unique=True, sparse=True)
            self.sessions.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)
            self.admin_audit.create_index([("created_at", DESCENDING)])
            self.admin_audit.create_index([("actor_id", ASCENDING), ("created_at", DESCENDING)])
            self.admin_audit.create_index([("target_id", ASCENDING), ("created_at", DESCENDING)])
            self.admin_datasets.create_index([("created_at", DESCENDING)])
            self.paper_operations.create_index([("sequence", ASCENDING)], unique=True)
            self.paper_operations.create_index([("account.user_id", ASCENDING), ("account.currency", ASCENDING), ("sequence", DESCENDING)])
            self.paper_operations.create_index([("order.user_id", ASCENDING), ("order.idempotency_key", ASCENDING)])
            self.paper_accounts.create_index([("user_id", ASCENDING), ("currency", ASCENDING)], unique=True)
            self.paper_orders.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
            self.paper_orders.create_index([("user_id", ASCENDING), ("idempotency_key", ASCENDING)], unique=True)
            self.paper_orders.create_index([("user_id", ASCENDING), ("status", ASCENDING)])
            self.paper_transactions.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
            self.paper_transactions.create_index([("position_id", ASCENDING), ("created_at", DESCENDING)])
            self.watchlists.create_index([("user_id", ASCENDING)], unique=True)
            self.application_settings.create_index([("key", ASCENDING)], unique=True)
            self._rebuild_projections()
            self._rebuild_paper_projections()
            self._initialized = True

    def create_user(self, display_name: str, email: str, password_hash: str) -> dict[str, Any]:
        """Create a customer; public registration never chooses a role."""
        return self._insert_user(display_name, email, password_hash, "CUSTOMER")

    def provision_initial_admin(
        self, display_name: str, email: str, password_hash: str
    ) -> dict[str, Any]:
        """Create the single bootstrap administrator with a race-safe unique slot."""
        with self._lock:
            self.users.create_index([("email", ASCENDING)], unique=True)
            self.users.create_index([("admin_slot", ASCENDING)], unique=True, sparse=True)
            if self.users.count_documents({"role": "ADMIN"}):
                raise InitialAdminAlreadyProvisioned("An administrator is already provisioned")
            return self._insert_user(
                display_name,
                email,
                password_hash,
                "ADMIN",
                admin_slot="initial",
            )

    def _insert_user(
        self,
        display_name: str,
        email: str,
        password_hash: str,
        role: str,
        admin_slot: str | None = None,
    ) -> dict[str, Any]:
        user_id = uuid4().hex
        document = {
            "_id": user_id,
            "display_name": display_name,
            "email": email,
            "password_hash": password_hash,
            "role": role,
            "status": "ACTIVE",
            "created_at": datetime.now(timezone.utc),
        }
        if admin_slot is not None:
            document["admin_slot"] = admin_slot
        self.users.insert_one(document)
        return {
            "user_id": user_id,
            "display_name": display_name,
            "email": email,
            "role": role,
            "created_at": document["created_at"],
        }

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        return self.users.find_one({"email": email})

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        return self.users.find_one({"_id": user_id})

    def create_session(self, user_id: str, token_hash: str, expires_at: datetime) -> None:
        self.sessions.insert_one(
            {"_id": token_hash, "user_id": user_id, "expires_at": expires_at}
        )

    def get_session_user(self, token_hash: str) -> dict[str, Any] | None:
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
            "role": user.get("role", "CUSTOMER"),
            "status": user.get("status", "ACTIVE"),
            "created_at": user.get("created_at"),
        }

    def set_customer_status(self, customer_id: str, status: str) -> dict[str, Any] | None:
        """Suspend or re-activate one customer. Suspending also ends their sessions.

        Returns the updated account, or None when no such customer exists. Administrator
        accounts are never touched by this method.
        """
        if status not in {"ACTIVE", "SUSPENDED"}:
            raise ValueError("status must be ACTIVE or SUSPENDED")
        with self._lock:
            document = self.users.find_one_and_update(
                {
                    "_id": customer_id,
                    "$or": [{"role": "CUSTOMER"}, {"role": {"$exists": False}}],
                },
                {"$set": {"status": status}},
                return_document=ReturnDocument.AFTER,
                projection={"password_hash": 0, "admin_slot": 0},
            )
            if document is None:
                return None
            if status == "SUSPENDED":
                self.sessions.delete_many({"user_id": customer_id})
        document["user_id"] = document.pop("_id")
        document["role"] = document.get("role", "CUSTOMER")
        document["status"] = document.get("status", "ACTIVE")
        return document

    def update_customer_profile(
        self, user_id: str, updates: dict[str, str]
    ) -> dict[str, Any] | None:
        """Update only customer display name/email using identity from the session."""
        if not updates or set(updates) - {"display_name", "email"}:
            raise ValueError("Only display_name and email can be updated")
        with self._lock:
            document = self.users.find_one_and_update(
                {
                    "_id": user_id,
                    "$or": [
                        {"role": "CUSTOMER"},
                        {"role": {"$exists": False}},
                    ],
                },
                {"$set": updates},
                return_document=ReturnDocument.AFTER,
                projection={"password_hash": 0, "admin_slot": 0},
            )
        if document is None:
            return None
        return {
            "user_id": document["_id"],
            "display_name": document["display_name"],
            "email": document["email"],
            "role": document.get("role", "CUSTOMER"),
            "created_at": document.get("created_at"),
        }

    def update_password_hash(self, user_id: str, password_hash: str) -> None:
        self.users.update_one({"_id": user_id}, {"$set": {"password_hash": password_hash}})

    def admin_summary(self) -> dict[str, int]:
        customer_query = {
            "$or": [
                {"role": "CUSTOMER"},
                {"role": {"$exists": False}},
            ]
        }
        return {
            "customer_accounts": self.users.count_documents(customer_query),
            "suspended_customers": self.users.count_documents(
                {"$and": [customer_query, {"status": "SUSPENDED"}]}
            ),
            "admin_accounts": self.users.count_documents({"role": "ADMIN"}),
            "total_orders": self.orders.count_documents({}),
            "active_orders": self.orders.count_documents(
                {"status": {"$in": ["open", "partially_filled"]}}
            ),
            "filled_orders": self.orders.count_documents({"status": "filled"}),
            "canceled_orders": self.orders.count_documents({"status": "canceled"}),
            "total_trades": self.trades.count_documents({}),
        }

    @staticmethod
    def _page_result(items: list[dict[str, Any]], total: int, page: int, page_size: int) -> dict[str, Any]:
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    def admin_list_customers(
        self, search: str | None, activity: str | None, page: int, page_size: int
    ) -> dict[str, Any]:
        customer_roles: dict[str, Any] = {
            "$or": [{"role": "CUSTOMER"}, {"role": {"$exists": False}}]
        }
        clauses: list[dict[str, Any]] = [customer_roles]
        if search:
            clauses.append({"$or": [
                {"display_name": {"$regex": re.escape(search), "$options": "i"}},
                {"email": {"$regex": re.escape(search), "$options": "i"}},
                {"_id": {"$regex": re.escape(search), "$options": "i"}},
            ]})
        if activity is not None:
            order_ids = set(self.orders.distinct("owner_id", {"owner_id": {"$exists": True}}))
            trade_ids = set(self.trades.distinct("owner_ids"))
            if activity == "orders":
                activity_filter = {"_id": {"$in": sorted(order_ids)}}
            elif activity == "trades":
                activity_filter = {"_id": {"$in": sorted(trade_ids)}}
            elif activity == "active_orders":
                active_ids = self.orders.distinct(
                    "owner_id",
                    {"owner_id": {"$exists": True}, "status": {"$in": ["open", "partially_filled"]}},
                )
                activity_filter = {"_id": {"$in": active_ids}}
            else:  # no_activity
                activity_filter = {"_id": {"$nin": sorted(order_ids | trade_ids)}}
            clauses.append(activity_filter)
        query = clauses[0] if len(clauses) == 1 else {"$and": clauses}
        total = self.users.count_documents(query)
        items = list(
            self.users.find(query, {"password_hash": 0, "admin_slot": 0})
            .sort([("created_at", DESCENDING), ("_id", ASCENDING)])
            .skip((page - 1) * page_size)
            .limit(page_size)
        )
        for item in items:
            item["user_id"] = item.pop("_id")
            item["role"] = item.get("role", "CUSTOMER")
            item["status"] = item.get("status", "ACTIVE")
            item["order_count"] = self.orders.count_documents({"owner_id": item["user_id"]})
            item["trade_count"] = self.trades.count_documents({"owner_ids": item["user_id"]})
        return self._page_result(items, total, page, page_size)

    def admin_get_customer(self, customer_id: str) -> dict[str, Any] | None:
        document = self.users.find_one(
            {"_id": customer_id, "$or": [{"role": "CUSTOMER"}, {"role": {"$exists": False}}]},
            {"password_hash": 0, "admin_slot": 0},
        )
        if document is None:
            return None
        document["user_id"] = document.pop("_id")
        document["role"] = document.get("role", "CUSTOMER")
        document["status"] = document.get("status", "ACTIVE")
        document["activity"] = {
            "order_count": self.orders.count_documents({"owner_id": customer_id}),
            "trade_count": self.trades.count_documents({"owner_ids": customer_id}),
            "active_orders": self.orders.count_documents({
                "owner_id": customer_id,
                "status": {"$in": ["open", "partially_filled"]},
            }),
        }
        return document

    def admin_list_orders(
        self, *, search: str | None, symbol: str | None, side: str | None,
        order_status: str | None, customer_id: str | None, date_from: datetime | None,
        date_to: datetime | None, page: int, page_size: int,
    ) -> dict[str, Any]:
        query: dict[str, Any] = {}
        if symbol:
            query["symbol"] = symbol
        if side:
            query["side"] = side
        if order_status:
            query["status"] = order_status
        if customer_id:
            query["owner_id"] = customer_id
        if search:
            pattern = re.escape(search)
            query["$or"] = [
                {"order_id": {"$regex": pattern, "$options": "i"}},
                {"symbol": {"$regex": pattern, "$options": "i"}},
            ]
        if date_from is not None or date_to is not None:
            query["created_at"] = {}
            if date_from is not None:
                query["created_at"]["$gte"] = date_from
            if date_to is not None:
                query["created_at"]["$lte"] = date_to
        total = self.orders.count_documents(query)
        items = list(
            self.orders.find(query, {"_id": 0})
            .sort([("arrival_sequence", DESCENDING), ("order_id", ASCENDING)])
            .skip((page - 1) * page_size)
            .limit(page_size)
        )
        return self._page_result(items, total, page, page_size)

    def admin_get_order(self, order_id: str) -> dict[str, Any] | None:
        order = self.orders.find_one({"order_id": order_id}, {"_id": 0})
        if order is None:
            return None
        fills = list(
            self.trades.find(
                {"$or": [{"maker_order_id": order_id}, {"taker_order_id": order_id}]},
                {"_id": 0},
            ).sort("sequence", ASCENDING)
        )
        return {"order": order, "fills": fills}

    def admin_list_trades(
        self, *, search: str | None, symbol: str | None, side: str | None,
        customer_id: str | None, date_from: datetime | None, date_to: datetime | None,
        page: int, page_size: int,
    ) -> dict[str, Any]:
        query: dict[str, Any] = {}
        if symbol:
            query["symbol"] = symbol
        if side:
            query["taker_side"] = side
        if customer_id:
            query["owner_ids"] = customer_id
        if search:
            pattern = re.escape(search)
            query["$or"] = [
                {"trade_id": {"$regex": pattern, "$options": "i"}},
                {"maker_order_id": {"$regex": pattern, "$options": "i"}},
                {"taker_order_id": {"$regex": pattern, "$options": "i"}},
                {"symbol": {"$regex": pattern, "$options": "i"}},
            ]
        if date_from is not None or date_to is not None:
            query["timestamp"] = {}
            if date_from is not None:
                query["timestamp"]["$gte"] = date_from
            if date_to is not None:
                query["timestamp"]["$lte"] = date_to
        total = self.trades.count_documents(query)
        items = list(
            self.trades.find(query, {"_id": 0, "owner_ids": 0})
            .sort([("sequence", DESCENDING), ("trade_id", ASCENDING)])
            .skip((page - 1) * page_size)
            .limit(page_size)
        )
        return self._page_result(items, total, page, page_size)

    def admin_get_trade(self, trade_id: str) -> dict[str, Any] | None:
        return self.trades.find_one({"trade_id": trade_id}, {"_id": 0, "owner_ids": 0})

    def admin_analytics(self) -> dict[str, Any]:
        order_status = {
            row["_id"]: int(row["count"])
            for row in self.orders.aggregate([{"$group": {"_id": "$status", "count": {"$sum": 1}}}])
        }
        orders_by_symbol = {
            row["_id"]: int(row["count"])
            for row in self.orders.aggregate([{"$group": {"_id": "$symbol", "count": {"$sum": 1}}}])
        }
        trades_by_symbol = {
            row["_id"]: {"trade_count": int(row["count"]), "traded_quantity": int(row["quantity"])}
            for row in self.trades.aggregate([{"$group": {
                "_id": "$symbol", "count": {"$sum": 1}, "quantity": {"$sum": "$quantity"}
            }}])
        }
        quantity = self.trades.aggregate([{"$group": {"_id": None, "quantity": {"$sum": "$quantity"}}}])
        total_traded_quantity = next(iter(quantity), {}).get("quantity", 0)
        return {
            "orders_by_status": order_status,
            "orders_by_symbol": orders_by_symbol,
            "trades_by_symbol": trades_by_symbol,
            "total_traded_quantity": int(total_traded_quantity),
        }

    def record_admin_action(
        self, actor_id: str, action: str, target_type: str, target_id: str,
        result: str, details: dict[str, Any] | None = None,
    ) -> str:
        audit_id = uuid4().hex
        self.admin_audit.insert_one({
            "_id": audit_id,
            "audit_id": audit_id,
            "actor_id": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "result": result,
            "details": details or {},
            "created_at": datetime.now(timezone.utc),
        })
        return audit_id

    def admin_list_audit(
        self, *, action: str | None, actor_id: str | None, target_id: str | None,
        page: int, page_size: int,
    ) -> dict[str, Any]:
        query: dict[str, Any] = {}
        if action:
            query["action"] = action
        if actor_id:
            query["actor_id"] = actor_id
        if target_id:
            query["target_id"] = target_id
        total = self.admin_audit.count_documents(query)
        items = list(
            self.admin_audit.find(query, {"_id": 0})
            .sort("created_at", DESCENDING)
            .skip((page - 1) * page_size)
            .limit(page_size)
        )
        return self._page_result(items, total, page, page_size)

    def save_admin_dataset(self, dataset: dict[str, Any]) -> None:
        self.admin_datasets.insert_one(dataset)

    def admin_list_datasets(self, page: int, page_size: int) -> dict[str, Any]:
        total = self.admin_datasets.count_documents({})
        items = list(
            self.admin_datasets.find({}, {"_id": 0, "records": 0})
            .sort("created_at", DESCENDING)
            .skip((page - 1) * page_size)
            .limit(page_size)
        )
        return self._page_result(items, total, page, page_size)

    def admin_get_dataset(self, dataset_id: str, preview_limit: int = 25) -> dict[str, Any] | None:
        return self.admin_datasets.find_one(
            {"dataset_id": dataset_id}, {"_id": 0, "records": {"$slice": preview_limit}}
        )

    def delete_admin_dataset(self, dataset_id: str) -> bool:
        return self.admin_datasets.delete_one({"dataset_id": dataset_id}).deleted_count == 1

    def delete_session(self, token_hash: str) -> None:
        self.sessions.delete_one({"_id": token_hash})

    # Paper-trading persistence uses an append-only event log and rebuildable
    # projections. This remains compatible with local standalone MongoDB; it
    # does not require replica-set transactions.
    def get_paper_account(self, user_id: str, currency: str) -> dict[str, Any] | None:
        account = self.paper_accounts.find_one({"user_id": user_id, "currency": currency}, {"_id": 0})
        if account is not None:
            return account
        # Canonical-log fallback covers the narrow window after event append but
        # before a read projection has been repaired.
        event = self.paper_operations.find_one(
            {"account.user_id": user_id, "account.currency": currency}, sort=[("sequence", DESCENDING)]
        )
        return event.get("account") if event else None

    def get_paper_order_by_idempotency(self, user_id: str, idempotency_key: str) -> dict[str, Any] | None:
        order = self.paper_orders.find_one(
            {"user_id": user_id, "idempotency_key": idempotency_key}, {"_id": 0}
        )
        if order is not None:
            return order
        event = self.paper_operations.find_one(
            {"order.user_id": user_id, "order.idempotency_key": idempotency_key}, sort=[("sequence", DESCENDING)]
        )
        return event.get("order") if event else None

    def get_paper_order(self, user_id: str, order_id: str) -> dict[str, Any] | None:
        return self.paper_orders.find_one({"user_id": user_id, "order_id": order_id}, {"_id": 0})

    def list_paper_orders(self, user_id: str, limit: int = 100) -> list[dict[str, Any]]:
        return list(self.paper_orders.find({"user_id": user_id}, {"_id": 0}).sort("created_at", DESCENDING).limit(limit))

    def list_paper_transactions(self, user_id: str, limit: int = 100) -> list[dict[str, Any]]:
        return list(self.paper_transactions.find({"user_id": user_id}, {"_id": 0}).sort("created_at", DESCENDING).limit(limit))

    def list_paper_account_events(self, user_id: str, currency: str, limit: int = 2000) -> list[dict[str, Any]]:
        """Return canonical account snapshots in commit order for portfolio analytics."""
        events = list(
            self.paper_operations.find(
                {"account.user_id": user_id, "account.currency": currency},
                {"_id": 0, "sequence": 1, "kind": 1, "account": 1, "created_at": 1},
            ).sort("sequence", DESCENDING).limit(limit)
        )
        # Prefer recent snapshots when the history exceeds the analytics window,
        # then restore chronological order for charting and daily/monthly rollups.
        events.reverse()
        return events

    def admin_paper_summary(self) -> dict[str, int]:
        accounts = list(self.paper_accounts.find({}, {"positions": 1, "user_id": 1, "currency": 1}))
        active_positions = sum(len(account.get("positions", [])) for account in accounts)
        return {
            "paper_accounts": len(accounts),
            "paper_orders": self.paper_orders.count_documents({}),
            "filled_orders": self.paper_orders.count_documents({"status": "FILLED"}),
            "open_orders": self.paper_orders.count_documents({"status": "OPEN"}),
            "rejected_orders": self.paper_orders.count_documents({"status": "REJECTED"}),
            "paper_transactions": self.paper_transactions.count_documents({}),
            "active_positions": active_positions,
        }

    def admin_list_paper_accounts(self, page: int = 1, page_size: int = 20) -> dict[str, Any]:
        query: dict[str, Any] = {}
        total = self.paper_accounts.count_documents(query)
        records = list(
            self.paper_accounts.find(query, {"_id": 0})
            .sort([("updated_at", DESCENDING), ("user_id", ASCENDING)])
            .skip((page - 1) * page_size).limit(page_size)
        )
        for record in records:
            user = self.users.find_one({"_id": record["user_id"]}, {"display_name": 1, "email": 1, "status": 1}) or {}
            record["display_name"] = user.get("display_name", "Unknown customer")
            record["email"] = user.get("email", "")
            record["customer_status"] = user.get("status", "UNKNOWN")
        return self._page_result(records, total, page, page_size)

    def admin_list_paper_orders(
        self, page: int = 1, page_size: int = 20, *, search: str | None = None,
        status: str | None = None, customer_id: str | None = None,
    ) -> dict[str, Any]:
        query: dict[str, Any] = {}
        if status:
            query["status"] = status.upper()
        if customer_id:
            query["user_id"] = customer_id
        if search:
            escaped = re.escape(search.strip())
            query["$or"] = [
                {"symbol": {"$regex": escaped, "$options": "i"}},
                {"order_id": {"$regex": escaped, "$options": "i"}},
                {"user_id": {"$regex": escaped, "$options": "i"}},
            ]
        total = self.paper_orders.count_documents(query)
        records = list(
            self.paper_orders.find(query, {"_id": 0})
            .sort("created_at", DESCENDING)
            .skip((page - 1) * page_size).limit(page_size)
        )
        for record in records:
            user = self.users.find_one({"_id": record["user_id"]}, {"display_name": 1, "email": 1}) or {}
            record["display_name"] = user.get("display_name", "Unknown customer")
            record["email"] = user.get("email", "")
        return self._page_result(records, total, page, page_size)

    def get_application_setting(self, key: str) -> Any | None:
        item = self.application_settings.find_one({"key": key}, {"_id": 0, "value": 1})
        return item.get("value") if item else None

    def set_application_setting(self, key: str, value: Any) -> None:
        self.application_settings.update_one(
            {"key": key},
            {"$set": {"value": value, "updated_at": datetime.now(timezone.utc)}, "$setOnInsert": {"key": key}},
            upsert=True,
        )

    def get_watchlist(self, user_id: str) -> dict[str, Any]:
        record = self.watchlists.find_one({"user_id": user_id}, {"_id": 0})
        if record is not None:
            return record
        now = datetime.now(timezone.utc)
        return {"user_id": user_id, "name": "My Watchlist", "items": [], "created_at": now, "updated_at": now}

    def add_watchlist_item(self, user_id: str, instrument: dict[str, str]) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        self.watchlists.update_one(
            {"user_id": user_id},
            {
                "$setOnInsert": {"user_id": user_id, "name": "My Watchlist", "created_at": now},
                "$addToSet": {"items": instrument}, "$set": {"updated_at": now},
            },
            upsert=True,
        )
        return self.get_watchlist(user_id)

    def remove_watchlist_item(self, user_id: str, symbol: str) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        self.watchlists.update_one(
            {"user_id": user_id},
            {"$pull": {"items": {"symbol": symbol}}, "$set": {"updated_at": now}},
        )
        return self.get_watchlist(user_id)

    def list_open_paper_orders(self, user_id: str, currency: str, symbol: str) -> list[dict[str, Any]]:
        return list(
            self.paper_orders.find(
                {"user_id": user_id, "currency": currency, "symbol": symbol, "status": "OPEN"},
                {"_id": 0},
            ).sort("created_at", ASCENDING)
        )

    def list_open_paper_account_orders(self, user_id: str, currency: str) -> list[dict[str, Any]]:
        return list(
            self.paper_orders.find(
                {"user_id": user_id, "currency": currency, "status": "OPEN"},
                {"_id": 0},
            ).sort("created_at", ASCENDING)
        )

    def commit_paper_operation(
        self,
        *,
        account: dict[str, Any],
        order: dict[str, Any] | None = None,
        transaction: dict[str, Any] | None = None,
        kind: str,
    ) -> None:
        """Append one canonical paper event, then update its read projections."""
        with self._lock:
            operation_id = uuid4().hex
            sequence = self._next_sequence()
            event = {
                "_id": operation_id,
                "operation_id": operation_id,
                "sequence": sequence,
                "kind": kind,
                "account": account,
                "order": order,
                "transaction": transaction,
                "created_at": datetime.now(timezone.utc),
            }
            try:
                self.paper_operations.insert_one(event)
            except PyMongoError:
                if self.paper_operations.find_one({"_id": operation_id}) is None:
                    raise
            try:
                self.paper_accounts.replace_one({"_id": account["account_id"]}, {"_id": account["account_id"], **account}, upsert=True)
                if order is not None:
                    self.paper_orders.replace_one({"_id": order["order_id"]}, {"_id": order["order_id"], **order}, upsert=True)
                if transaction is not None:
                    self.paper_transactions.replace_one(
                        {"_id": transaction["transaction_id"]},
                        {"_id": transaction["transaction_id"], **transaction},
                        upsert=True,
                    )
            except PyMongoError:
                # The append-only event is the commit point. Replay repairs any
                # partially updated read models before the caller continues.
                logger.exception("Could not update paper projections; rebuilding from paper_operations")
                self._rebuild_paper_projections()

    def _rebuild_paper_projections(self) -> None:
        self.paper_accounts.delete_many({})
        self.paper_orders.delete_many({})
        self.paper_transactions.delete_many({})
        for event in self.paper_operations.find({}).sort("sequence", ASCENDING):
            account = event.get("account")
            if account:
                self.paper_accounts.replace_one(
                    {"_id": account["account_id"]}, {"_id": account["account_id"], **account}, upsert=True
                )
            order = event.get("order")
            if order:
                self.paper_orders.replace_one({"_id": order["order_id"]}, {"_id": order["order_id"], **order}, upsert=True)
            transaction = event.get("transaction")
            if transaction:
                self.paper_transactions.replace_one(
                    {"_id": transaction["transaction_id"]},
                    {"_id": transaction["transaction_id"], **transaction},
                    upsert=True,
                )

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

    def customer_analytics(
        self,
        owner_id: str,
        *,
        symbol: str | None,
        date_from: datetime,
        date_to: datetime,
        interval: str,
    ) -> dict[str, Any]:
        """Calculate a customer's persisted activity for one UTC date range."""
        order_query: dict[str, Any] = {
            "owner_id": owner_id,
            "created_at": {"$gte": date_from, "$lte": date_to},
        }
        if symbol is not None:
            order_query["symbol"] = symbol
        statuses = ("open", "partially_filled", "filled", "canceled")
        order_status_distribution = {
            value: self.orders.count_documents({**order_query, "status": value})
            for value in statuses
        }
        side_order_counts = {
            side: self.orders.count_documents({**order_query, "side": side})
            for side in ("buy", "sell")
        }
        trade_query: dict[str, Any] = {
            "owner_ids": owner_id,
            "timestamp": {"$gte": date_from, "$lte": date_to},
        }
        if symbol is not None:
            trade_query["symbol"] = symbol
        trades = list(
            self.trades.find(trade_query, {"_id": 0, "owner_ids": 0})
            .sort("timestamp", ASCENDING)
        )
        traded_order_ids = {
            order_id
            for trade in trades
            for order_id in (trade["maker_order_id"], trade["taker_order_id"])
        }
        own_sides = {
            order["order_id"]: order["side"]
            for order in self.orders.find(
                {"owner_id": owner_id, "order_id": {"$in": list(traded_order_ids)}},
                {"_id": 0, "order_id": 1, "side": 1},
            )
        } if traded_order_ids else {}
        side_execution_counts = {"buy": 0, "sell": 0}
        side_executed_quantity = {"buy": 0, "sell": 0}
        bucket_counts: dict[date, dict[str, int]] = {}

        def bucket_start(day: date) -> date:
            return day - timedelta(days=day.weekday()) if interval == "week" else day

        for trade in trades:
            trade_day = trade["timestamp"].astimezone(timezone.utc).date()
            key = bucket_start(trade_day)
            bucket = bucket_counts.setdefault(key, {"trade_count": 0, "traded_quantity": 0})
            bucket["trade_count"] += 1
            bucket["traded_quantity"] += int(trade["quantity"])
            involved_sides = {
                own_sides[order_id]
                for order_id in (trade["maker_order_id"], trade["taker_order_id"])
                if order_id in own_sides
            }
            for side in involved_sides:
                side_execution_counts[side] += 1
                side_executed_quantity[side] += int(trade["quantity"])

        start_day = bucket_start(date_from.astimezone(timezone.utc).date())
        end_day = bucket_start(date_to.astimezone(timezone.utc).date())
        volume_series = []
        current_day = start_day
        step = timedelta(days=7 if interval == "week" else 1)
        while current_day <= end_day:
            bucket = bucket_counts.get(current_day, {"trade_count": 0, "traded_quantity": 0})
            volume_series.append({
                "bucket_start": current_day,
                "trade_count": bucket["trade_count"],
                "traded_quantity": bucket["traded_quantity"],
            })
            current_day += step

        recent_orders = list(
            self.orders.find(order_query, {"_id": 0})
            .sort([("created_at", DESCENDING), ("arrival_sequence", DESCENDING)])
            .limit(10)
        )
        recent_trades = list(
            self.trades.find(trade_query, {"_id": 0, "owner_ids": 0})
            .sort([("timestamp", DESCENDING), ("sequence", DESCENDING)])
            .limit(10)
        )
        summary = {
            "order_count": sum(order_status_distribution.values()),
            "open_orders": order_status_distribution["open"],
            "partially_filled_orders": order_status_distribution["partially_filled"],
            "filled_orders": order_status_distribution["filled"],
            "canceled_orders": order_status_distribution["canceled"],
            "trade_count": len(trades),
            "total_traded_quantity": sum(int(trade["quantity"]) for trade in trades),
        }
        return {
            "symbol": symbol,
            "period_start": date_from,
            "period_end": date_to,
            "interval": interval,
            "summary": summary,
            "order_status_distribution": order_status_distribution,
            "side_activity": {
                side: {
                    "orders": side_order_counts[side],
                    "executions": side_execution_counts[side],
                    "executed_quantity": side_executed_quantity[side],
                }
                for side in ("buy", "sell")
            },
            "volume_series": volume_series,
            "recent_orders": recent_orders,
            "recent_trades": recent_trades,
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
            "order_type": order.order_type.value,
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
            order_type=OrderType(document.get("order_type", "limit")),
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
