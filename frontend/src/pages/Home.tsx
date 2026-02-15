import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { getPortfolioStats } from "../api/client";
import {
  ArrowRight,
  Network,
  Brain,
  Zap,
  TrendingDown,
  Shield,
  GitFork,
  Radio,
  Activity,
  Table2,
  BarChart3,
  LayoutDashboard,
} from "lucide-react";

/* ────────────────────────── static data ────────────────────────── */

const STATS_ITEMS: {
  label: string;
  key: string;
  format: (v: number | undefined) => string;
}[] = [
  {
    label: "Opportunities Detected",
    key: "total_opportunities",
    format: (v) => v !== undefined ? `${v.toLocaleString()}+` : "—",
  },
  {
    label: "ML Accuracy",
    key: "ml_accuracy",
    format: (v) => v !== undefined ? `${(v * 100).toFixed(1)}%` : "—",
  },
  {
    label: "Updates / Second",
    key: "order_book_updates_per_second",
    format: (v) => v !== undefined ? `${v}+` : "—",
  },
  {
    label: "Theoretical Profit",
    key: "total_theoretical_profit_usd",
    format: (v) =>
      v !== undefined
        ? `$${v.toLocaleString(undefined, { maximumFractionDigits: 0 })}`
        : "—",
  },
];

const PIPELINE = [
  {
    icon: Radio,
    title: "Live Market Data",
    desc: "WebSocket streams from Binance, Coinbase & Kraken ingest 520+ order book updates per second with sub-100 ms latency and automatic reconnection.",
  },
  {
    icon: Network,
    title: "Graph Detection",
    desc: "Bellman-Ford algorithm models every currency as a node and every exchange rate as a weighted edge. Negative-weight cycles reveal multi-hop arbitrage invisible to naive price comparison.",
  },
  {
    icon: Brain,
    title: "ML Filtering",
    desc: "An XGBoost classifier trained on 18 real-market features — order book depth, spread volatility, detection latency — predicts executability with 88.5% accuracy, cutting false positives by 67%.",
  },
  {
    icon: Zap,
    title: "DeFi Simulation",
    desc: "Flash-loan fee modeling, Uniswap AMM slippage curves, and MEV game-theory analysis determine true net profitability after every on-chain cost.",
  },
];

const TECHNIQUES = [
  {
    icon: Network,
    title: "Bellman-Ford Graph Algorithm",
    desc: "Currencies become nodes; exchange rates become edge weights transformed by −log. A negative-weight cycle means the product of rates exceeds 1 — profit. This discovers 340% more opportunities than simple cross-exchange comparison, including multi-hop paths like BTC → ETH → USDT → BTC.",
    to: "/graph",
    cta: "Explore Network Graph",
  },
  {
    icon: Brain,
    title: "ML Executability Prediction",
    desc: "Detection ≠ execution. An XGBoost model scores every opportunity on 18 features — order book depth ratio, bid-ask spread volatility, detection latency, profit decay — to predict whether it will still exist when you try to capture it.",
    to: "/ml",
    cta: "View Model Performance",
  },
  {
    icon: Zap,
    title: "Flash Loan Simulation",
    desc: "Borrow millions with zero collateral for atomic on-chain arbitrage. The simulator models Aave's 0.09% fee, dynamic Ethereum gas costs, and swap slippage. Only ~7% of detected opportunities survive all costs.",
    to: "/flash-loans",
    cta: "Analyze Flash Loans",
  },
  {
    icon: TrendingDown,
    title: "AMM Slippage Modeling",
    desc: "Uniswap's x·y = k invariant means a $10K trade in a $1M pool suffers ~1% slippage, but $100K suffers ~9%. The optimizer finds the exact trade size that maximizes profit after price impact.",
    to: "/amm",
    cta: "Explore AMM Simulator",
  },
  {
    icon: Shield,
    title: "MEV Competition Analysis",
    desc: "Priority gas auctions modeled via Nash equilibrium show 85% of extractable value flows to block builders, not searchers. Only cross-venue and long-tail opportunities have positive expected value.",
    to: "/mev",
    cta: "Analyze MEV Risk",
  },
  {
    icon: GitFork,
    title: "Multi-Path Optimization",
    desc: "An SLSQP convex optimizer splits capital across parallel DEX pools to minimise aggregate slippage. At $200K+ trade sizes, splitting across 2–3 paths improves net profit by ~40% versus single-path routing.",
    to: "/multi-path",
    cta: "Explore Multi-Path",
  },
];

const QUICK_NAV = [
  {
    label: "View live arbitrage opportunities",
    to: "/opportunities",
    icon: Table2,
  },
  {
    label: "Explore market analytics & profit distribution",
    to: "/analytics",
    icon: BarChart3,
  },
  {
    label: "Open the system dashboard",
    to: "/dashboard",
    icon: LayoutDashboard,
  },
];

/* ────────────────────────── component ────────────────────────── */

