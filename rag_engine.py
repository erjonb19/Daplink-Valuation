"""
rag_engine.py
-------------
Document ingestion and RAG (Retrieval-Augmented Generation) layer.
Powered by Gemini 2.5 Flash via the google-genai SDK.

TWO MODES:
  1. AUTO-EXTRACT  — upload a tax return PDF or P&L and we extract the 28
                     DAP Mapping expense fields automatically using Gemini.
                     Returns a dict that pre-populates the valuation form.
  2. Q&A           — after ingesting one or more documents, ask free-form
                     questions ("What was lab fee % in 2022?", "Is the
                     collection rate healthy?") and get cited answers.

DOCUMENT TYPES SUPPORTED:
  - IRS Form 1120S (S-Corp tax return — most common for dental practices)
  - IRS Form 1065  (Partnership return)
  - QuickBooks P&L export (PDF or DOCX)
  - Patterson/Eaglesoft PMS Practice Analysis report (PDF)
  - Any PDF or text financial document

FIELD MAPPING:
  The DAP Mapping from DAP_Mapping.xlsx maps each expense category to its
  IRS form line number. Gemini is prompted with those line numbers so it
  can locate the right field even in a scanned PDF.

HOW TO TEST:
  python rag_engine.py
  → runs a demo extraction on the SDE_Alg.docx text (no PDF needed)
  → prints the extracted fields to console

  For real testing: call extract_financials_from_pdf(pdf_bytes, year)
  with any dental practice tax return PDF.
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
# Sourced from DAP_Mapping.xlsx (the field mapping file uploaded to the project)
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
    Build the Gemini prompt for extracting financial fields from a tax return
    or P&L document. Includes the IRS line numbers from DAP_FIELD_MAP so the
    model knows exactly where to look.

    form_type: "1120s", "1065", or "pl" (profit & loss)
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
# Gemini API calls
# ---------------------------------------------------------------------------

def _get_gemini_client():
    """Initialize Gemini client. Reads GEMINI_API_KEY from environment."""
    if not GENAI_AVAILABLE:
        raise ImportError("google-generativeai not installed. Run: pip install google-generativeai")
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable not set.")
    genai.configure(api_key=api_key)
    return genai.GenerativeModel(
        "gemini-2.5-flash-lite",
        generation_config={"temperature": 0.1},   # low temp for extraction accuracy
    )


def validate_extraction(fields: dict) -> list[str]:
    """
    Sanity-check an extraction result and return a list of human-readable
    warnings. Catches the common failure mode where the same dollar value
    gets copied across many different expense categories (a sign the model
    grabbed the Line 20 "Other Deductions" total instead of itemized values).

    HOW TO TEST:
      bad = {"advertising": 237299.0, "insurance": 237299.0, "lab_fees": 237299.0}
      warnings = validate_extraction(bad)
      print(warnings)   # should warn about the repeated 237,299 value
    """
    warnings = []

    # Expense fields only (exclude revenue/income/refunds)
    skip = {"gross_revenue", "patient_refunds", "reported_net_income"}
    expense_vals = {k: v for k, v in fields.items() if k not in skip and v > 0}

    # Count how often each value appears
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

    # Net income sanity: revenue minus total expenses should be in the ballpark
    rev = fields.get("gross_revenue", 0) - fields.get("patient_refunds", 0)
    if rev > 0:
        total_exp = sum(expense_vals.values())
        if total_exp > rev * 1.5:
            warnings.append(
                f"Total expenses (${total_exp:,.0f}) exceed 150% of revenue "
                f"(${rev:,.0f}). Likely double-counting or a bad extraction."
            )

    return warnings


def extract_financials_from_text(
    text: str,
    year: int,
    form_type: str = "1120s",
) -> dict:
    """
    Extract financial fields from plain text (already-extracted PDF text).

    Returns dict with field names matching YearFinancials dataclass fields.
    All values are floats.

    HOW TO TEST:
      text = open("my_pl.txt").read()
      fields = extract_financials_from_text(text, 2023)
      print(fields["gross_revenue"])
    """
    model = _get_gemini_client()
    prompt = build_extraction_prompt(year, form_type) + text
    response = model.generate_content(prompt)
    raw = response.text.strip()
    # Strip any accidental markdown fences
    raw = re.sub(r"```(?:json)?", "", raw).strip().rstrip("`").strip()
    data = json.loads(raw)
    # Ensure all values are floats
    return {k: float(v) for k, v in data.items() if k in DAP_FIELD_MAP}


def extract_financials_from_pdf(
    pdf_bytes: bytes,
    year: int,
    form_type: str = "1120s",
) -> dict:
    """
    Extract financial fields from a PDF file (bytes).
    Sends the PDF directly to Gemini as a file part.

    HOW TO TEST:
      with open("tax_return.pdf", "rb") as f:
          fields = extract_financials_from_pdf(f.read(), 2023)
      print(fields)
    """
    import google.generativeai as genai_module

    model = _get_gemini_client()
    prompt = build_extraction_prompt(year, form_type)

    # Upload PDF as inline data
    import base64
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


def ask_question_about_documents(
    question: str,
    document_texts: list[str],
    document_labels: list[str],
    chat_history: Optional[list] = None,
) -> str:
    """
    Free-form Q&A over one or more uploaded practice documents.
    This is the RAG page chat interface.

    INPUTS:
      question         — user's question in plain English
      document_texts   — list of extracted text strings (one per document)
      document_labels  — list of human-readable labels ("2022 Tax Return", etc.)
      chat_history     — list of {"role": "user"|"model", "content": str} dicts
                         for multi-turn conversation

    RETURNS: Gemini's answer as a string.

    HOW TO TEST:
      texts = ["Net revenue: $1,049,555. Lab fees: $76,114. Staff salaries: $224,048."]
      labels = ["2021 P&L"]
      answer = ask_question_about_documents("What is the lab fee as a percent of revenue?", texts, labels)
      print(answer)  # should say ~7.3%
    """
    model = _get_gemini_client()

    # Build context block
    context_parts = []
    for label, text in zip(document_labels, document_texts):
        context_parts.append(f"=== {label} ===\n{text[:8000]}\n")   # cap per-doc at 8K chars
    context = "\n".join(context_parts)

    system_prompt = f"""You are a dental practice financial analyst assistant for Daplink.ai.
