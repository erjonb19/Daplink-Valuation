"""
pages/4_Market_Trends.py
------------------------
Real-time dental industry market intelligence powered by NewsAPI + LLM analysis.

NEW IN THIS VERSION
--------------------
  • Model selector — Gemini 2.5 Flash or DeepSeek Chat (via OpenRouter).
  • LLM calls moved to rag_engine.analyze_market_trends() and
    rag_engine.market_chat_response() for consistency with the rest of the app.

HOW TO TEST
-----------
  1. Set NEWS_API_KEY (optional) and GEMINI_API_KEY or OPENROUTER_API_KEY in .env
  2. Navigate to this page
  3. Click "Fetch Latest News" — returns 5–10 dental industry headlines
  4. Click "Analyze Trends" — LLM summarizes market impact on valuations
  5. Ask a market question in the chat box

WITHOUT NEWS API KEY
--------------------
  Works with hardcoded fallback headlines for demo purposes.
"""

from dotenv import load_dotenv
load_dotenv()

import streamlit as st
import os, sys, importlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Force-reload rag_engine if Streamlit's module cache has the old version
if 'rag_engine' in sys.modules and not hasattr(sys.modules['rag_engine'], 'analyze_market_trends'):
    importlib.reload(sys.modules['rag_engine'])

from rag_engine import analyze_market_trends, market_chat_response

st.set_page_config(page_title="Market Trends | Daplink", page_icon="📈", layout="wide")

