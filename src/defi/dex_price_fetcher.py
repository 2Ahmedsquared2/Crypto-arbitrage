"""
On-chain DEX price fetcher for Uniswap V3 pools.

Reads real-time token prices from Uniswap V3 on Ethereum mainnet by querying
pool slot0 data (sqrtPriceX96) via a public JSON-RPC endpoint.  Prices are
decoded from the concentrated-liquidity math and exposed in a format that
plugs directly into CurrencyGraph.

No API key required — uses free public RPC endpoints with automatic fallback.
"""

import json
import math
import time
import logging
import requests
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ── Ethereum Public RPC Endpoints (free, no key needed) ────────────────────

PUBLIC_RPCS = [
    "https://eth.llamarpc.com",
    "https://rpc.ankr.com/eth",
    "https://ethereum.publicnode.com",
    "https://1rpc.io/eth",
    "https://eth.drpc.org",
]

# ── Uniswap V3 Pool Addresses (Ethereum Mainnet) ──────────────────────────
#
# Each pool has a fixed fee tier.  We pick the most liquid pool per pair.
# Addresses are checksummed but we send lowercase to the RPC.

UNISWAP_V3_POOLS: Dict[str, Dict] = {
    "ETH/USDC": {
        "address": "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640",  # 0.05 % fee
        "token0": "USDC",   # token0 = USDC  (lower address)
        "token1": "ETH",    # token1 = WETH
        "decimals0": 6,
        "decimals1": 18,
        "fee_tier": 500,     # 0.05 %
    },
    "WBTC/ETH": {
        "address": "0xcbcdf9626bc03e24f779434178a73a0b4bad62ed",  # 0.3 % fee
        "token0": "WBTC",   # token0 = WBTC  (lower address)
        "token1": "ETH",    # token1 = WETH
        "decimals0": 8,
        "decimals1": 18,
        "fee_tier": 3000,    # 0.3 %
    },
    "USDC/USDT": {
        "address": "0x3416cf6c708da44db2624d63ea0aaef7113527c6",  # 0.01 % fee
        "token0": "USDC",   # token0 = USDC
        "token1": "USDT",   # token1 = USDT
        "decimals0": 6,
        "decimals1": 6,
        "fee_tier": 100,     # 0.01 %
    },
    "WBTC/USDC": {
        "address": "0x99ac8ca7087fa4a2a1fb6357269965a2014abc35",  # 0.3 % fee
        "token0": "WBTC",   # token0 = WBTC
        "token1": "USDC",   # token1 = USDC
        "decimals0": 8,
        "decimals1": 6,
        "fee_tier": 3000,
    },
    "ETH/USDT": {
        "address": "0x11b815efb8f581194ae79006d24e0d814b7697f6",  # 0.05 % fee
        "token0": "ETH",    # token0 = WETH  (0xC02a… < 0xdAC1…)
        "token1": "USDT",   # token1 = USDT
        "decimals0": 18,
        "decimals1": 6,
        "fee_tier": 500,
    },
}

# slot0() function selector  (first 4 bytes of keccak256("slot0()"))
SLOT0_SELECTOR = "0x3850c7bd"

# liquidity() function selector
LIQUIDITY_SELECTOR = "0x1a686502"


