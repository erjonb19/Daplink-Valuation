"""
pages/4_Market_Trends.py
------------------------
Real-time dental industry market intelligence powered by NewsAPI + Gemini.
Cleaned-up version of the original notebook logic.

FEATURES:
  - Latest dental industry news (NewsAPI)
  - Gemini-powered trend analysis and summary
  - Gemini AI chat for market questions ("What's happening with DSO acquisitions?")

HOW TO TEST:
  1. Set NEWS_API_KEY in .env
  2. Navigate to this page
  3. Click "Fetch Latest News" — should return 5–10 dental industry headlines
  4. Click "Analyze Trends" — Gemini summarizes what the news means for practice valuations
  5. Ask a market question in the chat box

WITHOUT NEWS API KEY:
  The page still works with hardcoded fallback headlines for demo purposes.
"""

from dotenv import load_dotenv
load_dotenv()


import streamlit as st
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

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
        url = "https://newsapi.org/v2/everything"
        params = {
            "q": query, "sortBy": "publishedAt",
            "language": "en", "pageSize": n,
            "apiKey": api_key,
        }
        resp = requests.get(url, params=params, timeout=10)
        data = resp.json()
        return data.get("articles", FALLBACK_HEADLINES)
    except Exception:
        return FALLBACK_HEADLINES

col_search, col_btn = st.columns([4, 1])
with col_search:
    news_query = st.text_input(
        "News topic",
        "dental practice acquisition valuation DSO 2024",
        placeholder="dental DSO acquisition valuation..."
    )
with col_btn:
    st.markdown("<br>", unsafe_allow_html=True)
    fetch_btn = st.button("🔍 Fetch News", type="primary")

if "news_articles" not in st.session_state:
    st.session_state["news_articles"] = []

if fetch_btn:
    with st.spinner("Fetching latest dental industry news..."):
        articles = fetch_news(news_query)
        st.session_state["news_articles"] = articles

if not st.session_state["news_articles"]:
    st.session_state["news_articles"] = FALLBACK_HEADLINES

articles = st.session_state["news_articles"]

# Display news cards
st.markdown(f"### Latest News ({len(articles)} articles)")
no_key = not os.environ.get("NEWS_API_KEY")
if no_key:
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

if st.button("🧠 Analyze Trends (Gemini)", type="primary"):
    try:
        import google.generativeai as genai
        api_key = os.environ.get("GEMINI_API_KEY", "")
        if not api_key:
            st.error("Set GEMINI_API_KEY in .env to use Gemini features.")
        else:
            genai.configure(api_key=api_key)
            model = genai.GenerativeModel("gemini-2.5-flash")

            headlines_text = "\n".join(
                f"- {a['title']}: {a.get('description','')}"
                for a in articles[:8]
            )
            prompt = f"""You are a dental practice M&A analyst for Daplink.ai.
Analyze the following recent dental industry headlines and answer:
1. What are the 2–3 dominant themes for dental practice buyers and sellers right now?
2. How are these trends likely to affect practice valuations in the next 6–12 months?
3. What should a practice owner do RIGHT NOW to maximize their exit value?

Be specific, cite the headlines where relevant, and keep the response under 300 words.

Headlines:
{headlines_text}"""

            with st.spinner("Gemini is analyzing market trends..."):
                response = model.generate_content(
                    prompt)
                st.markdown(response.text)
    except Exception as e:
        st.error(f"Analysis failed: {e}")

# ─────────────────────────────────────────────
# Market chat
# ─────────────────────────────────────────────
st.divider()
st.markdown("### Market Intelligence Chat")
st.caption("Ask anything about dental practice M&A, DSO trends, valuation multiples, or the acquisition market.")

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
        try:
            import google.generativeai as genai
            api_key = os.environ.get("GEMINI_API_KEY", "")
            if not api_key:
                ans = "Set GEMINI_API_KEY in .env to enable AI chat."
            else:
                genai.configure(api_key=api_key)
                model = genai.GenerativeModel("gemini-2.5-flash")

                news_ctx = "\n".join(f"- {a['title']}" for a in articles[:6])
                system = f"""You are a dental practice M&A analyst. Answer concisely with data where possible.
Current market headlines for context:
{news_ctx}

Industry benchmarks: FFS practices sell at 70–85% of revenue. Typical SDE multiple: 1.5–2.5x. Cap rate: 20%."""
                history = [{"role": m["role"], "parts": [m["content"]]}
                           for m in st.session_state["market_chat"][:-1][-8:]]
                history.append({"role": "user", "parts": [system + "\n\n" + market_q]})
                resp = model.generate_content(
                    history)
                ans = resp.text
            st.markdown(ans)
            st.session_state["market_chat"].append({"role": "model", "content": ans})
        except Exception as e:
            err = f"Error: {e}"
            st.error(err)
            st.session_state["market_chat"].append({"role": "model", "content": err})
