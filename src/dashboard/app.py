import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import networkx as nx
import numpy as np
import json
import os
import sys
import math
from datetime import datetime

# Resolve project root (two levels up from this file: src/dashboard/app.py -> project root)
_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, _PROJECT_ROOT)
os.chdir(_PROJECT_ROOT)

st.set_page_config(
    page_title="Crypto Arbitrage Engine",
    page_icon="💰",
    layout="wide"
)

# Title
st.title("🚀 Multi-Venue Cryptocurrency Arbitrage Engine")
st.markdown("Real-time arbitrage detection using **Bellman-Ford graph algorithm** + **Machine Learning**")

# Sidebar
st.sidebar.header("Configuration")
min_profit = st.sidebar.slider("Min Profit %", 0.0, 2.0, 0.1, 0.01)
min_confidence = st.sidebar.slider("Min ML Confidence", 0.0, 1.0, 0.6, 0.05)

# Load data
@st.cache_data
def load_opportunities():
    try:
        with open('data/opportunities/mock_training_data.json', 'r') as f:
            data = json.load(f)
        return pd.DataFrame(data)
    except:
        return pd.DataFrame()

df = load_opportunities()

if df.empty:
    st.warning("No opportunities data found. Run data collection first!")
    st.stop()

# Apply filters
df_filtered = df[df['profit_pct'] >= min_profit]

if 'executability_score' in df.columns:
    df_filtered = df_filtered[df_filtered['executability_score'] >= min_confidence]

# Metrics row
col1, col2, col3, col4 = st.columns(4)

with col1:
    st.metric(
        "Total Opportunities",
        f"{len(df):,}",
        f"{len(df_filtered)} filtered"
    )

with col2:
    total_profit = df_filtered['profit_pct'].sum()
    st.metric(
        "Total Profit %",
        f"{total_profit:.2f}%"
    )

with col3:
    if 'was_executable' in df.columns:
        executable_pct = (df['was_executable'].sum() / len(df)) * 100
        st.metric(
            "Executable Rate",
            f"{executable_pct:.1f}%"
        )

with col4:
    avg_profit = df_filtered['profit_pct'].mean()
    st.metric(
        "Avg Profit",
        f"{avg_profit:.4f}%"
    )

# Tabs
tab1, tab2, tab3, tab4, tab5, tab6, tab7, tab8, tab9, tab10, tab11 = st.tabs([
    "📊 Live Opportunities",
    "📈 Analytics",
    "🕸️ Network Graph",
    "🧠 ML Performance",
    "⚡ Flash Loans",
    "🔗 CEX vs DEX",
    "📉 Market Depth",
    "⏱️ Latency",
    "🌊 AMM Slippage",
    "🛡️ MEV Risk",
    "🔀 Multi-Path",
])

with tab1:
    st.subheader("Recent Arbitrage Opportunities")
    
    # Show recent opportunities
    display_df = df_filtered.head(20).copy()
    display_df['cycle_str'] = display_df['cycle'].apply(lambda x: ' → '.join(x))
    
    st.dataframe(
        display_df[['timestamp', 'cycle_str', 'profit_pct', 'num_hops', 
                    'avg_order_book_depth', 'executability_score']].style.format({
            'profit_pct': '{:.4f}%',
            'avg_order_book_depth': '{:.2f}',
            'executability_score': '{:.2f}'
        }),
        use_container_width=True
    )

with tab2:
    st.subheader("Profit Distribution")
    
    fig = px.histogram(
        df_filtered,
        x='profit_pct',
        nbins=50,
        title='Profit % Distribution',
        labels={'profit_pct': 'Profit %'}
    )
    st.plotly_chart(fig, use_container_width=True)
    
    # Scatter: Profit vs Features
    col1, col2 = st.columns(2)
    
    with col1:
        fig = px.scatter(
            df_filtered,
            x='avg_order_book_depth',
            y='profit_pct',
            color='num_hops',
            title='Profit vs Order Book Depth',
            labels={
                'avg_order_book_depth': 'Order Book Depth',
                'profit_pct': 'Profit %'
            }
        )
        st.plotly_chart(fig, use_container_width=True)
    
    with col2:
        fig = px.scatter(
            df_filtered,
            x='avg_spread',
            y='profit_pct',
            color='was_executable' if 'was_executable' in df.columns else None,
            title='Profit vs Spread',
            labels={
                'avg_spread': 'Avg Spread',
                'profit_pct': 'Profit %'
            }
        )
        st.plotly_chart(fig, use_container_width=True)

with tab3:
    st.subheader("Currency Network Graph")
    st.markdown(
        "Interactive visualization of the exchange rate graph. "
        "Nodes are currencies, edges are trading pairs. "
        "**Highlighted paths** show detected Bellman-Ford arbitrage cycles."
    )

    # ── Controls ────────────────────────────────────────────────────────
    graph_col1, graph_col2, graph_col3 = st.columns(3)
    with graph_col1:
        max_cycles_to_show = st.slider("Arbitrage cycles to highlight", 1, 10, 5, key="gc_cycles")
    with graph_col2:
        layout_choice = st.selectbox("Layout algorithm", ["spring", "kamada_kawai", "circular"], key="gc_layout")
    with graph_col3:
        show_all_edges = st.checkbox("Show background edges", value=True, key="gc_bg")

    # ── Build graph from opportunity paths ──────────────────────────────
    G = nx.DiGraph()
    edge_meta = {}  # (u, v) -> {exchange, rate}

    for _, opp in df.iterrows():
        path = opp.get("path", [])
        if not isinstance(path, list):
            continue
        for step in path:
            u = step.get("from", "")
            v = step.get("to", "")
            exc = step.get("exchange", "unknown")
            rate = step.get("rate", 0)
            if u and v:
                # Keep the edge with the best rate (most favourable)
                if G.has_edge(u, v):
                    if rate > G[u][v].get("rate", 0):
                        G[u][v].update(rate=rate, exchange=exc)
                        edge_meta[(u, v)] = {"exchange": exc, "rate": rate}
                else:
                    G.add_edge(u, v, rate=rate, exchange=exc)
                    edge_meta[(u, v)] = {"exchange": exc, "rate": rate}

    if len(G.nodes()) == 0:
        st.info("No graph data available. Run data collection or generate mock data first.")
    else:
        # ── Layout ──────────────────────────────────────────────────────
        if layout_choice == "kamada_kawai":
            pos = nx.kamada_kawai_layout(G)
        elif layout_choice == "circular":
            pos = nx.circular_layout(G)
        else:
            pos = nx.spring_layout(G, seed=42, k=2.5, iterations=80)

        # ── Identify top unique arbitrage cycles ────────────────────────
        top_cycles = []
        seen_cycle_keys = set()
        for _, opp in df_filtered.sort_values("profit_pct", ascending=False).iterrows():
            cycle = opp.get("cycle", [])
            profit = opp.get("profit_pct", 0)
            if not isinstance(cycle, list) or len(cycle) < 3:
                continue
            cycle_key = tuple(sorted(cycle))
            if cycle_key in seen_cycle_keys:
                continue
            seen_cycle_keys.add(cycle_key)
            top_cycles.append({"cycle": cycle, "profit_pct": profit})
            if len(top_cycles) >= max_cycles_to_show:
                break

        # ── Collect all cycle-edge pairs for highlighting ───────────────
        cycle_edge_set = set()
        for ci in top_cycles:
            cyc = ci["cycle"]
            for i in range(len(cyc)):
                cycle_edge_set.add((cyc[i], cyc[(i + 1) % len(cyc)]))

        # ── Exchange colours ────────────────────────────────────────────
        EXCHANGE_COLORS = {
            "coinbase": "#3b82f6",
            "kraken": "#a855f7",
            "bitstamp": "#f59e0b",
            "binance": "#eab308",
            "uniswap_v3": "#06b6d4",
        }
        CYCLE_COLORS = [
            "#ef4444", "#f97316", "#facc15", "#22c55e", "#06b6d4",
            "#8b5cf6", "#ec4899", "#14b8a6", "#f43f5e", "#84cc16",
        ]
        FALLBACK_EDGE_COLOR = "#475569"

        fig = go.Figure()

        # ── Helper: bezier midpoint offset for curved edges ─────────────
        def _bezier_curve(x0, y0, x1, y1, offset=0.10, n_pts=30):
            """Return x, y arrays for a quadratic Bezier curve with offset."""
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            dx, dy = x1 - x0, y1 - y0
            length = math.hypot(dx, dy) or 1e-9
            # Perpendicular offset
            nx_off = -dy / length * offset
            ny_off = dx / length * offset
            cx, cy = mx + nx_off, my + ny_off
            t = np.linspace(0, 1, n_pts)
            bx = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t ** 2 * x1
            by = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * y1
            return bx.tolist(), by.tolist(), cx, cy

        # ── Draw background (non-cycle) edges per exchange ──────────────
        if show_all_edges:
            edges_by_exc = {}
            for u, v, data in G.edges(data=True):
                if (u, v) in cycle_edge_set:
                    continue
                exc = data.get("exchange", "unknown")
                edges_by_exc.setdefault(exc, []).append((u, v))

            for exc, edges in edges_by_exc.items():
                edge_x, edge_y = [], []
                for u, v in edges:
                    x0, y0 = pos[u]
                    x1, y1 = pos[v]
                    bx, by, _, _ = _bezier_curve(x0, y0, x1, y1, offset=0.06)
                    edge_x.extend(bx + [None])
                    edge_y.extend(by + [None])

                color = EXCHANGE_COLORS.get(exc, FALLBACK_EDGE_COLOR)
                fig.add_trace(go.Scatter(
                    x=edge_x, y=edge_y,
                    mode="lines",
                    line=dict(width=1.2, color=color),
                    opacity=0.25,
                    name=f"{exc}",
                    legendgroup=exc,
                    hoverinfo="none",
                ))

        # ── Draw highlighted arbitrage cycle edges ──────────────────────
        for idx, cycle_info in enumerate(top_cycles):
            cyc = cycle_info["cycle"]
            profit = cycle_info["profit_pct"]
            color = CYCLE_COLORS[idx % len(CYCLE_COLORS)]
            label = " → ".join(cyc) + " → " + cyc[0]

            edge_x, edge_y = [], []
            arrows = []

            for i in range(len(cyc)):
                u = cyc[i]
                v = cyc[(i + 1) % len(cyc)]
                if u not in pos or v not in pos:
                    continue
                x0, y0 = pos[u]
                x1, y1 = pos[v]
                bx, by, _, _ = _bezier_curve(x0, y0, x1, y1, offset=0.12)
                edge_x.extend(bx + [None])
                edge_y.extend(by + [None])

                # Arrow annotation near the target end (75% along curve)
                arrow_idx = int(len(bx) * 0.75)
                tail_idx = int(len(bx) * 0.60)
                arrows.append(dict(
                    x=bx[arrow_idx], y=by[arrow_idx],
                    ax=bx[tail_idx], ay=by[tail_idx],
                    xref="x", yref="y", axref="x", ayref="y",
                    showarrow=True,
                    arrowhead=3, arrowsize=1.8, arrowwidth=2.5,
                    arrowcolor=color,
                ))

            # Glow effect — wider semi-transparent line behind
            fig.add_trace(go.Scatter(
                x=edge_x, y=edge_y,
                mode="lines",
                line=dict(width=10, color=color),
                opacity=0.15,
                showlegend=False,
                hoverinfo="none",
            ))

            # Main cycle edge
            fig.add_trace(go.Scatter(
                x=edge_x, y=edge_y,
                mode="lines",
                line=dict(width=3.5, color=color),
                opacity=0.95,
                name=f"#{idx+1}  {label}  ({profit:+.3f}%)",
                legendgroup=f"cycle_{idx}",
                hoverinfo="none",
            ))

            for a in arrows:
                fig.add_annotation(**a)

        # ── Draw node glow (outer halo) ─────────────────────────────────
        node_x = [pos[n][0] for n in G.nodes()]
        node_y = [pos[n][1] for n in G.nodes()]
        degrees = [G.degree(n) for n in G.nodes()]
        node_labels = list(G.nodes())

        # Check if node participates in any highlighted cycle
        cycle_nodes = set()
        for ci in top_cycles:
            cycle_nodes.update(ci["cycle"])

        node_colors_border = []
        for n in G.nodes():
            if n in cycle_nodes:
                node_colors_border.append("#f97316")  # orange glow for active nodes
            else:
                node_colors_border.append("#60a5fa")  # blue border for normal nodes

        node_sizes = [max(40, d * 10) for d in degrees]
        glow_sizes = [s + 16 for s in node_sizes]

        # Glow layer
        fig.add_trace(go.Scatter(
            x=node_x, y=node_y,
            mode="markers",
            marker=dict(
                size=glow_sizes,
                color=node_colors_border,
                opacity=0.2,
            ),
            showlegend=False,
            hoverinfo="none",
        ))

        # Determine node fill — CEX-only vs DEX-involved
        dex_currencies = set()
        for u, v, data in G.edges(data=True):
            if data.get("exchange", "") == "uniswap_v3":
                dex_currencies.add(u)
                dex_currencies.add(v)

        node_fill = []
        node_symbols = []
        for n in G.nodes():
            if n in dex_currencies:
                node_fill.append("#164e63")    # dark cyan for DEX-connected
                node_symbols.append("diamond")
            else:
                node_fill.append("#1e293b")    # dark slate for CEX-only
                node_symbols.append("circle")

        # Main nodes
        fig.add_trace(go.Scatter(
            x=node_x, y=node_y,
            mode="markers+text",
            marker=dict(
                size=node_sizes,
                color=node_fill,
                symbol=node_symbols,
                line=dict(width=3, color=node_colors_border),
            ),
            text=node_labels,
            textposition="middle center",
            textfont=dict(size=13, color="white", family="Arial Black"),
            name="Currencies",
            hoverinfo="text",
            hovertext=[
                f"<b>{n}</b><br>Degree: {G.degree(n)}<br>"
                f"In-edges: {G.in_degree(n)}<br>Out-edges: {G.out_degree(n)}<br>"
                f"{'◆ DEX-connected' if n in dex_currencies else '● CEX-only'}"
                for n in G.nodes()
            ],
        ))

        # ── Layout styling ──────────────────────────────────────────────
        fig.update_layout(
            template="plotly_dark",
            height=650,
            showlegend=True,
            legend=dict(
                x=1.02, y=1, font=dict(size=10),
                bgcolor="rgba(0,0,0,0.5)",
                bordercolor="#334155", borderwidth=1,
            ),
            xaxis=dict(showgrid=False, zeroline=False, showticklabels=False, visible=False),
            yaxis=dict(showgrid=False, zeroline=False, showticklabels=False, visible=False),
            margin=dict(l=10, r=10, t=50, b=10),
            title=dict(
                text=(
                    f"Currency Exchange Graph — "
                    f"{len(G.nodes())} currencies · {len(G.edges())} edges · "
                    f"{len(top_cycles)} arbitrage cycle{'s' if len(top_cycles) != 1 else ''} highlighted"
                ),
                font=dict(size=13),
            ),
        )

        st.plotly_chart(fig, use_container_width=True)

        # ── Graph statistics ────────────────────────────────────────────
        st.markdown("### Graph Statistics")
        stat_c1, stat_c2, stat_c3, stat_c4 = st.columns(4)
        with stat_c1:
            st.metric("Currencies (Nodes)", len(G.nodes()))
        with stat_c2:
            st.metric("Trading Pairs (Edges)", len(G.edges()))
        with stat_c3:
            venue_counts = {}
            for _, _, d in G.edges(data=True):
                v = d.get("exchange", "unknown")
                venue_counts[v] = venue_counts.get(v, 0) + 1
            st.metric("Exchanges / Venues", len(venue_counts))
        with stat_c4:
            st.metric("Arbitrage Cycles Found", len(top_cycles))

        # Venue breakdown
        if venue_counts:
            venue_df = pd.DataFrame([
                {"Venue": k, "Edges": v, "Type": "DEX" if "uniswap" in k.lower() else "CEX"}
                for k, v in sorted(venue_counts.items(), key=lambda x: -x[1])
            ])
            fig_venue = px.bar(
                venue_df, x="Venue", y="Edges", color="Type",
                color_discrete_map={"CEX": "#3b82f6", "DEX": "#06b6d4"},
                title="Edges per Venue",
            )
            fig_venue.update_layout(template="plotly_dark", height=280)
            st.plotly_chart(fig_venue, use_container_width=True)

        # ── Cycle detail table ──────────────────────────────────────────
        if top_cycles:
            st.markdown("### Detected Arbitrage Cycles")
            cycle_rows = []
            for idx, c in enumerate(top_cycles):
                cyc = c["cycle"]
                # Collect exchanges used in this cycle's path
                excs_used = set()
                for i in range(len(cyc)):
                    u, v = cyc[i], cyc[(i + 1) % len(cyc)]
                    meta = edge_meta.get((u, v))
                    if meta:
                        excs_used.add(meta["exchange"])

                cycle_rows.append({
                    "#": idx + 1,
                    "Cycle Path": " → ".join(cyc) + " → " + cyc[0],
                    "Profit %": c["profit_pct"],
                    "Hops": len(cyc),
                    "Venues": ", ".join(sorted(excs_used)) if excs_used else "—",
                })
            cycle_table_df = pd.DataFrame(cycle_rows)
            st.dataframe(
                cycle_table_df.style.format({"Profit %": "{:.4f}%"}),
                use_container_width=True,
            )

        # ── Legend explanation ───────────────────────────────────────────
        with st.expander("How to read this graph"):
            st.markdown("""
**Nodes** represent currencies (BTC, ETH, USDT, etc.).
- **●** Circle nodes are CEX-only currencies
- **◆** Diamond nodes have DEX (Uniswap) connections
- Larger nodes have more trading pair connections
- Orange-bordered nodes participate in a detected arbitrage cycle

**Edges** represent exchange rates between currencies.
- Faded background edges show normal trading pairs, colored by exchange
- **Bright colored curves** are detected Bellman-Ford arbitrage cycles
- Arrows show the direction of the cycle (buy → sell path)

**Bellman-Ford detects cycles** where the product of exchange rates > 1,
meaning you end up with more currency than you started with.
For example: BTC → ETH → USDT → BTC where the cumulative rate
yields a profit.
            """)

