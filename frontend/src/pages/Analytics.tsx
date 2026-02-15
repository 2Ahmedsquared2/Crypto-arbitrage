import { useQuery } from "@tanstack/react-query";
import { getOpportunities } from "../api/client";
import PageHeader from "../components/PageHeader";
import Loader from "../components/Loader";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid,
  ScatterChart, Scatter, ZAxis, Legend,
} from "recharts";
import InsightTooltip from "../components/InsightTooltip";

const GREEN = "#22c55e";
const TEAL = "#14b8a6";

export default function Analytics() {
  const { data, isLoading } = useQuery({
    queryKey: ["opps-analytics"],
    queryFn: () => getOpportunities(0.01, 0, 1000),
  });

  if (isLoading) return <Loader />;
  const opps = data?.data ?? [];

  // Histogram bins
  const bins: { range: string; count: number }[] = [];
  const edges = [0, 0.05, 0.1, 0.2, 0.3, 0.5, 0.8, 1.0, 1.5, 2.0, 3.0];
  for (let i = 0; i < edges.length - 1; i++) {
    const lo = edges[i];
    const hi = edges[i + 1];
    bins.push({
      range: `${lo}-${hi}%`,
      count: opps.filter((o) => o.profit_pct >= lo && o.profit_pct < hi).length,
    });
  }

  // Scatter data: profit vs depth
  const scatterDepth = opps.slice(0, 300).map((o) => ({
    x: o.avg_order_book_depth,
    y: o.profit_pct,
    exec: o.was_executable ? 1 : 0,
  }));

  // Scatter data: profit vs spread
  const scatterSpread = opps.slice(0, 300).map((o) => ({
    x: o.avg_spread * 100,
    y: o.profit_pct,
    exec: o.was_executable ? 1 : 0,
  }));

  // Hops distribution
  const hops: Record<number, number> = {};
  opps.forEach((o) => {
    hops[o.num_hops] = (hops[o.num_hops] ?? 0) + 1;
  });
  const hopsData = Object.entries(hops)
    .map(([k, v]) => ({ hops: `${k}-hop`, count: v }))
    .sort((a, b) => a.hops.localeCompare(b.hops));

  const ttStyle = { background: "#111", border: "1px solid #2a2a2a", borderRadius: 8 };

  return (
    <>
      <PageHeader title="Analytics" description="Statistical breakdown of all detected opportunities — profit distribution, cycle length vs profitability, and how order book depth and bid-ask spread correlate with executability." />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Profit histogram */}
        <div className="bg-surface-alt border border-border rounded-xl p-5">
          <h3 className="text-sm font-medium text-neutral-300 mb-4">Profit % Distribution</h3>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={bins}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
              <XAxis dataKey="range" tick={{ fill: "#888", fontSize: 10 }} angle={-30} textAnchor="end" height={50} />
              <YAxis tick={{ fill: "#888", fontSize: 11 }} />
              <Tooltip
                content={
                  <InsightTooltip
                    insight="Most profits are thin — the long tail of high-margin trades is rare but valuable."
                  />
                }
              />
              <Bar dataKey="count" fill={GREEN} radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
          <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Histogram of all trades by profit margin with fine-grained buckets. The tall left bars confirm most opportunities are thin-margin.</p>
        </div>

        {/* Hops distribution */}
        <div className="bg-surface-alt border border-border rounded-xl p-5">
          <h3 className="text-sm font-medium text-neutral-300 mb-4">Cycle Length Distribution</h3>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={hopsData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
              <XAxis dataKey="hops" tick={{ fill: "#888", fontSize: 11 }} />
              <YAxis tick={{ fill: "#888", fontSize: 11 }} />
              <Tooltip
                content={
                  <InsightTooltip
                    insight="Shorter cycles execute faster but longer ones can capture larger spreads."
                  />
                }
              />
              <Bar dataKey="count" fill={TEAL} radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
          <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">How many trades involve 2-hop, 3-hop, etc. cycles. Shorter cycles are more common and faster to execute.</p>
        </div>

        {/* Profit vs Depth scatter */}
        <div className="bg-surface-alt border border-border rounded-xl p-5">
          <h3 className="text-sm font-medium text-neutral-300 mb-4">Profit vs Order Book Depth</h3>
          <ResponsiveContainer width="100%" height={320}>
            <ScatterChart margin={{ top: 10, right: 10, bottom: 25, left: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
              <XAxis
                dataKey="x"
                name="Depth"
                tick={{ fill: "#888", fontSize: 11 }}
                tickFormatter={(v: number) => v.toFixed(1)}
                label={{ value: "Order Book Depth", position: "insideBottom", offset: -15, fill: "#666", fontSize: 11 }}
              />
              <YAxis
                dataKey="y"
                name="Profit %"
                tick={{ fill: "#888", fontSize: 11 }}
                tickFormatter={(v: number) => `${v.toFixed(1)}%`}
                label={{ value: "Profit %", angle: -90, position: "insideLeft", offset: 5, fill: "#666", fontSize: 11 }}
              />
              <ZAxis dataKey="exec" range={[50, 50]} />
              <Tooltip
                content={
                  <InsightTooltip
                    insight="Deeper order books usually mean better fill rates and more reliable execution."
                  />
                }
              />
              <Legend
                verticalAlign="top"
                align="right"
                wrapperStyle={{ fontSize: 11, paddingBottom: 4 }}
              />
              <Scatter data={scatterDepth.filter(d => d.exec)} fill={GREEN} opacity={0.75} name="Executable" />
              <Scatter data={scatterDepth.filter(d => !d.exec)} fill="#666" opacity={0.35} name="Non-exec" />
            </ScatterChart>
          </ResponsiveContainer>
          <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Each dot is a trade. Green = executed successfully. Deeper books (right side) tend to cluster more green dots, indicating better fill rates.</p>
        </div>

        {/* Profit vs Spread scatter */}
        <div className="bg-surface-alt border border-border rounded-xl p-5">
          <h3 className="text-sm font-medium text-neutral-300 mb-4">Profit vs Bid-Ask Spread</h3>
          <ResponsiveContainer width="100%" height={320}>
            <ScatterChart margin={{ top: 10, right: 10, bottom: 25, left: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1a1a1a" />
              <XAxis
                dataKey="x"
                name="Spread %"
                tick={{ fill: "#888", fontSize: 11 }}
                tickFormatter={(v: number) => `${v.toFixed(2)}%`}
                label={{ value: "Bid-Ask Spread %", position: "insideBottom", offset: -15, fill: "#666", fontSize: 11 }}
              />
              <YAxis
                dataKey="y"
                name="Profit %"
                tick={{ fill: "#888", fontSize: 11 }}
                tickFormatter={(v: number) => `${v.toFixed(1)}%`}
                label={{ value: "Profit %", angle: -90, position: "insideLeft", offset: 5, fill: "#666", fontSize: 11 }}
              />
              <ZAxis dataKey="exec" range={[50, 50]} />
              <Tooltip
                content={
                  <InsightTooltip
                    insight="Wider spreads signal more opportunity, but also higher volatility and execution risk."
                  />
                }
              />
              <Legend
                verticalAlign="top"
                align="right"
                wrapperStyle={{ fontSize: 11, paddingBottom: 4 }}
              />
              <Scatter data={scatterSpread.filter(d => d.exec)} fill={GREEN} opacity={0.75} name="Executable" />
              <Scatter data={scatterSpread.filter(d => !d.exec)} fill="#666" opacity={0.35} name="Non-exec" />
            </ScatterChart>
          </ResponsiveContainer>
          <p className="text-[11px] text-neutral-500 mt-3 leading-relaxed">Each dot is a trade plotted by its spread (x) and profit (y). Wider spreads offer more opportunity but also carry more execution risk.</p>
        </div>
      </div>
    </>
  );
}
