import json
import pandas as pd
import numpy as np
from typing import List, Dict, Tuple

class FeatureEngineer:
    def __init__(self):
        self.feature_columns = [
            'profit_pct',
            'num_hops',
            'avg_order_book_depth',
            'avg_spread',
        ]
    
    def load_opportunities(self, filepath: str) -> pd.DataFrame:
        """Load opportunities from JSON"""
        with open(filepath, 'r') as f:
            data = json.load(f)
        return pd.DataFrame(data)
    
    def engineer_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Engineer features from raw opportunity data"""
        
        # Add derived features
        df['spread_depth_ratio'] = df['avg_spread'] / (df['avg_order_book_depth'] + 1e-6)
        df['profit_per_hop'] = df['profit_pct'] / df['num_hops']
        
        # Time-based features (if timestamp available)
        if 'timestamp' in df.columns:
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df['hour_of_day'] = df['timestamp'].dt.hour
            df['day_of_week'] = df['timestamp'].dt.dayofweek
        
        # Update feature list
        self.feature_columns = [
            'profit_pct',
            'num_hops',
            'avg_order_book_depth',
            'avg_spread',
            'spread_depth_ratio',
            'profit_per_hop',
            'hour_of_day',
            'day_of_week'
        ]
        
        return df
    
    def prepare_training_data(self, df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.Series]:
        """Prepare X, y for training"""
        # Features
        X = df[self.feature_columns].fillna(0)
        
        # Target (if available)
        if 'was_executable' in df.columns:
            y = df['was_executable'].astype(int)
        else:
            # If no ground truth, create proxy based on heuristics
            y = ((df['profit_pct'] > 0.1) & 
                 (df['avg_order_book_depth'] > 1.0) &
                 (df['avg_spread'] < 0.005)).astype(int)
        
        return X, y
