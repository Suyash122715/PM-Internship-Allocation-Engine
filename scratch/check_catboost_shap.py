from catboost import CatBoostRegressor, Pool
import numpy as np

# Create tiny dummy model
X = np.random.randn(20, 5)
y = np.random.randn(20)
model = CatBoostRegressor(iterations=10, verbose=False)
model.fit(X, y)

pool = Pool(X)
shap_values = model.get_feature_importance(data=pool, type="ShapValues")
print("CatBoost native ShapValues shape:", shap_values.shape)

try:
    shap_interactions = model.get_feature_importance(data=pool, type="ShapInteractionValues")
    print("CatBoost native ShapInteractionValues shape:", shap_interactions.shape)
except Exception as e:
    print("CatBoost native ShapInteractionValues error:", e)
