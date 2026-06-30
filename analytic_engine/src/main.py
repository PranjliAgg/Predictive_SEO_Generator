import asyncio
from contextlib import asynccontextmanager
from dotenv import load_dotenv

from fastapi import FastAPI, Request, status, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles

load_dotenv()

from src.database.session import init_db, engine, async_session
from src.database.models import Base
from src.api.ingestion import router as ingestion_router
from src.api.analytics import router as analytics_router
from src.api.optimizer import router as optimizer_router
from src.services.aggregation import hourly_rollups
from src.ml.train import train_conversion_model

import sys
import os
# If database.py is in a parent folder or sibling folder, append to path if needed:
sys.path.append(os.path.dirname(os.path.abspath(__file__)) + "/../../seo_routes")

try:
    import database
except ImportError:
    # Quick standalone fallback inline declaration if your module mapping breaks across folders
    from pymongo import MongoClient
    class DatabaseFallback:
        def __init__(self):
            # Fall back to default local connection strings
            self.client = MongoClient("mongodb://localhost:27017")
            self.db = self.client["seo_routes_db"]
    database = DatabaseFallback()


async def run_aggregations_every_interval(interval_seconds: int = 300):
    print("[SCHEDULER] Background rollup scheduler initialized.")
    while True:
        try:
            await asyncio.sleep(interval_seconds)
            
            #print("[SCHEDULER] Running scheduled hourly rollups...")
            async with async_session() as session:
                async with session.begin():
                    await hourly_rollups(session)
            #print("[SCHEDULER] Rollups completed successfully.")
            
        except asyncio.CancelledError:
            print("[SCHEDULER] Background scheduler task stopped.")
            break
        except Exception as e:
            print(f"[SCHEDULER] Error occurred during scheduled rollup: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. Initialize and verify database schema matrix arrays
    await init_db()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("[DATABASE] Schema validation complete, tables verified.")

    # 2. ── PHASE 5 INTEGRATION: TRAIN XGBOOST REGRESSOR ASYNCHRONOUSLY ──
    print("🚀 [STARTUP] Offloading conversion predictor training to worker thread...")
    try:
        # We wrap the CPU-heavy blocking ML pass to keep the event loop responsive
        await asyncio.to_thread(train_conversion_model)
    except Exception as e:
        print(f"⚠️ [ML BOOT ENTRY] Local model auto-training pass skipped: {e}")

    # 3. Fire up background data rollup pipeline schedules
    scheduler_task = asyncio.create_task(run_aggregations_every_interval(interval_seconds=15))
    
    yield

    # 4. Teardown cycles on application exit
    scheduler_task.cancel()
    await asyncio.gather(scheduler_task, return_exceptions=True)

    await engine.dispose()
    print("[DATABASE] Connection pooling offline..")



app = FastAPI(
    title = "Analytics Engine",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_origin_regex="file://.*",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/public", StaticFiles(directory="public"), name="public")

app.include_router(ingestion_router)
app.include_router(analytics_router)
app.include_router(optimizer_router)


# @app.on_event("startup")
# async def startup_event():
#     from src.database.session import engine
#     from src.database.models import Base
#     async with engine.begin() as conn:
#         await conn.run_sync(Base.metadata.create_all)


@app.get("/health")
def health():
    return {"status": "operational"}


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Temporary Diagnostic Tool: Prints the exact data structural mismatch to your terminal"""
    print("❌ DETECTED DATA MISMATCH:")
    print(f"-> Sent Body: {await request.body()}")
    print(f"-> Validation Errors: {exc.errors()}")
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors(), "body": str(await request.body())}
    )



@app.get("/api/sections/{route_id}")
async def get_route_sections_configuration(route_id: str):
    """
    Exposes active section variations, titles, and layout structures 
    to tracking analytics suites or frontend render controllers.
    """
    try:
        # Check if we have processed this specific corridor document in MongoDB
        cached_content = database.db["generated_content"].find_one({"route_id": route_id.strip().lower()})
        
        if not cached_content:
            # Drop back gracefully to a baseline configuration structure instead of breaking
            return {
                "route_id": route_id,
                "status": "unoptimized",
                "active_layout": ["intro", "pricing", "faq"],
                "active_variant": "var_seo_control"
            }
            
        # Return structural layout specifications to the caller
        return {
            "route_id": route_id,
            "status": "optimized",
            "title_tag": cached_content.get("title_tag"),
            "meta_description": cached_content.get("meta_description"),
            "predicted_conversion_index": cached_content.get("features", {}).get("predicted_conversion_index", None),
            "active_layout": ["intro", "pricing", "faq"]
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database retrieval layer error: {str(e)}")