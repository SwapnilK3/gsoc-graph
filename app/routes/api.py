"""
FastAPI Routes - All API endpoints
"""
from typing import Optional
from fastapi import APIRouter, Query, HTTPException
from tortoise.expressions import Q
from collections import Counter

from app.models import Organization, GSoCParticipation, Project, SlugData, FetchStatus
from app.schemas import (
    OrganizationBase, OrganizationDetail, OrganizationListResponse,
    ParticipationBase, ParticipationDetail, ParticipationListResponse,
    ProjectBase, ProjectDetail, ProjectListResponse,
    OverviewStats, TagCount, YearStats, SlugDataStatus,
)

router = APIRouter()


# =============================================================================
# PROJECTS ENDPOINTS
# =============================================================================

@router.get("/projects", response_model=ProjectListResponse, tags=["Projects"])
async def list_projects(
    year: Optional[int] = Query(None, description="Filter by year"),
    tech: Optional[str] = Query(None, description="Filter by technology (partial match)"),
    topic: Optional[str] = Query(None, description="Filter by topic (partial match)"),
    status: Optional[str] = Query(None, description="Filter by status (passed/failed)"),
    org_id: Optional[int] = Query(None, description="Filter by organization ID"),
    search: Optional[str] = Query(None, description="Search in title, abstract"),
    limit: int = Query(50, le=500, description="Max results"),
    offset: int = Query(0, description="Offset for pagination"),
):
    """
    List projects with filters.
    
    Filter by technology, topic, year, organization, or search text.
    """
    query = Project.all().prefetch_related("participation", "participation__organization")
    
    filters = []
    
    if year:
        filters.append(Q(participation__year=year))
    
    if status:
        filters.append(Q(status=status))
    
    if org_id:
        filters.append(Q(participation__organization_id=org_id))
    
    if search:
        filters.append(
            Q(title__icontains=search) | 
            Q(abstract_short__icontains=search) |
            Q(student_name__icontains=search)
        )
    
    # Apply filters
    if filters:
        query = query.filter(*filters)
    
    # Get all for JSON field filtering
    all_projects = await query.all()
    
    # Filter by tech/topic (JSON array contains)
    if tech:
        tech_lower = tech.lower()
        all_projects = [
            p for p in all_projects 
            if any(tech_lower in t.lower() for t in (p.technologies or []))
        ]
    
    if topic:
        topic_lower = topic.lower()
        all_projects = [
            p for p in all_projects 
            if any(topic_lower in t.lower() for t in (p.topics or []))
        ]
    
    total = len(all_projects)
    
    # Paginate
    paginated = all_projects[offset:offset + limit]
    
    # Build response
    data = []
    for p in paginated:
        part = p.participation
        org = part.organization
        data.append(ProjectDetail(
            id=p.id,
            title=p.title,
            student_name=p.student_name,
            status=p.status,
            technologies=p.technologies or [],
            topics=p.topics or [],
            code_url=p.code_url,
            abstract_short=p.abstract_short,
            abstract_html=p.abstract_html,
            mentors=p.mentors or [],
            year=part.year,
            organization_name=org.name,
            organization_slug=part.slug,
        ))
    
    return ProjectListResponse(total=total, limit=limit, offset=offset, data=data)


@router.get("/projects/{project_id}", response_model=ProjectDetail, tags=["Projects"])
async def get_project(project_id: str):
    """Get a single project by ID"""
    project = await Project.filter(id=project_id).prefetch_related(
        "participation", "participation__organization"
    ).first()
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    part = project.participation
    org = part.organization
    
    return ProjectDetail(
        id=project.id,
        title=project.title,
        student_name=project.student_name,
        status=project.status,
        technologies=project.technologies or [],
        topics=project.topics or [],
        code_url=project.code_url,
        abstract_short=project.abstract_short,
        abstract_html=project.abstract_html,
        mentors=project.mentors or [],
        year=part.year,
        organization_name=org.name,
        organization_slug=part.slug,
    )


# =============================================================================
# ORGANIZATIONS ENDPOINTS
# =============================================================================

@router.get("/organizations", response_model=OrganizationListResponse, tags=["Organizations"])
async def list_organizations(
    year: Optional[int] = Query(None, description="Filter by participation year"),
    search: Optional[str] = Query(None, description="Search in name"),
    limit: int = Query(50, le=500),
    offset: int = Query(0),
):
    """List organizations with optional filters"""
    query = Organization.all()
    
    if search:
        query = query.filter(name__icontains=search)
    
    if year:
        # Filter orgs that participated in this year
        query = query.filter(participations__year=year).distinct()
    
    total = await query.count()
    orgs = await query.offset(offset).limit(limit)
    
    data = []
    for org in orgs:
        part_count = await GSoCParticipation.filter(organization=org).count()
        proj_count = await Project.filter(participation__organization=org).count()
        data.append(OrganizationDetail(
            id=org.id,
            website_url=org.website_url,
            name=org.name,
            logo_url=org.logo_url,
            known_slugs=org.known_slugs or [],
            first_year=org.first_year,
            last_year=org.last_year,
            participation_count=part_count,
            project_count=proj_count,
        ))
    
    return OrganizationListResponse(total=total, limit=limit, offset=offset, data=data)


