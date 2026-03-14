import os
import numpy as np
import faiss
import pickle
from dotenv import load_dotenv

# --- Configuration ---
FAISS_INDEX_PATH = "./faiss_index"
FAISS_INDEX_FILE = os.path.join(FAISS_INDEX_PATH, "index.faiss")
FAISS_METADATA_FILE = os.path.join(FAISS_INDEX_PATH, "metadata.pkl")

# --- Load API Key ---
load_dotenv()

def view_database_contents():
    """Loads a FAISS index and prints its contents."""
    print(f"Loading FAISS index from: {FAISS_INDEX_PATH}")
    
    try:
        # 1. Load FAISS index
        index = faiss.read_index(FAISS_INDEX_FILE)
        print(f"FAISS index loaded — {index.ntotal} vectors, dimension {index.d}")

        # 2. Load metadata
        with open(FAISS_METADATA_FILE, "rb") as f:
            metadata_store = pickle.load(f)

        all_documents = metadata_store["documents"]
        all_metadatas = metadata_store["metadatas"]
        
        print(f"\n--- Database contains {len(all_documents)} entries. ---\n")
        
        # 3. Print each entry
        for i, (metadata, document) in enumerate(zip(all_metadatas, all_documents)):
            print(f"--- Entry {i+1} ---")
            print(f"Metadata: {metadata}")
            # Print the first 150 characters of the document content for brevity
            print(f"Content: {document[:150]}...")
            print("-" * 20 + "\n")

    except Exception as e:
        print(f"An error occurred: {e}")
        print("Please ensure the FAISS index directory exists and is not corrupted.")

# --- Run the script ---
if __name__ == "__main__":
    view_database_contents()