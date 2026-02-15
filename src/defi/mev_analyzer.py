"""
MEV (Maximal Extractable Value) Competition Analyzer.

Models the game-theoretic dynamics of on-chain arbitrage competition:

1. **Priority Gas Auction (PGA):**  Multiple bots see the same arbitrage
   opportunity in the mempool and bid up the priority fee until only one
   winner remains.  In a symmetric first-price sealed-bid auction with
   N rational bidders, the Nash-equilibrium bid is:

       bid* = EV × (N − 1) / N

   where EV = gross_profit − base_gas_cost.

2. **Expected Profit:**  For any single bot the expected per-opportunity
   profit is:

       E[profit] = EV / N − overhead

   With 5+ bots, most opportunities collapse to near-zero expected value.

3. **Flashbots Bundle Competition:**  On Ethereum, Flashbots allows bots
   to submit bundles that are ordered by effective gas tip.  We model the
   competitive dynamics using publicly available Flashbots relay data to
   calibrate the number of competing searchers per opportunity class
   (simple arb, triangular, cross-DEX, CEX-DEX).

4. **MEV Risk Score:**  A composite 0–100 score estimating how likely it
   is that MEV competition will erode your profit.  Higher = riskier.

References
----------
- Flashbots: https://docs.flashbots.net
- MEV-Explore: https://explore.flashbots.net
- Daian et al. "Flash Boys 2.0" (2019)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


# ── Constants ────────────────────────────────────────────────────────────────

# Calibrated from Flashbots relay stats and MEV-Explore data.
# Average number of competing searcher bots per opportunity type.
DEFAULT_COMPETITOR_COUNTS: Dict[str, int] = {
    "simple_arb":     12,    # direct A→B cross-DEX arb  — very crowded
    "triangular":      7,    # A→B→C→A cycles            — moderately crowded
    "cross_venue":     5,    # CEX-DEX hybrid paths       — fewer bots can do this
    "long_tail":       3,    # obscure tokens / new pools — least competition
}

# Average Flashbots bundle success rate by opportunity class.
# (Percentage of submitted bundles that land on-chain.)
BUNDLE_SUCCESS_RATES: Dict[str, float] = {
    "simple_arb":     0.08,   #  8% — fierce competition
    "triangular":     0.14,   # 14%
    "cross_venue":    0.22,   # 22%
    "long_tail":      0.35,   # 35%
}

# Flashbots builder tip percentages (fraction of EV paid to block builder).
# Calibrated from https://explore.flashbots.net aggregate stats.
BUILDER_TIP_PCT: Dict[str, float] = {
    "simple_arb":     0.92,   # 92% of EV goes to builder — almost nothing left
    "triangular":     0.85,
    "cross_venue":    0.75,
    "long_tail":      0.60,
}

# Fixed overhead per opportunity evaluation (off-chain compute, RPC calls, etc.)
SEARCHER_OVERHEAD_USD = 0.10


# ── Data classes ─────────────────────────────────────────────────────────────

@dataclass
class MEVCompetitionResult:
    """Result of MEV competition analysis for a single opportunity."""

    # Opportunity basics
    gross_profit_usd: float
    base_gas_cost_usd: float
    extractable_value_usd: float   # gross_profit - base_gas

    # Auction dynamics
    opportunity_type: str           # simple_arb / triangular / cross_venue / long_tail
    num_competitors: int
    nash_equilibrium_bid_usd: float
    expected_profit_per_bot_usd: float

    # Flashbots-calibrated view
    bundle_success_rate: float
    builder_tip_pct: float
    profit_after_builder_tip_usd: float
    expected_value_usd: float       # success_rate × profit_after_tip

    # Risk assessment
    mev_risk_score: int             # 0–100  (higher = riskier)
    risk_category: str              # "Low" / "Medium" / "High" / "Extreme"
    profitable_after_competition: bool


@dataclass
class AuctionSimulationResult:
    """Result of simulating a priority gas auction with N bots."""

    num_bots: int
    extractable_value_usd: float
    winning_bid_usd: float
    winner_profit_usd: float
    expected_profit_per_bot_usd: float
    builder_revenue_usd: float
    # What happens as N increases
    profit_curve: List[Dict]        # [{n_bots, winner_profit, expected_profit}, ...]


# ── MEV Analyzer ─────────────────────────────────────────────────────────────

class MEVAnalyzer:
    """
    Analyze MEV competition dynamics for arbitrage opportunities.

    Core model: first-price sealed-bid auction among symmetric rational
    searchers.  Calibrated with Flashbots relay statistics.
    """

    def __init__(
        self,
        competitor_counts: Optional[Dict[str, int]] = None,
        bundle_success_rates: Optional[Dict[str, float]] = None,
        builder_tip_pcts: Optional[Dict[str, float]] = None,
    ):
        self.competitor_counts = competitor_counts or DEFAULT_COMPETITOR_COUNTS
        self.bundle_success_rates = bundle_success_rates or BUNDLE_SUCCESS_RATES
        self.builder_tip_pcts = builder_tip_pcts or BUILDER_TIP_PCT

    # ── Opportunity classification ────────────────────────────────────────

    @staticmethod
    def classify_opportunity(
        num_hops: int = 2,
        involves_dex: bool = False,
        involves_cex: bool = False,
        token_market_cap: str = "large",   # "large" / "mid" / "small"
        num_exchanges: int = 1,
        profit_usd: float = 0.0,
    ) -> str:
        """
        Classify an arbitrage opportunity to estimate competition level.

        Returns one of: simple_arb, triangular, cross_venue, long_tail.

        Classification logic (evaluated in priority order):
          1. Small/obscure tokens → long_tail (fewest bots monitor these)
          2. DEX+CEX hybrid paths → cross_venue (requires on-chain + off-chain infra)
          3. Tiny gross profit (< $10) → long_tail (big bots ignore dust)
          4. 3+ hops → triangular (multi-hop cycle detection needed)
          5. 2-hop across exchanges → simple_arb (most common, most competitive)
          6. Default → simple_arb
        """
        if token_market_cap == "small":
            return "long_tail"
        if involves_dex and involves_cex:
            return "cross_venue"
        if 0 < profit_usd < 25.0:
            return "long_tail"
        if num_hops >= 3:
            return "triangular"
        if num_exchanges >= 2:
            return "simple_arb"
        return "simple_arb"

    # ── Nash equilibrium auction model ────────────────────────────────────

    @staticmethod
    def nash_equilibrium_bid(
        extractable_value: float,
        n_bots: int,
    ) -> float:
        """
        Compute the Nash equilibrium bid in a symmetric first-price
        sealed-bid auction with N bidders and uniformly distributed
        private values.

        In the symmetric equilibrium, each bot bids:

            bid* = EV × (N − 1) / N

        As N → ∞, the bid → EV (all profit goes to the builder).
        """
        if n_bots <= 0 or extractable_value <= 0:
            return 0.0
        if n_bots == 1:
            return 0.0   # monopolist pays nothing above base gas
        return extractable_value * (n_bots - 1) / n_bots

    @staticmethod
    def expected_profit_per_bot(
        extractable_value: float,
        n_bots: int,
    ) -> float:
        """
        Expected profit for each participating bot.

        In the symmetric equilibrium, each bot wins with probability 1/N
        and earns EV − bid* = EV/N when they win.

        E[profit] = (1/N) × (EV/N) = EV / N²

        This shows the brutal reality of MEV competition: with 5 bots,
        winner profit is EV/5 but expected profit is only EV/25.  With 10
        bots, winner gets EV/10 but expected is EV/100 — practically zero.
        """
        if n_bots <= 0 or extractable_value <= 0:
            return 0.0
        return extractable_value / (n_bots * n_bots)

    # ── Full competition analysis ─────────────────────────────────────────

    def analyze_opportunity(
        self,
        gross_profit_usd: float,
        base_gas_cost_usd: float,
        num_hops: int = 2,
        involves_dex: bool = True,
        involves_cex: bool = False,
        token_market_cap: str = "large",
        custom_n_bots: Optional[int] = None,
        num_exchanges: int = 1,
        profit_usd: float = 0.0,
    ) -> MEVCompetitionResult:
        """
        Full MEV competition analysis for one opportunity.

        Parameters
        ----------
        gross_profit_usd : float
            Raw arbitrage profit before any competition / fees.
        base_gas_cost_usd : float
            Minimum gas cost (without priority fee bidding).
        num_hops : int
            Number of swaps in the path.
        involves_dex, involves_cex : bool
            Whether the path touches DEX and/or CEX venues.
        token_market_cap : str
            "large", "mid", or "small" — affects competition estimate.
        custom_n_bots : int, optional
            Override the default competitor count.
        num_exchanges : int
            Number of distinct exchanges in the path.
        profit_usd : float
            Estimated gross profit in USD (used for dust-level classification).

        Returns
        -------
        MEVCompetitionResult
        """
        # Extractable value
        ev = max(0.0, gross_profit_usd - base_gas_cost_usd)

        # Classify
        opp_type = self.classify_opportunity(
            num_hops, involves_dex, involves_cex, token_market_cap,
            num_exchanges=num_exchanges,
            profit_usd=profit_usd,
        )

        # Dynamic competitor count: high-EV opportunities attract more bots,
        # low-EV ones attract fewer.  This is realistic — rational searchers
        # only compete when the expected payoff justifies compute + gas costs.
        base_n = custom_n_bots or self.competitor_counts.get(opp_type, 5)
        if custom_n_bots is None:
            if ev > 100:
                n_bots = base_n + 4       # premium — everyone fights for this
            elif ev > 50:
                n_bots = base_n + 2       # attractive
            elif ev > 15:
                n_bots = base_n           # baseline
            elif ev > 5:
                n_bots = max(2, base_n - 2)  # marginal — fewer bots bother
            else:
                n_bots = max(1, base_n - 4)  # dust — barely worth competing
        else:
            n_bots = custom_n_bots

        # Nash equilibrium bid
        ne_bid = self.nash_equilibrium_bid(ev, n_bots)

        # Expected profit (simple model)
        exp_profit = self.expected_profit_per_bot(ev, n_bots) - SEARCHER_OVERHEAD_USD

        # Flashbots-calibrated model
        success_rate = self.bundle_success_rates.get(opp_type, 0.15)
        tip_pct = self.builder_tip_pcts.get(opp_type, 0.80)

        profit_after_tip = ev * (1 - tip_pct)
        expected_value = success_rate * profit_after_tip - SEARCHER_OVERHEAD_USD

        # Risk score (0–100)
        risk_score = self._compute_risk_score(
            ev, n_bots, success_rate, tip_pct, gross_profit_usd,
        )

        # Risk category
        if risk_score >= 80:
            risk_cat = "Extreme"
        elif risk_score >= 60:
            risk_cat = "High"
        elif risk_score >= 35:
            risk_cat = "Medium"
        else:
            risk_cat = "Low"

        return MEVCompetitionResult(
            gross_profit_usd=gross_profit_usd,
            base_gas_cost_usd=base_gas_cost_usd,
            extractable_value_usd=ev,
            opportunity_type=opp_type,
            num_competitors=n_bots,
            nash_equilibrium_bid_usd=ne_bid,
            expected_profit_per_bot_usd=exp_profit,
            bundle_success_rate=success_rate,
            builder_tip_pct=tip_pct,
            profit_after_builder_tip_usd=profit_after_tip,
            expected_value_usd=expected_value,
            mev_risk_score=risk_score,
            risk_category=risk_cat,
            profitable_after_competition=expected_value > 0,
        )

    # ── Priority gas auction simulation ───────────────────────────────────

    def simulate_auction(
        self,
        gross_profit_usd: float,
        base_gas_cost_usd: float,
        max_bots: int = 20,
    ) -> AuctionSimulationResult:
        """
        Simulate the priority gas auction for 1…max_bots competitors.

        Shows how profit degrades as more bots enter.

        Returns
        -------
        AuctionSimulationResult with the full profit-vs-competitors curve.
        """
        ev = max(0.0, gross_profit_usd - base_gas_cost_usd)

        curve = []
        for n in range(1, max_bots + 1):
            bid = self.nash_equilibrium_bid(ev, n)
            winner_profit = ev - bid
            exp_per_bot = self.expected_profit_per_bot(ev, n) - SEARCHER_OVERHEAD_USD

            curve.append({
                "n_bots": n,
                "winning_bid_usd": bid,
                "winner_profit_usd": winner_profit,
                "expected_profit_per_bot_usd": exp_per_bot,
                "builder_revenue_usd": bid,
            })

        # Values at the "typical" competition level (first entry with n≥5)
        typical = next((c for c in curve if c["n_bots"] >= 5), curve[-1])

        return AuctionSimulationResult(
            num_bots=typical["n_bots"],
            extractable_value_usd=ev,
            winning_bid_usd=typical["winning_bid_usd"],
            winner_profit_usd=typical["winner_profit_usd"],
            expected_profit_per_bot_usd=typical["expected_profit_per_bot_usd"],
            builder_revenue_usd=typical["builder_revenue_usd"],
            profit_curve=curve,
        )

    # ── Batch analysis ────────────────────────────────────────────────────

    def analyze_batch(
        self,
        opportunities: List[Dict],
        gas_cost_usd: float = 50.0,
    ) -> List[MEVCompetitionResult]:
        """
        Analyze a batch of opportunities from the mock/real dataset.

        Each opportunity dict should have at minimum:
            - profit_pct (float)
            - num_hops (int)
        Optionally:
            - borrow_amount (float, default 10000)

        Returns list of MEVCompetitionResult.
        """
        CEX_KEYWORDS = ("binance", "coinbase", "kraken", "bitstamp", "ftx", "gemini")
        DEX_KEYWORDS = ("uniswap", "sushiswap", "dex", "curve", "balancer", "pancake")

        results = []
        for opp in opportunities:
            profit_pct = opp.get("profit_pct", 0)
            borrow = opp.get("borrow_amount", 10_000)
            gross_profit = borrow * (profit_pct / 100)
            num_hops = opp.get("num_hops", 3)

            # Scale gas cost with path complexity:
            # The provided gas_cost_usd is a baseline for a 2-hop path.
            # Each additional hop adds ~$10 in swap gas.  This creates
            # realistic EV variance across different path lengths.
            hop_gas = gas_cost_usd + max(0, num_hops - 2) * 9.9

            # Infer venue involvement from path data if available
            path = opp.get("path", [])
            exchanges_used = set()
            for step in path:
                exc = step.get("exchange", "")
                exchanges_used.add(exc.lower())

            # Use substring matching so "binance_us" matches "binance", etc.
            involves_dex = any(
                any(kw in e for kw in DEX_KEYWORDS)
                for e in exchanges_used
            )
            involves_cex = any(
                any(kw in e for kw in CEX_KEYWORDS)
                for e in exchanges_used
            )

            # Default: assume DEX for flash loan context
            if not involves_dex and not involves_cex:
                involves_dex = True

            # Count distinct exchanges for cross-venue detection
            num_exchanges = len(exchanges_used - {""})

            result = self.analyze_opportunity(
                gross_profit_usd=gross_profit,
                base_gas_cost_usd=hop_gas,
                num_hops=num_hops,
                involves_dex=involves_dex,
                involves_cex=involves_cex,
                num_exchanges=num_exchanges,
                profit_usd=gross_profit,
            )
            results.append(result)

        return results

    # ── Aggregate stats ───────────────────────────────────────────────────

    @staticmethod
    def aggregate_stats(results: List[MEVCompetitionResult]) -> Dict:
        """
        Compute aggregate statistics from a batch of MEV analyses.
        """
        if not results:
            return {}

        total = len(results)
        profitable = sum(1 for r in results if r.profitable_after_competition)
        avg_risk = sum(r.mev_risk_score for r in results) / total
        total_ev = sum(r.extractable_value_usd for r in results)
        total_expected = sum(r.expected_value_usd for r in results)
        total_to_builders = sum(
            r.extractable_value_usd * r.builder_tip_pct for r in results
        )

        # Category breakdown
        categories = {}
        for r in results:
            categories[r.risk_category] = categories.get(r.risk_category, 0) + 1

        # Type breakdown
        types = {}
        for r in results:
            types[r.opportunity_type] = types.get(r.opportunity_type, 0) + 1

        return {
            "total_opportunities": total,
            "profitable_after_mev": profitable,
            "profitable_pct": (profitable / total) * 100 if total else 0,
            "avg_mev_risk_score": avg_risk,
            "total_extractable_value_usd": total_ev,
            "total_expected_value_usd": total_expected,
            "total_value_to_builders_usd": total_to_builders,
            "builder_capture_pct": (total_to_builders / total_ev * 100) if total_ev > 0 else 0,
            "risk_category_breakdown": categories,
            "opportunity_type_breakdown": types,
        }

    # ── Internal helpers ──────────────────────────────────────────────────

    @staticmethod
    def _compute_risk_score(
        ev: float,
        n_bots: int,
        success_rate: float,
        tip_pct: float,
        gross_profit: float,
    ) -> int:
        """
        Compute composite MEV risk score (0–100).

        All factors scale dynamically with competition level so that
        the score varies meaningfully across opportunities — not just
        across opportunity *types*.

        When there's only 1 bot (no competition):
          - Builder tip is near-zero (monopolist doesn't need to bribe)
          - Bundle success rate is high (no one to compete with)
          → Low risk score

        When there are 10+ bots:
          - Builder tip approaches the type's base rate
          - Success rate drops to type's base rate
          → High/Extreme risk score

        Factors:
        1. Competition intensity (primary driver)        — 40%
        2. Effective builder tip (scales with competition) — 20%
        3. Execution difficulty (scales with competition)  — 20%
        4. EV thinness (profit viability after gas)        — 20%
        """
        # Competition ratio: how crowded this opportunity is
        comp_ratio = min(1.0, n_bots / 12.0)

        # Effective builder tip: scales from 20% of base (monopolist) to full base
        eff_tip = tip_pct * (0.2 + 0.8 * comp_ratio)

        # Effective success rate: from 70% (alone) down to type's base rate (crowded)
        eff_success = 0.70 - (0.70 - success_rate) * comp_ratio

        # EV thinness: how much gas eats into the profit
        if gross_profit > 0:
            ev_ratio = max(0, ev) / gross_profit
            thinness = 1.0 - min(1.0, ev_ratio)
        else:
            thinness = 1.0

        raw = (
            comp_ratio * 0.40
            + eff_tip * 0.20
            + (1.0 - eff_success) * 0.20
            + thinness * 0.20
        )

        return int(round(raw * 100))
