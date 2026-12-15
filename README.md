# Job Tracker

**A local-first workspace for automated job discovery, daily triage, and application tracking.**

Job Tracker replaces brittle job-search spreadsheets and manual career-page checking with a single fast web app running entirely on your machine. It polls **130+ public employer ATS boards** (Greenhouse, Lever, Ashby, and SmartRecruiters) against your own regions, role keywords, and experience thresholds, surfaces newly matched openings each day, automatically cleans up expired unapplied listings, and lets you manage active applications across Table and Kanban Pipeline views—with full SQLite persistence and `.xlsx` Excel import/export.

> **100% local & private** — no accounts, no cloud database, no tracking. Everything lives in `data/job_tracker.db` on your disk.

![Job Tracker Overview Dashboard](docs/screenshots/overview.png)

---

## Why Job Tracker?

Most job trackers are passive CRUD tables—you still have to find roles manually, copy links into a spreadsheet, remember which postings you already checked, and prune expired ads by hand. Job Tracker automates the discovery loop and keeps active applications separate from open listings:

1. **Automated ATS Discovery (`New Finds`)**: Scans your curated list of Greenhouse, Lever, Ashby, and SmartRecruiters boards on demand or on a recurring local schedule. Postings are filtered by region, title keywords, seniority, experience asks (`N+ years`), and employer exclusions, then deduplicated against `seen_keys` so you never review the same posting twice.
2. **Automatic Lifecycle & Hygiene (`Job Listings`)**: Anything left unacted in **New Finds** rolls automatically into **Job Listings** the following day so your inbox stays focused on today's discoveries. Once an unapplied listing's closing date passes, it is automatically pruned (while preserving its dedupe key so future scans won't re-add it).
3. **Active Pipeline (`Applications`)**: Marking a listing as **Applied** (or setting any active status such as `Shortlisted`, `In progress`, `Online assessment`, `Interviewing`, or `Offer`) moves it into **Applications**, with regional tabs, inline status updates, bulk actions, personal notes, and rejected applications hidden by default.
4. **Future Intakes (`Watchlist`)**: Track upcoming graduate cohorts, internships, or EOI portals before they open, then promote them into **Job Listings** in one click when applications go live.

---

## Tour of the App

### Active Applications & Slide-Over Inspector

Switch seamlessly between a dense **Table** view and a visual **Pipeline** Kanban board (`In Progress`, `Applied & OA`, `Interviewing`, `Offer`, plus an optional `Show rejected` toggle). Filter by region, status, priority (`A`/`B`/`C`), or free-text search.

![Applications Pipeline Kanban View](docs/screenshots/applications-pipeline.png)

Click any role to open the slide-over **Job Inspector** to edit interview notes, fit rating (`1–5`), closing dates, compensation, *"Why it fits"* / *"Watch-outs"*, inspect the cached job description, or run an optional **AI Fit Assessment**.

![Applications Table and Slide-Over Job Inspector](docs/screenshots/applications-drawer.png)

### Open Job Listings & Today's New Finds

**Job Listings** keeps unapplied opportunities organized by region with closing-date countdown badges (`3d`, `6d`, `9d`) and one-click **Applied** / **Skip** / **Open** controls—keeping your active applications list uncluttered.

![Job Listings View](docs/screenshots/job-listings.png)

**New Finds** highlights only today's newly matched roles from your ATS scanner so you can triage fresh postings in seconds or trigger a live scan directly from the header or sidebar.

![New Finds Daily Triage View](docs/screenshots/new-finds.png)

### Automated Scans, Scheduling & Configurable Matching Rules

Run full live scans, **Dry Run** previews, or **Mark Live as Seen** baseline initializations from the **Scans** page. Configure an automatic background schedule (for example, Mondays and Thursdays at 08:00) and inspect detailed run logs with flagged roles and per-employer error reporting.

![Scans and Automatic Schedule](docs/screenshots/scans.png)

Every filter in the scanner is editable in **Settings**—no code changes required:
- **Target Regions**: Add or edit regions (`United States`, `United Kingdom`, `Australia`, `Remote`, or custom cities/countries), custom location keyword/regex matchers, separate max-years thresholds for early-career vs. open-level titles, priority boosts, and automatic watch-out reminders.
- **Title, Seniority & Employer Filters**: Toggle senior-title, internship, PhD-required, and later-grad-year exclusions, edit include/exclude title keywords, boosted sectors, and excluded employers.
- **Optional AI Fit Summaries**: Works out of the box with deterministic rule-based scoring and zero API keys. Optionally connect **OpenAI**, **Anthropic**, **Google Gemini**, or any **OpenAI-compatible / local Ollama** endpoint to generate tailored *"Why it fits"*, *"Watch-outs"*, Priority, and Fit ratings against your Candidate Profile.

![Settings — Target Regions and Filter Rules](docs/screenshots/settings-rules.png)

---

## Quick Start

### Prerequisites

- **Python 3.11+** and [`uv`](https://docs.astral.sh/uv/)
- **Node.js 20+** and `npm`

### 1. First-Time Dependency Setup

```bash
# Install backend dependencies
cd backend && uv sync

# Install frontend dependencies and build the UI bundle
cd ../frontend && npm install && npm run build
```

### 2. Launch the App

**macOS (Finder double-click):**
Double-click **`start.command`** in the project folder. It starts the local server at **http://127.0.0.1:8000** and opens it automatically in your default browser (close the Terminal window or press `Ctrl+C` to stop).

**Terminal (single-server mode):**
```bash
./start.sh
```
Open **http://127.0.0.1:8000**.

**Development mode (hot-reload frontend + backend):**
```bash
./start.sh --dev
```
Frontend runs at **http://localhost:5173** and proxies `/api` requests to FastAPI on **http://127.0.0.1:8000**.

---

## Importing Data & Excel Backups

- **Excel Import (`.xlsx`)**: On first launch (or anytime from **Settings**), import an existing multi-tab job tracker workbook. Regional tabs, `New Finds`, and `Watchlist` sheets are detected dynamically by header name, preserving hyperlinks, statuses, notes, fit scores, dates, and deduplication keys without duplicating rows on re-import.
- **Scanner History Import**: Upload an existing `seen_jobs.json` file (or click **Mark Live as Seen** on the **Scans** page) so your first automated scan only flags brand-new postings.
- **Excel Export (`.xlsx`)**: Download a clean, styled multi-tab Excel backup (including a `Summary` tab, per-region sheets, `Watchlist`, and `New Finds`) at any time.
- **Bulk JSON Import**: Paste a JSON list of employers into **Employers** (`{"name", "ats", "token", "sector"}`) or hand-found roles into **Add Role → Bulk Paste JSON**.

---

## Configuration & Environment Variables

| Variable | Default | Description |
|---|---|---|
| `JOB_TRACKER_DATA_DIR` | `./data` | Directory where SQLite database files are stored |
| `JOB_TRACKER_DB_PATH` | `./data/job_tracker.db` | Override path to the SQLite database file |
| `OPENAI_API_KEY` | *(unset)* | Optional fallback API key when using OpenAI / OpenAI-compatible AI assessment |
| `ANTHROPIC_API_KEY` | *(unset)* | Optional fallback API key when using Anthropic AI assessment |
| `GEMINI_API_KEY` | *(unset)* | Optional fallback API key when using Google Gemini AI assessment |

*(API keys can also be entered in **Settings → AI (Optional)**. They are kept in your operating system's keychain — macOS Keychain, Windows Credential Locker or the Linux Secret Service — and are never sent back to the browser. Without a keychain they fall back to the local SQLite file, which is readable only by your user.)*

---

## Security

Job Tracker runs on your machine, but other websites open in your browser can still try to reach it. The server:

- listens only on `127.0.0.1` and answers only requests addressed to `127.0.0.1` or `localhost`, which defeats DNS rebinding;
- refuses any request that changes data (`POST`, `PUT`, `PATCH`, `DELETE`) from another website's origin, so a page cannot import a workbook, delete jobs or start a scan;
- serves only files inside `frontend/dist`;
- treats AI keys as write-only, stores them in the system keychain, and sends the Gemini key in a header rather than the URL;
- lets the scanner contact only the Greenhouse, Lever, Ashby and SmartRecruiters APIs over HTTPS, including after redirects, and escapes board tokens in URLs;
- accepts Excel uploads of up to 20 MB and keeps the database file readable only by your user.

---

## Tech Stack & Architecture

- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS v4, Lucide Icons
- **Backend**: FastAPI, Uvicorn, Pydantic v2, `httpx`, `openpyxl`, SQLite (WAL mode)
- **ATS Connectors**: Public JSON endpoints for Greenhouse, Lever, Ashby, and SmartRecruiters (~134 employers pre-seeded in `backend/app/starter_companies.json`)

```text
job-tracker/
├── start.command            # macOS Finder double-click launcher (opens browser)
├── start.sh                 # Terminal launcher (single-server or --dev hot reload)
├── docs/screenshots/        # README UI screenshots
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI entrypoint, background scheduler lifespan, SPA static serving
│   │   ├── database.py      # SQLite schema (WAL mode), settings store, starter seeding
│   │   ├── schemas.py       # Pydantic API models
│   │   ├── seed_data.py     # Default regions, keyword rules, and settings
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

## Running Tests

```bash
# Backend unit & API tests
cd backend && uv run pytest -v

# Frontend typecheck & production build
cd frontend && npm run typecheck && npm run build
```
