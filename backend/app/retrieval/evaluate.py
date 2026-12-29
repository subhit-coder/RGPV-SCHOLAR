"""Small, labeled diagnostic for the pilot. Page numbers are fixture-specific relevance IDs."""

import json
from collections.abc import Callable
from pathlib import Path
from statistics import mean

import numpy as np

from app.indexing import assets
from app.indexing.encoder import BATCH, LocalE5

FIXTURE = Path(__file__).resolve().parents[2] / "evaluation/retrieval.json"
K = 5


def dataset() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def measure(cases: list, lookup: Callable[[str], list[int]]) -> dict:
    precision, recall, top, rr = [], [], [], []
    hits = returned = rejected = negative = 0
    for _, question, labels in cases:
        result = lookup(question)[:K]
        relevant = set(labels)
        correct = relevant.intersection(result)
        returned += len(result)
        hits += len(correct)
        if relevant:
            precision.append(len(correct) / K)
            recall.append(len(correct) / len(relevant))
            top.append(bool(result and result[0] in relevant))
            rr.append(next((1 / i for i, p in enumerate(result, 1) if p in relevant), 0))
        else:
            negative += 1
            rejected += not result
    return {
        "answerable": len(top),
        "top1_hits": sum(top),
        "precision@5": round(mean(precision), 4),
        "recall@5": round(mean(recall), 4),
        "mrr@5": round(mean(rr), 4),
        "correct_returned": hits,
        "total_returned": returned,
        "unanswerable": negative,
        "correct_abstentions": rejected,
    }


def evaluate(lookup: Callable[[str], list[int]]) -> dict:
    cases = dataset()["test"]
    results = {q: lookup(q) for _, q, _ in cases}
    for language in ("en", "hi", "hinglish"):
        subset = [row for row in cases if row[0] == language]
        print(language, measure(subset, results.__getitem__), flush=True)
    total = measure(cases, results.__getitem__)
    print("Overall", total, flush=True)
    return total


def local() -> None:
    """Offline reference. The development verifier measures the real PostgreSQL path."""
    data = dataset()
    model = LocalE5(assets.directory())
    pages = data["pages"]
    vectors = np.asarray(
        [v for i in range(0, len(pages), BATCH) for v in model.embed_passages(pages[i : i + BATCH])]
    )
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)

    def scores(q):
        vector = np.asarray(model.embed_query(q))
        return vectors @ (vector / np.linalg.norm(vector))

    def lookup(q):
        sim = scores(q)
        return [
            int(i + 1)
            for i in np.argsort(-sim, kind="stable")[:K]
            if sim[i] >= max(0.80, sim.max() - 0.025)
        ]

    for q, labels in data["calibration"]:
        print("Calibration", labels, round(float(scores(q).max()), 4))
    evaluate(lookup)


if __name__ == "__main__":
    local()
