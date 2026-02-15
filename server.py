"""
FastAPI backend for the Crypto Arbitrage Dashboard.

Serves data from JSON files and exposes Python module functionality
(flash loan sim, AMM sim, MEV analyzer, multi-path optimizer) as REST endpoints.
"""

import json
import math
import os
import sys
from dataclasses import asdict
from typing import Dict, List, Optional

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Ensure project root is importable
_PROJECT_ROOT = os.path.abspath(os.path.dirname(__file__))
sys.path.insert(0, _PROJECT_ROOT)

from src.defi.flash_loan_simulator import FlashLoanSimulator
from src.defi.amm_simulator import AMMSimulator, PoolState
from src.defi.mev_analyzer import MEVAnalyzer
from src.arbitrage.path_optimizer import MultiPathOptimizer, PathSpec

app = FastAPI(title="Crypto Arbitrage Engine API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

DATA_DIR = os.path.join(_PROJECT_ROOT, "data")


def _load_json(path: str):
    with open(path, "r") as f:
        return json.load(f)


def _load_opportunities():
    return _load_json(os.path.join(DATA_DIR, "opportunities", "mock_training_data.json"))


# ---------------------------------------------------------------------------
# Health & Info endpoints (for IDE/monitoring tools)
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health_check():
    """Health check endpoint for monitoring tools."""
    return {
        "status": "healthy",
        "service": "Crypto Arbitrage Engine API",
        "version": "1.0.0"
    }


@app.get("/api/model/info")
def model_info(model: str = Query(""), dataset: str = Query("")):
    """Model info endpoint (responds to IDE health checks)."""
    return {
        "model": model or "crypto-arbitrage",
        "dataset": dataset or "arbitrage-opportunities",
        "status": "operational",
        "type": "arbitrage-detection"
    }


@app.get("/api/datasets")
def list_datasets():
    """List available datasets (responds to IDE health checks)."""
    return {
        "datasets": [
            {
                "name": "opportunities",
                "type": "arbitrage-opportunities",
                "count": 1000,
                "description": "Detected arbitrage opportunities"
            },
            {
                "name": "ml-metrics",
                "type": "model-performance",
                "description": "Machine learning model metrics"
            },
            {
                "name": "portfolio-stats",
                "type": "portfolio-statistics",
                "description": "Portfolio performance statistics"
            }
        ]
    }


# ---------------------------------------------------------------------------
# GET endpoints — serve data files
# ---------------------------------------------------------------------------

@app.get("/api/opportunities")
def get_opportunities(
    min_profit: float = Query(0.0),
    min_confidence: float = Query(0.0),
    limit: int = Query(1000),
):
    data = _load_opportunities()
    filtered = [
        o for o in data
        if o.get("profit_pct", 0) >= min_profit
        and o.get("executability_score", 1) >= min_confidence
    ]
    return {"total": len(data), "filtered": len(filtered), "data": filtered[:limit]}


@app.get("/api/portfolio-stats")
def get_portfolio_stats():
    return _load_json(os.path.join(DATA_DIR, "portfolio_statistics.json"))


@app.get("/api/ml-metrics")
def get_ml_metrics():
    return _load_json(os.path.join(DATA_DIR, "ml_metrics.json"))


# ---------------------------------------------------------------------------
# Network graph — compute layout server-side with networkx
# ---------------------------------------------------------------------------

@app.get("/api/graph")
def get_graph(min_profit: float = Query(0.1)):
    import networkx as nx

    data = _load_opportunities()
    opps = [o for o in data if o.get("profit_pct", 0) >= min_profit]

    G = nx.DiGraph()
    cycles = []
    for opp in opps[:50]:
        cycle = opp.get("cycle", [])
        profit = opp.get("profit_pct", 0)
        for i in range(len(cycle)):
            src, dst = cycle[i], cycle[(i + 1) % len(cycle)]
            path_info = opp.get("path", [])
            exchange = path_info[i].get("exchange", "unknown") if i < len(path_info) else "unknown"
            if G.has_edge(src, dst):
                if profit > G[src][dst].get("profit", 0):
                    G[src][dst]["profit"] = profit
                    G[src][dst]["exchange"] = exchange
            else:
                G.add_edge(src, dst, profit=profit, exchange=exchange)
        cycles.append({"cycle": cycle, "profit_pct": profit, "num_hops": len(cycle)})

    # Compute layout
    if len(G.nodes()) > 0:
        pos = nx.spring_layout(G, seed=42, k=2.0)
    else:
        pos = {}

    nodes = []
    for node in G.nodes():
        x, y = pos.get(node, (0, 0))
        degree = G.degree(node)
        nodes.append({"id": node, "x": float(x), "y": float(y), "degree": int(degree)})

    edges = []
    for u, v, d in G.edges(data=True):
        edges.append({
            "source": u,
            "target": v,
            "exchange": d.get("exchange", "unknown"),
            "profit": d.get("profit", 0),
        })

    # Sort cycles by profit
    cycles.sort(key=lambda c: c["profit_pct"], reverse=True)

    return {
        "nodes": nodes,
        "edges": edges,
        "cycles": cycles[:20],
        "node_count": len(nodes),
        "edge_count": len(edges),
    }


# ---------------------------------------------------------------------------
# Flash loan analysis
# ---------------------------------------------------------------------------

class FlashLoanParams(BaseModel):
    min_profit: float = 0.1
    borrow_amount: float = 10000
    gas_price_gwei: float = 30
    eth_price_usd: float = 2200


@app.post("/api/flash-loans/analyze")
def analyze_flash_loans(params: FlashLoanParams):
    data = _load_opportunities()
    opps = [o for o in data if o.get("profit_pct", 0) >= params.min_profit]

    sim = FlashLoanSimulator(
        gas_price_gwei=params.gas_price_gwei,
        eth_price_usd=params.eth_price_usd,
    )

    results = []
    for opp in opps[:100]:
        r = sim.simulate_flash_loan_arbitrage(opp, params.borrow_amount)
        r["cycle"] = " -> ".join(opp.get("cycle", []))
        results.append(r)

    profitable = [r for r in results if r["profitable"]]
    total_net = sum(r["net_profit"] for r in profitable)

    return {
        "total_analyzed": len(results),
        "profitable_count": len(profitable),
        "total_net_profit": total_net,
        "avg_net_profit": total_net / len(profitable) if profitable else 0,
        "results": results,
    }


# ---------------------------------------------------------------------------
# MEV analysis
# ---------------------------------------------------------------------------

@app.get("/api/mev/analysis")
def mev_analysis(min_profit: float = Query(0.1), gas_cost: float = Query(50)):
    data = _load_opportunities()
    opps = [o for o in data if o.get("profit_pct", 0) >= min_profit][:100]

    analyzer = MEVAnalyzer()
    results = analyzer.analyze_batch(opps, gas_cost_usd=gas_cost)
    stats = analyzer.aggregate_stats(results)

    items = []
    for r in results:
        items.append({
            "opportunity_type": r.opportunity_type,
            "gross_profit": r.gross_profit_usd,
            "extractable_value": r.extractable_value_usd,
            "num_competitors": r.num_competitors,
            "expected_value": r.expected_value_usd,
            "mev_risk_score": r.mev_risk_score,
            "risk_category": r.risk_category,
            "profitable_after_competition": r.profitable_after_competition,
            "builder_tip_pct": r.builder_tip_pct,
            "bundle_success_rate": r.bundle_success_rate,
        })

    return {"stats": stats, "items": items}


class AuctionSimParams(BaseModel):
    gross_profit: float = 100
    gas_cost: float = 50
    max_bots: int = 20


@app.post("/api/mev/simulate-auction")
def simulate_auction(params: AuctionSimParams):
    analyzer = MEVAnalyzer()
    result = analyzer.simulate_auction(params.gross_profit, params.gas_cost, params.max_bots)
    return {
        "extractable_value": result.extractable_value_usd,
        "num_bots": result.num_bots,
        "winning_bid": result.winning_bid_usd,
        "winner_profit": result.winner_profit_usd,
        "profit_curve": result.profit_curve,
    }


# ---------------------------------------------------------------------------
# AMM slippage
# ---------------------------------------------------------------------------

class SlippageCurveParams(BaseModel):
    reserve0: float = 5000
    reserve1: float = 10000000
    fee: float = 0.003
    min_usd: float = 100
    max_usd: float = 500000
    steps: int = 60


@app.post("/api/amm/slippage-curve")
def slippage_curve(params: SlippageCurveParams):
    pool = PoolState(
        token0="TOKEN0", token1="TOKEN1",
        reserve0=params.reserve0, reserve1=params.reserve1,
        fee=params.fee,
    )
    sim = AMMSimulator()
    curve = sim.slippage_curve(
        pool, True,
        min_usd=params.min_usd, max_usd=params.max_usd, steps=params.steps,
    )
    return {"curve": curve, "spot_price": pool.spot_price_0to1}


class OptimalTradeParams(BaseModel):
    reserve0: float = 5000
    reserve1: float = 10000000
    fee: float = 0.003
    arb_spread_pct: float = 0.5
    gas_cost_usd: float = 50
    flash_loan_fee_pct: float = 0.0009


@app.post("/api/amm/optimal-trade")
def optimal_trade(params: OptimalTradeParams):
    pool = PoolState(
        token0="TOKEN0", token1="TOKEN1",
        reserve0=params.reserve0, reserve1=params.reserve1,
        fee=params.fee,
    )
    sim = AMMSimulator()
    result = sim.optimal_trade_size(
        pool, True,
        arb_spread_pct=params.arb_spread_pct,
        gas_cost_usd=params.gas_cost_usd,
        flash_loan_fee_pct=params.flash_loan_fee_pct,
    )
    return result


# ---------------------------------------------------------------------------
# Multi-path optimizer
# ---------------------------------------------------------------------------

class PoolConfig(BaseModel):
    reserve0: float
    reserve1: float
    fee: float
    label: str = ""


class MultiPathParams(BaseModel):
    capital: float = 50000
    arb_spread_pct: float = 0.5
    gas_price_gwei: float = 50
    eth_price_usd: float = 2000
    pools: List[PoolConfig] = []


@app.post("/api/multi-path/optimize")
def multi_path_optimize(params: MultiPathParams):
    if not params.pools:
        # Use demo pools
        optimizer = MultiPathOptimizer(params.gas_price_gwei, params.eth_price_usd)
        paths, spread = MultiPathOptimizer.demo_pools(params.arb_spread_pct)
        result = optimizer.optimize_split(paths, params.capital, spread)
    else:
        optimizer = MultiPathOptimizer(params.gas_price_gwei, params.eth_price_usd)
        paths = []
        for pc in params.pools:
            pool = PoolState(
                token0="ETH", token1="USDC",
                reserve0=pc.reserve0, reserve1=pc.reserve1, fee=pc.fee,
            )
            paths.append(PathSpec(pool=pool, zero_for_one=True, label=pc.label))
        result = optimizer.optimize_split(paths, params.capital, params.arb_spread_pct)

    return {
        "allocations": result.allocations_usd,
        "outputs": result.outputs_usd,
        "slippages": result.slippages_pct,
        "labels": result.labels,
        "total_capital": result.total_capital_usd,
        "total_output": result.total_output_usd,
        "gross_profit": result.total_gross_profit_usd,
        "gas_cost": result.gas_cost_usd,
        "flash_loan_fee": result.flash_loan_fee_usd,
        "net_profit": result.net_profit_usd,
        "roi_pct": result.roi_pct,
        "single_path_net_profit": result.single_path_net_profit_usd,
        "improvement": result.improvement_usd,
        "improvement_pct": result.improvement_pct,
    }


class SweepParams(BaseModel):
    arb_spread_pct: float = 0.5
    gas_price_gwei: float = 50
    eth_price_usd: float = 2000
    min_usd: float = 500
    max_usd: float = 200000
    steps: int = 30
    pools: List[PoolConfig] = []


@app.post("/api/multi-path/sweep")
def multi_path_sweep(params: SweepParams):
    optimizer = MultiPathOptimizer(params.gas_price_gwei, params.eth_price_usd)

    if not params.pools:
        paths, spread = MultiPathOptimizer.demo_pools(params.arb_spread_pct)
    else:
        paths = []
        spread = params.arb_spread_pct
        for pc in params.pools:
            pool = PoolState(
                token0="ETH", token1="USDC",
                reserve0=pc.reserve0, reserve1=pc.reserve1, fee=pc.fee,
            )
            paths.append(PathSpec(pool=pool, zero_for_one=True, label=pc.label))

    curve = optimizer.sweep_capital(
        paths, spread,
        min_usd=params.min_usd, max_usd=params.max_usd, steps=params.steps,
    )
    return {"curve": curve}


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
