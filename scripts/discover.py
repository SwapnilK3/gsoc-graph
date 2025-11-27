"""
Discovery Script - Step 1 of the Pipeline
Fetches organization listings from GSoC API and populates SlugData + Organization tables

Usage:
    python -m scripts.discover --years 2020 2021 2022 2023 2024
    python -m scripts.discover --all  # Fetch all available years
"""
import asyncio
import argparse
from datetime import datetime
from typing import Optional

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
from rich.table import Table

from app.database import init_db, close_db
from app.api_client import GSoCAPIClient, OrganizationListing
from app.models import SlugData, Organization, FetchStatus
from app.config import GSOC_YEARS

console = Console()


def create_slug_id(slug: str, year: int) -> str:
    """Create composite ID for SlugData"""
    return f"{slug}-{year}"


async def upsert_organization(listing: OrganizationListing) -> Organization:
    """
    Create or update Organization from listing data.
    Uses website_url as the unique identifier to avoid duplicates.
    Updates first_year/last_year tracking and known_slugs.
    """
    year = listing.year
    
    # Normalize website URL for consistent matching
    normalized_website = Organization.normalize_website(listing.website_url) if listing.website_url else None
    
    if not normalized_website:
        # Skip orgs without website (can't deduplicate)
        console.print(f"[yellow]⚠ Skipping {listing.slug} - no website URL[/yellow]")
        return None
    
    # Try to get existing org by website_url
    org = await Organization.filter(website_url=normalized_website).first()
    
    if org:
        # Update existing org
        updated = False
        
        # Add slug to known_slugs if not already there
        if listing.slug not in org.known_slugs:
            org.known_slugs = org.known_slugs + [listing.slug]
            updated = True
        
        # Update last_year if this is newer
        if org.last_year is None or year > org.last_year:
            org.last_year = year
            org.name = listing.name  # Use latest name
            if listing.logo_url:
                org.logo_url = listing.logo_url
            updated = True
        
        # Update first_year if this is older
        if org.first_year is None or year < org.first_year:
            org.first_year = year
            updated = True
        
        if updated:
            await org.save()
    else:
        # Create new organization
        org = await Organization.create(
            website_url=normalized_website,
            name=listing.name,
            logo_url=listing.logo_url,
            known_slugs=[listing.slug],
            first_year=year,
            last_year=year
        )
    
    return org


async def upsert_slug_data(listing: OrganizationListing) -> SlugData:
    """
    Create or update SlugData entry.
    Stores website_url for later matching to Organization.
    If already exists with FETCHED status, don't overwrite.
    """
    slug_id = create_slug_id(listing.slug, listing.year)
    
    # Normalize website URL
    normalized_website = Organization.normalize_website(listing.website_url) if listing.website_url else None
    
    # Check if already exists
    existing = await SlugData.filter(id=slug_id).first()
    
    if existing:
        # Don't overwrite if already fetched
        if existing.status == FetchStatus.FETCHED:
            return existing
        
        # Update listing data if re-discovering
        existing.listing_tech_tags = listing.tech_tags
        existing.listing_topic_tags = listing.topic_tags
        existing.website_url = normalized_website
        existing.name = listing.name
        await existing.save()
        return existing
    
    # Create new SlugData entry
    return await SlugData.create(
        id=slug_id,
        slug=listing.slug,
        year=listing.year,
        website_url=normalized_website,
        name=listing.name,
        status=FetchStatus.PENDING,
        listing_tech_tags=listing.tech_tags,
        listing_topic_tags=listing.topic_tags
    )


async def discover_year(
    client: GSoCAPIClient, 
    year: int,
    progress: Optional[Progress] = None,
    task_id: Optional[int] = None
) -> tuple[int, int]:
    """
    Discover all organizations for a specific year
    
    Returns:
        Tuple of (organizations_count, slug_data_count)
    """
    console.print(f"[cyan]Fetching organizations for {year}...[/cyan]")
    
    try:
        listings = await client.get_organizations(year)
    except Exception as e:
        console.print(f"[red]Error fetching {year}: {e}[/red]")
        return 0, 0
    
    if not listings:
        console.print(f"[yellow]No organizations found for {year}[/yellow]")
        return 0, 0
    
    org_count = 0
    slug_count = 0
    
    for i, listing in enumerate(listings):
        # Upsert Organization
        await upsert_organization(listing)
        org_count += 1
        
        # Upsert SlugData
        await upsert_slug_data(listing)
        slug_count += 1
        
        if progress and task_id is not None:
            progress.update(task_id, advance=1)
    
    return org_count, slug_count


