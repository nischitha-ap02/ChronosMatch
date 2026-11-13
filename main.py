from fastapi import FastAPI, Path, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from pathlib import Path as FilePath
from typing import Literal

from app.order import Order
from app.engine import MatchingEngine


app = FastAPI(
    title="ChronosMatch API",
    description="Learning High-Frequency Trading Order Matching Engine",
    version="1.0.0"
)

engine = MatchingEngine()
order_id_counter = 1

BASE_DIR = FilePath(__file__).resolve().parent


class OrderRequest(BaseModel):
    side: Literal["BUY", "SELL"]
    price: float = Field(gt=0)
    quantity: int = Field(gt=0)
    symbol: str = Field(min_length=1)


# Dashboard
@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(
        BASE_DIR / "templates" / "index.html"
    )


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }


@app.post("/orders")
def create_order(order_data: OrderRequest):
    global order_id_counter

    order = Order(
        order_id=order_id_counter,
        side=order_data.side,
        price=order_data.price,
        quantity=order_data.quantity,
        symbol=order_data.symbol.upper()
    )

    order_id_counter += 1

    engine.submit_order(order)

    return {
        "message": "Order submitted successfully",
        "order_id": order.order_id,
        "side": order.side,
        "price": order.price,
        "remaining_quantity": order.quantity,
        "symbol": order.symbol,
        "trades": engine.trades,
        "timestamp": order.timestamp
    }


@app.get("/orders/buy")
def get_buy_orders():
    return engine.buy_orders


@app.get("/orders/sell")
def get_sell_orders():
    return engine.sell_orders


@app.get("/trades")
def get_trades():
    return engine.trades


@app.get("/trades/{trade_id}")
def get_trade(trade_id: int = Path(..., description ="The ID of the trade to retrieve")):
    for trade in engine.trades:
        if trade["trade_id"] == trade_id:
            return trade

    raise HTTPException(
        status_code=404,
        detail="Trade not found"
    )
