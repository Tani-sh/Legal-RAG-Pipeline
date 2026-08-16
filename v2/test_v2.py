#!/usr/bin/env python3
"""
Quick test script to verify all v2.0 improvements are working.
Run this to validate your setup before deployment.
"""

import os
import sys
import json
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

def test_section(title: str):
    """Print a test section header."""
    print(f"\n{'='*60}")
    print(f"✓ {title}")
    print(f"{'='*60}")

def test_imports():
    """Test that all new modules can be imported."""
    test_section("Testing Imports")

    try:
        print("  Importing reranker...", end=" ")
        from app.RAG.reranker import rerank_results
        print("✓")
    except ImportError as e:
        print(f"✗ {e}")
        return False

    try:
        print("  Importing metrics...", end=" ")
        from app.metrics import measure_latency, get_recorder
        print("✓")
    except ImportError as e:
        print(f"✗ {e}")
        return False

    try:
        print("  Importing eval harness...", end=" ")
        from eval.eval_harness import EvalHarness
        print("✓")
    except ImportError as e:
        print(f"✗ {e}")
        return False

    try:
        print("  Importing FastAPI main...", end=" ")
        import fastapi_main
        print("✓")
    except ImportError as e:
        print(f"✗ {e}")
        return False

    return True

def test_reranker():
    """Test re-ranker with mock data."""
    test_section("Testing Cross-Encoder Re-Ranker")

    from app.RAG.reranker import rerank_results

    query = "What are the penalties for breach of contract?"
    documents = [
        "The penalties for breach are outlined in Section 73 of the Indian Contract Act.",
        "Weather conditions affect crop yield significantly.",
        "In cases of breach, compensation is calculated as per agreed terms.",
        "The monsoon season brings heavy rainfall.",
    ]
    metadatas = [{"source": f"doc_{i}.pdf"} for i in range(len(documents))]
    ids = [f"id_{i}" for i in range(len(documents))]

    try:
        docs, metas, ids_out, scores = rerank_results(
            query=query,
            documents=documents,
            metadatas=metadatas,
            ids=ids,
            top_k=2
        )

        print(f"  Query: '{query}'")
        print(f"  Reranked {len(documents)} docs → top {len(docs)}")
        for i, (doc, score) in enumerate(zip(docs, scores)):
            print(f"    [{i+1}] (score: {score:.3f}) {doc[:60]}...")

        if len(docs) == 2 and scores[0] >= scores[1]:
            print("  ✓ Re-ranking working correctly")
            return True
        else:
            print("  ✗ Unexpected output")
            return False

    except Exception as e:
        print(f"  ✗ Error: {e}")
        return False

def test_metrics():
    """Test metrics recording."""
    test_section("Testing Latency Metrics")

    from app.metrics import measure_latency, get_recorder
    import time

    try:
        # Simulate some operations
        with measure_latency("test_op_1"):
            time.sleep(0.01)

        with measure_latency("test_op_2"):
            time.sleep(0.02)

        with measure_latency("test_op_1"):
            time.sleep(0.01)

        recorder = get_recorder()
        stats = recorder.get_all_stats()

        print(f"  Recorded {len(stats)} operations")
        for op, op_stats in stats.items():
            if "test_op" in op:
                print(f"    {op}: {op_stats['count']} samples, "
                      f"mean={op_stats['mean']*1000:.1f}ms, "
                      f"p95={op_stats['p95']*1000:.1f}ms")

        print("  ✓ Metrics recording working")
        return True

    except Exception as e:
        print(f"  ✗ Error: {e}")
        return False

def test_faiss():
    """Test FAISS index availability."""
    test_section("Testing FAISS Index")

    try:
        from app.RAG.rag_service import faiss_index, metadata_store

        if faiss_index is None:
            print("  ⚠️ FAISS index not loaded (run data/ingest.py first)")
            return False

        print(f"  Index loaded: {faiss_index.ntotal} vectors")

        if metadata_store:
            num_docs = len(metadata_store["documents"])
            print(f"  Metadata loaded: {num_docs} documents")
            print(f"  Sample: '{metadata_store['documents'][0][:80]}...'")

        print("  ✓ FAISS index ready")
        return True

    except Exception as e:
        print(f"  ✗ Error: {e}")
        return False

