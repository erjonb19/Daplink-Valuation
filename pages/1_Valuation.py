"""
pages/1_Valuation.py
--------------------
The core valuation page. Users input up to 3 years of financials and
qualitative practice attributes, then get a full Opinion of Value output
matching the Daplink report format (7 sections, 3 methods, blended value).

SECTIONS:
  Sidebar  — practice profile (qualitative inputs)
  Tab 1    — Year-by-year financial data entry (28 expense line items)
  Tab 2    — SDE worksheet (auto-calculated add-backs, editable)
  Tab 3    — Valuation output (3 methods + blended value + charts)
  Tab 4    — Benchmarks vs industry
  Tab 5    — Growth opportunities

HOW TO TEST:
  streamlit run Home.py
  → navigate to "Valuation" in the left sidebar
  → enter practice financials for 1–3 years
  → click "Run Valuation"
  → verify blended value appears and 3-method breakdown shows

QUICK SANITY CHECK:
  Use Roselle Dental Center data from the uploaded valuation PDF:
    2019: Revenue $969,741 / Net Income $418,011
    2020: Revenue $827,504 / Net Income $400,410
    2021: Revenue $1,049,555 / Net Income $516,244
  Expected blended value: ~$900K–$1.1M range
"""

import streamlit as st
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from valuation_engine import (
    YearFinancials, PracticeProfile, run_valuation,
    MARKET_RATE_BY_LOCATION, INDUSTRY_BENCHMARKS,
)

st.set_page_config(page_title="Valuation | Daplink", page_icon="💰", layout="wide")

