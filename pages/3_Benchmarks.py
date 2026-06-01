"""
pages/3_Benchmarks.py
---------------------
Practice health scorecard comparing overhead categories against industry benchmarks
sourced from the Daplink Opinion of Value report (page 8).

BENCHMARKS TRACKED:
  Staff Salaries/Benefits   25–30% of revenue
  Occupancy (Rent+Util)     6–10%
  Dental Supplies           5–8%
  Lab Fees                  5–10%
  Advertising/Marketing     2–5%
  Office Supplies/Expense   1–2%
  Hygiene Production        20–30% of total production
  Profitability (pre-comp)  30–40%

ALSO SHOWS:
  - DSC ratio gauge (lender threshold is 1.2x)
  - Revenue trend chart (3 years)
  - Profit vs overhead stacked bar (matching Daplink report style)

HOW TO TEST:
  1. Run a valuation on the Valuation page first
  2. Navigate here — benchmarks auto-populate from session state
  3. Alternatively use the manual entry inputs at the bottom
"""

import streamlit as st
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

st.set_page_config(page_title="Benchmarks | Daplink", page_icon="📊", layout="wide")

st.markdown("""
<div style="background: linear-gradient(135deg, #3B2BDB 0%, #A855F7 100%);
     padding: 2rem; border-radius: 12px; margin-bottom: 1.5rem;">
  <h1 style="color:white; margin:0; font-size:2rem;">📊 Practice Health Benchmarks</h1>
  <p style="color:rgba(255,255,255,0.85); margin:0.5rem 0 0 0;">
    How does this practice compare against industry standards?
  </p>
</div>
""", unsafe_allow_html=True)

STATUS_ICON = {"good": "🟢", "watch": "🟡", "high": "🔴"}
STATUS_COLOR = {"good": "#22c55e", "watch": "#f59e0b", "high": "#ef4444"}

# ─────────────────────────────────────────────
# Pull from valuation result if available
# ─────────────────────────────────────────────
result = st.session_state.get("valuation_result")

if result:
    st.success("Showing benchmarks from the valuation run on the Valuation page.")
    benchmarks = result.benchmark_flags
    year_results = result.year_results
    dsc = result.dsc_ratio
    ebitda = result.ebitda
    blended = result.blended_value

    # Revenue trend
    if len(year_results) > 1:
        st.markdown("### Revenue & Profitability Trend")
        try:
            import pandas as pd
            import plotly.graph_objects as go

            years = [yr["year"] for yr in year_results]
            revenues = [yr["net_revenue"] for yr in year_results]
            net_incomes = [yr["reported_net_income"] for yr in year_results]
            profit_pcts = [ni / rev * 100 if rev else 0 for ni, rev in zip(net_incomes, revenues)]

            fig = go.Figure()
            fig.add_bar(name="Revenue", x=years, y=revenues,
                        marker_color="#3B2BDB", opacity=0.85)
            fig.add_bar(name="Net Income", x=years, y=net_incomes,
                        marker_color="#A855F7", opacity=0.85)
            fig.update_layout(
                barmode="group", height=350,
                plot_bgcolor="rgba(0,0,0,0)",
                paper_bgcolor="rgba(0,0,0,0)",
                font_color="#1e293b",
                legend=dict(orientation="h", y=1.1),
                yaxis=dict(tickprefix="$", tickformat=",.0f"),
            )
            st.plotly_chart(fig, use_container_width=True)

            # Profitability % trend
            st.markdown("**Profitability % (Net Income / Revenue)**")
            pc_cols = st.columns(len(years))
            for col, yr, pct in zip(pc_cols, years, profit_pcts):
                color = "normal" if pct >= 30 else "inverse"
                col.metric(str(yr), f"{pct:.1f}%", delta="≥30% target", delta_color=color)

        except ImportError:
            st.info("Install plotly for charts: pip install plotly")

    # Overhead benchmarks
    st.markdown("### Overhead Expense Benchmarks")
    st.caption("Green = within benchmark | Yellow = slightly above | Red = significantly above")

    if benchmarks:
        for bm in benchmarks:
            icon = STATUS_ICON.get(bm["status"], "⚪")
            color = STATUS_COLOR.get(bm["status"], "#94a3b8")
            actual = bm["actual_pct"]
            bm_low = bm["benchmark_low"]
            bm_high = bm["benchmark_high"]

            col_name, col_bar, col_val = st.columns([3, 5, 2])
            col_name.markdown(f"{icon} **{bm['category']}**")
            # Simple progress-bar style
            fill_pct = min(actual / (bm_high * 1.5) * 100, 100)
            benchmark_pos = bm_high / (bm_high * 1.5) * 100
            col_bar.markdown(
                f"""<div style="background:#e2e8f0; border-radius:8px; height:20px; position:relative; margin-top:6px;">
                    <div style="background:{color}; width:{fill_pct}%; height:100%; border-radius:8px; transition:width 0.3s;"></div>
                    <div style="position:absolute; left:{benchmark_pos}%; top:-2px; height:24px; width:2px; background:#1e293b; opacity:0.4;"></div>
                </div>""",
                unsafe_allow_html=True
            )
            col_val.markdown(f"**{actual}%** _(bench: {bm_low}–{bm_high}%)_")
    else:
        st.info("No benchmark data available. Run a valuation first.")

    # Key ratios
    st.markdown("### Key Financial Ratios")
    r1, r2, r3 = st.columns(3)
    r1.metric(
        "DSC Ratio",
        f"{dsc:.2f}x",
        delta="Lender threshold: 1.2x",
        delta_color="normal" if dsc >= 1.2 else "inverse",
    )
    r2.metric("EBITDA", f"${ebitda:,.0f}")
    r3.metric("Practice Value", f"${blended:,.0f}")

    # Patient base health
    if hasattr(result, "growth_opportunities"):
        flagged = [o for o in result.growth_opportunities if o["flagged"]]
        st.markdown(f"### Growth Opportunity Score: {10 - len(flagged)}/10")
        st.caption(f"{len(flagged)} area(s) flagged for improvement. See the Valuation page for details.")
        progress_val = (10 - len(flagged)) / 10
        st.progress(progress_val)

