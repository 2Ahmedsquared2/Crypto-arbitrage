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
        Add a trading pair to the graph.
        base/quote at rate means: 1 base = rate quote
        
        Example: BTC/USDT at 45000 means:
        - BTC → USDT edge with weight -log(45000)
        - USDT → BTC edge with weight -log(1/45000)

        When multiple venues provide the same edge, the BETTER rate
        (higher = more favourable for the trader) is kept.  This lets
        Bellman-Ford find cross-venue arbitrage by combining the best
        available rate at each hop.
        """
        if rate <= 0:
            return
        
        # Forward edge: base → quote
        weight = -math.log(rate)
        if self.graph.has_edge(base, quote):
            existing = self.graph[base][quote]
            if rate > existing['rate']:
                self.graph[base][quote].update(
                    weight=weight, rate=rate, exchange=exchange)
        else:
            self.graph.add_edge(base, quote, 
                               weight=weight, rate=rate, exchange=exchange)
        
        # Reverse edge: quote → base
        if reverse_rate is None:
            reverse_rate = 1.0 / rate
        reverse_weight = -math.log(reverse_rate)
        if self.graph.has_edge(quote, base):
            existing = self.graph[quote][base]
            if reverse_rate > existing['rate']:
                self.graph[quote][base].update(
                    weight=reverse_weight, rate=reverse_rate, exchange=exchange)
        else:
            self.graph.add_edge(quote, base, 
                               weight=reverse_weight, rate=reverse_rate,
                               exchange=exchange)
        
        # Store for reference
        key = f"{base}/{quote}"
        self.exchange_rates[key] = {
            'rate': rate,
            'exchange': exchange
        }
    
    def build_from_order_books(self, order_books: Dict):
        """Build graph from order book data"""
        for key, ob in order_books.items():
            if ob is None or ob['best_bid'] is None:
                continue
            
            exchange = ob['exchange']
            symbol = ob['symbol']
            base, quote = symbol.split('/')
            
            # Use mid price for simplicity (or best_bid for sells, best_ask for buys)
            mid_price = (ob['best_bid'] + ob['best_ask']) / 2
            
            self.add_trading_pair(base, quote, mid_price, exchange)
    
    def build_from_dex_prices(self, dex_prices: Dict):
        """
        Add DEX (Uniswap V3) prices into the graph.

        Parameters
        ----------
        dex_prices : dict
            Output of DEXPriceFetcher.fetch_all_prices().
            Each value has keys: base, quote, price, fee_pct, venue.
        """
        for _pair_name, data in dex_prices.items():
            base = data["base"]
            quote = data["quote"]
            price = data["price"]
            fee_pct = data.get("fee_pct", 0)
            venue = data.get("venue", "uniswap_v3")

            if price <= 0:
                continue

            # Effective rate after swap fee (taker pays the fee)
            effective_price = price * (1 - fee_pct)
            effective_reverse = (1.0 / price) * (1 - fee_pct)

            self.add_trading_pair(
                base, quote, effective_price, venue,
                reverse_rate=effective_reverse,
            )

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

    def get_venue_summary(self) -> Dict:
        """Return a summary of edges grouped by venue/exchange."""
        venues: Dict[str, int] = {}
        for _u, _v, data in self.graph.edges(data=True):
            venue = data.get('exchange', 'unknown')
            venues[venue] = venues.get(venue, 0) + 1
        return venues
