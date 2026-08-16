import os
import numpy as np
import faiss
import pickle
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer
from pathlib import Path
from .reranker import rerank_results

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_ROOT = SCRIPT_DIR.parent.parent
FAISS_INDEX_PATH = BACKEND_ROOT / "faiss_index"
FAISS_INDEX_FILE = str(FAISS_INDEX_PATH / "index.faiss")
FAISS_METADATA_FILE = str(FAISS_INDEX_PATH / "metadata.pkl")

EMBEDDING_MODEL_NAME = "BAAI/bge-m3"
LLM_MODEL = "gemini-2.5-pro"


# Load embedding model
try:
    embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME, device="cpu")
    print("Successfully imported embedding model")
except Exception as e:
    embedding_model = None
    print(f"Error in importing embedding model: {e}")

# Load FAISS index and metadata
faiss_index = None
metadata_store = None

try:
    faiss_index = faiss.read_index(FAISS_INDEX_FILE)
    with open(FAISS_METADATA_FILE, "rb") as f:
        metadata_store = pickle.load(f)
    print(f"Successfully loaded FAISS index ({faiss_index.ntotal} vectors)")
except Exception as e:
    print(f"Error in loading FAISS index: {e}")


def retrieve(query: str, n_results: int = 3, use_reranker: bool = True):
    """
    Retrieve top-k most similar documents from FAISS index with optional re-ranking.

    Args:
        query: Search query
        n_results: Number of results to return after re-ranking
        use_reranker: Whether to use cross-encoder re-ranking (default: True)

    Returns:
        Dict with documents, metadatas, and ids
    """
    try:
        query_embedding = embedding_model.encode(query, normalize_embeddings=True)
        query_vector = np.array([query_embedding], dtype=np.float32)

        # Retrieve more candidates from FAISS for re-ranking (2x)
        n_faiss = max(n_results * 2, 10)  # Get at least 10 candidates
        scores, indices = faiss_index.search(query_vector, n_faiss)

        # Build initial results
        documents = []
        metadatas = []
        ids = []

        for idx in indices[0]:
            if idx < len(metadata_store["documents"]):
                documents.append(metadata_store["documents"][idx])
                metadatas.append(metadata_store["metadatas"][idx])
                ids.append(metadata_store["ids"][idx])

        # Apply cross-encoder re-ranking if enabled
        if use_reranker and documents:
            documents, metadatas, ids, rerank_scores = rerank_results(
                query=query,
                documents=documents,
                metadatas=metadatas,
                ids=ids,
                top_k=n_results,
                score_threshold=0.0
            )

        # Trim to final n_results if re-ranker wasn't used
        documents = documents[:n_results]
        metadatas = metadatas[:n_results]
        ids = ids[:n_results]

        results = {
            "documents": [documents],
            "metadatas": [metadatas],
            "ids": [ids],
        }

    except Exception as e:
        print(f"Error in retrieval: {e}")
        results = {"documents": [[]], "metadatas": [[]], "ids": [[]]}

    return results
