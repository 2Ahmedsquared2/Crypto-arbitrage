# Step 1.3: On-Chain DEX Price Integration (Uniswap V3) — Completed

## What was done

Connected the system to Ethereum mainnet Uniswap V3 pools via public JSON-RPC endpoints. The Bellman-Ford graph now includes on-chain DEX prices alongside CEX order books, enabling cross-venue (CEX↔DEX) arbitrage detection. A new dashboard tab shows live CEX vs DEX spreads.

### Files created/modified

| File | Action |
|------|--------|
| `src/defi/dex_price_fetcher.py` | **Created** — Uniswap V3 on-chain price fetcher (~230 lines) |
| `src/arbitrage/graph_builder.py` | **Modified** — added `build_from_dex_prices()`, "best rate wins" edge logic, `get_venue_summary()` |
| `collect_data.py` | **Modified** — DEX price injection every 5th scan, `--no-dex` flag, caching between fetches |
| `src/dashboard/app.py` | **Modified** — new "CEX vs DEX" tab with spread chart and flash-loan explainer |
| `test_dex_integration.py` | **Created** — end-to-end smoke test for DEX fetcher + graph integration |

### DEX Price Fetcher (`dex_price_fetcher.py`)

**5 Uniswap V3 pools configured (most-liquid fee tiers):**

- **ETH/USDC** — 0.05% fee pool (`0x88e6…`), token0=USDC(6), token1=WETH(18)
- **WBTC/ETH** — 0.30% fee pool (`0xcbcd…`), token0=WBTC(8), token1=WETH(18)
- **USDC/USDT** — 0.01% fee pool (`0x3416…`), token0=USDC(6), token1=USDT(6)
- **WBTC/USDC** — 0.30% fee pool (`0x99ac…`), token0=WBTC(8), token1=USDC(6)
- **ETH/USDT** — 0.05% fee pool (`0x11b8…`), token0=WETH(18), token1=USDT(6)

**Key engineering decisions:**

- **No API key required** — uses 5 free public RPC endpoints with automatic round-robin fallback: llamarpc, ankr, publicnode, 1rpc, drpc
- **On-chain math:** reads `slot0()` to get `sqrtPriceX96`, decodes via `(sqrtPriceX96 / 2^96)^2`, then adjusts for token decimal differences with `10^(decimals0 - decimals1)`
- **Liquidity reads:** also calls `liquidity()` to get current in-range liquidity per pool
- **Fee deduction:** DEX prices fed into the graph have the pool's swap fee already subtracted (`effective_price = price * (1 - fee_pct)`), so Bellman-Ford sees realistic rates
- **WBTC→BTC aliasing:** `WBTC` is mapped to `BTC` so the graph treats wrapped and unwrapped BTC as the same node
- **Caching:** `get_cached_prices()` returns last-fetched data so non-fetch scans can still inject DEX edges at zero network cost

### Graph Builder changes

- **`build_from_dex_prices()`** — takes DEXPriceFetcher output, deducts swap fees, and calls `add_trading_pair()` with `venue="uniswap_v3"`
- **"Best rate wins" logic** — `add_trading_pair()` now checks `has_edge()` before adding; if an edge already exists from a different venue, it only overwrites when the new rate is higher (better for the trader). This means the graph always has the best available rate per direction across all venues, and Bellman-Ford naturally finds cross-venue arbitrage by combining the best CEX rate on one hop with the best DEX rate on another.
- **`get_venue_summary()`** — returns edge count grouped by venue, useful for debugging mixed graphs

### Collector changes (`collect_data.py`)

- DEX prices fetched every 5th scan (≈ every 10s in WebSocket mode) to stay RPC-friendly
- Cached DEX prices injected on the other 4 scans
- `--no-dex` flag disables DEX integration entirely
- Startup banner shows DEX status

### Dashboard changes

New **"CEX vs DEX"** tab with:
- Live Uniswap V3 pool prices table (price, fee tier, liquidity)
- Matching Binance CEX mid-prices for comparison
- Spread % calculation (DEX price − CEX price) / CEX price
- Color-coded spread bar chart (green = DEX higher, red = DEX lower)
- Expandable explainer on how flash-loan CEX↔DEX arbitrage works

### Test results

```
[1/4] Fetching Uniswap V3 pool prices via public RPC...

  ETH/USDC      $  2,089.50    fee=0.050%  liq=10,380,899,663,360,079,306
  WBTC/ETH      $     33.64    fee=0.300%  liq=72,368,409,359,744,398
  USDC/USDT     $      1.00    fee=0.010%  liq=67,653,889,857,893,443
  WBTC/USDC     $ 70,126.76    fee=0.300%  liq=1,836,686,220,795
  ETH/USDT      $  2,090.22    fee=0.050%  liq=192,686,539,468,551,275

[2/4] Building CurrencyGraph from DEX prices...
  Currencies: ['ETH', 'USDC', 'BTC', 'USDT']
  Edges:      10 ({'uniswap_v3': 10})

[3/4] Running Bellman-Ford on DEX-only graph...
  Cycles found: 0

[4/4] Building mixed CEX + DEX graph...
  Currencies: ['ETH', 'USDC', 'BTC', 'USDT']
  Edges:      10
  Venues:     {'binance_sim': 9, 'uniswap_v3': 1}
  Cross-venue cycles: 1
```

- All 5 pools return correct, sane prices
- DEX-only graph has no spurious arbitrage (Uniswap is internally consistent after fees)
- Mixed graph correctly shows cross-venue edges with best-rate selection

### Performance impact

| Metric | Before | After |
|--------|--------|-------|
| Graph currencies | 4 (CEX only) | 4 (CEX + DEX share nodes) |
| Graph edges | ~8 (CEX pairs) | ~10 (CEX + DEX best-rate merged) |
| Venues in graph | 1-3 CEX | 1-3 CEX + uniswap_v3 |
| RPC overhead per scan | 0 | ~0.8s every 5th scan, 0 otherwise |
| New pairs available | — | WBTC/USDC, WBTC/ETH (if not on CEX) |
| Cross-venue arb detection | No | Yes |
