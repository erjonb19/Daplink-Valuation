"""
pages/2_RAG_Document_QA.py
--------------------------
Upload practice documents, auto-extract financials, and ask questions in plain English.

NEW IN THIS VERSION
--------------------
  • LangChain + ChromaDB RAG — documents are chunked and embedded for semantic
    retrieval; the top-6 relevant chunks are passed to the LLM instead of the
    full document text.  Falls back to full-text mode if ChromaDB is unavailable.
  • Model selector — choose Gemini 2.5 Flash or DeepSeek Chat (via OpenRouter)
    for Q&A and summaries.  Extraction always uses Gemini (PDF vision).
  • SQLite persistence — save extracted financials to a local database and load
    them back in future sessions without re-uploading documents.
"""

from dotenv import load_dotenv
load_dotenv()

import streamlit as st
import sys, os, importlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Force-reload rag_engine if Streamlit's module cache has the old version
# (no build_vector_store means it was cached before the LangChain upgrade)
if 'rag_engine' in sys.modules and not hasattr(sys.modules['rag_engine'], 'build_vector_store'):
    importlib.reload(sys.modules['rag_engine'])

from rag_engine import (
    extract_text_from_pdf_bytes,
    extract_financials_from_text,
    extract_financials_from_pdf,
    ask_question_about_documents,
    summarize_practice_documents,
    build_vector_store,
    validate_extraction,
    DAP_FIELD_MAP,
)
from db import save_financials, load_financials, list_saved_practices, delete_practice

st.set_page_config(page_title="Document Q&A | Daplink", page_icon="📄", layout="wide")

