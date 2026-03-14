import os
import numpy as np
import faiss
import pickle
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer
from pathlib import Path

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


def retrieve(query: str, n_results: int = 3):
    """Retrieve top-k most similar documents from FAISS index."""
    try:
        query_embedding = embedding_model.encode(query, normalize_embeddings=True)
        query_vector = np.array([query_embedding], dtype=np.float32)

        # Search FAISS index
        scores, indices = faiss_index.search(query_vector, n_results)

        # Build results in the same format as before
        documents = []
        metadatas = []
        ids = []

        for idx in indices[0]:
            if idx < len(metadata_store["documents"]):
                documents.append(metadata_store["documents"][idx])
                metadatas.append(metadata_store["metadatas"][idx])
                ids.append(metadata_store["ids"][idx])

        results = {
            "documents": [documents],
            "metadatas": [metadatas],
            "ids": [ids],
        }

    except Exception as e:
        print(f"Error in retrieval: {e}")
        results = {"documents": [[]], "metadatas": [[]], "ids": [[]]}

    return results
