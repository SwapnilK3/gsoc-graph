"""
Pydantic schemas for API responses
"""
from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field


# =============================================================================
# BASE SCHEMAS
# =============================================================================

class OrganizationBase(BaseModel):
    """Organization summary"""
    id: int
    website_url: str
    name: str
    logo_url: Optional[str] = None
    known_slugs: list[str] = []
    first_year: Optional[int] = None
    last_year: Optional[int] = None
    
    class Config:
        from_attributes = True


class OrganizationDetail(OrganizationBase):
    """Organization with participation count"""
    participation_count: int = 0
    project_count: int = 0


class ParticipationBase(BaseModel):
    """GSoC Participation summary"""
    id: int
    year: int
    slug: str
    tagline: Optional[str] = None
    ideas_list_url: Optional[str] = None
    categories: list[str] = []
    tech_tags: list[str] = []
    topic_tags: list[str] = []
    logo_url: Optional[str] = None
    
    class Config:
        from_attributes = True


class ParticipationDetail(ParticipationBase):
    """Participation with org info and project count"""
    organization: OrganizationBase
    description_html: Optional[str] = None
    contact_links: list[dict] = []
    project_count: int = 0


class ProjectBase(BaseModel):
    """Project summary"""
    id: str
    title: str
    student_name: Optional[str] = None
    status: Optional[str] = None
    technologies: list[str] = []
    topics: list[str] = []
    code_url: Optional[str] = None
    
    class Config:
        from_attributes = True


class ProjectDetail(ProjectBase):
    """Project with full details"""
    abstract_short: Optional[str] = None
    abstract_html: Optional[str] = None
    mentors: list[str] = []
    year: int = 0
    organization_name: str = ""
    organization_slug: str = ""


# =============================================================================
# FILTER/QUERY SCHEMAS
# =============================================================================

class FilterParams(BaseModel):
    """Common filter parameters"""
    year: Optional[int] = None
    years: Optional[list[int]] = None
    tech: Optional[str] = None
    techs: Optional[list[str]] = None
    topic: Optional[str] = None
    topics: Optional[list[str]] = None
    category: Optional[str] = None
    search: Optional[str] = None
    org_id: Optional[int] = None
    status: Optional[str] = None
    limit: int = Field(default=50, le=500)
    offset: int = 0


# =============================================================================
# RESPONSE SCHEMAS
# =============================================================================

class PaginatedResponse(BaseModel):
    """Paginated response wrapper"""
    total: int
    limit: int
    offset: int
    data: list


class ProjectListResponse(PaginatedResponse):
    """Paginated project list"""
    data: list[ProjectDetail]


class ParticipationListResponse(PaginatedResponse):
    """Paginated participation list"""
    data: list[ParticipationDetail]


class OrganizationListResponse(PaginatedResponse):
    """Paginated organization list"""
    data: list[OrganizationDetail]


# =============================================================================
# STATISTICS SCHEMAS
# =============================================================================

class TagCount(BaseModel):
    """Tag with count"""
    name: str
    count: int


class YearStats(BaseModel):
    """Stats for a year"""
    year: int
    organizations: int
    projects: int


class OverviewStats(BaseModel):
    """Overview statistics"""
    total_organizations: int
    total_participations: int
    total_projects: int
    years_covered: list[int]
    top_technologies: list[TagCount]
    top_topics: list[TagCount]
    top_categories: list[TagCount]
    projects_by_year: list[YearStats]


# =============================================================================
# ADMIN SCHEMAS
# =============================================================================

class ScriptStatus(BaseModel):
    """Script execution status"""
    status: str
    message: str
    details: Optional[dict] = None


class SlugDataStatus(BaseModel):
    """SlugData queue status"""
    total: int
    pending: int
    fetched: int
    failed: int
