"""
Real-time WebSocket manager for multiple cryptocurrency exchanges.

Connects to Binance, Coinbase, and Kraken WebSocket feeds for live order book data.
Handles reconnection with exponential backoff and tracks message throughput.

Supported exchanges:
    - Binance:  depth5@1000ms streams (full top-5 snapshots, no delta mgmt needed)
    - Coinbase: level2_batch channel (snapshot + delta updates, local book maintained)
    - Kraken:   book channel depth=10 (snapshot + delta updates, local book maintained)
"""

import json
import ssl
import threading
import time
import logging
from typing import Dict, List, Callable, Optional
from collections import defaultdict

import websocket

logger = logging.getLogger(__name__)


# ────────────────────────────────────────────────────────────────────────────
# Local Order Book (for exchanges that send deltas instead of full snapshots)
# ────────────────────────────────────────────────────────────────────────────

class LocalOrderBook:
    """
    Maintains a local order book built from WebSocket snapshots and delta updates.
    Used for Coinbase and Kraken where the feed sends incremental changes.
    """

    def __init__(self):
        self.bids: Dict[float, float] = {}   # price -> size
        self.asks: Dict[float, float] = {}   # price -> size
        self._initialized = False

    @property
    def is_initialized(self) -> bool:
        return self._initialized

    def apply_snapshot(self, bids: list, asks: list):
        """Replace the entire book with a full snapshot."""
        self.bids = {float(p): float(s) for p, s in bids}
        self.asks = {float(p): float(s) for p, s in asks}
        self._initialized = True

    def apply_delta(self, side: str, price: float, size: float):
        """Apply a single delta update. Size of 0 means remove that price level."""
        price, size = float(price), float(size)
        book = self.bids if side in ('buy', 'bid') else self.asks
        if size == 0:
            book.pop(price, None)
        else:
            book[price] = size

    def get_top_levels(self, n: int = 5):
        """Return top N bid/ask levels as [[price, size], ...]."""
        top_bids = sorted(self.bids.items(), reverse=True)[:n]
        top_asks = sorted(self.asks.items())[:n]
        return (
            [[p, s] for p, s in top_bids],
            [[p, s] for p, s in top_asks],
        )


# ────────────────────────────────────────────────────────────────────────────
# Symbol Mapping Helpers (each exchange uses different pair notation)
# ────────────────────────────────────────────────────────────────────────────

def _to_binance_ws(symbol: str) -> str:
    """BTC/USDT -> btcusdt"""
    return symbol.replace('/', '').lower()


def _to_coinbase_ws(symbol: str) -> str:
    """BTC/USDT -> BTC-USDT"""
    return symbol.replace('/', '-')


def _from_coinbase_ws(symbol: str) -> str:
    """BTC-USDT -> BTC/USDT"""
    return symbol.replace('-', '/')


# Kraken uses XBT instead of BTC
_STANDARD_TO_KRAKEN = {'BTC': 'XBT'}
_KRAKEN_TO_STANDARD = {'XBT': 'BTC'}


def _to_kraken_ws(symbol: str) -> str:
    """BTC/USDT -> XBT/USDT"""
    base, quote = symbol.split('/')
    base = _STANDARD_TO_KRAKEN.get(base, base)
    quote = _STANDARD_TO_KRAKEN.get(quote, quote)
    return f"{base}/{quote}"


def _from_kraken_ws(pair: str) -> str:
    """XBT/USDT -> BTC/USDT"""
    base, quote = pair.split('/')
    base = _KRAKEN_TO_STANDARD.get(base, base)
    quote = _KRAKEN_TO_STANDARD.get(quote, quote)
    return f"{base}/{quote}"


# ────────────────────────────────────────────────────────────────────────────
# WebSocket Manager
# ────────────────────────────────────────────────────────────────────────────

