import { useQuery } from "@tanstack/react-query";
import { getMLMetrics } from "../api/client";
import PageHeader from "../components/PageHeader";
import MetricCard from "../components/MetricCard";
import Loader from "../components/Loader";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid,
  RadarChart, Radar, PolarGrid, PolarAngleAxis, PolarRadiusAxis,
} from "recharts";
import InsightTooltip from "../components/InsightTooltip";

const GREEN = "#22c55e";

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

export default function MLPerformance() {
  const { data, isLoading } = useQuery({ queryKey: ["ml"], queryFn: getMLMetrics });

  if (isLoading || !data) return <Loader />;

  const radarData = [
    { metric: "Accuracy", value: data.accuracy * 100 },
    { metric: "Precision", value: data.precision * 100 },
    { metric: "Recall", value: data.recall * 100 },
    { metric: "F1 Score", value: data.f1_score * 100 },
  ];

  const features = (data.feature_importance ?? [])
    .filter((f) => f.importance > 1e-4)
    .slice(0, 10)
    .map((f) => ({ ...f, feature: friendlyFeature(f.feature) }));

  const comparison = data.comparison as Record<string, { accuracy: number; precision: number; recall: number; f1_score: number; num_samples: number; num_features: number }> | undefined;

  const ttStyle = { background: "#111", border: "1px solid #2a2a2a", borderRadius: 8 };

  return (
    <>
      <PageHeader title="ML Model Performance" description="The system uses an XGBoost model to predict which trades will actually execute. This page shows accuracy, precision, recall, and F1 score, plus which input features (like spread, depth, latency) drive the predictions most." />

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <MetricCard label="Accuracy" value={`${(data.accuracy * 100).toFixed(1)}%`} />
        <MetricCard label="Precision" value={`${(data.precision * 100).toFixed(1)}%`} />
        <MetricCard label="Recall" value={`${(data.recall * 100).toFixed(1)}%`} />
        <MetricCard label="F1 Score" value={`${(data.f1_score * 100).toFixed(1)}%`} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        {/* Radar chart */}
        <div className="bg-surface-alt border border-border rounded-xl p-5">
          <h3 className="text-sm font-medium text-neutral-300 mb-4">Model Metrics</h3>
          <ResponsiveContainer width="100%" height={280}>
            <RadarChart data={radarData}>
              <PolarGrid stroke="#2a2a2a" />
              <PolarAngleAxis dataKey="metric" tick={{ fill: "#aaa", fontSize: 12 }} />
              <PolarRadiusAxis angle={30} domain={[0, 100]} tick={{ fill: "#666", fontSize: 10 }} axisLine={false} />
              <Radar dataKey="value" stroke={GREEN} fill={GREEN} fillOpacity={0.2} strokeWidth={2} activeDot={{ r: 5, stroke: GREEN, strokeWidth: 2, fill: "#111" }} />
              <Tooltip
                content={({ active, payload }) => {
                  if (!active || !payload?.length) return null;
                  const d = payload[0].payload as { metric: string; value: number };
                  return (
                    <div className="bg-[#111] border border-[#2a2a2a] rounded-lg px-3 py-2 text-xs shadow-lg">
                      <p className="text-white font-medium">{d.metric}</p>
                      <p className="text-accent mt-0.5">{d.value.toFixed(1)}%</p>
                    </div>
                  );
                }}
              />
            </RadarChart>
          </ResponsiveContainer>
          <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Four core classification metrics on a 0–100% scale. A balanced shape means the model performs consistently across all measures.</p>
        </div>

        {/* Feature importance */}
        <div className="bg-surface-alt border border-border rounded-xl p-5">
          <h3 className="text-sm font-medium text-neutral-300 mb-4">Feature Importance</h3>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={features} layout="vertical">
              <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
              <XAxis type="number" tick={{ fill: "#888", fontSize: 11 }} />
              <YAxis dataKey="feature" type="category" width={180} tick={{ fill: "#aaa", fontSize: 10 }} />
              <Tooltip
                content={
                  <InsightTooltip
                    insight="Top features have the most predictive power — drop low-importance ones to reduce noise."
                    valueFormatter={(v) => v.toFixed(4)}
                  />
                }
              />
              <Bar dataKey="importance" fill={GREEN} radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
          <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Ranked inputs the model relies on most. Features near the top drive predictions — low-importance ones could be dropped to reduce noise.</p>
        </div>
      </div>

      {/* Comparison table */}
      {comparison && (
        <div className="bg-surface-alt border border-border rounded-xl p-5">
          <h3 className="text-sm font-medium text-neutral-300 mb-4">Model Comparison: Mock vs Combined Data</h3>
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-xs text-neutral-500 uppercase tracking-wider">
                <th className="px-4 py-3 text-left">Dataset</th>
                <th className="px-4 py-3 text-right">Samples</th>
                <th className="px-4 py-3 text-right">Features</th>
                <th className="px-4 py-3 text-right">Accuracy</th>
                <th className="px-4 py-3 text-right">Precision</th>
                <th className="px-4 py-3 text-right">Recall</th>
                <th className="px-4 py-3 text-right">F1</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(comparison).map(([key, v]) => (
                <tr key={key} className="border-b border-border/50">
                  <td className="px-4 py-2 font-medium text-accent capitalize">{key}</td>
                  <td className="px-4 py-2 text-right text-neutral-400">{v.num_samples}</td>
                  <td className="px-4 py-2 text-right text-neutral-400">{v.num_features}</td>
                  <td className="px-4 py-2 text-right text-white">{(v.accuracy * 100).toFixed(1)}%</td>
                  <td className="px-4 py-2 text-right text-white">{(v.precision * 100).toFixed(1)}%</td>
                  <td className="px-4 py-2 text-right text-white">{(v.recall * 100).toFixed(1)}%</td>
                  <td className="px-4 py-2 text-right text-white">{(v.f1_score * 100).toFixed(1)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
