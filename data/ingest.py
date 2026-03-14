import os
import numpy as np
import faiss
import pickle
from dotenv import load_dotenv
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.document_loaders import PyPDFLoader
from sentence_transformers import SentenceTransformer
from pathlib import Path

print("Loading environment variables...")
load_dotenv()

# --- 1. CONFIGURATION ---
FAISS_INDEX_PATH = "faiss_index"
FAISS_INDEX_FILE = os.path.join(FAISS_INDEX_PATH, "index.faiss")
FAISS_METADATA_FILE = os.path.join(FAISS_INDEX_PATH, "metadata.pkl")
PDF_SOURCE_DIR = "data/All_Acts_PDFs"

# Load the local model (runs once)
print("Loading bge-m3 model... (This may take a moment)")
EMBEDDING_MODEL = SentenceTransformer('BAAI/bge-m3', device='cpu')
EMBEDDING_DIM = 1024  # bge-m3 output dimension
print("Model loaded.")

def main():
    print("--- Starting Intelligent Ingestion Process ---")
    
    os.makedirs(FAISS_INDEX_PATH, exist_ok=True)
    
    # Initialise FAISS index (Inner Product for cosine similarity with normalised vectors)
    index = faiss.IndexFlatIP(EMBEDDING_DIM)
    
    # Store metadata (documents, sources, ids) separately
    all_documents = []
    all_metadatas = []
    all_ids = []
    
    # --- 2. THE "HIERARCHICAL CHUNKER" UPGRADE ---
    # This is the new, "smart" splitter based on your uploaded PDFs.
    # It respects the legal document structure.
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=2000,  # Increased size to try and keep full sections
        chunk_overlap=200, # Overlap to maintain context between chunks
        
        # This is the HIERARCHY of separators, from most important to least.
        separators=[
            r"\nCHAPTER [IVXLCDM]+\n", # "CHAPTER I", "CHAPTER II"
            r"\n\d{1,3}\.\s",          # "1. ", "2. ", "10. ", "13A. "
            r"\n\(\d{1,2}\)\s",        # "(1) ", "(2) ", "(10) "
            r"\n\([a-z]\)\s",          # "(a) ", "(b) "
            "\n\n",                    # Paragraphs
            "\n",                      # Lines
            " "                        # Words
        ],
        is_separator_regex=True, # We are using regex in our separators
    )
    # --- END OF UPGRADE ---
    
    pdf_dir = Path(PDF_SOURCE_DIR)
    pdf_files = list(pdf_dir.glob("*.pdf"))
    
    if not pdf_files:
        print(f"No PDF files found in directory: {PDF_SOURCE_DIR}")
        return

    print(f"Found {len(pdf_files)} PDF files to process.")
    
    total_chunks_processed = 0

    for pdf_file in pdf_files:
        print(f"\n--- Processing: {pdf_file.name} ---")
        
        try:
            loader = PyPDFLoader(str(pdf_file))
            pages = loader.load_and_split(text_splitter)
            
            if not pages:
                print(f"No text extracted from {pdf_file.name}. Skipping.")
                continue

            print(f"Split into {len(pages)} semantic chunks.")
            
            texts = [chunk.page_content for chunk in pages]
            
            # Add the source filename as metadata (critical for citations)
            metadatas = [
                {
                    # Get just the filename (e.g., "197504.pdf")
                    "source": Path(chunk.metadata.get('source', str(pdf_file.name))).name,
                    "page": chunk.metadata.get('page', 0)
                } 
                for chunk in pages
            ]
            
            # Create unique IDs
            ids = [f"{pdf_file.name}_chunk_{i}" for i in range(len(pages))]
            
            # Generate embeddings
            print(f"Generating embeddings for {len(texts)} chunks...")
            embeddings = EMBEDDING_MODEL.encode(texts, normalize_embeddings=True)
            
            # Add to FAISS index
            embeddings_np = np.array(embeddings, dtype=np.float32)
            index.add(embeddings_np)
            
            # Store metadata
            all_documents.extend(texts)
            all_metadatas.extend(metadatas)
            all_ids.extend(ids)
            
            print(f"Successfully processed and stored {pdf_file.name}.")
            total_chunks_processed += len(pages)

        except Exception as e:
            # This ensures one corrupt PDF doesn't stop the whole process
            print(f"!!!!!!!! FAILED to process {pdf_file.name}: {e} !!!!!")
            print("Skipping this file.")

    # Save FAISS index and metadata to disk
    faiss.write_index(index, FAISS_INDEX_FILE)
    
    metadata_store = {
        "documents": all_documents,
        "metadatas": all_metadatas,
        "ids": all_ids,
    }
    with open(FAISS_METADATA_FILE, "wb") as f:
        pickle.dump(metadata_store, f)

    print("\n--- Ingestion Complete ---")
    print(f"Total chunks processed: {total_chunks_processed}")
    print(f"FAISS index saved to: {FAISS_INDEX_FILE}")
    print(f"Metadata saved to: {FAISS_METADATA_FILE}")
    print(f"Vector Database setup is now COMPLETE.")

if __name__ == "__main__":
    main()