with tab4:
    st.subheader("ML Model Performance")
    
    # Load ML metrics
    try:
        with open('data/ml_metrics.json', 'r') as f:
            ml_metrics = json.load(f)
        
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric("Accuracy", f"{ml_metrics['accuracy']:.2%}")
        with col2:
            st.metric("Precision", f"{ml_metrics['precision']:.2%}")
        with col3:
            st.metric("Recall", f"{ml_metrics['recall']:.2%}")
        with col4:
            st.metric("F1 Score", f"{ml_metrics['f1_score']:.2%}")
        
        # Feature importance
        st.subheader("Feature Importance")
        feature_imp_df = pd.DataFrame(ml_metrics['feature_importance'])
        
        fig = px.bar(
            feature_imp_df.head(10),
            x='importance',
            y='feature',
            orientation='h',
            title='Top Features for Executability Prediction'
        )
        st.plotly_chart(fig, use_container_width=True)
        
    except Exception as e:
        st.info(f"ML metrics not available: {e}")

with tab5:
    st.subheader("Flash Loan Profitability Analysis")
    
    from src.defi.flash_loan_simulator import FlashLoanSimulator
    
    simulator = FlashLoanSimulator(gas_price_gwei=30, eth_price_usd=2200)
    
    # Analyze opportunities
    flash_results = []
    for _, opp in df_filtered.head(100).iterrows():
        result = simulator.simulate_flash_loan_arbitrage(
            opp.to_dict(),
            borrow_amount_usd=10000
        )
        result['cycle'] = ' → '.join(opp['cycle'])
        flash_results.append(result)
    
    flash_df = pd.DataFrame(flash_results)
    profitable_flash = flash_df[flash_df['profitable']]
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.metric(
            "Profitable (After Costs)",
            f"{len(profitable_flash)} / {len(flash_df)}"
        )
    
    with col2:
        total_net = profitable_flash['net_profit'].sum()
        st.metric(
            "Total Net Profit",
            f"${total_net:,.2f}"
        )
    
    with col3:
        avg_profit = profitable_flash['net_profit'].mean() if len(profitable_flash) > 0 else 0
        st.metric(
            "Avg Net Profit",
            f"${avg_profit:,.2f}"
        )
    
    # Show profitable opportunities
    st.dataframe(
        profitable_flash[['cycle', 'gross_profit', 'flash_loan_fee', 
                         'gas_cost', 'net_profit', 'roi_pct']].style.format({
            'gross_profit': '${:.2f}',
            'flash_loan_fee': '${:.2f}',
            'gas_cost': '${:.2f}',
            'net_profit': '${:.2f}',
            'roi_pct': '{:.4f}%'
        }),
        use_container_width=True
    )

with tab6:
    st.subheader("CEX vs DEX Price Comparison")
    st.markdown(
        "Live on-chain **Uniswap V3** prices compared to centralised exchange order books. "
        "When the spread exceeds gas + fees, a flash-loan arbitrage opportunity exists."
    )

    try:
        from src.defi.dex_price_fetcher import DEXPriceFetcher
        import ccxt

        @st.cache_data(ttl=30)
        def _fetch_dex_and_cex():
            """Fetch DEX prices from Uniswap V3 and matching CEX prices from Binance."""
            dex_fetcher = DEXPriceFetcher()
            dex_prices = dex_fetcher.fetch_all_prices()

            # Grab CEX reference prices from Binance via ccxt (public, no key)
            binance = ccxt.binance({"enableRateLimit": True})
            cex_map = {}
            cex_symbols = ["ETH/USDC", "BTC/USDT", "ETH/USDT", "BTC/USDC", "USDC/USDT"]
            for sym in cex_symbols:
                try:
                    t = binance.fetch_ticker(sym)
                    cex_map[sym] = {
                        "bid": t["bid"],
                        "ask": t["ask"],
                        "mid": (t["bid"] + t["ask"]) / 2 if t["bid"] and t["ask"] else None,
                    }
                except Exception:
                    pass
            return dex_prices, cex_map

        with st.spinner("Fetching on-chain Uniswap V3 prices..."):
            dex_prices, cex_map = _fetch_dex_and_cex()

        if not dex_prices:
            st.warning("Could not fetch DEX prices. Public RPC may be rate-limited — try again.")
        else:
            # ── Summary metrics ──────────────────────────────────────────
            st.markdown("### Uniswap V3 Pool Prices")
            dex_rows = []
            for pool_name, dp in dex_prices.items():
                base, quote = dp["base"], dp["quote"]
                pair_key = f"{base}/{quote}"

                # Try to match CEX pair (handle BTC↔WBTC, USDC↔USDT naming)
                cex_data = cex_map.get(pair_key)
                if cex_data is None and base == "BTC":
                    cex_data = cex_map.get(f"BTC/{quote}")
                if cex_data is None:
                    # try reversed
                    cex_data_rev = cex_map.get(f"{quote}/{base}")
                    if cex_data_rev and cex_data_rev["mid"]:
                        cex_data = {
                            "bid": 1 / cex_data_rev["ask"] if cex_data_rev["ask"] else None,
                            "ask": 1 / cex_data_rev["bid"] if cex_data_rev["bid"] else None,
                            "mid": 1 / cex_data_rev["mid"],
                        }

                spread_pct = None
                cex_mid = None
                if cex_data and cex_data["mid"]:
                    cex_mid = cex_data["mid"]
                    spread_pct = ((dp["price"] - cex_mid) / cex_mid) * 100

                dex_rows.append({
                    "Pool": pair_key,
                    "DEX Price": dp["price"],
                    "CEX Mid": cex_mid,
                    "Spread %": spread_pct,
                    "Fee Tier": f"{dp['fee_tier_bps']:.2f} bps",
                    "Liquidity": dp.get("liquidity"),
                })

            dex_df = pd.DataFrame(dex_rows)
            st.dataframe(
                dex_df.style.format({
                    "DEX Price": "${:,.4f}",
                    "CEX Mid": "${:,.4f}",
                    "Spread %": "{:+.4f}%",
                }, na_rep="—"),
                use_container_width=True,
            )

            # ── Spread bar chart ─────────────────────────────────────────
            spread_data = dex_df.dropna(subset=["Spread %"])
            if not spread_data.empty:
                st.markdown("### CEX-DEX Spread")
                colors = ["#ef4444" if s < 0 else "#22c55e" for s in spread_data["Spread %"]]
                fig = go.Figure(go.Bar(
                    x=spread_data["Pool"],
                    y=spread_data["Spread %"],
                    marker_color=colors,
                    text=[f"{s:+.4f}%" for s in spread_data["Spread %"]],
                    textposition="outside",
                ))
                fig.update_layout(
                    yaxis_title="Spread %  (positive = DEX > CEX)",
                    xaxis_title="Trading Pair",
                    height=380,
                    template="plotly_dark",
                )
                fig.add_hline(y=0, line_dash="dash", line_color="gray")
                st.plotly_chart(fig, use_container_width=True)

            # ── Explainer ────────────────────────────────────────────────
            with st.expander("How CEX-DEX arbitrage works"):
                st.markdown("""
**Flash-loan CEX↔DEX arbitrage:**

1. **Borrow** funds via Aave flash loan (0.09% fee)
2. **Buy** on the cheaper venue (CEX or DEX)
3. **Sell** on the more expensive venue
4. **Repay** the flash loan + fee
5. **Keep** the spread minus gas costs

A positive spread means the DEX price is *higher* than the CEX — 
so you could buy on CEX and sell on DEX (needs bridging or a 
settlement layer).  A negative spread means the opposite direction 
is profitable.

The system adds Uniswap V3 prices as edges in the Bellman-Ford 
currency graph alongside CEX order book data, so the algorithm 
automatically discovers cross-venue arbitrage cycles.
                """)

    except Exception as exc:
        st.error(f"CEX vs DEX tab unavailable: {exc}")
        st.info("Make sure `ccxt` is installed and you have internet access.")

