"""
rag_engine.py
-------------
Document ingestion and RAG (Retrieval-Augmented Generation) layer.

MODELS SUPPORTED
----------------
  • Gemini 2.5 Flash / Flash-Lite  — via google-generativeai SDK (GEMINI_API_KEY)
  • DeepSeek Chat                  — via OpenRouter OpenAI-compatible API
                                     (OPENROUTER_API_KEY)

RAG LAYER (LangChain + ChromaDB)
---------------------------------
  build_vector_store() splits documents into 1 000-char chunks, embeds them with
  Google text-embedding-004, and stores them in an in-memory ChromaDB collection.
  ask_question_about_documents() retrieves the top-6 most relevant chunks via
  similarity search and passes only those to the LLM, instead of stuffing the
  entire document into the prompt.  Falls back to full-text mode if ChromaDB
  or the embedding API is unavailable.

TWO EXTRACTION MODES (unchanged)
----------------------------------
  1. AUTO-EXTRACT  — extract_financials_from_pdf / extract_financials_from_text
                     Always uses Gemini (PDF vision is a Gemini-native capability).
  2. Q&A           — ask_question_about_documents  (now RAG-backed when possible)

DOCUMENT TYPES SUPPORTED
--------------------------
  - IRS Form 1120S / 1065 (PDF)
  - QuickBooks P&L (PDF or DOCX)
  - Patterson/Eaglesoft PMS Practice Analysis (PDF)
  - Any PDF or text financial document

FIELD MAPPING
-------------
  DAP_FIELD_MAP maps each expense category to its IRS form line number so
  Gemini knows exactly where to look in a scanned PDF.
"""

from dotenv import load_dotenv
load_dotenv()

import os
import json
import re
from typing import Optional

try:
    import google.generativeai as genai
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False


# ---------------------------------------------------------------------------
# DAP Mapping — expense categories and their IRS form line numbers
# Sourced from DAP_Mapping.xlsx
# ---------------------------------------------------------------------------

