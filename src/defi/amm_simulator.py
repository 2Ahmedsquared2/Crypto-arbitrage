"""
AMM Slippage Simulator — Uniswap V2 (constant-product) & V3 (concentrated liquidity).

Models real swap output amounts including price impact / slippage so the
FlashLoanSimulator can use actual math instead of flat percentage estimates.

Key formulas
------------
**Uniswap V2  (x · y = k):**
    Δy = (y · Δx · (1 − fee)) / (x + Δx · (1 − fee))
    slippage = 1 − (effective_price / spot_price)

**Uniswap V3  (concentrated liquidity, single-tick-range approx):**
    Virtual reserves derived from in-range liquidity L and √P:
        x_virtual = L / √P      (token0)
        y_virtual = L · √P      (token1)
    Then apply the V2 constant-product formula on virtual reserves.
    This is exact when the swap stays inside the current tick range
    and a very good approximation for moderate trade sizes.

Optimal trade size
------------------
    net_profit(Δx) = gross_output(Δx) − Δx − gas − flash_fee(Δx)
    We sweep trade sizes and pick the maximum.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


# ── Data classes ────────────────────────────────────────────────────────────

@dataclass
class PoolState:
    """Snapshot of an AMM pool's on-chain state."""

    token0: str
    token1: str
    reserve0: float            # V2: real reserves.  V3: virtual reserves.
    reserve1: float
    fee: float = 0.003         # 0.3% default (Uniswap V2 / V3-medium)
    pool_type: str = "v2"      # "v2" | "v3"
    # V3-specific (raw on-chain values, used to derive virtual reserves)
    sqrt_price_x96: Optional[int] = None
    liquidity: Optional[int] = None
    decimals0: int = 18
    decimals1: int = 18

    @property
    def spot_price_0to1(self) -> float:
        """Spot price: how many token1 per 1 token0 (before fees)."""
        if self.reserve0 == 0:
            return 0.0
        return self.reserve1 / self.reserve0

    @property
    def spot_price_1to0(self) -> float:
        """Spot price: how many token0 per 1 token1 (before fees)."""
        if self.reserve1 == 0:
            return 0.0
        return self.reserve0 / self.reserve1

    @property
    def k(self) -> float:
        """Constant product invariant."""
        return self.reserve0 * self.reserve1


@dataclass
class SwapResult:
    """Outcome of a single AMM swap simulation."""

    input_token: str
    output_token: str
    input_amount: float
    output_amount: float
    spot_price: float          # price *before* the trade
    effective_price: float     # actual average execution price
    slippage_pct: float        # percentage slippage vs spot
    price_impact_pct: float    # how much the pool price moves
    fee_amount: float          # fees paid (in input token terms)
    new_spot_price: float      # spot price *after* the trade


# ── Uniswap V2 constant-product simulator ──────────────────────────────────

class UniswapV2Simulator:
    """Pure constant-product AMM simulator (x · y = k)."""

    @staticmethod
    def swap(pool: PoolState, input_amount: float, zero_for_one: bool) -> SwapResult:
        """
        Simulate a swap on a constant-product pool.

        Parameters
        ----------
        pool : PoolState
            Current pool reserves & fee.
        input_amount : float
            Amount of input token (in human-readable units).
        zero_for_one : bool
            True  → swap token0 for token1  (sell token0).
            False → swap token1 for token0  (sell token1).

        Returns
        -------
        SwapResult
        """
        if input_amount <= 0:
            raise ValueError("input_amount must be > 0")

        fee = pool.fee
        x = pool.reserve0 if zero_for_one else pool.reserve1
        y = pool.reserve1 if zero_for_one else pool.reserve0

        if x <= 0 or y <= 0:
            raise ValueError("Pool reserves must be > 0")

        # Spot price before trade (output per input)
        spot_price = y / x

        # Amount after fee deduction
        input_after_fee = input_amount * (1 - fee)
        fee_amount = input_amount * fee

        # Constant-product output: Δy = y · Δx' / (x + Δx')
        output_amount = (y * input_after_fee) / (x + input_after_fee)

        # Effective price (output per input)
        effective_price = output_amount / input_amount if input_amount > 0 else 0

        # Slippage vs spot (includes fee impact)
        slippage_pct = (1 - effective_price / spot_price) * 100 if spot_price > 0 else 0

        # New reserves after trade
        new_x = x + input_after_fee
        new_y = y - output_amount
        new_spot = new_y / new_x if new_x > 0 else 0

        # Pure price impact (how much spot moved, ignoring the fee)
        price_impact_pct = (1 - new_spot / spot_price) * 100 if spot_price > 0 else 0

        input_token = pool.token0 if zero_for_one else pool.token1
        output_token = pool.token1 if zero_for_one else pool.token0

        return SwapResult(
            input_token=input_token,
            output_token=output_token,
            input_amount=input_amount,
            output_amount=output_amount,
            spot_price=spot_price,
            effective_price=effective_price,
            slippage_pct=slippage_pct,
            price_impact_pct=price_impact_pct,
            fee_amount=fee_amount,
            new_spot_price=new_spot,
        )

    @staticmethod
    def get_output_amount(
        reserve_in: float,
        reserve_out: float,
        amount_in: float,
        fee: float = 0.003,
    ) -> float:
        """Quick helper — returns output amount for a constant-product swap."""
        amount_in_after_fee = amount_in * (1 - fee)
        return (reserve_out * amount_in_after_fee) / (reserve_in + amount_in_after_fee)


