"""
pages/2_RAG_Document_QA.py
--------------------------
Upload practice documents and ask questions in plain English.
Gemini reads the documents and answers with citations.

SUPPORTED UPLOADS:
  - Tax returns (1120S, 1065) as PDF
  - QuickBooks P&L as PDF or DOCX
  - PMS Practice Analysis reports (Eaglesoft, Dentrix, etc.) as PDF
  - Any financial PDF

TWO FEATURES ON THIS PAGE:
  1. AUTO-EXTRACT → Pre-fills the valuation form
     Upload a tax return PDF and click "Extract Financials"
     → Gemini reads line numbers from DAP_FIELD_MAP and returns a JSON
     → Saves to st.session_state["prefilled_financials"][year]
     → User can go to the Valuation page and values are pre-populated

  2. Q&A CHAT
     Upload one or more documents, then ask anything:
     - "What was lab fee % in 2022?"
     - "Is the collection rate healthy?"
     - "How does 2023 revenue compare to 2022?"
     - "What are the biggest overhead drivers?"

HOW TO TEST:
  1. Run the app: streamlit run Home.py → navigate to "RAG Document Q&A"
  2. Upload any dental P&L PDF
  3. Click "Summarize Documents" — should get a 3–5 bullet summary
  4. Type "What is net income?" in the chat box — should return a dollar figure
  5. Click "Extract Financials" — should return a JSON dict of line items

WITHOUT A PDF:
  Paste text directly into the "Paste document text" expander as a fallback.
"""

from dotenv import load_dotenv
load_dotenv()


import streamlit as st
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rag_engine import (
    extract_text_from_pdf_bytes,
    extract_financials_from_text,
    extract_financials_from_pdf,
    ask_question_about_documents,
    summarize_practice_documents,
    DAP_FIELD_MAP,
)

st.set_page_config(page_title="Document Q&A | Daplink", page_icon="📄", layout="wide")