DAP_FIELD_MAP = {
    "advertising":              {"1120s_line": "16",  "1065_line": "21", "label": "Advertising"},
    "bank_charges":             {"1120s_line": "20",  "1065_line": "21", "label": "Bank Charges / Merchant Fees"},
    "business_licenses":        {"1120s_line": "20",  "1065_line": "21", "label": "Business Licenses"},
    "compensation_of_officers": {"1120s_line": "7",   "1065_line": "9",  "label": "Compensation of Officers / Owner Salary"},
    "computer_expenses":        {"1120s_line": "20",  "1065_line": "21", "label": "Computer Expenses"},
    "continuing_education":     {"1120s_line": "20",  "1065_line": "21", "label": "Continuing Education"},
    "dental_supplies":          {"1120s_line": "20",  "1065_line": "21", "label": "Dental Supplies"},
    "depreciation":             {"1120s_line": "14",  "1065_line": "16a","label": "Depreciation"},
    "amortization":             {"1120s_line": "20",  "1065_line": "21", "label": "Amortization"},
    "dues_subscriptions":       {"1120s_line": "20",  "1065_line": "21", "label": "Dues & Subscriptions"},
    "employee_procurement":     {"1120s_line": "20",  "1065_line": "21", "label": "Employee Procurement"},
    "gifts_flowers":            {"1120s_line": "20",  "1065_line": "21", "label": "Gifts & Flowers"},
    "insurance":                {"1120s_line": "20",  "1065_line": "21", "label": "Insurance"},
    "interest":                 {"1120s_line": "13",  "1065_line": "15", "label": "Interest Expense"},
    "lab_fees":                 {"1120s_line": "20",  "1065_line": "21", "label": "Lab Fees"},
    "meals_entertainment":      {"1120s_line": "20",  "1065_line": "21", "label": "Meals & Entertainment"},
    "medical_waste":            {"1120s_line": "20",  "1065_line": "21", "label": "Medical Waste Disposal"},
    "miscellaneous":            {"1120s_line": "20",  "1065_line": "21", "label": "Miscellaneous"},
    "office_supplies":          {"1120s_line": "20",  "1065_line": "21", "label": "Office Supplies & Expense"},
    "pension_profit_sharing":   {"1120s_line": "17",  "1065_line": "21", "label": "Pension / Profit Sharing Plans"},
    "postage":                  {"1120s_line": "20",  "1065_line": "21", "label": "Postage & Delivery"},
    "printing":                 {"1120s_line": "20",  "1065_line": "21", "label": "Printing & Reproduction"},
    "professional_fees":        {"1120s_line": "20",  "1065_line": "21", "label": "Professional Fees (Legal/Accounting)"},
    "rents":                    {"1120s_line": "11",  "1065_line": "13", "label": "Rent Expense"},
    "repairs_maintenance":      {"1120s_line": "9",   "1065_line": "11", "label": "Repairs & Maintenance"},
    "salaries_wages":           {"1120s_line": "8",   "1065_line": "9",  "label": "Salaries & Wages (Staff)"},
    "taxes_licenses":           {"1120s_line": "12",  "1065_line": "14", "label": "Taxes & Licenses (Payroll Tax)"},
    "telephone":                {"1120s_line": "20",  "1065_line": "21", "label": "Telephone / Utilities"},
    "uniforms":                 {"1120s_line": "20",  "1065_line": "21", "label": "Uniforms & Laundry"},
    "associate_fees":           {"1120s_line": "20",  "1065_line": "21", "label": "Associate / Outside Services"},
    "utilities":                {"1120s_line": "20",  "1065_line": "21", "label": "Utilities"},
    "auto_expense":             {"1120s_line": "20",  "1065_line": "21", "label": "Auto Expense"},
    "travel":                   {"1120s_line": "20",  "1065_line": "21", "label": "Travel"},
    "marketing_promotion":      {"1120s_line": "20",  "1065_line": "21", "label": "Marketing & Promotion"},
    "gross_revenue":            {"1120s_line": "1a",  "1065_line": "1a", "label": "Gross Receipts / Revenue"},
    "patient_refunds":          {"1120s_line": "1b",  "1065_line": "1b", "label": "Returns & Allowances (Patient Refunds)"},
    "reported_net_income":      {"1120s_line": "21",  "1065_line": "22", "label": "Ordinary Business Income (Net Income)"},
}


# ---------------------------------------------------------------------------
# Extraction prompt builder
# ---------------------------------------------------------------------------

def build_extraction_prompt(year: int, form_type: str = "1120s") -> str:
    """
    Build the LLM prompt for extracting financial fields from a tax return or P&L.
    Includes IRS line numbers from DAP_FIELD_MAP so the model knows where to look.

    form_type: "1120s", "1065", or "pl"
    """
    line_key = f"{form_type}_line"
    field_lines = []
    for field, meta in DAP_FIELD_MAP.items():
        line_ref = meta.get(line_key, "see other deductions")
        field_lines.append(f'  "{field}": <number or 0>   // {meta["label"]} (Line {line_ref})')

    fields_block = "\n".join(field_lines)

    return f"""You are a dental practice financial analyst extracting data from a {form_type.upper()} tax return or P&L statement for tax year {year}.

Extract ONLY the following fields. If a field is not present or cannot be determined, return 0.
Return ONLY valid JSON — no markdown, no explanation, no backticks.

IMPORTANT RULES:
- All values must be positive numbers (expenses are positive even though they reduce income)
- gross_revenue = total receipts before returns
- patient_refunds = returns and allowances (shown as negative on the return — enter as positive)
- compensation_of_officers = owner/doctor salary only (Line 7 on 1120S)
- salaries_wages = STAFF wages only (Line 8 on 1120S, excluding officer comp)
- reported_net_income = bottom-line ordinary business income (may be negative)

CRITICAL — OTHER DEDUCTIONS BREAKOUT:
On Form 1120S, Line 20 ("Other Deductions") is a single TOTAL. The individual
expenses (advertising, dental supplies, lab fees, insurance, etc.) are itemized
on a SUPPORTING STATEMENT or attached schedule, NOT on the main form.
- You MUST find that itemized statement and pull each expense's OWN value.
- Do NOT assign the Line 20 total to multiple fields.
- Do NOT repeat the same number across different expense categories.
- If a specific expense cannot be found on the supporting statement, return 0 for it.
- A correct extraction will have DIFFERENT, distinct values per category — never the
  same dollar amount copied across many fields. If you find yourself about to write
  the same number for several different expenses, STOP and re-read the statement.

{{
{fields_block}
}}

Document content follows:
"""