# ── Uniswap V3 concentrated-liquidity simulator ───────────────────────────

class UniswapV3Simulator:
    """
    Concentrated-liquidity simulator using the virtual-reserves approximation.

    For a swap that stays inside the *current tick range* (which most
    moderate-sized swaps do), the math reduces to a constant-product curve
    over *virtual* reserves derived from L and √P:

        x_virt = L / √P
        y_virt = L · √P

    This is mathematically exact within the tick and a very close
    approximation for swaps that cross at most 1-2 ticks.
    """

    @staticmethod
    def virtual_reserves_from_v3(
        sqrt_price_x96: int,
        liquidity: int,
        decimals0: int = 18,
        decimals1: int = 18,
    ) -> Tuple[float, float]:
        """
        Derive human-readable virtual reserves from V3 on-chain state.

        Parameters
        ----------
        sqrt_price_x96 : int
            Raw sqrtPriceX96 from pool slot0.
        liquidity : int
            Current in-range liquidity (uint128).
        decimals0, decimals1 : int
            Token decimal counts.

        Returns
        -------
        (x_virtual, y_virtual) in human-readable units
        """
        sqrt_price = sqrt_price_x96 / (2 ** 96)  # dimensionless √(token1_raw / token0_raw)

        if sqrt_price == 0:
            return (0.0, 0.0)

        # Raw virtual reserves (in smallest unit terms)
        x_raw = liquidity / sqrt_price          # token0 raw
        y_raw = liquidity * sqrt_price          # token1 raw

        # Convert to human-readable
        x_human = x_raw / (10 ** decimals0)
        y_human = y_raw / (10 ** decimals1)

        return (x_human, y_human)

    @classmethod
    def pool_from_v3_state(
        cls,
        token0: str,
        token1: str,
        sqrt_price_x96: int,
        liquidity: int,
        decimals0: int,
        decimals1: int,
        fee: float = 0.003,
    ) -> PoolState:
        """Build a PoolState from raw Uniswap V3 on-chain data."""
        x_virt, y_virt = cls.virtual_reserves_from_v3(
            sqrt_price_x96, liquidity, decimals0, decimals1
        )
        return PoolState(
            token0=token0,
            token1=token1,
            reserve0=x_virt,
            reserve1=y_virt,
            fee=fee,
            pool_type="v3",
            sqrt_price_x96=sqrt_price_x96,
            liquidity=liquidity,
            decimals0=decimals0,
            decimals1=decimals1,
        )

    @staticmethod
    def swap(pool: PoolState, input_amount: float, zero_for_one: bool) -> SwapResult:
        """
        Simulate a V3 swap using the virtual-reserves constant-product
        approximation.  Delegates to the V2 formula on virtual reserves.
        """
        return UniswapV2Simulator.swap(pool, input_amount, zero_for_one)


# ── Unified AMM Simulator (facade) ────────────────────────────────────────

