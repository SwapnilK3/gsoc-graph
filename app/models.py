"""
GSoC Insight Engine - Database Models
4-Model Architecture: SlugData → Organization → GSoCParticipation → Project
"""
from tortoise import fields, models
from enum import Enum


class FetchStatus(str, Enum):
    """Status of slug data fetching"""
    PENDING = "PENDING"      # Not yet processed
    FETCHED = "FETCHED"      # Successfully fetched details
    FAILED = "FAILED"        # Failed to fetch (will retry)
    SKIPPED = "SKIPPED"      # Intentionally skipped


# =============================================================================
# MODEL 1: SLUG DATA (Discovery Queue)
# =============================================================================
class SlugData(models.Model):
    """
    The Discovery Queue - tracks what we found in listing API.
    This is the "job checklist" for the enrichment worker.
    
    Source: Listing API
    Purpose: Queue management for fetching detailed data
    """
    # Composite key: slug-year (e.g., "python-software-foundation-2024")
    id = fields.CharField(pk=True, max_length=300)
    
    # The slug from GSoC API (used to fetch details)
    slug = fields.CharField(max_length=255, index=True)
    
    # Year of participation
    year = fields.IntField(index=True)
    
    # Website URL from listing (used to match/create Organization)
    website_url = fields.CharField(max_length=500, null=True, index=True)
    
    # Organization name from listing
    name = fields.CharField(max_length=255, null=True)
    
    # Processing status (the traffic light)
    status = fields.CharEnumField(FetchStatus, default=FetchStatus.PENDING, index=True)
    
    # Quick metadata from listing (before enrichment)
    listing_tech_tags = fields.JSONField(default=list)
    listing_topic_tags = fields.JSONField(default=list)
    
    # Timestamps
    discovered_at = fields.DatetimeField(auto_now_add=True)
    fetched_at = fields.DatetimeField(null=True)
    
    # Error tracking for failed fetches
    error_message = fields.TextField(null=True)
    retry_count = fields.IntField(default=0)

    class Meta:
        table = "slug_data"
        ordering = ["-year", "slug"]

    def __str__(self):
        return f"{self.slug} ({self.year}) - {self.status}"


# =============================================================================
# MODEL 2: ORGANIZATION (Static Identity - Unique by Website)
# =============================================================================
class Organization(models.Model):
    """
    The Static Identity - organization info that stays constant across years.
    Same org can participate in multiple years with DIFFERENT slugs but same website.
    
    UNIQUE KEY: website_url (normalized)
    - Example: 52°North has slug "6309633414660096" in 2020, "52north-spatial-information-research-gmbh" in 2024
    - But both have website_url "https://52north.org"
    
    Source: Listing API (first seen) + Retrieve API (updates)
    Purpose: Single source of truth for organization identity
    """
    # Auto-generated primary key
    id = fields.IntField(pk=True)
    
    # UNIQUE: Website URL is the true identifier (normalized, lowercase, no trailing slash)
    website_url = fields.CharField(max_length=500, unique=True, index=True)
    
    # Organization name (use latest/best name)
    name = fields.CharField(max_length=255)
    
    # Logo URL (use latest)
    logo_url = fields.CharField(max_length=500, null=True)
    
    # Track all slugs used by this org (for reference)
    known_slugs = fields.JSONField(default=list)  # ["6309633414660096", "52north-spatial..."]
    
    # First and last seen years (useful for analytics)
    first_year = fields.IntField(null=True)
    last_year = fields.IntField(null=True)
    
    # Timestamps
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    # Reverse relations
    participations: fields.ReverseRelation["GSoCParticipation"]

    class Meta:
        table = "organizations"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.website_url})"
    
    @staticmethod
    def normalize_website(url: str) -> str:
        """Normalize website URL for consistent matching"""
        if not url:
            return ""
        url = url.lower().strip()
        # Remove trailing slash
        url = url.rstrip("/")
        # Remove www. prefix for consistency
        url = url.replace("://www.", "://")
        return url


# =============================================================================
# MODEL 3: GSOC PARTICIPATION (Yearly Participation)
# =============================================================================
class GSoCParticipation(models.Model):
    """
    The Yearly Participation - links Organization to a specific GSoC year.
    Contains year-specific data like description, ideas URL, categories.
    
    Source: Retrieve API (using slug)
    Purpose: Track org's participation and context for each year
    """
    # Auto-generated primary key
    id = fields.IntField(pk=True)
    
    # Foreign Key to Organization (linked by website_url)
    organization: fields.ForeignKeyRelation[Organization] = fields.ForeignKeyField(
        "models.Organization",
        related_name="participations",
        on_delete=fields.CASCADE
    )
    
    # Year of participation
    year = fields.IntField(index=True)
    
    # The slug used THIS YEAR (important: slug changes across years!)
    slug = fields.CharField(max_length=255, index=True)
    
    # Year-specific data from Retrieve API
    tagline = fields.CharField(max_length=500, null=True)
    description_html = fields.TextField(null=True)
    ideas_list_url = fields.CharField(max_length=500, null=True)
    
    # Categorization
    categories = fields.JSONField(default=list)      # ["Science", "Data"]
    tech_tags = fields.JSONField(default=list)       # ["python", "javascript"]
    topic_tags = fields.JSONField(default=list)      # ["machine learning", "web"]
    
    # Contact information (structure varies by year)
    contact_links = fields.JSONField(default=list)
    
    # Metadata
    logo_url = fields.CharField(max_length=500, null=True)  # Year-specific logo
    logo_bg_color = fields.CharField(max_length=20, null=True)
    date_created = fields.DatetimeField(null=True)  # From API
    
    # Timestamps
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    # Reverse relations
    projects: fields.ReverseRelation["Project"]

    class Meta:
        table = "gsoc_participations"
        ordering = ["-year", "organization_id"]
        unique_together = [("organization", "year")]  # One participation per org per year

    def __str__(self):
        return f"{self.organization_id} - GSoC {self.year} ({self.slug})"


# =============================================================================
# MODEL 4: PROJECT (Student Work)
# =============================================================================
class Project(models.Model):
    """
    The Student Work - individual GSoC project under an organization.
    
    Source: Retrieve API (projects array)
    Purpose: Track student projects, mentors, and outcomes
    """
    # GSoC project ID (from API) - can be alphanumeric or composed
    id = fields.CharField(pk=True, max_length=150)
    
    # Foreign Key to Participation (links to org + year)
    participation: fields.ForeignKeyRelation[GSoCParticipation] = fields.ForeignKeyField(
        "models.GSoCParticipation",
        related_name="projects",
        on_delete=fields.CASCADE
    )
    
    # Project details
    title = fields.CharField(max_length=500)
    abstract_short = fields.TextField(null=True)
    abstract_html = fields.TextField(null=True)
    
    # People
    student_name = fields.CharField(max_length=255, null=True)
    mentors = fields.JSONField(default=list)  # List of mentor names
    
    # Technical info
    technologies = fields.JSONField(default=list)  # tech_tags from project
    topics = fields.JSONField(default=list)        # topic_tags from project
    
    # URLs
    code_url = fields.CharField(max_length=500, null=True)
    
    # Status
    status = fields.CharField(max_length=50, null=True)  # "passed", "failed", etc.
    
    # Timestamps from API
    date_created = fields.DatetimeField(null=True)
    date_archived = fields.DatetimeField(null=True)
    
    # Our timestamps
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "projects"
        ordering = ["-participation__year", "title"]

    def __str__(self):
        return f"{self.title} by {self.student_name}"
