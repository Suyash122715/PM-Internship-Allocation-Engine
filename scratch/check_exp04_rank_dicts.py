import json

with open("experiments/final_models/EXP-04a-LAMBDAMART-CAND/metrics.json", "r") as f:
    m4a = json.load(f)
with open("experiments/final_models/EXP-04b-LAMBDAMART-INT/metrics.json", "r") as f:
    m4b = json.load(f)

print("EXP-04a candidate_ranking:", m4a["candidate_ranking"])
print("EXP-04a internship_ranking:", m4a["internship_ranking"])

print("\nEXP-04b internship_ranking:", m4b["internship_ranking"])
print("EXP-04b candidate_ranking:", m4b["candidate_ranking"])