class AMMSimulator:
    """
    High-level facade that picks V2 or V3 math depending on pool type
    and provides trade-size optimisation, slippage curves, and multi-hop
    simulation.
    """

    def __init__(self):
        self.v2 = UniswapV2Simulator()
        self.v3 = UniswapV3Simulator()

    # ── Single swap ────────────────────────────────────────────────────

    def simulate_swap(
        self,
        pool: PoolState,
        input_amount: float,
        zero_for_one: bool = True,
    ) -> SwapResult:
        """Simulate a single swap on any pool type."""
        if pool.pool_type == "v3":
            return self.v3.swap(pool, input_amount, zero_for_one)
        return self.v2.swap(pool, input_amount, zero_for_one)

    # ── Slippage curve ─────────────────────────────────────────────────

    def slippage_curve(
        self,
        pool: PoolState,
        zero_for_one: bool = True,
        min_usd: float = 100,
        max_usd: float = 500_000,
        steps: int = 80,
        token_price_usd: float = 1.0,
    ) -> List[Dict]:
        """
        Compute slippage at a range of trade sizes.

        Parameters
        ----------
        pool : PoolState
        zero_for_one : bool
        min_usd, max_usd : float
            USD range to sweep.
        steps : int
            Number of data points.
        token_price_usd : float
            USD price of the *input* token (to convert USD → token amount).

        Returns
        -------
        List of dicts with keys: trade_size_usd, input_amount, output_amount,
        slippage_pct, price_impact_pct, effective_price.
        """
        results = []
        # Log-space gives better resolution at small sizes
        usd_values = _log_space(min_usd, max_usd, steps)

        for usd in usd_values:
            input_amount = usd / token_price_usd if token_price_usd > 0 else 0
            if input_amount <= 0:
                continue
            try:
                sr = self.simulate_swap(pool, input_amount, zero_for_one)
                results.append({
                    "trade_size_usd": usd,
                    "input_amount": sr.input_amount,
                    "output_amount": sr.output_amount,
                    "slippage_pct": sr.slippage_pct,
                    "price_impact_pct": sr.price_impact_pct,
                    "effective_price": sr.effective_price,
                })
            except (ValueError, ZeroDivisionError):
                continue

        return results

    # ── Multi-hop simulation ───────────────────────────────────────────

    def simulate_multi_hop(
        self,
        pools: List[Tuple[PoolState, bool]],
        initial_amount: float,
    ) -> Dict:
        """
        Simulate a multi-hop swap path (e.g. ETH → USDC → BTC).

        Parameters
        ----------
        pools : list of (PoolState, zero_for_one) tuples
            Ordered hops.
        initial_amount : float
            Starting amount of the first token.

        Returns
        -------
        Dict with keys: hops (list of SwapResult dicts), final_amount,
        total_slippage_pct, total_fees.
        """
        current_amount = initial_amount
        hops = []
        total_fees = 0.0

        for pool, zfo in pools:
            sr = self.simulate_swap(pool, current_amount, zfo)
            hops.append({
                "input_token": sr.input_token,
                "output_token": sr.output_token,
                "input": sr.input_amount,
                "output": sr.output_amount,
                "slippage_pct": sr.slippage_pct,
                "price_impact_pct": sr.price_impact_pct,
                "fee": sr.fee_amount,
            })
            total_fees += sr.fee_amount
            current_amount = sr.output_amount

        # Overall slippage: compare actual final amount vs naive (spot-price) path
        naive_amount = initial_amount
        for pool, zfo in pools:
            spot = pool.spot_price_0to1 if zfo else pool.spot_price_1to0
            naive_amount *= spot * (1 - pool.fee)

        total_slippage_pct = (
            (1 - current_amount / naive_amount) * 100
            if naive_amount > 0 else 0
        )

        return {
            "initial_amount": initial_amount,
            "final_amount": current_amount,
            "hops": hops,
            "num_hops": len(hops),
            "total_slippage_pct": total_slippage_pct,
            "total_fees": total_fees,
        }

    # ── Optimal trade size (profit maximiser) ──────────────────────────

    def optimal_trade_size(
        self,
        pool: PoolState,
        zero_for_one: bool,
        arb_spread_pct: float,
        gas_cost_usd: float = 50.0,
        flash_loan_fee_pct: float = 0.0009,
        token_price_usd: float = 1.0,
        min_usd: float = 500,
        max_usd: float = 500_000,
        steps: int = 200,
    ) -> Dict:
        """
        Find the trade size that maximises net profit after slippage,
        gas, and flash-loan fees.

        The model:
            gross_output_usd  = trade_size * (1 + arb_spread/100) * (1 − slippage)
            flash_fee_usd     = trade_size * flash_loan_fee_pct
            net_profit         = gross_output_usd − trade_size − flash_fee_usd − gas

        Returns
        -------
        Dict with: optimal_trade_usd, max_net_profit_usd, slippage_at_optimal,
        break_even_usd, curve (list of dicts).
        """
        best = {"usd": 0, "net_profit": -math.inf, "slippage": 0}
        break_even_usd = None
        curve = []

        usd_values = _log_space(min_usd, max_usd, steps)

        for usd in usd_values:
            input_amount = usd / token_price_usd if token_price_usd > 0 else 0
            if input_amount <= 0:
                continue

            try:
                sr = self.simulate_swap(pool, input_amount, zero_for_one)
            except (ValueError, ZeroDivisionError):
                continue

            # Value of output in USD
            output_usd = sr.output_amount * token_price_usd * (
                pool.spot_price_0to1 if zero_for_one else pool.spot_price_1to0
            )
            # Simpler: gross profit from the arb spread, reduced by slippage
            gross_profit_usd = usd * (arb_spread_pct / 100) - usd * (sr.slippage_pct / 100)
            flash_fee_usd = usd * flash_loan_fee_pct
            net_profit = gross_profit_usd - flash_fee_usd - gas_cost_usd

            point = {
                "trade_size_usd": usd,
                "gross_profit_usd": gross_profit_usd,
                "slippage_pct": sr.slippage_pct,
                "slippage_cost_usd": usd * (sr.slippage_pct / 100),
                "flash_fee_usd": flash_fee_usd,
                "gas_cost_usd": gas_cost_usd,
                "net_profit_usd": net_profit,
            }
            curve.append(point)

            if net_profit > best["net_profit"]:
                best = {"usd": usd, "net_profit": net_profit, "slippage": sr.slippage_pct}

            if break_even_usd is None and net_profit < 0 and usd > min_usd * 2:
                break_even_usd = usd

        return {
            "optimal_trade_usd": best["usd"],
            "max_net_profit_usd": best["net_profit"],
            "slippage_at_optimal_pct": best["slippage"],
            "break_even_usd": break_even_usd,
            "curve": curve,
        }


