from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import os
import sys
import json
import asyncio
import httpx
import numpy as np
import pandas as pd
import xgboost as xgb
from contextlib import asynccontextmanager
from typing import Optional, List, Dict
from sse_starlette.sse import EventSourceResponse

import config
import database
import pipeline.discovery as discovery
import pipeline.filter as filter
import pipeline.scraper as scraper
import pipeline.analyzer as analyzer
import pipeline.generator as generator
from main import main as run_seo_pipeline


ml_models = {}

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Absolute path matching your exact pipeline save destination
    model_path = "/home/v-pranjli.aggarwal/Downloads/integrated_project/xgboost_content_model.json"
    
    try:
        if os.path.exists(model_path):
            booster = xgb.Booster()
            booster.load_model(model_path)
            ml_models["revenue_predictor"] = booster
            print("🚀 [ML INTEGRATION] XGBoost model loaded into memory successfully!")
        else:
            print(f"⚠️ [ML INTEGRATION] Model artifact missing at: {model_path}")
    except Exception as e:
        print(f"❌ [ML INTEGRATION] Runtime error loading XGBoost model: {e}")
        
    yield
    ml_models.clear()

app = FastAPI(
    title="SEO Routes API",
    description="API for SEO crawling and analysis",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class RouteRequest(BaseModel):
    source: str = Field(..., example="Delhi")
    destination: str = Field(..., example="Mumbai")
    force_refresh: Optional[bool] = Field(default=False)
    max_words: Optional[int] = Field(default=800)
    history: Optional[List[Dict]] = Field(default_factory=list)

class RouteFeaturePayload(BaseModel):
    word_count: int
    title_length: int
    meta_length: int
    our_price: float
    competitor_price: float
    price_delta: float


@app.post("/api/predict")
async def predict_revenue_potential(payload: RouteFeaturePayload):
    """
    Proxies layout evaluation directly to the active background worker 
    running the optimized conversion regressor.
    """
    analytics_worker_url = "http://127.0.0.1:8001/api/optimize/score-layout"
    
    # Adapt feature values into candidates matrix formats matching your live model
    simulated_candidates_payload = {
        "route_id": "dynamic_evaluation_pass",
        "candidates": [
            {
                "variant_id": "seo_routes_candidate",
                "headline_text": f"SEO Optimized Page (Length: {payload.word_count})",
                "is_mobile_focused": True,
                "estimated_dwell_time": float(payload.word_count / 15.0) # Derive proxy metrics
            }
        ]
    }
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(analytics_worker_url, json=simulated_candidates_payload, timeout=5.0)
            
        if response.status_code != 200:
            raise HTTPException(status_code=502, detail="ML Scoring cluster engine error")
            
        scoring_results = response.json()
        winning_score = scoring_results["winning_variant"]["predicted_conversion_rate"]
        
        return {
            "status": "success",
            "target_metric": "conversion_probability_score",
            "predicted_value": round(winning_score, 4),
            "interpretation": f"Estimated conversion performance index: {round(winning_score, 2)}%"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to communicate with live ML engine: {str(e)}")


@app.post("/api/generate")
async def generate_content(payload: RouteRequest):
    src = payload.source.lower().strip()
    dst = payload.destination.lower().strip()
    route_id = f"{src}_{dst}"

    if not src or not dst:
        raise HTTPException(status_code=400, detail="Source and Destination parameters cannot be empty")
    
    try:
        # ── REMOVED STATIC COPY SHORT-CIRCUIT ──
        # By removing the absolute 'generated_content' block check here, we guarantee
        # that the execution matrix drops into generator.py on every request to generate
        # alternative candidate arrays, process ML testing weights, and pick live winners.

        audit_report = None
        our_site_chunks = []
        competitor_price = None
        platform_lowest_price = None

        if not payload.history:
            is_report_cached = False

            # ── ⚡ CONDITIONAL AUDIT CACHE ENGINE PASS ──
            # If force_refresh is false, try to pull the existing analysis to bypass heavy scraping steps
            if not payload.force_refresh:
                audit_report = database.get_cached_audit_report(src, dst)
                if audit_report:
                    print(f"⚡ [AUDIT CACHE HIT] Found saved SEO report strategy for {route_id}. Bypassing Crawl4AI scraper loops.")
                    is_report_cached = True
                    cache_entry = database.cache_col.find_one({"route_id": route_id})
                    if cache_entry:
                        competitor_price = cache_entry.get("competitor_price")
                        platform_lowest_price = cache_entry.get("platform_lowest_price")

            # Cold startup loop or forced cache buster execution pass
            if not audit_report:
                print(f"📡 [AUDIT CACHE MISS] Executing SerpAPI link discovery and Crawl4AI pipeline extraction passes...")
                audit_report, is_report_cached, competitor_price, platform_lowest_price = await run_seo_pipeline(src, dst, payload.force_refresh)
                
                if audit_report and "Failure" not in audit_report:
                    database.save_audit_report_to_cache(src, dst, audit_report, competitor_price, platform_lowest_price)

            if not audit_report or audit_report == "Report not generated":
                raise HTTPException(status_code=500, detail="Could not retrieve or generate baseline SEO report")
            
            # Fetch native site chunk variables to serve as grounding facts
            our_site_chunks = list(database.chunks_col.find({
                "route_id": route_id,
                "site_type": "our_site"
            }))

            print(f"[CONTENT PIPELINE] Injecting grounding assets. Passing execution report payload down to generator...")
        
        else:
            print(f"[CONTENT PIPELINE] Conversational edit session detected...")
            cache_entry = database.cache_col.find_one({"route_id": route_id})
            if cache_entry:
                competitor_price = cache_entry.get("competitor_price")
                platform_lowest_price = cache_entry.get("platform_lowest_price")
        
        # ── 🏆 GUARANTEED CROSS-SERVER INTELLIGENCE LOOP TRIGGER ──
        # This execution blocks fires on 100% of pipeline transactions. Even if the SEO audit report text 
        # is read straight out of cache, Gemini will construct fresh candidate layout structures, 
        # ping port 8001 via HTTP POST, and save the optimized winner into MongoDB dynamically!
        event_generator = generator.generate_route_content(  
            src, dst, audit_report, our_site_chunks, payload.max_words, payload.history, competitor_price, platform_lowest_price  
        )

        return EventSourceResponse(event_generator)
    
    except Exception as e:
        print(f"[CONTENT PIPELINE] Exception {e}")
        raise HTTPException(status_code=500, detail=f"Content Generation Failed: {e}")