async def run_discovery(years: list[int]):
    """Main discovery function"""
    console.print("\n[bold green]🚀 GSoC Discovery Script[/bold green]")
    console.print(f"Years to process: {years}\n")
    
    # Initialize database
    await init_db()
    console.print("[green]✓ Database initialized[/green]")
    
    # Track stats
    total_orgs = 0
    total_slugs = 0
    year_stats = {}
    
    async with GSoCAPIClient() as client:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            console=console
        ) as progress:
            
            for year in years:
                # First, fetch to know how many orgs
                console.print(f"\n[bold]Processing {year}...[/bold]")
                
                try:
                    listings = await client.get_organizations(year)
                except Exception as e:
                    console.print(f"[red]Error: {e}[/red]")
                    year_stats[year] = {"orgs": 0, "slugs": 0, "error": str(e)}
                    continue
                
                if not listings:
                    console.print(f"[yellow]No data for {year}[/yellow]")
                    year_stats[year] = {"orgs": 0, "slugs": 0}
                    continue
                
                task = progress.add_task(
                    f"[cyan]Saving {year}...", 
                    total=len(listings)
                )
                
                org_count = 0
                slug_count = 0
                
                for listing in listings:
                    await upsert_organization(listing)
                    org_count += 1
                    
                    await upsert_slug_data(listing)
                    slug_count += 1
                    
                    progress.update(task, advance=1)
                
                year_stats[year] = {"orgs": org_count, "slugs": slug_count}
                total_orgs += org_count
                total_slugs += slug_count
                
                console.print(f"[green]✓ {year}: {org_count} organizations, {slug_count} slugs[/green]")
    
    # Close database
    await close_db()
    
    # Print summary
    console.print("\n" + "=" * 50)
    console.print("[bold green]📊 Discovery Summary[/bold green]")
    
    table = Table(title="Results by Year")
    table.add_column("Year", style="cyan")
    table.add_column("Organizations", justify="right")
    table.add_column("Slugs Added", justify="right")
    
    for year in sorted(year_stats.keys()):
        stats = year_stats[year]
        error = stats.get("error", "")
        if error:
            table.add_row(str(year), "[red]Error[/red]", error)
        else:
            table.add_row(str(year), str(stats["orgs"]), str(stats["slugs"]))
    
    console.print(table)
    
    # Database stats
    await init_db()
    total_orgs_db = await Organization.all().count()
    total_slugs_db = await SlugData.all().count()
    pending_slugs = await SlugData.filter(status=FetchStatus.PENDING).count()
    await close_db()
    
    console.print(f"\n[bold]Database Totals:[/bold]")
    console.print(f"  • Total Organizations: {total_orgs_db}")
    console.print(f"  • Total SlugData entries: {total_slugs_db}")
    console.print(f"  • Pending for enrichment: {pending_slugs}")
    console.print("\n[green]✓ Discovery complete![/green]")


def main():
    """CLI entry point"""
    parser = argparse.ArgumentParser(
        description="Discover GSoC organizations from listing API"
    )
    parser.add_argument(
        "--years",
        nargs="+",
        type=int,
        help="Specific years to fetch (e.g., --years 2020 2021 2022)"
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Fetch all available years (2009-2024)"
    )
    parser.add_argument(
        "--recent",
        type=int,
        metavar="N",
        help="Fetch last N years"
    )
    
    args = parser.parse_args()
    
    # Determine which years to fetch
    if args.all:
        years = GSOC_YEARS
    elif args.recent:
        years = GSOC_YEARS[-args.recent:]
    elif args.years:
        years = args.years
    else:
        # Default: last 5 years
        years = GSOC_YEARS[-5:]
        console.print(f"[yellow]No years specified, defaulting to last 5: {years}[/yellow]")
    
    # Run async discovery
    asyncio.run(run_discovery(years))


if __name__ == "__main__":
    main()