# ---------------------------------------------------------------------------
# LLM clients
# ---------------------------------------------------------------------------

def _get_gemini_client():
    """Gemini 2.5 Flash Lite at temp=0.1 — used for extraction accuracy."""
    if not GENAI_AVAILABLE:
        raise ImportError("google-generativeai not installed. Run: pip install google-generativeai")
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable not set.")
    genai.configure(api_key=api_key)
    return genai.GenerativeModel(
        "gemini-2.5-flash-lite",
        generation_config={"temperature": 0.1},
    )


def _get_gemini_flash():
    """Gemini 2.5 Flash — used for Q&A, summaries, and market analysis."""
    if not GENAI_AVAILABLE:
        raise ImportError("google-generativeai not installed.")
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        raise ValueError("GEMINI_API_KEY not set.")
    genai.configure(api_key=api_key)
    return genai.GenerativeModel("gemini-2.5-flash")


def _call_deepseek(messages: list, temperature: float = 0.3) -> str:
    """
    Call DeepSeek Chat via OpenRouter's OpenAI-compatible API.
    Requires OPENROUTER_API_KEY in environment.
    """
    from openai import OpenAI
    api_key = os.environ.get("OPENROUTER_API_KEY", "")
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY not set in .env")
    client = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=api_key,
        default_headers={
            "HTTP-Referer": "https://daplink.ai",
            "X-Title": "Daplink Dental Valuation",
        },
    )
    response = client.chat.completions.create(
        model="deepseek/deepseek-chat",
        messages=messages,
        temperature=temperature,
    )
    return response.choices[0].message.content


# ---------------------------------------------------------------------------
# LangChain + ChromaDB vector store
# ---------------------------------------------------------------------------

class _LocalEmbeddings:
    """
    Wraps ChromaDB's built-in ONNX MiniLM-L6-v2 embedding function in a
    LangChain-compatible Embeddings interface.  Runs locally — no API key needed.
    The model (~22 MB) is downloaded once and cached by ChromaDB on first use.
    """

    def __init__(self):
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
        self._fn = DefaultEmbeddingFunction()

    def embed_documents(self, texts: list) -> list:
        return [v.tolist() for v in self._fn(texts)]

    def embed_query(self, text: str) -> list:
        return self._fn([text])[0].tolist()


def build_vector_store(document_texts: list, document_labels: list):
    """
    Chunk documents with RecursiveCharacterTextSplitter (1 000 chars / 150 overlap),
    embed with ChromaDB's built-in ONNX MiniLM-L6-v2 (runs locally, no API key),
    and store in an in-memory ChromaDB collection via LangChain.

    Returns a LangChain Chroma object (has .as_retriever()), or None if the
    required packages are missing.
    """
    try:
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        from langchain_core.documents import Document as LCDocument
        from langchain_chroma import Chroma

        splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)

        lc_docs = []
        for label, text in zip(document_labels, document_texts):
            for chunk in splitter.split_text(text):
                lc_docs.append(LCDocument(page_content=chunk, metadata={"source": label}))

        if not lc_docs:
            return None

        return Chroma.from_documents(lc_docs, _LocalEmbeddings())

    except Exception:
        return None  # graceful degradation — callers fall back to full-text mode


