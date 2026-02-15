import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getSlippageCurve, getOptimalTrade } from "../api/client";
import PageHeader from "../components/PageHeader";
import MetricCard from "../components/MetricCard";
import Loader from "../components/Loader";
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid,
  AreaChart, Area, ReferenceLine,
} from "recharts";
import InsightTooltip from "../components/InsightTooltip";

const GREEN = "#22c55e";
const TEAL = "#14b8a6";

export default function AMMSlippage() {
  const [reserve0, setReserve0] = useState(5000);
  const [reserve1, setReserve1] = useState(10000000);
  const [fee, setFee] = useState(0.003);
  const [spread, setSpread] = useState(0.5);

  const poolParams = { reserve0, reserve1, fee };

  const slippage = useQuery({
    queryKey: ["slippage", poolParams],
    queryFn: () => getSlippageCurve({ ...poolParams, min_usd: 100, max_usd: 500000, steps: 60 }),
  });

  const optimal = useQuery({
    queryKey: ["optimal", poolParams, spread],
    queryFn: () => getOptimalTrade({ ...poolParams, arb_spread_pct: spread }),
  });

  const loading = slippage.isLoading || optimal.isLoading;

  const ttStyle = { background: "#111", border: "1px solid #2a2a2a", borderRadius: 8 };

  return (
    <>
      <PageHeader title="AMM Slippage Modeling" description="On AMMs like Uniswap, larger trades cause more slippage (price moves against you). This simulates a constant-product pool so you can see slippage and price impact at different trade sizes, and find the size that maximizes net profit." />

      {/* Controls */}
      <div className="flex gap-5 mb-6 items-end flex-wrap">
        <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
          Reserve0 (tokens)
          <input type="number" value={reserve0} onChange={(e) => setReserve0(+e.target.value)}
            className="w-32 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white" />
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
          Reserve1 (USD)
          <input type="number" value={reserve1} onChange={(e) => setReserve1(+e.target.value)}
            className="w-36 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white" />
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
          Fee
          <input type="number" step="0.001" value={fee} onChange={(e) => setFee(+e.target.value)}
            className="w-24 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white" />
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
          Arb Spread %
          <input type="number" step="0.1" value={spread} onChange={(e) => setSpread(+e.target.value)}
            className="w-28 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white" />
        </label>
      </div>

      {loading ? <Loader /> : (
        <>
          {/* Metrics */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
            <MetricCard label="Pool TVL" value={`$${(reserve1 * 2).toLocaleString()}`} />
            <MetricCard label="Spot Price" value={`$${(slippage.data?.spot_price ?? 0).toFixed(2)}`} />
            <MetricCard label="Optimal Trade" value={`$${(optimal.data?.optimal_trade_usd ?? 0).toLocaleString(undefined, { maximumFractionDigits: 0 })}`} />
            <MetricCard label="Max Net Profit" value={`$${(optimal.data?.max_net_profit_usd ?? 0).toFixed(2)}`} />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Slippage curve */}
            <div className="bg-surface-alt border border-border rounded-xl p-5">
              <h3 className="text-sm font-medium text-neutral-300 mb-4">Slippage vs Trade Size</h3>
              <ResponsiveContainer width="100%" height={280}>
                <LineChart data={slippage.data?.curve ?? []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
                  <XAxis dataKey="trade_size_usd" tick={{ fill: "#888", fontSize: 10 }}
                    tickFormatter={(v) => `$${(v / 1000).toFixed(0)}K`} />
                  <YAxis tick={{ fill: "#888", fontSize: 11 }} tickFormatter={(v) => `${v.toFixed(1)}%`} />
                  <Tooltip
                    content={
                      <InsightTooltip
                        insight="Slippage grows exponentially with trade size — smaller trades preserve more value."
                        valueFormatter={(v) => `${v.toFixed(3)}%`}
                      />
                    }
                  />
                  <Line type="monotone" dataKey="slippage_pct" stroke={GREEN} strokeWidth={2} dot={false} name="Slippage" />
                  <Line type="monotone" dataKey="price_impact_pct" stroke={TEAL} strokeWidth={1.5} dot={false} name="Price Impact" strokeDasharray="4 4" />
                </LineChart>
              </ResponsiveContainer>
              <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Shows how slippage and price impact grow as trade size increases. The curve steepens at larger sizes due to the constant-product (x·y=k) formula.</p>
            </div>

            {/* Net profit curve */}
            <div className="bg-surface-alt border border-border rounded-xl p-5">
              <h3 className="text-sm font-medium text-neutral-300 mb-4">Net Profit vs Trade Size</h3>
              <ResponsiveContainer width="100%" height={280}>
                <AreaChart data={optimal.data?.curve ?? []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
                  <XAxis dataKey="trade_size_usd" tick={{ fill: "#888", fontSize: 10 }}
                    tickFormatter={(v) => `$${(v / 1000).toFixed(0)}K`} />
                  <YAxis tick={{ fill: "#888", fontSize: 11 }} tickFormatter={(v) => `$${v.toFixed(0)}`} />
                  <Tooltip
                    content={
                      <InsightTooltip
                        insight="Profit peaks at the optimal size then drops — trading too large wipes out the spread."
                        valueFormatter={(v) => `$${v.toFixed(2)}`}
                      />
                    }
                  />
                  <ReferenceLine y={0} stroke="#555" />
                  {optimal.data?.optimal_trade_usd && (
                    <ReferenceLine x={optimal.data.optimal_trade_usd} stroke={TEAL} strokeDasharray="4 4" label={{ value: "Optimal", fill: TEAL, fontSize: 10 }} />
                  )}
                  <Area type="monotone" dataKey="net_profit_usd" stroke={GREEN} fill={GREEN} fillOpacity={0.1} strokeWidth={2} name="Net Profit" />
                </AreaChart>
              </ResponsiveContainer>
              <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Profit curve after subtracting slippage and fees. The peak marks the optimal trade size — going larger eats into the arbitrage spread.</p>
            </div>
          </div>
        </>
      )}
    </>
  );
}
