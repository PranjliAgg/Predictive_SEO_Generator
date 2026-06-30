import os
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from src.database.models import Base

DATABASE_URL = os.getenv("DATABASE_URL")

engine = create_async_engine(
    DATABASE_URL,
    pool_size = 10,
    max_overflow = 15,
    pool_pre_ping = True
)

async_session = async_sessionmaker(engine, expire_on_commit=False)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    print("[DATABASE] Tables and performance indexes synchronized smoothly via SQLAlchemy")