@router.get("/organizations/{org_id}", response_model=OrganizationDetail, tags=["Organizations"])
async def get_organization(org_id: int):
    """Get organization details"""
    org = await Organization.filter(id=org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    
    part_count = await GSoCParticipation.filter(organization=org).count()
    proj_count = await Project.filter(participation__organization=org).count()
    
    return OrganizationDetail(
        id=org.id,
        website_url=org.website_url,
        name=org.name,
        logo_url=org.logo_url,
        known_slugs=org.known_slugs or [],
        first_year=org.first_year,
        last_year=org.last_year,
        participation_count=part_count,
        project_count=proj_count,
    )


@router.get("/organizations/{org_id}/participations", tags=["Organizations"])
async def get_organization_participations(org_id: int):
    """Get all participations for an organization"""
    org = await Organization.filter(id=org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    
    participations = await GSoCParticipation.filter(organization=org).order_by("-year")
    
    data = []
    for p in participations:
        proj_count = await Project.filter(participation=p).count()
        data.append({
            "id": p.id,
            "year": p.year,
            "slug": p.slug,
            "tagline": p.tagline,
            "tech_tags": p.tech_tags,
            "topic_tags": p.topic_tags,
            "categories": p.categories,
            "project_count": proj_count,
        })
    
    return {"organization": org.name, "participations": data}


# =============================================================================
# PARTICIPATIONS ENDPOINTS
# =============================================================================

@router.get("/participations", response_model=ParticipationListResponse, tags=["Participations"])
async def list_participations(
    year: Optional[int] = Query(None),
    tech: Optional[str] = Query(None, description="Filter by technology"),
    topic: Optional[str] = Query(None, description="Filter by topic"),
    category: Optional[str] = Query(None, description="Filter by category"),
    search: Optional[str] = Query(None, description="Search in org name or tagline"),
    limit: int = Query(50, le=500),
    offset: int = Query(0),
):
    """List GSoC participations with filters"""
    query = GSoCParticipation.all().prefetch_related("organization")
    
    if year:
        query = query.filter(year=year)
    
    if search:
        query = query.filter(
            Q(organization__name__icontains=search) |
            Q(tagline__icontains=search)
        )
    
    all_parts = await query.order_by("-year").all()
    
    # Filter by JSON fields
    if tech:
        tech_lower = tech.lower()
        all_parts = [p for p in all_parts if any(tech_lower in t.lower() for t in (p.tech_tags or []))]
    
    if topic:
        topic_lower = topic.lower()
        all_parts = [p for p in all_parts if any(topic_lower in t.lower() for t in (p.topic_tags or []))]
    
    if category:
        cat_lower = category.lower()
        all_parts = [p for p in all_parts if any(cat_lower in c.lower() for c in (p.categories or []))]
    
    total = len(all_parts)
    paginated = all_parts[offset:offset + limit]
    
    data = []
    for p in paginated:
        proj_count = await Project.filter(participation=p).count()
        data.append(ParticipationDetail(
            id=p.id,
            year=p.year,
            slug=p.slug,
            tagline=p.tagline,
            ideas_list_url=p.ideas_list_url,
            categories=p.categories or [],
            tech_tags=p.tech_tags or [],
            topic_tags=p.topic_tags or [],
            logo_url=p.logo_url,
            organization=OrganizationBase(
                id=p.organization.id,
                website_url=p.organization.website_url,
                name=p.organization.name,
                logo_url=p.organization.logo_url,
                known_slugs=p.organization.known_slugs or [],
                first_year=p.organization.first_year,
                last_year=p.organization.last_year,
            ),
            description_html=p.description_html,
            contact_links=p.contact_links or [],
            project_count=proj_count,
        ))
    
    return ParticipationListResponse(total=total, limit=limit, offset=offset, data=data)


# =============================================================================
# STATISTICS & DISCOVERY ENDPOINTS
# =============================================================================

@router.get("/stats/overview", response_model=OverviewStats, tags=["Statistics"])
async def get_overview_stats():
    """Get overview statistics"""
    total_orgs = await Organization.all().count()
    total_parts = await GSoCParticipation.all().count()
    total_projects = await Project.all().count()
    
    # Get years
    years_data = await GSoCParticipation.all().distinct().values_list("year", flat=True)
    years_covered = sorted(set(years_data), reverse=True)
    
    # Get all participations for tag counting
    all_parts = await GSoCParticipation.all()
    
    # Count technologies
    tech_counter = Counter()
    topic_counter = Counter()
    cat_counter = Counter()
    
    for p in all_parts:
        for t in (p.tech_tags or []):
            tech_counter[t.lower()] += 1
        for t in (p.topic_tags or []):
            topic_counter[t.lower()] += 1
        for c in (p.categories or []):
            cat_counter[c] += 1
    
    # Also count from projects
    all_projects = await Project.all()
    for proj in all_projects:
        for t in (proj.technologies or []):
            tech_counter[t.lower()] += 1
        for t in (proj.topics or []):
            topic_counter[t.lower()] += 1
    
    top_tech = [TagCount(name=k, count=v) for k, v in tech_counter.most_common(20)]
    top_topics = [TagCount(name=k, count=v) for k, v in topic_counter.most_common(20)]
    top_cats = [TagCount(name=k, count=v) for k, v in cat_counter.most_common(10)]
    
    # Projects by year
    year_stats = []
    for year in years_covered:
        org_count = await GSoCParticipation.filter(year=year).count()
        proj_count = await Project.filter(participation__year=year).count()
        year_stats.append(YearStats(year=year, organizations=org_count, projects=proj_count))
    
    return OverviewStats(
        total_organizations=total_orgs,
        total_participations=total_parts,
        total_projects=total_projects,
        years_covered=years_covered,
        top_technologies=top_tech,
        top_topics=top_topics,
        top_categories=top_cats,
        projects_by_year=year_stats,
    )


@router.get("/stats/technologies", tags=["Statistics"])
async def get_technologies(
    year: Optional[int] = Query(None, description="Filter by year"),
    limit: int = Query(50, le=200),
):
    """Get all technologies with counts"""
    if year:
        projects = await Project.filter(participation__year=year).all()
        parts = await GSoCParticipation.filter(year=year).all()
    else:
        projects = await Project.all()
        parts = await GSoCParticipation.all()
    
    counter = Counter()
    for p in projects:
        for t in (p.technologies or []):
            counter[t] += 1
    for p in parts:
        for t in (p.tech_tags or []):
            counter[t] += 1
    
    return [{"name": k, "count": v} for k, v in counter.most_common(limit)]


@router.get("/stats/topics", tags=["Statistics"])
async def get_topics(
    year: Optional[int] = Query(None),
    limit: int = Query(50, le=200),
):
    """Get all topics with counts"""
    if year:
        projects = await Project.filter(participation__year=year).all()
        parts = await GSoCParticipation.filter(year=year).all()
    else:
        projects = await Project.all()
        parts = await GSoCParticipation.all()
    
    counter = Counter()
    for p in projects:
        for t in (p.topics or []):
            counter[t] += 1
    for p in parts:
        for t in (p.topic_tags or []):
            counter[t] += 1
    
    return [{"name": k, "count": v} for k, v in counter.most_common(limit)]


@router.get("/stats/categories", tags=["Statistics"])
async def get_categories(year: Optional[int] = Query(None)):
    """Get all categories with counts"""
    if year:
        parts = await GSoCParticipation.filter(year=year).all()
    else:
        parts = await GSoCParticipation.all()
    
    counter = Counter()
    for p in parts:
        for c in (p.categories or []):
            counter[c] += 1
    
    return [{"name": k, "count": v} for k, v in counter.most_common()]


@router.get("/stats/years", tags=["Statistics"])
async def get_years():
    """Get all available years with stats"""
    years = await GSoCParticipation.all().distinct().values_list("year", flat=True)
    years = sorted(set(years), reverse=True)
    
    data = []
    for year in years:
        org_count = await GSoCParticipation.filter(year=year).count()
        proj_count = await Project.filter(participation__year=year).count()
        data.append({
            "year": year,
            "organizations": org_count,
            "projects": proj_count,
        })
    
    return data


# =============================================================================
# ADMIN ENDPOINTS
# =============================================================================

@router.get("/admin/queue-status", response_model=SlugDataStatus, tags=["Admin"])
async def get_queue_status():
    """Get SlugData queue status"""
    total = await SlugData.all().count()
    pending = await SlugData.filter(status=FetchStatus.PENDING).count()
    fetched = await SlugData.filter(status=FetchStatus.FETCHED).count()
    failed = await SlugData.filter(status=FetchStatus.FAILED).count()
    
    return SlugDataStatus(total=total, pending=pending, fetched=fetched, failed=failed)


@router.get("/admin/failed-slugs", tags=["Admin"])
async def get_failed_slugs(limit: int = Query(50)):
    """Get failed slug entries"""
    failed = await SlugData.filter(status=FetchStatus.FAILED).limit(limit)
    return [
        {
            "id": s.id,
            "slug": s.slug,
            "year": s.year,
            "error": s.error_message,
            "retries": s.retry_count,
        }
        for s in failed
    ]


@router.post("/admin/retry-failed", tags=["Admin"])
async def retry_failed_slugs():
    """Reset failed slugs to pending for retry"""
    updated = await SlugData.filter(status=FetchStatus.FAILED).update(
        status=FetchStatus.PENDING, error_message=None
    )
    return {"message": f"Reset {updated} failed slugs to pending"}
