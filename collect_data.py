"""
Continuous arbitrage data collection using real-time WebSocket feeds.

Streams live order books from Binance, Coinbase, and Kraken via WebSockets,
runs Bellman-Ford graph algorithm every few seconds, scores opportunities,
and optionally filters with the ML executability model.

Usage:
    python collect_data.py              # WebSocket mode (default)
    python collect_data.py --rest       # Fallback REST polling mode
"""

import time
import os
import sys
import json
import logging
import argparse

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.arbitrage.graph_builder import CurrencyGraph
from src.arbitrage.bellman_ford import ArbitrageFinder
from src.arbitrage.opportunity_scorer import OpportunityScorer

# ── Logging ─────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
    datefmt='%H:%M:%S',
)
logger = logging.getLogger('collector')

# ── CLI Args ────────────────────────────────────────────────────────────────

parser = argparse.ArgumentParser(description='Crypto Arbitrage Data Collector')
parser.add_argument(
    '--rest', action='store_true',
    help='Use REST polling instead of WebSocket streaming',
)
parser.add_argument(
    '--interval', type=float, default=None,
    help='Seconds between scans (default: 2 for WS, 60 for REST)',
)
parser.add_argument(
    '--no-dex', action='store_true',
    help='Disable Uniswap V3 DEX price integration',
)
args = parser.parse_args()

# ── Configuration ───────────────────────────────────────────────────────────

EXCHANGES = ['binance_us', 'coinbase', 'kraken']
SYMBOLS = ['BTC/USDT', 'ETH/USDT', 'ETH/BTC', 'BTC/USD', 'ETH/USD']
MIN_PROFIT_PCT = 0.001  # Only log opportunities > 0.001%

USE_WEBSOCKET = not args.rest
USE_DEX = not args.no_dex
SCAN_INTERVAL = args.interval or (2.0 if USE_WEBSOCKET else 60.0)

# ── ML Predictor (optional) ────────────────────────────────────────────────

try:
    from src.ml.predictor import ExecutabilityPredictor
    predictor = ExecutabilityPredictor()
    use_ml = True
    logger.info("ML model loaded")
except Exception:
    use_ml = False
    logger.info("No ML model found — using simple heuristics")

# ── Data Source Setup ───────────────────────────────────────────────────────

os.makedirs('data/opportunities', exist_ok=True)
scorer = OpportunityScorer()

# ── DEX Price Source (optional) ──────────────────────────────────────────

dex_fetcher = None
if USE_DEX:
    try:
        from src.defi.dex_price_fetcher import DEXPriceFetcher
        dex_fetcher = DEXPriceFetcher()
        logger.info("DEX price fetcher initialised (Uniswap V3)")
    except Exception as exc:
        logger.warning("Could not initialise DEX fetcher: %s", exc)
        USE_DEX = False

if USE_WEBSOCKET:
    from src.exchanges.websocket_manager import WebSocketManager

    ws_manager = WebSocketManager()
    ws_manager.start(EXCHANGES, SYMBOLS)

    def fetch_order_books():
        return ws_manager.get_order_books()

    def get_throughput_info():
        status = ws_manager.get_status()
        connected = [e for e, c in status['connected'].items() if c]
        return (
            f"Throughput: {status['messages_per_second']:.1f} msg/s | "
            f"Connected: {', '.join(connected) or 'none'}"
        )
else:
    from src.exchanges.order_book import OrderBookManager

    rest_manager = OrderBookManager(EXCHANGES)

    def fetch_order_books():
        return rest_manager.fetch_all_order_books(SYMBOLS)

    def get_throughput_info():
        return "Mode: REST polling"

# ── Startup Banner ──────────────────────────────────────────────────────────

mode_label = "WebSocket streaming" if USE_WEBSOCKET else "REST polling"
print()
print("=" * 62)
print("  Crypto Arbitrage Engine — Real-Time Data Collector")
print("=" * 62)
print(f"  Mode:       {mode_label}")
print(f"  Exchanges:  {', '.join(EXCHANGES)}")
print(f"  Symbols:    {', '.join(SYMBOLS)}")
print(f"  Scan every: {SCAN_INTERVAL}s")
print(f"  ML model:   {'loaded' if use_ml else 'not available'}")
print(f"  DEX prices: {'enabled (Uniswap V3)' if USE_DEX else 'disabled'}")
print("=" * 62)
print()

