"""
Analyze flash loan profitability
"""
import json
import os
import sys

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.defi.flash_loan_simulator import FlashLoanSimulator

print("=== Flash Loan Arbitrage Analysis ===")
print()

# Load some opportunities
with open('data/opportunities/mock_training_data.json', 'r') as f:
    opportunities = json.load(f)

# Initialize simulator
simulator = FlashLoanSimulator(gas_price_gwei=30, eth_price_usd=2200)

print(f"Simulator settings:")
print(f"  Gas price: 30 Gwei")
print(f"  ETH price: $2,200")
print(f"  Flash loan fee: 0.09%")
print()

profitable_count = 0
total_profit = 0
profitable_opps = []

# Analyze each opportunity
for opp in opportunities[:100]:  # First 100
    result = simulator.simulate_flash_loan_arbitrage(opp, borrow_amount_usd=10000)
    
    if result['profitable']:
        profitable_count += 1
        total_profit += result['net_profit']
        profitable_opps.append((opp, result))

print(f"=== Results ===")
print(f"Analyzed: 100 opportunities")
print(f"Profitable after costs: {profitable_count}")
print(f"Total net profit: ${total_profit:,.2f}")
if profitable_count > 0:
    print(f"Average profit per opportunity: ${total_profit/profitable_count:,.2f}")
print()

# Show top 5 profitable opportunities
print("=== Top 5 Most Profitable ===")
profitable_opps.sort(key=lambda x: x[1]['net_profit'], reverse=True)

for i, (opp, result) in enumerate(profitable_opps[:5], 1):
    print(f"{i}. Cycle: {' → '.join(opp['cycle'])}")
    print(f"   Gross profit: ${result['gross_profit']:,.2f}")
    print(f"   Flash loan fee: ${result['flash_loan_fee']:,.2f}")
    print(f"   Gas cost: ${result['gas_cost']:,.2f}")
    print(f"   Net profit: ${result['net_profit']:,.2f}")
    print(f"   ROI: {result['roi_pct']:.4f}%")
    print()

print("✅ Flash loan analysis complete!")
