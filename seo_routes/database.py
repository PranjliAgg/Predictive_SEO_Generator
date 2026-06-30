from datetime import datetime, timedelta, timezone
from pymongo import MongoClient
import pandas as pd
from sqlalchemy import create_engine
import requests

import config

client = MongoClient(config.MONGO_URI)
db = client[config.DB_NAME]

cache_col = db["route_cache"]
chunks_col = db["chunks"]
generated_content_col = db["generated_content"]


def is_cache_fresh(source: str, destination: str) -> bool:
    route_id = f"{source.lower().strip()}_{destination.lower().strip()}"
    cache_entry = cache_col.find_one({"route_id": route_id})
    if not cache_entry:
        return False
    return datetime.utcnow() - cache_entry["timestamp"] < timedelta(hours=config.CACHE_EXPIRY_HOURS)


def fetch_cache_md(source: str, destination: str) -> list:
    route_id = f"{source.lower().strip()}_{destination.lower().strip()}"
    return list(chunks_col.find({"route_id": route_id}))


def overwrite_cache(source: str, destination: str, raw_pages: list):
    route_id = f"{source.lower().strip()}_{destination.lower().strip()}"
    current_time = datetime.now(timezone.utc)

    chunks_col.delete_many({"route_id": route_id})

    if raw_pages:
        for page in raw_pages:
            page["route_id"] = route_id
            page["timestamp"] = current_time
        chunks_col.insert_many(raw_pages)

    cache_col.update_one(
        {"route_id": route_id},
        {"$set":
         {"route_id": route_id,
          "source": source.lower().strip(),
          "destination": destination.lower().strip(),
          "timestamp": current_time}},
        upsert=True
    )


def get_cached_audit_report(source: str, destination: str) -> str | None:
    route_id = f"{source.lower().strip()}_{destination.lower().strip()}"
    cache_entry = cache_col.find_one({"route_id": route_id})

    if cache_entry and "audit_report_md" in cache_entry:
        print(f"[DB LOG] Found cached SEO Audit Report markdown for route: {route_id}")
        return cache_entry["audit_report_md"]
    return None


def save_audit_report_to_cache(source: str, destination: str, report_markdown: str, competitor_price: float | None, platform_lowest_price: float | None):
    route_id = f"{source.lower().strip()}_{destination.lower().strip()}"
    current_time = datetime.now(timezone.utc)

    update_payload = {
       "route_id": route_id,
       "source": source.lower().strip(),
       "destination": destination.lower().strip(),
       "audit_report_md": report_markdown,
       "timestamp": current_time
    }

    if platform_lowest_price is not None:
        update_payload["platform_lowest_price"] = platform_lowest_price

    if competitor_price is not None:
        update_payload["competitor_price"] = competitor_price

    cache_col.update_one(
        {"route_id": route_id},
        {"$set": update_payload},
        upsert=True
    )
    print(f"[DB LOG] Successfully saved SEO Audit Report to master cache for route: {route_id}")


# ── FIXED: Accepts route_id directly (previously required source + destination) ──────────────
def save_generated_content_meta(
    route_id: str,
    title_tag: str,
    meta_description: str,
    body_text: str,
    competitor_price: float | None,
    our_price: float | None
):
    """
    Saves generated content and its ML-ready feature attributes to MongoDB.
    These features are later extracted by train_xgboost.py and joined with
    PostgreSQL traffic data on route_id to train the XGBoost model.
    """
    current_time = datetime.now(timezone.utc)

    word_count = len(body_text.split())
    price_delta = None
    if our_price is not None and competitor_price is not None:
        price_delta = round(our_price - competitor_price, 2)

    meta_payload = {
        "route_id": route_id,
        "timestamp": current_time,
        "title_tag": title_tag,
        "meta_description": meta_description,
        "body_text": body_text,
        "features": {
            "word_count": word_count,
            "title_length": len(title_tag),
            "meta_length": len(meta_description),
            "our_price": our_price,
            "competitor_price": competitor_price,
            "price_delta": price_delta,
        }
    }

    generated_content_col.update_one(
        {"route_id": route_id},
        {"$set": meta_payload},
        upsert=True
    )
    print(f"[DB LOG] Saved ML feature attributes for XGBoost training — route: {route_id}")



def fetch_live_section_signals(route_id: str) -> dict:
    """
    Queries the live PostgreSQL optimization view layer to extract look-time 
    durations per section for a specific travel corridor.
    """
    # Use your dedicated production connection string matching analytic_engine/.env
    analytics_api_url = f"http://127.0.0.1:8001/api/sections/{route_id}"
    
    try:
        response = requests.get(analytics_api_url, timeout=3.0)
        if response.status_code == 200:
            data = response.json()
            # If your engine returns a raw database list, map it into a fast lookup dict
            if isinstance(data, list):
                return {item['section_id']: item['avg_attention_span_seconds'] for item in data}
            return data
        return {}
    except Exception as e:
        print(f"⚠️ [DATABASE SIGNALS] Analytics engine unreachable, defaulting: {e}")
        return {}