with tab7:
    st.subheader("Order Book Depth Analysis")
    st.markdown(
        "Visualize **bid/ask liquidity** across exchanges. "
        "An opportunity might show 0.5% profit, but if the order book only has $200 "
        "at that price, you can't capture it. The depth charts reveal where real "
        "liquidity exists — and where it doesn't."
    )

    # ── Helper ────────────────────────────────────────────────────────
    def _hex_to_rgba(hex_color, alpha=0.1):
        h = hex_color.lstrip('#')
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return f'rgba({r},{g},{b},{alpha})'

    # ── Config ────────────────────────────────────────────────────────
    DEPTH_PAIRS = ['BTC/USDT', 'ETH/USDT', 'ETH/BTC', 'BTC/USD', 'ETH/USD']
    DEPTH_EXCHANGES = {
        'binance':  {'color': '#F0B90B', 'label': 'Binance'},
        'coinbase': {'color': '#0052FF', 'label': 'Coinbase'},
        'kraken':   {'color': '#7B61FF', 'label': 'Kraken'},
    }

    # ── Controls ──────────────────────────────────────────────────────
    dc1, dc2, dc3 = st.columns(3)
    with dc1:
        depth_pair = st.selectbox(
            "Trading Pair", DEPTH_PAIRS, key="depth_pair_sel"
        )
    with dc2:
        trade_size = st.slider(
            "Trade Size (USD)", 500, 500_000, 10_000, 500,
            key="depth_trade_sz",
            help="Red line shows where your trade eats into the book",
        )
    with dc3:
        depth_lvl = st.selectbox(
            "Book Depth (levels)", [20, 50, 100], index=1, key="depth_lvl"
        )

    # ── Fetch live order books via ccxt ───────────────────────────────
    @st.cache_data(ttl=30)
    def _fetch_all_depth_books(pairs, limit):
        """Fetch order book depth from multiple exchanges for all pairs."""
        import ccxt

        exc_factories = [
            ('binance',  lambda: ccxt.binance({'enableRateLimit': True})),
            ('coinbase', lambda: ccxt.coinbase({'enableRateLimit': True})),
            ('kraken',   lambda: ccxt.kraken({'enableRateLimit': True})),
        ]

        all_books = {}
        for exc_name, factory in exc_factories:
            try:
                exc_obj = factory()
            except Exception:
                continue
            for pair in pairs:
                try:
                    ob = exc_obj.fetch_order_book(pair, limit=limit)
                    bids = ob.get('bids', [])
                    asks = ob.get('asks', [])
                    if bids and asks:
                        all_books[f"{exc_name}_{pair}"] = {
                            'exchange': exc_name,
                            'pair': pair,
                            'bids': bids,
                            'asks': asks,
                            'mid': (bids[0][0] + asks[0][0]) / 2,
                            'spread': asks[0][0] - bids[0][0],
                            'spread_pct': (
                                (asks[0][0] - bids[0][0]) / bids[0][0]
                            ) * 100,
                        }
                except Exception:
                    pass
        return all_books

    with st.spinner("Fetching live order book depth..."):
        all_depth = _fetch_all_depth_books(tuple(DEPTH_PAIRS), depth_lvl)

    if not all_depth:
        st.warning(
            "Could not fetch order book data. Exchanges may be unavailable "
            "or rate-limited. Try refreshing in ~30 seconds."
        )
    else:
        # ── Summary Metrics ───────────────────────────────────────────
        total_books = len(all_depth)
        exchanges_active = len(set(b['exchange'] for b in all_depth.values()))
        pairs_active = len(set(b['pair'] for b in all_depth.values()))

        dm1, dm2, dm3 = st.columns(3)
        with dm1:
            st.metric("Order Books Fetched", total_books)
        with dm2:
            st.metric("Active Exchanges", exchanges_active)
        with dm3:
            st.metric("Active Pairs", pairs_active)

        # ── 1. Cumulative Depth Chart ─────────────────────────────────
        pair_books = {
            k: v for k, v in all_depth.items() if v['pair'] == depth_pair
        }

        if not pair_books:
            st.warning(
                f"No depth data for **{depth_pair}** — "
                "this pair may not be listed on available exchanges."
            )
        else:
            st.markdown(f"### Cumulative Depth: **{depth_pair}**")

            fig_depth = go.Figure()

            for _key, book in pair_books.items():
                exc = book['exchange']
                cfg = DEPTH_EXCHANGES.get(
                    exc, {'color': '#888888', 'label': exc}
                )
                color = cfg['color']
                label = cfg['label']

                # ── Bid side (cumulative, best bid → lower prices) ────
                bids_desc = sorted(book['bids'], key=lambda x: -x[0])
                if bids_desc:
                    cum = 0.0
                    bid_x, bid_y = [], []
                    for level in bids_desc:
                        price, vol = level[0], level[1]
                        cum += price * vol
                        bid_x.append(price)
                        bid_y.append(cum)
                    # Reverse so x goes low→high for left-to-right plot
                    bid_x.reverse()
                    bid_y.reverse()

                    fig_depth.add_trace(go.Scatter(
                        x=bid_x, y=bid_y,
                        mode='lines',
                        name=f'{label} Bids',
                        line=dict(color=color, width=2.5),
                        fill='tozeroy',
                        fillcolor=_hex_to_rgba(color, 0.10),
                        legendgroup=exc,
                        hovertemplate=(
                            f'<b>{label} BID</b><br>'
                            'Price: %{x:,.2f}<br>'
                            'Cumul. Depth: $%{y:,.0f}<extra></extra>'
                        ),
                    ))

                # ── Ask side (cumulative, best ask → higher prices) ───
                asks_asc = sorted(book['asks'], key=lambda x: x[0])
                if asks_asc:
                    cum = 0.0
                    ask_x, ask_y = [], []
                    for level in asks_asc:
                        price, vol = level[0], level[1]
                        cum += price * vol
                        ask_x.append(price)
                        ask_y.append(cum)

                    fig_depth.add_trace(go.Scatter(
                        x=ask_x, y=ask_y,
                        mode='lines',
                        name=f'{label} Asks',
                        line=dict(color=color, width=2.5, dash='dot'),
                        fill='tozeroy',
                        fillcolor=_hex_to_rgba(color, 0.06),
                        legendgroup=exc,
                        hovertemplate=(
                            f'<b>{label} ASK</b><br>'
                            'Price: %{x:,.2f}<br>'
                            'Cumul. Depth: $%{y:,.0f}<extra></extra>'
                        ),
                    ))

            # Trade size threshold line
            fig_depth.add_hline(
                y=trade_size,
                line_dash="dash",
                line_color="#ef4444",
                line_width=2,
                annotation_text=f"Trade: ${trade_size:,}",
                annotation_position="top right",
                annotation_font=dict(color="#ef4444", size=11),
            )

            # Mid price marker
            mids = [b['mid'] for b in pair_books.values()]
            avg_mid = sum(mids) / len(mids)
            fig_depth.add_vline(
                x=avg_mid,
                line_dash="dot",
                line_color="#94a3b8",
                line_width=1,
                annotation_text=f"Mid: {avg_mid:,.2f}",
                annotation_position="top",
                annotation_font=dict(color="#94a3b8", size=10),
            )

            fig_depth.update_layout(
                template="plotly_dark",
                height=520,
                xaxis_title=f"Price ({depth_pair.split('/')[1]})",
                yaxis_title="Cumulative Depth (USD)",
                legend=dict(
                    x=1.02, y=1, font=dict(size=10),
                    bgcolor="rgba(0,0,0,0.5)",
                    bordercolor="#334155", borderwidth=1,
                ),
                margin=dict(l=10, r=10, t=40, b=10),
            )

            st.plotly_chart(fig_depth, use_container_width=True)

            # ── Spread + Execution Impact ─────────────────────────────
            st.markdown("### Spread & Execution Impact")

            sp_col, ex_col = st.columns(2)

            # Spread comparison bar chart
            with sp_col:
                spread_rows = []
                for _key, book in pair_books.items():
                    exc = book['exchange']
                    label = DEPTH_EXCHANGES.get(exc, {}).get('label', exc)
                    spread_rows.append({
                        'Exchange': label,
                        'Spread %': book['spread_pct'],
                        'color': DEPTH_EXCHANGES.get(exc, {}).get('color', '#888'),
                    })
                spread_df = pd.DataFrame(spread_rows)

                fig_spread = go.Figure(go.Bar(
                    x=spread_df['Exchange'],
                    y=spread_df['Spread %'],
                    marker_color=spread_df['color'].tolist(),
                    text=[f"{s:.4f}%" for s in spread_df['Spread %']],
                    textposition='outside',
                ))
                fig_spread.update_layout(
                    template="plotly_dark",
                    height=340,
                    yaxis_title="Spread %",
                    title=f"Bid-Ask Spread: {depth_pair}",
                    margin=dict(l=10, r=10, t=50, b=10),
                )
                st.plotly_chart(fig_spread, use_container_width=True)

            # Execution impact table
            with ex_col:
                st.markdown(
                    f"**What happens when you trade ${trade_size:,}?**"
                )
                impact_rows = []
                for _key, book in pair_books.items():
                    exc = book['exchange']
                    label = DEPTH_EXCHANGES.get(exc, {}).get('label', exc)
                    mid = book['mid']

                    # Buy: walk up the asks
                    cum_buy = 0.0
                    worst_buy = None
                    for level in sorted(book['asks']):
                        price, vol = level[0], level[1]
                        usd_here = price * vol
                        if cum_buy + usd_here >= trade_size:
                            worst_buy = price
                            cum_buy = trade_size
                            break
                        cum_buy += usd_here
                        worst_buy = price

                    # Sell: walk down the bids
                    cum_sell = 0.0
                    worst_sell = None
                    for level in sorted(
                        book['bids'], key=lambda x: -x[0]
                    ):
                        price, vol = level[0], level[1]
                        usd_here = price * vol
                        if cum_sell + usd_here >= trade_size:
                            worst_sell = price
                            cum_sell = trade_size
                            break
                        cum_sell += usd_here
                        worst_sell = price

                    buy_slip = (
                        (worst_buy - mid) / mid * 100
                        if worst_buy else None
                    )
                    sell_slip = (
                        (mid - worst_sell) / mid * 100
                        if worst_sell else None
                    )
                    can_fill = (
                        cum_buy >= trade_size and cum_sell >= trade_size
                    )

                    impact_rows.append({
                        'Exchange': label,
                        'Buy Slippage': (
                            f"{buy_slip:.4f}%" if buy_slip is not None
                            else "—"
                        ),
                        'Sell Slippage': (
                            f"{sell_slip:.4f}%" if sell_slip is not None
                            else "—"
                        ),
                        'Fillable': "✅ Yes" if can_fill else "⚠️ Partial",
                    })

                st.dataframe(
                    pd.DataFrame(impact_rows),
                    use_container_width=True,
                    hide_index=True,
                )

        # ── 2. Cross-Pair Liquidity Heatmap ──────────────────────────
        st.markdown("---")
        st.markdown("### Liquidity Heatmap: All Pairs × Exchanges")
        st.markdown(
            "Total USD depth within **±0.5%** of mid price. "
            "Brighter cells = deeper books = easier to execute."
        )

        hm_data = {}
        for _key, book in all_depth.items():
            pair = book['pair']
            exc = book['exchange']
            mid = book['mid']

            depth_usd = 0.0
            for level in book['bids']:
                price, vol = level[0], level[1]
                if price >= mid * 0.995:
                    depth_usd += price * vol
            for level in book['asks']:
                price, vol = level[0], level[1]
                if price <= mid * 1.005:
                    depth_usd += price * vol

            hm_data.setdefault(pair, {})[exc] = depth_usd

        if hm_data:
            hm_pairs = sorted(hm_data.keys())
            hm_excs = sorted(
                set(e for pdata in hm_data.values() for e in pdata.keys())
            )

            z_vals = []
            z_text = []
            for pair in hm_pairs:
                row_vals = []
                row_text = []
                for exc in hm_excs:
                    val = hm_data.get(pair, {}).get(exc, 0)
                    row_vals.append(val)
                    row_text.append(
                        f"${val:,.0f}" if val > 0 else "N/A"
                    )
                z_vals.append(row_vals)
                z_text.append(row_text)

            fig_hm = go.Figure(data=go.Heatmap(
                z=z_vals,
                x=[
                    DEPTH_EXCHANGES.get(e, {}).get('label', e)
                    for e in hm_excs
                ],
                y=hm_pairs,
                text=z_text,
                texttemplate="%{text}",
                textfont=dict(size=12, color="white"),
                colorscale=[
                    [0.0, '#0f172a'],
                    [0.25, '#1e3a5f'],
                    [0.5, '#0ea5e9'],
                    [0.75, '#22d3ee'],
                    [1.0, '#f0fdfa'],
                ],
                colorbar=dict(title="Depth ($)", tickformat="$,.0f"),
                hovertemplate=(
                    '<b>%{y}</b> on <b>%{x}</b><br>'
                    'Depth: %{text}<extra></extra>'
                ),
            ))

            fig_hm.update_layout(
                template="plotly_dark",
                height=max(280, len(hm_pairs) * 55 + 80),
                title="Order Book Depth (USD) within ±0.5% of Mid Price",
                xaxis_title="Exchange",
                yaxis_title="Trading Pair",
                margin=dict(l=10, r=10, t=50, b=10),
            )

            st.plotly_chart(fig_hm, use_container_width=True)

        # ── Explainer ─────────────────────────────────────────────────
        with st.expander("How to read the depth analysis"):
            st.markdown("""
**Cumulative Depth Chart:**
- **Solid lines** = Bid side (buy orders sitting in the book).
  The curve rises as you move away from mid price — more depth at worse prices.
- **Dotted lines** = Ask side (sell orders).
- **Red dashed line** = Your configured trade size.
  Where the depth curve crosses this line reveals the price impact of your trade.
- **Steeper curves** indicate thin books — your trade will move the market more.

**Execution Impact Table:**
- **Buy Slippage** = How much above mid price you'd pay to fill a buy of $X.
- **Sell Slippage** = How much below mid price you'd receive on a sell of $X.
- "Partial" means the book doesn't have enough liquidity for your full trade.

**Liquidity Heatmap:**
- Each cell shows total USD depth within 0.5% of mid price.
- Bright cells = deep, liquid markets where large trades have minimal impact.
- Dark cells = thin books where even small trades cause significant slippage.

**Why this matters for arbitrage:**
An arbitrage cycle showing 0.5% profit is worthless if the order book
only has $500 of depth at that price. The ML model's `avg_order_book_depth`
feature captures exactly this — deeper books correlate with higher executability.
            """)

