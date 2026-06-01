"""
Home.py
-------
Daplink landing page. Entry point for the Streamlit multi-page app.

This is the file you run:
  streamlit run Home.py

PAGES (auto-detected from /pages/ folder by Streamlit):
  1. Valuation         — core valuation engine (3 methods, SDE worksheet)
  2. RAG Document Q&A  — upload docs, auto-extract, ask questions
  3. Benchmarks        — overhead vs industry scorecard
  4. Market Trends     — NewsAPI + Gemini market intelligence

HOW TO TEST THIS PAGE:
  streamlit run Home.py
  → should open in browser at localhost:8501
  → Daplink branded landing page with navigation cards
  → Left sidebar shows all 4 pages
"""

from dotenv import load_dotenv
load_dotenv()


import streamlit as st
import os

st.set_page_config(
    page_title="Daplink | AI-Powered Dental Practice Valuation",
    page_icon="🦷",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─────────────────────────────────────────────
# Custom CSS — Daplink brand colors
# Purple: #3B2BDB  |  Magenta: #A855F7 (lighter) / #DB2B8A (hot pink)
# ─────────────────────────────────────────────
st.markdown("""
<style>
  .stApp { background: #f8fafc; }
  [data-testid="stSidebar"] { background: #1e1b4b; }
  [data-testid="stSidebar"] * { color: white !important; }
  .metric-card {
    background: white;
    border-radius: 12px;
    padding: 1.5rem;
    box-shadow: 0 1px 3px rgba(0,0,0,0.1);
    border-left: 4px solid #3B2BDB;
    margin-bottom: 1rem;
  }
  .nav-card {
    background: white;
    border-radius: 12px;
    padding: 1.5rem;
    box-shadow: 0 2px 8px rgba(0,0,0,0.08);
    text-align: center;
    transition: transform 0.2s;
    cursor: pointer;
  }
  .nav-card:hover { transform: translateY(-2px); }
</style>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────
# Hero
# ─────────────────────────────────────────────
st.markdown("""
<div style="background: linear-gradient(135deg, #3B2BDB 0%, #7C3AED 50%, #DB2B8A 100%);
     padding: 3rem 2rem; border-radius: 16px; margin-bottom: 2rem; text-align: center;">
  <h1 style="color:white; font-size:3rem; margin:0; font-weight:800;">🦷 DAPLINK</h1>
  <p style="color:rgba(255,255,255,0.9); font-size:1.3rem; margin:0.5rem 0 0 0; font-weight:500;">
    AI-Powered Dental Practice Valuation Platform
  </p>
  <p style="color:rgba(255,255,255,0.7); font-size:1rem; margin:0.75rem 0 0 0;">
    Better Process. Better Outcome.
  </p>
</div>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────
# Value props
# ─────────────────────────────────────────────
m1, m2, m3, m4 = st.columns(4)
for col, icon, label, val, sub in [
    (m1, "⚡", "Valuation Speed", "~26 sec", "vs 4–8 weeks for CPA"),
    (m2, "💰", "Cost vs Broker",  "$349/mo",  "vs $6,500 formal valuation"),
    (m3, "🏥", "U.S. Practices",  "185,897",  "addressable market"),
    (m4, "📊", "Methods Used",    "3",         "Revenue · SDE · Cap Rate"),
]:
    col.markdown(f"""
    <div class="metric-card">
      <div style="font-size:2rem;">{icon}</div>
      <div style="font-size:0.8rem; color:#64748b; text-transform:uppercase; letter-spacing:0.05em;">{label}</div>
      <div style="font-size:1.8rem; font-weight:700; color:#3B2BDB;">{val}</div>
      <div style="font-size:0.8rem; color:#94a3b8;">{sub}</div>
    </div>
    """, unsafe_allow_html=True)

# ─────────────────────────────────────────────
# Navigation cards
# ─────────────────────────────────────────────
st.markdown("### Get Started")
c1, c2, c3, c4 = st.columns(4)
for col, icon, title, desc, page in [
    (c1, "💰", "Run a Valuation",
     "Enter up to 3 years of financials. Get a full Opinion of Value with SDE worksheet.",
     "pages/1_Valuation"),
    (c2, "📄", "Document Q&A",
     "Upload a tax return or P&L. Auto-extract financials or ask questions in plain English.",
     "pages/2_RAG_Document_QA"),
    (c3, "📊", "Benchmarks",
     "Compare overhead categories against industry standards. Identify red flags.",
     "pages/3_Benchmarks"),
    (c4, "📈", "Market Trends",
     "Real-time dental industry news + Gemini market analysis.",
     "pages/4_Market_Trends"),
]:
    col.markdown(f"""
    <div class="nav-card">
      <div style="font-size:2.5rem; margin-bottom:0.5rem;">{icon}</div>
      <div style="font-weight:700; font-size:1.05rem; color:#1e293b; margin-bottom:0.5rem;">{title}</div>
      <div style="font-size:0.85rem; color:#64748b;">{desc}</div>
    </div>
    """, unsafe_allow_html=True)
    col.markdown("<br>", unsafe_allow_html=True)

# ─────────────────────────────────────────────
# How It Works
# ─────────────────────────────────────────────
st.divider()
st.markdown("### How It Works")
s1, s2, s3, s4 = st.columns(4)
for col, step, title, desc in [
    (s1, "01", "Upload or Enter Data", "Upload a tax return PDF or manually enter P&L line items for up to 3 years."),
    (s2, "02", "AI Extracts Financials", "Gemini reads IRS form line numbers from our DAP Mapping and auto-populates all 28 fields."),
    (s3, "03", "Run Valuation", "Three methods calculated: Revenue Multiple, SDE Multiple, and Capitalization of Earnings."),
    (s4, "04", "Get Your Opinion of Value", "Blended value, SDE worksheet, benchmarks, DSC ratio, and growth opportunities — in seconds."),
]:
    col.markdown(f"""
    <div style="text-align:center; padding:1rem;">
      <div style="background:#3B2BDB; color:white; border-radius:50%; width:48px; height:48px;
           display:flex; align-items:center; justify-content:center; margin:0 auto 0.75rem;
           font-weight:700; font-size:1.1rem;">{step}</div>
      <div style="font-weight:600; color:#1e293b; margin-bottom:0.4rem;">{title}</div>
      <div style="font-size:0.85rem; color:#64748b;">{desc}</div>
    </div>
    """, unsafe_allow_html=True)

# ─────────────────────────────────────────────
# 7 Value Factors
# ─────────────────────────────────────────────
st.divider()
st.markdown("### The 7 Factors That Influence Practice Value")
factors = [
    ("1", "Revenue Levels & Trends", "3-year weighted average. Consistent growth = premium valuation."),
    ("2", "Profitability & Cash Flow", "SDE, EBITDA, and DSC ratio. Most important to buyers and lenders."),
    ("3", "Type & Size of Patient Base", "FFS commands highest multiples. Active patient count and new patient flow."),
    ("4", "Hygiene Production", "Industry benchmark: 25% of revenue. Indicates strong recall and recurring income."),
    ("5", "Facility & Equipment", "Operatory count, digital technology, lease terms, and building ownership."),
    ("6", "Location & Demographics", "Population density, growth, and median income drive demand."),
    ("7", "Growth Opportunities", "10 standard flags: marketing, hours, technology, specialty retention, and more."),
]
f_cols = st.columns(4)
for i, (num, title, desc) in enumerate(factors):
    col = f_cols[i % 4]
    col.markdown(f"""
    <div style="background:white; border-radius:10px; padding:1rem; margin-bottom:0.75rem;
         box-shadow:0 1px 3px rgba(0,0,0,0.08); border-top:3px solid #A855F7;">
      <span style="background:#A855F7; color:white; border-radius:4px; padding:2px 8px;
            font-size:0.75rem; font-weight:700;">{num}</span>
      <div style="font-weight:600; color:#1e293b; margin:0.5rem 0 0.25rem;">{title}</div>
      <div style="font-size:0.8rem; color:#64748b;">{desc}</div>
    </div>
    """, unsafe_allow_html=True)

# ─────────────────────────────────────────────
# Footer
# ─────────────────────────────────────────────
st.divider()
st.markdown("""
<div style="text-align:center; color:#94a3b8; font-size:0.85rem; padding:1rem 0;">
  <strong style="color:#3B2BDB;">DAPLINK.ai</strong> — Doctor Acquisition Partners Link<br>
  Better Process. Better Outcome.<br>
  <em>This platform provides an opinion of value for informational purposes only.
  Not a substitute for a formal appraisal. All valuations are estimates.</em>
</div>
""", unsafe_allow_html=True)