st.markdown("""
<div style="background: linear-gradient(135deg, #3B2BDB 0%, #A855F7 100%);
     padding: 2rem; border-radius: 12px; margin-bottom: 1.5rem;">
  <h1 style="color:white; margin:0; font-size:2rem;">📄 Document Q&A + Auto-Extract</h1>
  <p style="color:rgba(255,255,255,0.85); margin:0.5rem 0 0 0;">
    Upload tax returns or P&L statements. Ask questions or auto-extract financials into the valuation form.
  </p>
</div>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────
# Session state init
# ─────────────────────────────────────────────
if "docs" not in st.session_state:
    st.session_state["docs"] = []          # list of {label, text, year}
if "chat_history" not in st.session_state:
    st.session_state["chat_history"] = []
if "prefilled_financials" not in st.session_state:
    st.session_state["prefilled_financials"] = {}

# ─────────────────────────────────────────────
# Document upload area
# ─────────────────────────────────────────────
st.markdown("### 1. Upload Documents")
col_upload, col_meta = st.columns([2, 1])

with col_upload:
    uploaded_files = st.file_uploader(
        "Upload PDF, DOCX, or TXT files",
        type=["pdf", "docx", "txt"],
        accept_multiple_files=True,
        help="Tax returns, P&L statements, PMS reports — any financial document."
    )

with col_meta:
    doc_year = st.number_input("Document Year", 2018, 2026, 2023, 1)
    doc_type = st.selectbox("Document Type", [
        "Tax Return (1120S)",
        "Tax Return (1065)",
        "QuickBooks P&L",
        "PMS Practice Report",
        "Other Financial Document",
    ])

# Text paste fallback
with st.expander("Or paste document text directly"):
    pasted_text = st.text_area("Paste text here", height=200, placeholder="Paste P&L or tax return text...")
    paste_label = st.text_input("Label for pasted text", f"{doc_year} Pasted Document")
    if st.button("Add Pasted Text") and pasted_text:
        st.session_state["docs"].append({
            "label": paste_label,
            "text": pasted_text,
            "year": doc_year,
        })
        st.success(f"Added: {paste_label}")

# Process uploaded files
if uploaded_files:
    for f in uploaded_files:
        label = f"{doc_year} — {f.name}"
        if any(d["label"] == label for d in st.session_state["docs"]):
            continue   # already added
        raw_bytes = f.read()
        if f.name.endswith(".pdf"):
            text = extract_text_from_pdf_bytes(raw_bytes)
        elif f.name.endswith(".docx"):
            try:
                import docx
                from io import BytesIO
                doc = docx.Document(BytesIO(raw_bytes))
                text = "\n".join(p.text for p in doc.paragraphs)
            except Exception:
                text = raw_bytes.decode("utf-8", errors="ignore")
        else:
            text = raw_bytes.decode("utf-8", errors="ignore")

        st.session_state["docs"].append({
            "label": label,
            "text": text,
            "year": doc_year,
            "raw_bytes": raw_bytes if f.name.endswith(".pdf") else None,
            "form_type": "1120s" if "1120S" in doc_type else "1065" if "1065" in doc_type else "pl",
        })
        st.success(f"Loaded: {label} ({len(text):,} chars extracted)")

# Show loaded documents
if st.session_state["docs"]:
    st.markdown(f"**{len(st.session_state['docs'])} document(s) loaded:**")
    for i, doc in enumerate(st.session_state["docs"]):
        col_doc, col_rm = st.columns([5, 1])
        col_doc.markdown(f"- {doc['label']} ({len(doc['text']):,} chars)")
        if col_rm.button("Remove", key=f"rm_{i}"):
            st.session_state["docs"].pop(i)
            st.rerun()

    if st.button("Clear All Documents"):
        st.session_state["docs"] = []
        st.session_state["chat_history"] = []
        st.rerun()

# ─────────────────────────────────────────────
# AUTO-EXTRACT
# ─────────────────────────────────────────────
st.divider()
st.markdown("### 2. Auto-Extract Financials")
st.caption("Gemini reads the uploaded document and extracts all 28 DAP expense fields automatically.")

if not st.session_state["docs"]:
    st.info("Upload a document above to enable auto-extraction.")
else:
    extract_doc = st.selectbox(
        "Select document to extract from",
        [d["label"] for d in st.session_state["docs"]],
    )

    if st.button("🔍 Extract Financials", type="primary"):
        doc = next(d for d in st.session_state["docs"] if d["label"] == extract_doc)
        with st.spinner("Gemini is reading the document and extracting line items..."):
            try:
                form_type = doc.get("form_type", "1120s")
                year = doc["year"]
                if doc.get("raw_bytes"):
                    fields = extract_financials_from_pdf(doc["raw_bytes"], year, form_type)
                else:
                    fields = extract_financials_from_text(doc["text"], year, form_type)

                st.session_state["prefilled_financials"][year] = fields
                st.success(f"Extracted {len(fields)} fields for tax year {year}.")

                # Validate the extraction and surface any warnings
                from rag_engine import validate_extraction
                warnings = validate_extraction(fields)
                for w in warnings:
                    st.warning(f"⚠ {w}")
                if not warnings:
                    st.caption("✓ Validation passed — values look distinct and consistent.")

                # Show extracted values
                st.markdown("**Extracted Fields:**")
                col_a, col_b = st.columns(2)
                items = list(fields.items())
                for i, (k, v) in enumerate(items):
                    label = DAP_FIELD_MAP.get(k, {}).get("label", k)
                    (col_a if i % 2 == 0 else col_b).metric(label, f"${v:,.0f}")

                st.info("Go to the **Valuation** page — these values are now pre-loaded.")
            except Exception as e:
                st.error(f"Extraction failed: {e}")
                st.caption("Make sure GEMINI_API_KEY is set in your .env file.")

# ─────────────────────────────────────────────
# Q&A CHAT
# ─────────────────────────────────────────────
st.divider()
st.markdown("### 3. Ask Questions About Your Documents")

if not st.session_state["docs"]:
    st.info("Upload documents above to start asking questions.")
else:
    # Show auto-summary on first load
    if not st.session_state["chat_history"]:
        if st.button("📋 Summarize Uploaded Documents"):
            with st.spinner("Summarizing..."):
                try:
                    summary = summarize_practice_documents(
                        [d["text"] for d in st.session_state["docs"]],
                        [d["label"] for d in st.session_state["docs"]],
                    )
                    st.session_state["chat_history"].append({"role": "model", "content": summary})
                except Exception as e:
                    st.error(f"Summarization failed: {e}")

    # Chat history display
    for msg in st.session_state["chat_history"]:
        role = "assistant" if msg["role"] == "model" else "user"
        with st.chat_message(role):
            st.markdown(msg["content"])

    # Example questions
    st.markdown("**Try asking:**")
    example_questions = [
        "What is lab fee as a percent of revenue?",
        "How does 2023 revenue compare to 2022?",
        "Is the collection rate healthy?",
        "What are the biggest overhead categories?",
        "What was net income in the most recent year?",
    ]
    example_cols = st.columns(len(example_questions))
    for col, q in zip(example_cols, example_questions):
        if col.button(q, key=f"eq_{q[:20]}"):
            st.session_state["pending_question"] = q

    # Chat input
    user_input = st.chat_input("Ask anything about the uploaded documents...")
    if "pending_question" in st.session_state:
        user_input = st.session_state.pop("pending_question")

    if user_input:
        st.session_state["chat_history"].append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.markdown(user_input)

        with st.chat_message("assistant"):
            with st.spinner("Reading documents..."):
                try:
                    answer = ask_question_about_documents(
                        user_input,
                        [d["text"] for d in st.session_state["docs"]],
                        [d["label"] for d in st.session_state["docs"]],
                        chat_history=st.session_state["chat_history"][:-1],
                    )
                    st.markdown(answer)
                    st.session_state["chat_history"].append({"role": "model", "content": answer})
                except Exception as e:
                    err = f"Error: {e}. Check that GEMINI_API_KEY is set."
                    st.error(err)
                    st.session_state["chat_history"].append({"role": "model", "content": err})

    if st.session_state["chat_history"]:
        if st.button("Clear Chat"):
            st.session_state["chat_history"] = []
            st.rerun()