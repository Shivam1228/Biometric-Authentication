from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.pool import StaticPool
from config.paths import DATA_DIR

DATABASE_URL = f"sqlite+aiosqlite:///{DATA_DIR}/attendance.db"

# SQLite with aiosqlite doesn't support pool_size/max_overflow parameters
# Use StaticPool for better compatibility
engine = create_async_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},  # Needed for SQLite
    poolclass=StaticPool,  # SQLite doesn't benefit from connection pooling
    echo=False,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
)


async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
