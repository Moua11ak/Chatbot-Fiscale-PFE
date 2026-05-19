"""
Métriques de retrieval pures et déterministes.

Toutes les fonctions prennent :
  - retrieved_ids : liste ordonnée des chunk_ids retournés par le retriever
  - expected_ids  : set/liste des chunk_ids attendus pour la question (gold)

Aucune dépendance externe, aucun appel LLM, aucun appel DB. Testable unitairement.
"""
from __future__ import annotations
from math import log2
from typing import Iterable


def recall_at_k(retrieved_ids: list[str], expected_ids: Iterable[str], k: int) -> float:
    """Fraction des chunks attendus présents dans le top-k retourné.

    Recall@k = |expected ∩ retrieved[:k]| / |expected|

    Retourne 0.0 si expected est vide (cas dégénéré, on évite la division).
    """
    expected = set(expected_ids)
    if not expected:
        return 0.0
    top_k = set(retrieved_ids[:k])
    return len(expected & top_k) / len(expected)


def precision_at_k(retrieved_ids: list[str], expected_ids: Iterable[str], k: int) -> float:
    """Fraction du top-k qui est pertinente.

    Precision@k = |expected ∩ retrieved[:k]| / k
    """
    if k <= 0:
        return 0.0
    expected = set(expected_ids)
    top_k = retrieved_ids[:k]
    if not top_k:
        return 0.0
    hits = sum(1 for cid in top_k if cid in expected)
    return hits / k


def reciprocal_rank(retrieved_ids: list[str], expected_ids: Iterable[str]) -> float:
    """Rang réciproque du premier chunk pertinent : 1 / rank, 0 si aucun.

    Utile pour mesurer "à quel point la bonne réponse arrive vite".
    """
    expected = set(expected_ids)
    for rank, cid in enumerate(retrieved_ids, start=1):
        if cid in expected:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved_ids: list[str], expected_ids: Iterable[str], k: int) -> float:
    """nDCG@k binaire : pertinent=1, non-pertinent=0.

    DCG  = Σ rel_i / log2(i + 1) pour i ∈ [1, k]
    IDCG = DCG du classement idéal (tous les pertinents en tête)
    nDCG = DCG / IDCG ∈ [0, 1]
    """
    expected = set(expected_ids)
    if not expected:
        return 0.0

    dcg = 0.0
    for i, cid in enumerate(retrieved_ids[:k], start=1):
        if cid in expected:
            dcg += 1.0 / log2(i + 1)

    ideal_hits = min(len(expected), k)
    idcg = sum(1.0 / log2(i + 1) for i in range(1, ideal_hits + 1))
    return dcg / idcg if idcg > 0 else 0.0


def aggregate(scores: list[float]) -> float:
    """Moyenne d'une liste de scores, 0.0 si vide."""
    return sum(scores) / len(scores) if scores else 0.0


def compute_all(
    retrieved_ids: list[str],
    expected_ids: Iterable[str],
    ks: tuple[int, ...] = (1, 3, 5, 10),
) -> dict[str, float]:
    """Calcule toutes les métriques pour une question.

    Returns un dict plat: {'recall@1': ..., 'recall@5': ..., 'mrr': ..., 'ndcg@10': ...}.
    Pratique pour agréger ensuite sur tout un golden set.
    """
    expected = list(expected_ids)
    out: dict[str, float] = {}
    for k in ks:
        out[f"recall@{k}"]    = recall_at_k(retrieved_ids, expected, k)
        out[f"precision@{k}"] = precision_at_k(retrieved_ids, expected, k)
        out[f"ndcg@{k}"]      = ndcg_at_k(retrieved_ids, expected, k)
    out["mrr"] = reciprocal_rank(retrieved_ids, expected)
    return out


# ── Self-test ──────────────────────────────────────────────────────────────
# Tournable avec : python -m evaluation.metrics
if __name__ == "__main__":
    retrieved = ["A", "B", "C", "D", "E"]
    expected  = ["C", "E"]

    print("retrieved :", retrieved)
    print("expected  :", expected)
    print()
    print(f"recall@1     = {recall_at_k(retrieved, expected, 1):.3f}  (attendu 0.000)")
    print(f"recall@3     = {recall_at_k(retrieved, expected, 3):.3f}  (attendu 0.500)")
    print(f"recall@5     = {recall_at_k(retrieved, expected, 5):.3f}  (attendu 1.000)")
    print(f"precision@3  = {precision_at_k(retrieved, expected, 3):.3f}  (attendu 0.333)")
    print(f"mrr          = {reciprocal_rank(retrieved, expected):.3f}  (attendu 0.333)")
    print(f"ndcg@5       = {ndcg_at_k(retrieved, expected, 5):.3f}")
    print()
    print("all:", compute_all(retrieved, expected))
