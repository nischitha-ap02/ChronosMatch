"""Versioned fixed-width binary order messages.

The parser reads numeric fields directly from a memoryview using
``Struct.unpack_from``. Decoding the fixed-width ASCII identifiers still
creates small Python byte/string objects; this is not a zero-allocation path.
"""

import struct
from dataclasses import dataclass

from .order import NewOrder, Side


MAGIC = b"CHRM"
VERSION = 1
NEW_ORDER = 1
CANCEL_ORDER = 2
SIDE_BUY = 1
SIDE_SELL = 2
MESSAGE = struct.Struct("!4sBB8s16sBQI")
MESSAGE_SIZE = MESSAGE.size


class BinaryParseError(ValueError):
    """Raised for malformed, truncated, or unsupported wire messages."""


@dataclass(frozen=True, slots=True)
class CancelCommand:
    symbol: str
    order_id: str


def encode_new_order(order: NewOrder) -> bytes:
    """Encode a supported order using the v1 network-byte-order format."""
    symbol = _encode_field(order.symbol, 8, "symbol")
    order_id = _encode_field(order.order_id, 16, "order_id")
    if order.side is Side.BUY:
        side_code = SIDE_BUY
    elif order.side is Side.SELL:
        side_code = SIDE_SELL
    else:
        raise ValueError("side must be Side.BUY or Side.SELL")
    if type(order.price_ticks) is not int or not 0 < order.price_ticks < 2**64:
        raise ValueError("price_ticks must be in the unsigned 64-bit range")
    if type(order.quantity) is not int or not 0 < order.quantity < 2**32:
        raise ValueError("quantity must be in the unsigned 32-bit range")
    return MESSAGE.pack(
        MAGIC,
        VERSION,
        NEW_ORDER,
        symbol,
        order_id,
        side_code,
        order.price_ticks,
        order.quantity,
    )


def encode_cancel(symbol: str, order_id: str) -> bytes:
    """Encode a cancel request. Unused numeric fields must be zero."""
    return MESSAGE.pack(
        MAGIC,
        VERSION,
        CANCEL_ORDER,
        _encode_field(symbol, 8, "symbol"),
        _encode_field(order_id, 16, "order_id"),
        0,
        0,
        0,
    )


def parse_message(buffer: bytes | bytearray | memoryview) -> NewOrder | CancelCommand:
    """Parse one complete fixed-width v1 message without copying the input."""
    try:
        view = memoryview(buffer)
    except TypeError as exc:
        raise BinaryParseError("message must support the buffer protocol") from exc
    if not view.c_contiguous:
        raise BinaryParseError("message buffer must be contiguous")
    try:
        byte_view = view.cast("B") if view.format != "B" or view.ndim != 1 else view
    except (TypeError, ValueError) as exc:
        raise BinaryParseError("message buffer cannot be viewed as bytes") from exc
    if byte_view.nbytes != MESSAGE_SIZE:
        raise BinaryParseError(
            f"message must be exactly {MESSAGE_SIZE} bytes; received {byte_view.nbytes}"
        )

    magic, version, message_type, raw_symbol, raw_order_id, side_code, price, quantity = (
        MESSAGE.unpack_from(byte_view, 0)
    )
    if magic != MAGIC:
        raise BinaryParseError("invalid message magic")
    if version != VERSION:
        raise BinaryParseError(f"unsupported message version: {version}")
    symbol = _decode_field(raw_symbol, "symbol")
    order_id = _decode_field(raw_order_id, "order_id")

    if message_type == NEW_ORDER:
        if side_code == SIDE_BUY:
            side = Side.BUY
        elif side_code == SIDE_SELL:
            side = Side.SELL
        else:
            raise BinaryParseError(f"unsupported side code: {side_code}")
        if price == 0 or quantity == 0:
            raise BinaryParseError("new-order price and quantity must be positive")
        return NewOrder(order_id, side, price, quantity, symbol)

    if message_type == CANCEL_ORDER:
        if side_code != 0 or price != 0 or quantity != 0:
            raise BinaryParseError("cancel message contains nonzero unused fields")
        return CancelCommand(symbol=symbol, order_id=order_id)

    raise BinaryParseError(f"unsupported message type: {message_type}")


def _encode_field(value: str, width: int, name: str) -> bytes:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty ASCII string")
    try:
        encoded = value.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError(f"{name} must contain ASCII characters only") from exc
    if b"\0" in encoded or len(encoded) > width:
        raise ValueError(f"{name} must be at most {width} ASCII bytes and contain no NUL")
    return encoded.ljust(width, b"\0")


def _decode_field(value: bytes, name: str) -> str:
    stripped = value.rstrip(b"\0")
    if not stripped or b"\0" in stripped:
        raise BinaryParseError(f"invalid {name} field")
    try:
        return stripped.decode("ascii")
    except UnicodeDecodeError as exc:
        raise BinaryParseError(f"{name} must contain ASCII characters only") from exc
