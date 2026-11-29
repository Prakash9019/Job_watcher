# Job Watcher & Dashboard — Operations Runbook

> 📖 **Single Source of Truth:** For candidate preferences, adapter inventory, architecture diagrams, and Phase 2 backlog, refer to [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).

This guide covers how to run, monitor, configure, and troubleshoot the Job Watcher suite and its Web Dashboard with automatic background scheduling.

---

## 0. Python Environment Setup & Quick Execution

### Quick Environment Fix (If you see `No Python at '...'` error)
If your virtual environment breaks because of changed Python paths or machine moves, run this single command in PowerShell to recreate it cleanly:

```powershell
Remove-Item -Recurse -Force "remote-job-watcher\.venv"; py -3.10 -m venv --system-site-packages "remote-job-watcher\.venv"
```

### How to Activate the Environment
To work inside the activated virtual environment in PowerShell:

```powershell
# From project root:
.\remote-job-watcher\.venv\Scripts\Activate.ps1
```
*(If PowerShell blocks script execution, run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`)*

### Run Directly Without Activating (Recommended)
You do **not** even need to activate the environment or switch directories. You can run any watcher or dashboard directly from the project root (`C:\Users\HI\Job_watcher`):

```powershell
# 1. All-source ultra-fresh scan (< 60 minutes, < 30 applicants when reported)
& ".\\remote-job-watcher\\.venv\\Scripts\\python.exe" snipe.py --minutes 60 --max-applicants 30 --tier all

# 2. All-source recent scan (< 120 minutes, < 100 applicants when reported)
& ".\\remote-job-watcher\\.venv\\Scripts\\python.exe" snipe.py --minutes 120 --max-applicants 100 --tier all

# 3. Launch Web Dashboard UI + Auto-Scheduler (Runs on http://localhost:5000)
& ".\remote-job-watcher\.venv\Scripts\python.exe" dashboard.py

# 4. Run LinkedIn Hub Scanner (Hyderabad, Bangalore, Chennai, Kerala <= 2 Yrs, < 100 Apps)
& ".\remote-job-watcher\.venv\Scripts\python.exe" remote-job-watcher\linkedin_job_watcher.py --hours 2 --once

# 5. Run Bulk Remote Watcher (24-Hour Scan across all platforms)
& ".\remote-job-watcher\.venv\Scripts\python.exe" remote-job-watcher\job_watcher.py --freshness 1440 --once

# 6. Consolidate and deduplicate job files manually
& ".\remote-job-watcher\.venv\Scripts\python.exe" consolidate_jobs.py
```

---

## 1. Quick Start: Launching Dashboard + Auto-Scheduler

A single startup command launches both the **Web Dashboard** and the **Automatic Background Scheduler** (APScheduler running every 5 minutes):

### Single Startup Command

From the project root:

```powershell
python dashboard.py
```

- **Dashboard UI**: Launches on `http://localhost:5000`
- **Background Scheduler**: Starts automatically in the background using `APScheduler`. Runs the bulk watcher every **5 minutes** with `--freshness 1440 --once`.
- **Concurrency Guard**: Thread-safe lock prevents overlapping executions if manual sync or previous scan is running.
- **Permanent Retention**: All historical jobs (**451 records**) are permanently preserved (zero automatic deletion).

### Access the Interface

Open your browser and navigate to:
👉 **`http://localhost:5000`**

- **All Jobs Tab**: Master archive of all deduplicated eligible historical records (0-2 yrs, zero intern, no .NET/C#).
- **Last 24 Hours Tab**: Rolling daily window of active postings.
- **Last 3–4 Hours Tab**: Fresh postings published in the last 3–4 hours (with live green pulse).
- **Last 1–2 Hours Tab**: Ultra-fresh postings published in the last 1–2 hours (with live green pulse).
- **< 100 Apps Filter**: Instant toggle to show only postings with under 100 applications (early applicants).
- **Next Auto-Sync Countdown**: Real-time ticker in the top navbar showing the countdown to the next scheduled run (e.g. `Next auto-sync: in 4m 12s`).
- **1h / 2h Sync Buttons**: Both buttons query every enabled, registered source. The 1h preset uses a strict 60-minute publication-age cutoff and applicant cap of 30 when known; the 2h preset uses 120 minutes and cap 100 when known. There is no slow tier or 24-hour ATS exception in manual runs.
- **Automatic Live Refresh**: Dashboard reloads fresh listings automatically upon completion of any scheduled or manual sync.
- **Logs Button**: Expands the live terminal output and platform status drawer.

*(To run on another port, set `$env:PORT=8080; python dashboard.py`)*

---

## 2. Ultra-Fresh Sniping Runner (`snipe.py`)

`snipe.py` is the single-command entrypoint designed for **ultra-fresh (< 1–2 hours)** and **low competition (< 100 applicants)** job discovery with zero paid API keys.

### Architecture Highlights

1. **Unified All-Source Retrieval**:
   - Every manual 1h/2h run queries all enabled, registered adapters: LinkedIn, Naukri, Indeed, Greenhouse, Lever, Ashby, Himalayas, Remote OK, Remotive, Jobicy, We Work Remotely, YC and Hacker News.
   - Every source is evaluated against the same exact publication-age cutoff. JobSpy's whole-hour request option is only a coarse retrieval optimization; the local minute-precision filter is authoritative. ATS boards receive no wider freshness allowance.
   - Hacker News paginates the current “Who is hiring?” thread, selects top-level comments only and uses each comment's `created_at_i`. Unknown posting dates are excluded from strict freshness results.
2. **Two-Stage Deterministic Filtering**:
   - **Stage 1 (Card Level - 0 Network Requests)**: Instantly drops titles matching internships (`intern`, `trainee`, `apprentice`, `campus`), seniority (`senior`, `lead`, `principal`, `staff`, `manager`), or excluded stacks (`.net`, `c#`, `php`, `angular`, `flutter`, `salesforce`, `sap`, `qa`). Legitimate 0–2 YoE roles mentioning `"fresher"` are safely preserved.
   - **Stage 2 (Detail Level)**: Evaluates description using deterministic regex (`SENIOR_EXP_PATTERN` & `JUNIOR_OVERRIDE_PATTERN`) anchored to requirement keywords (`minimum`, `at least`, `with`, `requires`, `needs`) so company bios ("10+ years in business") don't falsely reject 0–2 YoE roles. Parses live applicant counts to reject `>= 100 applicants`.
3. **Cross-Board Deduplication (`data/seen_jobs.json`)**:
   - Normalizes `(company_name, job_title)` by lowercasing, stripping punctuation, and removing corporate suffixes (`pvt ltd`, `inc`, `llc`, `technologies`, `solutions`). Roles seen within 7 days on one board (e.g. LinkedIn) are automatically deduplicated and skipped when seen on another (e.g. Greenhouse/Ashby).
4. **Instant Alerts**:
   - Dispatches instant alerts via free Discord webhook (`DISCORD_WEBHOOK_URL`), Telegram Bot (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`), and local Windows desktop toast (`winotify`).
5. **Per-Source Funnel Logging**:
   - Concise summary table at the end of every run showing: `Source | Fetched | After Stage 1 | After Stage 2 | Brand New`, with diagnostic warnings for HTTP 429/999 or zero-result sources.

### Sniping Commands

```powershell
# Every enabled source, strict < 60 minutes, applicant cap 30 when known
python snipe.py --minutes 60 --max-applicants 30 --tier all

# Every enabled source, strict < 120 minutes, applicant cap 100 when known
python snipe.py --minutes 120 --max-applicants 100 --tier all

# Continuous all-source polling loop
python snipe.py --minutes 60 --max-applicants 30 --tier all --loop --interval 1800

# Run specific sources only
python snipe.py --sources linkedin,naukri,ashby --minutes 60

# Manual all-source run (same freshness cutoff for every source)
python snipe.py --tier all --minutes 120 --max-applicants 100
```

### Outputs
- **Terminal Display**: Prints an immediate clickable table directly in stdout:
  `Company | Role | Location | Posted | Applicants | Apply Link`
- **Markdown Report (`CONSOLIDATED_JOBS_1H.md`)**: Automatically writes/updates formatted markdown with direct Markdown links.

---

## 3. Freshness Range Documentation & CLI Execution Guide

You can run scans with strict freshness windows and applicant thresholds depending on how recently you want jobs posted.

### Freshness Range Quick Reference

| Range | Flag | Description | Best For |
|---|---|---|---|
| **Past 1 Hour** | `--freshness 60` | Only postings uploaded in the last 60 minutes | Ultra-fresh immediate discovery |
| **Past 2 Hours** | `--freshness 120` | Only postings uploaded in the last 1–2 hours | Fast response / early applicant |
| **Past 4 Hours** | `--freshness 240` | Postings uploaded within 3–4 hours | Morning or mid-day check |
| **Past 24 Hours** | `--freshness 1440` | Standard daily lookback window | Daily catch-up scans |
| **Past 7 Days** | `--freshness 10080` | Weekly catch-up on slower remote boards | Discovering weekly roles |

### Candidate Profile & Strict Filtering Rules

All watchers and consolidation scripts automatically enforce these rules:
1. **Experience**: Strictly **0 to 2 years** (`MAX_EXPERIENCE_YEARS = 2`). Any job requiring 3+, 4+, 5+ years or senior/lead/principal titles is 100% rejected.
2. **Zero Internship Policy**: Strictly **0 internships**. All internship, trainee, fresher, apprentice, co-op, or campus roles are 100% rejected.
3. **Application Count**: Tracks and filters for **< 100 applications** (`--max-applicants 100`). Jobs that have already exceeded 100 applications are filtered out.
4. **Excluded Skills (Candidate does not know / does not want)**:
   - **.NET & C#**: `.NET`, `dotnet`, `ASP.NET`, `C#`, `C sharp`, `csharp`, `VB.NET`, `WPF`, `Blazor`
   - **PHP**: `PHP`, `WordPress`, `Laravel`, `Symfony`, `CodeIgniter`
   - **Angular**: `Angular`, `AngularJS`
   - **Mobile**: `Flutter`, `Dart`, `iOS`, `Swift`, `Objective-C`
   - **Ruby**: `Ruby`, `Rails`, `Ruby on Rails`
   - **Enterprise**: `Salesforce`, `Apex`, `SAP`, `ABAP`
   - **QA / Testing**: `QA`, `Quality Assurance`, `Test Engineer`, `Testing`, `SDET`
   - **Instructional**: `Articulate`, `e-learning`, `elearning`
5. **Included Core Skills**:
   - `React`, `Next.js`, `React Native`, `Node.js`, `Express`, `Python`, `FastAPI`, `Flask`, `TypeScript`, `JavaScript`, `SQL`, `MongoDB`, `PostgreSQL`, `Redis`, `AWS`, `GCP`, `RAG`, `Agentic AI`, `LLM orchestration`, `Computer Vision`, `OCR`, `YOLO`, `SAHI`, `Distributed Systems`, `WebSockets`, `ZeroMQ`, `C++`.

---

### A. Bulk Watcher (All Configured Platforms)

Navigate into `remote-job-watcher/`:

```powershell
cd remote-job-watcher
```

#### 1. Ultra-Fresh 1-Hour Scan
Filters strictly for jobs posted within the last 1 hour:

```powershell
python job_watcher.py --freshness 60 --once
```

#### 2. Ultra-Fresh 2-Hour Scan
Filters strictly for jobs posted within the last 1–2 hours:

```powershell
python job_watcher.py --freshness 120 --once
```

#### 3. Strict 24-Hour Scan (Recommended for Daily Checks)
Scans all 11 enabled platforms and filters strictly for jobs posted within the last 24 hours:

```powershell
python job_watcher.py --freshness 1440 --once
```

#### 4. Weekly Catch-up Scan (7-Day Lookback)
Best for discovering remote jobs on boards that publish less frequently (Remote OK, WWR, Jobicy):

```powershell
python job_watcher.py --freshness 10080 --once
```

#### 5. Continuous Background Watcher
Polls all sources every 15 minutes and emits system alerts when a new match is found:

```powershell
python job_watcher.py
# Press Ctrl + C to stop cleanly (state is automatically saved)
```

#### 6. Resetting History (Fresh Scan from Scratch)
Forget previously seen jobs and re-evaluate everything:

```powershell
python job_watcher.py --reset-state --once
```
*(⚠️ Note: Never use `--reset-state` during normal daily runs to avoid duplicate notifications).*

---

### B. Running Individual Platforms Individually

You can query any single platform using the `--sources` flag:

```powershell
# LinkedIn only
python job_watcher.py --sources linkedin --once

# Indeed only
python job_watcher.py --sources indeed --once

# Remote OK only
python job_watcher.py --sources remoteok --freshness 10080 --once

# Jobicy only
python job_watcher.py --sources jobicy --once

# We Work Remotely only
python job_watcher.py --sources wwr --once

# Greenhouse Company Boards only
python job_watcher.py --sources greenhouse --once

# Lever Company Boards only
python job_watcher.py --sources lever --once

# Hacker News ("Who is hiring?") only
python job_watcher.py --sources hn --freshness 43200 --once

# Y Combinator only
python job_watcher.py --sources yc --freshness 129600 --once
```

---

### C. Running Standalone Specialized Watchers

The repository also includes standalone scripts for specific workflows:

| Script | Working Directory | Command | Description |
|---|---|---|---|
| **LinkedIn Deep Hub Scanner** | `remote-job-watcher/` | `python linkedin_job_watcher.py --once` | Scans LinkedIn Guest API across Hyderabad, Bangalore, Chennai, and Kerala with <= 2 Yrs experience filters. Outputs to `fresh_jobs.md`. |
| **Remote Boards Standalone** | `remote-job-watcher/` | `python remote_job_watcher.py` | Standalone script polling Remote OK, Remotive, Himalayas, and Jobicy. |
| **Root Resume Watcher** | Root `.` | `python watcher.py --once` | Scrapes JobSpy sites and compares description keywords against `SuryaPrakash_Resume_SE.pdf`. |
| **JobSpy Raw Scrape Test** | Root `.` | `python run_scrape.py` | Directly calls `jobspy.scrape_jobs` and dumps raw data into `jobs.csv`. |

---

## 3. Storage & Output Verification

Collected postings are written to multiple accessible formats in real-time:

### Primary Output Files

| File Path | Format | Description |
|---|---|---|
| `CONSOLIDATED_JOBS_2H.md` | Markdown | Clickable links for all jobs posted strictly in the **last 1–2 hours**. |
| `consolidated_jobs_2h.xlsx` | Excel | Styled spreadsheet with clickable URLs for jobs from the **last 1–2 hours**. |
| `consolidated_jobs_2h.csv` | CSV | Standard CSV dataset of ultra-fresh **1–2 hour jobs**. |
| `consolidated_jobs_2h.json` | JSON | Machine-readable JSON array of **1–2 hour jobs**. |
| `CONSOLIDATED_JOBS_24H.md` | Markdown | Clickable links for all jobs posted strictly in the **last 24 hours**. |
| `consolidated_jobs_24h.xlsx` | Excel | Styled spreadsheet with clickable URLs for jobs from the **last 24 hours**. |
| `consolidated_jobs_24h.csv` | CSV | Standard CSV dataset of fresh **24-hour jobs**. |
| `consolidated_jobs_24h.json` | JSON | Machine-readable JSON array of **24-hour jobs**. |
| `CONSOLIDATED_JOBS.md` | Markdown | Master historical archive of **all deduplicated eligible jobs (0-2 yrs, zero intern)**. |
| `consolidated_jobs.xlsx` | Excel | Master historical archive in Excel. |
| `consolidated_jobs.csv` | CSV | Master historical archive in CSV. |
| `consolidated_jobs.json` | JSON | Master historical archive in JSON. |
| `remote-job-watcher/output/jobs.xlsx` | Excel | Cumulative spreadsheet updated after each bulk cycle. |
| `remote-job-watcher/output/jobs.csv` | CSV | Cumulative CSV rows appended after each cycle. |
| `remote-job-watcher/state/seen_jobs.json` | JSON | Persistent seen-job registry to prevent duplicate entries. |
| `remote-job-watcher/logs/new_jobs.log` | Text Log | Detailed line-by-line audit log of newly discovered jobs. |

### How to Re-Run Dataset Consolidation

To manually consolidate and deduplicate all records from all files without scraping again:

```powershell
python consolidate_jobs.py
```

---

## 4. Configuration & Customization

All watcher rules and thresholds are configured in `remote-job-watcher/config.py` or `.env`.

### A. Configuring Company Boards (Greenhouse & Lever)

Track specific tech companies by editing `remote-job-watcher/config/company_boards.json`:

```json
{
  "greenhouse": [
    "canonical",
    "cloudflare",
    "stripe",
    "elastic",
    "contentful",
    "inmobi",
    "groww"
  ],
  "lever": [
    "spotify",
    "palantir",
    "binance",
    "kinsta",
    "crypto",
    "wealthfront",
    "zeta",
    "porter"
  ]
}
```
*To find a token: Visit a company's career page (e.g., `boards.greenhouse.io/<token>` or `jobs.lever.co/<site>`). Add that token to the list above.*

### B. Adjusting Keywords & Exclusions

In `remote-job-watcher/config.py`:
- `KEYWORDS`: Add or remove skills (e.g. `"fastapi"`, `"react native"`, `"go"`, `"rust"`).
- `TITLE_EXCLUDE_KEYWORDS`: Seniority exclusion list (`"senior"`, `"lead"`, `"principal"`, `"manager"`).
- `LOCATION`: Target region (default: `"India"`).
- `REMOTE_LOCATION_KEYWORDS`: Accepted regions for remote boards (`"india"`, `"asia"`, `"worldwide"`, `"global"`, `"anywhere"`, `"remote"`).

---

## 5. Troubleshooting & Platform Notes

### Why Can Remote OK or Remotive Return 0 Jobs in a 1-Hour / 2-Hour Scan?
- **Remote OK**: The public API can have a long gap between new listings. If its newest software role is older than the selected 60m/120m cutoff, the correct result is zero. Do not widen the manual window to 24h or 7d just to populate the dashboard.
- **Remotive**: The free API may cap its results or delay publication. If no returned posting is inside the requested 60m/120m window, report zero fresh results and keep the API limitation visible.

### Why Can Some Job Boards Fail or Return Zero?
- **Naukri**: Enforces Cloudflare 406 CAPTCHA on automated requests.
- **Glassdoor**: Returns HTTP 400 location parsing errors for regions outside the US without paid proxies.
- **Google Jobs**: Google changed its asynchronous SERP callback format.
- Glassdoor and Google Jobs are disabled in `config.py` (`"glassdoor": False, "google": False`). Naukri remains enabled and is queried in every all-source run, but Cloudflare 406/reCAPTCHA can block automated retrieval.

### Rate Limiting / 429 Client Errors
- LinkedIn guest searches occasionally receive HTTP 429 when polling rapidly. The watcher includes automated exponential backoff (`retrying in 3s...`) and continues gracefully without crashing.

### "No Python at 'C:\Users\...\python.exe'" or "Python was not found"
- **Cause**: The virtual environment (`.venv`) contains a hardcoded pointer to an interpreter path that does not exist on your current machine or user profile.
- **Permanent Fix**: Run this single line in PowerShell from the project root:
  ```powershell
  Remove-Item -Recurse -Force "remote-job-watcher\.venv"; py -3.10 -m venv --system-site-packages "remote-job-watcher\.venv"
  ```
  After this, activating with `.\remote-job-watcher\.venv\Scripts\Activate.ps1` or running directly via `& ".\remote-job-watcher\.venv\Scripts\python.exe"` works without errors.

---

## 6. Running Automated Tests

To ensure data integrity, parsers, and endpoints are healthy, run the full test suite:

```powershell
python -m pytest
```

Expected output:
```
============================== 76 passed in ~10s ==============================
```
- `tests/test_dashboard.py`: Verifies Flask endpoints, `/api/jobs`, and sync locking.
- `remote-job-watcher/tests/test_watcher.py`: Verifies URL normalization, filters, and scoring.
- `tests/test_matching_and_watcher.py`: Verifies resume parsing and deduplication.
