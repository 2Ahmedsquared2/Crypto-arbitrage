import networkx as nx
import math
from typing import Dict, List, Tuple, Optional

class CurrencyGraph:
    def __init__(self):
        self.graph = nx.DiGraph()
        self.exchange_rates = {}
    
    def add_trading_pair(self, base: str, quote: str, rate: float, 
                         exchange: str, reverse_rate: Optional[float] = None):
        """
        Add a trading pair to the graph
        base/quote at rate means: 1 base = rate quote
        
        Example: BTC/USDT at 45000 means:
        - BTC → USDT edge with weight -log(45000)
        - USDT → BTC edge with weight -log(1/45000)
        """
        if rate <= 0:
            return
        
        # Forward edge: base → quote
        weight = -math.log(rate)
        self.graph.add_edge(base, quote, 
                           weight=weight, 
                           rate=rate, 
                           exchange=exchange)
        
        # Reverse edge: quote → base
        if reverse_rate is None:
            reverse_rate = 1.0 / rate
        reverse_weight = -math.log(reverse_rate)
        self.graph.add_edge(quote, base, 
                           weight=reverse_weight, 
                           rate=reverse_rate, 
                           exchange=exchange)
        
        # Store for reference
        self.exchange_rates[f"{base}/{quote}"] = {
            'rate': rate,
            'exchange': exchange
        }
    
    def build_from_order_books(self, order_books: Dict):
        """Build graph from order book data"""
        for key, ob in order_books.items():
            if ob is None or ob['best_bid'] is None:
                continue
            
            exchange, symbol = key.split('_', 1)
            base, quote = symbol.split('/')
            
            # Use mid price for simplicity (or best_bid for sells, best_ask for buys)
            mid_price = (ob['best_bid'] + ob['best_ask']) / 2
            
            self.add_trading_pair(base, quote, mid_price, exchange)
    
    def get_currencies(self) -> List[str]:
        """Get all currencies in graph"""
        return list(self.graph.nodes())
    
    def get_edges(self) -> List[Dict]:
        """Get all edges with rates"""
        edges = []
        for u, v, data in self.graph.edges(data=True):
            edges.append({
                'from': u,
                'to': v,
                'rate': data['rate'],
                'weight': data['weight'],
                'exchange': data['exchange']
            })
        return edges
