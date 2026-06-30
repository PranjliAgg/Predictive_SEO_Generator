import os
import joblib
import pandas as pd
import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List

router = APIRouter(prefix="/api/optimize", tags=["Optimization Engine"])

MODEL_PATH = os.path.join(os.path.dirname(__file__), "..", "ml", "models", "conversion_regressor.joblib")

class GenerationCandidate(BaseModel):
    variant_id: str
    headline_text: str
    is_mobile_focused: bool
    estimated_dwell_time: float

class OptimizationRequest(BaseModel):
    route_id: str
    candidates: List[GenerationCandidate]

@router.post("/score-layout")
async def score_and_select_layout(payload: OptimizationRequest):
    """
    Takes layout options, feeds their features to the trained 
    XGBoost model, and returns the mathematically optimal variant.
    """
    if not os.path.exists(MODEL_PATH):
        raise HTTPException(status_code=503, detail="XGBoost prediction model is not trained or cached yet.")
        
    try:
        # Load the serialized model binary
        model = joblib.load(MODEL_PATH)
        
        scoring_rows = []
        for c in payload.candidates:
            scoring_rows.append({
                'total_page_views': 500,  # Context baseline normalizer
                'total_clicks': 25,       # Baseline control
                'avg_dwell_time_seconds': c.estimated_dwell_time,
                'mobile_traffic_percentage': 85.0 if c.is_mobile_focused else 15.0,
                'domestic_traffic_percentage': 90.0
            })
            
        scoring_df = pd.DataFrame(scoring_rows)
        
        # Predict conversion rates using our background worker model
        predicted_scores = model.predict(scoring_df)
        
        results = []
        for idx, candidate in enumerate(payload.candidates):
            results.append({
                "variant_id": candidate.variant_id,
                "headline_text": candidate.headline_text,
                "predicted_conversion_rate": float(predicted_scores[idx])
            })
            
        # Sort variations by highest conversion probability
        results.sort(key=lambda x: x["predicted_conversion_rate"], reverse=True)
        
        return {
            "route_id": payload.route_id,
            "status": "optimized",
            "winning_variant": results[0],
            "all_evaluated_candidates": results
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Inference pipeline execution error: {str(e)}")