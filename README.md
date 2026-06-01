# Daplink — Dental Practice Valuation Platform

> Better Process. Better Outcome.

Automates dental practice valuation — a process traditionally costing $6,500 and taking 4–8 weeks — in under 30 seconds.

🔗 **Live Demo:** https://daplink-valuation-fj9deios8ujcgn7qmeugt4.streamlit.app/

---

## What It Does

Daplink gives dental practice owners, brokers, and CPAs an instant Opinion of Value using three industry-standard methods. Upload a tax return PDF, let Gemini extract all 28 financial fields automatically, and get a full blended valuation with SDE worksheet, overhead benchmarks, and market intelligence — powered by a dual-LLM stack and a semantic RAG pipeline.

**Three valuation methods (matching Professional Practice Consultants' methodology):**
1. Revenue Multiple — 65–85% of 3-year weighted average revenue
2. SDE Multiple — Seller's Discretionary Earnings × 1.5x–2.5x
3. Capitalization of Earnings — Normalized earnings / 20% cap rate

**SDE algorithm (consensus from dental practice valuation methodology):**
```
SDE = Net Income
    + Owner Salary         (add back — new owner sets their own comp)
    - Market Rate          ($150K–$200K depending on location/specialty)
    + Depreciation         (non-cash)
    + Amortization         (non-cash)
    + Interest             (new owner refinances)
    + Owner Perks          (auto 85%, travel, meals, gifts, personal insurance)
    + Non-Recurring Items  (one-time expenses)
```

**7 valuation factors:**
1. Revenue Levels & Trends
2. Profitability & Cash Flow (SDE, EBITDA, DSC ratio)
3. Type & Size of Patient Base (FFS vs PPO vs Medicaid)
4. Hygiene Production (benchmark: 25% of revenue)
5. Facility & Equipment (operatories, tech, lease)
6. Location & Demographics
7. Growth Opportunities (10 standard flags)

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Streamlit 1.35+ |
| LLM (default) | Gemini 2.5 Flash / Flash-Lite (Google AI) |
| LLM (alternative) | DeepSeek Chat via OpenRouter |
| RAG / Vector Search | LangChain + ChromaDB + ONNX MiniLM-L6-v2 |
| Persistence | SQLite (stdlib) |
| Document Parsing | pdfminer.six, python-docx |
| Charts | Plotly, Pandas |
| News | NewsAPI (optional) |

---

## File Structure

```
daplink-valuation/
├── Home.py                      # Landing page
├── rag_engine.py                # LLM + LangChain + ChromaDB + Gemini + DeepSeek
├── valuation_engine.py          # 3-method valuation math (do not modify)
├── db.py                        # SQLite persistence layer
├── requirements.txt
├── .env.example                 # Copy to .env and fill in keys
├── daplink_financials.db        # Auto-created on first extraction
└── pages/
    ├── 1_Valuation.py           # Financial form + SDE worksheet + Opinion of Value
    ├── 2_RAG_Document_QA.py     # Document upload, extraction, Q&A chat
    ├── 3_Benchmarks.py          # Overhead scorecard vs industry benchmarks
    └── 4_Market_Trends.py       # Live news + AI market intelligence chat
```

---

## DAP Field Mapping

`rag_engine.py` contains `DAP_FIELD_MAP` — a dict mapping all 28+ expense categories to their IRS Form 1120S and 1065 line numbers. When Gemini receives a tax return PDF, it uses these line numbers to locate the right values, enabling auto-extraction without manual parsing logic.

---

## Features

### 📄 Document Q&A (Page 2)
- Upload IRS Form 1120S, 1065, QuickBooks P&L, or any financial PDF
- Gemini reads the PDF natively and extracts all 28 DAP expense fields using IRS line-number references
- LangChain + ChromaDB splits documents into chunks, embeds them locally, and retrieves the most relevant context for each question
- Multi-turn Q&A chat with document citations and benchmark comparisons
- Extracted financials saved to SQLite — load them back in future sessions without re-uploading
- Model selector: Gemini 2.5 Flash or DeepSeek Chat

### 💰 Valuation (Page 1)
- Up to 3 years of financial data; auto-filled from extracted documents
- SDE worksheet with automatic add-backs (owner comp, depreciation, amortization, interest, perks)
- Three valuation methods: Revenue Multiple, SDE Multiple, Capitalization of Earnings
- Blended Opinion of Value with DSC ratio and 10 growth opportunity flags
- Practice profile sidebar: specialty, patient mix, equipment, lease details

### 📊 Benchmarks (Page 3)
- Overhead scorecard vs. dental industry benchmarks (staff 25–30%, lab 5–10%, occupancy 6–10%, supplies 5–8%, marketing 2–5%)
- 3-year revenue trend chart
- DSC ratio calculation

### 📈 Market Trends (Page 4)
- Live dental M&A news via NewsAPI (demo fallback built in)
- AI trend analysis: market themes and their impact on valuations
- Multi-turn market intelligence chat (DSO activity, interest rates, exit multiples)
- Model selector: Gemini or DeepSeek

---

## Setup

### 1. Clone and install

```bash
git clone https://github.com/erjonb19/Daplink-Valuation.git
cd Daplink-Valuation
python -m venv venv
venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
```

> On first run, ChromaDB downloads the ONNX embedding model (~79MB) to `~/.cache/chroma/`. Subsequent starts are instant.

### 2. Set environment variables

```bash
cp .env.example .env
# Edit .env and add your keys
```

### 3. Run locally

```bash
streamlit run Home.py
```

Opens at http://localhost:8501

---

## API Keys

| Key | Required | Source |
|---|---|---|
| GEMINI_API_KEY | Yes | https://aistudio.google.com/app/apikey — free tier available |
| OPENROUTER_API_KEY | No | https://openrouter.ai/keys — enables DeepSeek |
| NEWS_API_KEY | No | https://newsapi.org — free tier: 100 req/day |

---

## Testing Guide

### Test 1: Valuation Engine (no API key needed)
```bash
python valuation_engine.py
```
Expected: Roselle Dental Center blended value ~$900K–$1.1M, DSC ratio ~1.5x.

### Test 2: Full app
```bash
streamlit run Home.py
```
Navigate to **Valuation** and enter:
- Year 1 (2019): Revenue $969,741 / Net Income $418,011 / Owner Comp $134,615
- Year 2 (2020): Revenue $827,504 / Net Income $400,410 / Owner Comp $162,885
- Year 3 (2021): Revenue $1,049,555 / Net Income $516,244 / Owner Comp $210,292

Expected blended value: $900K–$1.1M range (matching Roselle report's $972K).

### Test 3: Document Q&A
Navigate to **RAG Document Q&A**, paste this text:
```
2021 P&L: Revenue $1,049,555. Lab fees $76,114. Staff salaries $224,048.
Rent $62,200. Net income $516,244. Owner salary $210,292.
```
Ask: "What is lab fee as a percent of revenue?" — expected ~7.3%.

### Test 4: Benchmarks
Run a valuation first, then navigate to **Benchmarks**.
Expected: Revenue trend chart, colored benchmark bars, DSC ratio.

---

## Future Improvements

- Auth / user accounts (Streamlit authenticator or Firebase)
- PDF report generation (download full Opinion of Value as PDF)
- Practice listing / MLS integration (Phase 2 of Daplink roadmap)
- Comparable sales database for more accurate SDE multiples
- Vertex AI Model Registry for a trained valuation regression model (MLOps upgrade)

---

## Disclaimer

This platform provides an opinion of value for informational purposes only. It is not a substitute for a formal appraisal by a licensed business valuator, CPA, or certified dental practice broker. All valuations are estimates based on user-provided data.
