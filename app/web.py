"""FastAPI JSON API for the locally hosted ChronosMatch simulator."""

from contextlib import asynccontextmanager
import csv
import io
import json
import logging
import math
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pymongo.errors import DuplicateKeyError, PyMongoError
from starlette.concurrency import run_in_threadpool

from .auth import (
    ADMIN_SESSION_COOKIE,
    SESSION_COOKIE,
    SESSION_MAX_AGE_SECONDS,
    hash_password,
    hash_session_token,
    new_session_token,
    verify_password_and_update,
)
from .binary import BinaryParseError, CancelCommand, parse_message
from .order import NewOrder, OrderStatus, Side
from .market_data import (
    INSTRUMENTS, INSTRUMENT_BY_SYMBOL, MarketDataUnavailable, TwelveDataProvider,
    HybridMarketDataProvider,
)
from .schemas import (
    BenchmarkRequest,
    AdminPageResponse,
    AdminSummaryResponse,
    BenchmarkResponse,
    BinaryIngestResponse,
    BookResponse,
    CancelResponse,
    ConfirmationRequest,
    CustomerSummaryResponse,
    CustomerAnalyticsResponse,
    DemoResponse,
    HealthResponse,
    AuthUserResponse,
    LoginRequest,
    MetricsResponse,
    OrderCreate,
    OrderResponse,
    ProfileUpdate,
    SignupRequest,
    SubmitResponse,
    TradeResponse,
    PaperOrderCreate,
    PaperPositionClose,
    PaperAccountResponse,
    PaperStartingBalancesUpdate,
    WatchlistItemCreate,
)
from .service import SimulatorService
from .paper_trading import PaperTradingError, PaperTradingService
from .settings import load_settings
from .storage import MongoRepository


logger = logging.getLogger(__name__)
MAX_ADMIN_DATASET_BYTES = 1_048_576
MAX_ADMIN_DATASET_RECORDS = 5_000
MAX_ADMIN_DATASET_FIELDS = 32
DATASET_FIELD_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")


def _dataset_json_constant(value: str) -> None:
    raise ValueError(f"JSON value {value} is not permitted")


def _parse_dataset(filename: str, raw: bytes) -> tuple[str, list[str], list[dict[str, object]]]:
    """Validate a small CSV/JSON document without executing or writing it to disk."""
    suffix = PurePosixPath(filename.replace("\\", "/")).suffix.lower()
    if suffix not in {".csv", ".json"}:
        raise ValueError("Upload a .csv or .json dataset")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Dataset must be valid UTF-8 text") from exc
    if suffix == ".csv":
        reader = csv.DictReader(io.StringIO(text, newline=""))
        fields = list(reader.fieldnames or [])
        if not fields:
            raise ValueError("CSV must include a header row")
        if len(fields) != len(set(fields)):
            raise ValueError("CSV column names must be unique")
        records = []
        for row_number, row in enumerate(reader, start=2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"CSV row {row_number} does not match the header columns")
            records.append(dict(row))
    else:
        try:
            content = json.loads(text, parse_constant=_dataset_json_constant)
        except (json.JSONDecodeError, ValueError) as exc:
            raise ValueError(f"Invalid JSON dataset: {exc}") from exc
        if not isinstance(content, list) or any(not isinstance(row, dict) for row in content):
            raise ValueError("JSON dataset must be an array of flat objects")
        records = content
        fields = list(records[0]) if records else []
        if any(list(row) != fields for row in records):
            raise ValueError("Every JSON record must have the same fields in the same order")

    if not 1 <= len(records) <= MAX_ADMIN_DATASET_RECORDS:
        raise ValueError(f"Dataset must contain between 1 and {MAX_ADMIN_DATASET_RECORDS} records")
    if not 1 <= len(fields) <= MAX_ADMIN_DATASET_FIELDS:
        raise ValueError(f"Dataset must contain between 1 and {MAX_ADMIN_DATASET_FIELDS} fields")
    if any(not DATASET_FIELD_PATTERN.fullmatch(field) for field in fields):
        raise ValueError("Field names must use letters, numbers, and underscores and start with a letter or underscore")
    for row_number, record in enumerate(records, start=1):
        if set(record) != set(fields):
            raise ValueError(f"Record {row_number} does not match the dataset fields")
        for field, value in record.items():
            if not isinstance(value, (str, int, float, bool, type(None))):
                raise ValueError(f"Field {field!r} in record {row_number} must contain a simple value")
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError(f"Field {field!r} in record {row_number} must be a finite number")
    return suffix[1:], fields, records


