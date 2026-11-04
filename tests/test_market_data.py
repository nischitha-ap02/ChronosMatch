import pytest
from app.market_data import (
    INSTRUMENT_BY_SYMBOL,
    MarketDataUnavailable,
    TwelveDataProvider,
)


class StubProvider(TwelveDataProvider):
    def __init__(self, payload):
        super().__init__("test-key", "unknown")
        self.payload = payload
        self.last_request = None

    def _get(self, path, params):
        self.last_request = (path, params)
        return self.payload


def test_stock_universe_contains_requested_indian_and_us_equities():
    assert {"RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK", "SBIN", "WIPRO", "ITC"} <= set(INSTRUMENT_BY_SYMBOL)
    assert {"AAPL", "MSFT", "TSLA", "NVDA", "AMZN", "GOOGL", "META"} <= set(INSTRUMENT_BY_SYMBOL)
    assert "ETH-USD" not in INSTRUMENT_BY_SYMBOL


def test_candles_are_validated_and_sorted_ascending():
    provider = StubProvider({"values": [
        {"datetime": "2026-01-02", "open": "12", "high": "14", "low": "11", "close": "13", "volume": "100"},
        {"datetime": "2026-01-01", "open": "10", "high": "12", "low": "9", "close": "11", "volume": "90"},
    ]})
    result = provider.candles(INSTRUMENT_BY_SYMBOL["AAPL"], "1day")
    assert [row["time"] for row in result["candles"]] == ["2026-01-01", "2026-01-02"]
    assert result["provider"] == "Twelve Data"
    assert result["data_status"] == "provider_reported_mode_unverified"
    assert provider.last_request[1]["timezone"] == "UTC"


def test_candles_reject_invalid_ohlc():
    provider = StubProvider({"values": [
        {"datetime": "2026-01-01", "open": "10", "high": "8", "low": "9", "close": "11", "volume": "90"},
    ]})
    try:
        provider.candles(INSTRUMENT_BY_SYMBOL["AAPL"], "1day")
    except MarketDataUnavailable:
        pass
    else:
        raise AssertionError("invalid OHLC candle must be rejected")


def test_unknown_interval_is_rejected():
    provider = StubProvider({"values": []})
    try:
        provider.candles(INSTRUMENT_BY_SYMBOL["AAPL"], "7min")
    except ValueError:
        pass
    else:
        raise AssertionError("unsupported interval must be rejected")


def test_intraday_candles_request_utc_timezone():
    provider = StubProvider({"values": [
        {"datetime": "2026-01-02 09:30:00", "open": "12", "high": "14", "low": "11", "close": "13", "volume": "100"},
    ]})
    result = provider.candles(INSTRUMENT_BY_SYMBOL["AAPL"], "5min")
    assert result["candles"][0]["time"] == "2026-01-02 09:30:00"
    assert provider.last_request[1]["timezone"] == "UTC"


def test_market_state_uses_provider_reported_open_closed_value(monkeypatch):
    from app.market_data import TwelveDataProvider

    provider = TwelveDataProvider("test-key")
    monkeypatch.setattr(provider, "_get", lambda path, params: [
        {"name": "NASDAQ", "is_market_open": False, "time_to_open": "13:00:00", "time_to_close": "00:00:00"}
    ])
    result = provider.market_state("NASDAQ")
    assert result["market_status"] == "CLOSED"
    assert result["status_source"] == "provider_reported"
    assert result["time_to_open"] == "13:00:00"


def test_market_state_rejects_missing_exchange_status(monkeypatch):
    from app.market_data import MarketDataUnavailable, TwelveDataProvider

    provider = TwelveDataProvider("test-key")
    monkeypatch.setattr(provider, "_get", lambda path, params: [])
    with pytest.raises(MarketDataUnavailable):
        provider.market_state("NSE")


def test_exchange_specific_data_mode_overrides_global_mode():
    from app.market_data import TwelveDataProvider

    provider = TwelveDataProvider(
        "test-key", data_mode="unknown", exchange_data_modes={"NSE": "eod", "NASDAQ": "realtime"}
    )
    assert provider._data_mode_for(INSTRUMENT_BY_SYMBOL["RELIANCE"]) == "eod"
    assert provider._data_mode_for(INSTRUMENT_BY_SYMBOL["AAPL"]) == "realtime"


def test_invalid_non_object_quote_and_candle_payloads_are_unavailable():
    from app.market_data import MarketDataUnavailable, TwelveDataProvider

    provider = StubProvider([{"timestamp": 1, "close": "100"}])
    with pytest.raises(MarketDataUnavailable):
        provider.quote(INSTRUMENT_BY_SYMBOL["AAPL"])
    provider = StubProvider({"timestamp": 1, "close": "100", "change": "0"})
    with pytest.raises(MarketDataUnavailable):
        provider.quote(INSTRUMENT_BY_SYMBOL["AAPL"])
    with pytest.raises(MarketDataUnavailable):
        provider.candles(INSTRUMENT_BY_SYMBOL["AAPL"], "1day")


def test_quote_returns_provider_price_change_and_source_timestamp_without_defaults():
    provider = StubProvider({
        "timestamp": 1793790000,
        "close": "251.40",
        "change": "2.10",
        "percent_change": "0.84",
        "volume": "123456",
    })
    result = provider.quote(INSTRUMENT_BY_SYMBOL["AAPL"])
    assert result["price"] == 251.4
    assert result["change"] == 2.1
    assert result["change_percent"] == 0.84
    assert result["volume"] == 123456
    assert result["data_mode"] == "unknown"
    assert result["data_status"] == "provider_reported_mode_unverified"
    assert result["source_timestamp"].endswith("+00:00")
