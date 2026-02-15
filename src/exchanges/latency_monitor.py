"""
Exchange latency benchmarking module.

Measures REST round-trip time (RTT) to each exchange using lightweight public
API calls (fetch_ticker).  Tracks history in a fixed-size deque and computes
rolling statistics (min, max, mean, median, p95, p99, stddev).

Uses time.perf_counter() for microsecond-resolution timing unaffected by
system clock adjustments.

Usage:
    monitor = LatencyMonitor()
    rtt = monitor.ping('binance')          # single measurement (ms)
    results = monitor.ping_all()           # {exchange: rtt_ms}
    stats = monitor.get_stats('binance')   # {min, max, mean, median, p95, ...}
"""

import time
import statistics
from collections import deque
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np
import ccxt


class LatencyMonitor:
    """Measures and tracks REST round-trip latency to cryptocurrency exchanges."""

    # Exchange factory functions — public endpoints, no API key needed.
    # Uses Binance.US (binance global is geo-blocked in the US).
    EXCHANGES = {
        'binance_us': lambda: ccxt.binanceus({'enableRateLimit': True}),
        'coinbase':   lambda: ccxt.coinbase({'enableRateLimit': True}),
        'kraken':     lambda: ccxt.kraken({'enableRateLimit': True}),
    }

    # Preferred ticker symbol per exchange (must be listed on the exchange)
    _TICKER_SYMBOL = {
        'binance_us': 'BTC/USDT',
        'coinbase':   'BTC/USD',
        'kraken':     'BTC/USD',
    }

    def __init__(self, history_size: int = 200):
        """
        Args:
            history_size: Maximum number of measurements to keep per exchange.
                          Older entries are automatically evicted.
        """
        self._history: Dict[str, deque] = {
            name: deque(maxlen=history_size) for name in self.EXCHANGES
        }
        self._exchange_objs: Dict[str, ccxt.Exchange] = {}

    # ── Internal helpers ──────────────────────────────────────────────────

    def _get_exchange(self, name: str) -> ccxt.Exchange:
        """Lazy-initialise and cache exchange objects."""
        if name not in self._exchange_objs:
            factory = self.EXCHANGES.get(name)
            if factory is None:
                raise ValueError(f"Unknown exchange: {name}")
            self._exchange_objs[name] = factory()
        return self._exchange_objs[name]

    # ── Public API ────────────────────────────────────────────────────────

    def ping(self, name: str) -> Optional[float]:
        """
        Measure a single REST round-trip time to *name* in milliseconds.

        Calls fetch_ticker (lightweight public endpoint) and times the
        full cycle: DNS + TCP + TLS + HTTP request/response + JSON parse.

        Returns RTT in ms, or None if the exchange is unreachable.
        """
        try:
            exc = self._get_exchange(name)
            symbol = self._TICKER_SYMBOL.get(name, 'BTC/USDT')

            t0 = time.perf_counter()
            exc.fetch_ticker(symbol)
            rtt_ms = (time.perf_counter() - t0) * 1000

            self._history[name].append({
                'timestamp': datetime.now().isoformat(),
                'rtt_ms': rtt_ms,
            })
            return rtt_ms

        except Exception:
            # Record failure as None — dashboard shows "unreachable"
            self._history[name].append({
                'timestamp': datetime.now().isoformat(),
                'rtt_ms': None,
            })
            return None

    def ping_all(self) -> Dict[str, Optional[float]]:
        """Ping every configured exchange. Returns ``{name: rtt_ms}``."""
        results = {}
        for name in self.EXCHANGES:
            results[name] = self.ping(name)
        return results

    def get_stats(self, name: str) -> Optional[Dict]:
        """
        Compute rolling statistics for *name*.

        Returns dict with keys: min, max, mean, median, p95, p99, stddev,
        count.  Returns None if no successful measurements exist yet.
        """
        if name not in self._history:
            return None

        rtts = [h['rtt_ms'] for h in self._history[name] if h['rtt_ms'] is not None]
        if not rtts:
            return None

        return {
            'min':    round(min(rtts), 1),
            'max':    round(max(rtts), 1),
            'mean':   round(statistics.mean(rtts), 1),
            'median': round(statistics.median(rtts), 1),
            'p95':    round(float(np.percentile(rtts, 95)), 1),
            'p99':    round(float(np.percentile(rtts, 99)), 1),
            'stddev': round(statistics.stdev(rtts), 1) if len(rtts) >= 2 else 0.0,
            'count':  len(rtts),
        }

    def get_all_stats(self) -> Dict[str, Optional[Dict]]:
        """Return stats for every exchange."""
        return {name: self.get_stats(name) for name in self.EXCHANGES}

    def get_history(self, name: str) -> List[Dict]:
        """Return list of ``{timestamp, rtt_ms}`` dicts for *name*."""
        if name not in self._history:
            return []
        return list(self._history[name])

    def get_all_history(self) -> Dict[str, List[Dict]]:
        """Return history for every exchange."""
        return {name: self.get_history(name) for name in self.EXCHANGES}
