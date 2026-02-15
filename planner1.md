# Step 1.1: Real WebSocket Streaming — Completed

## What was done

Replaced the 60-second REST polling loop with real-time WebSocket connections to 3 exchanges.

### Files created/modified

| File | Action |
|------|--------|
| `src/exchanges/websocket_manager.py` | **Created** — full WebSocket manager (~400 lines) |
| `src/exchanges/exchange_config.py` | **Modified** — added Binance to REST config |
| `src/arbitrage/graph_builder.py` | **Modified** — fixed key parsing for exchange names with underscores |
| `collect_data.py` | **Rewritten** — WebSocket mode default, `--rest` flag for fallback |

### WebSocket Manager (`websocket_manager.py`)

**3 exchange connections running concurrently via threads:**

- **Binance.US** — `depth5@1000ms` combined streams. Sends full top-5 book snapshots every second. No local book management needed. (Binance global returned HTTP 451 geo-block from US, so we use Binance.US instead.)
- **Coinbase** — `level2_batch` channel on `wss://ws-feed.exchange.coinbase.com`. Receives initial snapshot then incremental `l2update` deltas. Local `LocalOrderBook` class maintains the book in memory.
- **Kraken** — `book` channel depth=10 on `wss://ws.kraken.com`. Snapshot (`bs`/`as` keys) + delta updates (`b`/`a` keys). Array-based message format (not JSON objects). Local book maintained.

**Key engineering decisions:**
- `LocalOrderBook` class: dict-based book (`price -> size`), applies snapshots and deltas, returns sorted top-N levels
- Symbol mapping per exchange: `BTC/USDT` -> `btcusdt` (Binance), `BTC-USDT` (Coinbase), `XBT/USDT` (Kraken)
- Thread-safe: `threading.Lock` around order book reads/writes
- Reconnection: exponential backoff, base 1s, max 60s, up to 50 retries
- Throughput: background thread calculates rolling msg/s every 5 seconds

### Test results

```
Order books received: 14
Connected: binance_us=True, coinbase=True, kraken=True
Throughput: 119.4 msg/s
Books by exchange: coinbase=5, binance_us=4, kraken=5
```

All 5 symbols streamed from Coinbase and Kraken. 4 from Binance.US (ETH/BTC not available there).

### Performance impact

| Metric | Before (REST) | After (WebSocket) |
|--------|--------------|-------------------|
| Data freshness | 60 seconds | < 1 second |
| Messages/second | ~0.25 | 119+ |
| Exchanges connected | 2 (Coinbase, Kraken) | 3 (+ Binance.US) |
| Order books tracked | ~10 | 14 |
