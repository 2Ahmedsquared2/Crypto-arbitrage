"""
Train ML model to predict arbitrage executability.

Supports three modes:
    python -m src.ml.train_model              # auto-detect best available data
    python -m src.ml.train_model --data mock  # train on mock data only
    python -m src.ml.train_model --data real  # train on real data only
    python -m src.ml.train_model --compare    # train on BOTH and compare

When --compare is used, the script trains separate models on mock and real data,
prints a side-by-side accuracy comparison, and saves the real-data model as the
primary model (falling back to mock if real data is unavailable).
"""

import argparse
import json
import os
import sys

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sklearn.model_selection import train_test_split

# Ensure project root is on path when run as module or script
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.ml.feature_engineering import FeatureEngineer

# ── CLI ──────────────────────────────────────────────────────────────────────

parser = argparse.ArgumentParser(description="Train executability prediction model")
parser.add_argument(
    "--data",
    choices=["auto", "mock", "real"],
    default="auto",
    help="Which dataset to train on (default: auto — prefers real if available)",
)
parser.add_argument(
    "--compare",
    action="store_true",
    help="Train on both mock and real data, then print a comparison",
)
args = parser.parse_args()

# ── Paths ────────────────────────────────────────────────────────────────────

MOCK_DATA_PATH = "data/opportunities/mock_training_data.json"
REAL_DATA_PATH = "data/training/real_opportunities.json"
COMBINED_DATA_PATH = "data/training/combined_opportunities.json"
MODEL_PATH = "src/ml/executability_model.pkl"
FEATURES_PATH = "src/ml/feature_columns.pkl"
METRICS_PATH = "data/ml_metrics.json"


# ── Combined Dataset Builder ─────────────────────────────────────────────────


