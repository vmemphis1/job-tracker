"""Daily ECB reference rates, quoted in units of each currency per euro."""
import math
import threading
import time
from datetime import date
from xml.etree import ElementTree

import httpx

from app.database import db_session, load_setting, save_setting


ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
CURRENCIES = {"AUD", "USD", "GBP", "CAD", "NZD", "SGD", "INR"}


def fetch_rates() -> dict:
    response = httpx.get(ECB_URL, timeout=6, follow_redirects=False)
    response.raise_for_status()
    root = ElementTree.fromstring(response.content)
    day = root.find(".//{*}Cube[@time]")
    if day is None:
        raise ValueError("Missing exchange rate date")
    rates = {"EUR": 1.0}
    for entry in day:
        code = entry.get("currency")
        if code in CURRENCIES:
            value = float(entry.get("rate", "0"))
            if math.isfinite(value) and value > 0:
                rates[code] = value
    if not CURRENCIES.issubset(rates):
        raise ValueError("Incomplete exchange rates")
    return {"date": date.fromisoformat(day.get("time")).isoformat(), "rates": rates}


def cached_rates() -> dict:
    with db_session() as conn:
        cached = load_setting(conn, "exchange_rates")
    now = time.time()
    if now < cached.get("retry_at", 0):
        return cached
    try:
        latest = fetch_rates()
        if latest["date"] >= cached.get("date", ""):
            cached = latest
        cached["retry_at"] = now + 86400
    except (httpx.HTTPError, ValueError, ElementTree.ParseError):
        # Keep the last successful rates during an outage, then retry in an hour.
        cached["retry_at"] = now + 3600
    with db_session() as conn:
        save_setting(conn, "exchange_rates", cached)
    return cached


class ScanRates:
    """Load one snapshot across the scan's workers on the first foreign salary."""

    def __init__(self):
        self.snapshot = None
        self._lock = threading.Lock()

    def convert(self, amount: float, currency: str, target: str) -> float | None:
        if currency == target:
            return amount
        with self._lock:
            if self.snapshot is None:
                self.snapshot = cached_rates()
        rates = self.snapshot.get("rates", {})
        if currency not in rates or target not in rates:
            return None
        return round(amount * rates[target] / rates[currency], 2)
