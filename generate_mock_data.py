"""
Generate realistic mock arbitrage opportunities for ML training
"""
import json
import random
from datetime import datetime, timedelta
import numpy as np
import os

def generate_mock_opportunities(num_samples=1000):
    """Generate realistic mock arbitrage opportunities"""
    
    opportunities = []
    currencies = ['BTC', 'ETH', 'USDT', 'USD', 'USDC']
    exchanges = ['coinbase', 'kraken', 'bitstamp']
    
    start_time = datetime.now() - timedelta(days=14)
    
    for i in range(num_samples):
        # Random cycle
        cycle_length = random.choice([3, 4])
        cycle = random.sample(currencies, cycle_length)
        
        # Profit follows realistic distribution
        # Most opportunities are small (0.01% - 0.5%)
        # Few are larger (0.5% - 2%)
        if random.random() < 0.9:
            profit_pct = random.uniform(0.01, 0.5)
        else:
            profit_pct = random.uniform(0.5, 2.0)
        
        # Features (correlated with executability)
        avg_depth = random.uniform(0.1, 10.0)
        avg_spread = random.uniform(0.0001, 0.01)
        num_hops = cycle_length
        
        # Ground truth: is this opportunity executable?
        # Higher depth + lower spread + fewer hops = more likely executable
        executability_score = (
            (avg_depth / 10.0) * 0.4 +  # Depth matters most
            ((0.01 - avg_spread) / 0.01) * 0.3 +  # Lower spread better
            ((5 - num_hops) / 5) * 0.15 +  # Fewer hops better
            (profit_pct / 2.0) * 0.15  # Higher profit better
        )
        
        # Add noise (reduced so features stay predictive)
        executability_score += random.gauss(0, 0.08)
        executability_score = max(0, min(1, executability_score))
        
        # Binary label: threshold tuned for ~40-45% positive rate
        was_executable = executability_score > 0.48
        
        # Build path
        path = []
        for j in range(cycle_length):
            path.append({
                'from': cycle[j],
                'to': cycle[(j + 1) % cycle_length],
                'rate': random.uniform(0.1, 50000),
                'exchange': random.choice(exchanges)
            })
        
        opportunity = {
            'timestamp': (start_time + timedelta(minutes=i*20)).isoformat(),
            'cycle': cycle,
            'profit_pct': profit_pct,
            'profit_ratio': 1 + (profit_pct / 100),
            'path': path,
            'num_hops': num_hops,
            'avg_order_book_depth': avg_depth,
            'avg_spread': avg_spread,
            
            # Ground truth for training
            'was_executable': was_executable,
            'executability_score': executability_score
        }
        
        opportunities.append(opportunity)
    
    return opportunities

# Generate and save
print("Generating mock training data...")
opportunities = generate_mock_opportunities(1000)

os.makedirs('data/opportunities', exist_ok=True)
with open('data/opportunities/mock_training_data.json', 'w') as f:
    json.dump(opportunities, f, indent=2)

print(f"✅ Generated {len(opportunities)} mock opportunities")
print(f"   Executable: {sum(1 for o in opportunities if o['was_executable'])}")
print(f"   Non-executable: {sum(1 for o in opportunities if not o['was_executable'])}")
print()
print("Saved to: data/opportunities/mock_training_data.json")