def test_retrieval():
    """Test retrieval with re-ranker."""
    test_section("Testing Retrieval Pipeline")

    try:
        from app.RAG.rag_service import retrieve

        query = "What are the penalties under Indian Contract Act?"
        results = retrieve(query, n_results=3, use_reranker=True)

        docs = results["documents"][0]
        metas = results["metadatas"][0]

        if docs:
            print(f"  Query: '{query}'")
            print(f"  Retrieved {len(docs)} documents")
            for i, (doc, meta) in enumerate(zip(docs, metas)):
                print(f"    [{i+1}] {meta} - {doc[:60]}...")
            print("  ✓ Retrieval working")
            return True
        else:
            print("  ⚠️ No documents retrieved (index may be empty)")
            return False

    except Exception as e:
        print(f"  ✗ Error: {e}")
        return False

def test_eval_harness():
    """Test evaluation harness setup."""
    test_section("Testing Evaluation Harness")

    try:
        from eval.eval_harness import EvalHarness

        harness = EvalHarness(output_dir="eval_results")
        print(f"  EvalHarness initialized")
        print(f"  Output dir: {harness.output_dir}")
        print(f"  Evaluation LLM available: {harness.llm_for_eval is not None}")

        if not harness.llm_for_eval:
            print("  ⚠️ Gemini API key not configured (RAGAS eval won't work)")
            return False

        print("  ✓ Evaluation harness ready")
        return True

    except Exception as e:
        print(f"  ✗ Error: {e}")
        return False

def test_docker_files():
    """Check Docker files exist."""
    test_section("Testing Docker Files")

    files = ["Dockerfile", "docker-compose.yml", "prometheus.yml"]
    all_exist = True

    for f in files:
        exists = Path(f).exists()
        status = "✓" if exists else "✗"
        print(f"  {status} {f}")
        all_exist = all_exist and exists

    return all_exist

def test_docs():
    """Check documentation."""
    test_section("Testing Documentation")

    docs = ["UPGRADE_GUIDE.md", "CV_TALKING_POINTS.md"]
    all_exist = True

    for d in docs:
        exists = Path(d).exists()
        status = "✓" if exists else "✗"
        size = Path(d).stat().st_size if exists else 0
        print(f"  {status} {d} ({size/1024:.1f}KB)")
        all_exist = all_exist and exists

    return all_exist

def main():
    """Run all tests."""
    print("\n" + "="*60)
    print("🧪 LEGAL RAG PIPELINE v2.0 — TEST SUITE")
    print("="*60)

    tests = [
        ("Imports", test_imports),
        ("Re-Ranker", test_reranker),
        ("Metrics", test_metrics),
        ("FAISS Index", test_faiss),
        ("Retrieval", test_retrieval),
        ("Eval Harness", test_eval_harness),
        ("Docker Files", test_docker_files),
        ("Documentation", test_docs),
    ]

    results = {}
    for name, test_func in tests:
        try:
            results[name] = test_func()
        except Exception as e:
            print(f"\n✗ Test '{name}' crashed: {e}")
            results[name] = False

    # Summary
    print("\n" + "="*60)
    print("📊 TEST SUMMARY")
    print("="*60)

    passed = sum(1 for r in results.values() if r)
    total = len(results)

    for name, result in results.items():
        status = "✓" if result else "✗"
        print(f"  {status} {name}")

    print(f"\nPassed: {passed}/{total}")

    if passed == total:
        print("\n🎉 All tests passed! v2.0 is ready.")
    else:
        print(f"\n⚠️ {total - passed} test(s) failed. See details above.")

    print("\n📚 Next Steps:")
    print("  1. Read UPGRADE_GUIDE.md for detailed instructions")
    print("  2. Run evaluation: python eval/eval_harness.py")
    print("  3. Start FastAPI: python -m uvicorn fastapi_main:app")
    print("  4. Deploy: docker-compose up")

    return 0 if passed == total else 1

if __name__ == "__main__":
    sys.exit(main())
