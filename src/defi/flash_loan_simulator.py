"""
Flash Loan Arbitrage Simulator.

Calculates profitability of flash-loan-funded arbitrage on Ethereum,
including:
  - Aave / dYdX borrow fees
  - Gas costs (base + per-swap + flash-loan overhead)
  - **AMM slippage** via the constant-product model (when pool data available)

The simulator supports two modes:
  1. **Flat mode** (legacy) — uses a fixed profit_pct with no slippage.
  2. **AMM-aware mode** — uses AMMSimulator to compute real slippage for
     each DEX hop, so net profit shrinks with trade size.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from src.defi.amm_simulator import AMMSimulator, PoolState, SwapResult


class FlashLoanSimulator:
    """Simulate flash loan arbitrage on Ethereum."""

    # ── Protocol fee constants ─────────────────────────────────────────
    AAVE_FLASH_LOAN_FEE = 0.0009   # 0.09 %
    DYDX_FLASH_LOAN_FEE = 0.0000   # free (gas only)

    # ── Gas constants (Gwei) ───────────────────────────────────────────
    BASE_GAS = 21_000
    SWAP_GAS = 150_000             # per DEX swap
    FLASH_LOAN_GAS = 200_000       # flash loan overhead

    def __init__(
        self,
        gas_price_gwei: float = 50,
        eth_price_usd: float = 2000,
    ):
        self.gas_price_gwei = gas_price_gwei
        self.eth_price_usd = eth_price_usd
        self._amm = AMMSimulator()

    # ── Gas helpers ────────────────────────────────────────────────────

    def estimate_gas_cost_usd(self, num_swaps: int) -> float:
        """Estimate total gas cost in USD for a flash-loan transaction."""
        total_gas = (
            self.BASE_GAS
            + self.FLASH_LOAN_GAS
            + num_swaps * self.SWAP_GAS
        )
        gas_eth = (total_gas * self.gas_price_gwei) / 1e9
        return gas_eth * self.eth_price_usd

    # ── Legacy flat-mode simulation (backwards compatible) ─────────────

    def simulate_flash_loan_arbitrage(
        self,
        opportunity: Dict,
        borrow_amount_usd: float = 10_000,
    ) -> Dict:
        """
        Simulate flash loan arbitrage using a flat profit percentage.

        This is the original interface — no slippage modelling.
        Kept for backwards compatibility with the dashboard and stats scripts.
        """
        profit_pct = opportunity.get("profit_pct", 0)
        gross_profit = borrow_amount_usd * (profit_pct / 100)

        flash_fee = borrow_amount_usd * self.AAVE_FLASH_LOAN_FEE
        num_swaps = opportunity.get("num_hops", 3)
        gas_cost = self.estimate_gas_cost_usd(num_swaps)

        net_profit = gross_profit - flash_fee - gas_cost

        return {
            "borrow_amount": borrow_amount_usd,
            "gross_profit": gross_profit,
            "flash_loan_fee": flash_fee,
            "gas_cost": gas_cost,
            "slippage_cost": 0.0,
            "net_profit": net_profit,
            "profitable": net_profit > 0,
            "roi_pct": (net_profit / borrow_amount_usd) * 100
            if borrow_amount_usd > 0
            else 0,
        }

    # ── AMM-aware simulation ───────────────────────────────────────────

    def simulate_with_amm(
        self,
        pool: PoolState,
        zero_for_one: bool,
        arb_spread_pct: float,
        borrow_amount_usd: float = 10_000,
        token_price_usd: float = 1.0,
    ) -> Dict:
        """
        Simulate flash loan arbitrage **with real AMM slippage**.

        Parameters
        ----------
        pool : PoolState
            The DEX pool being traded through.
        zero_for_one : bool
            Swap direction.
        arb_spread_pct : float
            Raw arbitrage spread (%) before slippage.
        borrow_amount_usd : float
            How much to borrow via flash loan.
        token_price_usd : float
            USD price of the *input* token (for unit conversion).

        Returns
        -------
        Dict with full P&L breakdown including slippage.
        """
        input_amount = (
            borrow_amount_usd / token_price_usd
            if token_price_usd > 0
            else 0
        )

        # Run AMM simulation
        sr: SwapResult = self._amm.simulate_swap(pool, input_amount, zero_for_one)

        # Costs
        flash_fee = borrow_amount_usd * self.AAVE_FLASH_LOAN_FEE
        gas_cost = self.estimate_gas_cost_usd(1)  # single-hop DEX swap
        slippage_cost = borrow_amount_usd * (sr.slippage_pct / 100)

        # Gross profit from the arb spread (before slippage eats into it)
        gross_profit = borrow_amount_usd * (arb_spread_pct / 100)

        # Net profit
        net_profit = gross_profit - slippage_cost - flash_fee - gas_cost

        return {
            "borrow_amount": borrow_amount_usd,
            "gross_profit": gross_profit,
            "flash_loan_fee": flash_fee,
            "gas_cost": gas_cost,
            "slippage_cost": slippage_cost,
            "slippage_pct": sr.slippage_pct,
            "price_impact_pct": sr.price_impact_pct,
            "effective_price": sr.effective_price,
            "net_profit": net_profit,
            "profitable": net_profit > 0,
            "roi_pct": (net_profit / borrow_amount_usd) * 100
            if borrow_amount_usd > 0
            else 0,
        }

    # ── Optimal borrow with AMM slippage ───────────────────────────────

    def optimize_with_amm(
        self,
        pool: PoolState,
        zero_for_one: bool,
        arb_spread_pct: float,
        token_price_usd: float = 1.0,
        min_usd: float = 500,
        max_usd: float = 500_000,
        steps: int = 200,
    ) -> Dict:
        """
        Find the borrow amount that maximises net profit after AMM slippage,
        gas, and flash loan fees.

        Returns
        -------
        Dict with optimal_borrow_usd, max_net_profit, slippage_at_optimal,
        and the full sweep curve.
        """
        return self._amm.optimal_trade_size(
            pool=pool,
            zero_for_one=zero_for_one,
            arb_spread_pct=arb_spread_pct,
            gas_cost_usd=self.estimate_gas_cost_usd(1),
            flash_loan_fee_pct=self.AAVE_FLASH_LOAN_FEE,
            token_price_usd=token_price_usd,
            min_usd=min_usd,
            max_usd=max_usd,
            steps=steps,
        )

    # ── Legacy optimizer (backwards compatible) ────────────────────────

    def optimize_borrow_amount(
        self,
        opportunity: Dict,
        min_amount: float = 1_000,
        max_amount: float = 100_000,
        step: float = 5_000,
    ) -> Dict:
        """Find optimal borrow amount (flat mode, no slippage)."""
        best_result = None
        best_net = float("-inf")

        for amount in range(int(min_amount), int(max_amount), int(step)):
            result = self.simulate_flash_loan_arbitrage(opportunity, amount)
            if result["net_profit"] > best_net:
                best_net = result["net_profit"]
                best_result = result

        return best_result
