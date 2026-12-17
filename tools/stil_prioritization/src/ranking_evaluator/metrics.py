"""Information-retrieval and ranking evaluation metrics for M7."""

from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple


def precision_at_k(ranked_ids: Sequence[str], relevant: Set[str], k: int) -> float:
    if k <= 0:
        return 0.0
    top_k = ranked_ids[:k]
    if not top_k:
        return 0.0
    hits = sum(1 for item in top_k if item in relevant)
    return round(hits / len(top_k), 6)


def recall_at_k(ranked_ids: Sequence[str], relevant: Set[str], k: int) -> float:
    if not relevant or k <= 0:
        return 0.0
    top_k = ranked_ids[:k]
    hits = sum(1 for item in top_k if item in relevant)
    return round(hits / len(relevant), 6)


def pr_auc(ranked_ids: Sequence[str], relevant: Set[str]) -> Optional[float]:
    """Compute Average Precision (area under precision-recall curve)."""
    if not relevant or not ranked_ids:
        return None
    hits = 0
    precisions: List[float] = []
    for idx, item in enumerate(ranked_ids, start=1):
        if item in relevant:
            hits += 1
            precisions.append(hits / idx)
    if not precisions:
        return 0.0
    return round(sum(precisions) / len(relevant), 6)


def roc_auc(ranked_ids: Sequence[str], relevant: Set[str]) -> Optional[float]:
    """Compute ROC-AUC from a ranked list (higher rank = higher score)."""
    n_pos = sum(1 for x in ranked_ids if x in relevant)
    n_neg = len(ranked_ids) - n_pos
    if n_pos == 0 or n_neg == 0:
        return None

    # Assign descending scores N, N-1, ..., 1
    n = len(ranked_ids)
    concordant = 0.0
    pos_indices = [i for i, x in enumerate(ranked_ids) if x in relevant]
    neg_indices = [i for i, x in enumerate(ranked_ids) if x not in relevant]
    for pi in pos_indices:
        for ni in neg_indices:
            if pi < ni:
                concordant += 1.0
    return round(concordant / (n_pos * n_neg), 6)


def spearman_correlation(order_a: Sequence[str], order_b: Sequence[str]) -> float:
    """Compute Spearman rank correlation over common items."""
    common = [x for x in order_a if x in set(order_b)]
    n = len(common)
    if n < 2:
        return 1.0
    rank_a: Dict[str, int] = {x: i + 1 for i, x in enumerate(order_a) if x in common}
    rank_b: Dict[str, int] = {x: i + 1 for i, x in enumerate(order_b) if x in common}
    d_sq = sum((rank_a[x] - rank_b[x]) ** 2 for x in common)
    rho = 1.0 - (6.0 * d_sq) / (n * (n * n - 1))
    return round(rho, 6)
