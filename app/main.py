"""
GSoC Insight Engine - FastAPI Application
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from tortoise import Tortoise

from app.config import TORTOISE_ORM
from app.routes.api import router as api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan - init and close DB"""
    # Startup
    await Tortoise.init(config=TORTOISE_ORM)
    await Tortoise.generate_schemas()
    print("✓ Database connected")
    
    yield
    
    # Shutdown
    await Tortoise.close_connections()
    print("✓ Database disconnected")


# Create FastAPI app
app = FastAPI(
    title="GSoC Insight Engine",
    description="""
    API for exploring Google Summer of Code organizations and projects.
    
    ## Features
    - 🔍 **Search** projects by technology, topic, year, organization
    - 📊 **Statistics** on technologies, topics, and trends
    - 🏢 **Organizations** with participation history
    - 📋 **Projects** with mentor info, abstracts, and code links
    
    ## Filtering
    - Filter projects by `tech`, `topic`, `year`, `status`
    - Search by text in title, abstract, student name
    - Filter organizations by participation year
    
    ## Use Cases
    - Find GSoC projects matching your tech stack
    - Discover organizations working on topics you're interested in
    - Analyze trends in GSoC over the years
    """,
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routes
app.include_router(api_router, prefix="/api/v1")


# Root endpoint
@app.get("/", tags=["Root"])
async def root():
    """API Health Check"""
    return {
        "name": "GSoC Insight Engine",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
        "endpoints": {
            "projects": "/api/v1/projects",
            "organizations": "/api/v1/organizations",
            "participations": "/api/v1/participations",
            "stats": "/api/v1/stats/overview",
            "technologies": "/api/v1/stats/technologies",
            "topics": "/api/v1/stats/topics",
        }
    }


@app.get("/health", tags=["Root"])
async def health_check():
    """Health check endpoint"""
    from app.models import Organization, Project
    
    try:
        org_count = await Organization.all().count()
        proj_count = await Project.all().count()
        return {
            "status": "healthy",
            "database": "connected",
            "organizations": org_count,
            "projects": proj_count,
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "error": str(e),
        }
