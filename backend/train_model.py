from pathlib import Path
from itertools import product
import pandas as pd
import joblib

from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    accuracy_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    f1_score,
    roc_auc_score,
)

# --------------------------------------------------
# Paths
# --------------------------------------------------

BASE_DIR = Path(__file__).parent

data_path = BASE_DIR / "data" / "historical_orders.csv"
model_dir = BASE_DIR / "models"
model_dir.mkdir(exist_ok=True)

breach_model_path = model_dir / "sla_breach_model.pkl"
tat_model_path = model_dir / "tat_regression_model.pkl"
demand_model_path = model_dir / "inventory_demand_model.pkl"

# --------------------------------------------------
# Load Data
# --------------------------------------------------

df = pd.read_csv(data_path)

print(f"\nLoaded {len(df)} historical orders\n")

# --------------------------------------------------
# Features & Target
# --------------------------------------------------

feature_columns = [
    "store_location",
    "lens_type",
    "lens_index",
    "coating",
    "supplier_type",
    "inventory_available",
    "qc_failed_count",
    "current_status",
    "elapsed_hours",
    "remaining_hours",
    "hours_in_current_stage",
    "status_history_count",
    "sla_hours",
]

X = df[feature_columns]
y_breach = df["sla_breached"]
y_tat = df["total_processing_hours"]


def power_band(power: float) -> str:
    if power < -4:
        return "HIGH_MINUS"
    if power < -2:
        return "MID_MINUS"
    if power < 0:
        return "LOW_MINUS"
    if power <= 2:
        return "LOW_PLUS"
    return "HIGH_PLUS"

# --------------------------------------------------
# Train/Test Split
# --------------------------------------------------

train_index, test_index = train_test_split(
    df.index,
    test_size=0.2,
    random_state=42,
    stratify=y_breach,
)
X_train = X.loc[train_index]
X_test = X.loc[test_index]
y_breach_train = y_breach.loc[train_index]
y_breach_test = y_breach.loc[test_index]
y_tat_train = y_tat.loc[train_index]
y_tat_test = y_tat.loc[test_index]

# --------------------------------------------------
# Feature Processing
# --------------------------------------------------

categorical_features = [
    "store_location",
    "lens_type",
    "coating",
    "supplier_type",
    "current_status",
]

numeric_features = [
    "lens_index",
    "inventory_available",
    "qc_failed_count",
    "elapsed_hours",
    "remaining_hours",
    "hours_in_current_stage",
    "status_history_count",
    "sla_hours",
]

preprocessor = ColumnTransformer(
    transformers=[
        (
            "cat",
            OneHotEncoder(handle_unknown="ignore"),
            categorical_features,
        ),
        (
            "num",
            "passthrough",
            numeric_features,
        ),
    ]
)

# --------------------------------------------------
# Model
# --------------------------------------------------

breach_pipeline = Pipeline(
    steps=[
        ("preprocessor", preprocessor),
        (
            "classifier",
            RandomForestClassifier(
                n_estimators=200,
                random_state=42,
            ),
        ),
    ]
)

# --------------------------------------------------
# Train breach classifier
# --------------------------------------------------

breach_pipeline.fit(X_train, y_breach_train)

# --------------------------------------------------
# Evaluate
# --------------------------------------------------

predictions = breach_pipeline.predict(X_test)
probabilities = breach_pipeline.predict_proba(X_test)[:, 1]

accuracy = accuracy_score(y_breach_test, predictions)
precision = precision_score(y_breach_test, predictions)
recall = recall_score(y_breach_test, predictions)
f1 = f1_score(y_breach_test, predictions)
roc_auc = roc_auc_score(y_breach_test, probabilities)

print("========== MODEL EVALUATION ==========")
print(f"Accuracy : {accuracy:.3f}")
print(f"Precision: {precision:.3f}")
print(f"Recall   : {recall:.3f}")
print(f"F1 Score : {f1:.3f}")
print(f"ROC AUC  : {roc_auc:.3f}")
print("======================================")

# --------------------------------------------------
# Train and evaluate TAT regressor
# --------------------------------------------------

tat_pipeline = Pipeline(
    steps=[
        ("preprocessor", preprocessor),
        (
            "regressor",
            RandomForestRegressor(
                n_estimators=250,
                random_state=42,
                min_samples_leaf=2,
                n_jobs=1,
            ),
        ),
    ]
)
tat_pipeline.fit(X_train, y_tat_train)
tat_predictions = tat_pipeline.predict(X_test)

