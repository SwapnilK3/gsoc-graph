"""
Enrichment Worker - Step 2 of the Pipeline
Reads `SlugData` entries with status=PENDING, calls the Retrieve API for each
organization (by slug+year), and writes `GSoCParticipation` and `Project`
records. Marks `SlugData` as FETCHED / FAILED accordingly.

Usage:
    python -m scripts.enrich --limit 50
"""
import asyncio
from datetime import datetime
from typing import Optional

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn

from app.database import init_db, close_db
from app.api_client import GSoCAPIClient, OrganizationDetail
from app.models import (
    SlugData,
    Organization,
    GSoCParticipation,
    Project,
    FetchStatus,
)

console = Console()


async def process_slug(item: SlugData, client: GSoCAPIClient):
    """Process a single SlugData item: fetch details and store them."""
    slug = item.slug
    year = item.year

    try:
        details: Optional[OrganizationDetail] = await client.get_organization_details(year, slug)
    except Exception as e:
        item.status = FetchStatus.FAILED
        item.error_message = str(e)
        item.retry_count = item.retry_count + 1
        await item.save()
        console.print(f"[red]Error fetching {slug} ({year}): {e}[/red]")
        return False

    if not details:
        item.status = FetchStatus.FAILED
        item.error_message = f"Not found for {slug} {year}"
        await item.save()
        console.print(f"[yellow]No details for {slug} ({year})[/yellow]")
        return False

    # Normalize website and find/create Organization
    website = details.website_url or item.website_url
    normalized_website = Organization.normalize_website(website) if website else None

    if not normalized_website:
        # If still no website, fallback to creating a unique organization by slug
        normalized_website = f"slug://{slug}"

    org = await Organization.filter(website_url=normalized_website).first()
    if not org:
        org = await Organization.create(
            website_url=normalized_website,
            name=details.name or item.name or slug,
            logo_url=details.logo_url or None,
            known_slugs=[slug],
            first_year=year,
            last_year=year,
        )
    else:
        updated = False
        # ensure slug is known
        if slug not in org.known_slugs:
            org.known_slugs = org.known_slugs + [slug]
            updated = True
        if org.last_year is None or year > org.last_year:
            org.last_year = year
            updated = True
        if org.first_year is None or year < org.first_year:
            org.first_year = year
            updated = True
        if updated:
            await org.save()

    # Upsert participation
    participation = await GSoCParticipation.filter(organization=org, year=year).first()
    if not participation:
        participation = await GSoCParticipation.create(
            organization=org,
            year=year,
            slug=slug,
            tagline=details.tagline,
            description_html=details.description_html,
            ideas_list_url=details.ideas_list_url,
            categories=details.categories or [],
            tech_tags=details.tech_tags or [],
            topic_tags=details.topic_tags or [],
            contact_links=[c.model_dump() for c in details.contact_links] if details.contact_links else [],
            logo_url=details.logo_url,
            logo_bg_color=details.logo_bg_color,
            date_created=details.date_created,
        )
    else:
        # Update fields - always save participation updates
        participation.slug = slug
        participation.tagline = details.tagline
        participation.description_html = details.description_html
        participation.ideas_list_url = details.ideas_list_url
        participation.categories = details.categories or []
        participation.tech_tags = details.tech_tags or []
        participation.topic_tags = details.topic_tags or []
        participation.contact_links = [c.model_dump() for c in details.contact_links] if details.contact_links else []
        participation.logo_url = details.logo_url
        participation.logo_bg_color = details.logo_bg_color
        participation.date_created = details.date_created
        await participation.save()

    # Projects
    for proj in details.projects:
        # Use project id as PK if present, else compose from slug+title
        proj_id = proj.id if getattr(proj, "id", None) else f"{slug}-{proj.title[:80]}"
        existing = await Project.filter(id=proj_id).first()
        student = proj.get_student_name() if hasattr(proj, "get_student_name") else None
        
        # Debug: print what we're extracting
        console.print(f"  [dim]Project: {proj.title[:50]}... | tech={proj.tech_tags} | topics={proj.topic_tags}[/dim]")
        
        if existing:
            existing.title = proj.title
            existing.abstract_short = proj.abstract_short
            existing.abstract_html = proj.abstract_html
            existing.student_name = student
            existing.mentors = proj.mentor_names or []
            existing.technologies = proj.tech_tags or []
            existing.topics = proj.topic_tags or []
            existing.code_url = proj.project_code_url
            existing.status = proj.status
            existing.date_created = proj.date_created
            existing.date_archived = proj.date_archived
            existing.participation = participation
            await existing.save()
        else:
            await Project.create(
                id=proj_id,
                participation=participation,
                title=proj.title,
                abstract_short=proj.abstract_short,
                abstract_html=proj.abstract_html,
                student_name=student,
                mentors=proj.mentor_names or [],
                technologies=proj.tech_tags or [],
                topics=proj.topic_tags or [],
                code_url=proj.project_code_url,
                status=proj.status,
                date_created=proj.date_created,
                date_archived=proj.date_archived,
            )

    # Mark slug data as fetched
    item.status = FetchStatus.FETCHED
    item.fetched_at = datetime.utcnow()
    item.error_message = None
    await item.save()

    console.print(f"[green]Fetched details for {slug} ({year}) - {len(details.projects)} projects[/green]")
    return True


async def run_enrichment(limit: Optional[int] = None):
    console.print("\n[bold green]🔍 GSoC Enrichment Worker[/bold green]")
    await init_db()

    try:
        # Order by year descending - newer years have more detailed project data
        pending_qs = SlugData.filter(status=FetchStatus.PENDING).order_by("-year")
        if limit:
            pending = await pending_qs.limit(limit)
        else:
            pending = await pending_qs.all()

        total = len(pending)
        console.print(f"Found {total} pending slugs to enrich")

        async with GSoCAPIClient() as client:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
                console=console
            ) as progress:
                task = progress.add_task("Enriching", total=total)

                for item in pending:
                    await process_slug(item, client)
                    progress.update(task, advance=1)

    finally:
        await close_db()


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Enrich pending SlugData entries")
    parser.add_argument("--limit", type=int, help="Limit number of items to process")
    args = parser.parse_args()

    asyncio.run(run_enrichment(limit=args.limit))


if __name__ == "__main__":
    main()
