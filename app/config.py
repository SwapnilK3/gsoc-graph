"""
Database Configuration for GSoC Insight Engine
Uses Tortoise ORM with SQLite (can switch to PostgreSQL for production)
"""
import os
from dotenv import load_dotenv

load_dotenv()

# Database URL - SQLite for development, PostgreSQL for production
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite://db.sqlite3")

# Tortoise ORM Configuration
TORTOISE_ORM = {
    "connections": {
        "default": DATABASE_URL
    },
    "apps": {
        "models": {
            "models": ["app.models"],
            "default_connection": "default",
        }
    },
    "use_tz": True,
    "timezone": "UTC"
}

# GSoC API Configuration
GSOC_API_BASE_URL = "https://summerofcode.withgoogle.com/api"

# Available years to scrape (GSoC archive years)
GSOC_YEARS = list(range(2009, 2025))  # 2009 to 2024

# Rate limiting settings
RATE_LIMIT_DELAY = 0.5  # seconds between API calls
MAX_RETRIES = 3
REQUEST_TIMEOUT = 30  # seconds
