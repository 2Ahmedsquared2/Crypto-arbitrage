import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getMEVAnalysis, simulateAuction } from "../api/client";
import PageHeader from "../components/PageHeader";
import MetricCard from "../components/MetricCard";
import Loader from "../components/Loader";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid,
  PieChart, Pie, Cell, LineChart, Line, Legend,
} from "recharts";
import InsightTooltip from "../components/InsightTooltip";

const GREEN = "#22c55e";
const COLORS_RISK: Record<string, string> = {
  Low: "#22c55e",
  Medium: "#f59e0b",
  High: "#f97316",
  Extreme: "#ef4444",
};
const TYPE_COLORS: Record<string, string> = {
  simple_arb: "#3b82f6",
  triangular: "#a855f7",
  cross_venue: "#22c55e",
  long_tail: "#06b6d4",
};
const TYPE_LABELS: Record<string, string> = {
  simple_arb: "Simple Arb",
  triangular: "Triangular",
  cross_venue: "Cross-Venue",
  long_tail: "Long Tail",
};

export default function MEVRisk() {
  const [auctionProfit, setAuctionProfit] = useState(100);
  const [auctionGas, setAuctionGas] = useState(50);

  const mev = useQuery({
    queryKey: ["mev"],
    queryFn: () => getMEVAnalysis(0.1, 50),
  });

  const auction = useQuery({
    queryKey: ["auction", auctionProfit, auctionGas],
    queryFn: () => simulateAuction({ gross_profit: auctionProfit, gas_cost: auctionGas, max_bots: 20 }),
  });

  if (mev.isLoading) return <Loader />;

  const stats = (mev.data?.stats ?? {}) as Record<string, unknown>;
  const items = mev.data?.items ?? [];

  const riskBreakdown = Object.entries((stats.risk_category_breakdown ?? {}) as Record<string, number>).map(
    ([k, v]) => ({ name: k, value: v })
  );
  const typeBreakdown = Object.entries((stats.opportunity_type_breakdown ?? {}) as Record<string, number>).map(
    ([k, v]) => ({ name: TYPE_LABELS[k] ?? k, rawKey: k, value: v })
  );

  const ttStyle = { background: "#111", border: "1px solid #2a2a2a", borderRadius: 8 };

  return (
    <>
      <PageHeader title="MEV Competition Analysis" description="MEV bots compete for the same on-chain arbitrage by front-running transactions. This page models how many bots are likely competing, what share of profit goes to block builders via Priority Gas Auctions, and which trades still have positive expected value." />

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <MetricCard label="Profitable After MEV" value={`${stats.profitable_after_mev ?? 0}`} sub={`${((stats.profitable_pct as number) ?? 0).toFixed(1)}% of total`} />
        <MetricCard label="Avg Risk Score" value={`${((stats.avg_mev_risk_score as number) ?? 0).toFixed(0)}/100`} />
        <MetricCard label="Builder Capture" value={`${((stats.builder_capture_pct as number) ?? 0).toFixed(1)}%`} sub="of extractable value" />
        <MetricCard label="Total EV" value={`$${((stats.total_extractable_value_usd as number) ?? 0).toFixed(0)}`} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        {/* Risk donut */}
        <div className="bg-surface-alt border border-border rounded-xl p-5">
          <h3 className="text-sm font-medium text-neutral-300 mb-4">Risk Category Distribution</h3>
          <ResponsiveContainer width="100%" height={280}>
            <PieChart>
              <Pie data={riskBreakdown} cx="50%" cy="50%" outerRadius={90} innerRadius={50} dataKey="value" stroke="none"
                label={({ name, percent }) => `${name} ${(percent * 100).toFixed(0)}%`}>
                {riskBreakdown.map((d) => (
                  <Cell key={d.name} fill={COLORS_RISK[d.name] ?? "#555"} />
                ))}
              </Pie>
              <Tooltip
                content={
                  <InsightTooltip
                    insight="Higher risk means more MEV bots competing, reducing your chance of capturing the trade."
                  />
                }
              />
            </PieChart>
          </ResponsiveContainer>
          <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Proportion of trades at each MEV risk level. More green (Low) means less bot competition; more red (Extreme) means bots will likely front-run.</p>
        </div>

        {/* Type breakdown */}
        <div className="bg-surface-alt border border-border rounded-xl p-5">
          <h3 className="text-sm font-medium text-neutral-300 mb-4">Opportunity Type Distribution</h3>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={typeBreakdown} margin={{ top: 5, right: 10, bottom: 40, left: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
              <XAxis dataKey="name" tick={{ fill: "#888", fontSize: 10, angle: -35, textAnchor: "end" }} interval={0} height={60} />
              <YAxis tick={{ fill: "#888", fontSize: 11 }} />
              <Tooltip
                content={
                  <InsightTooltip
                    insight="Cross-venue and triangular arbs tend to profit more but face stiffer bot competition."
                  />
                }
              />
              <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                {typeBreakdown.map((d) => (
                  <Cell key={d.name} fill={TYPE_COLORS[d.rawKey] ?? "#555"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
          <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Count of opportunities by arbitrage strategy type. Cross-venue and triangular arbs tend to be more profitable but attract more competition.</p>
        </div>
      </div>

      {/* PGA Simulator */}
      <div className="bg-surface-alt border border-border rounded-xl p-5 mb-6">
        <h3 className="text-sm font-medium text-neutral-300 mb-4">Priority Gas Auction Simulator</h3>
        <div className="flex gap-5 mb-4 items-end flex-wrap">
          <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
            Gross Profit ($)
            <input type="number" value={auctionProfit} onChange={(e) => setAuctionProfit(+e.target.value)}
              className="w-28 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white" />
          </label>
          <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
            Gas Cost ($)
            <input type="number" value={auctionGas} onChange={(e) => setAuctionGas(+e.target.value)}
              className="w-28 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white" />
          </label>
          <span className="text-xs text-neutral-500 pb-1.5">
            EV: ${((auction.data?.extractable_value ?? 0)).toFixed(2)}
          </span>
        </div>

        <div className="flex justify-end mb-2">
          <div className="flex gap-5 text-[11px] text-neutral-400">
            <span className="flex items-center gap-1.5"><span className="inline-block w-4 h-0.5 rounded" style={{ background: GREEN }} /> Winner Profit</span>
            <span className="flex items-center gap-1.5"><span className="inline-block w-4 h-0.5 rounded" style={{ background: "#f59e0b" }} /> Expected / Bot</span>
            <span className="flex items-center gap-1.5"><span className="inline-block w-4 h-0.5 rounded border-t border-dashed border-red-500" /> Builder Revenue</span>
          </div>
        </div>
        <ResponsiveContainer width="100%" height={300}>
          <LineChart data={auction.data?.profit_curve ?? []} margin={{ top: 5, right: 20, bottom: 30, left: 10 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
            <XAxis dataKey="n_bots" tick={{ fill: "#888", fontSize: 11 }} interval="preserveStartEnd" label={{ value: "Number of Bots", position: "insideBottom", offset: -15, fill: "#666", fontSize: 11 }} />
            <YAxis tick={{ fill: "#888", fontSize: 11 }} tickFormatter={(v) => `$${v.toFixed(0)}`} />
            <Tooltip
              content={
                <InsightTooltip
                  insight="More bots bidding drives winner profit toward zero — builders capture most of the value."
                  valueFormatter={(v) => `$${v.toFixed(2)}`}
                />
              }
            />
            <Line type="monotone" dataKey="winner_profit_usd" stroke={GREEN} strokeWidth={2} dot={false} name="Winner Profit" />
            <Line type="monotone" dataKey="expected_profit_per_bot_usd" stroke="#f59e0b" strokeWidth={2} dot={false} name="Expected / Bot" />
            <Line type="monotone" dataKey="builder_revenue_usd" stroke="#ef4444" strokeWidth={1.5} dot={false} name="Builder Revenue" strokeDasharray="4 4" />
          </LineChart>
        </ResponsiveContainer>
        <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Simulates a Priority Gas Auction as bot count increases. Winner profit shrinks toward zero while block builders capture the majority of value.</p>
      </div>

      {/* Per-opportunity table */}
      <div className="bg-surface-alt border border-border rounded-xl overflow-hidden">
        <div className="overflow-x-auto max-h-80">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-surface-alt">
              <tr className="border-b border-border text-xs text-neutral-500 uppercase tracking-wider">
                <th className="px-4 py-3 text-left">Type</th>
                <th className="px-4 py-3 text-right">Gross</th>
                <th className="px-4 py-3 text-right">EV</th>
                <th className="px-4 py-3 text-right">Bots</th>
                <th className="px-4 py-3 text-right">Exp. Value</th>
                <th className="px-4 py-3 text-right">Risk</th>
                <th className="px-4 py-3 text-left">Category</th>
              </tr>
            </thead>
            <tbody>
              {items.slice(0, 50).map((r, i) => (
                <tr key={i} className="border-b border-border/50 hover:bg-white/[0.02] transition-colors">
                  <td className="px-4 py-2.5 text-xs" style={{ color: TYPE_COLORS[r.opportunity_type] ?? "#aaa" }}>{TYPE_LABELS[r.opportunity_type] ?? r.opportunity_type}</td>
                  <td className="px-4 py-2.5 text-right text-neutral-300">${r.gross_profit.toFixed(2)}</td>
                  <td className="px-4 py-2.5 text-right text-neutral-400">${r.extractable_value.toFixed(2)}</td>
                  <td className="px-4 py-2.5 text-right text-neutral-400">{r.num_competitors}</td>
                  <td className="px-4 py-2.5 text-right" style={{ color: r.expected_value > 0 ? GREEN : "#ef4444" }}>${r.expected_value.toFixed(2)}</td>
                  <td className="px-4 py-2.5 text-right text-neutral-300">{r.mev_risk_score}</td>
                  <td className="px-4 py-2.5">
                    <span className="text-xs px-2 py-0.5 rounded" style={{ background: `${COLORS_RISK[r.risk_category]}20`, color: COLORS_RISK[r.risk_category] }}>
                      {r.risk_category}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
