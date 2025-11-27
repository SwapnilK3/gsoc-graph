# GSoC Insight Engine 🚀

A data pipeline for scraping and analyzing Google Summer of Code organization and project data.

## 🏗️ Architecture

The project uses a **4-Model Architecture**:

```
SlugData → Organization → GSoCParticipation → Project
```

| Model | Purpose |
|-------|---------|
| **SlugData** | Discovery queue (slug + year, status tracking) |
| **Organization** | Static identity (same org across years) |
| **GSoCParticipation** | Yearly participation data |
| **Project** | Student projects |

## 📁 Project Structure

```
gsoc-graph/
├── app/
│   ├── __init__.py
│   ├── api_client.py    # GSoC API wrapper
│   ├── config.py        # Database & API config
│   ├── database.py      # DB initialization
│   └── models.py        # 4 Tortoise ORM models
├── scripts/
│   ├── __init__.py
│   └── discover.py      # Step 1: Listing API → SlugData
├── requirements.txt
├── .env.example
└── README.md
```

## 🛠️ Setup

### 1. Create Virtual Environment

```bash
python -m venv venv

# Windows
.\venv\Scripts\activate

# Linux/Mac
source venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure Environment

```bash
cp .env.example .env
# Edit .env if needed (SQLite is default)
```

## 🚀 Usage

### Step 1: Discovery (Listing API)

Fetch organizations and create the processing queue:

```bash
# Last 5 years (default)
python -m scripts.discover

# Specific years
python -m scripts.discover --years 2020 2021 2022 2023 2024

# All available years (2009-2024)
python -m scripts.discover --all

# Last N years
python -m scripts.discover --recent 3
```

### Step 2: Enrichment (Coming Soon)

Process the queue and fetch detailed data:

```bash
python -m scripts.enrich
```

## 📊 API Endpoints

| API | URL | Purpose |
|-----|-----|---------|
| **Listing** | `https://summerofcode.withgoogle.com/api/archive/programs/{year}/organizations/` | All orgs for a year |
| **Retrieve** | `https://summerofcode.withgoogle.com/api/archive/programs/{year}/organizations/{slug}/` | Org details + projects |

## 🗄️ Database Schema

The SQLite database (`db.sqlite3`) will contain:

- **slug_data**: Queue of org slugs to process
- **organizations**: Unique organizations
- **gsoc_participations**: Yearly participation records  
- **projects**: Student projects

## 📈 Pipeline Flow

1. **Discovery Script** (`discover.py`)
   - Calls Listing API for each year
   - Creates `Organization` records (static identity)
   - Creates `SlugData` records with `status=PENDING`

2. **Enrichment Worker** (next step)
   - Reads `SlugData` where `status=PENDING`
   - Calls Retrieve API using slug
   - Creates `GSoCParticipation` + `Project` records
   - Updates `status=FETCHED`

## 🔧 Development

```bash
# Run with verbose output
python -m scripts.discover --years 2024

# Check database
python -c "
import asyncio
from app.database import init_db, close_db
from app.models import Organization, SlugData

async def check():
    await init_db()
    print(f'Organizations: {await Organization.all().count()}')
    print(f'SlugData: {await SlugData.all().count()}')
    await close_db()

asyncio.run(check())
"
```

## 📝 License

MIT