You have access to the following practice documents:

{context}

Answer questions accurately and concisely. When citing numbers, reference which document and year they come from.
If you calculate percentages or derived figures, show the calculation.
If something is not in the documents, say so clearly — do not invent numbers.
Industry benchmarks for reference:
  - Staff salaries: 25–30% of revenue
  - Occupancy (rent + utilities): 6–10%
  - Dental supplies: 5–8%
  - Lab fees: 5–10%
  - Advertising/marketing: 2–5%
  - Hygiene production: 20–30% of total production
  - Profitability (pre-doctor comp): 30–40%
"""

    # Multi-turn: build conversation
    contents = []
    if chat_history:
        for msg in chat_history[-10:]:   # last 10 turns max
            contents.append({
                "role": msg["role"],
                "parts": [msg["content"]],
            })

    contents.append({
        "role": "user",
        "parts": [system_prompt + "\n\nUser question: " + question],
    })

    response = model.generate_content(contents)
    return response.text


def summarize_practice_documents(
    document_texts: list[str],
    document_labels: list[str],
) -> str:
    """
    Generate a plain-English summary of the uploaded practice documents.
    Called automatically when documents are first uploaded to give the user
    an orientation before they start asking questions.

    HOW TO TEST:
      summary = summarize_practice_documents(["Revenue: $1M, Net income: $400K"], ["2023 P&L"])
      print(summary)
    """
    model = _get_gemini_client()

    context_parts = []
    for label, text in zip(document_labels, document_texts):
        context_parts.append(f"=== {label} ===\n{text[:6000]}\n")
    context = "\n".join(context_parts)

    prompt = f"""You are a dental practice financial analyst. Summarize the following practice documents in 3–5 concise bullet points. Focus on: revenue trend, profitability, any notable expenses, and the overall financial health signal. Use dollar amounts where available.

{context}

Summary (bullet points only, no headers):"""

    response = model.generate_content(prompt)
    return response.text


# ---------------------------------------------------------------------------
# PDF text extraction (fallback without Gemini vision)
# ---------------------------------------------------------------------------

def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    """
    Extract raw text from a PDF using pdfminer (no AI).
    Used as fallback or pre-processing step before sending to Gemini.

    HOW TO TEST:
      with open("my_doc.pdf", "rb") as f:
          text = extract_text_from_pdf_bytes(f.read())
      print(text[:500])
    """
    try:
        from pdfminer.high_level import extract_text_to_fp
        from pdfminer.layout import LAParams
        import io
        out = io.StringIO()
        extract_text_to_fp(io.BytesIO(pdf_bytes), out, laparams=LAParams())
        return out.getvalue()
    except ImportError:
        # Fallback: try pypdf
        try:
            import pypdf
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
    print("\nTo test Q&A, call:")
    print("  ask_question_about_documents('What is lab fee %?', [text], ['2023 P&L'])")