"""
Retrieval evaluation — runs all 30 queries through vector, graph, and hybrid
modes, computes Recall@1/5/10 against verified ground truth, and writes
results to evaluation/results.json.

Does NOT call Gemini for answer generation. Only embedding calls are made
(for vector and hybrid search). Answer correctness is evaluated separately
in evaluate_answers.py.

Usage:
    python evaluation/evaluate.py
"""

import json
import sys
import time
from pathlib import Path

# Ensure backend/ is on sys.path so imports resolve
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data.neo4j_client import Neo4jClient
from data.chroma_client import ChromaClient
from data.gemini_client import GeminiClient
from services.retrieval_service import (
    vector_search, graph_search, hybrid_search, extract_seed_entity,
)
from services.router_service import route


QUERIES_PATH = Path(__file__).parent / "queries.json"
RESULTS_PATH = Path(__file__).parent / "results.json"


# ---------- Metrics ----------

def item_key(item):
    """
    Canonical key for matching a retrieved item to a ground-truth entry.
    Uses (name, file_path, start_line) — strict match, disambiguates
    overloaded methods (e.g., two getPet overloads in Owner).
    """
    return (item["name"], item["file_path"], item["start_line"])


def recall_at_k(retrieved, ground_truth, k):
    """
    Fraction of ground truth items present in top-k retrieved.
    Returns None if ground truth is empty (undefined metric).
    """
    if not ground_truth:
        return None
    top_k = {item_key(item) for item in retrieved[:k]}
    gt = {item_key(item) for item in ground_truth}
    hit = top_k & gt
    return len(hit) / len(gt)


# ---------- Per-query evaluation ----------

def evaluate_query(q, neo4j, chroma, gemini):
    """Run all three retrieval modes on one query, compute metrics."""
    question = q["question"]
    gt = q["ground_truth"]

    # --- Vector ---
    t0 = time.perf_counter()
    try:
        vec = vector_search(question, chroma, gemini, n_results=10)
    except Exception as e:
        vec = []
        vec_error = f"{type(e).__name__}: {e}"
    else:
        vec_error = None
    vector_latency_ms = int((time.perf_counter() - t0) * 1000)

    # --- Graph ---
    t0 = time.perf_counter()
    seed = extract_seed_entity(question, neo4j)
    graph_items = []
    if seed:
        try:
            raw = graph_search(seed, neo4j, max_hops=2)
            for c in raw["callers"] + raw["callees"]:
                graph_items.append({
                    "name": c["name"],
                    "file_path": c["file_path"],
                    "start_line": c["start_line"],
                    "end_line": c.get("end_line", 0),
                    "kind": "Function",
                    "source": "graph",
                })
        except Exception as e:
            pass
    graph_latency_ms = int((time.perf_counter() - t0) * 1000)

    # --- Hybrid ---
    t0 = time.perf_counter()
    try:
        hy = hybrid_search(question, neo4j, chroma, gemini, n_results=10)
        hy_items = hy["results"]
    except Exception:
        hy_items = []
    hybrid_latency_ms = int((time.perf_counter() - t0) * 1000)

    # --- Router classification ---
    predicted = route(question)
    expected = q["expected_mode"]

    return {
        "id": q["id"],
        "category": q["category"],
        "question": question,
        "ground_truth": gt,
        "seed": seed,
        "router": {
            "expected_mode": expected,
            "predicted_mode": predicted,
            "correct": predicted == expected,
        },
        "vector": {
            "retrieved": vec,
            "recall_at_1": recall_at_k(vec, gt, 1),
            "recall_at_5": recall_at_k(vec, gt, 5),
            "recall_at_10": recall_at_k(vec, gt, 10),
            "latency_ms": vector_latency_ms,
            "error": vec_error,
        },
        "graph": {
            "retrieved": graph_items,
            "recall_at_1": recall_at_k(graph_items, gt, 1),
            "recall_at_5": recall_at_k(graph_items, gt, 5),
            "recall_at_10": recall_at_k(graph_items, gt, 10),
            "latency_ms": graph_latency_ms,
        },
        "hybrid": {
            "retrieved": hy_items,
            "recall_at_1": recall_at_k(hy_items, gt, 1),
            "recall_at_5": recall_at_k(hy_items, gt, 5),
            "recall_at_10": recall_at_k(hy_items, gt, 10),
            "latency_ms": hybrid_latency_ms,
        },
    }


# ---------- Main ----------

def fmt(x):
    """Format an optional float as a percentage string."""
    if x is None:
        return "  n/a"
    return f"{x*100:5.1f}%"


