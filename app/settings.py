"""Environment-based settings for the local simulator."""

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from pymongo.errors import ConfigurationError
from pymongo.uri_parser import parse_uri


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SYMBOLS = ("DEMO", "AAPL", "MSFT", "ETH-USD")


@dataclass(frozen=True, slots=True)
class Settings:
    mongodb_uri: str
    mongodb_database: str
    supported_symbols: frozenset[str]
    host: str = "127.0.0.1"
    port: int = 8000


def load_settings() -> Settings:
    """Load local ``.env`` values without overriding explicit shell variables."""
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    raw_symbols = os.getenv("CHRONOSMATCH_SYMBOLS")
    symbols = (
        tuple(part.strip().upper() for part in raw_symbols.split(",") if part.strip())
        if raw_symbols is not None
        else DEFAULT_SYMBOLS
    )
    if not symbols or any(not 1 <= len(symbol) <= 8 for symbol in symbols):
        raise ValueError("CHRONOSMATCH_SYMBOLS must contain symbols of 1 to 8 characters")

    try:
        port = int(os.getenv("CHRONOSMATCH_PORT", "8000"))
    except ValueError as exc:
        raise ValueError("CHRONOSMATCH_PORT must be an integer") from exc
    if not 1 <= port <= 65535:
        raise ValueError("CHRONOSMATCH_PORT must be between 1 and 65535")

    database = os.getenv("CHRONOSMATCH_MONGODB_DATABASE", "chronosmatch").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,63}", database) or database.lower() in {
        "admin", "config", "local"
    }:
        raise ValueError("CHRONOSMATCH_MONGODB_DATABASE must be a safe application database name")

    uri = os.getenv("CHRONOSMATCH_MONGODB_URI", "mongodb://127.0.0.1:27017").strip()
    if not uri.startswith("mongodb://"):
        raise ValueError("CHRONOSMATCH_MONGODB_URI must be a local mongodb:// URI")
    try:
        nodes = parse_uri(uri)["nodelist"]
    except (ConfigurationError, ValueError) as exc:
        raise ValueError("CHRONOSMATCH_MONGODB_URI must be a valid local MongoDB URI") from exc
    allowed_hosts = {"localhost", "127.0.0.1", "::1"}
    if not nodes or any(host.lower().strip("[]") not in allowed_hosts for host, _port in nodes):
        raise ValueError("CHRONOSMATCH_MONGODB_URI must point only to localhost")

    return Settings(
        mongodb_uri=uri,
        mongodb_database=database,
        supported_symbols=frozenset(symbols),
        host="127.0.0.1",
        port=port,
    )
