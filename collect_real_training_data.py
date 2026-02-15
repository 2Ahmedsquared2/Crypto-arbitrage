"""
Collect REAL labeled training data for the ML executability model.

This script:
  1. Connects to exchanges via WebSocket (live order books)
  2. Runs Bellman-Ford to detect arbitrage opportunities
  3. Performs a "staleness check": waits STALENESS_DELAY seconds, re-fetches
     order books, re-runs Bellman-Ford, and checks if the same cycle still
     exists with comparable profit
  4. Labels each opportunity as was_executable = True/False
  5. Saves labeled data incrementally to data/training/real_opportunities.json

The staleness check provides genuine ground-truth labels:
  - If the opportunity persists 3-5s later → probably executable
  - If it vanished or profit flipped → NOT executable

Usage:
    python collect_real_training_data.py                    # default settings
    python collect_real_training_data.py --target 500       # collect 500 samples
    python collect_real_training_data.py --delay 5          # 5s staleness check
    python collect_real_training_data.py --min-profit 0.001 # min profit threshold
"""

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.exchanges.websocket_manager import WebSocketManager
from src.arbitrage.graph_builder import CurrencyGraph
from src.arbitrage.bellman_ford import ArbitrageFinder
from src.arbitrage.opportunity_scorer import OpportunityScorer

# ── Logging ──────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("real_collector")

# ── CLI Args ─────────────────────────────────────────────────────────────────

parser = argparse.ArgumentParser(description="Collect real labeled ML training data")
parser.add_argument("--target", type=int, default=500,
                    help="Target number of labeled samples to collect (default: 500)")
parser.add_argument("--delay", type=float, default=3.0,
                    help="Staleness check delay in seconds (default: 3.0)")
parser.add_argument("--scan-interval", type=float, default=2.0,
                    help="Seconds between scans (default: 2.0)")
parser.add_argument("--min-profit", type=float, default=-1.0,
                    help="Minimum profit %% to record (default: -1.0, captures most cycles)")
parser.add_argument("--profit-decay-threshold", type=float, default=0.5,
                    help="If profit decays by more than this fraction, mark not executable (default: 0.5)")
parser.add_argument("--output", type=str, default="data/training/real_opportunities.json",
                    help="Output file path")
args = parser.parse_args()

# ── Configuration ────────────────────────────────────────────────────────────

EXCHANGES = ["binance_us", "coinbase", "kraken"]
SYMBOLS = ["BTC/USDT", "ETH/USDT", "ETH/BTC", "BTC/USD", "ETH/USD"]

TARGET_SAMPLES = args.target
STALENESS_DELAY = args.delay
SCAN_INTERVAL = args.scan_interval
MIN_PROFIT_PCT = args.min_profit
PROFIT_DECAY_THRESHOLD = args.profit_decay_threshold
OUTPUT_PATH = args.output

# ── Helpers ──────────────────────────────────────────────────────────────────


def build_graph_and_find_cycles(order_books):
    """Build currency graph from order books and run Bellman-Ford."""
    graph = CurrencyGraph()
    graph.build_from_order_books(order_books)
    finder = ArbitrageFinder(graph.graph)
    cycles = finder.bellman_ford_arbitrage()
    return graph, finder, cycles


def cycle_key(cycle):
    """Canonical key for a cycle (order-independent)."""
    return tuple(sorted(cycle))


def compute_depth_features(order_books, path):
    """Extract depth and spread features for a given arbitrage path."""
    depth_scores = []
    spread_scores = []
    total_bid_depth = 0.0
    total_ask_depth = 0.0

    for step in path:
        exchange = step["exchange"]
        symbol = f"{step['from']}/{step['to']}"
        key = f"{exchange}_{symbol}"

        # Also try the reverse symbol (order books keyed by base/quote)
        reverse_symbol = f"{step['to']}/{step['from']}"
        reverse_key = f"{exchange}_{reverse_symbol}"

        ob = order_books.get(key) or order_books.get(reverse_key)
        if ob and ob.get("bids") and ob.get("asks"):
            bid_depth = ob["bids"][0][1] if ob["bids"] else 0
            ask_depth = ob["asks"][0][1] if ob["asks"] else 0
            depth_scores.append((bid_depth + ask_depth) / 2)
            total_bid_depth += sum(level[1] for level in ob["bids"][:5])
            total_ask_depth += sum(level[1] for level in ob["asks"][:5])

            if ob["best_bid"] and ob["best_bid"] > 0:
                spread = (ob["best_ask"] - ob["best_bid"]) / ob["best_bid"]
                spread_scores.append(spread)

    return {
        "avg_order_book_depth": sum(depth_scores) / len(depth_scores) if depth_scores else 0,
        "avg_spread": sum(spread_scores) / len(spread_scores) if spread_scores else 0,
        "min_depth": min(depth_scores) if depth_scores else 0,
        "max_spread": max(spread_scores) if spread_scores else 0,
        "total_bid_depth_5": total_bid_depth,
        "total_ask_depth_5": total_ask_depth,
    }


