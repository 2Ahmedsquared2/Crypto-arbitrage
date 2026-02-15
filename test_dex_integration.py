#!/usr/bin/env python3
"""
Quick smoke test for the Uniswap V3 DEX price fetcher + CurrencyGraph integration.

Run:  python test_dex_integration.py
"""

import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.defi.dex_price_fetcher import DEXPriceFetcher
from src.arbitrage.graph_builder import CurrencyGraph
from src.arbitrage.bellman_ford import ArbitrageFinder


def main():
    print("=" * 60)
    print("  DEX Integration Test — Uniswap V3 On-Chain Prices")
    print("=" * 60)

    # 1. Fetch DEX prices
    fetcher = DEXPriceFetcher()
    print("\n[1/4] Fetching Uniswap V3 pool prices via public RPC...\n")
    prices = fetcher.fetch_all_prices()

    if not prices:
        print("  ERROR: No prices returned. Public RPC may be down or rate-limited.")
        return

    for name, data in prices.items():
        liq = data.get("liquidity")
        liq_str = f"  liq={liq:,}" if liq else ""
        print(f"  {name:12s}  ${data['price']:>12,.4f}  fee={data['fee_pct']*100:.3f}%{liq_str}")

    # 2. Build a CurrencyGraph with DEX-only data
    print("\n[2/4] Building CurrencyGraph from DEX prices...")
    graph = CurrencyGraph()
    graph.build_from_dex_prices(prices)

    currencies = graph.get_currencies()
    edges = graph.get_edges()
    venues = graph.get_venue_summary()

    print(f"  Currencies: {currencies}")
    print(f"  Edges:      {len(edges)} ({venues})")

    # 3. Run Bellman-Ford on DEX-only graph
    print("\n[3/4] Running Bellman-Ford on DEX-only graph...")
    finder = ArbitrageFinder(graph.graph)
    cycles = finder.bellman_ford_arbitrage()
    print(f"  Cycles found: {len(cycles)}")
    for c in cycles[:5]:
        info = finder.calculate_cycle_profit(c)
        if info:
            print(f"    {' -> '.join(c)}  profit={info['profit_pct']:.6f}%")

    # 4. Build a mixed CEX + DEX graph (simulated CEX data)
    print("\n[4/4] Building mixed CEX + DEX graph...")
    mixed_graph = CurrencyGraph()

    # Add some simulated CEX order book entries
    # Use slightly different prices to simulate real CEX-DEX spread
    for name, data in prices.items():
        base, quote = data["base"], data["quote"]
        # Simulate a CEX with 0.05% lower price (typical CEX-DEX spread)
        cex_price = data["price"] * 0.9995
        mixed_graph.add_trading_pair(base, quote, cex_price, "binance_sim")

    # Then add DEX prices
    mixed_graph.build_from_dex_prices(prices)

    currencies = mixed_graph.get_currencies()
    edges = mixed_graph.get_edges()
    venues = mixed_graph.get_venue_summary()

    print(f"  Currencies: {currencies}")
    print(f"  Edges:      {len(edges)}")
    print(f"  Venues:     {venues}")

    finder2 = ArbitrageFinder(mixed_graph.graph)
    cycles2 = finder2.bellman_ford_arbitrage()
    print(f"  Cross-venue cycles: {len(cycles2)}")
    for c in cycles2[:5]:
        info = finder2.calculate_cycle_profit(c)
        if info:
            path_str = " -> ".join(
                f"{s['from']}({s['exchange']})" for s in info["path"]
            )
            print(f"    {path_str}  profit={info['profit_pct']:.6f}%")

    print("\n" + "=" * 60)
    print("  Test complete!")
    print("=" * 60)


if __name__ == "__main__":
    main()
