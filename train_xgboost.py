import pandas as pd
from sqlalchemy import create_engine
import xgboost as xgb
from sklearn.model_selection import train_test_split
from sklearn.metrics import root_mean_squared_error, r2_score
import pymongo
import os
import json

def extract_mongo_features():
    """Extracts text configurations directly from your MongoDB collections."""
    client = pymongo.MongoClient("mongodb://localhost:27017/") # Adjust to your URI config
    db = client["travel_seo"]
    col = db["generated_content"]
    
    records = list(col.find({}, {"_id": 0, "route_id": 1, "features": 1}))
    flattened = []
    for r in records:
        if "features" in r and r["route_id"]:
            feat = r["features"]
            feat["route_id"] = r["route_id"]
            flattened.append(feat)
            
    df = pd.DataFrame(flattened)
    print(f"📦 [MONGO] Extracted {len(df)} structural copy layouts.")
    return df

def extract_postgres_metrics():
    """Queries your updated database views to pull clean user interaction metrics."""
    engine = create_engine("postgresql+psycopg://postgres:password123@localhost:5432/analytics")
    
    query = """
        SELECT 
            route_id,
            total_page_views,
            total_clicks,
            avg_dwell_time_seconds AS avg_dwell_time,
            mobile_traffic_percentage AS mobile_pct,
            domestic_traffic_percentage AS domestic_pct
        FROM v_ml_features_composite;
    """
    df = pd.read_sql(query, engine)
    print(f"🚀 [POSTGRES] Extracted {len(df)} behavioral performance rows.")
    return df

def engineer_features(merged_df, target_column):
    merged_df["click_rate"] = merged_df["total_clicks"] / merged_df["total_page_views"].clamp(min=1)
    merged_df["revenue_score"] = merged_df["click_rate"] * merged_df["our_price"]
    
    merged_df = merged_df.fillna(0.0)
    
    # Explicitly register our new composite tracking metrics inside the training array
    feature_columns = [
        "word_count", 
        "title_length", 
        "meta_length", 
        "price_delta",
        "avg_dwell_time", 
        "mobile_pct",     
        "domestic_pct"    
    ]
    
    X = merged_df[feature_columns]
    y = merged_df[target_column]
    return X, y, feature_columns

def train_and_evaluate(X, y, feature_cols, target):
    if len(X) < 5:
        raise ValueError("Insufficient data volume to run train-test split operations safely.")
        
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    
    model = xgb.XGBRegressor(n_estimators=100, max_depth=4, learning_rate=0.05, random_state=42)
    model.fit(X_train, y_train)
    
    preds = model.predict(X_test)
    rmse = root_mean_squared_error(y_test, preds)
    r2 = r2_score(y_test, preds)
    
    print("\n📊 Model Performance Summary:")
    print(f"-> Target Label Associated: {target}")
    print(f"-> Validation RMSE: {rmse:.4f}")
    print(f"-> R² Score: {r2:.4f}")
    
    imp = pd.DataFrame({"Feature": feature_cols, "Importance": model.feature_importances_})
    print("\n🏆 Feature Importance Ranking Matrix:")
    print(imp.sort_values(by="Importance", ascending=False).to_string(index=False))
    
    return model

if __name__ == "__main__":
    m_df = extract_mongo_features()
    p_df = extract_postgres_metrics()
    
    if m_df.empty or p_df.empty:
        print("❌ Pipeline execution aborted: Found empty database metrics.")
    else:
        joined = pd.merge(m_df, p_df, on="route_id", how="inner")
        X, y, columns = engineer_features(joined, "revenue_score")
        trained_model = train_and_evaluate(X, y, columns, "revenue_score")
        trained_model.save_model("xgboost_content_model.json")