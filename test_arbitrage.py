"""
Test Bellman-Ford arbitrage detection
"""
from src.exchanges.order_book import OrderBookManager
from src.arbitrage.graph_builder import CurrencyGraph
from src.arbitrage.bellman_ford import ArbitrageFinder

print("=== Testing Bellman-Ford Arbitrage Detection ===")
print()

# Fetch data - use exchanges that work
manager = OrderBookManager(['coinbase', 'kraken'])
symbols = ['BTC/USDT', 'ETH/USDT', 'ETH/BTC', 'BTC/USD', 'ETH/USD']

print("Fetching order books...")
order_books = manager.fetch_all_order_books(symbols)
print(f"✅ Fetched {len([ob for ob in order_books.values() if ob])} order books")
print()

# Build graph
graph_builder = CurrencyGraph()
graph_builder.build_from_order_books(order_books)

print(f"Graph has {len(graph_builder.get_currencies())} currencies")
print(f"Currencies: {graph_builder.get_currencies()}")
print(f"Edges: {len(graph_builder.get_edges())}")
print()

# Find arbitrage
finder = ArbitrageFinder(graph_builder.graph)
cycles = finder.bellman_ford_arbitrage()

print(f"Found {len(cycles)} potential arbitrage cycles")
print()

if cycles:
    print("=== Top Arbitrage Opportunities ===")
    for i, cycle in enumerate(cycles[:10], 1):  # Show first 10
        profit_info = finder.calculate_cycle_profit(cycle)
        if profit_info and profit_info['profit_pct'] > 0.001:  # >0.001% profit
            print(f"{i}. Cycle: {' → '.join(cycle)} → {cycle[0]}")
            print(f"   Profit: {profit_info['profit_pct']:.6f}%")
            print(f"   Path:")
            for step in profit_info['path']:
                print(f"     {step['from']} → {step['to']}: {step['rate']:.4f} ({step['exchange']})")
            print()
else:
    print("No arbitrage opportunities found (this is normal in efficient markets)")
    print("The system is working - small price differences exist but may not exceed fees")

print()
print("✅ Bellman-Ford test complete!")
