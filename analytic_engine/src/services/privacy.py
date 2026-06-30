import os
import hashlib
from datetime import datetime

SALT = os.getenv("ANALYTICS_SALT", "default")

def gen_user_hash(ip_address: str, user_agent: str) -> str:
    today_str = datetime.utcnow().strftime("%Y-%m-%d")
    raw_payload = f"{ip_address}{user_agent}{today_str}{SALT}"
    
    return hashlib.sha256(raw_payload.encode('utf-8')).hexdigest()