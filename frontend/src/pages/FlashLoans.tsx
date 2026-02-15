import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { analyzeFlashLoans } from "../api/client";
import PageHeader from "../components/PageHeader";
import MetricCard from "../components/MetricCard";
import Loader from "../components/Loader";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Cell,
} from "recharts";
import InsightTooltip from "../components/InsightTooltip";

const GREEN = "#22c55e";
const RED = "#ef4444";

export default function FlashLoans() {
  const [borrowAmt, setBorrowAmt] = useState(10000);
  const [gasPrice, setGasPrice] = useState(30);
  const [ethPrice, setEthPrice] = useState(2200);

  const { data, isLoading } = useQuery({
    queryKey: ["flash", borrowAmt, gasPrice, ethPrice],
    queryFn: () => analyzeFlashLoans({
      min_profit: 0.1,
      borrow_amount: borrowAmt,
      gas_price_gwei: gasPrice,
      eth_price_usd: ethPrice,
    }),
  });

  if (isLoading) return <Loader />;

  const results = data?.results ?? [];
  const profitable = results.filter((r) => r.profitable);

  // Cost breakdown for profitable
  const costData = profitable.length > 0
    ? [
        { name: "Gross Profit", value: profitable.reduce((s, r) => s + r.gross_profit, 0) },
        { name: "Flash Fee", value: profitable.reduce((s, r) => s + r.flash_loan_fee, 0) },
        { name: "Gas Cost", value: profitable.reduce((s, r) => s + r.gas_cost, 0) },
        { name: "Net Profit", value: profitable.reduce((s, r) => s + r.net_profit, 0) },
      ]
    : [];

  const ttStyle = { background: "#111", border: "1px solid #2a2a2a", borderRadius: 8 };

  return (
    <>
      <PageHeader title="Flash Loan Analysis" description="Simulates borrowing capital via flash loans (zero-collateral, single-transaction DeFi loans) to execute arbitrage. Shows which trades remain profitable after accounting for the loan fee and blockchain gas costs." />

      {/* Controls */}
      <div className="flex gap-5 mb-6 items-end flex-wrap">
        <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
          Borrow Amount ($)
          <input type="number" step="1000" value={borrowAmt} onChange={(e) => setBorrowAmt(+e.target.value)}
            className="w-32 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white" />
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
          Gas Price (Gwei)
          <input type="number" step="5" value={gasPrice} onChange={(e) => setGasPrice(+e.target.value)}
            className="w-28 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white" />
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
          ETH Price ($)
          <input type="number" step="100" value={ethPrice} onChange={(e) => setEthPrice(+e.target.value)}
            className="w-28 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white" />
        </label>
      </div>

      {/* Metrics */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <MetricCard label="Analyzed" value={String(data?.total_analyzed ?? 0)} />
        <MetricCard label="Profitable" value={`${data?.profitable_count ?? 0}`} sub={`of ${data?.total_analyzed ?? 0} total`} />
        <MetricCard label="Total Net Profit" value={`$${(data?.total_net_profit ?? 0).toFixed(2)}`} />
        <MetricCard label="Avg Net Profit" value={`$${(data?.avg_net_profit ?? 0).toFixed(2)}`} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        {/* Cost breakdown */}
        <div className="bg-surface-alt border border-border rounded-xl p-5">
          <h3 className="text-sm font-medium text-neutral-300 mb-4">Aggregate Cost Breakdown (Profitable Only)</h3>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={costData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
              <XAxis dataKey="name" tick={{ fill: "#888", fontSize: 11 }} />
              <YAxis tick={{ fill: "#888", fontSize: 11 }} tickFormatter={(v) => `$${v.toFixed(0)}`} />
              <Tooltip
                content={
                  <InsightTooltip
                    insight="Gas and flash fees eat into gross profit — net profit is what you actually keep."
                    valueFormatter={(v) => `$${v.toFixed(2)}`}
                  />
                }
              />
              <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                {costData.map((d, i) => (
                  <Cell key={i} fill={d.name === "Net Profit" ? GREEN : d.name === "Gross Profit" ? "#3b82f6" : "#f59e0b"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
          <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Totals across all profitable trades — compares raw profit against the flash loan protocol fee and gas cost to show what remains as net.</p>
        </div>

        {/* Per-opportunity net profit */}
        <div className="bg-surface-alt border border-border rounded-xl p-5">
          <h3 className="text-sm font-medium text-neutral-300 mb-4">Net Profit per Opportunity</h3>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={results.slice(0, 50).map((r, i) => ({ i, net: r.net_profit }))}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
              <XAxis dataKey="i" tick={false} />
              <YAxis tick={{ fill: "#888", fontSize: 11 }} tickFormatter={(v) => `$${v.toFixed(0)}`} />
              <Tooltip
                content={
                  <InsightTooltip
                    insight="Each bar is one trade — green means profit after costs, red means a net loss."
                    valueFormatter={(v) => `$${v.toFixed(2)}`}
                  />
                }
              />
              <Bar dataKey="net" radius={[2, 2, 0, 0]}>
                {results.slice(0, 50).map((r, i) => (
                  <Cell key={i} fill={r.net_profit > 0 ? GREEN : RED} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
          <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Each bar is one trade. Green bars turned a profit after fees and gas; red bars lost money despite the gross spread.</p>
        </div>
      </div>

      {/* Table */}
      <div className="bg-surface-alt border border-border rounded-xl overflow-hidden">
        <div className="overflow-x-auto max-h-96">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-surface-alt">
              <tr className="border-b border-border text-xs text-neutral-500 uppercase tracking-wider">
                <th className="px-4 py-3 text-left">Cycle</th>
                <th className="px-4 py-3 text-right">Gross</th>
                <th className="px-4 py-3 text-right">Flash Fee</th>
                <th className="px-4 py-3 text-right">Gas</th>
                <th className="px-4 py-3 text-right">Net Profit</th>
                <th className="px-4 py-3 text-right">ROI</th>
              </tr>
            </thead>
            <tbody>
              {profitable.slice(0, 50).map((r, i) => (
                <tr key={i} className="border-b border-border/50 hover:bg-white/[0.02] transition-colors">
                  <td className="px-4 py-2 font-mono text-xs text-accent">{r.cycle}</td>
                  <td className="px-4 py-2 text-right text-neutral-300">${r.gross_profit.toFixed(2)}</td>
                  <td className="px-4 py-2 text-right text-neutral-500">${r.flash_loan_fee.toFixed(2)}</td>
                  <td className="px-4 py-2 text-right text-neutral-500">${r.gas_cost.toFixed(2)}</td>
                  <td className="px-4 py-2 text-right text-accent font-medium">${r.net_profit.toFixed(2)}</td>
                  <td className="px-4 py-2 text-right text-neutral-400">{r.roi_pct.toFixed(3)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
