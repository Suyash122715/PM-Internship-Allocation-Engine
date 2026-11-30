import os

final_models_dir = "experiments/final_models"
items = sorted(os.listdir(final_models_dir))

for item in items:
    item_path = os.path.join(final_models_dir, item)
    if os.path.isdir(item_path):
        subfiles = sorted(os.listdir(item_path))
        print(f"[{item}]: {subfiles}")
    else:
        print(f"File: {item}")