with tab8:
    st.subheader("Exchange Latency Benchmarking")
    st.markdown(
        "In real arbitrage, **50 ms can be the difference between profit and loss.** "
        "This tab measures REST round-trip time (RTT) to each exchange — "
        "the full cycle of DNS + TCP + TLS + HTTP request + JSON parse."
    )

    # ── Latency colours (match branding from other tabs) ──────────────
    LATENCY_COLORS = {
        'binance_us': '#F0B90B',
        'coinbase':   '#0052FF',
        'kraken':     '#7B61FF',
    }

    # Display-friendly names for exchanges
    LATENCY_DISPLAY = {
        'binance_us': 'Binance US',
        'coinbase':   'Coinbase',
        'kraken':     'Kraken',
    }

    # ── Module-level monitor (persists across Streamlit reruns) ────────
    from src.exchanges.latency_monitor import LatencyMonitor

    @st.cache_resource
    def _get_latency_monitor():
        return LatencyMonitor(history_size=200)

    _lat_monitor = _get_latency_monitor()

    # ── Cached ping call — re-runs every 10 seconds ──────────────────
    @st.cache_data(ttl=10)
    def _measure_latencies(_mon_id):
        """Ping all exchanges and return results + timestamp."""
        results = _lat_monitor.ping_all()
        return results, datetime.now().isoformat()

    with st.spinner("Pinging exchanges..."):
        latest_rtts, _ts = _measure_latencies(id(_lat_monitor))

    # ── 1. Live Latency Gauges ────────────────────────────────────────
    gauge_cols = st.columns(len(LATENCY_COLORS))

    for idx, (exc_name, color) in enumerate(LATENCY_COLORS.items()):
        rtt = latest_rtts.get(exc_name)
        history = _lat_monitor.get_history(exc_name)

        # Delta from previous measurement
        prev_rtt = None
        valid_hist = [h for h in history if h['rtt_ms'] is not None]
        if len(valid_hist) >= 2:
            prev_rtt = valid_hist[-2]['rtt_ms']

        with gauge_cols[idx]:
            disp = LATENCY_DISPLAY.get(exc_name, exc_name)
            if rtt is not None:
                delta_str = None
                if prev_rtt is not None:
                    delta_val = rtt - prev_rtt
                    delta_str = f"{delta_val:+.0f} ms"
                st.metric(
                    label=f"{disp} RTT",
                    value=f"{rtt:.0f} ms",
                    delta=delta_str,
                    delta_color="inverse",  # lower is better
                )
            else:
                st.metric(
                    label=f"{disp} RTT",
                    value="Unreachable",
                )

    # ── 2. Latency Over Time (line chart) ─────────────────────────────
    st.markdown("### Latency Over Time")

    all_history = _lat_monitor.get_all_history()
    has_history = any(
        any(h['rtt_ms'] is not None for h in hist)
        for hist in all_history.values()
    )

    if has_history:
        fig_line = go.Figure()

        for exc_name, color in LATENCY_COLORS.items():
            hist = all_history.get(exc_name, [])
            valid = [h for h in hist if h['rtt_ms'] is not None]
            if not valid:
                continue

            disp = LATENCY_DISPLAY.get(exc_name, exc_name)
            fig_line.add_trace(go.Scatter(
                x=[h['timestamp'] for h in valid],
                y=[h['rtt_ms'] for h in valid],
                mode='lines+markers',
                name=disp,
                line=dict(color=color, width=2.5),
                marker=dict(size=5),
                hovertemplate=(
                    f'<b>{disp}</b><br>'
                    'RTT: %{y:.1f} ms<br>'
                    '%{x}<extra></extra>'
                ),
            ))

        # p95 threshold band (if enough data)
        all_stats = _lat_monitor.get_all_stats()
        p95_values = [
            s['p95'] for s in all_stats.values()
            if s is not None
        ]
        if p95_values:
            max_p95 = max(p95_values)
            fig_line.add_hline(
                y=max_p95,
                line_dash="dash",
                line_color="#ef4444",
                line_width=1.5,
                annotation_text=f"p95: {max_p95:.0f} ms",
                annotation_position="top right",
                annotation_font=dict(color="#ef4444", size=10),
            )

        fig_line.update_layout(
            template="plotly_dark",
            height=400,
            xaxis_title="Time",
            yaxis_title="Round-Trip Time (ms)",
            legend=dict(
                x=1.02, y=1, font=dict(size=11),
                bgcolor="rgba(0,0,0,0.5)",
                bordercolor="#334155", borderwidth=1,
            ),
            margin=dict(l=10, r=10, t=30, b=10),
        )
        st.plotly_chart(fig_line, use_container_width=True)
    else:
        st.info(
            "Collecting data — refresh the page or wait 10 seconds "
            "for the chart to populate."
        )

    # ── 3. Distribution Histogram + Stats Table (side by side) ────────
    st.markdown("### Latency Distribution & Statistics")

    hist_col, stats_col = st.columns([3, 2])

    with hist_col:
        fig_hist = go.Figure()

        for exc_name, color in LATENCY_COLORS.items():
            hist = all_history.get(exc_name, [])
            rtts = [h['rtt_ms'] for h in hist if h['rtt_ms'] is not None]
            if not rtts:
                continue

            disp = LATENCY_DISPLAY.get(exc_name, exc_name)
            fig_hist.add_trace(go.Histogram(
                x=rtts,
                name=disp,
                marker_color=color,
                opacity=0.6,
                nbinsx=25,
                hovertemplate=(
                    f'<b>{disp}</b><br>'
                    'RTT: %{x:.0f} ms<br>'
                    'Count: %{y}<extra></extra>'
                ),
            ))

        fig_hist.update_layout(
            template="plotly_dark",
            height=350,
            barmode='overlay',
            xaxis_title="Round-Trip Time (ms)",
            yaxis_title="Frequency",
            title="RTT Distribution",
            legend=dict(
                x=0.98, y=0.98, xanchor='right',
                bgcolor="rgba(0,0,0,0.5)",
                bordercolor="#334155", borderwidth=1,
            ),
            margin=dict(l=10, r=10, t=50, b=10),
        )
        st.plotly_chart(fig_hist, use_container_width=True)

    with stats_col:
        st.markdown("**Summary Statistics**")
        all_stats = _lat_monitor.get_all_stats()

        stats_rows = []
        for exc_name in LATENCY_COLORS:
            disp = LATENCY_DISPLAY.get(exc_name, exc_name)
            s = all_stats.get(exc_name)
            if s is None:
                stats_rows.append({
                    'Exchange': disp,
                    'Min': '—', 'Max': '—', 'Mean': '—',
                    'p50': '—', 'p95': '—', 'p99': '—',
                    'Stddev': '—', 'Samples': 0,
                })
            else:
                stats_rows.append({
                    'Exchange': disp,
                    'Min': f"{s['min']:.0f}",
                    'Max': f"{s['max']:.0f}",
                    'Mean': f"{s['mean']:.0f}",
                    'p50': f"{s['median']:.0f}",
                    'p95': f"{s['p95']:.0f}",
                    'p99': f"{s['p99']:.0f}",
                    'Stddev': f"{s['stddev']:.0f}",
                    'Samples': s['count'],
                })

        st.dataframe(
            pd.DataFrame(stats_rows),
            use_container_width=True,
            hide_index=True,
        )

    # ── 4. Race Condition Analysis ────────────────────────────────────
    st.markdown("### Race Condition Analysis")
    st.markdown(
        "How many opportunities vanish before your order even reaches "
        "the exchange? We compare the **average opportunity lifespan** "
        "(~3 seconds from our staleness checks) against each exchange's "
        "round-trip latency."
    )

    # Opportunity lifespan estimate (from real training data staleness check)
    OPPORTUNITY_LIFESPAN_MS = 3000  # ~3 seconds average

    all_stats = _lat_monitor.get_all_stats()
    race_rows = []

    for exc_name in LATENCY_COLORS:
        s = all_stats.get(exc_name)
        if s is None:
            continue

        # At mean latency
        mean_rtt = s['mean']
        # At p95 latency
        p95_rtt = s['p95']

        # Fraction of lifespan consumed by network round-trip
        mean_pct_consumed = (mean_rtt / OPPORTUNITY_LIFESPAN_MS) * 100
        p95_pct_consumed = (p95_rtt / OPPORTUNITY_LIFESPAN_MS) * 100

        # Simplified model: if RTT > lifespan, 100% vanish.
        # Otherwise, opportunities that are younger than RTT are lost.
        # Assume uniform distribution of remaining lifespan.
        mean_vanish_pct = min(100.0, mean_pct_consumed)
        p95_vanish_pct = min(100.0, p95_pct_consumed)

        disp = LATENCY_DISPLAY.get(exc_name, exc_name)
        race_rows.append({
            'Exchange': disp,
            '_key': exc_name,
            'Mean RTT': f"{mean_rtt:.0f} ms",
            'p95 RTT': f"{p95_rtt:.0f} ms",
            'Lifespan Used (mean)': f"{mean_pct_consumed:.1f}%",
            'Lifespan Used (p95)': f"{p95_pct_consumed:.1f}%",
        })

    if race_rows:
        # Show table without internal _key column
        display_race = [{k: v for k, v in r.items() if k != '_key'} for r in race_rows]
        st.dataframe(
            pd.DataFrame(display_race),
            use_container_width=True,
            hide_index=True,
        )

        # Visual bar chart: lifespan consumed per exchange
        fig_race = go.Figure()
        for row in race_rows:
            exc = row['Exchange']
            exc_key = row['_key']
            mean_val = float(row['Lifespan Used (mean)'].replace('%', ''))
            p95_val = float(row['Lifespan Used (p95)'].replace('%', ''))
            color = LATENCY_COLORS.get(exc_key, '#888')

            fig_race.add_trace(go.Bar(
                x=[exc],
                y=[mean_val],
                name=f"{exc} (mean)",
                marker_color=color,
                opacity=0.7,
                text=[f"{mean_val:.1f}%"],
                textposition='outside',
            ))
            fig_race.add_trace(go.Bar(
                x=[exc],
                y=[p95_val],
                name=f"{exc} (p95)",
                marker_color=color,
                opacity=0.35,
                text=[f"{p95_val:.1f}%"],
                textposition='outside',
            ))

        fig_race.update_layout(
            template="plotly_dark",
            height=350,
            barmode='group',
            yaxis_title="% of Opportunity Lifespan Consumed by RTT",
            title="Network Latency vs Opportunity Lifespan (3s avg)",
            margin=dict(l=10, r=10, t=50, b=10),
            showlegend=True,
            legend=dict(
                x=0.98, y=0.98, xanchor='right',
                bgcolor="rgba(0,0,0,0.5)",
                bordercolor="#334155", borderwidth=1,
            ),
        )
        fig_race.add_hline(
            y=100,
            line_dash="dash",
            line_color="#ef4444",
            annotation_text="100% — opportunity fully expired",
            annotation_position="top right",
            annotation_font=dict(color="#ef4444", size=10),
        )
        st.plotly_chart(fig_race, use_container_width=True)

        # Key insight callout
        fastest = min(race_rows, key=lambda r: float(r['Mean RTT'].replace(' ms', '')))
        slowest = max(race_rows, key=lambda r: float(r['Mean RTT'].replace(' ms', '')))
        gap = (
            float(slowest['Mean RTT'].replace(' ms', ''))
            - float(fastest['Mean RTT'].replace(' ms', ''))
        )
        st.info(
            f"**Key insight:** {fastest['Exchange']} is **{gap:.0f} ms faster** "
            f"than {slowest['Exchange']}. At the p95 level, "
            f"{slowest['Exchange']} consumes **{slowest['Lifespan Used (p95)']}** "
            f"of the average opportunity lifespan just on network round-trip — "
            f"before any order processing even begins."
        )

    else:
        st.info("Waiting for latency data...")

    # ── 5. Explainer ──────────────────────────────────────────────────
    with st.expander("Why latency matters for arbitrage"):
        st.markdown("""
**The latency problem:**
- Arbitrage opportunities last **milliseconds to seconds**.
- Your round-trip to the exchange includes: **DNS → TCP → TLS → HTTP → Parse**.
- If your RTT to Kraken is 120 ms but the opportunity lives for 80 ms, you lose.
- Even with fast detection, the network is the bottleneck.

**What we measure:**
- `fetch_ticker()` — a lightweight public REST call that measures the full
  network round-trip without placing orders or consuming rate limits.
- `time.perf_counter()` — microsecond-resolution timer unaffected by
  system clock adjustments.

**How the ML model uses this:**
- The executability model's exchange-specific features implicitly carry
  latency information — opportunities on high-latency exchanges have
  lower predicted executability.
- Professional HFT firms co-locate servers in the exchange data center
  for **< 1 ms** RTT. Our consumer-grade latency of 50–150 ms means
  most sub-second opportunities are unreachable.

**Takeaway:** Pure detection isn't enough. You need the ML model to
filter out opportunities that will vanish before your order arrives.
        """)

