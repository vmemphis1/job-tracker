# Job Tracker

A local-first web application for tracking job applications, managing open job listings, discovering newly posted openings from employer ATS boards, and monitoring upcoming graduate intakes on a watchlist.

Built with **React + TypeScript + Tailwind CSS (Vite)** and **Python (FastAPI) + SQLite**. All data lives locally in `data/job_tracker.db` with `.xlsx` Excel import/export support.

## Features

- **Overview**: Active application pipeline funnel, open listings by region, 21-day upcoming deadline radar, today's new finds, watchlist highlights, and last scan summary.
- **Applications**: Track roles you have shortlisted or applied to across regional tabs with **Table** and **Pipeline** views, inline status updates, bulk actions, hidden-by-default rejected roles, and a slide-over detail/notes drawer.
- **Job Listings**: Browse unapplied openings (`Not started` / `Skipped`) separately from active applications; expired unapplied listings are automatically removed after their closing date passes.
- **New Finds**: Today's newly matched openings from public **Greenhouse**, **Lever**, **Ashby**, and **SmartRecruiters** job boards. Any find not acted on rolls into **Job Listings** after one day.
- **Watchlist**: Monitor upcoming programs and intakes and move them into **Job Listings** when they open.
- **Configurable Rules & Optional AI Summaries**: Customize target regions, keyword filters, experience thresholds, excluded employers, and background scan schedules. Optionally connect OpenAI, Anthropic, Google Gemini, or any OpenAI-compatible/Ollama endpoint for tailored fit notes.
- **Excel Import & Export**: Import an existing `.xlsx` workbook (plus optional `seen_jobs.json` scanner cache) on first setup, and export a styled multi-tab `.xlsx` backup from **Settings** at any time.

## Quick Start

### 1. Double-click from Finder (macOS)

Double-click **`start.command`** in the project folder. It starts the local server and opens **http://127.0.0.1:8000** in your default browser.

### 2. One-command run from Terminal

```bash
./start.sh
```

Then open **http://127.0.0.1:8000** in your browser.

### 3. Development mode (hot-reload frontend + backend)

```bash
./start.sh --dev
```

Frontend runs at **http://localhost:5173** and proxies `/api` to FastAPI on **http://127.0.0.1:8000**.

### First-Time Dependency Setup

```bash
# Backend (uses uv)
cd backend && uv sync

# Frontend
cd ../frontend && npm install && npm run build
```

## Running Tests

```bash
cd backend && uv run pytest -v
cd frontend && npm run typecheck && npm run build
```

## Project Layout

```text
job-tracker/
├── start.sh                 # One-command launcher (prod or --dev)
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI entrypoint + SPA static serving
│   │   ├── database.py      # SQLite schema (WAL mode) & starter seeding
│   │   ├── schemas.py       # Pydantic API models
│   │   ├── seed_data.py     # Default search profile & rules
│   │   ├── starter_companies.json
│   │   ├── routers/         # dashboard, jobs, watchlist, companies, scans, settings, excel
│   │   └── services/        # scanner, lifecycle, llm_service, excel_io, scheduler
│   └── tests/               # pytest unit & API integration tests
├── frontend/
│   └── src/
│       ├── pages/           # Dashboard, Jobs, Listings, NewFinds, Watchlist, Companies, Scans, Settings
│       └── components/      # JobCard, JobDrawer, AddJobModal, ExcelModal, Badge
└── data/                    # Local SQLite database (gitignored)
```
