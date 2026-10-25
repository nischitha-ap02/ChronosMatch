import pytest

from app.binary import (
    MESSAGE_SIZE,
    BinaryParseError,
    CancelCommand,
    encode_cancel,
    encode_new_order,
    parse_message,
)
from app.order import NewOrder, Side


def test_new_order_round_trips_from_memoryview():
    expected = NewOrder("ORDER-1", Side.BUY, 12_345, 7, "DEMO")
    encoded = encode_new_order(expected)

    actual = parse_message(memoryview(bytearray(encoded)))

    assert len(encoded) == MESSAGE_SIZE
    assert actual == expected


def test_cancel_round_trips():
    actual = parse_message(memoryview(encode_cancel("DEMO", "ORDER-1")))

    assert actual == CancelCommand(symbol="DEMO", order_id="ORDER-1")


@pytest.mark.parametrize(
    "mutate",
    [
        lambda data: data.__setitem__(slice(0, 4), b"NOPE"),
        lambda data: data.__setitem__(4, 2),
        lambda data: data.__setitem__(5, 99),
        lambda data: data.__setitem__(30, 9),
        lambda data: data.__setitem__(6, 0),
    ],
)
def test_malformed_or_unsupported_messages_are_rejected(mutate):
    data = bytearray(encode_new_order(NewOrder("ORDER-1", Side.BUY, 100, 2, "DEMO")))
    mutate(data)

    with pytest.raises(BinaryParseError):
        parse_message(memoryview(data))


def test_truncated_and_oversized_buffers_are_rejected():
    encoded = encode_new_order(NewOrder("ORDER-1", Side.SELL, 100, 2, "DEMO"))

    with pytest.raises(BinaryParseError, match="exactly"):
        parse_message(encoded[:-1])
    with pytest.raises(BinaryParseError, match="exactly"):
        parse_message(encoded + b"x")


def test_cancel_rejects_nonzero_unused_fields():
    data = bytearray(encode_cancel("DEMO", "ORDER-1"))
    data[30] = 1

    with pytest.raises(BinaryParseError, match="unused fields"):
        parse_message(data)


def test_binary_encoder_checks_fixed_width_ascii_fields():
    with pytest.raises(ValueError, match="at most 8"):
        encode_new_order(NewOrder("ORDER-1", Side.BUY, 100, 1, "LONGSYMBOL"))
    with pytest.raises(ValueError, match="ASCII"):
        encode_cancel("DEMO", "ORDER-🙂")