def save_dataset(labeled_data, path):
    """Save labeled dataset to JSON (atomic write)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w") as f:
        json.dump(labeled_data, f, indent=2)
    os.replace(tmp_path, path)


# ── WebSocket Setup ──────────────────────────────────────────────────────────

ws_manager = WebSocketManager()
ws_manager.start(EXCHANGES, SYMBOLS)

# ── Startup Banner ───────────────────────────────────────────────────────────

print()
print("=" * 66)
print("  Real Training Data Collector — Staleness-Labeled ML Data")
print("=" * 66)
print(f"  Exchanges:      {', '.join(EXCHANGES)}")
print(f"  Symbols:        {', '.join(SYMBOLS)}")
print(f"  Staleness delay: {STALENESS_DELAY}s")
print(f"  Scan interval:  {SCAN_INTERVAL}s")
print(f"  Min profit:     {MIN_PROFIT_PCT}%")
print(f"  Target samples: {TARGET_SAMPLES}")
print(f"  Output:         {OUTPUT_PATH}")
print("=" * 66)
print()

# Wait for initial data
logger.info("Waiting for WebSocket data...")
if not ws_manager.wait_for_data(timeout=30):
    logger.error("No data received within 30s — check network / exchange availability.")
    ws_manager.stop()
    sys.exit(1)
logger.info("Data flowing! Starting labeled data collection...\n")

# ── Load Existing Data (resume support) ──────────────────────────────────────

labeled_data = []
if os.path.exists(OUTPUT_PATH):
    try:
        with open(OUTPUT_PATH, "r") as f:
            labeled_data = json.load(f)
        logger.info(f"Resuming — loaded {len(labeled_data)} existing samples from {OUTPUT_PATH}")
    except (json.JSONDecodeError, IOError):
        labeled_data = []

# ── Main Collection Loop ────────────────────────────────────────────────────

iteration = 0
start_time = time.time()

try:
    while len(labeled_data) < TARGET_SAMPLES:
        iteration += 1

        # ── Step 1: Snapshot order books and detect opportunities ─────────
        t_detect = time.time()
        order_books_t0 = ws_manager.get_order_books()
        num_books = sum(1 for ob in order_books_t0.values() if ob is not None)

        if num_books == 0:
            time.sleep(SCAN_INTERVAL)
            continue

        graph_t0, finder_t0, cycles_t0 = build_graph_and_find_cycles(order_books_t0)
        detection_latency_ms = (time.time() - t_detect) * 1000

        # Score each opportunity at T0 (collect ALL cycles, even tiny/negative)
        t0_opportunities = []
        for cyc in cycles_t0:
            profit_info = finder_t0.calculate_cycle_profit(cyc)
            if profit_info and profit_info["profit_pct"] > MIN_PROFIT_PCT:
                depth_feats = compute_depth_features(order_books_t0, profit_info["path"])
                t0_opportunities.append({
                    "cycle": cyc,
                    "cycle_key": cycle_key(cyc),
                    "profit_info": profit_info,
                    "depth_features": depth_feats,
                    "detection_latency_ms": detection_latency_ms,
                })

        if not t0_opportunities:
            if iteration <= 30 or iteration % 20 == 0:
                cycle_info = f"{len(cycles_t0)} cycles (none above {MIN_PROFIT_PCT}%)" if cycles_t0 else "no cycles"
                print(f"  Scan #{iteration:>5} | Books: {num_books} | {cycle_info} | "
                      f"Samples: {len(labeled_data)}/{TARGET_SAMPLES}")
            time.sleep(SCAN_INTERVAL)
            continue

        # ── Step 2: Wait for staleness delay ──────────────────────────────
        time.sleep(STALENESS_DELAY)

        # ── Step 3: Re-snapshot and check which opportunities survived ────
        t_recheck = time.time()
        order_books_t1 = ws_manager.get_order_books()
        graph_t1, finder_t1, cycles_t1 = build_graph_and_find_cycles(order_books_t1)

        # Build lookup of T1 cycle profits
        t1_profits = {}
        for cyc in cycles_t1:
            profit_info = finder_t1.calculate_cycle_profit(cyc)
            if profit_info:
                t1_profits[cycle_key(cyc)] = profit_info["profit_pct"]

        recheck_latency_ms = (time.time() - t_recheck) * 1000

        # ── Step 4: Label each T0 opportunity ─────────────────────────────
        new_labeled = 0
        for opp in t0_opportunities:
            ck = opp["cycle_key"]
            profit_t0 = opp["profit_info"]["profit_pct"]
            profit_t1 = t1_profits.get(ck, 0.0)

            # Staleness check: did the opportunity survive?
            still_exists = ck in t1_profits and profit_t1 > 0.0
            if profit_t0 > 0:
                profit_decay = 1.0 - (profit_t1 / profit_t0)
            elif profit_t0 < 0:
                # For negative-profit cycles: if it got "less negative", decay is negative
                profit_decay = 1.0 - (profit_t1 / profit_t0) if profit_t0 != 0 else 1.0
            else:
                profit_decay = 1.0

            # Label: executable if opportunity still exists with positive profit
            # AND profit didn't decay excessively
            was_executable = (
                still_exists
                and profit_t1 > 0.001  # must be profitable at T1
                and profit_decay < PROFIT_DECAY_THRESHOLD
            )

            # Build the labeled sample
            sample = {
                "timestamp": datetime.now().isoformat(),
                "cycle": opp["cycle"],
                "profit_pct": profit_t0,
                "profit_ratio": opp["profit_info"]["profit_ratio"],
                "profit_pct_after_delay": profit_t1,
                "profit_decay_pct": profit_decay * 100,
                "staleness_delay_s": STALENESS_DELAY,
                "path": opp["profit_info"]["path"],
                "num_hops": len(opp["profit_info"]["path"]),
                # Depth / spread features from T0 snapshot
                "avg_order_book_depth": opp["depth_features"]["avg_order_book_depth"],
                "avg_spread": opp["depth_features"]["avg_spread"],
                "min_depth": opp["depth_features"]["min_depth"],
                "max_spread": opp["depth_features"]["max_spread"],
                "total_bid_depth_5": opp["depth_features"]["total_bid_depth_5"],
                "total_ask_depth_5": opp["depth_features"]["total_ask_depth_5"],
                # Timing features
                "detection_latency_ms": opp["detection_latency_ms"],
                "recheck_latency_ms": recheck_latency_ms,
                "hour_of_day": datetime.now().hour,
                "day_of_week": datetime.now().weekday(),
                # Ground-truth label
                "was_executable": was_executable,
                "still_exists_after_delay": still_exists,
            }

            labeled_data.append(sample)
            new_labeled += 1

            tag = "EXEC" if was_executable else "GONE"
            print(
                f"  [{tag}] {' -> '.join(opp['cycle'])} | "
                f"T0: {profit_t0:.4f}% -> T1: {profit_t1:.4f}% | "
                f"Decay: {profit_decay*100:.1f}%"
            )

        # ── Save incrementally (every scan that produces labels) ──────────
        if new_labeled > 0:
            save_dataset(labeled_data, OUTPUT_PATH)

        # Status
        elapsed = time.time() - start_time
        rate = len(labeled_data) / (elapsed / 60) if elapsed > 0 else 0
        status = ws_manager.get_status()
        print(
            f"  Scan #{iteration:>5} | "
            f"+{new_labeled} this scan | "
            f"Total: {len(labeled_data)}/{TARGET_SAMPLES} | "
            f"Rate: {rate:.1f} samples/min | "
            f"Throughput: {status['messages_per_second']:.0f} msg/s"
        )
        print()

        time.sleep(SCAN_INTERVAL)

except KeyboardInterrupt:
    print(f"\n  Stopped by user.")

finally:
    # Final save
    if labeled_data:
        save_dataset(labeled_data, OUTPUT_PATH)

    ws_manager.stop()

    # ── Summary ──────────────────────────────────────────────────────────
    elapsed = time.time() - start_time
    executable_count = sum(1 for s in labeled_data if s["was_executable"])
    non_executable_count = len(labeled_data) - executable_count

    print()
    print("=" * 66)
    print("  Collection Summary")
    print("=" * 66)
    print(f"  Total samples:    {len(labeled_data)}")
    print(f"  Executable:       {executable_count} ({executable_count/max(len(labeled_data),1)*100:.1f}%)")
    print(f"  Not executable:   {non_executable_count} ({non_executable_count/max(len(labeled_data),1)*100:.1f}%)")
    print(f"  Elapsed time:     {elapsed/60:.1f} minutes")
    print(f"  Avg profit (T0):  {sum(s['profit_pct'] for s in labeled_data)/max(len(labeled_data),1):.4f}%")
    print(f"  Saved to:         {OUTPUT_PATH}")
    print("=" * 66)
    print()

    if len(labeled_data) >= 50:
        print("  Enough data to train! Run:")
        print("    python -m src.ml.train_model --data real")
        print()
    elif len(labeled_data) > 0:
        print(f"  Only {len(labeled_data)} samples — keep collecting for better results.")
        print("  Re-run this script to resume (existing data is preserved).")
        print()
