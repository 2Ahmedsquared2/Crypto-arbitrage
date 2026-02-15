"""
Test exchange connections and order book fetching
"""
from src.exchanges.exchange_config import get_exchange
from src.exchanges.order_book import OrderBookManager

print("Testing exchange connections...")
print()

# Test basic connection
exchanges = ['coinbase', 'kraken', 'bitstamp']
symbols = ['BTC/USDT', 'ETH/USDT']

print(f"Exchanges: {exchanges}")
print(f"Symbols: {symbols}")
print()

manager = OrderBookManager(exchanges)
print("✅ Exchange connections initialized")
print()

print("Fetching order books...")
order_books = manager.fetch_all_order_books(symbols)

print()
print("=== Order Book Results ===")
for key, ob in order_books.items():
    if ob:
        print(f"{key}:")
        print(f"  Bid: ${ob['best_bid']:,.2f}")
        print(f"  Ask: ${ob['best_ask']:,.2f}")
        spread = ((ob['best_ask'] - ob['best_bid']) / ob['best_bid']) * 100
        print(f"  Spread: {spread:.4f}%")
    else:
        print(f"{key}: ❌ Failed to fetch")

print()
print("✅ Test complete!")