# ---------------------------------------------------------------------------
# Extraction validation
# ---------------------------------------------------------------------------

def validate_extraction(fields: dict) -> list:
    """
    Sanity-check an extraction result. Returns a list of human-readable warnings.
    Catches the common failure where the Line 20 total is copied across many fields.
    """
    warnings = []

    skip = {"gross_revenue", "patient_refunds", "reported_net_income"}
    expense_vals = {k: v for k, v in fields.items() if k not in skip and v > 0}

    from collections import Counter
    value_counts = Counter(round(v, 2) for v in expense_vals.values())
    for val, count in value_counts.items():
        if count >= 3:
            culprits = [k for k, v in expense_vals.items() if round(v, 2) == val]
            warnings.append(
                f"Value ${val:,.0f} appears in {count} different fields "
                f"({', '.join(culprits[:5])}). This usually means the 'Other Deductions' "
                f"total was copied instead of itemized values. Re-check these."
            )

    rev = fields.get("gross_revenue", 0) - fields.get("patient_refunds", 0)
    if rev > 0:
        total_exp = sum(expense_vals.values())
        if total_exp > rev * 1.5:
            warnings.append(
                f"Total expenses (${total_exp:,.0f}) exceed 150% of revenue "
                f"(${rev:,.0f}). Likely double-counting or a bad extraction."
            )

    return warnings


# ---------------------------------------------------------------------------
# Financial extraction (Gemini-only — PDF vision is a Gemini native feature)
# ---------------------------------------------------------------------------

def extract_financials_from_text(
    text: str,
    year: int,
    form_type: str = "1120s",
) -> dict:
    """
    Extract financial fields from plain text using Gemini.
    Returns dict of {field_name: float} matching DAP_FIELD_MAP keys.
    """
    model = _get_gemini_client()
    prompt = build_extraction_prompt(year, form_type) + text
    response = model.generate_content(prompt)
    raw = response.text.strip()
    raw = re.sub(r"```(?:json)?", "", raw).strip().rstrip("`").strip()
    data = json.loads(raw)
    return {k: float(v) for k, v in data.items() if k in DAP_FIELD_MAP}


def extract_financials_from_pdf(
    pdf_bytes: bytes,
    year: int,
    form_type: str = "1120s",
) -> dict:
    """
    Extract financial fields from a PDF using Gemini's native file vision.
    Sends the PDF as base64 inline data — works on scanned/image-based PDFs.
    Returns dict of {field_name: float} matching DAP_FIELD_MAP keys.
    """
    import base64

    model = _get_gemini_client()
    prompt = build_extraction_prompt(year, form_type)
    pdf_b64 = base64.b64encode(pdf_bytes).decode()

    response = model.generate_content([
        {"text": prompt},
        {
            "inline_data": {
                "mime_type": "application/pdf",
                "data": pdf_b64,
            }
        }
    ])
    raw = response.text.strip()
    raw = re.sub(r"```(?:json)?", "", raw).strip().rstrip("`").strip()
    data = json.loads(raw)
    return {k: float(v) for k, v in data.items() if k in DAP_FIELD_MAP}


# ---------------------------------------------------------------------------
# Document Q&A  (LangChain RAG + model selector)
# ---------------------------------------------------------------------------

_BENCHMARKS = """Industry benchmarks for reference:
  - Staff salaries: 25–30% of revenue
  - Occupancy (rent + utilities): 6–10%
  - Dental supplies: 5–8%
  - Lab fees: 5–10%
  - Advertising/marketing: 2–5%
  - Hygiene production: 20–30% of total production
  - Profitability (pre-doctor comp): 30–40%"""


