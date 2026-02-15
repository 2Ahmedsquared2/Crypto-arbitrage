from .exchange_config import get_exchange
import time
from typing import Dict, List, Optional

class OrderBookManager:
    def __init__(self, exchanges: List[str]):
        self.exchanges = {
            name: get_exchange(name) for name in exchanges
        }
    
    def fetch_order_book(self, exchange_name: str, symbol: str, limit=5) -> Optional[Dict]:
        """Fetch order book for a trading pair"""
        try:
            exchange = self.exchanges[exchange_name]
            order_book = exchange.fetch_order_book(symbol, limit=limit)
            
            return {
                'exchange': exchange_name,
                'symbol': symbol,
                'timestamp': order_book['timestamp'],
                'bids': order_book['bids'],  # [[price, volume], ...]
                'asks': order_book['asks'],
                'best_bid': order_book['bids'][0][0] if order_book['bids'] else None,
                'best_ask': order_book['asks'][0][0] if order_book['asks'] else None,
            }
        except Exception as e:
            print(f"Error fetching {symbol} from {exchange_name}: {e}")
            return None
    
    def fetch_all_order_books(self, symbols: List[str]) -> Dict:
        """Fetch order books across all exchanges"""
        results = {}
        for exchange_name in self.exchanges.keys():
            for symbol in symbols:
                key = f"{exchange_name}_{symbol}"
                results[key] = self.fetch_order_book(exchange_name, symbol)
                time.sleep(0.1)  # Rate limiting
        return results
