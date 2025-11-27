"""
GSoC API Client
Handles all communication with Google Summer of Code API
"""
import asyncio
from typing import Optional
from datetime import datetime

import httpx
from pydantic import BaseModel, Field

from app.config import (
    GSOC_API_BASE_URL,
    RATE_LIMIT_DELAY,
    MAX_RETRIES,
    REQUEST_TIMEOUT
)


# =============================================================================
# PYDANTIC SCHEMAS (API Response Validation)
# =============================================================================

class ContactLink(BaseModel):
    """Contact link from API (format varies by year)"""
    name: Optional[str] = None
    value: Optional[str] = None  # 2024+ format
    url: Optional[str] = None    # 2020 format
    
    def get_url(self) -> Optional[str]:
        """Get the URL regardless of format"""
        return self.value or self.url


class OrganizationListing(BaseModel):
    """Organization data from Listing API"""
    slug: str
    name: str
    program_slug: str  # Year as string (e.g., "2024" or "2020")
    
    logo_url: Optional[str] = None
    website_url: Optional[str] = None
    tagline: Optional[str] = None
    description_html: Optional[str] = None
    ideas_list_url: Optional[str] = None
    logo_bg_color: Optional[str] = None
    date_created: Optional[str] = None
    
    tech_tags: list[str] = Field(default_factory=list)
    topic_tags: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    contact_links: list[ContactLink] = Field(default_factory=list)
    
    class Config:
        extra = "ignore"
        populate_by_name = True
    
    @property
    def year(self) -> int:
        """Extract year from program_slug"""
        return int(self.program_slug)


class ProjectData(BaseModel):
    """Project data from Retrieve API"""
    id: str
    title: str
    
    contributor_display_name: Optional[str] = None
    student_name: Optional[str] = None  # Fallback field name
    
    abstract_short: Optional[str] = None
    abstract_html: Optional[str] = None
    
    mentor_names: list[str] = Field(default_factory=list)
    tech_tags: list[str] = Field(default_factory=list)
    topic_tags: list[str] = Field(default_factory=list)
    
    project_code_url: Optional[str] = None
    status: Optional[str] = None
    program_slug: Optional[str] = None
    
    date_created: Optional[str] = None
    date_archived: Optional[str] = None
    
    organization_name: Optional[str] = None
    organization_slug: Optional[str] = None
    
    class Config:
        # Allow extra fields from API without failing
        extra = "ignore"
        # Allow population by field name
        populate_by_name = True
    
    def get_student_name(self) -> Optional[str]:
        """Get student name from either field"""
        return self.contributor_display_name or self.student_name


class OrganizationDetail(OrganizationListing):
    """Organization detail from Retrieve API (includes projects)"""
    projects: list[ProjectData] = Field(default_factory=list)
    
    class Config:
        extra = "ignore"
        populate_by_name = True


# =============================================================================
# API CLIENT
# =============================================================================

class GSoCAPIClient:
    """
    Async client for GSoC API with rate limiting and retry logic
    
    Usage:
        async with GSoCAPIClient() as client:
            orgs = await client.get_organizations(2024)
            details = await client.get_organization_details(2024, "python-software-foundation")
    """
    
    def __init__(
        self,
        base_url: str = GSOC_API_BASE_URL,
        rate_limit_delay: float = RATE_LIMIT_DELAY,
        max_retries: int = MAX_RETRIES,
        timeout: int = REQUEST_TIMEOUT
    ):
        self.base_url = base_url
        self.rate_limit_delay = rate_limit_delay
        self.max_retries = max_retries
        self.timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None
        self._last_request_time: Optional[float] = None
    
    async def __aenter__(self):
        self._client = httpx.AsyncClient(timeout=self.timeout)
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._client:
            await self._client.aclose()
    
    async def _rate_limit(self):
        """Ensure we don't exceed rate limits"""
        if self._last_request_time:
            elapsed = asyncio.get_event_loop().time() - self._last_request_time
            if elapsed < self.rate_limit_delay:
                await asyncio.sleep(self.rate_limit_delay - elapsed)
        self._last_request_time = asyncio.get_event_loop().time()
    
    async def _make_request(self, url: str) -> dict:
        """Make HTTP request with retry logic"""
        await self._rate_limit()
        
        last_error = None
        for attempt in range(self.max_retries):
            try:
                response = await self._client.get(url)
                response.raise_for_status()
                return response.json()
            except httpx.HTTPStatusError as e:
                last_error = e
                if e.response.status_code == 404:
                    raise  # Don't retry 404s
                if e.response.status_code == 429:  # Rate limited
                    await asyncio.sleep(self.rate_limit_delay * (attempt + 2))
            except httpx.RequestError as e:
                last_error = e
                await asyncio.sleep(self.rate_limit_delay * (attempt + 1))
        
        raise last_error or Exception(f"Failed to fetch {url}")
    
    # =========================================================================
    # LISTING API
    # =========================================================================
    
    def _get_listing_url(self, year: int) -> str:
        """Get the listing API URL for a specific year"""
        # Archive format for older years
        return f"{self.base_url}/archive/programs/{year}/organizations/"
    
    async def get_organizations(self, year: int) -> list[OrganizationListing]:
        """
        Fetch all organizations for a specific year
        
        Args:
            year: GSoC year (e.g., 2024)
            
        Returns:
            List of OrganizationListing objects
        """
        url = self._get_listing_url(year)
        
        try:
            data = await self._make_request(url)
            
            # API returns a list of organizations
            if isinstance(data, list):
                return [OrganizationListing(**org) for org in data]
            
            # Some years might return paginated data
            if isinstance(data, dict) and "results" in data:
                return [OrganizationListing(**org) for org in data["results"]]
            
            return []
            
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return []  # Year not available
            raise
    
    # =========================================================================
    # RETRIEVE API
    # =========================================================================
    
    def _get_detail_url(self, year: int, slug: str) -> str:
        """Get the detail API URL for a specific organization"""
        return f"{self.base_url}/archive/programs/{year}/organizations/{slug}/"
    
    async def get_organization_details(
        self, 
        year: int, 
        slug: str
    ) -> Optional[OrganizationDetail]:
        """
        Fetch detailed info for a specific organization
        
        Args:
            year: GSoC year (e.g., 2024)
            slug: Organization slug (e.g., "python-software-foundation")
            
        Returns:
            OrganizationDetail object or None if not found
        """
        url = self._get_detail_url(year, slug)
        
        try:
            data = await self._make_request(url)
            return OrganizationDetail(**data)
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise
    
    # =========================================================================
    # BULK OPERATIONS
    # =========================================================================
    
    async def get_all_organizations_for_years(
        self, 
        years: list[int],
        progress_callback: Optional[callable] = None
    ) -> dict[int, list[OrganizationListing]]:
        """
        Fetch organizations for multiple years
        
        Args:
            years: List of years to fetch
            progress_callback: Optional callback(year, count) for progress updates
            
        Returns:
            Dict mapping year -> list of organizations
        """
        results = {}
        
        for year in years:
            orgs = await self.get_organizations(year)
            results[year] = orgs
            
            if progress_callback:
                progress_callback(year, len(orgs))
        
        return results