st.markdown("""
<div style="background: linear-gradient(135deg, #3B2BDB 0%, #A855F7 100%);
     padding: 2rem; border-radius: 12px; margin-bottom: 1.5rem;">
  <h1 style="color:white; margin:0; font-size:2rem;">📄 Document Q&A + Auto-Extract</h1>
  <p style="color:rgba(255,255,255,0.85); margin:0.5rem 0 0 0;">
    Upload tax returns or P&amp;L statements. Ask questions or auto-extract financials into the valuation form.
  </p>
</div>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────
# Sidebar — model selector
# ─────────────────────────────────────────────
with st.sidebar:
    st.markdown("### AI Model")
    model_name = st.selectbox(
        "LLM for Q&A & Summaries",
        ["gemini", "deepseek"],
        format_func=lambda x: (
            "Gemini 2.5 Flash" if x == "gemini" else "DeepSeek Chat (OpenRouter)"
        ),
        key="rag_model_selector",
    )
    if model_name == "deepseek" and not os.environ.get("OPENROUTER_API_KEY"):
        st.warning("Set OPENROUTER_API_KEY in .env to use DeepSeek.")
    if model_name == "gemini" and not os.environ.get("GEMINI_API_KEY"):
        st.warning("Set GEMINI_API_KEY in .env to use Gemini.")

    st.caption("Extraction always uses Gemini (PDF vision).")

    st.divider()

    # RAG status indicator
    vs = st.session_state.get("vector_store")
    if vs is not None:
        st.success("ChromaDB index active")
        st.caption("Semantic retrieval enabled")
    else:
        st.info("Full-text mode")
        st.caption("Upload docs to build index")

# ─────────────────────────────────────────────
# Session state init
# ─────────────────────────────────────────────
if "docs" not in st.session_state:
    st.session_state["docs"] = []
if "chat_history" not in st.session_state:
    st.session_state["chat_history"] = []
if "prefilled_financials" not in st.session_state:
    st.session_state["prefilled_financials"] = {}
if "vector_store" not in st.session_state:
    st.session_state["vector_store"] = None
if "vector_store_key" not in st.session_state:
    st.session_state["vector_store_key"] = ()

# ─────────────────────────────────────────────
# Load from database (SQLite)
# ─────────────────────────────────────────────
saved = list_saved_practices()
if saved:
    with st.expander("💾 Load Saved Financials from Database", expanded=False):
        st.caption(f"{len(saved)} saved practice/year record(s) in local database.")
        options = [
            f"{r['practice_name']} — {r['tax_year']} ({r['field_count']} fields, saved {r['last_updated'][:10]})"
            for r in saved
        ]
        selected_idx = st.selectbox("Select a record to load", range(len(options)),
                                    format_func=lambda i: options[i], key="db_load_select")
        col_load, col_del = st.columns(2)
        if col_load.button("Load into Valuation Form", key="db_load_btn"):
            rec = saved[selected_idx]
            fields = load_financials(rec["practice_name"], rec["tax_year"])
            st.session_state["prefilled_financials"][rec["tax_year"]] = fields
            st.success(
                f"Loaded {len(fields)} fields for {rec['practice_name']} "
                f"({rec['tax_year']}) — go to the Valuation page."
            )
        if col_del.button("Delete Record", key="db_delete_btn"):
            rec = saved[selected_idx]
            delete_practice(rec["practice_name"], rec["tax_year"])
            st.success(f"Deleted {rec['practice_name']} {rec['tax_year']}.")
            st.rerun()

st.divider()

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
    pasted_text = st.text_area("Paste text here", height=200,
                               placeholder="Paste P&L or tax return text...")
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
            continue
        raw_bytes = f.read()
        if f.name.endswith(".pdf"):
            text = extract_text_from_pdf_bytes(raw_bytes)
        elif f.name.endswith(".docx"):
            try:
                import docx
                from io import BytesIO
                doc_obj = docx.Document(BytesIO(raw_bytes))
                text = "\n".join(p.text for p in doc_obj.paragraphs)
            except Exception:
                text = raw_bytes.decode("utf-8", errors="ignore")
        else:
            text = raw_bytes.decode("utf-8", errors="ignore")

        st.session_state["docs"].append({
            "label": label,
            "text": text,
            "year": doc_year,
            "raw_bytes": raw_bytes if f.name.endswith(".pdf") else None,
            "form_type": (
                "1120s" if "1120S" in doc_type
                else "1065" if "1065" in doc_type
                else "pl"
            ),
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
            st.session_state["vector_store"] = None
            st.session_state["vector_store_key"] = ()
            st.session_state["chat_history"] = []
            st.rerun()

    if st.button("Clear All Documents"):
        st.session_state["docs"] = []
        st.session_state["chat_history"] = []
        st.session_state["vector_store"] = None
        st.session_state["vector_store_key"] = ()
        st.rerun()

# ─────────────────────────────────────────────
# Build / rebuild ChromaDB vector store
# ─────────────────────────────────────────────
if st.session_state["docs"]:
    current_key = tuple(d["label"] for d in st.session_state["docs"])
    if current_key != st.session_state.get("vector_store_key"):
        with st.spinner("Building semantic search index (ChromaDB)..."):
            vs = build_vector_store(
                [d["text"] for d in st.session_state["docs"]],
                [d["label"] for d in st.session_state["docs"]],
            )
        st.session_state["vector_store"] = vs
        st.session_state["vector_store_key"] = current_key
        if vs is not None:
            st.toast("ChromaDB index ready — semantic retrieval active.", icon="🔍")
        else:
            st.toast("Full-text mode (set GEMINI_API_KEY to enable semantic search).", icon="📄")

# ─────────────────────────────────────────────
# AUTO-EXTRACT
# ─────────────────────────────────────────────
st.divider()
st.markdown("### 2. Auto-Extract Financials")
st.caption("Gemini reads the uploaded document and extracts all 28 DAP expense fields automatically.")

if not st.session_state["docs"]:
    st.info("Upload a document above to enable auto-extraction.")
else:
    extract_col, name_col = st.columns([2, 1])
    with extract_col:
        extract_doc = st.selectbox(
            "Select document to extract from",
            [d["label"] for d in st.session_state["docs"]],
        )
    with name_col:
        practice_name_input = st.text_input(
            "Practice name (for database)",
            value=extract_doc.split("—")[-1].strip().replace(".pdf", "").replace(".docx", "")
            if st.session_state["docs"] else "My Practice",
            help="Used as the key when saving to the local SQLite database.",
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
                    lbl = DAP_FIELD_MAP.get(k, {}).get("label", k)
                    (col_a if i % 2 == 0 else col_b).metric(lbl, f"${v:,.0f}")

                st.info("Go to the **Valuation** page — these values are now pre-loaded.")

                # Save to SQLite
                save_financials(practice_name_input, year, fields)
                st.success(
                    f"Saved to database as **{practice_name_input} / {year}**. "
                    "Load it again next session from the 'Load Saved Financials' panel above."
                )

            except Exception as e:
                st.error(f"Extraction failed: {e}")
                st.caption("Make sure GEMINI_API_KEY is set in your .env file.")

# ─────────────────────────────────────────────
# Q&A CHAT
# ─────────────────────────────────────────────
st.divider()
st.markdown("### 3. Ask Questions About Your Documents")

model_label = "Gemini 2.5 Flash" if model_name == "gemini" else "DeepSeek Chat"
vs_active = st.session_state.get("vector_store") is not None
rag_badge = "🔍 ChromaDB RAG" if vs_active else "📄 Full-text"
st.caption(f"Model: **{model_label}** · Retrieval: **{rag_badge}**")

if not st.session_state["docs"]:
    st.info("Upload documents above to start asking questions.")
else:
    # Auto-summary on first load
    if not st.session_state["chat_history"]:
        if st.button("📋 Summarize Uploaded Documents"):
            with st.spinner(f"Summarizing with {model_label}..."):
                try:
                    summary = summarize_practice_documents(
                        [d["text"] for d in st.session_state["docs"]],
                        [d["label"] for d in st.session_state["docs"]],
                        model_name=model_name,
                    )
                    st.session_state["chat_history"].append(
                        {"role": "model", "content": summary}
                    )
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
            with st.spinner(f"Retrieving context & querying {model_label}..."):
                try:
                    answer = ask_question_about_documents(
                        user_input,
                        [d["text"] for d in st.session_state["docs"]],
                        [d["label"] for d in st.session_state["docs"]],
                        chat_history=st.session_state["chat_history"][:-1],
                        model_name=model_name,
                        vector_store=st.session_state.get("vector_store"),
                    )
                    st.markdown(answer)
                    st.session_state["chat_history"].append(
                        {"role": "model", "content": answer}
                    )
                except Exception as e:
                    err = f"Error: {e}. Check API keys in .env."
                    st.error(err)
                    st.session_state["chat_history"].append(
                        {"role": "model", "content": err}
                    )

    if st.session_state["chat_history"]:
        if st.button("Clear Chat"):
            st.session_state["chat_history"] = []
            st.rerun()