export default function Home() {
  const stats = useQuery({ queryKey: ["stats"], queryFn: getPortfolioStats });
  const s = (stats.data ?? {}) as Record<string, number>;

  return (
    <div className="max-w-5xl mx-auto">
      {/* ─── Hero ─── */}
      <section className="text-center pt-10 pb-14">
        <h1 className="text-4xl md:text-5xl font-extrabold text-white tracking-tight leading-tight">
          Multi-Venue Cryptocurrency
          <br />
          <span className="text-accent">Arbitrage Engine</span>
        </h1>

        <p className="mt-5 text-neutral-400 text-base md:text-lg max-w-2xl mx-auto leading-relaxed">
          Detecting cross-exchange and on-chain arbitrage opportunities in
          real-time using graph algorithms, machine learning, and DeFi flash
          loan simulation.
        </p>

        <div className="mt-8 flex items-center justify-center gap-4">
          <Link
            to="/dashboard"
            className="inline-flex items-center gap-2 px-6 py-2.5 bg-accent text-black text-sm font-semibold rounded-lg hover:bg-accent-bright transition-colors"
          >
            Explore Dashboard
            <ArrowRight size={16} />
          </Link>
          <Link
            to="/opportunities"
            className="inline-flex items-center gap-2 px-6 py-2.5 border border-border text-neutral-300 text-sm font-medium rounded-lg hover:border-accent/30 hover:text-white transition-colors"
          >
            View Opportunities
          </Link>
        </div>

        <div className="mt-6 flex justify-center">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full border border-accent/20 bg-accent/5 text-accent text-xs font-medium">
            <Activity size={12} />
            Real-Time Arbitrage Detection
          </div>
        </div>
      </section>

      {/* ─── Stats Bar ─── */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-16">
        {STATS_ITEMS.map(({ label, key, format }) => (
          <div
            key={key}
            className="bg-surface-alt border border-border rounded-xl px-5 py-5 text-center"
          >
            <p className="text-2xl md:text-3xl font-bold text-accent tabular-nums">
              {format(s[key])}
            </p>
            <p className="text-[11px] text-neutral-500 uppercase tracking-wider mt-1.5 font-medium">
              {label}
            </p>
          </div>
        ))}
      </section>

      {/* ─── How It Works ─── */}
      <section className="mb-16">
        <h2 className="text-xl font-bold text-white text-center mb-2">
          How It Works
        </h2>
        <p className="text-sm text-neutral-500 text-center mb-8 max-w-lg mx-auto">
          A four-stage pipeline transforms raw market data into actionable,
          risk-assessed arbitrage signals.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {PIPELINE.map(({ icon: Icon, title, desc }, i) => (
            <div
              key={title}
              className="relative bg-surface-alt border border-border rounded-xl p-5"
            >
              <div className="flex items-center gap-3 mb-3">
                <span className="text-xs text-accent/60 font-mono font-bold">
                  {String(i + 1).padStart(2, "0")}
                </span>
                <Icon size={18} className="text-accent" strokeWidth={1.8} />
              </div>
              <h3 className="text-sm font-semibold text-white mb-2">
                {title}
              </h3>
              <p className="text-xs text-neutral-500 leading-relaxed">{desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* ─── Techniques ─── */}
      <section className="mb-16">
        <h2 className="text-xl font-bold text-white text-center mb-2">
          Techniques & Modules
        </h2>
        <p className="text-sm text-neutral-500 text-center mb-8 max-w-lg mx-auto">
          Each module tackles a distinct challenge in real-world arbitrage
          execution. Click any card to explore it.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {TECHNIQUES.map(({ icon: Icon, title, desc, to, cta }) => (
            <Link
              key={to}
              to={to}
              className="group bg-surface-alt border border-border rounded-xl p-5 hover:border-accent/25 transition-colors"
            >
              <div className="flex items-center gap-3 mb-3">
                <div className="p-2 rounded-lg bg-accent/10">
                  <Icon
                    size={18}
                    className="text-accent"
                    strokeWidth={1.8}
                  />
                </div>
                <h3 className="text-sm font-semibold text-white">{title}</h3>
              </div>
              <p className="text-xs text-neutral-500 leading-relaxed mb-4">
                {desc}
              </p>
              <span className="inline-flex items-center gap-1.5 text-xs text-accent font-medium group-hover:gap-2.5 transition-all">
                {cta}
                <ArrowRight size={13} />
              </span>
            </Link>
          ))}
        </div>
      </section>

      {/* ─── Quick Navigate ─── */}
      <section className="mb-10">
        <h2 className="text-lg font-bold text-white text-center mb-5">
          Quick Navigate
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {QUICK_NAV.map(({ label, to, icon: Icon }) => (
            <Link
              key={to}
              to={to}
              className="flex items-center gap-3 bg-surface-alt border border-border rounded-xl px-5 py-4 hover:border-accent/25 transition-colors group"
            >
              <Icon
                size={16}
                className="text-accent shrink-0"
                strokeWidth={1.8}
              />
              <span className="text-sm text-neutral-400 group-hover:text-white transition-colors">
                {label}
              </span>
              <ArrowRight
                size={14}
                className="ml-auto text-neutral-600 group-hover:text-accent transition-colors"
              />
            </Link>
          ))}
        </div>
      </section>

      {/* ─── Footer ─── */}
      <footer className="text-center pb-10 pt-8 border-t border-border">
        <p className="text-[11px] text-neutral-600">
          Built with Bellman-Ford · XGBoost · Uniswap V3 · Flashbots · SLSQP
          Optimizer
        </p>
      </footer>
    </div>
  );
}
