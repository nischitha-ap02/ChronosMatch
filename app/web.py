"""FastAPI JSON API for the locally hosted ChronosMatch simulator."""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, HTTPException, Query, Request, status
from fastapi.responses import Response
from pymongo.errors import DuplicateKeyError, PyMongoError
from starlette.concurrency import run_in_threadpool

from .auth import (
    SESSION_COOKIE,
    SESSION_MAX_AGE_SECONDS,
    hash_password,
    hash_session_token,
    new_session_token,
    verify_password,
)
from .binary import BinaryParseError, CancelCommand, parse_message
from .order import NewOrder, OrderStatus
from .schemas import (
    BenchmarkRequest,
    BenchmarkResponse,
    BinaryIngestResponse,
    BookResponse,
    CancelResponse,
    ConfirmationRequest,
    CustomerSummaryResponse,
    DemoResponse,
    HealthResponse,
    AuthUserResponse,
    LoginRequest,
    MetricsResponse,
    OrderCreate,
    OrderResponse,
    SignupRequest,
    SubmitResponse,
    TradeResponse,
)
from .service import SimulatorService
from .settings import load_settings
from .storage import MongoRepository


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
            application.state.service = SimulatorService(database, symbols)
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

    def require_symbol(symbol: str, service: SimulatorService) -> None:
        if symbol not in service.supported_symbols:
            allowed = ", ".join(sorted(service.supported_symbols))
            raise HTTPException(
                status_code=422,
                detail=f"Unsupported symbol {symbol!r}. Supported symbols: {allowed}",
            )

    def require_user(request: Request) -> dict[str, str]:
        token = request.cookies.get(SESSION_COOKIE)
        if not token:
            raise HTTPException(status_code=401, detail="Sign in to use the simulator")
        user = request.app.state.repository.get_session_user(hash_session_token(token))
        if user is None:
            raise HTTPException(status_code=401, detail="Your session expired. Please sign in again")
        return user

    def set_session_cookie(response: Response, user_id: str) -> None:
        token = new_session_token()
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=SESSION_MAX_AGE_SECONDS)
        database.create_session(user_id, hash_session_token(token), expires_at)
        response.set_cookie(
            key=SESSION_COOKIE,
            value=token,
            max_age=SESSION_MAX_AGE_SECONDS,
            httponly=True,
            secure=False,
            samesite="lax",
            path="/",
        )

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
    def signup(body: SignupRequest, response: Response) -> AuthUserResponse:
        try:
            user = database.create_user(
                display_name=body.display_name,
                email=body.email,
                password_hash=hash_password(body.password),
            )
            set_session_cookie(response, user["user_id"])
        except DuplicateKeyError as exc:
            raise HTTPException(status_code=409, detail="An account with this email already exists") from exc
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Account could not be saved to local MongoDB") from exc
        return AuthUserResponse(**user)

    @application.post("/api/auth/login", response_model=AuthUserResponse, tags=["account"])
    def login(body: LoginRequest, response: Response) -> AuthUserResponse:
        try:
            user = database.get_user_by_email(body.email)
            if user is None or not verify_password(body.password, user["password_hash"]):
                raise HTTPException(status_code=401, detail="Email or password is incorrect")
            set_session_cookie(
                response,
                user["_id"],
            )
        except PyMongoError as exc:
            raise HTTPException(status_code=503, detail="Local sign-in service is unavailable") from exc
        return AuthUserResponse(
            user_id=user["_id"],
            display_name=user["display_name"],
            email=user["email"],
        )

    @application.get("/api/auth/me", response_model=AuthUserResponse, tags=["account"])
    def current_account(request: Request) -> AuthUserResponse:
        return AuthUserResponse(**require_user(request))

    @application.post("/api/auth/logout", tags=["account"])
    def logout(request: Request, response: Response) -> dict[str, str]:
        token = request.cookies.get(SESSION_COOKIE)
        if token:
            try:
                database.delete_session(hash_session_token(token))
            except PyMongoError as exc:
                raise HTTPException(status_code=503, detail="Could not close local session") from exc
        response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="lax")
        return {"message": "Signed out"}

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
                body.symbol, body.side, body.price_ticks, body.quantity, owner_id=user["user_id"]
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

    @application.get("/api/orders/{order_id}", response_model=OrderResponse, tags=["orders"])
    def get_order(order_id: str, request: Request) -> OrderResponse:
        require_user(request)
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
        require_user(request)
        if body.confirmation != "RESET":
            raise HTTPException(status_code=400, detail='confirmation must be "RESET"')
        try:
            request.app.state.service.reset()
        except PyMongoError as exc:
            raise HTTPException(
                status_code=503,
                detail="Reset failed; simulator state was not replaced.",
            ) from exc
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
