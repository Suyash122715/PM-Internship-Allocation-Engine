"""
Audit 1: Controlled Verification of Ranking Metrics
===================================================
Tests mathematical properties of NDCG@K, Precision@K, and Recall@K on controlled synthetic fixtures:
1. Candidate with N=5 (permutation invariance for Precision@5/Recall@5).
2. Candidate with N=10 (effect of ordering on Precision@5 vs Precision@10).
3. Constant/Tied prediction handling.
4. Candidates with zero relevant items.
5. Candidates with N < K items.
"""

import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
from src.evaluation.ranking_metrics import compute_dcg_at_k, compute_ndcg_at_k, evaluate_candidate_rankings

def run_controlled_audit():
    print("=== CONTROLLED AUDIT OF RANKING METRICS ===")

    # Test Case 1: Candidate with N=5 items
    # True scores: [85, 75, 65, 35, 25] -> 3 relevant (>=50), 2 non-relevant
    scores_5 = np.array([85.0, 75.0, 65.0, 35.0, 25.0])
    
    # Perfect order vs Reversed order vs Constant/Dummy order
    pred_perfect = np.array([100.0, 90.0, 80.0, 40.0, 20.0])
    pred_reversed = np.array([20.0, 40.0, 80.0, 90.0, 100.0])
    pred_constant = np.array([50.0, 50.0, 50.0, 50.0, 50.0])

    df_test1 = pd.DataFrame({
        "candidate_id": ["cand_A"] * 5 + ["cand_B"] * 5 + ["cand_C"] * 5,
        "composite_score": np.tile(scores_5, 3),
    })
    preds_combined = np.concatenate([pred_perfect, pred_reversed, pred_constant])

    res_perfect = evaluate_candidate_rankings(df_test1.iloc[:5], pred_perfect, k_list=[5])
    res_reversed = evaluate_candidate_rankings(df_test1.iloc[5:10], pred_reversed, k_list=[5])
    res_constant = evaluate_candidate_rankings(df_test1.iloc[10:15], pred_constant, k_list=[5])

    print("\n--- Test Case 1: Candidate with N=5 items (3 relevant >= 50, 2 non-relevant) ---")
    print(f"Perfect Order  -> NDCG@5: {res_perfect['ndcg_at_5']:.4f} | Prec@5: {res_perfect['precision_at_5']:.4f} | Recall@5: {res_perfect['recall_at_5']:.4f}")
    print(f"Reversed Order -> NDCG@5: {res_reversed['ndcg_at_5']:.4f} | Prec@5: {res_reversed['precision_at_5']:.4f} | Recall@5: {res_reversed['recall_at_5']:.4f}")
    print(f"Constant/Dummy -> NDCG@5: {res_constant['ndcg_at_5']:.4f} | Prec@5: {res_constant['precision_at_5']:.4f} | Recall@5: {res_constant['recall_at_5']:.4f}")
    print("KEY MATHEMATICAL FINDING 1: When N <= K (here N=5, K=5), Precision@K and Recall@K are 100% IDENTICAL across all orderings!")
    print("Reason: All 5 items enter top-5 regardless of sort order. Only NDCG reflects the permutation differences!")

    # Test Case 2: Candidate with N=10 items (5 relevant, 5 non-relevant)
    scores_10 = np.array([90.0, 80.0, 75.0, 70.0, 60.0, 40.0, 35.0, 30.0, 25.0, 20.0])
    p_perf_10 = np.array([10, 9, 8, 7, 6, 5, 4, 3, 2, 1], dtype=float)
    p_rev_10 = np.array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], dtype=float)
    p_const_10 = np.full(10, 50.0)

    df_test2 = pd.DataFrame({"candidate_id": ["cand_D"] * 10, "composite_score": scores_10})
    res_p10 = evaluate_candidate_rankings(df_test2, p_perf_10, k_list=[5, 10])
    res_r10 = evaluate_candidate_rankings(df_test2, p_rev_10, k_list=[5, 10])
    res_c10 = evaluate_candidate_rankings(df_test2, p_const_10, k_list=[5, 10])

    print("\n--- Test Case 2: Candidate with N=10 items (5 relevant >= 50, 5 non-relevant) ---")
    print(f"Perfect Order  -> Prec@5: {res_p10['precision_at_5']:.4f}, Prec@10: {res_p10['precision_at_10']:.4f} | Recall@5: {res_p10['recall_at_5']:.4f}, Recall@10: {res_p10['recall_at_10']:.4f}")
    print(f"Reversed Order -> Prec@5: {res_r10['precision_at_5']:.4f}, Prec@10: {res_r10['precision_at_10']:.4f} | Recall@5: {res_r10['recall_at_5']:.4f}, Recall@10: {res_r10['recall_at_10']:.4f}")
    print(f"Constant/Dummy -> Prec@5: {res_c10['precision_at_5']:.4f}, Prec@10: {res_c10['precision_at_10']:.4f} | Recall@5: {res_c10['recall_at_5']:.4f}, Recall@10: {res_c10['recall_at_10']:.4f}")
    print("KEY MATHEMATICAL FINDING 2: At K=10, because N=10 <= 10, Precision@10 is 0.5000 and Recall@10 is 1.0000 across ALL orderings (including Reversed and Dummy)!")

    # Test Case 3: Candidate with N=3 items (N < K)
    scores_3 = np.array([80.0, 70.0, 30.0]) # 2 relevant, 1 non-relevant
    df_test3 = pd.DataFrame({"candidate_id": ["cand_E"] * 3, "composite_score": scores_3})
    res_3 = evaluate_candidate_rankings(df_test3, np.array([3, 2, 1], dtype=float), k_list=[5])
    print("\n--- Test Case 3: Candidate with N=3 items (N < K=5) ---")
    print(f"Precision@5: {res_3['precision_at_5']:.4f} (calculated as 2/min(5,3) = 2/3 = {2/3:.4f})")
    print("KEY MATHEMATICAL FINDING 3: When actual_k = min(K, N) is used, Precision@5 uses denominator 3 instead of 5!")

    # Test Case 4: Candidate with 0 relevant items
    scores_0 = np.array([40.0, 30.0, 20.0])
    df_test4 = pd.DataFrame({"candidate_id": ["cand_F"] * 3, "composite_score": scores_0})
    res_0 = evaluate_candidate_rankings(df_test4, np.array([3, 2, 1], dtype=float), k_list=[5])
    print("\n--- Test Case 4: Candidate with 0 relevant items ---")
    print(f"Precision@5: {res_0['precision_at_5']:.4f} | Recall@5 in dict: {'recall_at_5' in res_0} (value: {res_0.get('recall_at_5')})")
    print("KEY MATHEMATICAL FINDING 4: Candidates with 0 relevant items get Precision@K = 0.0, but are omitted from Recall@K denominator!")

if __name__ == "__main__":
    run_controlled_audit()
