import { Outlet, NavLink } from "react-router-dom";
import {
  Home,
  LayoutDashboard,
  Table2,
  BarChart3,
  Network,
  Brain,
  Zap,
  TrendingDown,
  Shield,
  GitFork,
} from "lucide-react";

const NAV = [
  { to: "/", label: "Home", icon: Home },
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/opportunities", label: "Opportunities", icon: Table2 },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/graph", label: "Network Graph", icon: Network },
  { to: "/ml", label: "ML Model", icon: Brain },
  { to: "/flash-loans", label: "Flash Loans", icon: Zap },
  { to: "/amm", label: "AMM Slippage", icon: TrendingDown },
  { to: "/mev", label: "MEV Risk", icon: Shield },
  { to: "/multi-path", label: "Multi-Path", icon: GitFork },
];

export default function Layout() {
  return (
    <div className="flex h-screen overflow-hidden bg-[#050505]">
      {/* Sidebar */}
      <aside className="w-56 shrink-0 border-r border-border bg-surface flex flex-col">
        <div className="px-5 py-5 border-b border-border">
          <h1 className="text-accent font-bold text-lg tracking-tight">
            Arbitrage Engine
          </h1>
          <p className="text-[11px] text-neutral-500 mt-0.5 tracking-wide">
            Multi-Venue Crypto
          </p>
        </div>

        <nav className="flex-1 overflow-y-auto py-3 px-2.5 space-y-0.5">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 rounded-lg text-[13px] transition-colors ${
                  isActive
                    ? "bg-accent/10 text-accent font-medium"
                    : "text-neutral-400 hover:text-neutral-200 hover:bg-white/5"
                }`
              }
            >
              <Icon size={15} strokeWidth={1.8} />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="px-4 py-3 border-t border-border text-[10px] text-neutral-600 leading-relaxed">
          Bellman-Ford + XGBoost + Flash Loans
        </div>
      </aside>

      {/* Main content */}
      <main className="flex-1 overflow-y-auto px-8 py-6">
        <Outlet />
      </main>
    </div>
  );
}