mae = mean_absolute_error(y_tat_test, tat_predictions)
rmse = mean_squared_error(y_tat_test, tat_predictions) ** 0.5
r2 = r2_score(y_tat_test, tat_predictions)

print("\n========== TAT MODEL EVALUATION =======")
print(f"MAE      : {mae:.2f} hours")
print(f"RMSE     : {rmse:.2f} hours")
print(f"R2 Score : {r2:.3f}")
print("======================================")

# --------------------------------------------------
# Save models
# --------------------------------------------------

joblib.dump(breach_pipeline, breach_model_path)
joblib.dump(tat_pipeline, tat_model_path)

print(f"\nBreach model saved to:\n{breach_model_path}")
print(f"\nTAT model saved to:\n{tat_model_path}")

# --------------------------------------------------
# Train historical inventory demand model
# --------------------------------------------------

if "required_power" not in df.columns:
    raise ValueError(
        "historical_orders.csv must include required_power. Regenerate the "
        "synthetic history before training."
    )

df["power_band"] = df["required_power"].astype(float).map(power_band)
df["lens_index"] = df["lens_index"].astype(str)
demand_dimensions = [
    "store_location",
    "lens_type",
    "lens_index",
    "coating",
    "power_band",
]
demand_grid = pd.DataFrame(
    product(
        sorted(df["store_location"].unique()),
        sorted(df["lens_type"].unique()),
        sorted(df["lens_index"].astype(str).unique()),
        sorted(df["coating"].unique()),
        ["HIGH_MINUS", "MID_MINUS", "LOW_MINUS", "LOW_PLUS", "HIGH_PLUS"],
    ),
    columns=demand_dimensions,
)

demand_preprocessor = ColumnTransformer(
    transformers=[
        (
            "cat",
            OneHotEncoder(handle_unknown="ignore"),
            demand_dimensions,
        ),
    ]
)
def aggregate_demand(source: pd.DataFrame) -> pd.DataFrame:
    counts = (
        source.groupby(demand_dimensions)
        .size()
        .rename("historical_order_count")
        .reset_index()
    )
    return demand_grid.merge(
        counts,
        on=demand_dimensions,
        how="left",
    ).fillna({"historical_order_count": 0})


def build_demand_pipeline() -> Pipeline:
    return Pipeline(
        steps=[
            ("preprocessor", demand_preprocessor),
            (
                "regressor",
                RandomForestRegressor(
                    n_estimators=300,
                    random_state=42,
                    min_samples_leaf=1,
                    n_jobs=1,
                ),
            ),
        ]
    )


demand_train_rows, demand_test_rows = train_test_split(
    df,
    test_size=0.2,
    random_state=42,
    stratify=df["store_location"],
)
demand_train = aggregate_demand(demand_train_rows)
demand_test = aggregate_demand(demand_test_rows)
demand_evaluation_pipeline = build_demand_pipeline()
demand_evaluation_pipeline.fit(
    demand_train[demand_dimensions],
    demand_train["historical_order_count"],
)
test_to_train_ratio = len(demand_test_rows) / len(demand_train_rows)
demand_test_predictions = (
    demand_evaluation_pipeline.predict(demand_test[demand_dimensions])
    * test_to_train_ratio
)
demand_mae = mean_absolute_error(
    demand_test["historical_order_count"],
    demand_test_predictions,
)
demand_rmse = mean_squared_error(
    demand_test["historical_order_count"],
    demand_test_predictions,
) ** 0.5
demand_r2 = r2_score(
    demand_test["historical_order_count"],
    demand_test_predictions,
)

demand_training = aggregate_demand(df)
demand_pipeline = build_demand_pipeline()
demand_pipeline.fit(
    demand_training[demand_dimensions],
    demand_training["historical_order_count"],
)
joblib.dump(demand_pipeline, demand_model_path)

print("\n========== INVENTORY DEMAND MODEL =====")
print(f"Raw train orders: {len(demand_train_rows)}")
print(f"Raw test orders : {len(demand_test_rows)}")
print(f"Holdout MAE     : {demand_mae:.2f} orders per segment")
print(f"Holdout RMSE    : {demand_rmse:.2f} orders per segment")
print(f"Holdout R2      : {demand_r2:.3f}")
print(f"Final fit rows  : {len(demand_training)} aggregate segments")
print("======================================")
print(f"\nDemand model saved to:\n{demand_model_path}")
