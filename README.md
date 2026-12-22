# Job Tracker

**A local-first workspace for automated job discovery, daily triage, and application tracking.**

Job Tracker checks public employer boards for openings, removes expired listings and tracks your applications. It runs locally, stores your data in SQLite and supports Excel import and export.

> **100% local & private** — no accounts, no cloud database, no tracking. Everything lives in `data/job_tracker.db` on your disk.

![Job Tracker Overview Dashboard](docs/screenshots/overview.png)

---

## Why Job Tracker?

Most job trackers are passive CRUD tables—you still have to find roles manually, copy links into a spreadsheet, remember which postings you already checked, and prune expired ads by hand. Job Tracker automates the discovery loop and keeps active applications separate from open listings:

1. **Automated discovery** checks public career sites and job boards on demand or on a local schedule. Scans use the filters you set on the Scans page.
2. Scans skip employers marked **Avoid**. Matches from favourites go straight to **Job Listings**. Other finds stay in **New Finds** until you select **Add**. Resetting Job Listings clears both lists and the seen cache while preserving applications.
3. Marking a listing as **Applied** or setting an active status such as **Shortlisted** moves it into **Applications**, where you can update stages and apply bulk actions. Rejected applications are hidden by default.
4. **Watchlist** tracks graduate programs between application rounds. Use **Scan programs** to discover upcoming or closed programs, then select **Watch** to follow one.

---

## Tour of the App

### Active Applications & Slide-Over Inspector

Filter the Applications table by location, stage, or search term. Select **Rejected** in the stage filter to view rejected applications.

Click a role to open the **Job Inspector**, edit details such as its closing date or pay, read the job description, or run an optional AI fit assessment. If the scan only saved a summary of the ad, opening the job loads the full text.

![Applications Table and Slide-Over Job Inspector](docs/screenshots/applications-drawer.png)

### Open Job Listings & Today's New Finds

**Job Listings** keeps unapplied opportunities organized by region with closing-date countdown badges (`3d`, `6d`, `9d`) and one-click **Applied** / **Skip** / **Open** controls—keeping your active applications list uncluttered.

![Job Listings View](docs/screenshots/job-listings.png)

**New Finds** holds discoveries until you add them to Job Listings, skip them or the posting closes.

![New Finds Daily Triage View](docs/screenshots/new-finds.png)

### Watchlist scans

