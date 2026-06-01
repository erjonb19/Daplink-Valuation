# Daplink AI Dental Practice Valuation Platform

AI-powered dental practice valuation engine. Upload a tax return, get a full Opinion of Value in seconds — with SDE worksheet, 3-method blended value, overhead benchmarks, and growth opportunity flags.

Built with Streamlit + Gemini 2.5 Flash. Deploys to Google Cloud Run.

---

## What This App Does

Daplink automates the dental practice valuation workflow that currently costs $6,500 and takes 4–8 weeks with a CPA or broker.

**Three valuation methods (matching Professional Practice Consultants' methodology):**
1. Revenue Multiple — 65–85% of 3-year weighted average revenue
2. SDE Multiple — Seller's Discretionary Earnings × 1.5x–2.5x
3. Capitalization of Earnings — Normalized earnings / 20% cap rate

**SDE algorithm (from SDE_Alg.docx consensus):**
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

**7 valuation factors (matching Daplink Opinion of Value report):**
1. Revenue Levels & Trends
2. Profitability & Cash Flow (SDE, EBITDA, DSC ratio)
3. Type & Size of Patient Base (FFS vs PPO vs Medicaid)
4. Hygiene Production (benchmark: 25% of revenue)
5. Facility & Equipment (operatories, tech, lease)
6. Location & Demographics
7. Growth Opportunities (10 standard flags)

---

## File Structure

```
daplink-valuation/
├── Home.py                    # Landing page — run this to start the app
├── valuation_engine.py        # All valuation math — NO Streamlit imports
│                                test standalone: python valuation_engine.py
├── rag_engine.py              # Gemini document extraction and Q&A
│                                test standalone: python rag_engine.py
├── pages/
│   ├── 1_Valuation.py         # Core valuation form + SDE worksheet + output
│   ├── 2_RAG_Document_QA.py   # Upload docs, auto-extract, chat
│   ├── 3_Benchmarks.py        # Overhead vs industry benchmarks
│   └── 4_Market_Trends.py     # NewsAPI + Gemini market intelligence
├── requirements.txt
├── Dockerfile                 # Cloud Run deployment
├── .env.example               # Copy to .env and fill in keys
└── .gitignore
```

---

## DAP Field Mapping

The `rag_engine.py` file contains `DAP_FIELD_MAP` — a dict mapping all 28+ expense categories to their IRS Form 1120S and 1065 line numbers. This is sourced from `DAP_Mapping.xlsx`.

When Gemini receives a tax return PDF, it uses these line numbers to locate the right values — enabling auto-extraction without any manual parsing logic.

---

## Setup

### 1. Clone and install

```bash
git clone https://github.com/YOUR_USERNAME/daplink-valuation.git
cd daplink-valuation
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Set environment variables

```bash
cp .env.example .env
# Edit .env and add your keys
```

Get your keys:
- **GEMINI_API_KEY**: https://aistudio.google.com/app/apikey (free tier available)
- **NEWS_API_KEY**: https://newsapi.org/register (free tier: 100 req/day)

### 3. Run locally

```bash
streamlit run Home.py
```

Opens at http://localhost:8501

---

## Testing Guide

### Test 1: Valuation Engine (no API key needed)
```bash
python valuation_engine.py
```
Expected output: Roselle Dental Center blended value ~$900K–$1.1M, DSC ratio ~1.5x.

### Test 2: RAG Engine prompt builder (no API key needed)
```bash
python rag_engine.py
```
Expected output: Extraction prompt with all 28 IRS field references.

### Test 3: Full Streamlit app
```bash
streamlit run Home.py
```
Navigate to **Valuation** page and enter:
- 3 years of data
- Year 1 (2019): Revenue $969,741 / Net Income $418,011 / Owner Comp $134,615
- Year 2 (2020): Revenue $827,504 / Net Income $400,410 / Owner Comp $162,885
- Year 3 (2021): Revenue $1,049,555 / Net Income $516,244 / Owner Comp $210,292

Expected blended value: $900K–$1.1M range (matching Roselle report's $972K).

### Test 4: Document Q&A
Navigate to **RAG Document Q&A** page:
1. Paste this text into "Paste document text":
   ```
   2023 P&L: Revenue $1,100,000. Lab fees $88,000. Staff salaries $275,000.
   Rent $66,000. Net income $420,000. Owner salary $210,000.
   ```
2. Click "Add Pasted Text"
3. Ask: "What is lab fee as a percent of revenue?"
4. Expected answer: ~8% (slightly above the 5–10% benchmark)

### Test 5: Benchmarks page
Run a valuation first, then navigate to **Benchmarks**.
Expected: Revenue trend chart, colored benchmark bars, DSC ratio gauge.

### Test 6: Docker (before Cloud Run deploy)
```bash
docker build -t daplink-valuation .
docker run -p 8080:8080 -e GEMINI_API_KEY=your_key daplink-valuation
# Open http://localhost:8080
```

---

## Deploy to Google Cloud Run

### Prerequisites
- Google Cloud project with billing enabled
- `gcloud` CLI installed and authenticated
- Docker installed

### Deploy

```bash
# Set your project
gcloud config set project YOUR_PROJECT_ID

# Build and push image
gcloud builds submit --tag gcr.io/YOUR_PROJECT_ID/daplink-valuation

# Deploy
gcloud run deploy daplink-valuation \
  --image gcr.io/YOUR_PROJECT_ID/daplink-valuation \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --memory 1Gi \
  --set-env-vars "GEMINI_API_KEY=your_key,NEWS_API_KEY=your_key"
```

Cloud Run will output a public URL like:
`https://daplink-valuation-xxxxxxxx-uc.a.run.app`

### Using Sorvex GCP credits
Log into the GCP console with your Sorvex 360 account before running the deploy command.
The Cloud Run service will use that project's billing.

---

## Adding to GitHub

```bash
cd daplink-valuation
git init
git add .
git commit -m "Initial commit: Daplink AI dental practice valuation platform"
git remote add origin https://github.com/YOUR_USERNAME/daplink-valuation.git
git branch -M main
git push -u origin main
```

---

## Future Improvements

- Auth / user accounts (Streamlit authenticator or Firebase)
- PDF report generation (download full Opinion of Value as PDF)
- Practice listing / MLS integration (Phase 2 of Daplink roadmap)
- Comparable sales database for more accurate SDE multiples
- Vertex AI Model Registry for a trained valuation regression model (MLOps upgrade)

---

## Disclaimer

This platform provides an opinion of value for informational purposes only. It is not a substitute for a formal business appraisal. All valuations are estimates based on user-provided data. Daplink.ai assumes no responsibility for decisions made based on this output.
