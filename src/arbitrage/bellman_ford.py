import networkx as nx
from typing import List, Dict, Optional

class ArbitrageFinder:
    def __init__(self, graph: nx.DiGraph):
        self.graph = graph
    
    def bellman_ford_arbitrage(self, source: Optional[str] = None) -> List[List[str]]:
        """
        Find negative weight cycles (arbitrage opportunities) using Bellman-Ford
        
        Returns: List of cycles (each cycle is a list of currencies)
        """
        arbitrage_cycles = []
        
        # If no source specified, try all nodes
        sources = [source] if source else list(self.graph.nodes())
        
        for src in sources:
            try:
                # Bellman-Ford algorithm
                distances = {node: float('inf') for node in self.graph.nodes()}
                predecessors = {node: None for node in self.graph.nodes()}
                distances[src] = 0
                
                # Relax edges |V| - 1 times
                for _ in range(len(self.graph.nodes()) - 1):
                    for u, v, data in self.graph.edges(data=True):
                        weight = data['weight']
                        if distances[u] + weight < distances[v]:
                            distances[v] = distances[u] + weight
                            predecessors[v] = u
                
                # Check for negative cycles
                for u, v, data in self.graph.edges(data=True):
                    weight = data['weight']
                    if distances[u] + weight < distances[v]:
                        # Found negative cycle! Trace it back
                        cycle = self._extract_cycle(predecessors, v)
                        if cycle and len(cycle) > 2:  # Valid arbitrage cycle
                            arbitrage_cycles.append(cycle)
            
            except Exception as e:
                print(f"Error in Bellman-Ford for {src}: {e}")
                continue
        
        # Remove duplicates
        unique_cycles = []
        seen = set()
        for cycle in arbitrage_cycles:
            cycle_key = tuple(sorted(cycle))
            if cycle_key not in seen:
                seen.add(cycle_key)
                unique_cycles.append(cycle)
        
        return unique_cycles
    
    def _extract_cycle(self, predecessors: Dict, node: str) -> Optional[List[str]]:
        """Extract the cycle from predecessors"""
        try:
            cycle = []
            visited = set()
            current = node
            
            while current not in visited:
                visited.add(current)
                cycle.append(current)
                current = predecessors[current]
                if current is None:
                    return None
            
            # Find where cycle actually starts
            cycle_start = cycle.index(current)
            return cycle[cycle_start:]
        
        except Exception:
            return None
    
    def calculate_cycle_profit(self, cycle: List[str]) -> Optional[Dict]:
        """
        Calculate expected profit for an arbitrage cycle
        Returns: {'profit_ratio': float, 'profit_pct': float, 'path': List}
        """
        if len(cycle) < 2:
            return None
        
        # Start with 1 unit of first currency
        amount = 1.0
        path = []
        
        for i in range(len(cycle)):
            from_curr = cycle[i]
            to_curr = cycle[(i + 1) % len(cycle)]
            
            # Get exchange rate
            if self.graph.has_edge(from_curr, to_curr):
                edge_data = self.graph[from_curr][to_curr]
                rate = edge_data['rate']
                exchange = edge_data['exchange']
                
                amount *= rate
                path.append({
                    'from': from_curr,
                    'to': to_curr,
                    'rate': rate,
                    'exchange': exchange
                })
        
        profit_ratio = amount  # Should be > 1 for profitable arbitrage
        profit_pct = (profit_ratio - 1) * 100
        
        return {
            'profit_ratio': profit_ratio,
            'profit_pct': profit_pct,
            'path': path,
            'cycle': cycle
        }