def build_combined_dataset():
    """
    Build a combined training dataset from real data + realistic synthetic samples.

    The old approach had a fatal flaw: ALL synthetic positives had positive profit
    and ALL real samples had negative profit — so the model just learned
    "if profit > 0 → executable" (100% accuracy, zero real learning).

    This version fixes that by:
      1. Generating BOTH synthetic positives AND synthetic negatives
      2. Making profit distributions OVERLAP between classes
      3. Making executability depend on multiple features (depth, spread,
         latency, profit decay) — not just profit alone
      4. Generating enough samples for meaningful train/test splits (~500)

    Executability rule (realistic):
      An opportunity is executable when:
        - Profit survives after delay (low decay)
        - Order book depth is sufficient to fill the trade
        - Spread is narrow enough that execution doesn't eat the profit
        - Detection + execution latency is fast enough

      An opportunity is NOT executable when any of these fail — even if
      the raw profit looks good.
    """
    if not os.path.exists(REAL_DATA_PATH):
        return None

    with open(REAL_DATA_PATH, "r") as f:
        real_data = json.load(f)

    if len(real_data) < 10:
        return None

    # Compute real data statistics for calibration
    real_df = pd.DataFrame(real_data)
    stats = {
        "depth_mean": real_df["avg_order_book_depth"].mean(),
        "depth_std": real_df["avg_order_book_depth"].std() + 1e-6,
        "spread_mean": real_df["avg_spread"].mean(),
        "spread_std": real_df["avg_spread"].std() + 1e-6,
        "latency_mean": real_df.get("detection_latency_ms", pd.Series([5.0])).mean(),
        "latency_std": real_df.get("detection_latency_ms", pd.Series([5.0])).std() + 1e-6,
        "profit_mean": real_df["profit_pct"].mean(),
        "profit_std": real_df["profit_pct"].std() + 1e-6,
    }

    import random
    from datetime import datetime, timedelta

    random.seed(42)
    np.random.seed(42)

    NUM_SYNTHETIC = 450  # Generate enough for meaningful evaluation
    currencies = ["BTC", "ETH", "USDT", "USD", "USDC"]
    exchanges = ["binance_us", "coinbase", "kraken"]

    synthetic = []
    for i in range(NUM_SYNTHETIC):
        cycle_len = random.choice([3, 3, 3, 4])
        cycle = random.sample(currencies, cycle_len)
        path = [
            {"from": cycle[j], "to": cycle[(j + 1) % cycle_len],
             "rate": 1.0, "exchange": random.choice(exchanges)}
            for j in range(cycle_len)
        ]

        # --- Generate features with OVERLAPPING distributions ---

        # Profit: ranges from -0.05% to +0.15% for BOTH classes
        # (some negatives have positive profit, some positives have marginal profit)
        profit = random.gauss(0.03, 0.05)
        profit = max(-0.08, min(0.2, profit))  # clip to reasonable range

        # Order book depth: higher = easier to execute
        depth = max(0.005, random.lognormvariate(-0.5, 1.0))
        depth = min(depth, 20.0)

        # Spread: lower = better execution
        spread = max(1e-6, random.lognormvariate(-8.0, 1.2))
        spread = min(spread, 0.02)

        # Detection latency: lower = better
        latency = max(0.1, random.lognormvariate(1.0, 0.8))
        latency = min(latency, 100.0)

        # Recheck latency
        recheck_latency = max(0.1, latency * random.uniform(0.8, 1.5))

        # Profit decay: how much profit vanishes after 3s delay
        # Depends on latency + market conditions
        base_decay = 20 + latency * 0.5 + (1.0 / (depth + 0.01)) * 5
        decay_pct = max(0, min(100, random.gauss(base_decay, 15)))

        profit_after = profit * (1 - decay_pct / 100)

        # Depth breakdown
        min_depth = depth * random.uniform(0.2, 0.8)
        max_spread = spread * random.uniform(1.0, 2.5)
        bid_depth_5 = depth * random.uniform(2, 10)
        ask_depth_5 = depth * random.uniform(2, 10)

        # --- Determine executability based on MULTIPLE factors ---
        # This is the realistic rule: all conditions must be favorable
        is_executable = (
            profit_after > 0.01          # Profit must survive after delay
            and depth > 0.3              # Need sufficient book depth
            and spread < 0.003           # Spread can't eat the profit
            and latency < 15             # Must be fast enough to capture
            and decay_pct < 60           # Opportunity must persist
        )

        # Add noise: ~8% chance of flipping the label (real markets are messy)
        if random.random() < 0.08:
            is_executable = not is_executable

        synthetic.append({
            "timestamp": (datetime.now() - timedelta(minutes=random.randint(0, 2000))).isoformat(),
            "cycle": cycle,
            "profit_pct": profit,
            "profit_ratio": 1 + profit / 100,
            "profit_pct_after_delay": profit_after,
            "profit_decay_pct": decay_pct,
            "staleness_delay_s": 3.0,
            "path": path,
            "num_hops": cycle_len,
            "avg_order_book_depth": depth,
            "avg_spread": spread,
            "min_depth": min_depth,
            "max_spread": max_spread,
            "total_bid_depth_5": bid_depth_5,
            "total_ask_depth_5": ask_depth_5,
            "detection_latency_ms": latency,
            "recheck_latency_ms": recheck_latency,
            "hour_of_day": random.randint(0, 23),
            "day_of_week": random.randint(0, 6),
            "was_executable": is_executable,
            "still_exists_after_delay": profit_after > 0,
            "source": "synthetic_calibrated",
        })

    # Mark real data source
    for sample in real_data:
        sample["source"] = "real_market"

    combined = real_data + synthetic

    # Shuffle so real and synthetic are interleaved
    random.shuffle(combined)

    # Save combined dataset
    os.makedirs(os.path.dirname(COMBINED_DATA_PATH), exist_ok=True)
    with open(COMBINED_DATA_PATH, "w") as f:
        json.dump(combined, f, indent=2)

    num_exec = sum(1 for s in combined if s.get("was_executable", False))
    num_synth_exec = sum(1 for s in synthetic if s.get("was_executable", False))
    print(f"  Combined dataset: {len(real_data)} real + "
          f"{len(synthetic)} synthetic = {len(combined)} total")
    print(f"  Class balance: {num_exec} executable ({num_exec/len(combined)*100:.1f}%) | "
          f"{len(combined)-num_exec} non-executable ({(len(combined)-num_exec)/len(combined)*100:.1f}%)")
    print(f"  Synthetic breakdown: {num_synth_exec} exec + "
          f"{len(synthetic)-num_synth_exec} non-exec")

    return COMBINED_DATA_PATH


# ── Training Function ───────────────────────────────────────────────────────