def ask_question_about_documents(
    question: str,
    document_texts: list,
    document_labels: list,
    chat_history: Optional[list] = None,
    model_name: str = "gemini",
    vector_store=None,
) -> str:
    """
    Free-form Q&A over uploaded practice documents.

    If vector_store (a Chroma object from build_vector_store) is provided, the
    function retrieves the 6 most relevant chunks via semantic similarity search
    and passes only those to the LLM.  Without a vector_store it falls back to
    stuffing the first 8 000 chars of each document — the original behaviour.

    Parameters
    ----------
    question        : user's question in plain English
    document_texts  : list of full document text strings
    document_labels : human-readable labels per document
    chat_history    : list of {"role": "user"|"model", "content": str} dicts
    model_name      : "gemini" (default) or "deepseek"
    vector_store    : optional Chroma instance from build_vector_store()
    """
    # --- Build context via RAG or full-text fallback ---
    if vector_store is not None:
        try:
            retriever = vector_store.as_retriever(search_kwargs={"k": 6})
            relevant = retriever.invoke(question)
            context_parts = [
                f"[{d.metadata.get('source', 'Document')}]\n{d.page_content}"
                for d in relevant
            ]
            context = "\n\n".join(context_parts)
        except Exception:
            # Fall back if retriever errors
            context_parts = [
                f"=== {label} ===\n{text[:8000]}"
                for label, text in zip(document_labels, document_texts)
            ]
            context = "\n".join(context_parts)
    else:
        context_parts = [
            f"=== {label} ===\n{text[:8000]}"
            for label, text in zip(document_labels, document_texts)
        ]
        context = "\n".join(context_parts)

    system_prompt = (
        "You are a dental practice financial analyst assistant for Daplink.ai.\n"
        "You have access to the following practice documents:\n\n"
        f"{context}\n\n"
        "Answer questions accurately and concisely. When citing numbers, reference "
        "which document and year they come from.\n"
        "If you calculate percentages or derived figures, show the calculation.\n"
        "If something is not in the documents, say so clearly — do not invent numbers.\n"
        f"{_BENCHMARKS}\n"
    )

    if model_name == "deepseek":
        messages = [{"role": "system", "content": system_prompt}]
        if chat_history:
            for msg in chat_history[-10:]:
                role = "assistant" if msg["role"] == "model" else "user"
                messages.append({"role": role, "content": msg["content"]})
        messages.append({"role": "user", "content": question})
        return _call_deepseek(messages)

    # --- Gemini path ---
    model = _get_gemini_flash()
    contents = []
    if chat_history:
        for msg in chat_history[-10:]:
            contents.append({"role": msg["role"], "parts": [msg["content"]]})
    contents.append({
        "role": "user",
        "parts": [system_prompt + "\n\nUser question: " + question],
    })
    return model.generate_content(contents).text


def summarize_practice_documents(
    document_texts: list,
    document_labels: list,
    model_name: str = "gemini",
) -> str:
    """
    Generate a 3–5 bullet plain-English summary of uploaded practice documents.
    Called automatically when documents are first loaded.

    model_name: "gemini" (default) or "deepseek"
    """
    context_parts = [
        f"=== {label} ===\n{text[:6000]}"
        for label, text in zip(document_labels, document_texts)
    ]
    context = "\n".join(context_parts)

    prompt = (
        "You are a dental practice financial analyst. Summarize the following "
        "practice documents in 3–5 concise bullet points. Focus on: revenue trend, "
        "profitability, any notable expenses, and the overall financial health signal. "
        "Use dollar amounts where available.\n\n"
        f"{context}\n\n"
        "Summary (bullet points only, no headers):"
    )

    if model_name == "deepseek":
        return _call_deepseek([{"role": "user", "content": prompt}])

    return _get_gemini_flash().generate_content(prompt).text


# ---------------------------------------------------------------------------
# Market intelligence helpers (used by pages/4_Market_Trends.py)
# ---------------------------------------------------------------------------

