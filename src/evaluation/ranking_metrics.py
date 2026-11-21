"""
PMIS Candidate-Wise Ranking Metrics
===================================
Evaluates how effectively the compatibility score orders internship opportunities
from the perspective of each individual candidate.
Computes candidate-level NDCG@K, Precision@K, and Recall@K and aggregates across the cohort.
Includes deterministic, unbiased tie-breaking to prevent row-order leakage on tied predictions.
"""

from typing import Dict, List, Tuple
import zlib
import numpy as np
import pandas as pd

def compute_dcg_at_k(relevances: np.ndarray, k: int) -> float:
    """Computes Discounted Cumulative Gain at rank K using standard linear formula."""
    relevances = np.asarray(relevances, dtype=np.float64)[:k]
    if relevances.size == 0:
        return 0.0
    discounts = np.log2(np.arange(len(relevances)) + 2.0)
    return float(np.sum(relevances / discounts))

def compute_ndcg_at_k(relevances_pred_order: np.ndarray, k: int) -> float:
    """Computes Normalized Discounted Cumulative Gain at rank K."""
    dcg = compute_dcg_at_k(relevances_pred_order, k)
    # Ideal DCG is achieved by sorting true relevances descending
    ideal_relevances = np.sort(relevances_pred_order)[::-1]
    idcg = compute_dcg_at_k(ideal_relevances, k)
    if idcg <= 0.0:
        return 1.0 if dcg <= 0.0 else 0.0
    return float(dcg / idcg)

def evaluate_group_rankings(
    meta_df: pd.DataFrame,
    predictions: np.ndarray,
    group_col: str = "candidate_id",
    relevance_threshold: float = 50.0,
    k_list: List[int] = [5, 10],
    seed: int = 42
) -> Dict[str, float]:
    """
    Evaluates group-wise ranking metrics (candidate-centric or internship-centric).
    meta_df must contain [group_col, 'composite_score'].
    Uses deterministic tie-breaking to ensure tied predictions (e.g. Dummy model)
    do not leak input file order or true labels.
    """
    df = meta_df.copy()
    df["predicted_score"] = predictions

    # Deterministic pseudo-random tie-breaker based on pair_id or index hash
    if "pair_id" in df.columns:
        df["_tie_breaker"] = df["pair_id"].apply(
            lambda pid: (zlib.crc32(f"{pid}_tie_{seed}".encode("utf-8"))) / (2**32)
        )
    else:
        rng = np.random.RandomState(seed)
        df["_tie_breaker"] = rng.rand(len(df))

    # Group by specified column (candidate_id or internship_id)
    grouped = df.groupby(group_col)

    ndcg_results = {k: [] for k in k_list}
    precision_results = {k: [] for k in k_list}
    recall_results = {k: [] for k in k_list}

    # Subset metrics for groups with >= 5 pairs
    gte5_ndcg_results = {k: [] for k in k_list}
    gte5_precision_results = {k: [] for k in k_list}
    gte5_recall_results = {k: [] for k in k_list}
    
    evaluated_groups = 0
    groups_with_gte5 = 0

    for grp_id, group in grouped:
        n_pairs = len(group)
        if n_pairs < 2:
            continue  # Ranking is trivial for a single pair

        evaluated_groups += 1
        is_gte5 = (n_pairs >= 5)
        if is_gte5:
            groups_with_gte5 += 1

        # Sort group's pairs by predicted score descending with deterministic tie-breaking
        sorted_group = group.sort_values(by=["predicted_score", "_tie_breaker"], ascending=[False, True])
        true_scores = sorted_group["composite_score"].values
        is_relevant = (true_scores >= relevance_threshold).astype(int)
        total_relevant = int(np.sum(is_relevant))

        for k in k_list:
            actual_k = min(k, n_pairs)
            
            # NDCG@K using true composite score as graded relevance
            ndcg = compute_ndcg_at_k(true_scores, actual_k)
            ndcg_results[k].append(ndcg)
            if is_gte5:
                gte5_ndcg_results[k].append(ndcg)

            # Precision@K: fraction of top-k that meet threshold
            top_k_relevant = np.sum(is_relevant[:actual_k])
            precision = float(top_k_relevant / actual_k)
            precision_results[k].append(precision)
            if is_gte5:
                gte5_precision_results[k].append(precision)

            # Recall@K: fraction of relevant items retrieved in top-k
            if total_relevant > 0:
                recall = float(top_k_relevant / total_relevant)
                recall_results[k].append(recall)
                if is_gte5:
                    gte5_recall_results[k].append(recall)

    group_label = "candidates" if group_col == "candidate_id" else "internships"
    metrics = {
        f"evaluated_{group_label}_count": evaluated_groups,
        f"{group_label}_with_gte_5_pairs": groups_with_gte5,
    }

    for k in k_list:
        metrics[f"ndcg_at_{k}"] = float(np.mean(ndcg_results[k])) if ndcg_results[k] else 0.0
        metrics[f"precision_at_{k}"] = float(np.mean(precision_results[k])) if precision_results[k] else 0.0
        metrics[f"recall_at_{k}"] = float(np.mean(recall_results[k])) if recall_results[k] else 0.0

        if gte5_ndcg_results[k]:
            metrics[f"gte5_ndcg_at_{k}"] = float(np.mean(gte5_ndcg_results[k]))
            metrics[f"gte5_precision_at_{k}"] = float(np.mean(gte5_precision_results[k]))
            metrics[f"gte5_recall_at_{k}"] = float(np.mean(gte5_recall_results[k]))

    return metrics

def evaluate_candidate_rankings(
    meta_df: pd.DataFrame,
    predictions: np.ndarray,
    relevance_threshold: float = 50.0,
    k_list: List[int] = [5, 10],
    seed: int = 42
) -> Dict[str, float]:
    """
    Evaluates candidate-wise ranking metrics.
    meta_df must contain ['candidate_id', 'composite_score'].
    """
    return evaluate_group_rankings(
        meta_df=meta_df,
        predictions=predictions,
        group_col="candidate_id",
        relevance_threshold=relevance_threshold,
        k_list=k_list,
        seed=seed
    )

def evaluate_internship_rankings(
    meta_df: pd.DataFrame,
    predictions: np.ndarray,
    relevance_threshold: float = 50.0,
    k_list: List[int] = [5, 10],
    seed: int = 42
) -> Dict[str, float]:
    """
    Evaluates internship-wise ranking metrics (applicant sorting per opening).
    meta_df must contain ['internship_id', 'composite_score'].
    """
    return evaluate_group_rankings(
        meta_df=meta_df,
        predictions=predictions,
        group_col="internship_id",
        relevance_threshold=relevance_threshold,
        k_list=k_list,
        seed=seed
    )