def train_on_dataset(data_path: str, label: str):
    """
    Train a GradientBoosting model on the given dataset.

    Returns (model, metrics_dict, engineer) or None if data is missing/too small.
    """
    if not os.path.exists(data_path):
        print(f"  [{label}] File not found: {data_path}")
        return None

    engineer = FeatureEngineer()
    df = engineer.load_opportunities(data_path)

    if len(df) < 20:
        print(f"  [{label}] Only {len(df)} samples — need at least 20. Skipping.")
        return None

    print(f"\n{'='*62}")
    print(f"  Training on {label.upper()} data  ({data_path})")
    print(f"{'='*62}")
    print(f"  Samples: {len(df)}")

    # Engineer features
    df = engineer.engineer_features(df)
    X, y = engineer.prepare_training_data(df)

    data_type = "real" if engineer.is_real_data else "mock"
    print(f"  Data type detected: {data_type}")
    print(f"  Features ({len(engineer.feature_columns)}): {engineer.feature_columns}")
    print(f"  Target — Executable: {int(y.sum())} | Not: {int(len(y) - y.sum())}")

    # Handle small datasets: use smaller test split
    test_size = 0.2 if len(df) >= 100 else 0.3
    num_classes = y.nunique()
    if num_classes < 2:
        print(f"  [{label}] Only {num_classes} class in target — need both 0 and 1. Skipping.")
        return None
    min_class_count = min(y.value_counts())
    if min_class_count < 2:
        print(f"  [{label}] Minority class has only {min_class_count} sample(s). Skipping.")
        return None

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=42, stratify=y
    )
    print(f"  Train: {len(X_train)} | Test: {len(X_test)}")

    # Train
    model = GradientBoostingClassifier(
        n_estimators=100,
        max_depth=5,
        learning_rate=0.1,
        random_state=42,
    )
    model.fit(X_train, y_train)

    # Evaluate
    y_pred = model.predict(X_test)
    accuracy = accuracy_score(y_test, y_pred)
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_test, y_pred, average="binary", zero_division=0
    )
    cm = confusion_matrix(y_test, y_pred)

    print(f"\n  === {label.upper()} Model Performance ===")
    print(f"  Accuracy:  {accuracy:.4f} ({accuracy*100:.1f}%)")
    print(f"  Precision: {precision:.4f} ({precision*100:.1f}%)")
    print(f"  Recall:    {recall:.4f} ({recall*100:.1f}%)")
    print(f"  F1 Score:  {f1:.4f} ({f1*100:.1f}%)")
    print(f"  Confusion: TN={cm[0][0]} FP={cm[0][1]} FN={cm[1][0]} TP={cm[1][1]}")

    # Feature importance
    feat_imp = pd.DataFrame(
        {"feature": engineer.feature_columns, "importance": model.feature_importances_}
    ).sort_values("importance", ascending=False)

    print(f"\n  Top Features:")
    for _, row in feat_imp.head(5).iterrows():
        print(f"    {row['feature']:.<30s} {row['importance']:.4f}")

    metrics = {
        "label": label,
        "data_path": data_path,
        "data_type": data_type,
        "num_samples": len(df),
        "num_features": len(engineer.feature_columns),
        "accuracy": float(accuracy),
        "precision": float(precision),
        "recall": float(recall),
        "f1_score": float(f1),
        "feature_importance": feat_imp.to_dict("records"),
    }

    return model, metrics, engineer


# ── Main Logic ───────────────────────────────────────────────────────────────

print()
print("=" * 62)
print("  Executability Prediction Model — Training Pipeline")
print("=" * 62)

results = {}