_MARKET_SYSTEM = (
    "You are a dental practice M&A analyst for Daplink.ai. "
    "Answer concisely with data where possible.\n"
    "Industry benchmarks: FFS practices sell at 70–85% of revenue. "
    "Typical SDE multiple: 1.5–2.5x. Cap rate: 20%."
)


def analyze_market_trends(headlines_text: str, model_name: str = "gemini") -> str:
    """
    Analyze a block of dental industry headlines and return valuation impact summary.
    model_name: "gemini" or "deepseek"
    """
    prompt = (
        "You are a dental practice M&A analyst for Daplink.ai.\n"
        "Analyze the following recent dental industry headlines and answer:\n"
        "1. What are the 2–3 dominant themes for dental practice buyers and sellers right now?\n"
        "2. How are these trends likely to affect practice valuations in the next 6–12 months?\n"
        "3. What should a practice owner do RIGHT NOW to maximize their exit value?\n\n"
        "Be specific, cite the headlines where relevant, and keep the response under 300 words.\n\n"
        f"Headlines:\n{headlines_text}"
    )

    if model_name == "deepseek":
        return _call_deepseek([
            {"role": "system", "content": _MARKET_SYSTEM},
            {"role": "user", "content": prompt},
        ])

    return _get_gemini_flash().generate_content(prompt).text


def market_chat_response(
    question: str,
    news_context: str,
    history: Optional[list] = None,
    model_name: str = "gemini",
) -> str:
    """
    Multi-turn market intelligence chat.
    news_context: newline-joined headline strings
    history: list of {"role": "user"|"model", "content": str}
    model_name: "gemini" or "deepseek"
    """
    system = (
        f"{_MARKET_SYSTEM}\n\n"
        f"Current market headlines for context:\n{news_context}"
    )

    if model_name == "deepseek":
        messages = [{"role": "system", "content": system}]
        if history:
            for msg in (history or [])[-8:]:
                role = "assistant" if msg["role"] == "model" else "user"
                messages.append({"role": role, "content": msg["content"]})
        messages.append({"role": "user", "content": question})
        return _call_deepseek(messages)

    # Gemini
    model = _get_gemini_flash()
    contents = []
    if history:
        for msg in (history or [])[-8:]:
            contents.append({"role": msg["role"], "parts": [msg["content"]]})
    contents.append({"role": "user", "parts": [system + "\n\n" + question]})
    return model.generate_content(contents).text


# ---------------------------------------------------------------------------
# PDF text extraction (fallback without Gemini vision)
# ---------------------------------------------------------------------------

def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    """
    Extract raw text from a PDF using pdfminer (no AI).
    Used as fallback or pre-processing step.
    """
    try:
        from pdfminer.high_level import extract_text_to_fp
        from pdfminer.layout import LAParams
        import io
        out = io.StringIO()
        extract_text_to_fp(io.BytesIO(pdf_bytes), out, laparams=LAParams())
        return out.getvalue()
    except ImportError:
        try:
            import pypdf
            import io
            reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception:
            return "[Could not extract text from PDF — install pdfminer.six or pypdf]"


# ---------------------------------------------------------------------------
# Standalone test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("RAG Engine — Standalone Test")
    print("Testing extraction prompt builder...")
    prompt = build_extraction_prompt(2023, "1120s")
    print(prompt[:800])
    print("\n... (prompt continues)")
    print("\nField map has", len(DAP_FIELD_MAP), "mapped fields")
    print("\nTo test full extraction, set GEMINI_API_KEY and call:")
    print("  extract_financials_from_text(your_pl_text, 2023)")
    print("\nTo test Q&A with RAG, call:")
    print("  vs = build_vector_store([text], ['2023 P&L'])")
    print("  ask_question_about_documents('What is lab fee %?', [text], ['2023 P&L'], vector_store=vs)")
    print("\nTo test DeepSeek, set OPENROUTER_API_KEY and pass model_name='deepseek'")
