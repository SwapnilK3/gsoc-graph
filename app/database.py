"""
Database initialization utilities
"""
from tortoise import Tortoise
from app.config import TORTOISE_ORM


async def init_db():
    """Initialize database connection and create tables"""
    await Tortoise.init(config=TORTOISE_ORM)
    await Tortoise.generate_schemas()


async def close_db():
    """Close database connections"""
    await Tortoise.close_connections()