class WebSocketManager:
    """
    Manages concurrent WebSocket connections to multiple crypto exchanges.

    Provides a unified interface to access real-time order book data,
    compatible with the existing CurrencyGraph.build_from_order_books() method.

    Features:
        - Binance depth streams (full top-5 snapshots every second)
        - Coinbase level2_batch book management (snapshot + deltas)
        - Kraken book channel management (snapshot + deltas)
        - Automatic reconnection with exponential backoff
        - Thread-safe order book access
        - Message throughput monitoring (messages/second)

    Usage:
        ws = WebSocketManager()
        ws.start(['binance', 'coinbase', 'kraken'], ['BTC/USDT', 'ETH/USDT'])
        ws.wait_for_data()
        books = ws.get_order_books()   # same format as OrderBookManager
        ws.stop()
    """

    # WebSocket endpoints
    BINANCE_WS_URL = "wss://stream.binance.com:9443/stream"
    BINANCE_US_WS_URL = "wss://stream.binance.us:9443/stream"
    COINBASE_WS_URL = "wss://ws-feed.exchange.coinbase.com"
    KRAKEN_WS_URL = "wss://ws.kraken.com"

    def __init__(self, on_update: Optional[Callable] = None):
        """
        Args:
            on_update: Optional callback fired on every order book update.
                       Signature: callback(exchange, symbol, order_book_dict)
        """
        self.on_update = on_update
        self.running = False

        # Thread-safe order book storage
        # Key format: "exchange_BASE/QUOTE" (e.g., "binance_BTC/USDT")
        self._order_books: Dict[str, dict] = {}
        self._lock = threading.Lock()

        # Local order book managers for delta-based exchanges (Coinbase, Kraken)
        self._local_books: Dict[str, LocalOrderBook] = {}

        # WebSocketApp references (for clean shutdown)
        self._ws_apps: Dict[str, websocket.WebSocketApp] = {}

        # Throughput tracking
        self._msg_count = 0
        self._msg_count_lock = threading.Lock()
        self._throughput_history: List[float] = []
        self._last_throughput_ts = time.time()
        self.messages_per_second = 0.0

        # Reconnection settings
        self._max_retries = 50
        self._base_delay = 1.0      # seconds
        self._max_delay = 60.0      # seconds

        # Connection status per exchange
        self._connected: Dict[str, bool] = {}
        self._connect_times: Dict[str, float] = {}

    # ── Public API ──────────────────────────────────────────────────────

    def start(self, exchanges: List[str], symbols: List[str]):
        """Start WebSocket connections for the given exchanges and symbols."""
        self.running = True
        self._symbols = symbols

        for exchange in exchanges:
            self._connected[exchange] = False
            t = threading.Thread(
                target=self._run_with_reconnect,
                args=(exchange, symbols),
                daemon=True,
                name=f"ws-{exchange}",
            )
            t.start()

        # Throughput monitor
        threading.Thread(
            target=self._throughput_monitor,
            daemon=True,
            name="ws-throughput",
        ).start()

        logger.info(f"WebSocket manager started for {exchanges}")

    def stop(self):
        """Gracefully stop all connections."""
        self.running = False
        for name, ws in self._ws_apps.items():
            try:
                ws.close()
            except Exception:
                pass
        logger.info("WebSocket manager stopped")

    def get_order_books(self) -> Dict[str, dict]:
        """
        Get a snapshot of all current order books.

        Returns dict compatible with CurrencyGraph.build_from_order_books().
        Key format: "exchange_BASE/QUOTE"
        """
        with self._lock:
            return dict(self._order_books)

    def get_status(self) -> Dict:
        """Get connection status, throughput, and book counts."""
        return {
            'connected': dict(self._connected),
            'messages_per_second': round(self.messages_per_second, 1),
            'total_books': len(self._order_books),
            'books_by_exchange': self._count_books_by_exchange(),
            'avg_throughput': (
                round(sum(self._throughput_history[-20:]) / len(self._throughput_history[-20:]), 1)
                if self._throughput_history else 0.0
            ),
        }

    def wait_for_data(self, timeout: float = 30.0) -> bool:
        """Block until at least one order book is received, or timeout."""
        start = time.time()
        while time.time() - start < timeout:
            if self._order_books:
                return True
            time.sleep(0.5)
        return False

    # ── Connection Management ───────────────────────────────────────────

    def _run_with_reconnect(self, exchange: str, symbols: List[str]):
        """Run a single exchange WebSocket with exponential backoff reconnection."""
        retries = 0

        while self.running:
            try:
                handler = {
                    'binance': self._connect_binance,
                    'binance_us': self._connect_binance_us,
                    'coinbase': self._connect_coinbase,
                    'kraken': self._connect_kraken,
                }.get(exchange)

                if not handler:
                    logger.error(f"No WebSocket handler for exchange: {exchange}")
                    return

                handler(symbols)

                # Connection closed cleanly — reset retries
                retries = 0
                self._connected[exchange] = False

            except Exception as e:
                self._connected[exchange] = False
                retries += 1
                delay = min(self._base_delay * (2 ** min(retries, 6)), self._max_delay)
                logger.warning(
                    f"[{exchange}] WebSocket error: {e}. "
                    f"Reconnecting in {delay:.0f}s (attempt {retries}/{self._max_retries})"
                )
                time.sleep(delay)

                if retries >= self._max_retries:
                    logger.error(f"[{exchange}] Max retries reached. Stopping reconnection.")
                    return

    def _store_order_book(self, exchange: str, symbol: str, bids: list, asks: list):
        """Thread-safe storage of an order book update."""
        if not bids or not asks:
            return

        key = f"{exchange}_{symbol}"
        book = {
            'exchange': exchange,
            'symbol': symbol,
            'timestamp': int(time.time() * 1000),
            'bids': bids,
            'asks': asks,
            'best_bid': bids[0][0] if bids else None,
            'best_ask': asks[0][0] if asks else None,
        }

        with self._lock:
            self._order_books[key] = book

        with self._msg_count_lock:
            self._msg_count += 1

        if self.on_update:
            try:
                self.on_update(exchange, symbol, book)
            except Exception:
                pass

    # ── Binance ─────────────────────────────────────────────────────────

    def _connect_binance(self, symbols: List[str]):
        """
        Connect to Binance combined depth stream.

        Uses @depth5@1000ms which pushes full top-5 book snapshots every second.
        No local book management needed — each message is a complete snapshot.
        """
        # Build stream names and reverse mapping
        streams = []
        stream_to_symbol = {}

        for sym in symbols:
            bn_sym = _to_binance_ws(sym)
            stream_name = f"{bn_sym}@depth5@1000ms"
            streams.append(stream_name)
            stream_to_symbol[stream_name] = sym

        if not streams:
            return

        url = f"{self.BINANCE_WS_URL}?streams={'/'.join(streams)}"

        def on_open(ws):
            self._connected['binance'] = True
            self._connect_times['binance'] = time.time()
            logger.info(f"[binance] Connected — {len(streams)} streams")

        def on_message(ws, message):
            try:
                data = json.loads(message)
                stream = data.get('stream', '')
                book_data = data.get('data', {})

                symbol = stream_to_symbol.get(stream)
                if not symbol:
                    return

                bids = [[float(p), float(q)] for p, q in book_data.get('bids', [])]
                asks = [[float(p), float(q)] for p, q in book_data.get('asks', [])]

                self._store_order_book('binance', symbol, bids, asks)

            except Exception as e:
                logger.debug(f"[binance] Parse error: {e}")

        def on_error(ws, error):
            logger.warning(f"[binance] Error: {error}")

        def on_close(ws, close_status, close_msg):
            self._connected['binance'] = False
            logger.info(f"[binance] Closed ({close_status})")

        ws = websocket.WebSocketApp(
            url,
            on_open=on_open,
            on_message=on_message,
            on_error=on_error,
            on_close=on_close,
        )
        self._ws_apps['binance'] = ws
        # CERT_NONE avoids SSL issues in dev environments
        ws.run_forever(sslopt={"cert_reqs": ssl.CERT_NONE})

    # ── Binance US ───────────────────────────────────────────────────────

    def _connect_binance_us(self, symbols: List[str]):
        """
        Connect to Binance.US — same protocol as Binance global,
        but accessible from the United States.
        """
        streams = []
        stream_to_symbol = {}

        for sym in symbols:
            bn_sym = _to_binance_ws(sym)
            stream_name = f"{bn_sym}@depth5@1000ms"
            streams.append(stream_name)
            stream_to_symbol[stream_name] = sym

        if not streams:
            return

        url = f"{self.BINANCE_US_WS_URL}?streams={'/'.join(streams)}"

        def on_open(ws):
            self._connected['binance_us'] = True
            self._connect_times['binance_us'] = time.time()
            logger.info(f"[binance_us] Connected — {len(streams)} streams")

        def on_message(ws, message):
            try:
                data = json.loads(message)
                stream = data.get('stream', '')
                book_data = data.get('data', {})

                symbol = stream_to_symbol.get(stream)
                if not symbol:
                    return

                bids = [[float(p), float(q)] for p, q in book_data.get('bids', [])]
                asks = [[float(p), float(q)] for p, q in book_data.get('asks', [])]

                self._store_order_book('binance_us', symbol, bids, asks)

            except Exception as e:
                logger.debug(f"[binance_us] Parse error: {e}")

        def on_error(ws, error):
            logger.warning(f"[binance_us] Error: {error}")

        def on_close(ws, close_status, close_msg):
            self._connected['binance_us'] = False
            logger.info(f"[binance_us] Closed ({close_status})")

        ws = websocket.WebSocketApp(
            url,
            on_open=on_open,
            on_message=on_message,
            on_error=on_error,
            on_close=on_close,
        )
        self._ws_apps['binance_us'] = ws
        ws.run_forever(sslopt={"cert_reqs": ssl.CERT_NONE})

    # ── Coinbase ────────────────────────────────────────────────────────

    def _connect_coinbase(self, symbols: List[str]):
        """
        Connect to Coinbase Exchange WebSocket (level2_batch channel).

        Receives an initial snapshot then incremental l2update deltas.
        Maintains a local order book per symbol and emits top-5 levels.
        """
        cb_symbols = [_to_coinbase_ws(s) for s in symbols]

        # Initialize local order books
        for sym in symbols:
            key = f"coinbase_{sym}"
            self._local_books[key] = LocalOrderBook()

        def on_open(ws):
            self._connected['coinbase'] = True
            self._connect_times['coinbase'] = time.time()
            subscribe_msg = {
                "type": "subscribe",
                "product_ids": cb_symbols,
                "channels": ["level2_batch"],
            }
            ws.send(json.dumps(subscribe_msg))
            logger.info(f"[coinbase] Connected — subscribed to {len(cb_symbols)} pairs")

        def on_message(ws, message):
            try:
                data = json.loads(message)
                msg_type = data.get('type', '')

                if msg_type == 'snapshot':
                    product_id = data.get('product_id', '')
                    symbol = _from_coinbase_ws(product_id)
                    key = f"coinbase_{symbol}"

                    if key in self._local_books:
                        bids = [[float(p), float(s)] for p, s in data.get('bids', [])]
                        asks = [[float(p), float(s)] for p, s in data.get('asks', [])]
                        self._local_books[key].apply_snapshot(bids, asks)

                        top_bids, top_asks = self._local_books[key].get_top_levels(5)
                        self._store_order_book('coinbase', symbol, top_bids, top_asks)

                elif msg_type == 'l2update':
                    product_id = data.get('product_id', '')
                    symbol = _from_coinbase_ws(product_id)
                    key = f"coinbase_{symbol}"

                    book = self._local_books.get(key)
                    if book and book.is_initialized:
                        for change in data.get('changes', []):
                            side, price, size = change
                            book.apply_delta(side, float(price), float(size))

                        top_bids, top_asks = book.get_top_levels(5)
                        self._store_order_book('coinbase', symbol, top_bids, top_asks)

            except Exception as e:
                logger.debug(f"[coinbase] Parse error: {e}")

        def on_error(ws, error):
            logger.warning(f"[coinbase] Error: {error}")

        def on_close(ws, close_status, close_msg):
            self._connected['coinbase'] = False
            logger.info(f"[coinbase] Closed ({close_status})")

        ws = websocket.WebSocketApp(
            self.COINBASE_WS_URL,
            on_open=on_open,
            on_message=on_message,
            on_error=on_error,
            on_close=on_close,
        )
        self._ws_apps['coinbase'] = ws
        ws.run_forever(sslopt={"cert_reqs": ssl.CERT_NONE})

    # ── Kraken ──────────────────────────────────────────────────────────

    def _connect_kraken(self, symbols: List[str]):
        """
        Connect to Kraken WebSocket (book channel, depth=10).

        Receives an initial snapshot (keys "bs"/"as") then incremental
        updates (keys "b"/"a"). Local book is maintained per symbol.

        Kraken message format is array-based:
            [channelID, {book_data}, ..., "book-10", "XBT/USD"]
        """
        kr_symbols = [_to_kraken_ws(s) for s in symbols]

        # Initialize local order books
        for sym in symbols:
            key = f"kraken_{sym}"
            self._local_books[key] = LocalOrderBook()

        def on_open(ws):
            self._connected['kraken'] = True
            self._connect_times['kraken'] = time.time()
            subscribe_msg = {
                "event": "subscribe",
                "pair": kr_symbols,
                "subscription": {
                    "name": "book",
                    "depth": 10,
                },
            }
            ws.send(json.dumps(subscribe_msg))
            logger.info(f"[kraken] Connected — subscribed to {len(kr_symbols)} pairs")

        def on_message(ws, message):
            try:
                data = json.loads(message)

                # System/subscription messages are dicts — skip them
                if isinstance(data, dict):
                    event = data.get('event', '')
                    if event == 'subscriptionStatus' and data.get('status') == 'error':
                        logger.warning(f"[kraken] Subscription error: {data.get('errorMessage')}")
                    return

                # Book data arrives as arrays:
                #   [channelID, payload1, (payload2), channelName, pair]
                if not isinstance(data, list) or len(data) < 4:
                    return

                pair_raw = data[-1]         # e.g. "XBT/USD"
                channel_name = data[-2]     # e.g. "book-10"

                if not isinstance(channel_name, str) or not channel_name.startswith('book'):
                    return

                # Convert Kraken pair to standard symbol
                symbol = _from_kraken_ws(pair_raw)
                key = f"kraken_{symbol}"
                book = self._local_books.get(key)
                if not book:
                    return

                # Process all payload dicts (can be 1 or 2 between channelID and metadata)
                payloads = data[1:-2]

                for payload in payloads:
                    if not isinstance(payload, dict):
                        continue

                    # Snapshot (initial): keys "as" and "bs"
                    if 'as' in payload or 'bs' in payload:
                        asks = [[float(e[0]), float(e[1])] for e in payload.get('as', [])]
                        bids = [[float(e[0]), float(e[1])] for e in payload.get('bs', [])]
                        book.apply_snapshot(bids, asks)

                    # Delta updates: keys "a" and/or "b"
                    if 'a' in payload:
                        for entry in payload['a']:
                            book.apply_delta('ask', float(entry[0]), float(entry[1]))
                    if 'b' in payload:
                        for entry in payload['b']:
                            book.apply_delta('bid', float(entry[0]), float(entry[1]))

                if book.is_initialized:
                    top_bids, top_asks = book.get_top_levels(5)
                    self._store_order_book('kraken', symbol, top_bids, top_asks)

            except Exception as e:
                logger.debug(f"[kraken] Parse error: {e}")

        def on_error(ws, error):
            logger.warning(f"[kraken] Error: {error}")

        def on_close(ws, close_status, close_msg):
            self._connected['kraken'] = False
            logger.info(f"[kraken] Closed ({close_status})")

        ws = websocket.WebSocketApp(
            self.KRAKEN_WS_URL,
            on_open=on_open,
            on_message=on_message,
            on_error=on_error,
            on_close=on_close,
        )
        self._ws_apps['kraken'] = ws
        ws.run_forever(sslopt={"cert_reqs": ssl.CERT_NONE})

    # ── Throughput Monitor ──────────────────────────────────────────────

    def _throughput_monitor(self):
        """Background thread that calculates rolling messages/second."""
        while self.running:
            time.sleep(5.0)

            with self._msg_count_lock:
                count = self._msg_count
                self._msg_count = 0

            elapsed = time.time() - self._last_throughput_ts
            self._last_throughput_ts = time.time()

            if elapsed > 0:
                mps = count / elapsed
                self.messages_per_second = mps
                self._throughput_history.append(mps)
                # Keep last 200 readings (~16 min at 5s interval)
                if len(self._throughput_history) > 200:
                    self._throughput_history = self._throughput_history[-200:]

    def _count_books_by_exchange(self) -> Dict[str, int]:
        """Count how many order books we hold per exchange."""
        counts: Dict[str, int] = defaultdict(int)
        with self._lock:
            for book in self._order_books.values():
                counts[book['exchange']] += 1
        return dict(counts)
