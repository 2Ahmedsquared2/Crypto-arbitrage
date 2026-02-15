import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getOpportunities } from "../api/client";
import PageHeader from "../components/PageHeader";
import Loader from "../components/Loader";

export default function Opportunities() {
  const [minProfit, setMinProfit] = useState(0.1);
  const [minConf, setMinConf] = useState(0.0);

  const { data, isLoading } = useQuery({
    queryKey: ["opps", minProfit, minConf],
    queryFn: () => getOpportunities(minProfit, minConf, 200),
  });

  return (
    <>
      <PageHeader title="Live Opportunities" description="Each row is a price discrepancy the system found across exchanges. Filter by profit margin and confidence score, then check whether each trade could realistically execute given current order book depth and spreads." />

      {/* Filters */}
      <div className="flex gap-5 mb-6 items-end flex-wrap">
        <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
          Min Profit %
          <input
            type="number"
            step="0.01"
            value={minProfit}
            onChange={(e) => setMinProfit(+e.target.value)}
            className="w-28 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white"
          />
        </label>
        <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
          Min Confidence
          <input
            type="number"
            step="0.05"
            min={0}
            max={1}
            value={minConf}
            onChange={(e) => setMinConf(+e.target.value)}
            className="w-28 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white"
          />
        </label>
        {data && (
          <span className="text-xs text-neutral-500 pb-1.5">
            Showing {data.filtered} of {data.total} opportunities
          </span>
        )}
      </div>

      {isLoading ? (
        <Loader />
      ) : (
        <div className="bg-surface-alt border border-border rounded-xl overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left text-xs text-neutral-500 uppercase tracking-wider">
                  <th className="px-4 py-3">Cycle</th>
                  <th className="px-4 py-3">Profit %</th>
                  <th className="px-4 py-3">Hops</th>
                  <th className="px-4 py-3">Depth</th>
                  <th className="px-4 py-3">Spread</th>
                  <th className="px-4 py-3">Score</th>
                  <th className="px-4 py-3">Executable</th>
                </tr>
              </thead>
              <tbody>
                {data?.data.slice(0, 100).map((o, i) => (
                  <tr
                    key={i}
                    className="border-b border-border/50 hover:bg-white/[0.02] transition-colors"
                  >
                    <td className="px-4 py-2.5 font-mono text-xs text-accent">
                      {o.cycle.join(" → ")}
                    </td>
                    <td className="px-4 py-2.5 text-white font-medium">
                      {o.profit_pct.toFixed(4)}%
                    </td>
                    <td className="px-4 py-2.5 text-neutral-400">{o.num_hops}</td>
                    <td className="px-4 py-2.5 text-neutral-400">
                      {o.avg_order_book_depth.toFixed(2)}
                    </td>
                    <td className="px-4 py-2.5 text-neutral-400">
                      {(o.avg_spread * 100).toFixed(3)}%
                    </td>
                    <td className="px-4 py-2.5">
                      <span
                        className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${
                          o.executability_score > 0.6
                            ? "bg-accent/15 text-accent"
                            : o.executability_score > 0.3
                              ? "bg-warning/15 text-warning"
                              : "bg-danger/15 text-danger"
                        }`}
                      >
                        {o.executability_score.toFixed(2)}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">
                      {o.was_executable ? (
                        <span className="text-accent font-medium">Yes</span>
                      ) : (
                        <span className="text-neutral-600">No</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </>
  );
}
