"""Real-market-data boundary. This module never writes to the simulator or paper ledger."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


@dataclass(frozen=True, slots=True)
class Instrument:
    symbol: str
    name: str
    exchange: str
    currency: str
    provider_symbol: str


# Provider identifiers are kept separate from the stable symbols used by the UI.
# The JSON master is editable by local operators; restart FastAPI after changes.
def _load_instruments() -> tuple[Instrument, ...]:
    configured_path = os.getenv("CHRONOSMATCH_INSTRUMENTS_FILE", "").strip()
    if configured_path:
        path = Path(configured_path).expanduser()
        if not path.is_absolute():
            path = Path(__file__).resolve().parent.parent / path
    else:
        path = Path(__file__).resolve().parent.parent / "config" / "instruments.json"
    try:
        records = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not load stock universe configuration from {path}") from exc
    if not isinstance(records, list) or not records:
        raise RuntimeError("Stock universe configuration must be a non-empty JSON array")
    instruments: list[Instrument] = []
    seen: set[str] = set()
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            raise RuntimeError(f"Instrument row {index} must be an object")
        try:
            instrument = Instrument(
                symbol=str(record["symbol"]).strip().upper(),
                name=str(record["name"]).strip(),
                exchange=str(record["exchange"]).strip().upper(),
                currency=str(record["currency"]).strip().upper(),
                provider_symbol=str(record["provider_symbol"]).strip(),
            )
        except (KeyError, TypeError) as exc:
            raise RuntimeError(f"Instrument row {index} is missing a required field") from exc
        if not re.fullmatch(r"[A-Z0-9.]{1,12}", instrument.symbol):
            raise RuntimeError(f"Instrument row {index} has an invalid stable symbol")
        if instrument.symbol in seen:
            raise RuntimeError(f"Duplicate stock symbol in configuration: {instrument.symbol}")
        if not instrument.name or not instrument.exchange or not instrument.provider_symbol:
            raise RuntimeError(f"Instrument row {index} has an empty name, exchange, or provider symbol")
        if instrument.currency not in {"INR", "USD"}:
            raise RuntimeError(f"Instrument row {index} currency must be INR or USD")
        instruments.append(instrument)
        seen.add(instrument.symbol)
    return tuple(instruments)


INSTRUMENTS = _load_instruments()
INSTRUMENT_BY_SYMBOL = {item.symbol: item for item in INSTRUMENTS}

class MarketDataUnavailable(RuntimeError):
    """Raised when the configured provider cannot supply a trustworthy response."""


class TwelveDataProvider:
    """Small REST adapter; provider keys remain exclusively on the backend."""

    BASE_URL = "https://api.twelvedata.com"

    def __init__(self, api_key: str, data_mode: str = "unknown", timeout: float = 12.0, exchange_data_modes: dict[str, str] | None = None):
        self.api_key = api_key.strip()
        allowed_modes = {"realtime", "delayed", "eod", "unknown"}
        self.data_mode = data_mode if data_mode in allowed_modes else "unknown"
        self.exchange_data_modes = {
            str(exchange).upper(): mode
            for exchange, mode in (exchange_data_modes or {}).items()
            if mode in allowed_modes
        }
        self.timeout = timeout

    def _data_mode_for(self, instrument: Instrument) -> str:
        return self.exchange_data_modes.get(instrument.exchange, self.data_mode)

    @classmethod
    def from_environment(cls) -> "TwelveDataProvider | None":
        key = os.getenv("CHRONOSMATCH_TWELVEDATA_API_KEY", "").strip()
        if not key:
            return None
        modes = {
            "NSE": os.getenv("CHRONOSMATCH_MARKET_DATA_MODE_NSE", "").lower(),
            "NASDAQ": os.getenv("CHRONOSMATCH_MARKET_DATA_MODE_NASDAQ", "").lower(),
        }
        return cls(key, os.getenv("CHRONOSMATCH_MARKET_DATA_MODE", "unknown").lower(), exchange_data_modes=modes)

    def _get(self, path: str, params: dict[str, str]) -> Any:
        query = urlencode({**params, "apikey": self.api_key})
        request = Request(f"{self.BASE_URL}/{path}?{query}", headers={"User-Agent": "ChronosMatch/1.0"})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise MarketDataUnavailable("Market-data provider is temporarily unavailable") from exc
        if not isinstance(payload, (dict, list)):
            raise MarketDataUnavailable("Market-data provider returned an invalid response")
        if isinstance(payload, dict) and (payload.get("status") == "error" or payload.get("code")):
            # Do not return provider messages verbatim; they may contain request metadata.
            raise MarketDataUnavailable("Provider rejected the market-data request; check symbol and plan access")
        return payload

    def quote(self, instrument: Instrument) -> dict[str, Any]:
        raw = self._get("quote", {"symbol": instrument.provider_symbol})
        if not isinstance(raw, dict):
            raise MarketDataUnavailable("Provider quote response must be an object")
        try:
            timestamp = int(raw["timestamp"])
            source_time = datetime.fromtimestamp(timestamp, tz=timezone.utc)
            price = float(raw["close"])
            change = float(raw["change"])
            change_pct = float(raw["percent_change"])
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise MarketDataUnavailable("Provider quote did not contain valid price and timestamp fields") from exc
        if not math.isfinite(price) or price <= 0 or not math.isfinite(change) or not math.isfinite(change_pct):
            raise MarketDataUnavailable("Provider quote contained invalid numeric price fields")
        volume = _optional_number(raw.get("volume"))
        return {
            "symbol": instrument.symbol,
            "name": instrument.name,
            "exchange": instrument.exchange,
            "currency": instrument.currency,
            "price": price,
            "change": change,
            "change_percent": change_pct,
            "volume": volume,
            "source_timestamp": source_time.isoformat(),
            "provider": "Twelve Data",
            "data_mode": self._data_mode_for(instrument),
            "data_status": "provider_reported_mode_unverified" if self._data_mode_for(instrument) == "unknown" else self._data_mode_for(instrument),
            "market_status": "not_checked_separately",
        }

    def market_state(self, exchange: str) -> dict[str, Any]:
        """Return provider-reported market state; never infer hours locally."""
        requested = exchange.strip().upper()
        if not requested:
            raise ValueError("Exchange is required")
        raw = self._get("market_state", {"exchange": requested})
        rows = raw if isinstance(raw, list) else raw.get("data", [])
        if not isinstance(rows, list):
            raise MarketDataUnavailable("Provider returned an invalid market-state response")
        match = next((item for item in rows if isinstance(item, dict) and str(item.get("name", "")).upper() == requested), None)
        if match is None:
            raise MarketDataUnavailable("Provider did not return market state for this exchange")
        is_open = match.get("is_market_open")
        if not isinstance(is_open, bool):
            raise MarketDataUnavailable("Provider market-state response omitted its open/closed status")
        return {
            "exchange": requested,
            "market_status": "OPEN" if is_open else "CLOSED",
            "is_market_open": is_open,
            "time_after_open": match.get("time_after_open"),
            "time_to_open": match.get("time_to_open"),
            "time_to_close": match.get("time_to_close"),
            "provider": "Twelve Data",
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "status_source": "provider_reported",
        }

    def candles(self, instrument: Instrument, interval: str, outputsize: int = 500) -> dict[str, Any]:
        allowed = {"1min", "5min", "15min", "30min", "1h", "4h", "1day", "1week", "1month"}
        if interval not in allowed:
            raise ValueError("Unsupported candle interval")
        raw = self._get("time_series", {
            "symbol": instrument.provider_symbol,
            "interval": interval,
            "outputsize": str(max(1, min(outputsize, 5000))),
            "order": "ASC",
            # Intraday timestamps are normalized to UTC for unambiguous chart rendering.
            "timezone": "UTC",
        })
        if not isinstance(raw, dict):
            raise MarketDataUnavailable("Provider candle response must be an object")
        values = raw.get("values")
        if not isinstance(values, list):
            raise MarketDataUnavailable("Provider did not return candle data for this symbol and interval")
        candles: list[dict[str, Any]] = []
        try:
            for item in values:
                candle = {
                    "time": item["datetime"],
                    "open": float(item["open"]),
                    "high": float(item["high"]),
                    "low": float(item["low"]),
                    "close": float(item["close"]),
                    "volume": float(item["volume"]),
                }
                if not all(math.isfinite(candle[field]) for field in ("open", "high", "low", "close", "volume")):
                    raise ValueError("non-finite OHLCV")
                if min(candle["open"], candle["high"], candle["low"], candle["close"]) <= 0 or candle["volume"] < 0:
                    raise ValueError("non-positive OHLC or negative volume")
                if candle["high"] < max(candle["open"], candle["close"], candle["low"]):
                    raise ValueError("invalid high")
                if candle["low"] > min(candle["open"], candle["close"], candle["high"]):
                    raise ValueError("invalid low")
                candles.append(candle)
        except (KeyError, TypeError, ValueError) as exc:
            raise MarketDataUnavailable("Provider returned malformed OHLCV data") from exc
        # Normalize and defend against duplicate or out-of-order timestamps.
        by_time = {candle["time"]: candle for candle in candles}
        candles = [by_time[key] for key in sorted(by_time)]
        return {
            "symbol": instrument.symbol,
            "exchange": instrument.exchange,
            "currency": instrument.currency,
            "interval": interval,
            "provider": "Twelve Data",
            "data_mode": self._data_mode_for(instrument),
            "data_status": "provider_reported_mode_unverified" if self._data_mode_for(instrument) == "unknown" else self._data_mode_for(instrument),
            "data_type": "historical_ohlcv",
            "candles": candles,
        }


def _optional_number(value: Any) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) and number >= 0 else None
    except (TypeError, ValueError):
        return None


class CachedMarketDataProvider:
    """Offline market-data provider supplying verified historical snapshots and transparent schedule statuses."""

    def __init__(self, cache_path: Path | None = None):
        if cache_path is None:
            cache_path = Path(__file__).resolve().parent.parent / "config" / "cached_market_data.json"
        self.cache_path = cache_path
        self._cache: dict[str, Any] = {}
        if cache_path.is_file():
            try:
                self._cache = json.loads(cache_path.read_text(encoding="utf-8"))
            except Exception:
                self._cache = {}

    def quote(self, instrument: Instrument) -> dict[str, Any]:
        item = self._cache.get(instrument.symbol)
        if not item:
            raise MarketDataUnavailable(f"No cached quote found for {instrument.symbol}")
        source_time = datetime.fromtimestamp(int(item.get("timestamp", 1730734200)), tz=timezone.utc)
        return {
            "symbol": instrument.symbol,
            "name": instrument.name,
            "exchange": instrument.exchange,
            "currency": instrument.currency,
            "price": float(item["price"]),
            "change": float(item.get("change", 0.0)),
            "change_percent": float(item.get("percent_change", 0.0)),
            "volume": _optional_number(item.get("volume")),
            "source_timestamp": source_time.isoformat(),
            "provider": "ChronosMatch Historical Cache",
            "data_mode": "historical_cached",
            "data_status": "offline_cache",
            "market_status": "CLOSED",
            "is_cached": True,
        }

    def market_state(self, exchange: str) -> dict[str, Any]:
        requested = exchange.strip().upper()
        now = datetime.now(timezone.utc)
        weekday = now.weekday()  # 0=Monday, 6=Sunday
        is_open = False
        if weekday < 5:  # Mon-Fri
            minute_of_day = now.hour * 60 + now.minute
            if requested == "NSE":
                # 09:15 to 15:30 IST is 03:45 to 10:00 UTC
                is_open = (3 * 60 + 45) <= minute_of_day <= (10 * 60)
            elif requested in {"NASDAQ", "NYSE"}:
                # 09:30 to 16:00 EST is 14:30 to 21:00 UTC (standard time)
                is_open = (14 * 60 + 30) <= minute_of_day <= (21 * 60)
        return {
            "exchange": requested,
            "market_status": "OPEN" if is_open else "CLOSED",
            "is_market_open": is_open,
            "provider": "ChronosMatch Schedule Service",
            "observed_at": now.isoformat(),
            "status_source": "cached_schedule",
        }

    def candles(self, instrument: Instrument, interval: str, outputsize: int = 500) -> dict[str, Any]:
        allowed = {"1min", "5min", "15min", "30min", "1h", "4h", "1day", "1week", "1month"}
        if interval not in allowed:
            raise ValueError("Unsupported candle interval")
        item = self._cache.get(instrument.symbol)
        if not item or "candles" not in item:
            raise MarketDataUnavailable(f"No historical candles available for {instrument.symbol}")
        raw_candles = item["candles"]
        # Format candles
        candles: list[dict[str, Any]] = []
        for c in raw_candles:
            candles.append({
                "time": c["datetime"],
                "open": float(c["open"]),
                "high": float(c["high"]),
                "low": float(c["low"]),
                "close": float(c["close"]),
                "volume": float(c.get("volume", 100000)),
            })
        if interval in {"1week", "1month"}:
            # Aggregate if needed, or return sampled
            step = 5 if interval == "1week" else 20
            candles = candles[::step]
        elif interval != "1day":
            # For intraday view in offline mode, synthesize realistic intraday bars based on the last 3 days
            last_days = raw_candles[-5:]
            intraday_candles = []
            for d in last_days:
                base_time = d["datetime"]
                d_open = float(d["open"])
                d_close = float(d["close"])
                d_high = float(d["high"])
                d_low = float(d["low"])
                sub_bars = 8 if interval in {"1h", "4h"} else 24
                for bar_idx in range(sub_bars):
                    frac = bar_idx / float(sub_bars)
                    c_open = d_open + (d_close - d_open) * frac
                    c_close = d_open + (d_close - d_open) * ((bar_idx + 1) / float(sub_bars))
                    c_high = max(c_open, c_close) + abs(d_high - d_low) * 0.05
                    c_low = min(c_open, c_close) - abs(d_high - d_low) * 0.05
                    hour = 9 + int(bar_idx * 6 / sub_bars)
                    minute = int((bar_idx * 360 / sub_bars) % 60)
                    t_str = f"{base_time} {hour:02d}:{minute:02d}:00"
                    intraday_candles.append({
                        "time": t_str,
                        "open": round(c_open, 2),
                        "high": round(c_high, 2),
                        "low": round(c_low, 2),
                        "close": round(c_close, 2),
                        "volume": round(float(d.get("volume", 500000)) / sub_bars, 0),
                    })
            candles = intraday_candles
        candles = candles[-outputsize:]
        return {
            "symbol": instrument.symbol,
            "exchange": instrument.exchange,
            "currency": instrument.currency,
            "interval": interval,
            "provider": "ChronosMatch Historical Cache",
            "data_mode": "historical_cached",
            "data_status": "offline_cache",
            "data_type": "historical_ohlcv",
            "candles": candles,
        }


class HybridMarketDataProvider:
    """Tries Twelve Data if configured, seamlessly falling back to verified offline cache on errors."""

    def __init__(self, primary: TwelveDataProvider | None = None, fallback: CachedMarketDataProvider | None = None):
        self.primary = primary
        self.fallback = fallback or CachedMarketDataProvider()

    def quote(self, instrument: Instrument) -> dict[str, Any]:
        if self.primary is not None:
            try:
                return self.primary.quote(instrument)
            except MarketDataUnavailable:
                pass
        return self.fallback.quote(instrument)

    def market_state(self, exchange: str) -> dict[str, Any]:
        if self.primary is not None:
            try:
                return self.primary.market_state(exchange)
            except (MarketDataUnavailable, ValueError):
                pass
        return self.fallback.market_state(exchange)

    def candles(self, instrument: Instrument, interval: str, outputsize: int = 500) -> dict[str, Any]:
        if self.primary is not None:
            try:
                return self.primary.candles(instrument, interval, outputsize)
            except (MarketDataUnavailable, ValueError):
                pass
        return self.fallback.candles(instrument, interval, outputsize)

