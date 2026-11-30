import sys

print("Python executable:", sys.executable)
print("Python version:", sys.version)

try:
    import shap
    print("SHAP is installed! Version:", shap.__version__)
except ImportError as e:
    print("SHAP is NOT installed:", e)

try:
    import catboost
    print("CatBoost is installed! Version:", catboost.__version__)
except ImportError as e:
    print("CatBoost is NOT installed:", e)

try:
    import matplotlib
    print("Matplotlib is installed! Version:", matplotlib.__version__)
except ImportError as e:
    print("Matplotlib is NOT installed:", e)

try:
    import seaborn
    print("Seaborn is installed! Version:", seaborn.__version__)
except ImportError as e:
    print("Seaborn is NOT installed:", e)