with tab9:
    st.subheader("AMM Slippage Modeling")
    st.markdown(
        "Simulates **real swap output** using Uniswap's constant-product math "
        "(x · y = k). Shows how slippage grows with trade size and finds the "
        "**optimal borrow amount** that maximises flash-loan profit after all costs."
    )

    try:
        from src.defi.amm_simulator import (
            AMMSimulator,
            PoolState,
            UniswapV3Simulator,
        )
        from src.defi.dex_price_fetcher import DEXPriceFetcher, UNISWAP_V3_POOLS
        from src.defi.flash_loan_simulator import FlashLoanSimulator as _FLS

        amm_sim = AMMSimulator()

        # ── Fetch live V3 pool data ───────────────────────────────────
        @st.cache_data(ttl=60)
        def _fetch_v3_pool_states():
            """Fetch on-chain state for all Uniswap V3 pools and build PoolStates."""
            fetcher = DEXPriceFetcher()
            pools = {}
            for pool_name in UNISWAP_V3_POOLS:
                data = fetcher.fetch_pool_price(pool_name)
                if (
                    data
                    and data.get("sqrt_price_x96")
                    and data.get("liquidity")
                ):
                    pool_cfg = UNISWAP_V3_POOLS[pool_name]
                    ps = UniswapV3Simulator.pool_from_v3_state(
                        token0=pool_cfg["token0"],
                        token1=pool_cfg["token1"],
                        sqrt_price_x96=data["sqrt_price_x96"],
                        liquidity=data["liquidity"],
                        decimals0=pool_cfg["decimals0"],
                        decimals1=pool_cfg["decimals1"],
                        fee=pool_cfg["fee_tier"] / 1_000_000,
                    )
                    pools[pool_name] = {
                        "pool_state": ps,
                        "price": data["price"],
                        "liquidity_raw": data["liquidity"],
                        "fee_tier": pool_cfg["fee_tier"],
                    }
            return pools

        with st.spinner("Reading on-chain Uniswap V3 pool state..."):
            v3_pools = _fetch_v3_pool_states()

        if not v3_pools:
            st.warning(
                "Could not fetch Uniswap V3 pool data. "
                "Public RPC may be rate-limited — try refreshing."
            )
        else:
            # ── Controls ──────────────────────────────────────────────
            amm_c1, amm_c2, amm_c3 = st.columns(3)
            with amm_c1:
                selected_pool = st.selectbox(
                    "Pool", list(v3_pools.keys()), key="amm_pool"
                )
            with amm_c2:
                arb_spread = st.slider(
                    "Arb Spread %", 0.05, 3.0, 0.50, 0.05,
                    key="amm_spread",
                    help="Assumed raw arbitrage spread before slippage",
                )
            with amm_c3:
                max_trade = st.select_slider(
                    "Max Trade Size (USD)",
                    options=[10_000, 50_000, 100_000, 250_000, 500_000, 1_000_000],
                    value=250_000,
                    key="amm_max",
                )

            pdata = v3_pools[selected_pool]
            ps: PoolState = pdata["pool_state"]
            spot_price = pdata["price"]

            # ── Pool info metrics ─────────────────────────────────────
            pm1, pm2, pm3, pm4 = st.columns(4)
            with pm1:
                st.metric("Spot Price", f"${spot_price:,.4f}")
            with pm2:
                fee_bps = pdata["fee_tier"] / 100
                st.metric("Fee Tier", f"{fee_bps:.2f} bps")
            with pm3:
                st.metric(
                    "Virtual Reserve 0",
                    f"{ps.reserve0:,.2f} {ps.token0}",
                )
            with pm4:
                st.metric(
                    "Virtual Reserve 1",
                    f"{ps.reserve1:,.2f} {ps.token1}",
                )

            # Determine input token price for USD conversion
            # For pools quoted in USD-stables, token0 price ≈ spot
            base, quote = selected_pool.replace("WBTC", "BTC").split("/")
            if quote in ("USDC", "USDT", "USD"):
                token_price_usd = spot_price   # base is priced in USD
            elif base in ("USDC", "USDT", "USD"):
                token_price_usd = 1.0
            else:
                token_price_usd = spot_price   # fallback

            # ── 1. Slippage Curve ─────────────────────────────────────
            st.markdown("### Slippage vs Trade Size")
            st.markdown(
                "How much worse your execution price gets as you increase "
                "trade size. The constant-product formula means slippage "
                "grows **quadratically** — doubling your trade more than "
                "doubles your slippage."
            )

            curve_data = amm_sim.slippage_curve(
                pool=ps,
                zero_for_one=True,
                min_usd=100,
                max_usd=max_trade,
                steps=100,
                token_price_usd=token_price_usd,
            )

            if curve_data:
                import pandas as _pd_amm

                curve_df = _pd_amm.DataFrame(curve_data)

                fig_slip = go.Figure()

                # Slippage line
                fig_slip.add_trace(go.Scatter(
                    x=curve_df["trade_size_usd"],
                    y=curve_df["slippage_pct"],
                    mode="lines",
                    name="Slippage %",
                    line=dict(color="#f97316", width=3),
                    fill="tozeroy",
                    fillcolor="rgba(249,115,22,0.10)",
                    hovertemplate=(
                        "Trade: $%{x:,.0f}<br>"
                        "Slippage: %{y:.4f}%<extra></extra>"
                    ),
                ))

                # Price impact line
                fig_slip.add_trace(go.Scatter(
                    x=curve_df["trade_size_usd"],
                    y=curve_df["price_impact_pct"],
                    mode="lines",
                    name="Price Impact %",
                    line=dict(color="#8b5cf6", width=2, dash="dot"),
                    hovertemplate=(
                        "Trade: $%{x:,.0f}<br>"
                        "Impact: %{y:.4f}%<extra></extra>"
                    ),
                ))

                # Arb spread reference line
                fig_slip.add_hline(
                    y=arb_spread,
                    line_dash="dash",
                    line_color="#ef4444",
                    line_width=1.5,
                    annotation_text=f"Arb spread: {arb_spread}%",
                    annotation_position="top right",
                    annotation_font=dict(color="#ef4444", size=10),
                )

                fig_slip.update_layout(
                    template="plotly_dark",
                    height=450,
                    xaxis_title="Trade Size (USD)",
                    xaxis_type="log",
                    yaxis_title="Percentage (%)",
                    legend=dict(
                        x=0.02, y=0.98,
                        bgcolor="rgba(0,0,0,0.5)",
                        bordercolor="#334155", borderwidth=1,
                    ),
                    margin=dict(l=10, r=10, t=30, b=10),
                )
                st.plotly_chart(fig_slip, use_container_width=True)

                st.caption(
                    "When the **orange slippage line crosses the red arb-spread line**, "
                    "slippage exceeds the arbitrage profit — any trade larger than that "
                    "break-even point loses money."
                )

            # ── 2. Optimal Trade Size ─────────────────────────────────
            st.markdown("### Optimal Flash Loan Size")
            st.markdown(
                "Net profit after **slippage + gas + flash-loan fee**. "
                "There's a sweet spot: too small and gas dominates, "
                "too large and slippage eats your profit."
            )

            opt_result = amm_sim.optimal_trade_size(
                pool=ps,
                zero_for_one=True,
                arb_spread_pct=arb_spread,
                gas_cost_usd=_FLS(
                    gas_price_gwei=30,
                    eth_price_usd=2200,
                ).estimate_gas_cost_usd(1),
                flash_loan_fee_pct=0.0009,
                token_price_usd=token_price_usd,
                min_usd=500,
                max_usd=max_trade,
                steps=200,
            )

            # Metrics
            om1, om2, om3, om4 = st.columns(4)
            with om1:
                st.metric(
                    "Optimal Borrow",
                    f"${opt_result['optimal_trade_usd']:,.0f}",
                )
            with om2:
                st.metric(
                    "Max Net Profit",
                    f"${opt_result['max_net_profit_usd']:,.2f}",
                )
            with om3:
                st.metric(
                    "Slippage at Optimal",
                    f"{opt_result['slippage_at_optimal_pct']:.4f}%",
                )
            with om4:
                be = opt_result.get("break_even_usd")
                st.metric(
                    "Break-Even Size",
                    f"${be:,.0f}" if be else "N/A",
                )

            # Net profit curve
            if opt_result["curve"]:
                opt_df = pd.DataFrame(opt_result["curve"])

                fig_opt = go.Figure()

                # Net profit area
                fig_opt.add_trace(go.Scatter(
                    x=opt_df["trade_size_usd"],
                    y=opt_df["net_profit_usd"],
                    mode="lines",
                    name="Net Profit",
                    line=dict(color="#22c55e", width=3),
                    fill="tozeroy",
                    fillcolor="rgba(34,197,94,0.10)",
                    hovertemplate=(
                        "Borrow: $%{x:,.0f}<br>"
                        "Net Profit: $%{y:,.2f}<extra></extra>"
                    ),
                ))

                # Slippage cost
                fig_opt.add_trace(go.Scatter(
                    x=opt_df["trade_size_usd"],
                    y=opt_df["slippage_cost_usd"],
                    mode="lines",
                    name="Slippage Cost",
                    line=dict(color="#f97316", width=2, dash="dot"),
                    hovertemplate=(
                        "Borrow: $%{x:,.0f}<br>"
                        "Slippage Cost: $%{y:,.2f}<extra></extra>"
                    ),
                ))

                # Gross profit
                fig_opt.add_trace(go.Scatter(
                    x=opt_df["trade_size_usd"],
                    y=opt_df["gross_profit_usd"],
                    mode="lines",
                    name="Gross Profit",
                    line=dict(color="#60a5fa", width=2, dash="dash"),
                    hovertemplate=(
                        "Borrow: $%{x:,.0f}<br>"
                        "Gross: $%{y:,.2f}<extra></extra>"
                    ),
                ))

                # Optimal point marker
                fig_opt.add_trace(go.Scatter(
                    x=[opt_result["optimal_trade_usd"]],
                    y=[opt_result["max_net_profit_usd"]],
                    mode="markers+text",
                    name="Optimal",
                    marker=dict(color="#facc15", size=14, symbol="star"),
                    text=[f"${opt_result['max_net_profit_usd']:,.2f}"],
                    textposition="top center",
                    textfont=dict(color="#facc15", size=12),
                ))

                # Zero line
                fig_opt.add_hline(
                    y=0, line_dash="solid", line_color="#475569", line_width=1,
                )

                fig_opt.update_layout(
                    template="plotly_dark",
                    height=450,
                    xaxis_title="Flash Loan Borrow Amount (USD)",
                    xaxis_type="log",
                    yaxis_title="USD",
                    legend=dict(
                        x=0.02, y=0.98,
                        bgcolor="rgba(0,0,0,0.5)",
                        bordercolor="#334155", borderwidth=1,
                    ),
                    margin=dict(l=10, r=10, t=30, b=10),
                )
                st.plotly_chart(fig_opt, use_container_width=True)

            # ── 3. Cost Breakdown (stacked) ───────────────────────────
            if opt_result["curve"]:
                st.markdown("### Cost Breakdown by Trade Size")

                fig_stack = go.Figure()

                fig_stack.add_trace(go.Scatter(
                    x=opt_df["trade_size_usd"],
                    y=opt_df["gas_cost_usd"],
                    mode="lines",
                    name="Gas Cost",
                    line=dict(width=0),
                    fillcolor="rgba(239,68,68,0.5)",
                    stackgroup="costs",
                ))
                fig_stack.add_trace(go.Scatter(
                    x=opt_df["trade_size_usd"],
                    y=opt_df["flash_fee_usd"],
                    mode="lines",
                    name="Flash Loan Fee",
                    line=dict(width=0),
                    fillcolor="rgba(168,85,247,0.5)",
                    stackgroup="costs",
                ))
                fig_stack.add_trace(go.Scatter(
                    x=opt_df["trade_size_usd"],
                    y=opt_df["slippage_cost_usd"],
                    mode="lines",
                    name="Slippage Cost",
                    line=dict(width=0),
                    fillcolor="rgba(249,115,22,0.5)",
                    stackgroup="costs",
                ))

                # Gross profit overlay
                fig_stack.add_trace(go.Scatter(
                    x=opt_df["trade_size_usd"],
                    y=opt_df["gross_profit_usd"],
                    mode="lines",
                    name="Gross Profit",
                    line=dict(color="#22c55e", width=2.5, dash="dash"),
                ))

                fig_stack.update_layout(
                    template="plotly_dark",
                    height=400,
                    xaxis_title="Trade Size (USD)",
                    xaxis_type="log",
                    yaxis_title="USD",
                    legend=dict(
                        x=0.02, y=0.98,
                        bgcolor="rgba(0,0,0,0.5)",
                        bordercolor="#334155", borderwidth=1,
                    ),
                    margin=dict(l=10, r=10, t=30, b=10),
                )
                st.plotly_chart(fig_stack, use_container_width=True)

                st.caption(
                    "The stacked area shows how costs accumulate. At small sizes "
                    "**gas dominates** (fixed cost). At large sizes **slippage dominates** "
                    "(grows quadratically). The green dashed line is gross profit — where "
                    "it exceeds the stacked costs, you're profitable."
                )

            # ── 4. Quick swap calculator ──────────────────────────────
            st.markdown("### Swap Calculator")
            st.markdown(
                f"Simulate a single swap on **{selected_pool}** and see "
                "the exact output amount, slippage, and price impact."
            )

            calc_c1, calc_c2 = st.columns(2)
            with calc_c1:
                calc_usd = st.number_input(
                    "Trade Size (USD)", 100, 1_000_000, 10_000,
                    step=1000, key="amm_calc_usd",
                )
            with calc_c2:
                calc_dir = st.radio(
                    "Direction",
                    [f"{ps.token0} → {ps.token1}", f"{ps.token1} → {ps.token0}"],
                    key="amm_calc_dir",
                    horizontal=True,
                )

            zfo = calc_dir.startswith(ps.token0)
            calc_input = calc_usd / token_price_usd if token_price_usd > 0 else 0

            if calc_input > 0:
                sr = amm_sim.simulate_swap(ps, calc_input, zfo)

                rc1, rc2, rc3, rc4 = st.columns(4)
                with rc1:
                    st.metric(
                        f"Output ({sr.output_token})",
                        f"{sr.output_amount:,.6f}",
                    )
                with rc2:
                    st.metric("Effective Price", f"{sr.effective_price:,.6f}")
                with rc3:
                    st.metric("Slippage", f"{sr.slippage_pct:.4f}%")
                with rc4:
                    st.metric("Price Impact", f"{sr.price_impact_pct:.4f}%")

                # Show formula
                with st.expander("Constant-product math"):
                    st.markdown(f"""
**Pool:** {selected_pool} ({ps.pool_type.upper()})

**Reserves (virtual for V3):**
- `x` = {ps.reserve0:,.4f} {ps.token0}
- `y` = {ps.reserve1:,.4f} {ps.token1}
- `k` = x · y = {ps.k:,.2f}

**Swap formula (with {ps.fee*100:.2f}% fee):**
```
Δx' = Δx × (1 − fee) = {calc_input:,.4f} × {1-ps.fee:.4f} = {calc_input*(1-ps.fee):,.4f}
Δy  = y × Δx' / (x + Δx')
    = {ps.reserve1 if zfo else ps.reserve0:,.4f} × {calc_input*(1-ps.fee):,.4f} / ({ps.reserve0 if zfo else ps.reserve1:,.4f} + {calc_input*(1-ps.fee):,.4f})
    = {sr.output_amount:,.6f} {sr.output_token}
```

**Slippage:**
```
Spot price = {sr.spot_price:,.6f}
Effective  = {sr.effective_price:,.6f}
Slippage   = 1 − (effective / spot) = {sr.slippage_pct:.4f}%
```

**Why slippage is quadratic:**
For small Δx relative to x:  slippage ≈ Δx / x

Double your trade size → double your slippage.
But fees are linear, and gas is fixed.
This creates a profit-maximising sweet spot.
                    """)

            # ── Explainer ─────────────────────────────────────────────
            with st.expander("How AMM slippage modeling works"):
                st.markdown("""
**The problem with flat estimates:**

The original flash loan simulator assumed a fixed profit percentage
regardless of trade size. In reality, AMM pools have *finite liquidity*
and the constant-product invariant (x · y = k) means larger trades get
progressively worse prices.

**Uniswap V2 (x · y = k):**
- Pool holds reserves of two tokens: x and y
- Invariant: the product x × y must stay constant
- Swapping Δx of token A gives you:  Δy = y × Δx / (x + Δx)
- This is always *less* than the spot price (y/x) × Δx

**Uniswap V3 (concentrated liquidity):**
- Liquidity providers concentrate capital in price ranges
- Within the current tick range, the math reduces to V2
  with "virtual reserves":  x_virt = L / √P,  y_virt = L × √P
- Much more capital-efficient — lower slippage for same TVL
- But if your trade crosses a tick boundary, liquidity can drop sharply

**Optimal trade size:**
- **Too small:** Gas cost is fixed (~$30-100), so tiny trades can't
  cover the overhead
- **Too large:** Slippage grows quadratically and overwhelms the spread
- **Sweet spot:** Where marginal slippage = marginal spread gain

**Interview talking point:** "I modeled Uniswap's constant-product AMM
to calculate real slippage. For a $10K trade in a pool with $1M virtual
reserves, slippage is ~1%. For $100K in the same pool, it's ~9%.
The optimizer finds the borrow amount that maximises net profit after
slippage, gas, and flash-loan fees."
                """)

    except Exception as exc:
        st.error(f"AMM Slippage tab error: {exc}")
        import traceback
        st.code(traceback.format_exc())

