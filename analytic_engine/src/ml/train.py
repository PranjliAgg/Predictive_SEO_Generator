import os
import joblib
import pandas as pd
import numpy as np
from sqlalchemy import create_engine
import xgboost as xgb
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_squared_error, r2_score

# Database connection parameter matching your analytics core setup
POSTGRES_URI = "postgresql+psycopg://postgres:password123@localhost:5432/analytics"
MODEL_DIR = os.path.join(os.path.dirname(__file__), "models")

def load_training_data() -> pd.DataFrame:
    """
    Pulls live composite optimization metrics from the SQLAlchemy view layer.
    """
    engine = create_engine(POSTGRES_URI)
    query = "SELECT * FROM v_ml_features_composite;"
    df = pd.read_sql_query(query, engine)
    return df

def generate_mock_targets(df: pd.DataFrame) -> pd.DataFrame:
    """
    Helper to bootstrap training if your local database doesn't have 
    enough conversion history yet. Maps a realistic formula for target conversion rate.
    """
    np.random.seed(42)
    # Target conversion rate calculation driven loosely by click ratio and engagement duration
    base_conversion = (df['total_clicks'] / (df['total_page_views'] + 1)) * 10.0
    duration_bonus = np.log1p(df['avg_dwell_time_seconds']) * 1.5
    
    df['target_conversion_rate'] = base_conversion + duration_bonus + np.random.normal(0, 0.2, len(df))
    # Clip values to valid percentage ranges
    df['target_conversion_rate'] = df['target_conversion_rate'].clip(0.1, 15.0)
    return df

def train_conversion_model():
    """
    Executes the training loop, evaluates feature importances, and caches the model file.
    """
    print("🚀 [ML ENGINE] Initializing features ingestion pass...")
    df = load_training_data()
    
    if df.empty or len(df)<100:
        print("⚠️ [ML ENGINE] Ingestion view empty. Bootstrapping evaluation matrix with dummy synthetic distributions...")
        # Build synthetic features for local development testing until more events compile
        dummy_data = {
            'route_id': [f'route_{i}' for i in range(2500)], 
            'total_page_views': np.random.randint(50, 5000, 2500),
            'total_clicks': np.random.randint(2, 600, 2500),
            'avg_dwell_time_seconds': np.random.uniform(2.0, 120.0, 2500),
            'mobile_traffic_percentage': np.random.uniform(10.0, 95.0, 2500),
            'domestic_traffic_percentage': np.random.uniform(10.0, 95.0, 2500),
        }
        df = pd.DataFrame(dummy_data)
        
    df = generate_mock_targets(df)
    
    # Isolate training features from target labels
    feature_cols = [
        'total_page_views', 
        'total_clicks', 
        'avg_dwell_time_seconds', 
        'mobile_traffic_percentage', 
        'domestic_traffic_percentage'
    ]
    
    X = df[feature_cols]
    y = df['target_conversion_rate']
    
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    
    print(f"📊 [ML ENGINE] Training XGBoost Regressor over {len(X_train)} dataset splits...")
    
    # Initialize the model instance optimized for layout feature evaluation
    model = xgb.XGBRegressor(
        n_estimators=100,
        max_depth=4,
        learning_rate=0.08,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=42
    )
    
    model.fit(X_train, y_train)
    
    # Evaluate performance
    predictions = model.predict(X_test)
    rmse = np.sqrt(mean_squared_error(y_test, predictions))
    r2 = r2_score(y_test, predictions)
    
    print(f"✅ [ML ENGINE] Training validation cycle complete. Performance Metrics:")
    print(f"   • Root Mean Squared Error (RMSE): {rmse:.4f}")
    print(f"   • R² Score (Fit Quality): {r2:.4f}")
    
    # Persist the trained model file to disk
    os.makedirs(MODEL_DIR, exist_ok=True)
    model_path = os.path.join(MODEL_DIR, "conversion_regressor.joblib")
    meta_path = os.path.join(MODEL_DIR, "model_meta.json")
    
    joblib.dump(model, model_path)
    
    # Save accompanying features metadata configuration map
    import json
    with open(meta_path, 'w') as f:
        json.dump({"features": feature_cols, "trained_at": str(pd.Timestamp.now())}, f)
        
    print(f"💾 [ML ENGINE] Model binaries cached cleanly to: {model_path}")

if __name__ == "__main__":
    train_conversion_model()