def create_app(
    repository: MongoRepository | None = None,
    supported_symbols: set[str] | None = None,
) -> FastAPI:
    settings = load_settings() if repository is None or supported_symbols is None else None
    database = repository or MongoRepository(settings.mongodb_uri, settings.mongodb_database)
    symbols = (
        set(settings.supported_symbols)
        if supported_symbols is None
        else supported_symbols
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        try:
            try:
                application.state.service = SimulatorService(database, symbols)
                application.state.paper_service = PaperTradingService(
                    database,
                    starting_balance_inr=float(os.getenv("CHRONOSMATCH_PAPER_STARTING_BALANCE_INR", "1000000")),
                    starting_balance_usd=float(os.getenv("CHRONOSMATCH_PAPER_STARTING_BALANCE_USD", "100000")),
                )
                configured_balances = database.get_application_setting("paper_starting_balances")
                if isinstance(configured_balances, dict):
                    application.state.paper_service.configure_starting_balances(
                        inr=float(configured_balances.get("INR", 1_000_000)),
                        usd=float(configured_balances.get("USD", 100_000)),
                    )
            except PyMongoError:
                logger.exception("Could not load simulator state from MongoDB")
                raise RuntimeError(
                    "ChronosMatch cannot reach MongoDB. Start MongoDB first (see 'Start MongoDB' "
                    "in the README, or run .\\start.ps1), check CHRONOSMATCH_MONGODB_URI in .env, "
                    "then start the API again."
                ) from None
            yield
        finally:
            database.close()

    application = FastAPI(
        title="ChronosMatch API",
        description=(
            "Local educational trading simulator API. Integer price ticks, price-time priority, "
            "maker-price execution, and synthetic benchmark tools."
        ),
        version="2.0.0",
        lifespan=lifespan,
    )
    application.state.repository = database
    application.state.market_data_provider = HybridMarketDataProvider(TwelveDataProvider.from_environment())

    @application.exception_handler(RequestValidationError)
    async def sanitized_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        # Pydantic can include request values in error details. Do not echo passwords,
        # tokens, or other submitted fields back in validation responses.
        errors = []
        for error in exc.errors():
            sanitized = dict(error)
            sanitized.pop("input", None)
            errors.append(sanitized)
        return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})

    def require_symbol(symbol: str, service: SimulatorService) -> None:
        if symbol not in service.supported_symbols:
            allowed = ", ".join(sorted(service.supported_symbols))
            raise HTTPException(
                status_code=422,
                detail=f"Unsupported symbol {symbol!r}. Supported symbols: {allowed}",
            )

    def authenticated_user(request: Request, cookie_name: str) -> dict[str, str]:
        token = request.cookies.get(cookie_name)
        if not token:
            raise HTTPException(status_code=401, detail="Sign in to continue")
        user = request.app.state.repository.get_session_user(hash_session_token(token))
        if user is None:
            raise HTTPException(status_code=401, detail="Your session expired. Please sign in again")
        return user

    def require_user(request: Request) -> dict[str, str]:
        user = authenticated_user(request, SESSION_COOKIE)
        if user["role"] != "CUSTOMER":
            raise HTTPException(status_code=403, detail="A customer account is required")
        if user.get("status") == "SUSPENDED":
            raise HTTPException(
                status_code=403,
                detail="This account is suspended. Contact an administrator.",
            )
        return user

    def require_admin(request: Request) -> dict[str, str]:
        user = authenticated_user(request, ADMIN_SESSION_COOKIE)
        if user["role"] != "ADMIN":
            raise HTTPException(status_code=403, detail="Administrator access is required")
        return user

    def set_session_cookie(
        response: Response,
        user_id: str,
        cookie_name: str,
        request: Request,
    ) -> None:
        token = new_session_token()
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=SESSION_MAX_AGE_SECONDS)
        database.create_session(user_id, hash_session_token(token), expires_at)
        response.set_cookie(
            key=cookie_name,
            value=token,
            max_age=SESSION_MAX_AGE_SECONDS,
            httponly=True,
            secure=request.url.scheme == "https",
            samesite="lax",
            path="/",
        )

    def invalidate_session(request: Request, cookie_name: str, expected_role: str) -> None:
        token = request.cookies.get(cookie_name)
        if not token:
            return
        token_hash = hash_session_token(token)
        session_user = database.get_session_user(token_hash)
        if session_user is not None and session_user["role"] != expected_role:
            raise HTTPException(status_code=403, detail="Session role does not match this sign-out route")
        database.delete_session(token_hash)

    @application.get("/", tags=["system"])
    def root() -> dict[str, str]:
        return {"name": "ChronosMatch API", "health": "/api/health", "docs": "/docs"}

    @application.get("/api/health", response_model=HealthResponse, tags=["system"])
    def health(request: Request) -> HealthResponse:
        database_ok = request.app.state.repository.check()
        return HealthResponse(
            connected=database_ok,
            database_connected=database_ok,
            supported_symbols=sorted(request.app.state.service.supported_symbols),
            message="Simulator ready" if database_ok else "MongoDB is unavailable",
        )

    @application.post(
        "/api/auth/signup",
        response_model=AuthUserResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["account"],
    )
    def signup(body: SignupRequest, request: Request, response: Response) -> AuthUserResponse:
        try:
            user = database.create_user(
                display_name=body.display_name,
                email=body.email,
                password_hash=hash_password(body.password),
            )
            # Establish the default INR virtual account exactly once at signup.
            # A separate USD account is initialized only when a US instrument is used.
            request.app.state.paper_service.get_account(user["user_id"], "INR")
            set_session_cookie(response, user["user_id"], SESSION_COOKIE, request)
        except DuplicateKeyError as exc:
            raise HTTPException(status_code=409, detail="An account with this email already exists") from exc
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Account could not be saved to local MongoDB") from exc
        return AuthUserResponse(**user)

    @application.post("/api/auth/login", response_model=AuthUserResponse, tags=["account"])
    def login(body: LoginRequest, request: Request, response: Response) -> AuthUserResponse:
        try:
            user = database.get_user_by_email(body.email)
            if user is None or user.get("role", "CUSTOMER") != "CUSTOMER":
                raise HTTPException(status_code=401, detail="Email or password is incorrect")
            verified, replacement_hash = verify_password_and_update(
                body.password, user.get("password_hash", "")
            )
            if not verified:
                raise HTTPException(status_code=401, detail="Email or password is incorrect")
            if user.get("status") == "SUSPENDED":
                # Only reveal this after the password is correct, so the message
                # cannot be used to discover which emails have accounts.
                raise HTTPException(
                    status_code=403,
                    detail="This account is suspended. Contact an administrator.",
                )
            if replacement_hash is not None:
                database.update_password_hash(user["_id"], replacement_hash)
            set_session_cookie(response, user["_id"], SESSION_COOKIE, request)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Local sign-in service is unavailable") from exc
        return AuthUserResponse(
            user_id=user["_id"],
            display_name=user["display_name"],
            email=user["email"],
            role=user.get("role", "CUSTOMER"),
            created_at=user.get("created_at"),
        )

    @application.get("/api/auth/me", response_model=AuthUserResponse, tags=["account"])
    def current_account(request: Request) -> AuthUserResponse:
        return AuthUserResponse(**require_user(request))

    @application.patch("/api/auth/me", response_model=AuthUserResponse, tags=["account"])
    def update_current_account(body: ProfileUpdate, request: Request) -> AuthUserResponse:
        user = require_user(request)
        updates = body.model_dump(exclude_unset=True)
        current_password = updates.pop("current_password", None)
        try:
            if "email" in updates:
                stored_user = database.get_user_by_id(user["user_id"])
                if stored_user is None:
                    raise HTTPException(status_code=404, detail="Customer account not found")
                verified, replacement_hash = verify_password_and_update(
                    current_password or "", stored_user.get("password_hash", "")
                )
                if not verified:
                    raise HTTPException(status_code=401, detail="Current password is incorrect")
                if replacement_hash is not None:
                    database.update_password_hash(user["user_id"], replacement_hash)
            updated = database.update_customer_profile(user["user_id"], updates)
        except DuplicateKeyError as exc:
            raise HTTPException(status_code=409, detail="An account with this email already exists") from exc
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Profile could not be saved") from exc
        if updated is None:
            raise HTTPException(status_code=404, detail="Customer account not found")
        return AuthUserResponse(**updated)

    @application.post("/api/auth/logout", tags=["account"])
    def logout(request: Request, response: Response) -> dict[str, str]:
        try:
            invalidate_session(request, SESSION_COOKIE, "CUSTOMER")
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Could not close local session") from exc
        response.delete_cookie(
            SESSION_COOKIE,
            path="/",
            httponly=True,
            secure=request.url.scheme == "https",
            samesite="lax",
        )
        return {"message": "Signed out"}

    @application.post(
        "/api/admin/auth/login",
        response_model=AuthUserResponse,
        tags=["administrator account"],
    )
    def admin_login(body: LoginRequest, request: Request, response: Response) -> AuthUserResponse:
        try:
            user = database.get_user_by_email(body.email)
            if user is None or user.get("role") != "ADMIN":
                raise HTTPException(status_code=401, detail="Email or password is incorrect")
            verified, replacement_hash = verify_password_and_update(
                body.password, user.get("password_hash", "")
            )
            if not verified:
                raise HTTPException(status_code=401, detail="Email or password is incorrect")
            if replacement_hash is not None:
                database.update_password_hash(user["_id"], replacement_hash)
            set_session_cookie(response, user["_id"], ADMIN_SESSION_COOKIE, request)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Administrator sign-in is unavailable") from exc
        return AuthUserResponse(
            user_id=user["_id"],
            display_name=user["display_name"],
            email=user["email"],
            role="ADMIN",
            created_at=user.get("created_at"),
        )

    @application.get(
        "/api/admin/auth/me",
        response_model=AuthUserResponse,
        tags=["administrator account"],
    )
    def current_admin(request: Request) -> AuthUserResponse:
        return AuthUserResponse(**require_admin(request))

    @application.post("/api/admin/auth/logout", tags=["administrator account"])
    def admin_logout(request: Request, response: Response) -> dict[str, str]:
        try:
            invalidate_session(request, ADMIN_SESSION_COOKIE, "ADMIN")
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Could not close administrator session") from exc
        response.delete_cookie(
            ADMIN_SESSION_COOKIE,
            path="/",
            httponly=True,
            secure=request.url.scheme == "https",
            samesite="lax",
        )
        return {"message": "Administrator signed out"}

    @application.get(
        "/api/admin/summary",
        response_model=AdminSummaryResponse,
        tags=["administration"],
    )
    def admin_summary(request: Request) -> AdminSummaryResponse:
        require_admin(request)
        try:
            summary = request.app.state.repository.admin_summary()
            database_connected = request.app.state.repository.check()
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Administrator overview is unavailable") from exc
        summary.update({
            "database_connected": database_connected,
            "engine_ready": True,
            "supported_symbols": sorted(request.app.state.service.supported_symbols),
        })
        return AdminSummaryResponse.model_validate(summary)

    def write_admin_audit(
        actor_id: str, action: str, target_type: str, target_id: str,
        result: str, details: dict[str, object] | None = None,
    ) -> bool:
        try:
            database.record_admin_action(actor_id, action, target_type, target_id, result, details)
            return True
        except PyMongoError:
            # Keep an already-completed engine operation successful if audit storage is unavailable.
            logger.exception("Could not persist an administrator audit entry")
            return False

    def normalize_admin_datetime(value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

    def validate_date_range(date_from: datetime | None, date_to: datetime | None) -> tuple[datetime | None, datetime | None]:
        start = normalize_admin_datetime(date_from)
        end = normalize_admin_datetime(date_to)
        if start is not None and end is not None and start > end:
            raise HTTPException(status_code=422, detail="Start date must be before or equal to end date")
        return start, end

    @application.get("/api/admin/customers", response_model=AdminPageResponse, tags=["administration"])
    def admin_customers(
        request: Request,
        search: str | None = Query(default=None, max_length=100),
        activity: str | None = Query(default=None, pattern="^(orders|trades|active_orders|no_activity)$"),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=100),
    ) -> dict[str, object]:
        require_admin(request)
        try:
            return database.admin_list_customers(
                search.strip() if search else None, activity, page, page_size
            )
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Customer records are temporarily unavailable") from exc

    @application.get("/api/admin/customers/{customer_id}", tags=["administration"])
    def admin_customer_detail(customer_id: str, request: Request) -> dict[str, object]:
        require_admin(request)
        try:
            customer = database.admin_get_customer(customer_id)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Customer details are temporarily unavailable") from exc
        if customer is None:
            raise HTTPException(status_code=404, detail="Customer not found")
        return customer

    def change_customer_status(
        customer_id: str, new_status: str, action: str, request: Request
    ) -> dict[str, object]:
        admin = require_admin(request)
        try:
            customer = database.set_customer_status(customer_id, new_status)
        except PyMongoError as exc:
            write_admin_audit(admin["user_id"], action, "customer", customer_id, "failed", {"reason": "storage_error"})
            raise HTTPException(status_code=503, detail="Customer status could not be saved") from exc
        if customer is None:
            write_admin_audit(admin["user_id"], action, "customer", customer_id, "rejected", {"reason": "not_found"})
            raise HTTPException(status_code=404, detail="Customer not found")
        write_admin_audit(admin["user_id"], action, "customer", customer_id, "success")
        return {"user_id": customer["user_id"], "status": customer["status"]}

    @application.post("/api/admin/customers/{customer_id}/suspend", tags=["administration"])
    def admin_suspend_customer(customer_id: str, request: Request) -> dict[str, object]:
        return change_customer_status(customer_id, "SUSPENDED", "customer.suspend", request)

    @application.post("/api/admin/customers/{customer_id}/activate", tags=["administration"])
    def admin_activate_customer(customer_id: str, request: Request) -> dict[str, object]:
        return change_customer_status(customer_id, "ACTIVE", "customer.activate", request)

    @application.get("/api/admin/orders", response_model=AdminPageResponse, tags=["administration"])
    def admin_orders(
        request: Request,
        search: str | None = Query(default=None, max_length=100),
        symbol: str | None = Query(default=None, min_length=1, max_length=8),
        side: Side | None = None,
        order_status: OrderStatus | None = Query(default=None, alias="status"),
        customer_id: str | None = Query(default=None, max_length=64),
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=100),
    ) -> dict[str, object]:
        require_admin(request)
        start, end = validate_date_range(date_from, date_to)
        try:
            return database.admin_list_orders(
                search=search.strip() if search else None,
                symbol=symbol.upper() if symbol else None,
                side=side.value if side else None,
                order_status=order_status.value if order_status else None,
                customer_id=customer_id,
                date_from=start,
                date_to=end,
                page=page,
                page_size=page_size,
            )
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Order records are temporarily unavailable") from exc

    @application.get("/api/admin/orders/{order_id}", tags=["administration"])
    def admin_order_detail(order_id: str, request: Request) -> dict[str, object]:
        require_admin(request)
        try:
            result = database.admin_get_order(order_id)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Order details are temporarily unavailable") from exc
        if result is None:
            raise HTTPException(status_code=404, detail="Order not found")
        return result

    @application.post("/api/admin/orders/{order_id}/cancel", tags=["administration"])
    def admin_cancel_order(order_id: str, body: ConfirmationRequest, request: Request) -> dict[str, object]:
        admin = require_admin(request)
        if body.confirmation != f"CANCEL {order_id}":
            raise HTTPException(status_code=400, detail=f'confirmation must be "CANCEL {order_id}"')
        try:
            result = request.app.state.service.cancel_order(order_id)
        except PyMongoError as exc:
            write_admin_audit(admin["user_id"], "order.cancel", "order", order_id, "failed", {"reason": "storage_error"})
            raise HTTPException(status_code=503, detail="Cancellation could not be saved; engine state is unchanged") from exc
        if not result.canceled:
            write_admin_audit(
                admin["user_id"], "order.cancel", "order", order_id, "rejected",
                {"reason": result.reason or "not_active"},
            )
            if result.reason == "unknown_order":
                raise HTTPException(status_code=404, detail="Order not found")
            raise HTTPException(status_code=409, detail="Order is no longer active and cannot be canceled")
        write_admin_audit(admin["user_id"], "order.cancel", "order", order_id, "success")
        return {"canceled": True, "order": OrderResponse.model_validate(result.order)}

    @application.get("/api/admin/trades", response_model=AdminPageResponse, tags=["administration"])
    def admin_trades(
        request: Request,
        search: str | None = Query(default=None, max_length=100),
        symbol: str | None = Query(default=None, min_length=1, max_length=8),
        side: Side | None = None,
        customer_id: str | None = Query(default=None, max_length=64),
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=100),
    ) -> dict[str, object]:
        require_admin(request)
        start, end = validate_date_range(date_from, date_to)
        try:
            return database.admin_list_trades(
                search=search.strip() if search else None,
                symbol=symbol.upper() if symbol else None,
                side=side.value if side else None,
                customer_id=customer_id,
                date_from=start,
                date_to=end,
                page=page,
                page_size=page_size,
            )
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Trade records are temporarily unavailable") from exc

    @application.get("/api/admin/trades/{trade_id}", tags=["administration"])
    def admin_trade_detail(trade_id: str, request: Request) -> dict[str, object]:
        require_admin(request)
        try:
            trade = database.admin_get_trade(trade_id)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Trade details are temporarily unavailable") from exc
        if trade is None:
            raise HTTPException(status_code=404, detail="Trade not found")
        return trade

    @application.get("/api/admin/analytics", tags=["administration"])
    def admin_analytics(request: Request) -> dict[str, object]:
        require_admin(request)
        try:
            return database.admin_analytics()
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Analytics are temporarily unavailable") from exc

    @application.get("/api/admin/audit", response_model=AdminPageResponse, tags=["administration"])
    def admin_audit_history(
        request: Request,
        action: str | None = Query(default=None, max_length=80),
        actor_id: str | None = Query(default=None, max_length=64),
        target_id: str | None = Query(default=None, max_length=128),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=100),
    ) -> dict[str, object]:
        require_admin(request)
        try:
            return database.admin_list_audit(action=action, actor_id=actor_id, target_id=target_id, page=page, page_size=page_size)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Audit history is temporarily unavailable") from exc

    @application.get("/api/admin/datasets", response_model=AdminPageResponse, tags=["administration"])
    def admin_datasets(
        request: Request,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=100),
    ) -> dict[str, object]:
        require_admin(request)
        try:
            return database.admin_list_datasets(page, page_size)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Datasets are temporarily unavailable") from exc

    @application.get("/api/admin/datasets/{dataset_id}", tags=["administration"])
    def admin_dataset_detail(dataset_id: str, request: Request) -> dict[str, object]:
        require_admin(request)
        try:
            dataset = database.admin_get_dataset(dataset_id)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Dataset preview is temporarily unavailable") from exc
        if dataset is None:
            raise HTTPException(status_code=404, detail="Dataset not found")
        return dataset

    @application.post("/api/admin/datasets", status_code=status.HTTP_201_CREATED, tags=["administration"])
    async def admin_upload_dataset(request: Request, file: UploadFile = File(...)) -> dict[str, object]:
        admin = require_admin(request)
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > MAX_ADMIN_DATASET_BYTES + 65_536:
            raise HTTPException(status_code=413, detail="Dataset exceeds the 1 MiB upload limit")
        filename = PurePosixPath((file.filename or "").replace("\\", "/")).name
        filename = "".join(character for character in filename if character.isprintable()).strip()
        if not filename or len(filename) > 120:
            raise HTTPException(status_code=422, detail="Choose a dataset filename up to 120 characters")
        raw = await file.read(MAX_ADMIN_DATASET_BYTES + 1)
        await file.close()
        if len(raw) > MAX_ADMIN_DATASET_BYTES:
            raise HTTPException(status_code=413, detail="Dataset exceeds the 1 MiB upload limit")
        try:
            file_format, fields, records = _parse_dataset(filename, raw)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        dataset_id = uuid4().hex
        created_at = datetime.now(timezone.utc)
        document = {
            "_id": dataset_id,
            "dataset_id": dataset_id,
            "name": filename,
            "format": file_format,
            "fields": fields,
            "record_count": len(records),
            "size_bytes": len(raw),
            "created_at": created_at,
            "created_by": admin["user_id"],
            "records": records,
        }
        try:
            await run_in_threadpool(database.save_admin_dataset, document)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Validated dataset could not be saved") from exc
        await run_in_threadpool(
            write_admin_audit,
            admin["user_id"], "dataset.import", "dataset", dataset_id, "success",
            {"name": filename, "format": file_format, "record_count": len(records), "size_bytes": len(raw)},
        )
        return {key: value for key, value in document.items() if key not in {"_id", "records"}}

    @application.delete("/api/admin/datasets/{dataset_id}", tags=["administration"])
    def admin_delete_dataset(dataset_id: str, body: ConfirmationRequest, request: Request) -> dict[str, str]:
        admin = require_admin(request)
        if body.confirmation != f"DELETE DATASET {dataset_id}":
            raise HTTPException(status_code=400, detail=f'confirmation must be "DELETE DATASET {dataset_id}"')
        try:
            dataset = database.admin_get_dataset(dataset_id, preview_limit=0)
            if dataset is None:
                raise HTTPException(status_code=404, detail="Dataset not found")
            deleted = database.delete_admin_dataset(dataset_id)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Dataset could not be deleted") from exc
        if not deleted:
            raise HTTPException(status_code=404, detail="Dataset not found")
        write_admin_audit(
            admin["user_id"], "dataset.delete", "dataset", dataset_id, "success",
            {"name": dataset.get("name", "")},
        )
        return {"message": "Dataset deleted"}

    @application.get("/api/admin/settings", tags=["administration"])
    def admin_settings(request: Request) -> dict[str, object]:
        require_admin(request)
        try:
            database_connected = database.check()
            admin_count = database.users.count_documents({"role": "ADMIN"})
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Local system settings are temporarily unavailable") from exc
        return {
            "database_connected": database_connected,
            "database_name": database.database.name,
            "supported_symbols": sorted(request.app.state.service.supported_symbols),
            "administrator_accounts": admin_count,
            "account_state_controls": False,
            "dataset_import": {"max_bytes": MAX_ADMIN_DATASET_BYTES, "max_records": MAX_ADMIN_DATASET_RECORDS},
            "local_only": True,
        }

    @application.post(
        "/api/orders",
        response_model=SubmitResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["orders"],
    )
    def submit_order(body: OrderCreate, request: Request) -> SubmitResponse:
        user = require_user(request)
        service: SimulatorService = request.app.state.service
        require_symbol(body.symbol, service)
        try:
            result = service.place_order(
                body.symbol,
                body.side,
                body.price_ticks,
                body.quantity,
                owner_id=user["user_id"],
                order_type=body.order_type,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except PyMongoError as exc:
            raise HTTPException(
                status_code=503,
                detail="Order was not accepted because MongoDB could not persist it.",
            ) from exc
        return SubmitResponse(
            order=OrderResponse.model_validate(result.order),
            trades=[TradeResponse.model_validate(trade) for trade in result.trades],
        )

    @application.get("/api/orders", response_model=list[OrderResponse], tags=["orders"])
    def list_active_orders(request: Request, symbol: str | None = None) -> list[OrderResponse]:
        require_user(request)
        service: SimulatorService = request.app.state.service
        if symbol is not None:
            require_symbol(symbol, service)
        return [
            OrderResponse.model_validate(order)
            for order in service.list_orders(symbol=symbol, active_only=True)
        ]

    @application.get("/api/my/orders", response_model=list[OrderResponse], tags=["customer activity"])
    def list_my_orders(
        request: Request,
        symbol: str | None = None,
        order_status: OrderStatus | None = Query(default=None, alias="status"),
        limit: int = Query(default=200, ge=1, le=500),
    ) -> list[OrderResponse]:
        user = require_user(request)
        if symbol is not None:
            require_symbol(symbol, request.app.state.service)
        try:
            documents = request.app.state.repository.list_customer_orders(
                user["user_id"],
                symbol=symbol,
                status=order_status.value if order_status is not None else None,
                limit=limit,
            )
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Your order history is temporarily unavailable") from exc
        return [OrderResponse.model_validate(document) for document in documents]

    @application.get("/api/my/trades", response_model=list[TradeResponse], tags=["customer activity"])
    def list_my_trades(
        request: Request,
        symbol: str | None = None,
        limit: int = Query(default=100, ge=1, le=500),
    ) -> list[TradeResponse]:
        user = require_user(request)
        if symbol is not None:
            require_symbol(symbol, request.app.state.service)
        try:
            documents = request.app.state.repository.list_customer_trades(
                user["user_id"], symbol=symbol, limit=limit
            )
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Your trade history is temporarily unavailable") from exc
        return [TradeResponse.model_validate(document) for document in documents]

    @application.get(
        "/api/my/summary",
        response_model=CustomerSummaryResponse,
        tags=["customer activity"],
    )
    def my_summary(request: Request, symbol: str | None = None) -> CustomerSummaryResponse:
        user = require_user(request)
        if symbol is not None:
            require_symbol(symbol, request.app.state.service)
        try:
            summary = request.app.state.repository.customer_summary(user["user_id"], symbol=symbol)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Your account summary is temporarily unavailable") from exc
        return CustomerSummaryResponse.model_validate(summary)

    @application.get(
        "/api/my/analytics",
        response_model=CustomerAnalyticsResponse,
        tags=["customer activity"],
    )
    def my_analytics(
        request: Request,
        symbol: str | None = Query(default=None, min_length=1, max_length=8),
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        interval: Literal["day", "week"] = "day",
    ) -> CustomerAnalyticsResponse:
        user = require_user(request)
        if symbol is not None:
            require_symbol(symbol, request.app.state.service)
            symbol = symbol.upper()
        now = datetime.now(timezone.utc)
        start = date_from or (date_to - timedelta(days=29) if date_to is not None else now - timedelta(days=29))
        end = date_to or now
        start = start.replace(tzinfo=timezone.utc) if start.tzinfo is None else start.astimezone(timezone.utc)
        end = end.replace(tzinfo=timezone.utc) if end.tzinfo is None else end.astimezone(timezone.utc)
        if start > end:
            raise HTTPException(status_code=422, detail="Start date must be before or equal to end date")
        if end - start > timedelta(days=366):
            raise HTTPException(status_code=422, detail="Analytics range cannot exceed 366 days")
        try:
            result = request.app.state.repository.customer_analytics(
                user["user_id"],
                symbol=symbol,
                date_from=start,
                date_to=end,
                interval=interval,
            )
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Your trading analytics are temporarily unavailable") from exc
        return CustomerAnalyticsResponse.model_validate(result)

    @application.get("/api/orders/{order_id}", response_model=OrderResponse, tags=["orders"])
    def get_order(order_id: str, request: Request) -> OrderResponse:
        user = require_user(request)
        if request.app.state.repository.get_order_owner(order_id) != user["user_id"]:
            raise HTTPException(status_code=404, detail="Order not found")
        order = request.app.state.service.get_order(order_id)
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found")
        return OrderResponse.model_validate(order)

    @application.delete("/api/orders/{order_id}", response_model=CancelResponse, tags=["orders"])
    def cancel_order(order_id: str, request: Request) -> CancelResponse:
        user = require_user(request)
        try:
            result = request.app.state.service.cancel_order(order_id, owner_id=user["user_id"])
        except PyMongoError as exc:
            raise HTTPException(
                status_code=503,
                detail="Cancellation could not be saved; engine state is unchanged.",
            ) from exc
        if result.reason in ("unknown_order", "not_owner"):
            raise HTTPException(status_code=404, detail="Order not found")
        if not result.canceled:
            raise HTTPException(
                status_code=409,
                detail="Order is no longer active and cannot be canceled.",
            )
        return CancelResponse(
            canceled=True,
            order=OrderResponse.model_validate(result.order),
            reason=None,
        )

    @application.get("/api/book/{symbol}", response_model=BookResponse, tags=["market data"])
    def get_book(symbol: str, request: Request) -> BookResponse:
        require_user(request)
        service: SimulatorService = request.app.state.service
        require_symbol(symbol, service)
        return BookResponse.model_validate(service.book(symbol))

    @application.get("/api/trades", response_model=list[TradeResponse], tags=["market data"])
    def list_trades(
        request: Request,
        symbol: str | None = None,
        limit: int = Query(default=50, ge=1, le=500),
    ) -> list[TradeResponse]:
        require_user(request)
        service: SimulatorService = request.app.state.service
        if symbol is not None:
            require_symbol(symbol, service)
        return [
            TradeResponse.model_validate(trade)
            for trade in service.list_trades(symbol=symbol, limit=limit)
        ]

    @application.get("/api/metrics", response_model=MetricsResponse, tags=["dashboard"])
    def dashboard_metrics(request: Request, symbol: str = "DEMO") -> MetricsResponse:
        require_user(request)
        service: SimulatorService = request.app.state.service
        require_symbol(symbol, service)
        return MetricsResponse.model_validate(service.metrics(symbol))

    @application.get("/api/market/symbols", tags=["market data"])
    def market_symbols(request: Request, q: str = Query(default="", max_length=80)) -> list[dict[str, str]]:
        require_user(request)
        term = q.strip().casefold()
        return [
            {"symbol": item.symbol, "name": item.name, "exchange": item.exchange, "currency": item.currency}
            for item in INSTRUMENTS
            if not term or term in item.symbol.casefold() or term in item.name.casefold() or term in item.exchange.casefold()
        ]

    @application.get("/api/watchlist", tags=["watchlists"])
    def get_watchlist(request: Request) -> dict[str, object]:
        user = require_user(request)
        try:
            return database.get_watchlist(user["user_id"])
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Watchlist is temporarily unavailable") from exc

    @application.post("/api/watchlist/items", tags=["watchlists"])
    def add_watchlist_item(body: WatchlistItemCreate, request: Request) -> dict[str, object]:
        user = require_user(request)
        instrument = INSTRUMENT_BY_SYMBOL.get(body.symbol.upper())
        if instrument is None:
            raise HTTPException(status_code=422, detail="Unsupported stock symbol")
        try:
            return database.add_watchlist_item(user["user_id"], {
                "symbol": instrument.symbol, "name": instrument.name,
                "exchange": instrument.exchange, "currency": instrument.currency,
            })
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Watchlist change could not be saved") from exc

    @application.delete("/api/watchlist/items/{symbol}", tags=["watchlists"])
    def remove_watchlist_item(symbol: str, request: Request) -> dict[str, object]:
        user = require_user(request)
        if symbol.upper() not in INSTRUMENT_BY_SYMBOL:
            raise HTTPException(status_code=404, detail="Watchlist stock not found")
        try:
            return database.remove_watchlist_item(user["user_id"], symbol.upper())
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Watchlist change could not be saved") from exc

    @application.get("/api/market/quote/{symbol}", tags=["market data"])
    async def market_quote(symbol: str, request: Request) -> dict[str, object]:
        user = require_user(request)
        instrument = INSTRUMENT_BY_SYMBOL.get(symbol.upper())
        if instrument is None:
            raise HTTPException(status_code=404, detail="Unknown stock symbol")
        provider = request.app.state.market_data_provider
        if provider is None:
            raise HTTPException(status_code=503, detail="Market data is not configured. Set CHRONOSMATCH_TWELVEDATA_API_KEY on the backend.")
        try:
            result = await run_in_threadpool(provider.quote, instrument)
            try:
                source_time = datetime.fromisoformat(str(result["source_timestamp"]).replace("Z", "+00:00"))
                request.app.state.paper_service.process_market_price(
                    user["user_id"], instrument.symbol, instrument.currency,
                    float(result["price"]), source_time,
                )
            except PaperTradingError:
                # An old quote may be displayed as provider data, but it cannot
                # mark a paper position or trigger a paper limit fill.
                pass
            except PyMongoError as exc:
                logger.exception("Could not persist the paper mark/limit check for %s", instrument.symbol)
                raise HTTPException(status_code=503, detail="Quote received, but the paper account update could not be saved") from exc
            return result
        except MarketDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @application.get("/api/market/quotes", tags=["market data"])
    async def market_quotes(request: Request) -> dict[str, object]:
        require_user(request)
        provider = request.app.state.market_data_provider
        if provider is None:
            raise HTTPException(status_code=503, detail="Market data is not configured.")
        quotes = {}
        for inst in INSTRUMENTS:
            try:
                quotes[inst.symbol] = await run_in_threadpool(provider.quote, inst)
            except Exception:
                pass
        return quotes

    @application.get("/api/market/state/{exchange}", tags=["market data"])
    async def market_state(exchange: str, request: Request) -> dict[str, object]:
        require_user(request)
        normalized = exchange.strip().upper()
        supported_exchanges = {item.exchange for item in INSTRUMENTS}
        if normalized not in supported_exchanges:
            raise HTTPException(status_code=404, detail="Unsupported stock exchange")
        provider = request.app.state.market_data_provider
        if provider is None or not hasattr(provider, "market_state"):
            raise HTTPException(status_code=503, detail="Provider market-state data is unavailable")
        try:
            return await run_in_threadpool(provider.market_state, normalized)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except MarketDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @application.get("/api/market/candles/{symbol}", tags=["market data"])
    async def market_candles(
        symbol: str,
        request: Request,
        interval: str = Query(default="1day", max_length=8),
        outputsize: int = Query(default=500, ge=1, le=5000),
    ) -> dict[str, object]:
        require_user(request)
        instrument = INSTRUMENT_BY_SYMBOL.get(symbol.upper())
        if instrument is None:
            raise HTTPException(status_code=404, detail="Unknown stock symbol")
        provider = request.app.state.market_data_provider
        if provider is None:
            raise HTTPException(status_code=503, detail="Market data is not configured. Set CHRONOSMATCH_TWELVEDATA_API_KEY on the backend.")
        try:
            return await run_in_threadpool(provider.candles, instrument, interval, outputsize)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except MarketDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @application.get("/api/paper/account", response_model=PaperAccountResponse, tags=["paper trading"])
    def paper_account(request: Request, currency: Literal["INR", "USD"] = "INR") -> PaperAccountResponse:
        user = require_user(request)
        try:
            result = request.app.state.paper_service.get_account(user["user_id"], currency)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Paper account is temporarily unavailable") from exc
        except PaperTradingError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return PaperAccountResponse.model_validate(result)

    @application.get("/api/paper/orders", tags=["paper trading"])
    def paper_orders(request: Request, limit: int = Query(default=100, ge=1, le=500)) -> list[dict[str, object]]:
        user = require_user(request)
        try:
            return request.app.state.paper_service.orders(user["user_id"], limit)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Paper order history is temporarily unavailable") from exc

    @application.get("/api/paper/transactions", tags=["paper trading"])
    def paper_transactions(request: Request, limit: int = Query(default=100, ge=1, le=500)) -> list[dict[str, object]]:
        user = require_user(request)
        try:
            return request.app.state.paper_service.transactions(user["user_id"], limit)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Paper transaction history is temporarily unavailable") from exc

    @application.get("/api/paper/analytics", tags=["paper trading"])
    def paper_analytics(request: Request, currency: Literal["INR", "USD"] = "INR") -> dict[str, object]:
        user = require_user(request)
        try:
            return request.app.state.paper_service.analytics(user["user_id"], currency)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Paper portfolio analytics are temporarily unavailable") from exc
        except PaperTradingError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.post("/api/paper/orders", status_code=status.HTTP_201_CREATED, tags=["paper trading"])
    async def submit_paper_order(body: PaperOrderCreate, request: Request) -> dict[str, object]:
        user = require_user(request)
        instrument = INSTRUMENT_BY_SYMBOL.get(body.symbol.upper())
        if instrument is None:
            raise HTTPException(status_code=422, detail="Unsupported stock symbol")
        try:
            prior = request.app.state.repository.get_paper_order_by_idempotency(user["user_id"], body.idempotency_key)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Paper order status is temporarily unavailable") from exc
        if prior is not None:
            requested_limit = body.limit_price if body.order_type == "LIMIT" else None
            same_request = (
                prior.get("symbol") == instrument.symbol
                and prior.get("action") == body.action
                and prior.get("quantity") == body.quantity
                and prior.get("order_type") == body.order_type
                and prior.get("limit_price") == requested_limit
            )
            if not same_request:
                raise HTTPException(status_code=409, detail="Idempotency key has already been used for a different order")
            return prior
        reference_price = None
        source_time = None
        if body.order_type == "MARKET":
            provider = request.app.state.market_data_provider
            if provider is None:
                raise HTTPException(status_code=503, detail="Market data is not configured; market orders are blocked")
            try:
                quote = await run_in_threadpool(provider.quote, instrument)
                reference_price = float(quote["price"])
                source_time = datetime.fromisoformat(str(quote["source_timestamp"]).replace("Z", "+00:00"))
                try:
                    request.app.state.paper_service.process_market_price(
                        user["user_id"], instrument.symbol, instrument.currency, reference_price, source_time
                    )
                except PaperTradingError:
                    pass
                except PyMongoError as exc:
                    raise HTTPException(status_code=503, detail="Paper account state could not be updated; order was not submitted") from exc
            except MarketDataUnavailable as exc:
                raise HTTPException(status_code=503, detail="No trustworthy provider quote is available; market order was not placed") from exc
        try:
            return request.app.state.paper_service.submit_order(
                user_id=user["user_id"], symbol=instrument.symbol, currency=instrument.currency,
                action=body.action, quantity=body.quantity, order_type=body.order_type,
                idempotency_key=body.idempotency_key, reference_price=reference_price,
                source_timestamp=source_time, limit_price=body.limit_price,
            )
        except PaperTradingError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Paper order could not be persisted") from exc

    @application.post("/api/paper/orders/{order_id}/cancel", tags=["paper trading"])
    def cancel_paper_order(order_id: str, request: Request) -> dict[str, object]:
        user = require_user(request)
        try:
            return request.app.state.paper_service.cancel_order(user["user_id"], order_id)
        except PaperTradingError as exc:
            raise HTTPException(status_code=404 if "not found" in str(exc).lower() else 409, detail=str(exc)) from exc
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Paper order cancellation could not be persisted") from exc

    @application.post("/api/paper/positions/{position_id}/close", tags=["paper trading"])
    async def close_paper_position(position_id: str, body: PaperPositionClose, request: Request) -> dict[str, object]:
        user = require_user(request)
        try:
            prior = request.app.state.repository.get_paper_order_by_idempotency(user["user_id"], body.idempotency_key)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Paper close status is temporarily unavailable") from exc
        if prior is not None:
            if prior.get("position_id") != position_id or prior.get("quantity") != body.quantity or not str(prior.get("action", "")).startswith("CLOSE_"):
                raise HTTPException(status_code=409, detail="Idempotency key has already been used for a different close")
            return prior
        found = None
        try:
            for currency in ("INR", "USD"):
                account = request.app.state.repository.get_paper_account(user["user_id"], currency)
                if account:
                    found = next((p for p in account.get("positions", []) if p["position_id"] == position_id), None)
                if found:
                    break
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Paper position is temporarily unavailable") from exc
        if found is None:
            raise HTTPException(status_code=404, detail="Open paper position not found")
        instrument = INSTRUMENT_BY_SYMBOL.get(found["symbol"])
        provider = request.app.state.market_data_provider
        if instrument is None or provider is None:
            raise HTTPException(status_code=503, detail="Market data is unavailable; position close is blocked")
        try:
            quote = await run_in_threadpool(provider.quote, instrument)
            source_time = datetime.fromisoformat(str(quote["source_timestamp"]).replace("Z", "+00:00"))
            return request.app.state.paper_service.close_position(
                user_id=user["user_id"], position_id=position_id, quantity=body.quantity,
                reference_price=float(quote["price"]), source_timestamp=source_time,
                idempotency_key=body.idempotency_key,
            )
        except MarketDataUnavailable as exc:
            raise HTTPException(status_code=503, detail="No trustworthy provider quote is available; position remains open") from exc
        except PaperTradingError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Position close could not be persisted") from exc

    @application.get("/api/admin/market-data/status", tags=["administration"])
    def admin_market_data_status(request: Request) -> dict[str, object]:
        require_admin(request)
        provider = request.app.state.market_data_provider
        is_configured = False
        active_provider = provider
        if provider is not None:
            if hasattr(provider, "primary") and provider.primary is not None:
                is_configured = True
                active_provider = provider.primary
            elif isinstance(provider, TwelveDataProvider):
                is_configured = True
        return {
            "configured": is_configured,
            "provider": "Twelve Data" if is_configured else None,
            "data_mode": getattr(active_provider, "data_mode", "unknown") if is_configured else "unavailable",
            "exchange_data_modes": getattr(active_provider, "exchange_data_modes", {}) if is_configured else {},
            "supported_instruments": len(INSTRUMENTS),
            "exchanges": sorted({item.exchange for item in INSTRUMENTS}),
            "transport": "REST polling",
            "websocket_streaming": False,
            "credential_source": "backend environment only",
            "entitlement_verified": False,
        }

    @application.get("/api/admin/paper/summary", tags=["administration"])
    def admin_paper_summary(request: Request) -> dict[str, int]:
        require_admin(request)
        try:
            return database.admin_paper_summary()
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Paper trading summary is temporarily unavailable") from exc

    @application.get("/api/admin/paper/accounts", response_model=AdminPageResponse, tags=["administration"])
    def admin_paper_accounts(
        request: Request,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
    ) -> dict[str, object]:
        require_admin(request)
        try:
            result = database.admin_list_paper_accounts(page, page_size)
            for item in result["items"]:
                item.update(request.app.state.paper_service._snapshot(item))
            return result
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Paper accounts are temporarily unavailable") from exc

    @application.get("/api/admin/paper/orders", response_model=AdminPageResponse, tags=["administration"])
    def admin_paper_orders(
        request: Request,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
        search: str | None = Query(default=None, max_length=100),
        order_status: str | None = Query(default=None, alias="status", pattern="^(OPEN|FILLED|CANCELLED|REJECTED)$"),
        customer_id: str | None = Query(default=None, max_length=80),
    ) -> dict[str, object]:
        require_admin(request)
        try:
            return database.admin_list_paper_orders(page, page_size, search=search, status=order_status, customer_id=customer_id)
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Paper orders are temporarily unavailable") from exc

    @application.get("/api/admin/paper/settings", tags=["administration"])
    def admin_paper_settings(request: Request) -> dict[str, object]:
        require_admin(request)
        balances = request.app.state.paper_service.starting_balances
        return {"starting_balances": {key: float(value) for key, value in balances.items()}, "applies_to": "New paper accounts only"}

    @application.patch("/api/admin/paper/settings", tags=["administration"])
    def update_admin_paper_settings(body: PaperStartingBalancesUpdate, request: Request) -> dict[str, object]:
        admin = require_admin(request)
        try:
            values = {"INR": body.inr, "USD": body.usd}
            database.set_application_setting("paper_starting_balances", values)
            values = request.app.state.paper_service.configure_starting_balances(inr=body.inr, usd=body.usd)
            write_admin_audit(admin["user_id"], "paper.settings.update", "paper_settings", "starting_balances", "success", values)
            return {"starting_balances": values, "applies_to": "New paper accounts only"}
        except PaperTradingError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Paper trading settings could not be saved") from exc

    @application.post("/api/admin/paper/accounts/{customer_id}/{currency}/reset", tags=["administration"])
    def reset_admin_paper_account(customer_id: str, currency: Literal["INR", "USD"], body: ConfirmationRequest, request: Request) -> dict[str, object]:
        admin = require_admin(request)
        expected = f"RESET PAPER ACCOUNT {customer_id} {currency}"
        if body.confirmation != expected:
            raise HTTPException(status_code=400, detail=f'confirmation must be "{expected}"')
        try:
            customer = database.get_user_by_id(customer_id)
            if customer is None or customer.get("role", "CUSTOMER") != "CUSTOMER":
                raise HTTPException(status_code=404, detail="Customer account not found")
            result = request.app.state.paper_service.reset_account(customer_id, currency)
            write_admin_audit(admin["user_id"], "paper.account.reset", "paper_account", f"{customer_id}:{currency}", "success", {"currency": currency, "reset_count": result.get("reset_count", 0)})
            return {"message": "Paper account reset to its original virtual starting balance", "account": result}
        except PaperTradingError as exc:
            raise HTTPException(status_code=404 if "not found" in str(exc).lower() else 422, detail=str(exc)) from exc
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Paper account reset could not be persisted") from exc

    @application.post("/api/benchmarks", response_model=BenchmarkResponse, tags=["benchmarks"])
    def run_benchmark(body: BenchmarkRequest, request: Request) -> BenchmarkResponse:
        require_user(request)
        try:
            result = request.app.state.service.run_benchmark(body.order_count, body.parser_iterations)
        except PyMongoError as exc:
            raise HTTPException(
                status_code=503,
                detail="Benchmark completed but its result could not be saved.",
            ) from exc
        return BenchmarkResponse.model_validate(result)

    @application.get(
        "/api/benchmarks/latest",
        response_model=BenchmarkResponse | None,
        tags=["benchmarks"],
    )
    def latest_benchmark(request: Request) -> dict[str, object] | None:
        require_user(request)
        return request.app.state.service.latest_benchmark()

    @application.post("/api/demo", response_model=DemoResponse, tags=["simulator controls"])
    def load_demo(body: ConfirmationRequest, request: Request, symbol: str = "DEMO") -> DemoResponse:
        user = require_user(request)
        service: SimulatorService = request.app.state.service
        require_symbol(symbol, service)
        if body.confirmation != "LOAD DEMO":
            raise HTTPException(status_code=400, detail='confirmation must be "LOAD DEMO"')
        try:
            result = service.load_demo_data(symbol, owner_id=user["user_id"])
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Demo data could not be saved") from exc
        return DemoResponse.model_validate(result)

    @application.post("/api/reset", tags=["simulator controls"])
    def reset_simulator(body: ConfirmationRequest, request: Request) -> dict[str, str]:
        admin = require_admin(request)
        if body.confirmation != "RESET":
            raise HTTPException(status_code=400, detail='confirmation must be "RESET"')
        try:
            request.app.state.service.reset()
        except PyMongoError as exc:
            raise HTTPException(
                status_code=503,
                detail="Reset failed; simulator state was not replaced.",
            ) from exc
        write_admin_audit(admin["user_id"], "simulator.reset", "simulator", "all", "success")
        return {"message": "All local orders, trades, and benchmark runs were deleted."}

    @application.post(
        "/api/binary/messages",
        response_model=BinaryIngestResponse,
        tags=["binary feed"],
    )
    async def ingest_binary_message(request: Request) -> BinaryIngestResponse:
        user = require_user(request)
        raw_body = await request.body()
        service: SimulatorService = request.app.state.service
        try:
            message = parse_message(memoryview(raw_body))
        except BinaryParseError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if isinstance(message, NewOrder):
            require_symbol(message.symbol, service)
            try:
                result = await run_in_threadpool(
                    service.submit_order, message, owner_id=user["user_id"]
                )
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            except PyMongoError as exc:
                raise HTTPException(status_code=503, detail="Order could not be persisted") from exc
            return BinaryIngestResponse(
                message_type="new_order",
                submit_result=SubmitResponse(
                    order=OrderResponse.model_validate(result.order),
                    trades=[TradeResponse.model_validate(trade) for trade in result.trades],
                ),
            )

        if isinstance(message, CancelCommand):
            require_symbol(message.symbol, service)
            try:
                result = await run_in_threadpool(
                    service.cancel_order,
                    message.order_id,
                    expected_symbol=message.symbol,
                    owner_id=user["user_id"],
                )
            except PyMongoError as exc:
                raise HTTPException(status_code=503, detail="Cancellation could not be persisted") from exc
            if result.reason in ("unknown_order", "symbol_mismatch", "not_owner"):
                raise HTTPException(status_code=404, detail="Order not found for this symbol")
            if not result.canceled:
                raise HTTPException(status_code=409, detail="Order is not active")
            return BinaryIngestResponse(
                message_type="cancel_order",
                cancel_result=CancelResponse(
                    canceled=True,
                    order=OrderResponse.model_validate(result.order),
                ),
            )
        raise HTTPException(status_code=400, detail="Unsupported binary message")

    return application


app = create_app()