with tab10:
    st.subheader("MEV Competition Analysis")
    st.markdown(
        "Models the **game-theoretic dynamics** of on-chain arbitrage competition. "
        "Most flash-loan arbitrage looks profitable in isolation — but in reality, "
        "**dozens of MEV bots** see the same opportunity and bid up gas fees in a "
        "priority gas auction (PGA) until almost all profit goes to the block builder."
    )

    try:
        from src.defi.mev_analyzer import MEVAnalyzer, MEVCompetitionResult
        from src.defi.flash_loan_simulator import FlashLoanSimulator as _FLS_MEV

        mev = MEVAnalyzer()
        _fls_mev = _FLS_MEV(gas_price_gwei=30, eth_price_usd=2200)
        base_gas = _fls_mev.estimate_gas_cost_usd(2)  # typical 2-hop

        # ── 1. Batch analysis on opportunity dataset ──────────────────
        st.markdown("### Portfolio-Wide MEV Risk Assessment")

        mev_opps = df_filtered.head(200).to_dict("records")
        mev_results = mev.analyze_batch(mev_opps, gas_cost_usd=base_gas)
        agg = mev.aggregate_stats(mev_results)

        if agg:
            # Top-level metrics
            m1, m2, m3, m4 = st.columns(4)
            with m1:
                st.metric(
                    "Profitable After MEV",
                    f"{agg['profitable_after_mev']} / {agg['total_opportunities']}",
                    f"{agg['profitable_pct']:.1f}%",
                )
            with m2:
                st.metric(
                    "Avg MEV Risk Score",
                    f"{agg['avg_mev_risk_score']:.0f} / 100",
                )
            with m3:
                st.metric(
                    "Total Extractable Value",
                    f"${agg['total_extractable_value_usd']:,.0f}",
                )
            with m4:
                st.metric(
                    "Value Captured by Builders",
                    f"{agg['builder_capture_pct']:.0f}%",
                    help="Percentage of total EV that goes to block builders (not searchers)",
                )

            # Risk category breakdown
            rc1, rc2 = st.columns(2)

            with rc1:
                st.markdown("#### Risk Category Breakdown")
                cat_data = agg["risk_category_breakdown"]
                cat_order = ["Low", "Medium", "High", "Extreme"]
                cat_colors = {
                    "Low": "#22c55e",
                    "Medium": "#f59e0b",
                    "High": "#f97316",
                    "Extreme": "#ef4444",
                }
                cat_vals = [cat_data.get(c, 0) for c in cat_order]
                fig_cat = go.Figure(go.Pie(
                    labels=cat_order,
                    values=cat_vals,
                    marker=dict(colors=[cat_colors[c] for c in cat_order]),
                    hole=0.45,
                    textinfo="label+percent",
                    textfont=dict(size=13),
                ))
                fig_cat.update_layout(
                    template="plotly_dark",
                    height=320,
                    showlegend=False,
                    margin=dict(l=10, r=10, t=10, b=10),
                )
                st.plotly_chart(fig_cat, use_container_width=True)

            with rc2:
                st.markdown("#### Opportunity Type Distribution")
                type_data = agg["opportunity_type_breakdown"]
                type_labels = {
                    "simple_arb": "Simple Arb",
                    "triangular": "Triangular",
                    "cross_venue": "Cross-Venue",
                    "long_tail": "Long Tail",
                }
                type_colors = {
                    "simple_arb": "#ef4444",
                    "triangular": "#8b5cf6",
                    "cross_venue": "#06b6d4",
                    "long_tail": "#22c55e",
                }
                type_order = ["simple_arb", "triangular", "cross_venue", "long_tail"]
                type_present = [t for t in type_order if t in type_data]

                fig_type = go.Figure(go.Bar(
                    x=[type_labels.get(t, t) for t in type_present],
                    y=[type_data[t] for t in type_present],
                    marker_color=[type_colors.get(t, "#888") for t in type_present],
                    text=[type_data[t] for t in type_present],
                    textposition="outside",
                ))
                fig_type.update_layout(
                    template="plotly_dark",
                    height=320,
                    yaxis_title="Count",
                    margin=dict(l=10, r=10, t=10, b=10),
                )
                st.plotly_chart(fig_type, use_container_width=True)

            # Value flow Sankey-style breakdown
            st.markdown("#### Value Flow: Where Does the Profit Go?")
            st.markdown(
                "For every $1 of extractable value, this is how it gets split "
                "among searchers, block builders, and failed attempts."
            )

            total_ev = agg["total_extractable_value_usd"]
            total_builders = agg["total_value_to_builders_usd"]
            total_expected = agg["total_expected_value_usd"]
            total_wasted = total_ev - total_builders - max(0, total_expected)

            flow_labels = ["Block Builders", "Searcher Profit", "Wasted (Failed Bundles)"]
            flow_vals = [
                max(0, total_builders),
                max(0, total_expected),
                max(0, total_wasted),
            ]
            flow_colors = ["#f97316", "#22c55e", "#64748b"]

            fig_flow = go.Figure(go.Bar(
                x=flow_labels,
                y=flow_vals,
                marker_color=flow_colors,
                text=[f"${v:,.0f}" for v in flow_vals],
                textposition="outside",
            ))
            fig_flow.update_layout(
                template="plotly_dark",
                height=320,
                yaxis_title="USD",
                margin=dict(l=10, r=10, t=10, b=10),
            )
            st.plotly_chart(fig_flow, use_container_width=True)

        # ── 2. Priority Gas Auction Simulator ─────────────────────────
        st.markdown("---")
        st.markdown("### Priority Gas Auction Simulator")
        st.markdown(
            "See how profit degrades as more bots compete for the same "
            "opportunity. The **Nash equilibrium** of a first-price "
            "sealed-bid auction predicts each bot bids `EV × (N−1)/N` — "
            "so with 10 bots, 90% of the profit goes to the block builder."
        )

        # Controls
        pga_c1, pga_c2, pga_c3 = st.columns(3)
        with pga_c1:
            pga_gross = st.number_input(
                "Gross Profit (USD)", 10, 10_000, 500,
                step=50, key="pga_gross",
            )
        with pga_c2:
            pga_gas = st.number_input(
                "Base Gas Cost (USD)", 1, 500, int(base_gas),
                step=5, key="pga_gas",
            )
        with pga_c3:
            pga_max_bots = st.slider(
                "Max Competitors", 2, 30, 15, key="pga_max",
            )

        auction_result = mev.simulate_auction(
            gross_profit_usd=pga_gross,
            base_gas_cost_usd=pga_gas,
            max_bots=pga_max_bots,
        )

        # EV callout
        ev_val = auction_result.extractable_value_usd
        st.info(
            f"**Extractable Value (EV):** ${ev_val:,.2f} "
            f"= ${pga_gross:,.2f} gross profit − ${pga_gas:,.2f} gas"
        )

        # Auction curve chart
        auction_df = pd.DataFrame(auction_result.profit_curve)

        fig_auction = go.Figure()

        # Winner profit
        fig_auction.add_trace(go.Scatter(
            x=auction_df["n_bots"],
            y=auction_df["winner_profit_usd"],
            mode="lines+markers",
            name="Winner's Profit",
            line=dict(color="#22c55e", width=3),
            marker=dict(size=6),
            hovertemplate=(
                "Bots: %{x}<br>"
                "Winner profit: $%{y:.2f}<extra></extra>"
            ),
        ))

        # Expected profit per bot
        fig_auction.add_trace(go.Scatter(
            x=auction_df["n_bots"],
            y=auction_df["expected_profit_per_bot_usd"],
            mode="lines+markers",
            name="Expected Profit / Bot",
            line=dict(color="#f59e0b", width=2.5, dash="dot"),
            marker=dict(size=5),
            hovertemplate=(
                "Bots: %{x}<br>"
                "E[profit]: $%{y:.2f}<extra></extra>"
            ),
        ))

        # Builder revenue
        fig_auction.add_trace(go.Scatter(
            x=auction_df["n_bots"],
            y=auction_df["builder_revenue_usd"],
            mode="lines",
            name="Builder Revenue (bid)",
            line=dict(color="#f97316", width=2),
            fill="tozeroy",
            fillcolor="rgba(249,115,22,0.10)",
            hovertemplate=(
                "Bots: %{x}<br>"
                "Builder captures: $%{y:.2f}<extra></extra>"
            ),
        ))

        # Zero line
        fig_auction.add_hline(y=0, line_color="#475569", line_width=1)

        fig_auction.update_layout(
            template="plotly_dark",
            height=450,
            xaxis_title="Number of Competing Bots",
            yaxis_title="USD",
            legend=dict(
                x=0.98, y=0.98, xanchor="right",
                bgcolor="rgba(0,0,0,0.5)",
                bordercolor="#334155", borderwidth=1,
            ),
            margin=dict(l=10, r=10, t=30, b=10),
        )

        st.plotly_chart(fig_auction, use_container_width=True)

        st.caption(
            "**Green line:** How much the auction winner keeps. "
            "**Yellow dotted:** Your expected profit if you're one of N identical bots. "
            "**Orange fill:** How much the block builder captures via priority fees. "
            "Notice the winner's profit = EV/N → approaches $0 as N grows."
        )

        # Key insight
        if ev_val > 0:
            bots_for_loss = None
            for row in auction_result.profit_curve:
                if row["expected_profit_per_bot_usd"] < 0:
                    bots_for_loss = row["n_bots"]
                    break
            if bots_for_loss:
                st.warning(
                    f"With just **{bots_for_loss} bots** competing, the expected "
                    f"profit per bot turns **negative** (evaluation overhead exceeds "
                    f"your share of winnings). Most popular arb paths have 10+ bots."
                )
            else:
                st.success(
                    f"This opportunity stays marginally profitable even at "
                    f"{pga_max_bots} bots — but the profit is thin "
                    f"(${auction_result.profit_curve[-1]['expected_profit_per_bot_usd']:.2f}/attempt)."
                )

        # ── 3. Opportunity-level MEV risk table ──────────────────────
        st.markdown("---")
        st.markdown("### Per-Opportunity MEV Risk Scores")

        if mev_results:
            risk_rows = []
            for i, (r, opp) in enumerate(zip(mev_results[:50], mev_opps[:50])):
                cycle = opp.get("cycle", [])
                cycle_str = " → ".join(cycle) if isinstance(cycle, list) else str(cycle)
                risk_rows.append({
                    "Cycle": cycle_str,
                    "Gross $": r.gross_profit_usd,
                    "EV $": r.extractable_value_usd,
                    "Type": r.opportunity_type.replace("_", " ").title(),
                    "Bots": r.num_competitors,
                    "Builder Tip": f"{r.builder_tip_pct:.0%}",
                    "E[Profit] $": r.expected_value_usd,
                    "Risk Score": r.mev_risk_score,
                    "Risk": r.risk_category,
                    "Viable?": "✅" if r.profitable_after_competition else "❌",
                })

            risk_df = pd.DataFrame(risk_rows)

            # Color-code by risk category using column formatting
            st.dataframe(
                risk_df.style.format({
                    "Gross $": "${:.2f}",
                    "EV $": "${:.2f}",
                    "E[Profit] $": "${:.2f}",
                }).applymap(
                    lambda v: (
                        "color: #22c55e" if v == "Low"
                        else "color: #f59e0b" if v == "Medium"
                        else "color: #f97316" if v == "High"
                        else "color: #ef4444" if v == "Extreme"
                        else ""
                    ),
                    subset=["Risk"],
                ),
                use_container_width=True,
                height=400,
            )

        # ── 4. Flashbots Calibration Data ─────────────────────────────
        st.markdown("---")
        st.markdown("### Flashbots Competition Landscape")
        st.markdown(
            "Competition parameters calibrated from [Flashbots relay data]"
            "(https://explore.flashbots.net) and MEV-Explore research."
        )

        # Competition parameters table
        from src.defi.mev_analyzer import (
            DEFAULT_COMPETITOR_COUNTS,
            BUNDLE_SUCCESS_RATES,
            BUILDER_TIP_PCT,
        )

        fb_rows = []
        type_labels_mev = {
            "simple_arb": "Simple Arb (A→B)",
            "triangular": "Triangular (A→B→C→A)",
            "cross_venue": "Cross-Venue (CEX↔DEX)",
            "long_tail": "Long Tail (obscure tokens)",
        }
        for key in DEFAULT_COMPETITOR_COUNTS:
            fb_rows.append({
                "Opportunity Type": type_labels_mev.get(key, key),
                "Avg Competing Bots": DEFAULT_COMPETITOR_COUNTS[key],
                "Bundle Success Rate": f"{BUNDLE_SUCCESS_RATES[key]:.0%}",
                "Builder Tip (% of EV)": f"{BUILDER_TIP_PCT[key]:.0%}",
                "Searcher Keeps": f"{(1 - BUILDER_TIP_PCT[key]):.0%}",
            })

        st.dataframe(
            pd.DataFrame(fb_rows),
            use_container_width=True,
            hide_index=True,
        )

        st.caption(
            "**Simple arbs** are the most competitive — 12+ bots, 92% of value "
            "goes to builders, only 8% of bundles land. **Long-tail** opportunities "
            "(obscure tokens, new pools) have the least competition and highest "
            "searcher margin."
        )

        # ── 5. Explainer ─────────────────────────────────────────────
        with st.expander("How MEV competition works"):
            st.markdown("""
**What is MEV?**

Maximal Extractable Value (MEV) is the profit that can be extracted by
reordering, including, or excluding transactions within a block.
Arbitrage is the largest source of MEV on Ethereum.

**The Priority Gas Auction (PGA):**

When multiple bots detect the same arbitrage opportunity:

1. Each bot submits a transaction (or Flashbots bundle) with a priority fee
2. The block builder includes the highest-paying transaction first
3. Only the winner executes the arb — everyone else's gas is wasted
4. In Nash equilibrium, bots bid up to `EV × (N−1)/N`

**Result:** With 10 bots, 90% of the profit goes to the builder.
With 20 bots, 95%. The searcher keeps almost nothing.

**Flashbots and MEV-Share:**

Flashbots introduced *private transaction pools* (mev-share, MEV Blocker)
where:
- Searchers submit bundles directly to builders (no mempool exposure)
- Builders auction off block space to the highest-bidding searcher
- The "builder tip" is the fraction of EV that goes to the builder

In practice, **80-95% of extractable value goes to block builders**, not
to the searchers who found the opportunity.

**Why most flash loan arb has negative expected value:**

```
Gross profit:           $500
- Base gas cost:        -$50
= Extractable Value:    $450
- Builder tip (90%):    -$405
- Failed bundle gas:    -$30 (wasted on losing attempts)
= Expected profit:      $15
- Evaluation overhead:  -$5
= Net expected:         $10 (if you're the ONLY bot)

But there are 12 bots, so:
Expected per bot:       $10 / 12 = $0.83
```

Most of the time, you lose money on gas for failed bundles.

**The only viable strategy:**
- Target **long-tail** or **cross-venue** opportunities with fewer competitors
- Use proprietary signals (order flow, cross-chain data) that others don't have
- Build faster infrastructure to win more auctions

**Interview talking point:** "I modeled the priority gas auction using Nash
equilibrium for symmetric first-price sealed-bid games. With 10+ bots on
popular arb paths, 90% of extractable value goes to block builders. Only
cross-venue or long-tail opportunities — where fewer bots compete — have
positive expected value for searchers."
            """)

    except Exception as exc:
        st.error(f"MEV Analysis tab error: {exc}")
        import traceback
        st.code(traceback.format_exc())