# --- Header ---
st.markdown("""
<div style="background: linear-gradient(135deg, #3B2BDB 0%, #A855F7 100%);
     padding: 2rem; border-radius: 12px; margin-bottom: 1.5rem;">
  <h1 style="color:white; margin:0; font-size:2rem;">💰 Practice Valuation Engine</h1>
  <p style="color:rgba(255,255,255,0.85); margin:0.5rem 0 0 0;">
    Enter up to 3 years of financials for a full Opinion of Value — 3 methods, blended result.
  </p>
</div>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────
# SIDEBAR — Practice Profile (qualitative)
# ─────────────────────────────────────────────
with st.sidebar:
    st.markdown("### 🏥 Practice Profile")
    st.caption("Qualitative factors adjust the revenue multiple within the 65%–85% range.")

    practice_name = st.text_input("Practice Name", "My Dental Practice")
    location_type = st.selectbox("Location", ["suburban", "urban", "rural"],
                                  help="Urban = $200K market rate, Suburban = $175K, Rural = $150K")
    specialty = st.selectbox("Specialty", [
        "General Dentistry", "Periodontics", "Orthodontics",
        "Oral Surgery", "Endodontics", "Pediatric Dentistry", "Prosthodontics",
    ])

    st.divider()
    st.markdown("**Patient Base**")
    active_patients = st.number_input("Active Patients (24-month)", 0, 10000, 1200, 50)
    new_pts_month   = st.number_input("New Patients / Month", 0, 200, 15, 1)
    ffs_pct = st.slider("Fee-for-Service %", 0, 100, 60) / 100
    ppo_pct = st.slider("PPO %", 0, 100, 40) / 100
    medicaid_pct = max(0.0, 1.0 - ffs_pct - ppo_pct)
    st.caption(f"Medicaid / Capitation: {medicaid_pct*100:.0f}%")

    st.divider()
    st.markdown("**Hygiene Production**")
    hygiene_prod  = st.number_input("Hygiene Production ($)", 0, 2_000_000, 250_000, 5_000)
    total_prod    = st.number_input("Total Production ($)", 0, 5_000_000, 1_000_000, 5_000)

    st.divider()
    st.markdown("**Facility & Equipment**")
    total_ops    = st.number_input("Total Operatories", 1, 20, 4)
    equipped_ops = st.number_input("Equipped Operatories", 1, 20, 4)
    owned        = st.checkbox("Practice Owns Building")
    lease_yrs    = st.number_input("Lease Years Remaining", 0.0, 20.0, 3.0, 0.5)
    monthly_rent = st.number_input("Monthly Rent ($)", 0, 50_000, 5_000, 500)
    dig_xray     = st.checkbox("Digital X-Ray", value=True)
    cbct         = st.checkbox("CBCT / Cone Beam")
    cadcam       = st.checkbox("CAD/CAM (Cerec etc.)")
    intraoral    = st.checkbox("Intraoral Camera", value=True)

    st.divider()
    st.markdown("**Accounts Receivable**")
    total_ar     = st.number_input("Total AR ($)", 0, 500_000, 60_000, 1_000)
    over_90_ar   = st.number_input("Over-90-Day AR ($)", 0, 500_000, 10_000, 500)
    adjustments  = st.number_input("Total Adjustments ($)", 0, 500_000, 30_000, 1_000)

    st.divider()
    owner_ins = st.number_input(
        "Personal Insurance Add-back ($)",
        0, 100_000, 0, 500,
        help="Personal health/disability/auto insurance run through the practice."
    )

# ─────────────────────────────────────────────
# MAIN — Year tabs for financial entry
# ─────────────────────────────────────────────
st.markdown("### 📊 Financial Data Entry")
st.caption("Enter actuals from tax returns or P&L statements. Oldest year first.")

num_years = st.radio("How many years of data?", [1, 2, 3], index=2, horizontal=True)
year_tabs = st.tabs([f"Year {i+1}" for i in range(num_years)])

year_data_inputs = []

EXPENSE_FIELDS = [
    ("gross_revenue",            "Gross Revenue",                    1_000_000),
    ("patient_refunds",          "Patient Refunds / Returns",        5_000),
    ("reported_net_income",      "Net Income (from tax return)",     400_000),
    ("compensation_of_officers", "Owner / Officer Compensation",     200_000),
    ("salaries_wages",           "Staff Salaries & Wages",           220_000),
    ("taxes_licenses",           "Payroll Taxes",                    25_000),
    ("dental_supplies",          "Dental Supplies",                  65_000),
    ("lab_fees",                 "Lab Fees",                         75_000),
    ("rents",                    "Rent Expense",                     55_000),
    ("utilities",                "Utilities",                        15_000),
    ("insurance",                "Insurance",                        10_000),
    ("advertising",              "Advertising",                      500),
    ("marketing_promotion",      "Marketing & Promotion",            12_000),
    ("repairs_maintenance",      "Repairs & Maintenance",            8_000),
    ("depreciation",             "Depreciation",                     5_000),
    ("amortization",             "Amortization",                     0),
    ("interest",                 "Interest Expense",                 2_000),
    ("bank_charges",             "Bank / Credit Card Fees",          15_000),
    ("professional_fees",        "Legal & Accounting",               5_000),
    ("pension_profit_sharing",   "Pension / Profit Sharing",         0),
    ("associate_fees",           "Associate / Outside Services",     0),
    ("auto_expense",             "Auto Expense",                     0),
    ("meals_entertainment",      "Meals & Entertainment",            0),
    ("travel",                   "Travel",                           0),
    ("continuing_education",     "Continuing Education",             2_500),
    ("gifts_flowers",            "Gifts & Flowers",                  0),
    ("computer_expenses",        "Computer Expenses",                2_000),
    ("office_supplies",          "Office Supplies",                  5_000),
    ("uniforms",                 "Uniforms & Laundry",               1_500),
    ("dues_subscriptions",       "Dues & Subscriptions",             3_000),
    ("postage",                  "Postage & Delivery",               2_000),
    ("business_licenses",        "Business Licenses",                250),
    ("medical_waste",            "Medical Waste Disposal",           1_000),
    ("miscellaneous",            "Miscellaneous",                    500),
    ("printing",                 "Printing & Reproduction",          500),
    ("telephone",                "Telephone",                        3_000),
    ("employee_procurement",     "Employee Procurement",             0),
]

import datetime
current_year = datetime.datetime.now().year

# ── Auto-fill notice ──────────────────────────────────────────────────────────
# Check if the RAG page extracted financials and stored them in session state.
# prefilled_financials = {year: {field: value, ...}, ...}
prefilled = st.session_state.get("prefilled_financials", {})
if prefilled:
    years_available = sorted(prefilled.keys())
    st.success(
        f"✅ Auto-fill available from RAG extraction: "
        f"{', '.join(str(y) for y in years_available)}. "
        f"Fields below are pre-populated — review and adjust before running."
    )
    if st.button("Clear auto-filled data"):
        st.session_state["prefilled_financials"] = {}
        st.rerun()

def get_prefilled_value(tab_idx: int, field: str, default: int, year_val: int) -> int:
    """
    Return the prefilled value for a field if available for this year,
    otherwise return the hardcoded default.

    HOW IT WORKS:
      The RAG page stores extracted values as:
        st.session_state["prefilled_financials"][year][field_name] = float_value
      This function looks up the year for the current tab and returns
      the extracted value if present, cast to int for the number_input.
    """
    prefilled_data = st.session_state.get("prefilled_financials", {})
    if year_val in prefilled_data and field in prefilled_data[year_val]:
        return int(prefilled_data[year_val][field])
    return default

for tab_idx, tab in enumerate(year_tabs):
    with tab:
        col_yr, col_form = st.columns([1, 2])
        with col_yr:
            yr = st.number_input(
                "Tax Year",
                min_value=2000, max_value=current_year,
                value=current_year - (num_years - tab_idx),
                key=f"year_{tab_idx}",
            )
        with col_form:
            form_type = st.selectbox(
                "Tax Form Type",
                ["1120S (S-Corp)", "1065 (Partnership)", "Schedule C / P&L Only"],
                key=f"form_{tab_idx}",
            )

        # Show per-field auto-fill indicator if data is available for this year
        if yr in prefilled:
            st.caption(f"✅ Fields auto-filled from RAG extraction for {yr}. Review before running.")
        else:
            st.caption("💡 Tip: pull these from IRS Form 1120S lines 1a, 7, 8, 9, 11–22. Or upload a tax return on the RAG Document Q&A page to auto-fill.")

        # Two-column entry for all expense fields
        cols = st.columns(2)
        field_values = {"year": yr}
        for i, (field, label, default) in enumerate(EXPENSE_FIELDS):
            with cols[i % 2]:
                # Use prefilled value if available for this year, else hardcoded default
                smart_default = get_prefilled_value(tab_idx, field, default, yr)
                val = st.number_input(
                    label,
                    min_value=0,
                    value=smart_default,
                    step=500,
                    format="%d",
                    key=f"{field}_{tab_idx}",
                )
                field_values[field] = val

        year_data_inputs.append(field_values)

# ─────────────────────────────────────────────
# RUN VALUATION
# ─────────────────────────────────────────────
st.divider()
run_btn = st.button("🚀 Run Valuation", type="primary", use_container_width=True)

if run_btn:
    # Build YearFinancials objects
    year_objs = []
    for fv in year_data_inputs:
        yr_obj = YearFinancials(**{k: v for k, v in fv.items() if k != "form_type"})
        year_objs.append(yr_obj)

    # Build PracticeProfile
    profile = PracticeProfile(
        practice_name=practice_name,
        location_type=location_type,
        specialty=specialty,
        active_patients=active_patients,
        new_patients_per_month=new_pts_month,
        patient_mix_ffs_pct=ffs_pct,
        patient_mix_ppo_pct=ppo_pct,
        patient_mix_medicaid_pct=medicaid_pct,
        hygiene_production=hygiene_prod,
        total_production=total_prod,
        total_operatories=total_ops,
        equipped_operatories=equipped_ops,
        has_digital_xray=dig_xray,
        has_cbct=cbct,
        has_cadcam=cadcam,
        has_intraoral_camera=intraoral,
        building_owned=owned,
        lease_expiration_years=lease_yrs,
        monthly_rent=monthly_rent,
        total_ar=total_ar,
        over_90_day_ar=over_90_ar,
        total_adjustments=adjustments,
    )

    result = run_valuation(year_objs, profile, owner_insurance_addback=owner_ins)
    st.session_state["valuation_result"] = result
    st.session_state["year_objs"] = year_objs

# ─────────────────────────────────────────────
# RESULTS
# ─────────────────────────────────────────────
if "valuation_result" in st.session_state:
    result = st.session_state["valuation_result"]

    st.markdown("---")
    st.markdown(f"## 📋 Opinion of Value — {result.practice_name}")

    # Hero metric
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Blended Practice Value", f"${result.blended_value:,.0f}")
    col2.metric("Weighted Avg Revenue",   f"${result.weighted_avg_revenue:,.0f}")
    col3.metric("Weighted Avg SDE",       f"${result.weighted_avg_sde:,.0f}")
    col4.metric("DSC Ratio",              f"{result.dsc_ratio:.2f}x",
                delta="Lendable" if result.dsc_ratio >= 1.2 else "Below 1.2x threshold",
                delta_color="normal" if result.dsc_ratio >= 1.2 else "inverse")

    # Three methods breakdown
    st.markdown("### Method Breakdown")
    mc1, mc2, mc3 = st.columns(3)
    with mc1:
        st.markdown("**Method 1 — Revenue Multiple (65–85%)**")
        st.metric("Low",  f"${result.method1_revenue_low:,.0f}")
        st.metric("Mid",  f"${result.method1_revenue_mid:,.0f}")
        st.metric("High", f"${result.method1_revenue_high:,.0f}")
    with mc2:
        st.markdown("**Method 2 — SDE Multiple (1.5x–2.5x)**")
        st.metric("Low",  f"${result.method2_sde_low:,.0f}")
        st.metric("Mid",  f"${result.method2_sde_mid:,.0f}")
        st.metric("High", f"${result.method2_sde_high:,.0f}")
    with mc3:
        st.markdown("**Method 3 — Capitalization of Earnings (20%)**")
        st.metric("Value", f"${result.method3_cap_rate_value:,.0f}")
        st.caption("Based on weighted avg net income, less 35% FMV compensation.")

    # SDE worksheet
    st.markdown("### SDE Add-Back Worksheet")
    for yr_result in result.year_results:
        with st.expander(f"Year {yr_result['year']} — SDE: ${yr_result['sde']:,.0f}  (Net Income: ${yr_result['reported_net_income']:,.0f})"):
            st.write(f"**Starting Net Income:** ${yr_result['reported_net_income']:,.0f}")
            for adj in yr_result["adjustments"]:
                icon = "➕" if adj["direction"] == "add" else "➖"
                st.write(f"{icon} **{adj['label']}**: ${adj['amount']:,.0f} — _{adj['explanation']}_")
            st.markdown(f"**→ SDE: ${yr_result['sde']:,.0f}**")

    # Benchmarks
    if result.benchmark_flags:
        st.markdown("### Overhead Benchmarks")
        bm_cols = st.columns(len(result.benchmark_flags))
        status_colors = {"good": "🟢", "watch": "🟡", "high": "🔴"}
        for col, bm in zip(bm_cols, result.benchmark_flags):
            icon = status_colors.get(bm["status"], "⚪")
            col.metric(
                f"{icon} {bm['category']}",
                f"{bm['actual_pct']}%",
                delta=f"Benchmark: {bm['benchmark_low']}–{bm['benchmark_high']}%",
                delta_color="off",
            )

    # Growth opportunities
    flagged = [o for o in result.growth_opportunities if o["flagged"]]
    if flagged:
        st.markdown(f"### Growth Opportunities ({len(flagged)}/10 flagged)")
        for opp in flagged:
            st.warning(f"**{opp['opportunity']}** — {opp['reason']}")