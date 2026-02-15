import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import json
import sys
from datetime import datetime
sys.path.insert(0, '/Users/ahmedahmed/Downloads/Crypto-arbitrage')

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
tab1, tab2, tab3, tab4 = st.tabs([
    "📊 Live Opportunities",
    "📈 Analytics",
    "🧠 ML Performance",
    "⚡ Flash Loans"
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

with tab4:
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

# Footer
st.markdown("---")
st.markdown("Built with **Bellman-Ford graph algorithm** + **Gradient Boosting ML** + **Flash Loan simulation**")
