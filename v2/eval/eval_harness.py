"""
Evaluation harness for RAG system using RAGAS metrics.

Generates ground-truth Q&A pairs from corpus and evaluates:
- Context Precision: Are retrieved docs relevant?
- Context Recall: Are all relevant docs retrieved?
- Faithfulness: Does answer stick to context?
- Answer Relevance: Does answer address the question?
"""

import json
import os
from pathlib import Path
from typing import List, Dict, Tuple
from datetime import datetime

# RAGAS imports
from ragas import evaluate
from ragas.metrics import (
    context_precision,
    context_recall,
    faithfulness,
    answer_relevance
)
from datasets import Dataset
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_ollama import ChatOllama

# Add parent directory to path to import app modules
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.RAG.rag_service import retrieve
from app.RAG.llm_service import llm_analysis


class EvalHarness:
    """Evaluation harness for RAG system."""

    def __init__(self, output_dir: str = "eval_results"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        self.timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.llm_for_eval = None
        self._init_eval_llm()

    def _init_eval_llm(self):
        """Initialize LLM for evaluation (uses Gemini for better quality)."""
        try:
            self.llm_for_eval = ChatGoogleGenerativeAI(
                model="gemini-2.5-pro",
                google_api_key=os.environ.get('GEMINI_API_KEY'),
            )
            print("✓ Evaluation LLM initialized (Gemini 2.5 Pro)")
        except Exception as e:
            print(f"⚠️ Error initializing evaluation LLM: {e}")
            self.llm_for_eval = None

    def generate_ground_truth_qa(
        self,
        sample_texts: List[str],
        num_questions_per_doc: int = 3
    ) -> List[Dict]:
        """
        Generate ground-truth Q&A pairs from sample documents.

        Args:
            sample_texts: List of document chunks to generate questions from
            num_questions_per_doc: Questions per chunk

        Returns:
            List of QA pairs with format:
            {
                "question": str,
                "ground_truth": str,  # Expected answer
                "source_doc": str  # Which doc this came from
            }
        """
        if not self.llm_for_eval:
            raise Exception("Evaluation LLM not initialized")

        qa_pairs = []

        for doc_idx, doc_text in enumerate(sample_texts):
            if not doc_text.strip():
                continue

            # Truncate very long docs for question generation
            truncated_doc = doc_text[:2000] if len(doc_text) > 2000 else doc_text

            prompt = f"""
You are a legal document question generator. Read the following legal document excerpt
and generate {num_questions_per_doc} meaningful questions that a user might ask about this document.
For each question, also provide a clear, factual answer based ONLY on the document.

Return ONLY a JSON array (no other text) with this structure:
[
  {{
    "question": "What...",
    "answer": "Based on the document..."
  }},
  ...
]

DOCUMENT:
{truncated_doc}

JSON OUTPUT:
"""

            try:
                from langchain_core.messages import HumanMessage
                response = self.llm_for_eval.invoke([HumanMessage(content=prompt)])

                # Parse JSON response
                response_text = response.content
                # Extract JSON from response (in case there's surrounding text)
                try:
                    # Try direct parsing first
                    questions = json.loads(response_text)
                except json.JSONDecodeError:
                    # Try extracting JSON block from markdown
                    import re
                    json_match = re.search(r'\[.*\]', response_text, re.DOTALL)
                    if json_match:
                        questions = json.loads(json_match.group())
                    else:
                        print(f"⚠️ Could not parse QA JSON from doc {doc_idx}")
                        continue

                # Add source reference
                for q in questions:
                    q["source_doc"] = doc_text[:100]  # First 100 chars as reference
                    qa_pairs.append(q)

            except Exception as e:
                print(f"⚠️ Error generating QA for doc {doc_idx}: {e}")
                continue

        print(f"✓ Generated {len(qa_pairs)} QA pairs from {len(sample_texts)} documents")
        return qa_pairs

    def run_retrieval(self, question: str, top_k: int = 5) -> Tuple[List[str], List[str]]:
        """
        Run retrieval for a question.

        Returns:
            (retrieved_docs, source_ids)
        """
        results = retrieve(question, n_results=top_k, use_reranker=True)
        docs = results["documents"][0] if results["documents"] else []
        ids = results["ids"][0] if results["ids"] else []
        return docs, ids

    def run_generation(self, question: str, context: str) -> str:
        """
        Run LLM generation given question + context.

        Args:
            question: User question
            context: Retrieved context

        Returns:
            Generated answer
        """
        try:
            # Simple prompt for answer generation
            prompt = f"""Based on the following legal context, answer the user's question.
If the context doesn't contain relevant information, say so clearly.

CONTEXT:
{context}

QUESTION: {question}

ANSWER:"""

            from langchain_core.messages import HumanMessage
            response = self.llm_for_eval.invoke([HumanMessage(content=prompt)])
            return response.content
        except Exception as e:
            print(f"⚠️ Error in generation: {e}")
            return f"Error generating answer: {e}"

    def evaluate_dataset(
        self,
        qa_pairs: List[Dict],
        sample_size: int = 30
    ) -> Dict:
        """
        Evaluate the RAG system on Q&A pairs using RAGAS metrics.

        Args:
            qa_pairs: List of QA pairs
            sample_size: Number of pairs to evaluate (for cost/time)

        Returns:
            Dict with evaluation results and metrics
        """
        if not self.llm_for_eval:
            raise Exception("Evaluation LLM not initialized")

        # Sample QA pairs
        import random
        sample_pairs = random.sample(qa_pairs, min(sample_size, len(qa_pairs)))

        print(f"\n📊 Evaluating on {len(sample_pairs)} QA pairs...")

        eval_data = []

        for qa in sample_pairs:
            question = qa.get("question", "")
            ground_truth = qa.get("answer", "")

            # Retrieve context
            retrieved_docs, _ = self.run_retrieval(question, top_k=5)
            context = "\n---\n".join(retrieved_docs) if retrieved_docs else ""

            # Generate answer
            answer = self.run_generation(question, context)

            eval_data.append({
                "question": question,
                "answer": answer,
                "contexts": retrieved_docs,
                "ground_truth": ground_truth,
            })

        # Convert to Hugging Face Dataset for RAGAS
        ds = Dataset.from_list(eval_data)

        print("⏳ Running RAGAS evaluation (this may take a few minutes)...")

        try:
            # Run evaluation with all metrics
            metrics = [
                context_precision,
                context_recall,
                faithfulness,
                answer_relevance,
            ]

            results = evaluate(
                ds,
                metrics=metrics,
                llm=self.llm_for_eval,
                raise_exceptions=False,
            )

            return {
                "samples_evaluated": len(eval_data),
                "metrics": results,
                "raw_data": eval_data,
            }

        except Exception as e:
            print(f"⚠️ RAGAS evaluation failed: {e}")
            return {
                "samples_evaluated": len(eval_data),
                "error": str(e),
                "raw_data": eval_data,
            }

    def save_results(self, results: Dict, config: Dict = None):
        """Save evaluation results to JSON."""
        output_file = self.output_dir / f"eval_results_{self.timestamp}.json"

        # Convert metrics to serializable format
        output_data = {
            "timestamp": self.timestamp,
            "config": config,
            "samples_evaluated": results.get("samples_evaluated"),
            "error": results.get("error"),
            "metrics_summary": {},
            "raw_samples": results.get("raw_data", [])[:5],  # Save first 5 samples
        }

        # Extract metric scores
        if "metrics" in results:
            metrics = results["metrics"]
            for metric_name in ["context_precision", "context_recall", "faithfulness", "answer_relevance"]:
                if metric_name in metrics:
                    scores = metrics[metric_name]
                    if hasattr(scores, 'tolist'):
                        scores = scores.tolist()
                    output_data["metrics_summary"][metric_name] = {
                        "mean": float(sum(scores) / len(scores)) if scores else 0.0,
                        "min": float(min(scores)) if scores else 0.0,
                        "max": float(max(scores)) if scores else 0.0,
                        "samples": len(scores),
                    }

        with open(output_file, "w") as f:
            json.dump(output_data, f, indent=2)

        print(f"\n✓ Results saved to {output_file}")
        return output_file

    def print_summary(self, results: Dict):
        """Print human-readable summary of results."""
        print("\n" + "=" * 60)
        print("📊 EVALUATION RESULTS SUMMARY")
        print("=" * 60)

        print(f"Samples Evaluated: {results.get('samples_evaluated', 0)}")

        if "error" in results and results["error"]:
            print(f"⚠️ Error: {results['error']}")
            return

        if "metrics_summary" in results:
            metrics = results["metrics_summary"]
            for metric_name, stats in metrics.items():
                mean_score = stats.get("mean", 0.0)
                print(f"\n{metric_name.upper().replace('_', ' ')}:")
                print(f"  Mean:  {mean_score:.3f}")
                print(f"  Min:   {stats.get('min', 0.0):.3f}")
                print(f"  Max:   {stats.get('max', 0.0):.3f}")

                # Color-coded interpretation
                if metric_name == "context_precision":
                    print(f"  → Are retrieved docs relevant? {self._interpret_score(mean_score)}")
                elif metric_name == "context_recall":
                    print(f"  → Are all relevant docs retrieved? {self._interpret_score(mean_score)}")
                elif metric_name == "faithfulness":
                    print(f"  → Does answer stick to context? {self._interpret_score(mean_score)}")
                elif metric_name == "answer_relevance":
                    print(f"  → Does answer address question? {self._interpret_score(mean_score)}")

        print("\n" + "=" * 60)

    @staticmethod
    def _interpret_score(score: float) -> str:
        """Interpret metric score (0-1)."""
        if score >= 0.8:
            return "🟢 Excellent"
        elif score >= 0.6:
            return "🟡 Good"
        elif score >= 0.4:
            return "🟠 Fair"
        else:
            return "🔴 Poor"


if __name__ == "__main__":
    # Example usage
    from dotenv import load_dotenv
    load_dotenv()

    harness = EvalHarness()

    # Step 1: Load some sample documents from FAISS
    print("Loading sample documents from vector DB...")
    from app.RAG.rag_service import metadata_store
    sample_docs = metadata_store["documents"][:20] if metadata_store else []

    if not sample_docs:
        print("❌ No documents found in FAISS index. Run data/ingest.py first.")
        exit(1)

    # Step 2: Generate ground-truth QA pairs
    print("\nGenerating ground-truth QA pairs...")
    qa_pairs = harness.generate_ground_truth_qa(sample_docs, num_questions_per_doc=2)

    # Step 3: Evaluate
    print("\nRunning evaluation...")
    results = harness.evaluate_dataset(qa_pairs, sample_size=15)

    # Step 4: Save and display
    harness.save_results(results, config={"model": "bge-m3 + cross-encoder", "top_k": 5})
    harness.print_summary(results)
