# ⚖️ Legal RAG Pipeline

RAG-powered legal document analysis system built during my internship at **Laneway India**. Provides a semantic querying pipeline across Indian legal corpora, a conversational Q&A system, and complete user authentication.

## 💡 What it does

- 🔎 **RAG pipeline** using `bge-m3` embeddings and a **FAISS** vector index for high-precision semantic retrieval over legal documents
- 🤖 **Ollama phi-3 mini** for fast, local Q&A — follow-up questions about analysed documents get answered in real-time without API round-trips
- 📄 **OCR ingestion** — handles both digital and scanned PDFs using `pypdf` + `pytesseract`, so even photographed legal documents work
- 🧩 **Hierarchical chunking** — splits legal acts based on their actual structure (`CHAPTER`, `Section`, `(1)`, `(a)`) rather than naive fixed-size chunking
- 🧠 **Analysis via Gemini** — in-depth document analysis uses Gemini 2.5 Pro for high-accuracy summarisation and red-flag detection

## 🏗️ Architecture

```
User Document → OCR/PDF extraction → Hierarchical Chunking → bge-m3 Embeddings → FAISS Index
                                                                                      ↓
                        Query → bge-m3 Embedding → FAISS Retrieval → LLM (Gemini/phi-3) → Response
```

Two LLMs handle different tasks:
- **Gemini 2.5 Pro** (API) — one-time deep analysis of uploaded documents
- **phi-3 mini** (local, via Ollama) — low-latency conversational follow-ups

## 📁 Project structure

```
├── main.py
├── app/
│   ├── __init__.py         # Flask factory + blueprint registration
│   ├── config.py           # Environment-based config (dev/prod)
│   ├── extensions.py       # SQLAlchemy, JWT, Bcrypt init
│   ├── auth/               # Signup, login, email verification, JWT cookies
│   └── RAG/
│       ├── rag_service.py  # FAISS index loading + bge-m3 retrieval
│       ├── llm_service.py  # Gemini (analysis) + Ollama phi-3 (chat)
│       ├── routes.py       # Upload, analyze, chat API endpoints
│       └── services.py     # PDF text extraction (OCR + digital)
├── data/
│   ├── ingest.py           # PDF → chunks → embeddings → FAISS index
│   ├── fetch_pdf.py        # Download legal acts from web
│   └── view_db.py          # Inspect FAISS index contents
└── requirements.txt
```

## 🚀 Setup

### Prerequisites
- Python 3.10+
- [Ollama](https://ollama.com/) with `phi3:mini` pulled (`ollama pull phi3:mini`)
- Tesseract + Poppler for OCR: `brew install tesseract poppler`

### ▶️ Install and run

```bash
pip install -r requirements.txt

# Download the embedding model
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-m3')"

# Ingest legal PDFs into FAISS
python data/ingest.py

# Configure secrets
cp .env.example .env  # Fill in API keys, DB URL, etc.

# Run
export FLASK_APP=main.py
flask run
```

### 🔑 Environment variables

The `.env` file needs:
- `DATABASE_URL` — Supabase Postgres connection string
- `GEMINI_API_KEY` — for document analysis
- `JWT_SECRET_KEY`, `SECRET_KEY` — Flask session security
- `MAIL_USERNAME`, `MAIL_PASSWORD` — for email verification

## 🔧 Tech stack

Flask · SQLAlchemy · FAISS · bge-m3 (sentence-transformers) · Gemini 2.5 Pro · Ollama (phi-3 mini) · pypdf · pytesseract · Supabase (Postgres) · Flask-JWT-Extended