def main():
    with QUERIES_PATH.open() as f:
        data = json.load(f)

    queries = data["queries"]
    print(f"Evaluating {len(queries)} queries on {data['repository']}\n")

    neo4j = Neo4jClient()
    chroma = ChromaClient()
    gemini = GeminiClient()

    all_results = []
    started = time.perf_counter()

    try:
        for i, q in enumerate(queries, 1):
            print(f"[{i:2}/{len(queries)}] {q['id']:<4} {q['question'][:60]}")
            try:
                result = evaluate_query(q, neo4j, chroma, gemini)
                all_results.append(result)

                router_mark = "OK " if result["router"]["correct"] else "XX "
                print(f"          router={result['router']['predicted_mode']:<7} "
                      f"{router_mark}"
                      f"v={fmt(result['vector']['recall_at_5'])} "
                      f"g={fmt(result['graph']['recall_at_5'])} "
                      f"h={fmt(result['hybrid']['recall_at_5'])}")
            except Exception as e:
                print(f"          FAILED: {type(e).__name__}: {e}")
                all_results.append({
                    "id": q["id"],
                    "category": q["category"],
                    "question": q["question"],
                    "error": f"{type(e).__name__}: {e}",
                })

            # Small pause between queries so the embedding quota breathes
            time.sleep(1)

        elapsed = time.perf_counter() - started
    finally:
        neo4j.close()

    # ---------- Save raw results ----------
    output = {
        "repository": data["repository"],
        "commit": data["commit"],
        "total_queries": len(queries),
        "elapsed_seconds": round(elapsed, 1),
        "results": all_results,
    }
    with RESULTS_PATH.open("w") as f:
        json.dump(output, f, indent=2)
    print(f"\nRaw results saved to {RESULTS_PATH}")
    print(f"Total runtime: {elapsed:.1f}s")

    # ---------- Aggregate per-mode metrics ----------
    print("\n" + "=" * 70)
    print("AGGREGATE RECALL PER MODE (averaged across all 30 queries)")
    print("=" * 70)
    print(f"{'mode':<10} {'Recall@1':<12} {'Recall@5':<12} {'Recall@10':<12} {'avg latency':<12}")
    print("-" * 70)

    for mode in ("vector", "graph", "hybrid"):
        r1s = [r[mode]["recall_at_1"] for r in all_results if mode in r and r[mode]["recall_at_1"] is not None]
        r5s = [r[mode]["recall_at_5"] for r in all_results if mode in r and r[mode]["recall_at_5"] is not None]
        r10s = [r[mode]["recall_at_10"] for r in all_results if mode in r and r[mode]["recall_at_10"] is not None]
        lats = [r[mode]["latency_ms"] for r in all_results if mode in r]

        def avg(xs):
            return sum(xs) / len(xs) if xs else None

        print(f"{mode:<10} "
              f"{fmt(avg(r1s)):<12} "
              f"{fmt(avg(r5s)):<12} "
              f"{fmt(avg(r10s)):<12} "
              f"{avg(lats) if lats else 0:.0f}ms")

    # ---------- Per-category breakdown ----------
    print("\n" + "=" * 70)
    print("RECALL@5 BY CATEGORY (this is the ablation table for the thesis)")
    print("=" * 70)
    print(f"{'category':<12} {'n':<4} {'vector':<10} {'graph':<10} {'hybrid':<10}")
    print("-" * 70)
    for cat in ("semantic", "structural", "mixed"):
        rs = [r for r in all_results if r.get("category") == cat and "vector" in r]
        if not rs:
            continue
        def mean_r5(mode):
            vals = [r[mode]["recall_at_5"] for r in rs if r[mode]["recall_at_5"] is not None]
            return sum(vals) / len(vals) if vals else None
        print(f"{cat:<12} {len(rs):<4} "
              f"{fmt(mean_r5('vector')):<10} "
              f"{fmt(mean_r5('graph')):<10} "
              f"{fmt(mean_r5('hybrid')):<10}")

    # ---------- Router confusion matrix ----------
    print("\n" + "=" * 70)
    print("ROUTER CONFUSION MATRIX")
    print("=" * 70)
    confusion = {}
    for r in all_results:
        if "router" not in r:
            continue
        key = (r["router"]["expected_mode"], r["router"]["predicted_mode"])
        confusion[key] = confusion.get(key, 0) + 1

    modes = ["vector", "graph", "hybrid"]
    print(f"{'expected \\ predicted':<24} " + " ".join(f"{m:<8}" for m in modes))
    for exp in modes:
        row = [confusion.get((exp, pred), 0) for pred in modes]
        print(f"{exp:<24} " + " ".join(f"{v:<8}" for v in row))

    # ---------- Router accuracy ----------
    correct = sum(1 for r in all_results if r.get("router", {}).get("correct"))
    total = sum(1 for r in all_results if "router" in r)
    if total:
        print(f"\nRouter accuracy: {correct}/{total} = {correct/total*100:.1f}%")


if __name__ == "__main__":
    main()