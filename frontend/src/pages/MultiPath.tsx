import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { optimizeMultiPath, sweepMultiPath } from "../api/client";
import PageHeader from "../components/PageHeader";
import MetricCard from "../components/MetricCard";
import Loader from "../components/Loader";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid,
  LineChart, Line, Legend, PieChart, Pie, Cell,
} from "recharts";
import InsightTooltip from "../components/InsightTooltip";

const GREEN = "#22c55e";
const TEAL = "#14b8a6";
const BLUE = "#3b82f6";
const POOL_COLORS = ["#22c55e", "#3b82f6", "#a855f7"];

export default function MultiPath() {
  const [capital, setCapital] = useState(50000);
  const [spread, setSpread] = useState(0.5);
  const [gasPrice, setGasPrice] = useState(50);
  const [ethPrice, setEthPrice] = useState(2000);

  const params = { capital, arb_spread_pct: spread, gas_price_gwei: gasPrice, eth_price_usd: ethPrice };

  const opt = useQuery({
    queryKey: ["multipath-opt", params],
    queryFn: () => optimizeMultiPath(params),
  });

  const sweep = useQuery({
    queryKey: ["multipath-sweep", spread, gasPrice, ethPrice],
    queryFn: () => sweepMultiPath({ arb_spread_pct: spread, gas_price_gwei: gasPrice, eth_price_usd: ethPrice, steps: 30 }),
  });

  const loading = opt.isLoading || sweep.isLoading;

  const ttStyle = { background: "#111", border: "1px solid #2a2a2a", borderRadius: 8 };

  const allocData = (opt.data?.labels ?? []).map((label, i) => ({
    name: label,
    shortName: label.replace(/\s*\(.*?\)\s*/g, "").trim(),
    allocation: opt.data?.allocations[i] ?? 0,
    slippage: opt.data?.slippages[i] ?? 0,
  }));

  const pieData = allocData.filter(d => d.allocation > 1);

  return (
    <>
      <PageHeader title="Multi-Path Execution Optimizer" description="Instead of routing all capital through one pool (heavy slippage), the optimizer splits it across multiple DEX pools using convex optimization (SLSQP). Shows the optimal allocation, per-path slippage, and profit gain over single-path execution." />

      {/* Controls */}
      <div className="flex gap-5 mb-6 items-end flex-wrap">
        <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
          Capital ($)
          <input type="number" step="5000" value={capital} onChange={(e) => setCapital(+e.target.value)}
            className="w-32 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white" />
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
          Arb Spread %
          <input type="number" step="0.1" value={spread} onChange={(e) => setSpread(+e.target.value)}
            className="w-28 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white" />
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
          Gas (Gwei)
          <input type="number" step="5" value={gasPrice} onChange={(e) => setGasPrice(+e.target.value)}
            className="w-24 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white" />
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
          ETH Price ($)
          <input type="number" step="100" value={ethPrice} onChange={(e) => setEthPrice(+e.target.value)}
            className="w-28 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white" />
        </label>
      </div>

      {loading ? <Loader /> : (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
            <MetricCard label="Split Net Profit" value={`$${(opt.data?.net_profit ?? 0).toFixed(2)}`} />
            <MetricCard label="Single-Path Profit" value={`$${(opt.data?.single_path_net_profit ?? 0).toFixed(2)}`} />
            <MetricCard label="Improvement" value={`${(opt.data?.improvement_pct ?? 0).toFixed(1)}%`} sub={`$${(opt.data?.improvement ?? 0).toFixed(2)} more`} />
            <MetricCard label="ROI" value={`${(opt.data?.roi_pct ?? 0).toFixed(3)}%`} />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
            {/* Allocation pie */}
            <div className="bg-surface-alt border border-border rounded-xl p-5">
              <h3 className="text-sm font-medium text-neutral-300 mb-4">Capital Allocation</h3>
              <ResponsiveContainer width="100%" height={280}>
                <PieChart>
                  <Pie data={pieData} cx="50%" cy="50%" outerRadius={90} innerRadius={50} dataKey="allocation" stroke="none"
                    label={({ name, percent }) => `${name.split(" ")[0]} ${(percent * 100).toFixed(0)}%`}>
                    {pieData.map((_, i) => (
                      <Cell key={i} fill={POOL_COLORS[i % POOL_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    content={
                      <InsightTooltip
                        insight="Splitting capital across pools reduces slippage and increases net profit."
                        valueFormatter={(v) => `$${v.toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
                      />
                    }
                  />
                </PieChart>
              </ResponsiveContainer>
              <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">How the optimizer distributes your capital across available DEX pools. Larger slices go to deeper pools with less slippage.</p>
            </div>

            {/* Per-path breakdown */}
            <div className="bg-surface-alt border border-border rounded-xl p-5">
              <h3 className="text-sm font-medium text-neutral-300 mb-4">Per-Path Slippage</h3>
              <ResponsiveContainer width="100%" height={360}>
                <BarChart data={allocData} margin={{ top: 10, right: 10, bottom: 20, left: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
                  <XAxis dataKey="shortName" tick={{ fill: "#888", fontSize: 11 }} tickMargin={12} interval={0} />
                  <YAxis tick={{ fill: "#888", fontSize: 11 }} tickFormatter={(v) => `${v.toFixed(1)}%`} />
                  <Tooltip
                    content={
                      <InsightTooltip
                        insight="Lower slippage per path means the optimizer is distributing capital efficiently."
                        valueFormatter={(v) => `${v.toFixed(3)}%`}
                      />
                    }
                  />
                  <Bar dataKey="slippage" radius={[4, 4, 0, 0]}>
                    {allocData.map((_, i) => (
                      <Cell key={i} fill={POOL_COLORS[i % POOL_COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
              <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Slippage incurred on each pool individually. Lower bars mean the optimizer is spreading capital efficiently to minimize price impact.</p>
            </div>
          </div>

          {/* Sweep chart: profit vs capital */}
          <div className="bg-surface-alt border border-border rounded-xl p-5">
            <h3 className="text-sm font-medium text-neutral-300 mb-4">Net Profit vs Trade Size (Split vs Single-Path)</h3>
            <ResponsiveContainer width="100%" height={300}>
              <LineChart data={sweep.data?.curve ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
                <XAxis dataKey="capital_usd" tick={{ fill: "#888", fontSize: 10 }}
                  tickFormatter={(v) => `$${(v / 1000).toFixed(0)}K`} />
                <YAxis tick={{ fill: "#888", fontSize: 11 }} tickFormatter={(v) => `$${v.toFixed(0)}`} />
                <Tooltip
                  content={
                    <InsightTooltip
                      insight="Where the lines cross is the break-even — above that, splitting capital beats a single path."
                      valueFormatter={(v) => `$${v.toFixed(2)}`}
                    />
                  }
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey="split_net_profit" stroke={GREEN} strokeWidth={2} dot={false} name="Split (Optimized)" />
                <Line type="monotone" dataKey="single_net_profit" stroke="#555" strokeWidth={1.5} dot={false} name="Single Path" strokeDasharray="4 4" />
              </LineChart>
            </ResponsiveContainer>
            <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Compares multi-path (split) vs single-path execution across different capital amounts. The gap between lines shows the benefit of splitting.</p>
          </div>
        </>
      )}
    </>
  );
}