else:
    # Standalone mode — manual entry
    st.info("Run a valuation on the Valuation page to auto-populate this page, or enter data manually below.")

    st.markdown("### Manual Benchmark Entry")
    col1, col2 = st.columns(2)
    with col1:
        rev = st.number_input("Annual Revenue ($)", 0, 5_000_000, 1_000_000, 10_000)
        staff = st.number_input("Staff Salaries ($)", 0, 1_000_000, 250_000, 5_000)
        rent = st.number_input("Rent ($)", 0, 300_000, 60_000, 1_000)
        utilities = st.number_input("Utilities ($)", 0, 100_000, 15_000, 500)
        supplies = st.number_input("Dental Supplies ($)", 0, 200_000, 65_000, 1_000)
    with col2:
        lab = st.number_input("Lab Fees ($)", 0, 200_000, 75_000, 1_000)
        advertising = st.number_input("Advertising + Marketing ($)", 0, 100_000, 12_000, 500)
        office = st.number_input("Office Supplies ($)", 0, 50_000, 5_000, 500)
        hygiene = st.number_input("Hygiene Production ($)", 0, 1_000_000, 250_000, 5_000)
        total_prod = st.number_input("Total Production ($)", 0, 5_000_000, 1_000_000, 5_000)

    if rev > 0:
        benchmarks_manual = [
            {"category": "Staff Salaries & Benefits", "actual_pct": round(staff/rev*100,1),
             "benchmark_low": 25.0, "benchmark_high": 30.0},
            {"category": "Occupancy (Rent + Utilities)", "actual_pct": round((rent+utilities)/rev*100,1),
             "benchmark_low": 6.0, "benchmark_high": 10.0},
            {"category": "Dental Supplies", "actual_pct": round(supplies/rev*100,1),
             "benchmark_low": 5.0, "benchmark_high": 8.0},
            {"category": "Lab Fees", "actual_pct": round(lab/rev*100,1),
             "benchmark_low": 5.0, "benchmark_high": 10.0},
            {"category": "Advertising / Marketing", "actual_pct": round(advertising/rev*100,1),
             "benchmark_low": 2.0, "benchmark_high": 5.0},
            {"category": "Office Supplies & Expense", "actual_pct": round(office/rev*100,1),
             "benchmark_low": 1.0, "benchmark_high": 2.0},
        ]
        if total_prod > 0:
            benchmarks_manual.append({
                "category": "Hygiene % of Total Production",
                "actual_pct": round(hygiene/total_prod*100,1),
                "benchmark_low": 20.0, "benchmark_high": 30.0,
            })

        for bm in benchmarks_manual:
            actual = bm["actual_pct"]
            hi = bm["benchmark_high"]
            status = "good" if actual <= hi else ("watch" if actual <= hi * 1.2 else "high")
            icon = STATUS_ICON[status]
            st.write(f"{icon} **{bm['category']}**: {actual}% _(benchmark: {bm['benchmark_low']}–{bm['benchmark_high']}%)_")
