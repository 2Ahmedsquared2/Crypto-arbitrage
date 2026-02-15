"""
Real-time executability prediction using the trained ML model.

Automatically adapts to whatever feature set the saved model was trained with
(mock features vs richer real-data features).
"""
import os
import joblib
import pandas as pd
import numpy as np
from typing import Dict, List
from datetime import datetime


class ExecutabilityPredictor:
    def __init__(self, model_path=None, features_path=None):
        # Resolve paths relative to this file's directory
        base_dir = os.path.dirname(os.path.abspath(__file__))

        if model_path is None:
            model_path = os.path.join(base_dir, "executability_model.pkl")
        if features_path is None:
            features_path = os.path.join(base_dir, "feature_columns.pkl")

        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"Model not found at {model_path}. Run train_model.py first."
            )

        self.model = joblib.load(model_path)
        self.feature_columns: List[str] = joblib.load(features_path)

    def _build_features(self, opportunity: Dict) -> Dict:
        """
        Build the full feature dict from an opportunity, filling any
        missing columns with sensible defaults so the predictor works
        regardless of whether the model was trained on mock or real data.
        """
        now = datetime.now()

        # ── Base features ────────────────────────────────────────────
        features = {
            "profit_pct": opportunity.get("profit_pct", 0),
            "num_hops": opportunity.get("num_hops", 0),
            "avg_order_book_depth": opportunity.get("avg_order_book_depth", 0),
            "avg_spread": opportunity.get("avg_spread", 0),
        }

        # ── Derived features ─────────────────────────────────────────
        features["spread_depth_ratio"] = features["avg_spread"] / (
            features["avg_order_book_depth"] + 1e-6
        )
        hops = features["num_hops"] if features["num_hops"] > 0 else 1
        features["profit_per_hop"] = features["profit_pct"] / hops

        # Time
        ts = opportunity.get("timestamp")
        if ts:
            try:
                dt = pd.to_datetime(ts)
                features["hour_of_day"] = dt.hour
                features["day_of_week"] = dt.dayofweek
            except Exception:
                features["hour_of_day"] = now.hour
                features["day_of_week"] = now.weekday()
        else:
            features["hour_of_day"] = now.hour
            features["day_of_week"] = now.weekday()

        # ── Real-data features (fill from opportunity or default) ────
        features["min_depth"] = opportunity.get("min_depth", features["avg_order_book_depth"])
        features["max_spread"] = opportunity.get("max_spread", features["avg_spread"])
        features["total_bid_depth_5"] = opportunity.get("total_bid_depth_5", 0)
        features["total_ask_depth_5"] = opportunity.get("total_ask_depth_5", 0)
        features["detection_latency_ms"] = opportunity.get("detection_latency_ms", 0)
        features["recheck_latency_ms"] = opportunity.get("recheck_latency_ms", 0)
        features["profit_decay_pct"] = opportunity.get("profit_decay_pct", 0)

        # Computed real-data features
        features["bid_ask_depth_ratio"] = features["total_bid_depth_5"] / (
            features["total_ask_depth_5"] + 1e-6
        )
        features["depth_spread_imbalance"] = (
            features["avg_order_book_depth"] - features["avg_spread"] * 1000
        )
        features["log_profit"] = float(np.log1p(max(features["profit_pct"], 0)))

        return features

    def predict(self, opportunity: Dict) -> Dict:
        """
        Predict if an opportunity is executable.

        Returns:
            {'executable': bool, 'confidence': float, 'features': dict}
        """
        features = self._build_features(opportunity)

        # Build DataFrame with exactly the columns the model expects
        row = {col: features.get(col, 0) for col in self.feature_columns}
        X = pd.DataFrame([row])[self.feature_columns]

        prediction = self.model.predict(X)[0]
        confidence = float(self.model.predict_proba(X)[0][1])

        return {
            "executable": bool(prediction),
            "confidence": confidence,
            "features": features,
        }

    def predict_batch(self, opportunities: list) -> list:
        """Predict executability for a list of opportunities."""
        return [self.predict(opp) for opp in opportunities]
