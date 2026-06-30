from typing import Optional
from fastapi import APIRouter, Request, BackgroundTasks, status
from pydantic import BaseModel, Field
from user_agents import parse
import httpx
from datetime import datetime, timezone
import re

from src.database.models import PageView
from src.database.session import async_session
from src.services.privacy import gen_user_hash

router = APIRouter(prefix="/api")

class IngestionPayload(BaseModel):
    site_id: str
    session_id: str
    path: str
    url: str
    referrer: Optional[str] = Field(default="direct")
    event_name: str
    meta: Optional[str] = Field(default="{}")
    timestamp: str

async def get_country_from_ip(ipaddr: str) -> str:
    if ipaddr in ("127.0.0.1", "localhost", "::1") or ipaddr.startswith("192.168."):
        return "Local"
    try:
        async with httpx.AsyncClient(timeout=1.0) as client:
            res = await client.get(f"https://ipapi.co/{ipaddr}/json/")
            if res.status_code == 200:
                return res.json().get("country_name", "Unknown")
    except:
        pass
    return "Unknown"

async def save_event_worker(
    site_id: str, session_id: str, path: str, url: str, referrer: str,
    event_name: str, meta: str, user_hash: str, browser: str, os: str,
    device_type: str, ip_address: str, timestamp_str: str
):
    country = await get_country_from_ip(ip_address)
    
    try:
        event_time = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
    except:
        event_time = datetime.now(timezone.utc)

    # Clean path patterns to match content identifiers (e.g., /delhi-to-mumbai-flights)
    route_id = "global"
    path_clean = path.lower().strip()
    match = re.search(r'([a-z]+)(?:-to-|-|_)([a-z]+)', path_clean)
    if match:
        route_id = f"{match.group(1)}_{match.group(2)}"

    async with async_session() as session:
        async with session.begin():
            new_record = PageView(
                site_id=site_id,
                session_id=session_id,
                route_id=route_id,
                timestamp=event_time,
                path=path,
                url=url,
                referrer=referrer,
                event_name=event_name,
                meta=meta,
                user_hash=user_hash,
                browser=browser[:50] if browser else None,
                os=os[:50] if os else None,
                device_type=device_type,
                country=country
            )
            session.add(new_record)

@router.post("/event", status_code=status.HTTP_202_ACCEPTED)
async def ingest_event(payload: IngestionPayload, request: Request, background_tasks: BackgroundTasks):
    # Fallback structure handles reverse proxy headers cleanly
    xff = request.headers.get("x-forwarded-for")
    ip = xff.split(",")[0].strip() if xff else (request.client.host if request.client else "127.0.0.1")
    ua = request.headers.get("user-agent", "Unknown-Browser")

    user_hash = gen_user_hash(ip, ua)
    parsed_ua = parse(ua)
    device_type = "Mobile" if parsed_ua.is_mobile else ("Tablet" if parsed_ua.is_tablet else "Desktop")

    background_tasks.add_task(
        save_event_worker,
        payload.site_id, payload.session_id, payload.path, payload.url, payload.referrer,
        payload.event_name, payload.meta, user_hash, parsed_ua.browser.family,
        parsed_ua.os.family, device_type, ip, payload.timestamp
    )
    return {"status": "accepted"}