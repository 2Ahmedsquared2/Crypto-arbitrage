import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { getGraph } from "../api/client";
import PageHeader from "../components/PageHeader";
import MetricCard from "../components/MetricCard";
import Loader from "../components/Loader";

const EXCHANGE_COLORS: Record<string, string> = {
  binance: "#f59e0b",
  coinbase: "#3b82f6",
  kraken: "#a855f7",
  bitstamp: "#f97316",
  ftx: "#06b6d4",
  uniswap: "#22c55e",
  unknown: "#555",
};

const CYCLE_COLORS = ["#22c55e", "#14b8a6", "#06b6d4", "#3b82f6", "#a855f7", "#ec4899"];

/* ── Tooltip position type ────────────────────────────────── */
interface HoverInfo {
  x: number;
  y: number;
  kind: "node" | "edge" | "cycle-edge";
  label: string;
  detail: string;
  insight: string;
}

export default function NetworkGraph() {
  const [minProfit, setMinProfit] = useState(0.1);
  const [hover, setHover] = useState<HoverInfo | null>(null);
  const [activeCycleIdx, setActiveCycleIdx] = useState<number | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["graph", minProfit],
    queryFn: () => getGraph(minProfit),
  });

  // Map node positions into SVG space
  const { nodes, edges, cycleEdgeGroups, nodeMap } = useMemo(() => {
    if (!data) return { nodes: [], edges: [], cycleEdgeGroups: [] as { edges: { x1: number; y1: number; x2: number; y2: number; color: string; src: string; tgt: string }[]; cycleIdx: number }[], nodeMap: new Map() as Map<string, { id: string; x: number; y: number; degree: number; sx: number; sy: number }> };

    const PAD = 60;
    const W = 700;
    const H = 500;

    const xs = data.nodes.map((n) => n.x);
    const ys = data.nodes.map((n) => n.y);
    const minX = Math.min(...xs, 0);
    const maxX = Math.max(...xs, 1);
    const minY = Math.min(...ys, 0);
    const maxY = Math.max(...ys, 1);
    const scaleX = (v: number) => PAD + ((v - minX) / (maxX - minX || 1)) * (W - 2 * PAD);
    const scaleY = (v: number) => PAD + ((v - minY) / (maxY - minY || 1)) * (H - 2 * PAD);

    const nm = new Map(
      data.nodes.map((n) => [n.id, { ...n, sx: scaleX(n.x), sy: scaleY(n.y) }])
    );

    const scaledEdges = data.edges.map((e) => {
      const src = nm.get(e.source);
      const tgt = nm.get(e.target);
      return { ...e, x1: src?.sx ?? 0, y1: src?.sy ?? 0, x2: tgt?.sx ?? 0, y2: tgt?.sy ?? 0 };
    });

    // Group cycle edges by cycle index
    const groups: { edges: { x1: number; y1: number; x2: number; y2: number; color: string; src: string; tgt: string }[]; cycleIdx: number }[] = [];
    (data.cycles ?? []).slice(0, 5).forEach((cycle, ci) => {
      const c = cycle.cycle;
      const group: typeof groups[0]["edges"] = [];
      for (let i = 0; i < c.length; i++) {
        const src = nm.get(c[i]);
        const tgt = nm.get(c[(i + 1) % c.length]);
        if (src && tgt) {
          group.push({ x1: src.sx, y1: src.sy, x2: tgt.sx, y2: tgt.sy, color: CYCLE_COLORS[ci % CYCLE_COLORS.length], src: c[i], tgt: c[(i + 1) % c.length] });
        }
      }
      groups.push({ edges: group, cycleIdx: ci });
    });

    return {
      nodes: Array.from(nm.values()),
      edges: scaledEdges,
      cycleEdgeGroups: groups,
      nodeMap: nm,
    };
  }, [data]);

  /* ── Derived: which nodes belong to the active cycle ───── */
  const activeCycleNodes = useMemo(() => {
    if (activeCycleIdx === null || !data?.cycles?.[activeCycleIdx]) return new Set<string>();
    return new Set(data.cycles[activeCycleIdx].cycle);
  }, [activeCycleIdx, data]);

  /* ── Edge count per node for insight text ───────────────── */
  const nodeEdgeCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    (data?.edges ?? []).forEach((e) => {
      counts[e.source] = (counts[e.source] ?? 0) + 1;
      counts[e.target] = (counts[e.target] ?? 0) + 1;
    });
    return counts;
  }, [data]);

  /* ── SVG mouse handler helpers ─────────────────────────── */
  const svgMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    if (!hover) return;
    const svg = e.currentTarget;
    const pt = svg.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    const svgP = pt.matrixTransform(svg.getScreenCTM()?.inverse());
    setHover((prev) => prev ? { ...prev, x: svgP.x, y: svgP.y } : null);
  };

  if (isLoading) return <Loader />;

  const cycles = data?.cycles ?? [];

  return (
    <>
      <PageHeader title="Network Graph" description="Visual map of currencies connected through exchange trading pairs. Glowing paths are profitable arbitrage cycles found via Bellman-Ford negative-cycle detection." />

      <div className="flex gap-5 mb-6 items-end flex-wrap">
        <label className="flex flex-col gap-1.5 text-xs text-neutral-400 font-medium">
          Min Profit %
          <input
            type="number"
            step="0.05"
            value={minProfit}
            onChange={(e) => setMinProfit(+e.target.value)}
            className="w-28 bg-surface-alt border border-border rounded-lg px-3 py-1.5 text-sm text-white"
          />
        </label>

        {/* Exchange legend */}
        <div className="flex gap-3 flex-wrap ml-auto pb-1">
          {Object.entries(EXCHANGE_COLORS).filter(([k]) => k !== "unknown").map(([name, color]) => (
            <span key={name} className="flex items-center gap-1.5 text-[11px] text-neutral-500">
              <span className="inline-block w-3 h-0.5 rounded" style={{ background: color }} />
              {name.charAt(0).toUpperCase() + name.slice(1)}
            </span>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <MetricCard label="Nodes" value={String(data?.node_count ?? 0)} />
        <MetricCard label="Edges" value={String(data?.edge_count ?? 0)} />
        <MetricCard label="Cycles Found" value={String(cycles.length)} />
        <MetricCard
          label="Best Cycle"
          value={`${(cycles[0]?.profit_pct ?? 0).toFixed(3)}%`}
        />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        {/* SVG Graph */}
        <div className="xl:col-span-2 bg-surface-alt border border-border rounded-xl p-4 relative">
          <svg
            viewBox="0 0 700 500"
            className="w-full h-auto"
            onMouseMove={svgMouseMove}
            onMouseLeave={() => setHover(null)}
          >
            {/* Background edges */}
            {edges.map((e, i) => (
              <line
                key={i}
                x1={e.x1}
                y1={e.y1}
                x2={e.x2}
                y2={e.y2}
                stroke={EXCHANGE_COLORS[e.exchange] ?? "#333"}
                strokeWidth={1}
                opacity={activeCycleIdx !== null ? 0.08 : 0.25}
                className="transition-opacity duration-200"
              />
            ))}

            {/* Invisible wide hit-area for background edges (hover) */}
            {edges.map((e, i) => (
              <line
                key={`hit-${i}`}
                x1={e.x1}
                y1={e.y1}
                x2={e.x2}
                y2={e.y2}
                stroke="transparent"
                strokeWidth={10}
                className="cursor-pointer"
                onMouseEnter={(ev) => {
                  const svg = ev.currentTarget.ownerSVGElement!;
                  const pt = svg.createSVGPoint();
                  pt.x = ev.clientX;
                  pt.y = ev.clientY;
                  const svgP = pt.matrixTransform(svg.getScreenCTM()?.inverse());
                  setHover({
                    x: svgP.x,
                    y: svgP.y,
                    kind: "edge",
                    label: `${e.source} → ${e.target}`,
                    detail: `Exchange: ${e.exchange} · Spread: ${e.profit.toFixed(4)}%`,
                    insight: "This edge represents a price quote — profit % is the spread available on this leg.",
                  });
                }}
                onMouseLeave={() => setHover(null)}
              />
            ))}

            {/* Cycle edges (highlighted) */}
            {cycleEdgeGroups.map((group) =>
              group.edges.map((e, i) => {
                const dx = e.x2 - e.x1;
                const dy = e.y2 - e.y1;
                const len = Math.sqrt(dx * dx + dy * dy) || 1;
                const ux = dx / len;
                const uy = dy / len;
                const ax = e.x2 - ux * 14;
                const ay = e.y2 - uy * 14;
                const dimmed = activeCycleIdx !== null && activeCycleIdx !== group.cycleIdx;
                return (
                  <g
                    key={`c-${group.cycleIdx}-${i}`}
                    className="transition-opacity duration-200"
                    opacity={dimmed ? 0.12 : 1}
                  >
                    {/* Glow */}
                    <line x1={e.x1} y1={e.y1} x2={e.x2} y2={e.y2} stroke={e.color} strokeWidth={6} opacity={0.15} />
                    {/* Line */}
                    <line x1={e.x1} y1={e.y1} x2={e.x2} y2={e.y2} stroke={e.color} strokeWidth={2} opacity={0.9} />
                    {/* Arrow */}
                    <polygon
                      points={`${ax},${ay} ${ax - uy * 5 - ux * 8},${ay + ux * 5 - uy * 8} ${ax + uy * 5 - ux * 8},${ay - ux * 5 - uy * 8}`}
                      fill={e.color}
                      opacity={0.9}
                    />
                    {/* Invisible hit area */}
                    <line
                      x1={e.x1} y1={e.y1} x2={e.x2} y2={e.y2}
                      stroke="transparent" strokeWidth={12}
                      className="cursor-pointer"
                      onMouseEnter={(ev) => {
                        const svg = ev.currentTarget.ownerSVGElement!;
                        const pt = svg.createSVGPoint();
                        pt.x = ev.clientX;
                        pt.y = ev.clientY;
                        const svgP = pt.matrixTransform(svg.getScreenCTM()?.inverse());
                        const cycle = cycles[group.cycleIdx];
                        setHover({
                          x: svgP.x,
                          y: svgP.y,
                          kind: "cycle-edge",
                          label: `Cycle #${group.cycleIdx + 1}: ${e.src} → ${e.tgt}`,
                          detail: `Full path: ${cycle.cycle.join(" → ")} · ${cycle.profit_pct.toFixed(3)}% profit`,
                          insight: "This leg is part of a profitable loop — follow the arrows to trace the full arbitrage path.",
                        });
                      }}
                      onMouseLeave={() => setHover(null)}
                    />
                  </g>
                );
              })
            )}

            {/* Nodes */}
            {nodes.map((n) => {
              const dimmed = activeCycleIdx !== null && !activeCycleNodes.has(n.id);
              const r = 12 + n.degree * 2;
              return (
                <g
                  key={n.id}
                  className="cursor-pointer transition-opacity duration-200"
                  opacity={dimmed ? 0.2 : 1}
                  onMouseEnter={(ev) => {
                    const svg = ev.currentTarget.ownerSVGElement!;
                    const pt = svg.createSVGPoint();
                    pt.x = ev.clientX;
                    pt.y = ev.clientY;
                    const svgP = pt.matrixTransform(svg.getScreenCTM()?.inverse());
                    const edgeCount = nodeEdgeCounts[n.id] ?? 0;
                    const inCycles = cycles.filter((c) => c.cycle.includes(n.id)).length;
                    setHover({
                      x: svgP.x,
                      y: svgP.y,
                      kind: "node",
                      label: n.id,
                      detail: `${edgeCount} connections · appears in ${inCycles} cycle${inCycles !== 1 ? "s" : ""}`,
                      insight: edgeCount > 6
                        ? "A highly connected hub — more paths flow through it, increasing arbitrage potential."
                        : inCycles > 0
                          ? "This currency sits on a profitable loop — it's part of an arbitrage cycle."
                          : "A less-connected node — fewer trading routes pass through it.",
                    });
                  }}
                  onMouseLeave={() => setHover(null)}
                >
                  <circle cx={n.sx} cy={n.sy} r={r} fill="#1a1a1a" stroke="#22c55e" strokeWidth={1.5} />
                  <text x={n.sx} y={n.sy + 1} textAnchor="middle" dominantBaseline="central" fill="#e5e5e5" fontSize={10} fontWeight={600}>
                    {n.id}
                  </text>
                </g>
              );
            })}

            {/* SVG Tooltip */}
            {hover && (
              <foreignObject
                x={Math.min(hover.x + 12, 480)}
                y={Math.max(hover.y - 70, 5)}
                width="210"
                height="120"
                style={{ pointerEvents: "none" }}
              >
                <div className="bg-[#111] border border-[#2a2a2a] rounded-lg px-3 py-2.5 text-xs shadow-lg">
                  <p className="text-white font-medium mb-1">{hover.label}</p>
                  <p className="text-neutral-400 mb-1.5 leading-snug">{hover.detail}</p>
                  <p className="text-neutral-500 italic text-[10px] leading-snug border-t border-[#2a2a2a] pt-1.5">
                    {hover.insight}
                  </p>
                </div>
              </foreignObject>
            )}
          </svg>
        </div>

        {/* Cycle table */}
        <div className="bg-surface-alt border border-border rounded-xl p-4">
          <h3 className="text-sm font-medium text-neutral-300 mb-1.5">Top Arbitrage Cycles</h3>
          <p className="text-[10px] text-neutral-500 mb-3 leading-snug">
            Hover a cycle to highlight its path on the graph. Each cycle is a loop you can trade around for profit.
          </p>
          <div className="space-y-2 max-h-[420px] overflow-y-auto">
            {cycles.slice(0, 15).map((c, i) => {
              const isActive = activeCycleIdx === i;
              return (
                <div
                  key={i}
                  className={`flex items-center gap-3 px-3 py-2 rounded border transition-all duration-150 cursor-pointer ${
                    isActive
                      ? "bg-white/[0.06] border-accent/40"
                      : "bg-white/[0.02] border-border/50 hover:bg-white/[0.04]"
                  }`}
                  onMouseEnter={() => setActiveCycleIdx(i)}
                  onMouseLeave={() => setActiveCycleIdx(null)}
                >
                  <span
                    className="w-2.5 h-2.5 rounded-full shrink-0"
                    style={{ background: i < 5 ? CYCLE_COLORS[i] : "#333" }}
                  />
                  <div className="flex-1 min-w-0">
                    <p className="text-xs font-mono text-accent truncate">{c.cycle.join(" → ")}</p>
                    <p className="text-[10px] text-neutral-500">{c.num_hops} hops{i === 0 ? " · best opportunity" : ""}</p>
                  </div>
                  <span className="text-xs text-white font-medium shrink-0">
                    {c.profit_pct.toFixed(3)}%
                  </span>
                </div>
              );
            })}
          </div>

          {/* Mini legend under cycles */}
          <div className="mt-4 pt-3 border-t border-border/50 space-y-1.5 text-[10px] text-neutral-500">
            <p><span className="text-neutral-300 font-medium">Profit %</span> = theoretical gain from trading around the full loop</p>
            <p><span className="text-neutral-300 font-medium">Hops</span> = number of trades needed to complete the cycle</p>
            <p>Fewer hops = faster execution, but may mean smaller spreads</p>
          </div>
        </div>
      </div>

      {/* How to read explainer */}
      <div className="bg-surface-alt border border-border rounded-xl px-5 py-4 mt-6">
        <h3 className="text-sm font-medium text-neutral-300 mb-2">How to read this graph</h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs text-neutral-400 leading-relaxed">
          <div>
            <span className="text-white font-medium">Nodes</span> are currencies (BTC, ETH, etc.). Bigger circles mean more trading pairs pass through that currency — they're the "hubs" of the market.
          </div>
          <div>
            <span className="text-white font-medium">Faint lines</span> are exchange rates between pairs, colored by exchange. <span className="text-white font-medium">Glowing arrows</span> trace the top profitable cycles — follow the arrows to see the trade path.
          </div>
          <div>
            <span className="text-white font-medium">Cycles</span> are loops where you start and end with the same currency but end up with more of it. The algorithm finds these by detecting "negative weight" loops in the graph.
          </div>
        </div>
      </div>
    </>
  );
}
