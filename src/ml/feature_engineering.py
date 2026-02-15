"""
Feature engineering for the arbitrage executability ML model.

Supports two data modes:
  - Mock data  (from generate_mock_data.py) — basic features only
  - Real data  (from collect_real_training_data.py) — richer features incl.
    depth ratios, latency, staleness metrics, and timing

The engineer auto-detects which columns are available and adapts.
"""

import json
import pandas as pd
import numpy as np
from typing import List, Dict, Tuple


class FeatureEngineer:
    """Extracts and engineers features for the executability classifier."""

    # Base features expected in both mock and real data
    BASE_FEATURES = [
        "profit_pct",
        "num_hops",
        "avg_order_book_depth",
        "avg_spread",
    ]

    # Derived features we always compute
    DERIVED_FEATURES = [
        "spread_depth_ratio",
        "profit_per_hop",
        "hour_of_day",
        "day_of_week",
    ]

    # Extra features only present in real data
    REAL_DATA_FEATURES = [
        "min_depth",
        "max_spread",
        "total_bid_depth_5",
        "total_ask_depth_5",
        "detection_latency_ms",
        "recheck_latency_ms",
        "profit_decay_pct",
        "depth_spread_imbalance",
        "bid_ask_depth_ratio",
        "log_profit",
    ]

    def __init__(self):
        self.feature_columns: List[str] = []
        self._is_real_data = False

    @property
    def is_real_data(self) -> bool:
        return self._is_real_data

    # ── I/O ──────────────────────────────────────────────────────────────

    def load_opportunities(self, filepath: str) -> pd.DataFrame:
        """Load opportunities from a JSON file."""
        with open(filepath, "r") as f:
            data = json.load(f)
        return pd.DataFrame(data)

    # ── Feature Engineering ──────────────────────────────────────────────

    def engineer_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Engineer all features from raw opportunity data.
        Auto-detects whether this is mock or real data.
        """
        # --- Derived features (always) ---------------------------------
        df["spread_depth_ratio"] = df["avg_spread"] / (
            df["avg_order_book_depth"] + 1e-6
        )
        df["profit_per_hop"] = df["profit_pct"] / df["num_hops"].clip(lower=1)

        # Time features
        if "timestamp" in df.columns:
            df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
            df["hour_of_day"] = df["timestamp"].dt.hour.fillna(12).astype(int)
            df["day_of_week"] = df["timestamp"].dt.dayofweek.fillna(3).astype(int)
        else:
            df["hour_of_day"] = 12
            df["day_of_week"] = 3

        # --- Real-data features (if columns present) -------------------
        self._is_real_data = "detection_latency_ms" in df.columns

        if self._is_real_data:
            # Bid/ask depth ratio: imbalance signal
            df["bid_ask_depth_ratio"] = df["total_bid_depth_5"] / (
                df["total_ask_depth_5"] + 1e-6
            )
            # Depth-spread imbalance
            df["depth_spread_imbalance"] = (
                df["avg_order_book_depth"] - df["avg_spread"] * 1000
            )
            # Log profit (compress dynamic range)
            df["log_profit"] = np.log1p(df["profit_pct"].clip(lower=0))

            # Fill any NaN in real-data columns
            for col in self.REAL_DATA_FEATURES:
                if col in df.columns:
                    df[col] = df[col].fillna(0)

        # --- Assemble final feature list --------------------------------
        self.feature_columns = list(self.BASE_FEATURES + self.DERIVED_FEATURES)

        if self._is_real_data:
            for feat in self.REAL_DATA_FEATURES:
                if feat in df.columns:
                    self.feature_columns.append(feat)

        # De-duplicate (safety)
        seen = set()
        unique = []
        for f in self.feature_columns:
            if f not in seen:
                seen.add(f)
                unique.append(f)
        self.feature_columns = unique

        return df

    # ── Training Data ────────────────────────────────────────────────────

    def prepare_training_data(
        self, df: pd.DataFrame
    ) -> Tuple[pd.DataFrame, pd.Series]:
        """
        Prepare X (features) and y (labels) for training.

        Label logic:
          - If 'was_executable' column exists → use it (real ground truth)
          - Otherwise → heuristic proxy from mock data
        """
        X = df[self.feature_columns].fillna(0)

        if "was_executable" in df.columns:
            y = df["was_executable"].astype(int)
        else:
            # Heuristic proxy for mock data
            y = (
                (df["profit_pct"] > 0.1)
                & (df["avg_order_book_depth"] > 1.0)
                & (df["avg_spread"] < 0.005)
            ).astype(int)

        return X, y