**Watchlist → Scan programs** searches [APSJobs](https://content.apsjobs.gov.au/career-pathways/graduate-programs), the [Queensland Government directory](https://www.qld.gov.au/jobs/graduates/graduate-programs) and selected Australian and UK employer pages, including those in [program_sources.json](backend/app/program_sources.json). Coverage is strongest in Australia and varies by profession and location.

**Edit filters** starts with the roles, locations and related fields saved in Scans. Changing any of those here creates a Watchlist-only search. Select **Follow job scan roles, locations and related fields** to link them again. **Save and scan** runs the new search immediately. Changing filters leaves existing watched programs in place and their automatic checks continue. Avoided employers are excluded.

Enter one or more occupations or fields and one or more locations. A program needs to match any requested role and any requested location. Leave either field empty to search all of that category. A match can be a qualification an employer accepts for a broader intake. It does not guarantee a dedicated role or placement.

- **Related fields** includes broader disciplines and related occupations. Equivalent terms such as lawyer, solicitor and law work even when this is off.
- **Statewide and national programs** includes intakes that cover a searched city without confirming a specific office.
- **Training and scholarship pathways** includes separately labelled opportunities such as teacher fellowships. Check eligibility on the employer page.
- **Directory forecasts** includes predicted future rounds alongside employer notices.

**Directory forecast** identifies a possible future intake from [Commerce Tracker](https://commercetracker.com.au/programs/type/graduate). The scanner prioritises employer notices and checks [SearchTern](https://github.com/KSaifStack/SearchTern-Listings) for advertised openings. Forecast dates stay unlisted. Once you watch one of these programs, the app checks for matching graduate ads on supported employer boards and through the directory feed. Experience and salary filters apply to job ads. Watchlist scans leave job lists, applications and seen postings alone.

After the first Watchlist scan, the app checks supported watched programs about every six hours while running, even if the job scan schedule is off. **Scan programs** also checks them immediately. A tick on Watchlist and Overview means an explicit opening notice, a current confirmed application window, a matching live graduate posting on a connected employer board or a manually confirmed opening. Estimates and interest registrations alone never trigger a tick. **Manual** means the app has no supported source for that entry. Failed checks preserve the last known status.

### Automated Scans, Scheduling & Configurable Matching Rules

Use **Run Scan** on the **Scans** page to check employer boards. You can also set an automatic schedule and inspect past runs for matches and employer errors.

![Scans and Automatic Schedule](docs/screenshots/scans.png)

Set optional role, experience, location, and pay filters on **Scans**. **Run Scan** saves the filters and starts a scan. **Save Filters** updates the filters used by the sidebar and automatic schedule without starting a scan. Opening the app does not start a scan.

Scans read the full ad from the board or a supported employer page before checking experience, graduate streams and pay. A search without an experience level or a minimum pay does not depend on the full ad, so it only downloads up to 400 ads per scan where each one needs its own request, and stops a few seconds after it has read the last job list. The rest load when you open the job or during a later scan. Ads are kept for three days, so the next scan does not download them again. Run History shows how many jobs were checked without the full ad.

A site that does not respond is skipped after a short wait, and the rest of the scan carries on. If the app closes during a scan, Run History shows that the scan did not finish. A scheduled scan that was missed because the computer was asleep starts when it wakes up.

Choose a suggested occupation or enter a custom role. Press Enter to add another role or location. Paste roles on separate lines or separated by commas. Separate locations with new lines or semicolons so that `London, UK` stays together. A match needs one of the roles, one of the locations and every other active filter. Leave a field blank to search without that restriction.

- **Roles** knows the different names that Australian employers use for a job, in every profession. A search for Registered Nurse also finds RN, staff nurse and theatre nurse. A search for one specialisation, such as Theatre Nurse, only finds that one. You can also enter a whole field, such as Healthcare, Trades or Hospitality. **Include related job titles** adds nearby roles, such as structural engineering for civil engineers. Graduate programs can also match a discipline listed in their department or available description.
- **Graduate** looks for a graduate signal in the job title, employer metadata, description or directory category. **Graduate or entry-level** also allows signals such as newly qualified, beginning teacher and junior, or a stated requirement of two years or less. Jobs that people often start without experience, such as kitchen hand or retail assistant, count as entry level unless the ad asks for experience. Both exclude clear requirements above two years. **Include unclear experience requirements** admits postings with no clear level. Run History shows how many jobs were left out because their ads do not say, and can scan again with them included. Roles rejected by these filters can qualify in a later scan.
- **Locations** suggests towns, states, countries and Remote. A town also finds jobs nearby, within 50 km of a city of a million people, 35 km of a city of 200,000 and 25 km of anywhere smaller. Free text is also accepted.
- **Minimum annual pay** compares the top of the advertised range with your minimum. Foreign salaries use approximate [ECB reference rates](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html), refreshed on demand every 24 hours. Run History shows the rate date. If a refresh fails, scans reuse the last successful rates. Without cached rates, the unclear pay option applies. Job details keep the original advertised amount.
- **AI Assess Fit** is available in job details if you enable AI. Profile information is used for assessment after discovery. Search and occupation suggestions work without an AI provider.

Run History shows the number of postings checked, the number matching role and location, and the number selected after deduplication, experience and pay checks. Expand **Already in Applications** to see matching posting IDs or links. For active applications saved outside the board, a matching employer, title and city also count unless the posting date is later than the application. These matches stay out of New Finds.

### Search coverage

**Settings → Sources** controls additional public sources and automatic discovery of employer boards. Public sources work without credentials. These include Queensland Smart Jobs, SA Health, the Tasmanian Government, Monash University and CPB Contractors through PageUp, ANZ and EY through SuccessFactors, and the [Simplify](https://github.com/SimplifyJobs/New-Grad-Positions), [SearchTern](https://github.com/KSaifStack/SearchTern-Listings) and [Workopia](https://github.com/workopia/Australia-Graduate-Jobs) directories. Australian sources run for Australian or unrestricted searches and when the country is unclear. Scans read every current ad on Queensland Smart Jobs in the regions near your locations, and skip it when all your locations are in other states.

The starter list has 182 employers. Besides technology and finance, it covers hospitals, aged care, schools, universities, councils, shops, logistics, mining and construction in Australia. New starter employers are added when you update the app, and employers you removed or avoided stay that way.

Scans can verify up to 15 additional employer boards per run, and read them in the same scan. A recognised Greenhouse, Lever, Ashby, SmartRecruiters or Workday link must point to a job returned by that employer’s public board. Up to five of the 15 can be Workday sites, and only when the ad is in Australia. Verified boards are saved for future scans. A board that did not list the job is checked again after three days. **Employers** continues to show only your favourites and avoided employers. Matching favourites go to Job Listings and other matches go to New Finds. An avoided employer is skipped.

To add an employer yourself, open **Employers → Add Employer** and paste the link to its job board or to one of its ads. This works for Greenhouse, Lever, Ashby, SmartRecruiters, Personio, Workday and PageUp.

**Adzuna** is optional. [Register for API credentials](https://developer.adzuna.com/signup) and enter both values under **Settings → Sources**. With credentials configured and additional sources enabled, scans send search terms and the searched town or state to the [Adzuna Jobs API](https://developer.adzuna.com/docs/search) for supported markets. A scan makes about 20 requests of up to 50 ads each, shared between the search terms and markets, and continues to later pages where a term has more ads. Unspecified locations default to Australia for Adzuna. Searches use Australia, Austria, Belgium, Canada, France, Germany, India, Italy, the Netherlands, New Zealand, Singapore, Spain, the UK or the US where selected. Predicted salaries are ignored. [Adzuna usage terms](https://developer.adzuna.com/docs/terms_of_service) apply.

Coverage is limited to connected sources. The Amazon and Workday connectors cover vacancies in Australia. The job lists of Workday and Queensland Smart Jobs take the longest to read, so scans reuse them for two hours. The SEEK employer board lists jobs at SEEK itself. Scans do not search the entire SEEK marketplace. Directories and paged search results can omit live jobs and contain older ads. If a job list can only be read in part, the scan still shows the jobs it found. Only complete, successful board snapshots and known closing dates retire saved postings. Run History reports source failures.

Occupation data is adapted from the Australian Bureau of Statistics [OSCA 2024 v1.0 occupation index](https://www.abs.gov.au/statistics/classifications/osca-occupation-standard-classification-australia/2024-version-1-0/data-downloads), © Commonwealth of Australia, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The offline index groups principal titles, alternatives and specialisations by occupation code. Rebuild with `python backend/scripts/build_occupations.py path/to/index.xlsx` in the backend environment. The names employers use for each job are maintained separately in `occupation_terms.py`, and the rules for titles and experience in `job_titles.py` and `experience.py`.

Place names come from [GeoNames](https://www.geonames.org), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). `australian_places.json` adds smaller Australian towns from GeoNames, along with regions and work areas such as the Hunter Valley and Port Botany that were placed by hand. Rebuild it with `python backend/scripts/build_places.py` in the backend environment.

- **Optional AI Fit Summaries**: Works out of the box with deterministic rule-based scoring and zero API keys. Optionally connect **OpenAI**, **Anthropic**, **Google Gemini**, or any **OpenAI-compatible / local Ollama** endpoint to generate tailored *"Why it fits"*, *"Watch-outs"*, Priority, and Fit ratings against your Candidate Profile. Leave the model name blank to use the recommended model.

---

## Quick Start

### Prerequisites

- **Python 3.11+** and [`uv`](https://docs.astral.sh/uv/)
- **Node.js 20+** and `npm`
- Install Poppler with `brew install poppler` on macOS for three-way PDF resume checks. PyMuPDF and pdfplumber install with the backend. The comparison ignores whitespace differences and normalizes Unicode before comparing reading order.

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

Both of these build the interface again when its files have changed, so they stay up to date after you pull new code.

**Development mode (hot-reload frontend + backend):**
```bash
./start.sh --dev
```
Frontend runs at **http://localhost:5173** and proxies `/api` requests to FastAPI on **http://127.0.0.1:8000**.

### 3. Mac App

To open Job Tracker like any other app, without keeping a Terminal window open, double-click **`install-app.command`** in the project folder once. It adds Job Tracker to the Applications folder in your home folder and opens it.

After that, open it from Spotlight or the Dock. It starts the server in the background and opens **http://127.0.0.1:8000** in your browser when it's ready. Click the Dock icon to bring the page back if you close it. When you're finished, right-click the Dock icon and choose **Quit**, and the server stops too.

- Each start checks the backend's Python packages with `uv`, and builds the interface again if its files have changed, so it stays up to date after you pull new code.
- The app doesn't read API keys from your shell profile. Enter them in **Settings** instead, which keeps them in your Mac's Keychain.
- If something goes wrong, the app shows a message with a **Show Log** button. The log is kept in `~/Library/Logs/Job Tracker.log`.
- The first time it opens, your Mac may ask whether Job Tracker can use the folder the project is in. Choose **Allow**.
- If you move or rename the project folder, double-click `install-app.command` again.

### 4. Raspberry Pi

You can run Job Tracker on a Raspberry Pi and use it from your other devices over [Tailscale](https://tailscale.com). It needs the 64-bit version of Raspberry Pi OS. On the Pi, open Terminal and run:

```bash
git clone https://github.com/vmemphis1/job-tracker.git
cd job-tracker
bash pi/install.sh
```

The script installs what Job Tracker needs and sets up Tailscale if it isn't there yet. If the Pi isn't signed in to Tailscale, it shows a link. Open the link on any device and sign in. Then it starts Job Tracker as a service that starts by itself whenever the Pi turns on, and shares port 8000 with your Tailscale network only. When it's finished, it shows the address to open, such as `http://raspberrypi:8000/`.

- To bring your jobs across, first quit Job Tracker on your Mac, so everything is saved into one file. Then stop the service on the Pi with `sudo systemctl stop job-tracker`, copy `data/job_tracker.db` into the project's `data` folder on the Pi, then start it again with `sudo systemctl start job-tracker`.
- The Pi has no keychain, so API keys you enter in **Settings** are kept in the database file, which only your user can read.
- Scheduled scans keep running while the Pi is on.
- To see what the service is doing, run `journalctl -fu job-tracker` on the Pi.
- To update, run `git pull` in the project folder, then `bash pi/install.sh` again.
- To stop it for good, run `sudo systemctl disable --now job-tracker` and `sudo tailscale serve --tcp 8000 off`.

---

## Importing Data & Excel Backups

- **Excel Import (`.xlsx`)**: On first launch (or anytime from **Settings**), import an existing multi-tab job tracker workbook. Regional tabs, `New Finds`, and `Watchlist` sheets are detected dynamically by header name, preserving hyperlinks, statuses, notes, fit scores, dates, and deduplication keys without duplicating rows on re-import.
- **Scanner History Import**: Upload an existing `seen_jobs.json` file so scans skip postings you’ve already seen.
- **Excel Export (`.xlsx`)**: Download a clean, styled multi-tab Excel backup (including a `Summary` tab, per-region sheets, `Watchlist`, and `New Finds`) at any time.
- **Bulk JSON Import**: Paste a JSON list of hand-found roles into **Add Role → Bulk Paste JSON**.

---

## Configuration & Environment Variables

| Variable | Default | Description |
|---|---|---|
| `JOB_TRACKER_DATA_DIR` | `./data` | Directory where SQLite database files are stored |
| `JOB_TRACKER_DB_PATH` | `./data/job_tracker.db` | Override path to the SQLite database file |
| `EXTRA_ALLOWED_HOSTS` | *(unset)* | Extra names the server answers to, separated by commas. The Raspberry Pi setup sets this to the Pi's Tailscale names. |
| `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` | *(unset)* | Optional Adzuna credentials. Set both to override Settings → Sources. |
| `OPENAI_API_KEY` | *(unset)* | Optional fallback API key when using OpenAI / OpenAI-compatible AI assessment |
| `ANTHROPIC_API_KEY` | *(unset)* | Optional fallback API key when using Anthropic AI assessment |
| `GEMINI_API_KEY` | *(unset)* | Optional fallback API key when using Google Gemini AI assessment |

*(AI keys can also be entered in **Settings → AI (Optional)**. Adzuna and AI keys follow the same storage policy. They are kept in your operating system's keychain — macOS Keychain, Windows Credential Locker or the Linux Secret Service — and are never sent back to the browser. Without a keychain they fall back to the local SQLite file, which is readable only by your user.)*

---

## Security

Job Tracker runs on your machine, but other websites open in your browser can still try to reach it. The server:

- listens only on `127.0.0.1` and answers only requests addressed to `127.0.0.1`, `localhost` or a name listed in `EXTRA_ALLOWED_HOSTS`, which defeats DNS rebinding;
- refuses any request that changes data (`POST`, `PUT`, `PATCH`, `DELETE`) from another website's origin, so a page cannot import a workbook, delete jobs or start a scan;
- serves only files inside `frontend/dist`;
- treats AI keys as write-only, stores them in the system keychain, and sends the Gemini key in a header rather than the URL;
- restricts board requests and redirects to HTTPS on approved job sites, allows only career pages and job lists on Workday, and escapes user-supplied board tokens in URLs;
- sends an AI key only to the provider it was entered for;
- accepts Excel uploads of up to 20 MB and keeps the database file readable only by your user.

---

## Tech Stack & Architecture

- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS v4, Lucide Icons
- **Backend**: FastAPI, Uvicorn, Pydantic v2, `httpx`, `openpyxl`, SQLite (WAL mode)
- **Employer sources** include Greenhouse, Lever, Ashby, SmartRecruiters, Personio, Workday, PageUp, Amazon Jobs, Atlassian and Virgin Australia. The starter catalog is in `backend/app/starter_companies.json`.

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