# ── Helpers ────────────────────────────────────────────────────────────────

def _log_space(lo: float, hi: float, n: int) -> List[float]:
    """Generate n points in log-space between lo and hi."""
    if lo <= 0:
        lo = 1.0
    log_lo = math.log10(lo)
    log_hi = math.log10(hi)
    step = (log_hi - log_lo) / max(n - 1, 1)
    return [10 ** (log_lo + i * step) for i in range(n)]


# ── Convenience: build PoolState from DEXPriceFetcher data ─────────────────

def pool_from_dex_fetcher(
    pool_name: str,
    dex_data: Dict,
    sqrt_price_x96: int,
    liquidity: int,
) -> Optional[PoolState]:
    """
    Build a PoolState from a DEXPriceFetcher result + raw on-chain slot0
    and liquidity values.

    Parameters
    ----------
    pool_name : str
        e.g. "ETH/USDC"
    dex_data : dict
        A single entry from DEXPriceFetcher.fetch_pool_price().
    sqrt_price_x96 : int
        Raw sqrtPriceX96 from slot0.
    liquidity : int
        Raw in-range liquidity (uint128).
    """
    from src.defi.dex_price_fetcher import UNISWAP_V3_POOLS

    pool_config = UNISWAP_V3_POOLS.get(pool_name)
    if pool_config is None:
        return None

    fee_raw = pool_config["fee_tier"] / 1_000_000   # e.g. 500 → 0.0005

    return UniswapV3Simulator.pool_from_v3_state(
        token0=pool_config["token0"],
        token1=pool_config["token1"],
        sqrt_price_x96=sqrt_price_x96,
        liquidity=liquidity,
        decimals0=pool_config["decimals0"],
        decimals1=pool_config["decimals1"],
        fee=fee_raw,
    )
