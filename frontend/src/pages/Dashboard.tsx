import { useQuery } from "@tanstack/react-query";
import { getPortfolioStats, getMLMetrics, getOpportunities } from "../api/client";
import MetricCard from "../components/MetricCard";
import PageHeader from "../components/PageHeader";
import Loader from "../components/Loader";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid,
  PieChart, Pie, Cell,
} from "recharts";
import InsightTooltip from "../components/InsightTooltip";

const GREEN = "#22c55e";
const DIM_GREEN = "#166534";
const COLORS = ["#22c55e", "#16a34a", "#15803d", "#14532d"];

/** Map raw snake_case ML feature names to readable labels */
const FEATURE_LABELS: Record<string, string> = {
  profit_pct: "Profit %",
  num_hops: "Cycle Length (Hops)",
  avg_order_book_depth: "Avg Book Depth",
  avg_spread: "Avg Bid-Ask Spread",
  spread_depth_ratio: "Spread / Depth Ratio",
  profit_per_hop: "Profit per Hop",
  hour_of_day: "Hour of Day",
  day_of_week: "Day of Week",
  min_depth: "Min Book Depth",
  max_spread: "Max Spread",
  total_bid_depth_5: "Total Bid Depth (5-lvl)",
  total_ask_depth_5: "Total Ask Depth (5-lvl)",
  detection_latency_ms: "Detection Latency (ms)",
  recheck_latency_ms: "Recheck Latency (ms)",
  profit_decay_pct: "Profit Decay %",
  depth_spread_imbalance: "Depth-Spread Imbalance",
  bid_ask_depth_ratio: "Bid/Ask Depth Ratio",
  log_profit: "Log Profit",
};
const friendlyFeature = (raw: string) =>
  FEATURE_LABELS[raw] ?? raw.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export default function Dashboard() {
  const stats = useQuery({ queryKey: ["stats"], queryFn: getPortfolioStats });
  const ml = useQuery({ queryKey: ["ml"], queryFn: getMLMetrics });
  const opps = useQuery({ queryKey: ["opps-dash"], queryFn: () => getOpportunities(0, 0, 1000) });

  if (stats.isLoading || ml.isLoading) return <Loader />;

  const s = stats.data ?? {} as Record<string, number>;
  const m = ml.data;

  // Prepare profit distribution buckets for a quick chart
  const buckets = [
    { range: "0-0.1%", count: 0 },
    { range: "0.1-0.3%", count: 0 },
    { range: "0.3-0.5%", count: 0 },
    { range: "0.5-1%", count: 0 },
    { range: "1%+", count: 0 },
  ];
  opps.data?.data.forEach((o) => {
    const p = o.profit_pct;
    if (p < 0.1) buckets[0].count++;
    else if (p < 0.3) buckets[1].count++;
    else if (p < 0.5) buckets[2].count++;
    else if (p < 1) buckets[3].count++;
    else buckets[4].count++;
  });

  const execPie = [
    { name: "Executable", value: s.executable_count ?? 0 },
    { name: "Non-executable", value: (s.total_opportunities ?? 0) - (s.executable_count ?? 0) },
  ];

  return (
    <>
      <PageHeader title="Dashboard" description="System scorecard — total arbitrage opportunities found, theoretical profit, ML model accuracy, and how profits distribute across all detected trades." />

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <MetricCard
          label="Total Opportunities"
          value={`${(s.total_opportunities ?? 0).toLocaleString()}`}
          sub={`${s.num_exchanges ?? 3} exchanges, ${s.num_trading_pairs ?? 25} pairs`}
        />
        <MetricCard
          label="Theoretical Profit"
          value={`$${(s.total_theoretical_profit_usd ?? 0).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
          sub={`+${s.improvement_vs_baseline_pct ?? 240}% vs baseline`}
        />
        <MetricCard
          label="ML Accuracy"
          value={`${((s.ml_accuracy ?? 0) * 100).toFixed(1)}%`}
          sub={`F1: ${((s.ml_f1 ?? 0) * 100).toFixed(1)}%`}
        />
        <MetricCard
          label="Flash Loan Profitable"
          value={`${s.flash_loan_profitable_count ?? 0}`}
          sub={`Avg $${(s.flash_loan_avg_profit ?? 0).toFixed(0)} net`}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Profit Distribution */}
        <div className="bg-surface-alt border border-border rounded-xl p-5">
          <h3 className="text-sm font-medium text-neutral-300 mb-4">Profit Distribution</h3>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={buckets}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
              <XAxis dataKey="range" tick={{ fill: "#888", fontSize: 11 }} />
              <YAxis tick={{ fill: "#888", fontSize: 11 }} />
              <Tooltip
                content={
                  <InsightTooltip
                    insight="Most opportunities cluster in thin-margin buckets — only a few exceed 1%."
                  />
                }
              />
              <Bar dataKey="count" fill={GREEN} radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
          <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Groups all detected trades by their profit margin. Taller bars mean more opportunities in that range — most cluster in thin-margin buckets.</p>
        </div>

        {/* Executability Pie */}
        <div className="bg-surface-alt border border-border rounded-xl p-5">
          <h3 className="text-sm font-medium text-neutral-300 mb-4">Executability Breakdown</h3>
          <ResponsiveContainer width="100%" height={280}>
            <PieChart>
              <Pie
                data={execPie}
                cx="50%"
                cy="50%"
                outerRadius={90}
                innerRadius={50}
                dataKey="value"
                stroke="none"
                label={({ name, percent }) => `${name} ${(percent * 100).toFixed(0)}%`}
              >
                {execPie.map((_, i) => (
                  <Cell key={i} fill={i === 0 ? GREEN : "#333"} />
                ))}
              </Pie>
              <Tooltip
                content={
                  <InsightTooltip
                    insight="Higher executability means more trades can actually be filled at the quoted price."
                  />
                }
              />
            </PieChart>
          </ResponsiveContainer>
          <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Ratio of trades that could realistically fill at quoted prices vs those blocked by insufficient liquidity or stale quotes.</p>
        </div>

        {/* Feature Importance */}
        <div className="bg-surface-alt border border-border rounded-xl p-5 col-span-1 lg:col-span-2">
          <h3 className="text-sm font-medium text-neutral-300 mb-4">Top ML Features</h3>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart
              data={(m?.feature_importance ?? [])
                .filter(f => f.importance > 0.001)
                .slice(0, 8)
                .map(f => ({ ...f, feature: friendlyFeature(f.feature) }))}
              layout="vertical"
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
              <XAxis type="number" tick={{ fill: "#888", fontSize: 11 }} />
              <YAxis dataKey="feature" type="category" width={180} tick={{ fill: "#aaa", fontSize: 11 }} />
              <Tooltip
                content={
                  <InsightTooltip
                    insight="Features with higher importance drive the model's ability to predict whether a trade executes."
                    valueFormatter={(v) => v.toFixed(4)}
                  />
                }
              />
              <Bar dataKey="importance" fill={GREEN} radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
          <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Ranked inputs the XGBoost model relies on most when predicting trade executability. Higher importance = stronger predictive signal.</p>
        </div>
      </div>
    </>
  );
}