st.markdown("""
<div style="background: linear-gradient(135deg, #3B2BDB 0%, #A855F7 100%);
     padding: 2rem; border-radius: 12px; margin-bottom: 1.5rem;">
  <h1 style="color:white; margin:0; font-size:2rem;">📈 Dental Market Intelligence</h1>
  <p style="color:rgba(255,255,255,0.85); margin:0.5rem 0 0 0;">
    Real-time news and AI-powered analysis of the dental practice acquisition market.
  </p>
</div>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────
# Sidebar — model selector
# ─────────────────────────────────────────────
with st.sidebar:
    st.markdown("### AI Model")
    model_name = st.selectbox(
        "LLM for Trend Analysis & Chat",
        ["gemini", "deepseek"],
        format_func=lambda x: (
            "Gemini 2.5 Flash" if x == "gemini" else "DeepSeek Chat (OpenRouter)"
        ),
        key="market_model_selector",
    )
    if model_name == "deepseek" and not os.environ.get("OPENROUTER_API_KEY"):
        st.warning("Set OPENROUTER_API_KEY in .env to use DeepSeek.")
    if model_name == "gemini" and not os.environ.get("GEMINI_API_KEY"):
        st.warning("Set GEMINI_API_KEY in .env to use Gemini.")

model_label = "Gemini 2.5 Flash" if model_name == "gemini" else "DeepSeek Chat"

# ─────────────────────────────────────────────
# Market stats (static — from Daplink business deck)
# ─────────────────────────────────────────────
st.markdown("### Market Overview")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Dental Practices in U.S.", "185,897", help="Source: Daplink Business Deck 2023")
c2.metric("Avg Formal Valuation Cost", "$6,500", delta="Daplink: $349/mo", delta_color="inverse")
c3.metric("Avg CPA Valuation Time", "4–8 weeks", delta="Daplink: ~26 seconds", delta_color="inverse")
c4.metric("Typical Broker Commission", "8–10%", delta="Daplink: 3.5%", delta_color="inverse")

st.divider()

# ─────────────────────────────────────────────
# News fetch
# ─────────────────────────────────────────────
FALLBACK_HEADLINES = [
    {"title": "DSO Acquisition Activity Remains Strong Entering 2025",
     "description": "Dental Service Organizations continue aggressive buying, with mid-size practices commanding premium multiples in urban and suburban markets.",
     "url": "#", "source": {"name": "Dental Economics"}},
    {"title": "Interest Rate Environment Pressures Practice Loan Terms",
     "description": "Higher rates have modestly compressed DSC ratios across acquisition deals, pushing lender requirements toward 1.3x coverage.",
     "url": "#", "source": {"name": "ADA News"}},
    {"title": "Fee-for-Service Practices Command 85%+ Revenue Multiples",
     "description": "Brokers report continued premium pricing for FFS practices with strong hygiene programs and low staff turnover.",
     "url": "#", "source": {"name": "Dental Products Report"}},
    {"title": "Hygiene Department as Value Driver: New Research",
     "description": "Practices with hygiene production above 25% of revenue show significantly faster post-acquisition revenue stabilization.",
     "url": "#", "source": {"name": "Journal of Dental Practice"}},
    {"title": "Digital Workflow Adoption Linked to Higher Exit Multiples",
     "description": "Practices with CBCT, digital impression, and intraoral cameras average 12% higher valuations than non-digital peers.",
     "url": "#", "source": {"name": "Inside Dentistry"}},
]


def fetch_news(query: str = "dental practice acquisition valuation", n: int = 8) -> list:
    """Fetch news from NewsAPI. Falls back to hardcoded headlines if key not set."""
    api_key = os.environ.get("NEWS_API_KEY", "")
    if not api_key:
        return FALLBACK_HEADLINES
    try:
        import requests
        resp = requests.get(
            "https://newsapi.org/v2/everything",
            params={"q": query, "sortBy": "publishedAt", "language": "en",
                    "pageSize": n, "apiKey": api_key},
            timeout=10,
        )
        return resp.json().get("articles", FALLBACK_HEADLINES)
    except Exception:
        return FALLBACK_HEADLINES


col_search, col_btn = st.columns([4, 1])
with col_search:
    news_query = st.text_input(
        "News topic",
        "dental practice acquisition valuation DSO 2024",
        placeholder="dental DSO acquisition valuation...",
    )
with col_btn:
    st.markdown("<br>", unsafe_allow_html=True)
    fetch_btn = st.button("🔍 Fetch News", type="primary")

if "news_articles" not in st.session_state:
    st.session_state["news_articles"] = []

if fetch_btn:
    with st.spinner("Fetching latest dental industry news..."):
        st.session_state["news_articles"] = fetch_news(news_query)

if not st.session_state["news_articles"]:
    st.session_state["news_articles"] = FALLBACK_HEADLINES

articles = st.session_state["news_articles"]

st.markdown(f"### Latest News ({len(articles)} articles)")
if not os.environ.get("NEWS_API_KEY"):
    st.caption("Showing demo headlines. Set NEWS_API_KEY in .env for live results.")

for art in articles:
    with st.expander(f"**{art['title']}** — _{art.get('source', {}).get('name', 'Unknown')}_"):
        st.write(art.get("description", "No description available."))
        if art.get("url") and art["url"] != "#":
            st.markdown(f"[Read full article →]({art['url']})")

# ─────────────────────────────────────────────
# Trend analysis
# ─────────────────────────────────────────────
st.divider()
st.markdown("### AI Trend Analysis")
st.caption(f"Powered by **{model_label}**")

if st.button(f"🧠 Analyze Trends", type="primary"):
    headlines_text = "\n".join(
        f"- {a['title']}: {a.get('description', '')}"
        for a in articles[:8]
    )
    with st.spinner(f"Analyzing market trends with {model_label}..."):
        try:
            result = analyze_market_trends(headlines_text, model_name=model_name)
            st.markdown(result)
        except Exception as e:
            st.error(f"Analysis failed: {e}")
            if model_name == "gemini":
                st.caption("Check that GEMINI_API_KEY is set in .env.")
            else:
                st.caption("Check that OPENROUTER_API_KEY is set in .env.")

# ─────────────────────────────────────────────
# Market chat
# ─────────────────────────────────────────────
st.divider()
st.markdown("### Market Intelligence Chat")
st.caption(
    f"Model: **{model_label}** · "
    "Ask anything about dental practice M&A, DSO trends, valuation multiples, or the acquisition market."
)

if "market_chat" not in st.session_state:
    st.session_state["market_chat"] = []

for msg in st.session_state["market_chat"]:
    role = "assistant" if msg["role"] == "model" else "user"
    with st.chat_message(role):
        st.markdown(msg["content"])

market_q = st.chat_input("Ask a market question...")
if market_q:
    st.session_state["market_chat"].append({"role": "user", "content": market_q})
    with st.chat_message("user"):
        st.markdown(market_q)
    with st.chat_message("assistant"):
        with st.spinner(f"Querying {model_label}..."):
            try:
                news_ctx = "\n".join(f"- {a['title']}" for a in articles[:6])
                ans = market_chat_response(
                    market_q,
                    news_ctx,
                    history=st.session_state["market_chat"][:-1],
                    model_name=model_name,
                )
                st.markdown(ans)
                st.session_state["market_chat"].append({"role": "model", "content": ans})
            except Exception as e:
                err = f"Error: {e}"
                st.error(err)
                st.session_state["market_chat"].append({"role": "model", "content": err})

if st.session_state["market_chat"]:
    if st.button("Clear Chat", key="market_clear"):
        st.session_state["market_chat"] = []
        st.rerun()
