"""
Cross-encoder re-ranker for improving retrieval quality.
Uses sentence-transformers cross-encoder to score and re-rank FAISS results.
"""

import numpy as np
from sentence_transformers import CrossEncoder
from typing import List, Dict, Tuple

# Load the cross-encoder model (runs once on module import)
try:
    reranker_model = CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2', device='cpu')
    print("✓ Cross-encoder re-ranker loaded successfully")
except Exception as e:
    reranker_model = None
    print(f"⚠️ Warning: Cross-encoder re-ranker failed to load: {e}")


def rerank_results(
    query: str,
    documents: List[str],
    metadatas: List[Dict],
    ids: List[str],
    top_k: int = 3,
    score_threshold: float = 0.0
) -> Tuple[List[str], List[Dict], List[str], List[float]]:
    """
    Re-rank retrieval results using a cross-encoder model.

    Args:
        query: The search query
        documents: List of retrieved document chunks
        metadatas: List of metadata for each document
        ids: List of document IDs
        top_k: Number of top results to return after re-ranking
        score_threshold: Minimum cross-encoder score to include (0-1)

    Returns:
        Tuple of (reranked_documents, reranked_metadatas, reranked_ids, scores)
    """

    if not reranker_model:
        print("⚠️ Re-ranker not available, returning original results")
        return documents[:top_k], metadatas[:top_k], ids[:top_k], [1.0] * min(top_k, len(documents))

    if not documents:
        return [], [], [], []

    try:
        # Create pairs of (query, document) for cross-encoder scoring
        query_document_pairs = [[query, doc] for doc in documents]

        # Score all pairs
        scores = reranker_model.predict(query_document_pairs, normalize_scores=True)

        # Create ranked list with scores
        ranked = sorted(
            zip(documents, metadatas, ids, scores),
            key=lambda x: x[3],
            reverse=True
        )

        # Filter by threshold and take top_k
        filtered = [
            (doc, meta, doc_id, score)
            for doc, meta, doc_id, score in ranked
            if score >= score_threshold
        ]

        # Take top_k
        ranked_tuples = filtered[:top_k]

        if not ranked_tuples:
            # If threshold filtered everything out, return top_k anyway
            ranked_tuples = ranked[:top_k]

        # Unzip
        reranked_docs = [item[0] for item in ranked_tuples]
        reranked_metas = [item[1] for item in ranked_tuples]
        reranked_ids = [item[2] for item in ranked_tuples]
        reranked_scores = [float(item[3]) for item in ranked_tuples]

        print(f"✓ Re-ranked {len(documents)} docs → top {len(reranked_docs)} (scores: {reranked_scores})")

        return reranked_docs, reranked_metas, reranked_ids, reranked_scores

    except Exception as e:
        print(f"⚠️ Re-ranking failed: {e}, returning original results")
        return documents[:top_k], metadatas[:top_k], ids[:top_k], [1.0] * min(top_k, len(documents))
