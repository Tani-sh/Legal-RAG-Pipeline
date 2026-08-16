# Legal RAG Pipeline v1.0 (Original)

This is the original version before v2.0 enhancements.

## What's Included

- `main.py` - Flask entry point
- `requirements.txt` - Original dependencies
- `app_RAG_rag_service.py` - Original FAISS retrieval (no re-ranker)
- `app_RAG_routes.py` - Original Flask routes (no metrics)

## Features

✅ Base RAG with FAISS + bge-m3 embeddings
✅ Hierarchical chunking for legal documents
✅ PDF ingestion with OCR support
✅ Gemini 2.5 Pro for document analysis
✅ Ollama phi-3 mini for chat
✅ User authentication with JWT
✅ Redis caching

## Limitations (addressed in v2.0)

❌ No retrieval re-ranking
❌ No evaluation metrics
❌ Flask only (no async)
❌ No observability/metrics

See v2.0 for improvements!