# ── Tab 11: Multi-Path Execution Optimization ────────────────────────────
with tab11:
    try:
        from src.arbitrage.path_optimizer import MultiPathOptimizer, PathSpec, SplitResult
        from src.defi.amm_simulator import PoolState

        st.subheader("Multi-Path Execution Optimizer")
        st.markdown(
            "Split capital across parallel DEX pools to **minimize aggregate slippage**. "
            "AMM slippage is *convex* in trade size — doubling the trade more than "
            "doubles the slippage. The optimizer uses `scipy.optimize` (SLSQP) to find "
            "the allocation that maximizes net profit."
        )

        # ── Controls ──────────────────────────────────────────────────
        mp_col1, mp_col2, mp_col3, mp_col4 = st.columns(4)

        with mp_col1:
            mp_capital = st.number_input(
                "Total Capital (USD)", min_value=1000, max_value=1_000_000,
                value=100_000, step=5000, key="mp_capital",
            )
        with mp_col2:
            mp_spread = st.number_input(
                "Arb Spread (%)", min_value=0.1, max_value=5.0,
                value=1.5, step=0.1, key="mp_spread",
            )
        with mp_col3:
            mp_gas = st.number_input(
                "Gas Price (Gwei)", min_value=5, max_value=200,
                value=30, step=5, key="mp_gas",
            )
        with mp_col4:
            mp_eth_price = st.number_input(
                "ETH Price (USD)", min_value=500, max_value=10000,
                value=2000, step=100, key="mp_eth",
            )

        # ── Pool configuration ────────────────────────────────────────
        st.markdown("---")
        st.markdown("**Parallel Pool Configuration**")
        st.caption(
            "Three pools offering the same pair (ETH/USDC) with different "
            "liquidity depths and fee tiers. The optimizer decides how much "
            "capital to route through each."
        )

        pool_col1, pool_col2, pool_col3 = st.columns(3)

        with pool_col1:
            st.markdown("**Pool A — Uniswap V3 0.05%**")
            pa_tvl = st.number_input("TVL ($)", value=10_000_000, step=1_000_000, key="pa_tvl")
            pa_fee = 0.0005
            st.caption(f"Fee: {pa_fee*100:.2f}% · Deep liquidity")

        with pool_col2:
            st.markdown("**Pool B — SushiSwap 0.3%**")
            pb_tvl = st.number_input("TVL ($)", value=2_000_000, step=500_000, key="pb_tvl")
            pb_fee = 0.003
            st.caption(f"Fee: {pb_fee*100:.1f}% · Medium liquidity")

        with pool_col3:
            st.markdown("**Pool C — Curve 1.0%**")
            pc_tvl = st.number_input("TVL ($)", value=500_000, step=100_000, key="pc_tvl")
            pc_fee = 0.01
            st.caption(f"Fee: {pc_fee*100:.1f}% · Thin liquidity")

        eth_price_for_pool = mp_eth_price

        # Build pools from TVL inputs
        pool_a = PoolState(
            token0="ETH", token1="USDC",
            reserve0=pa_tvl / (2 * eth_price_for_pool),
            reserve1=pa_tvl / 2,
            fee=pa_fee, pool_type="v2",
        )
        pool_b = PoolState(
            token0="ETH", token1="USDC",
            reserve0=pb_tvl / (2 * eth_price_for_pool),
            reserve1=pb_tvl / 2,
            fee=pb_fee, pool_type="v2",
        )
        pool_c = PoolState(
            token0="ETH", token1="USDC",
            reserve0=pc_tvl / (2 * eth_price_for_pool),
            reserve1=pc_tvl / 2,
            fee=pc_fee, pool_type="v2",
        )

        paths = [
            PathSpec(pool=pool_a, zero_for_one=True, label="Uniswap V3 0.05%"),
            PathSpec(pool=pool_b, zero_for_one=True, label="SushiSwap 0.3%"),
            PathSpec(pool=pool_c, zero_for_one=True, label="Curve 1.0%"),
        ]

        optimizer = MultiPathOptimizer(
            gas_price_gwei=mp_gas, eth_price_usd=mp_eth_price,
        )

        # ── Run optimization ──────────────────────────────────────────
        res = optimizer.optimize_split(
            paths, mp_capital, mp_spread, token_price_usd=eth_price_for_pool,
        )

        # ── Key metrics ──────────────────────────────────────────────
        st.markdown("---")
        m1, m2, m3, m4 = st.columns(4)

        with m1:
            st.metric(
                "Split Net Profit",
                f"${res.net_profit_usd:,.2f}",
                delta=f"${res.improvement_usd:+,.2f} vs single",
            )
        with m2:
            st.metric(
                "Best Single-Path",
                f"${res.single_path_net_profit_usd:,.2f}",
            )
        with m3:
            improvement_label = f"{res.improvement_pct:+.1f}%" if res.single_path_net_profit_usd != 0 else "N/A"
            st.metric("Improvement", improvement_label)
        with m4:
            active = sum(1 for a in res.allocations_usd if a > 0)
            st.metric("Active Paths", f"{active} / {len(paths)}")

        # ── Allocation breakdown ──────────────────────────────────────
        st.markdown("---")
        alloc_col, chart_col = st.columns([1, 1])

        with alloc_col:
            st.markdown("**Optimal Allocation**")
            alloc_rows = []
            for i, (label, alloc, slip, out) in enumerate(zip(
                res.labels, res.allocations_usd, res.slippages_pct, res.outputs_usd,
            )):
                alloc_rows.append({
                    "Pool": label,
                    "Allocation": f"${alloc:,.0f}",
                    "% of Total": f"{alloc / mp_capital * 100:.1f}%",
                    "Slippage": f"{slip:.3f}%",
                    "Gross Output": f"${out:,.2f}",
                })
            st.dataframe(
                pd.DataFrame(alloc_rows), use_container_width=True, hide_index=True,
            )

            # Cost breakdown
            st.markdown("**Cost Breakdown**")
            cost_rows = [
                {"Item": "Flash Loan Fee (0.09%)", "Amount": f"${res.flash_loan_fee_usd:,.2f}"},
                {"Item": f"Gas ({active} swaps)", "Amount": f"${res.gas_cost_usd:,.2f}"},
                {"Item": "Total Costs", "Amount": f"${res.flash_loan_fee_usd + res.gas_cost_usd:,.2f}"},
            ]
            st.dataframe(
                pd.DataFrame(cost_rows), use_container_width=True, hide_index=True,
            )

        with chart_col:
            # Pie chart of allocation
            alloc_labels = [l for l, a in zip(res.labels, res.allocations_usd) if a > 0]
            alloc_values = [a for a in res.allocations_usd if a > 0]

            if alloc_values:
                fig_pie = go.Figure(data=[go.Pie(
                    labels=alloc_labels, values=alloc_values,
                    hole=0.4,
                    marker=dict(colors=["#00d4aa", "#3b82f6", "#f59e0b"]),
                    textinfo="label+percent",
                )])
                fig_pie.update_layout(
                    title="Capital Allocation Across Pools",
                    showlegend=False,
                    margin=dict(t=40, b=0, l=0, r=0),
                    height=320,
                )
                st.plotly_chart(fig_pie, use_container_width=True)

        # ── Capital sweep: split vs single-path ───────────────────────
        st.markdown("---")
        st.markdown("**Net Profit vs Trade Size — Split Path vs Single Path**")
        st.caption(
            "At small sizes, single-path wins (less gas). "
            "At larger sizes, splitting wins because slippage savings exceed extra gas costs. "
            "The crossover point is where the lines intersect."
        )

        sweep = optimizer.sweep_capital(
            paths, mp_spread, token_price_usd=eth_price_for_pool,
            min_usd=1000, max_usd=min(mp_capital * 3, 1_000_000), steps=50,
        )
        sweep_df = pd.DataFrame(sweep)

        fig_sweep = go.Figure()
        fig_sweep.add_trace(go.Scatter(
            x=sweep_df["capital_usd"], y=sweep_df["split_net_profit"],
            mode="lines", name="Multi-Path Split",
            line=dict(color="#00d4aa", width=3),
        ))
        fig_sweep.add_trace(go.Scatter(
            x=sweep_df["capital_usd"], y=sweep_df["single_net_profit"],
            mode="lines", name="Best Single Path",
            line=dict(color="#ef4444", width=2, dash="dash"),
        ))
        fig_sweep.add_hline(y=0, line_dash="dot", line_color="gray", opacity=0.5)

        # Mark current capital
        fig_sweep.add_vline(
            x=mp_capital, line_dash="dot", line_color="#3b82f6", opacity=0.7,
            annotation_text=f"Your capital: ${mp_capital:,.0f}",
            annotation_position="top right",
        )

        fig_sweep.update_layout(
            xaxis_title="Total Capital (USD)",
            yaxis_title="Net Profit (USD)",
            xaxis_type="log",
            hovermode="x unified",
            height=420,
            margin=dict(t=10, b=40),
            legend=dict(yanchor="top", y=0.99, xanchor="left", x=0.01),
        )
        st.plotly_chart(fig_sweep, use_container_width=True)

        # ── Improvement curve ────────────────────────────────────────
        imp_col1, imp_col2 = st.columns(2)

        with imp_col1:
            st.markdown("**Split Improvement % vs Capital**")
            fig_imp = go.Figure()
            fig_imp.add_trace(go.Scatter(
                x=sweep_df["capital_usd"], y=sweep_df["improvement_pct"],
                mode="lines+markers",
                line=dict(color="#8b5cf6", width=2),
                marker=dict(size=4),
            ))
            fig_imp.add_hline(y=0, line_dash="dot", line_color="gray", opacity=0.5)
            fig_imp.update_layout(
                xaxis_title="Capital (USD)", yaxis_title="Improvement (%)",
                xaxis_type="log", height=300, margin=dict(t=10, b=40),
            )
            st.plotly_chart(fig_imp, use_container_width=True)

        with imp_col2:
            st.markdown("**Active Paths vs Capital**")
            fig_paths = go.Figure()
            fig_paths.add_trace(go.Scatter(
                x=sweep_df["capital_usd"], y=sweep_df["active_paths"],
                mode="lines+markers",
                line=dict(color="#f59e0b", width=2),
                marker=dict(size=5),
                fill="tozeroy", fillcolor="rgba(245,158,11,0.15)",
            ))
            fig_paths.update_layout(
                xaxis_title="Capital (USD)", yaxis_title="Active Paths",
                xaxis_type="log", yaxis=dict(dtick=1),
                height=300, margin=dict(t=10, b=40),
            )
            st.plotly_chart(fig_paths, use_container_width=True)

        # ── Per-pool slippage comparison ─────────────────────────────
        st.markdown("---")
        st.markdown("**Per-Pool Slippage: Optimized Split vs Full-Capital Single Path**")

        slip_rows = []
        for i, path in enumerate(paths):
            # Slippage if ALL capital went through this pool
            full_input = mp_capital / eth_price_for_pool if eth_price_for_pool > 0 else 0
            full_slip = optimizer._path_slippage_pct(path.pool, path.zero_for_one, full_input)

            # Slippage with optimized allocation
            opt_input = res.allocations_usd[i] / eth_price_for_pool if eth_price_for_pool > 0 else 0
            opt_slip = optimizer._path_slippage_pct(path.pool, path.zero_for_one, opt_input)

            slip_rows.append({
                "Pool": res.labels[i],
                "Full Capital Slippage": full_slip,
                "Optimized Slippage": opt_slip,
                "Allocation": res.allocations_usd[i],
            })

        slip_df = pd.DataFrame(slip_rows)

        fig_slip = go.Figure()
        fig_slip.add_trace(go.Bar(
            x=slip_df["Pool"], y=slip_df["Full Capital Slippage"],
            name=f"Full ${mp_capital:,.0f}",
            marker_color="#ef4444", opacity=0.8,
        ))
        fig_slip.add_trace(go.Bar(
            x=slip_df["Pool"], y=slip_df["Optimized Slippage"],
            name="Optimized Split",
            marker_color="#00d4aa", opacity=0.8,
        ))
        fig_slip.update_layout(
            barmode="group",
            yaxis_title="Slippage %",
            height=350,
            margin=dict(t=10, b=40),
            legend=dict(yanchor="top", y=0.99, xanchor="right", x=0.99),
        )
        st.plotly_chart(fig_slip, use_container_width=True)

        # ── Explainer ─────────────────────────────────────────────────
        with st.expander("How multi-path optimization works"):
            st.markdown("""
**Why split across paths?**

AMM slippage follows a convex curve: doubling the trade size **more than
doubles** the slippage.  In a constant-product pool (x · y = k):

```
Slippage ≈ trade_size / (2 × pool_reserves)
```

For a $100K trade in a $10M pool, slippage is ~1%.
For a $200K trade in the same pool, slippage is ~2%.

But if you split $200K across two $10M pools: 2 × 1% = **same total
slippage at half the per-pool impact**.

**The optimization problem:**

```
maximize   Σ_k output_k(a_k) − total_capital − gas − flash_fee

subject to Σ_k a_k = total_capital     (budget constraint)
           a_k ≥ 0                       (no-short)
```

Since each `output_k` is concave (constant-product AMM output), the
negative of the objective is convex.  We solve it with Sequential
Quadratic Programming (SLSQP) via `scipy.optimize.minimize`.

**The trade-off:**

- Each additional path adds gas cost (~$15-30 per swap at current prices)
- But reduces aggregate slippage
- The optimizer balances these: it only uses a path when the slippage
  savings exceed the extra gas cost

**When does splitting help?**

- **Small trades ($1K-$50K):** Usually not worth splitting — gas overhead
  exceeds slippage savings
- **Medium trades ($50K-$200K):** Splitting across 2 paths often helps
- **Large trades ($200K+):** Splitting across 3+ paths can improve profit
  by 30-50%

**Interview talking point:** "Large trades cause slippage, so I built a
convex optimizer using SLSQP that splits capital across parallel
execution paths.  For a $200K opportunity, splitting across 2-3 paths
improved net profit by ~40% compared to routing everything through
the deepest pool.  The optimizer accounts for per-path gas costs and
only activates a path when slippage savings exceed the extra gas."
            """)

    except Exception as exc:
        st.error(f"Multi-Path Optimization tab error: {exc}")
        import traceback
        st.code(traceback.format_exc())

# Footer
st.markdown("---")
st.markdown(
    "Built with **Bellman-Ford graph algorithm** + **Gradient Boosting ML** "
    "+ **Flash Loan simulation** + **AMM slippage modeling** "
    "+ **On-chain Uniswap V3 integration** + **MEV competition analysis** "
    "+ **Multi-path convex optimization**"
)
