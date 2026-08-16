"""
Performance metrics and latency logging for RAG system.
Tracks p50, p95, p99 response times and exports to Prometheus.
"""

import time
import json
from pathlib import Path
from datetime import datetime
from collections import defaultdict
from typing import Optional, Dict, List
from contextlib import contextmanager
from statistics import median, quantiles

from prometheus_client import Counter, Histogram, start_http_server


# ===== PROMETHEUS METRICS =====
retrieval_latency = Histogram(
    'retrieval_latency_seconds',
    'Latency of document retrieval (including re-ranking)',
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)
)

generation_latency = Histogram(
    'generation_latency_seconds',
    'Latency of LLM generation',
    buckets=(0.5, 1.0, 2.5, 5.0, 10.0, 30.0)
)

end_to_end_latency = Histogram(
    'e2e_latency_seconds',
    'End-to-end latency (retrieval + generation)',
    buckets=(1.0, 2.5, 5.0, 10.0, 30.0, 60.0)
)

query_count = Counter(
    'rag_queries_total',
    'Total number of RAG queries',
    labelnames=['query_type']
)

error_count = Counter(
    'rag_errors_total',
    'Total number of errors',
    labelnames=['error_type']
)


class LatencyRecorder:
    """In-memory recorder for latency metrics with percentile calculation."""

    def __init__(self, log_file: Optional[str] = None):
        self.latencies = defaultdict(list)
        self.log_file = log_file
        if log_file:
            Path(log_file).parent.mkdir(parents=True, exist_ok=True)

    def record(self, operation: str, duration_seconds: float):
        """Record a latency measurement."""
        self.latencies[operation].append(duration_seconds)

        # Log to file if configured
        if self.log_file:
            self._log_to_file(operation, duration_seconds)

    def _log_to_file(self, operation: str, duration_seconds: float):
        """Append latency entry to JSON log."""
        try:
            entry = {
                "timestamp": datetime.now().isoformat(),
                "operation": operation,
                "duration_seconds": duration_seconds,
            }
            with open(self.log_file, "a") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as e:
            print(f"⚠️ Error logging latency: {e}")

    def get_percentiles(self, operation: str) -> Dict:
        """Get p50, p95, p99 for an operation."""
        data = self.latencies.get(operation, [])
        if not data:
            return {}

        sorted_data = sorted(data)
        return {
            "operation": operation,
            "count": len(data),
            "mean": sum(data) / len(data),
            "min": min(data),
            "max": max(data),
            "p50": sorted_data[len(data) // 2],
            "p95": sorted_data[int(len(data) * 0.95)] if len(data) > 20 else sorted_data[-1],
            "p99": sorted_data[int(len(data) * 0.99)] if len(data) > 100 else sorted_data[-1],
        }

    def get_all_stats(self) -> Dict[str, Dict]:
        """Get stats for all operations."""
        return {
            op: self.get_percentiles(op)
            for op in self.latencies.keys()
        }

    def print_summary(self):
        """Print human-readable summary."""
        print("\n" + "=" * 70)
        print("⏱️  LATENCY METRICS SUMMARY")
        print("=" * 70)

        for operation, stats in self.get_all_stats().items():
            if not stats:
                continue
            print(f"\n{operation.upper()}:")
            print(f"  Samples:  {stats['count']}")
            print(f"  Mean:     {stats['mean']*1000:.1f}ms")
            print(f"  Min:      {stats['min']*1000:.1f}ms")
            print(f"  Max:      {stats['max']*1000:.1f}ms")
            print(f"  p50:      {stats['p50']*1000:.1f}ms")
            print(f"  p95:      {stats['p95']*1000:.1f}ms")
            print(f"  p99:      {stats['p99']*1000:.1f}ms")

        print("\n" + "=" * 70)

    def export_json(self, output_file: str = None) -> Dict:
        """Export metrics as JSON."""
        data = {
            "timestamp": datetime.now().isoformat(),
            "metrics": self.get_all_stats(),
        }

        if output_file:
            with open(output_file, "w") as f:
                json.dump(data, f, indent=2)
            print(f"✓ Metrics exported to {output_file}")

        return data


# Global recorder instance
_recorder = LatencyRecorder(log_file="logs/latency.jsonl")


@contextmanager
def measure_latency(operation: str):
    """Context manager to measure operation latency.

    Usage:
        with measure_latency("retrieval"):
            result = retrieve(query)
    """
    start = time.time()
    try:
        yield
    finally:
        duration = time.time() - start
        _recorder.record(operation, duration)
        print(f"⏱️  {operation}: {duration*1000:.1f}ms")


def get_recorder() -> LatencyRecorder:
    """Get global latency recorder."""
    return _recorder


def start_metrics_server(port: int = 8000):
    """Start Prometheus metrics endpoint."""
    try:
        start_http_server(port)
        print(f"✓ Prometheus metrics server started on http://localhost:{port}/metrics")
    except Exception as e:
        print(f"⚠️ Error starting metrics server: {e}")
