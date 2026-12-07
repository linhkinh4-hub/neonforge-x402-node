"""Pure-Python crypto technical indicators analyzer (Coinbase + Kraken fallback)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

USER_AGENT = "NeonForge-x402/2.0"
INTERVAL_SECONDS: dict[str, int] = {"15m": 900, "1h": 3600, "6h": 21600, "1d": 86400}
KRAKEN_PAIR_MAP: dict[str, str] = {
    "BTC": "XBTUSD",
    "SOL": "SOLUSD",
    "ETH": "ETHUSD",
    "BONK": "BONKUSD",
    "JUP": "JUPUSD",
    "LINK": "LINKUSD",
    "DOGE": "XDGUSD",
    "SUI": "SUIUSD",
    "AVAX": "AVAXUSD",
    "ADA": "ADAUSD",
    "XRP": "XXRPZUSD",
}


def _normalize_symbol(raw: str) -> tuple[str, str]:
    """Normalize ticker or pair string into (base_symbol, coinbase_pair)."""
    clean = raw.strip().upper().replace("/", "-")
    if not clean:
        raise ValueError("Missing crypto ticker symbol (e.g. SOL, BTC, ETH).")
    if "-" in clean:
        base, quote = clean.split("-", 1)
        if not base.isalnum() or not quote.isalnum():
            raise ValueError(f"Invalid pair format: {raw}")
        return base, f"{base}-{quote}"
    if not clean.isalnum() or len(clean) > 12:
        raise ValueError(f"Invalid symbol: {raw}")
    return clean, f"{clean}-USD"


def _fetch_json(url: str, timeout: int = 12) -> Any:
    """Fetch JSON payload from public market data endpoint."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Market API request failed ({url}): {exc}") from exc


def _fetch_candles_coinbase(pair: str, granularity: int) -> list[tuple[int, float, float, float, float, float]]:
    """Fetch OHLCV candles from Coinbase Exchange public API sorted oldest-first."""
    url = f"https://api.exchange.coinbase.com/products/{pair}/candles?granularity={granularity}"
    rows = _fetch_json(url)
    if not isinstance(rows, list):
        raise RuntimeError("Unexpected Coinbase candle payload.")
    candles = [(int(r[0]), float(r[3]), float(r[2]), float(r[1]), float(r[4]), float(r[5])) for r in rows if len(r) >= 6]
    candles.sort(key=lambda c: c[0])
    return candles


def _fetch_candles_kraken(symbol: str, interval_min: int) -> list[tuple[int, float, float, float, float, float]]:
    """Fetch OHLCV candles from Kraken public API as fallback."""
    kraken_pair = KRAKEN_PAIR_MAP.get(symbol, f"{symbol}USD")
    url = f"https://api.kraken.com/0/public/OHLC?pair={kraken_pair}&interval={interval_min}"
    payload = _fetch_json(url)
    if payload.get("error"):
        raise RuntimeError(f"Kraken error: {payload['error']}")
    result = payload.get("result") or {}
    series = next((v for k, v in result.items() if k != "last" and isinstance(v, list)), [])
    candles = [(int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[6])) for r in series if len(r) >= 7]
    candles.sort(key=lambda c: c[0])
    return candles


def _ema_series(values: list[float], period: int) -> list[float]:
    """Compute exponential moving average series."""
    if len(values) < period:
        raise ValueError(f"Need at least {period} data points for EMA({period}).")
    k = 2.0 / (period + 1)
    sma = sum(values[:period]) / period
    out = [sma]
    for price in values[period:]:
        out.append((price - out[-1]) * k + out[-1])
    return out


def _rsi_14(closes: list[float]) -> float:
    """Compute Wilder's 14-period Relative Strength Index."""
    period = 14
    deltas = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    avg_gain = sum(max(d, 0.0) for d in deltas[:period]) / period
    avg_loss = sum(abs(min(d, 0.0)) for d in deltas[:period]) / period
    for d in deltas[period:]:
        gain = max(d, 0.0)
        loss = abs(min(d, 0.0))
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 2)


def _macd(closes: list[float]) -> dict[str, float]:
    """Compute MACD(12, 26, 9) line, signal, and histogram."""
    ema12 = _ema_series(closes, 12)
    ema26 = _ema_series(closes, 26)
    offset = len(ema12) - len(ema26)
    macd_line_series = [ema12[i + offset] - ema26[i] for i in range(len(ema26))]
    signal_series = _ema_series(macd_line_series, 9)
    line_val = macd_line_series[-1]
    sig_val = signal_series[-1]
    return {"line": round(line_val, 6), "signal": round(sig_val, 6), "histogram": round(line_val - sig_val, 6)}


def compute_crypto_indicators(symbol: str, interval: str = "1h") -> dict[str, Any]:
    """Fetch live OHLCV candles and return EMA9/21, RSI14, MACD, and trend signal."""
    clean_int = (interval or "1h").strip().lower()
    if clean_int not in INTERVAL_SECONDS:
        raise ValueError(f"Unsupported interval '{interval}'. Choose one of: 15m, 1h, 6h, 1d.")
    base_sym, cb_pair = _normalize_symbol(symbol)
    granularity = INTERVAL_SECONDS[clean_int]

    source = "coinbase"
    try:
        candles = _fetch_candles_coinbase(cb_pair, granularity)
    except RuntimeError:
        source = "kraken"
        try:
            candles = _fetch_candles_kraken(base_sym, granularity // 60)
        except RuntimeError as exc:
            raise ValueError(f"Unsupported or unavailable crypto pair for '{symbol}': {exc}") from exc

    if len(candles) < 35:
        raise ValueError(f"Insufficient candle history for {base_sym} ({len(candles)} bars).")

    closes = [c[4] for c in candles]
    recent = candles[-24:]
    price = closes[-1]
    prev_24 = recent[0][1] or price
    ema9 = round(_ema_series(closes, 9)[-1], 6)
    ema21 = round(_ema_series(closes, 21)[-1], 6)
    rsi = _rsi_14(closes)
    macd_vals = _macd(closes)

    rsi_zone = "OVERSOLD" if rsi < 30 else ("OVERBOUGHT" if rsi > 70 else "NEUTRAL")
    if ema9 > ema21 and macd_vals["histogram"] > 0:
        trend = "BULLISH"
    elif ema9 < ema21 and macd_vals["histogram"] < 0:
        trend = "BEARISH"
    else:
        trend = "NEUTRAL"

    return {
        "symbol": base_sym,
        "pair": cb_pair,
        "interval": clean_int,
        "source": source,
        "price_usd": price,
        "change_24_bars_pct": round(((price - prev_24) / prev_24) * 100.0, 2) if prev_24 else 0.0,
        "high_24_bars": max(c[2] for c in recent),
        "low_24_bars": min(c[3] for c in recent),
        "ema_9": ema9,
        "ema_21": ema21,
        "rsi_14": rsi,
        "rsi_zone": rsi_zone,
        "macd": macd_vals,
        "trend_signal": trend,
    }