class DEXPriceFetcher:
    """Fetch real-time prices from Uniswap V3 pools on Ethereum mainnet."""

    def __init__(self, rpc_urls: Optional[List[str]] = None, timeout: int = 10):
        self.rpc_urls = rpc_urls or PUBLIC_RPCS
        self._current_rpc_idx = 0
        self.timeout = timeout
        self._session = requests.Session()
        self._last_fetch: Dict[str, Dict] = {}  # cache per pool
        self._rpc_id = 1

    # ── Low-level RPC helpers ──────────────────────────────────────────────

    def _next_rpc(self) -> str:
        url = self.rpc_urls[self._current_rpc_idx % len(self.rpc_urls)]
        self._current_rpc_idx += 1
        return url

    def _eth_call(self, to: str, data: str) -> Optional[str]:
        """Execute eth_call against the current RPC, with fallback."""
        attempts = min(len(self.rpc_urls), 4)
        for _ in range(attempts):
            rpc_url = self._next_rpc()
            self._rpc_id += 1
            payload = {
                "jsonrpc": "2.0",
                "id": self._rpc_id,
                "method": "eth_call",
                "params": [{"to": to, "data": data}, "latest"],
            }
            try:
                resp = self._session.post(rpc_url, json=payload, timeout=self.timeout)
                result = resp.json()
                if "result" in result and result["result"] not in (None, "0x"):
                    return result["result"]
                if "error" in result:
                    logger.debug("RPC error from %s: %s", rpc_url, result["error"])
            except Exception as exc:
                logger.debug("RPC request to %s failed: %s", rpc_url, exc)
        return None

    # ── Uniswap V3 Price Decoding ─────────────────────────────────────────

    @staticmethod
    def _decode_sqrt_price_x96(hex_data: str) -> Optional[float]:
        """
        Decode sqrtPriceX96 from slot0() return data.

        slot0() returns:  (sqrtPriceX96, tick, ..., unlocked)
        sqrtPriceX96 is the first 256-bit word.
        
        price = (sqrtPriceX96 / 2^96) ^ 2
        This gives token1/token0 price in raw units (before decimal adjustment).
        """
        if not hex_data or len(hex_data) < 66:
            return None
        try:
            # First 32 bytes after 0x prefix = sqrtPriceX96
            sqrt_price_x96 = int(hex_data[2:66], 16)
            if sqrt_price_x96 == 0:
                return None
            price = (sqrt_price_x96 / (2 ** 96)) ** 2
            return price
        except (ValueError, OverflowError):
            return None

    @staticmethod
    def _decode_liquidity(hex_data: str) -> Optional[int]:
        """Decode uint128 liquidity from liquidity() call."""
        if not hex_data or len(hex_data) < 66:
            return None
        try:
            return int(hex_data[2:66], 16)
        except ValueError:
            return None

    @staticmethod
    def _adjust_price(raw_price: float, decimals0: int, decimals1: int) -> float:
        """
        Adjust raw price for token decimal differences.
        
        raw_price = token1_raw / token0_raw
        actual_price = raw_price * 10^(decimals0 - decimals1)
        """
        return raw_price * (10 ** (decimals0 - decimals1))

    # ── Public API ─────────────────────────────────────────────────────────

    def fetch_pool_price(self, pool_name: str) -> Optional[Dict]:
        """
        Fetch the current price for a single Uniswap V3 pool.

        Returns dict with:
            base, quote        – the pair (e.g. ETH, USDC)
            price              – how many quote units per 1 base unit
            liquidity          – current in-range liquidity (uint128)
            fee_tier_bps       – pool fee in basis points
            venue              – "uniswap_v3"
            timestamp          – epoch seconds
        """
        pool = UNISWAP_V3_POOLS.get(pool_name)
        if pool is None:
            logger.warning("Unknown pool: %s", pool_name)
            return None

        address = pool["address"]

        # 1. Read slot0 → sqrtPriceX96
        slot0_hex = self._eth_call(address, SLOT0_SELECTOR)
        if slot0_hex is None:
            logger.warning("slot0 call failed for %s", pool_name)
            return None

        raw_price = self._decode_sqrt_price_x96(slot0_hex)
        if raw_price is None:
            return None

        # 2. Adjust for decimals → gives token1 per token0
        token1_per_token0 = self._adjust_price(
            raw_price, pool["decimals0"], pool["decimals1"]
        )

        # 3. Read liquidity
        liq_hex = self._eth_call(address, LIQUIDITY_SELECTOR)
        liquidity = self._decode_liquidity(liq_hex) if liq_hex else None

        # 4. Express price as "base/quote" in human-readable form
        #    pool_name is like "ETH/USDC", so base = ETH, quote = USDC
        #    But on-chain token0/token1 ordering may differ.
        base, quote = pool_name.replace("WBTC", "BTC").split("/")
        token0 = pool["token0"].replace("WBTC", "BTC")
        token1 = pool["token1"].replace("WBTC", "BTC")

        # token1_per_token0 means: 1 token0 = token1_per_token0 token1
        if token0 == base:
            # base IS token0, so price = token1_per_token0
            # but that gives us quote_per_base only if token1 == quote
            price = token1_per_token0
        else:
            # base is token1, quote is token0 → invert
            price = 1.0 / token1_per_token0 if token1_per_token0 != 0 else None

        if price is None or price <= 0:
            return None

        # Decode raw sqrtPriceX96 as int for AMM simulator
        try:
            raw_sqrt_price_x96 = int(slot0_hex[2:66], 16)
        except (ValueError, TypeError):
            raw_sqrt_price_x96 = None

        result = {
            "base": base,
            "quote": quote,
            "price": price,
            "liquidity": liquidity,
            "sqrt_price_x96": raw_sqrt_price_x96,
            "fee_tier_bps": pool["fee_tier"] / 100,  # basis points → percentage
            "fee_pct": pool["fee_tier"] / 1_000_000,  # raw fraction (e.g. 0.0005)
            "venue": "uniswap_v3",
            "pool_address": address,
            "pool_name": pool_name,
            "decimals0": pool["decimals0"],
            "decimals1": pool["decimals1"],
            "token0": pool["token0"],
            "token1": pool["token1"],
            "timestamp": time.time(),
        }

        self._last_fetch[pool_name] = result
        return result

    def fetch_all_prices(self) -> Dict[str, Dict]:
        """Fetch prices for all configured Uniswap V3 pools."""
        results = {}
        for pool_name in UNISWAP_V3_POOLS:
            price_data = self.fetch_pool_price(pool_name)
            if price_data:
                results[pool_name] = price_data
            time.sleep(0.15)  # gentle rate limiting for public RPCs
        return results

    def get_cex_dex_spread(
        self, dex_price: float, cex_bid: float, cex_ask: float
    ) -> Dict:
        """
        Calculate the CEX-DEX spread for a pair.

        Returns:
            buy_dex_sell_cex  – profit % if you buy on DEX and sell on CEX
            buy_cex_sell_dex  – profit % if you buy on CEX and sell on DEX
        """
        buy_dex_sell_cex = ((cex_bid - dex_price) / dex_price) * 100
        buy_cex_sell_dex = ((dex_price - cex_ask) / cex_ask) * 100
        return {
            "buy_dex_sell_cex_pct": buy_dex_sell_cex,
            "buy_cex_sell_dex_pct": buy_cex_sell_dex,
            "best_spread_pct": max(buy_dex_sell_cex, buy_cex_sell_dex),
        }

    def get_cached_prices(self) -> Dict[str, Dict]:
        """Return most recent fetched prices without hitting the network."""
        return dict(self._last_fetch)
