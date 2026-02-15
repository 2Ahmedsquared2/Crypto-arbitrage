"""
Train ML model to predict arbitrage executability
"""
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, confusion_matrix
import joblib
import json
import os

from src.ml.feature_engineering import FeatureEngineer

print("=== Training Executability Prediction Model ===")
print()

# Load data
engineer = FeatureEngineer()
df = engineer.load_opportunities('data/opportunities/mock_training_data.json')

print(f"Loaded {len(df)} opportunities")
print()

# Engineer features
df = engineer.engineer_features(df)
X, y = engineer.prepare_training_data(df)

print(f"Feature matrix shape: {X.shape}")
print(f"Features: {engineer.feature_columns}")
print(f"Target distribution:")
print(f"  Executable: {y.sum()} ({y.sum()/len(y)*100:.1f}%)")
print(f"  Non-executable: {len(y) - y.sum()} ({(len(y) - y.sum())/len(y)*100:.1f}%)")
print()

# Train/test split
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)

print(f"Train samples: {len(X_train)}")
print(f"Test samples: {len(X_test)}")
print()

# Train Gradient Boosting model (similar to XGBoost but pure sklearn)
print("Training Gradient Boosting model...")
model = GradientBoostingClassifier(
    n_estimators=100,
    max_depth=5,
    learning_rate=0.1,
    random_state=42
)

model.fit(X_train, y_train)
print("✅ Model trained")
print()

# Evaluate
y_pred = model.predict(X_test)
y_pred_proba = model.predict_proba(X_test)[:, 1]

accuracy = accuracy_score(y_test, y_pred)
precision, recall, f1, _ = precision_recall_fscore_support(
    y_test, y_pred, average='binary'
)

print("=== Model Performance ===")
print(f"Accuracy: {accuracy:.4f} ({accuracy*100:.1f}%)")
print(f"Precision: {precision:.4f} ({precision*100:.1f}%)")
print(f"Recall: {recall:.4f} ({recall*100:.1f}%)")
print(f"F1 Score: {f1:.4f} ({f1*100:.1f}%)")
print()

# Confusion matrix
cm = confusion_matrix(y_test, y_pred)
print("Confusion Matrix:")
print(f"  True Negatives: {cm[0][0]}, False Positives: {cm[0][1]}")
print(f"  False Negatives: {cm[1][0]}, True Positives: {cm[1][1]}")
print()

# Feature importance
feature_importance = pd.DataFrame({
    'feature': engineer.feature_columns,
    'importance': model.feature_importances_
}).sort_values('importance', ascending=False)

print("Feature Importance:")
for idx, row in feature_importance.iterrows():
    print(f"  {row['feature']}: {row['importance']:.4f}")
print()

# Save model
os.makedirs('src/ml', exist_ok=True)
joblib.dump(model, 'src/ml/executability_model.pkl')
joblib.dump(engineer.feature_columns, 'src/ml/feature_columns.pkl')

print("✅ Model saved to src/ml/executability_model.pkl")
print()

# Save metrics for dashboard
metrics = {
    'accuracy': float(accuracy),
    'precision': float(precision),
    'recall': float(recall),
    'f1_score': float(f1),
    'feature_importance': feature_importance.to_dict('records')
}

os.makedirs('data', exist_ok=True)
with open('data/ml_metrics.json', 'w') as f:
    json.dump(metrics, f, indent=2)

print("✅ Metrics saved to data/ml_metrics.json")
print()
print("=== Training Complete ===")