# ── Wait for initial data (WebSocket only) ──────────────────────────────────

if USE_WEBSOCKET:
    logger.info("Waiting for WebSocket data...")
    if not ws_manager.wait_for_data(timeout=30):
        logger.error("No data received within 30s. Check network / exchange availability.")
        ws_manager.stop()
        sys.exit(1)
    logger.info("Data flowing! Starting arbitrage detection...\n")

# ── Main Collection Loop ───────────────────────────────────────────────────

iteration = 0
total_opportunities = 0

try:
    while True:
        iteration += 1

        # Fetch current order books
        order_books = fetch_order_books()
        num_books = sum(1 for ob in order_books.values() if ob is not None)

        if num_books == 0:
            time.sleep(SCAN_INTERVAL)
            continue

        # Build currency graph (CEX + DEX)
        graph_builder = CurrencyGraph()
        graph_builder.build_from_order_books(order_books)

        # Inject on-chain DEX prices every 5th scan (RPC rate-friendly)
        if USE_DEX and dex_fetcher and (iteration % 5 == 1):
            try:
                dex_prices = dex_fetcher.fetch_all_prices()
                graph_builder.build_from_dex_prices(dex_prices)
            except Exception as exc:
                logger.debug("DEX fetch failed: %s", exc)
        elif USE_DEX and dex_fetcher:
            # Re-use cached prices on non-fetch scans
            cached = dex_fetcher.get_cached_prices()
            if cached:
                graph_builder.build_from_dex_prices(cached)

        num_currencies = len(graph_builder.get_currencies())
        num_edges = len(graph_builder.get_edges())

        # Run Bellman-Ford
        finder = ArbitrageFinder(graph_builder.graph)
        cycles = finder.bellman_ford_arbitrage()

        # Score and save opportunities
        new_opps = 0
        for cycle in cycles:
            profit_info = finder.calculate_cycle_profit(cycle)

            if profit_info and profit_info['profit_pct'] > MIN_PROFIT_PCT:
                opportunity = scorer.score_opportunity(profit_info, order_books)
                if opportunity:
                    # ML prediction
                    if use_ml:
                        try:
                            prediction = predictor.predict(opportunity)
                            opportunity['ml_executable'] = prediction['executable']
                            opportunity['ml_confidence'] = prediction['confidence']
                        except Exception:
                            pass

                    scorer.save_opportunity(opportunity)
                    total_opportunities += 1
                    new_opps += 1

                    cycle_str = ' -> '.join(cycle)
                    ml_tag = ""
                    if use_ml and opportunity.get('ml_executable'):
                        ml_tag = f" [ML: {opportunity['ml_confidence']:.0%}]"
                    print(f"  [{cycle_str}] {profit_info['profit_pct']:.6f}%{ml_tag}")

        # Status line: every scan for first 30, then every 10th (or when opps found)
        show_status = (iteration <= 30) or (iteration % 10 == 0) or (new_opps > 0)
        if show_status:
            throughput = get_throughput_info()
            print(
                f"  Scan #{iteration:>5} | "
                f"Books: {num_books} | "
                f"Graph: {num_currencies}C/{num_edges}E | "
                f"Cycles: {len(cycles)} | "
                f"New: {new_opps} Total: {total_opportunities} | "
                f"{throughput}"
            )

        time.sleep(SCAN_INTERVAL)

except KeyboardInterrupt:
    print(f"\n  Stopping... Total opportunities collected: {total_opportunities}")

    if USE_WEBSOCKET:
        ws_manager.stop()

    # Flush remaining opportunities to disk
    if scorer.opportunities:
        filename = f"data/opportunities/opportunities_final_{int(time.time())}.json"
        with open(filename, 'w') as f:
            json.dump(scorer.opportunities, f, indent=2)
        print(f"  Saved {len(scorer.opportunities)} opportunities to {filename}")