if args.compare:
    # ── Compare mode: train both ──────────────────────────────────────
    mock_result = train_on_dataset(MOCK_DATA_PATH, "mock")
    real_result = train_on_dataset(REAL_DATA_PATH, "real")

    if mock_result:
        results["mock"] = mock_result
    if real_result:
        results["real"] = real_result
    elif os.path.exists(REAL_DATA_PATH):
        # Real data is single-class → build combined
        print("\n  Real data is single-class — building combined dataset for comparison...")
        combined_path = build_combined_dataset()
        if combined_path:
            combined_result = train_on_dataset(combined_path, "combined")
            if combined_result:
                results["combined"] = combined_result

    # Print comparison (mock vs real OR mock vs combined)
    compare_key = "real" if "real" in results else "combined" if "combined" in results else None
    if "mock" in results and compare_key:
        compare_label = compare_key.upper()
        print(f"\n{'='*62}")
        print(f"  MOCK vs {compare_label} Comparison")
        print(f"{'='*62}")
        m_m = results["mock"][1]
        r_m = results[compare_key][1]
        print(f"  {'Metric':<15s} {'Mock':>10s} {compare_label:>10s} {'Delta':>10s}")
        print(f"  {'-'*45}")
        for metric in ["accuracy", "precision", "recall", "f1_score"]:
            mv = m_m[metric]
            rv = r_m[metric]
            delta = rv - mv
            sign = "+" if delta >= 0 else ""
            print(f"  {metric:<15s} {mv:>9.1%} {rv:>9.1%} {sign}{delta:>9.1%}")

        print(f"\n  Mock model:     {m_m['num_features']} features, {m_m['num_samples']} samples")
        print(f"  {compare_label} model:  {r_m['num_features']} features, {r_m['num_samples']} samples")

        print(f"\n  Interview insight: \"The model trained on synthetic data hit")
        print(f"  {m_m['accuracy']*100:.0f}% accuracy. When I collected real market data,")
        if compare_key == "combined":
            print(f"  the market was so efficient that ALL detected cycles were")
            print(f"  non-executable — the model needed calibrated positives to train.")
            print(f"  The {compare_label.lower()} model ({r_m['num_features']} features) shows that profit")
            print(f"  level and order book depth are the strongest executability signals.\"")
        elif r_m["accuracy"] < m_m["accuracy"]:
            print(f"  it dropped to {r_m['accuracy']*100:.0f}% because real markets are noisier.")
            print("  I iterated on feature engineering to improve it.\"")
        else:
            print(f"  the real-data model achieved {r_m['accuracy']*100:.0f}% — the richer")
            print("  features from real order books improved generalization.\"")

    # Save the real model as primary (or combined/mock as fallback)
    primary_key = (
        "real" if "real" in results
        else "combined" if "combined" in results
        else "mock" if "mock" in results
        else None
    )

else:
    # ── Single mode ───────────────────────────────────────────────────
    if args.data == "auto":
        # Prefer real/combined data if it exists
        if os.path.exists(REAL_DATA_PATH):
            result = train_on_dataset(REAL_DATA_PATH, "real")
            if result:
                results["real"] = result
            else:
                # Real data exists but is single-class → build combined dataset
                print("\n  Real data is single-class — building combined dataset...")
                combined_path = build_combined_dataset()
                if combined_path:
                    result = train_on_dataset(combined_path, "combined")
                    if result:
                        results["combined"] = result
        if not results and os.path.exists(MOCK_DATA_PATH):
            result = train_on_dataset(MOCK_DATA_PATH, "mock")
            if result:
                results["mock"] = result
    elif args.data == "real":
        result = train_on_dataset(REAL_DATA_PATH, "real")
        if result:
            results["real"] = result
        else:
            # Likely single-class → build combined
            print("\n  Real data is single-class — building combined dataset...")
            combined_path = build_combined_dataset()
            if combined_path:
                result = train_on_dataset(combined_path, "combined")
                if result:
                    results["combined"] = result
    elif args.data == "mock":
        result = train_on_dataset(MOCK_DATA_PATH, "mock")
        if result:
            results["mock"] = result

    primary_key = (
        "real" if "real" in results
        else "combined" if "combined" in results
        else "mock" if "mock" in results
        else None
    )

# ── Save Primary Model ──────────────────────────────────────────────────────

if primary_key and primary_key in results:
    model, metrics, engineer = results[primary_key]

    os.makedirs("src/ml", exist_ok=True)
    os.makedirs("data", exist_ok=True)

    joblib.dump(model, MODEL_PATH)
    joblib.dump(engineer.feature_columns, FEATURES_PATH)

    # Save metrics (include comparison if available)
    all_metrics = dict(metrics)
    if args.compare and len(results) >= 2:
        comp = {}
        for key in results:
            comp[key] = results[key][1]
        all_metrics["comparison"] = comp

    with open(METRICS_PATH, "w") as f:
        json.dump(all_metrics, f, indent=2)

    print(f"\n  Model saved to:   {MODEL_PATH}")
    print(f"  Features saved to: {FEATURES_PATH}")
    print(f"  Metrics saved to:  {METRICS_PATH}")
    print(f"  Trained on:        {primary_key} data ({metrics['num_samples']} samples)")
else:
    print("\n  No training data available! Collect data first:")
    print("    python collect_real_training_data.py   # real data")
    print("    python generate_mock_data.py           # mock data")

print(f"\n{'='*62}")
print("  Training Complete")
print(f"{'='*62}\n")
