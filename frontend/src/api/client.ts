const BASE = "/api";

async function fetchJSON<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${url}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) throw new Error(`API error ${res.status}`);
  return res.json();
}

function post<T>(url: string, body: unknown): Promise<T> {
  return fetchJSON<T>(url, { method: "POST", body: JSON.stringify(body) });
}

// --- Data endpoints ---

export interface Opportunity {
  timestamp: string;
  cycle: string[];
  profit_pct: number;
  profit_ratio: number;
  path: { from: string; to: string; rate: number; exchange: string }[];
  num_hops: number;
  avg_order_book_depth: number;
  avg_spread: number;
  was_executable: boolean;
  executability_score: number;
}

export interface OpportunitiesResponse {
  total: number;
  filtered: number;
  data: Opportunity[];
}

export const getOpportunities = (minProfit = 0, minConfidence = 0, limit = 1000) =>
  fetchJSON<OpportunitiesResponse>(
    `/opportunities?min_profit=${minProfit}&min_confidence=${minConfidence}&limit=${limit}`
  );

export const getPortfolioStats = () => fetchJSON<Record<string, number>>("/portfolio-stats");

export interface MLMetrics {
  accuracy: number;
  precision: number;
  recall: number;
  f1_score: number;
  feature_importance: { feature: string; importance: number }[];
  comparison?: Record<string, unknown>;
  num_samples?: number;
  num_features?: number;
}
export const getMLMetrics = () => fetchJSON<MLMetrics>("/ml-metrics");

// --- Graph ---
export interface GraphData {
  nodes: { id: string; x: number; y: number; degree: number }[];
  edges: { source: string; target: string; exchange: string; profit: number }[];
  cycles: { cycle: string[]; profit_pct: number; num_hops: number }[];
  node_count: number;
  edge_count: number;
}
export const getGraph = (minProfit = 0.1) =>
  fetchJSON<GraphData>(`/graph?min_profit=${minProfit}`);

// --- Flash loans ---
export interface FlashLoanResult {
  total_analyzed: number;
  profitable_count: number;
  total_net_profit: number;
  avg_net_profit: number;
  results: {
    cycle: string;
    borrow_amount: number;
    gross_profit: number;
    flash_loan_fee: number;
    gas_cost: number;
    net_profit: number;
    profitable: boolean;
    roi_pct: number;
  }[];
}
export const analyzeFlashLoans = (params: {
  min_profit?: number;
  borrow_amount?: number;
  gas_price_gwei?: number;
  eth_price_usd?: number;
}) => post<FlashLoanResult>("/flash-loans/analyze", params);

// --- MEV ---
export interface MEVAnalysis {
  stats: Record<string, unknown>;
  items: {
    opportunity_type: string;
    gross_profit: number;
    extractable_value: number;
    num_competitors: number;
    expected_value: number;
    mev_risk_score: number;
    risk_category: string;
    profitable_after_competition: boolean;
    builder_tip_pct: number;
    bundle_success_rate: number;
  }[];
}
export const getMEVAnalysis = (minProfit = 0.1, gasCost = 50) =>
  fetchJSON<MEVAnalysis>(`/mev/analysis?min_profit=${minProfit}&gas_cost=${gasCost}`);

export interface AuctionSim {
  extractable_value: number;
  profit_curve: { n_bots: number; winner_profit_usd: number; expected_profit_per_bot_usd: number; builder_revenue_usd: number }[];
}
export const simulateAuction = (params: { gross_profit: number; gas_cost: number; max_bots?: number }) =>
  post<AuctionSim>("/mev/simulate-auction", params);

// --- AMM ---
export interface SlippageCurve {
  curve: { trade_size_usd: number; slippage_pct: number; price_impact_pct: number; effective_price: number }[];
  spot_price: number;
}
export const getSlippageCurve = (params: {
  reserve0: number; reserve1: number; fee: number;
  min_usd?: number; max_usd?: number; steps?: number;
}) => post<SlippageCurve>("/amm/slippage-curve", params);

export interface OptimalTrade {
  optimal_trade_usd: number;
  max_net_profit_usd: number;
  slippage_at_optimal_pct: number;
  break_even_usd: number | null;
  curve: { trade_size_usd: number; net_profit_usd: number; slippage_pct: number; gross_profit_usd: number; slippage_cost_usd: number }[];
}
export const getOptimalTrade = (params: {
  reserve0: number; reserve1: number; fee: number;
  arb_spread_pct: number; gas_cost_usd?: number;
}) => post<OptimalTrade>("/amm/optimal-trade", params);

// --- Multi-path ---
export interface MultiPathResult {
  allocations: number[];
  outputs: number[];
  slippages: number[];
  labels: string[];
  total_capital: number;
  net_profit: number;
  roi_pct: number;
  gas_cost: number;
  flash_loan_fee: number;
  single_path_net_profit: number;
  improvement: number;
  improvement_pct: number;
}
export const optimizeMultiPath = (params: {
  capital: number; arb_spread_pct: number;
  gas_price_gwei?: number; eth_price_usd?: number;
}) => post<MultiPathResult>("/multi-path/optimize", params);

export interface SweepResult {
  curve: { capital_usd: number; split_net_profit: number; single_net_profit: number; improvement_pct: number; active_paths: number }[];
}
export const sweepMultiPath = (params: {
  arb_spread_pct: number; gas_price_gwei?: number; eth_price_usd?: number;
  min_usd?: number; max_usd?: number; steps?: number;
}) => post<SweepResult>("/multi-path/sweep", params);
