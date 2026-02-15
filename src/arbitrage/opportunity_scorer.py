import time
import json
from datetime import datetime
from typing import Dict, List, Optional

class OpportunityScorer:
    def __init__(self, output_dir='data/opportunities'):
        self.output_dir = output_dir
        self.opportunities = []
    
    def score_opportunity(self, cycle_profit_info: Dict, order_books: Dict) -> Optional[Dict]:
        """
        Score an arbitrage opportunity with features for ML
        """
        if not cycle_profit_info:
            return None
        
        # Extract features
        cycle = cycle_profit_info['cycle']
        path = cycle_profit_info['path']
        
        # Calculate order book depth features
        depth_scores = []
        spread_scores = []
        
        for step in path:
            exchange = step['exchange']
            from_curr = step['from']
            to_curr = step['to']
            symbol = f"{from_curr}/{to_curr}"
            key = f"{exchange}_{symbol}"
            
            if key in order_books and order_books[key]:
                ob = order_books[key]
                
                # Depth: How much volume at best price?
                if ob['bids'] and ob['asks']:
                    bid_depth = ob['bids'][0][1] if len(ob['bids']) > 0 else 0
                    ask_depth = ob['asks'][0][1] if len(ob['asks']) > 0 else 0
                    avg_depth = (bid_depth + ask_depth) / 2
                    depth_scores.append(avg_depth)
                    
                    # Spread: How wide is bid-ask spread?
                    spread = (ob['best_ask'] - ob['best_bid']) / ob['best_bid']
                    spread_scores.append(spread)
        
        avg_depth = sum(depth_scores) / len(depth_scores) if depth_scores else 0
        avg_spread = sum(spread_scores) / len(spread_scores) if spread_scores else 0
        
        opportunity = {
            'timestamp': datetime.now().isoformat(),
            'cycle': cycle,
            'profit_pct': cycle_profit_info['profit_pct'],
            'profit_ratio': cycle_profit_info['profit_ratio'],
            'path': path,
            
            # Features for ML
            'num_hops': len(path),
            'avg_order_book_depth': avg_depth,
            'avg_spread': avg_spread,
        }
        
        return opportunity
    
    def save_opportunity(self, opportunity: Dict):
        """Save opportunity to file"""
        self.opportunities.append(opportunity)
        
        # Save to file every 10 opportunities
        if len(self.opportunities) % 10 == 0:
            filename = f"{self.output_dir}/opportunities_{int(time.time())}.json"
            with open(filename, 'w') as f:
                json.dump(self.opportunities, f, indent=2)
            print(f"Saved {len(self.opportunities)} opportunities to {filename}")
