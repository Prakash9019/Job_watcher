# Job Watcher — Complete Command Reference

> **Python Path:** All commands below use `.\remote-job-watcher\.venv\Scripts\python.exe` from `C:\Users\HI\Job_watcher` (no venv activation required).
> **Other Docs:** [README.md](README.md) · [RUNBOOK.md](RUNBOOK.md) · [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)

---

## 1. Continuous Live Watcher (`watcher.py`)

Streams brand-new, deduplicated matches directly to your terminal with clickable links, appends to `LIVE_JOBS_FEED.md`, and fires Discord / Telegram / Windows Toast alerts (if configured).

### Recommended Daily Driver (Safe 15-Min Loop, 2-Hour Window)
```powershell
# Polls every 15 mins (900s) — safe for LinkedIn IP limits, catches < 25 applicant roles
.\remote-job-watcher\.venv\Scripts\python.exe watcher.py --interval 900 --minutes 120 --ats-hours 168 --max-applicants 100
```

### Ultra-Fresh 30-Min Loop (1-Hour Window, `< 50` Applicants)
```powershell
# Strictest competition cap (< 50 apps) on a 30-min (1800s) background loop
.\remote-job-watcher\.venv\Scripts\python.exe watcher.py --interval 1800 --minutes 60 --ats-hours 168 --max-applicants 50
```

### Aggressive 10-Min Peak-Hour Loop (Use only for 1–2 hours at a time)
```powershell
# Faster polling during 10 AM – 1 PM IST peak posting hours (watch for HTTP 429 on LinkedIn)
.\remote-job-watcher\.venv\Scripts\python.exe watcher.py --interval 600 --minutes 60 --ats-hours 168 --max-applicants 100
```

### Useful `watcher.py` One-Off & Reset Options
```powershell
# Single scan cycle and exit (no continuous loop)
.\remote-job-watcher\.venv\Scripts\python.exe watcher.py --once --minutes 120 --ats-hours 168 --max-applicants 100

# Use --hours shorthand instead of --minutes (e.g. past 4 hours)
.\remote-job-watcher\.venv\Scripts\python.exe watcher.py --once --hours 4 --ats-hours 168 --max-applicants 100

# Clear seen jobs cache before running (re-evaluates everything from scratch)
.\remote-job-watcher\.venv\Scripts\python.exe watcher.py --reset-state --once --minutes 120

# Query only specific sources
.\remote-job-watcher\.venv\Scripts\python.exe watcher.py --once --sources linkedin,indeed,greenhouse
```

---

## 2. One-Shot & Loop Sniping (`snipe.py`)

Queries enabled sources, prints the **Per-Source Funnel Breakdown** and **Stage 2 Drop-Reason Telemetry**, updates `CONSOLIDATED_JOBS_1H.md`, fires configured alerts, and exits (unless `--loop` is passed).

> **Default Active Sources (9):** `linkedin`, `indeed`, `remoteok`, `himalayas`, `yc`, `hn`, `greenhouse`, `lever`, `ashby`  
> **Disabled by Default (4):** `naukri` (Cloudflare 406), `wwr`, `remotive`, `jobicy`

### Standard 1-Hour Snipe (Quick Check)
```powershell
# Checks last 60m on LinkedIn/Indeed/Himalayas + 7 days on ATS/YC/RemoteOK + 30 days on HN
.\remote-job-watcher\.venv\Scripts\python.exe snipe.py --minutes 60 --ats-hours 168 --max-applicants 100
```

### 30-Minute Ultra-Snipe (Lowest Competition)
```powershell
# Targets jobs posted in the last 30 mins with fewer than 50 applicants
.\remote-job-watcher\.venv\Scripts\python.exe snipe.py --minutes 30 --ats-hours 168 --max-applicants 50
```

### 2-Hour / 4-Hour Catch-Up Sweep (Morning / Evening Run)
```powershell
# 2-hour recent sweep
.\remote-job-watcher\.venv\Scripts\python.exe snipe.py --minutes 120 --ats-hours 168 --max-applicants 100

# 4-hour catch-up sweep (great after meetings or on the 1st Tuesday evening for new HN thread)
.\remote-job-watcher\.venv\Scripts\python.exe snipe.py --minutes 240 --ats-hours 168 --max-applicants 100
```

### Target Specific Sources (e.g. Monthly HN Thread or ATS Boards Only)
```powershell
# Check only Hacker News (monthly "Who is hiring?" thread, 30-day window)
.\remote-job-watcher\.venv\Scripts\python.exe snipe.py --sources hn --hn-hours 720 --max-applicants 100

# Check only ATS & YC startup boards (7-day window)
.\remote-job-watcher\.venv\Scripts\python.exe snipe.py --sources greenhouse,lever,ashby,yc --ats-hours 168

# Force-run ALL 13 registered sources (including disabled naukri/wwr/remotive/jobicy) for diagnostics
.\remote-job-watcher\.venv\Scripts\python.exe snipe.py --minutes 240 --ats-hours 168 --max-applicants 100 --sources linkedin,indeed,naukri,remoteok,remotive,himalayas,jobicy,wwr,yc,hn,greenhouse,lever,ashby
```

### Continuous Snipe Loop & Cache Reset
```powershell
# Continuous 30-min (1800s) polling loop via snipe.py
.\remote-job-watcher\.venv\Scripts\python.exe snipe.py --minutes 60 --ats-hours 168 --max-applicants 100 --loop --interval 1800

# Reset seen jobs cache and run a fresh snipe
.\remote-job-watcher\.venv\Scripts\python.exe snipe.py --reset-state --minutes 120 --ats-hours 168
```

---

## 3. Web Dashboard (`dashboard.py`)

Launches the Flask web UI on `http://localhost:5000` with `All Jobs`, `Last 24h`, `Last 3–4h`, `Last 1–2h` tabs, `< 100 Apps` filtering, live logs drawer, and background APScheduler.

```powershell
# Start dashboard on default port 5000 (Ctrl+C to stop)
.\remote-job-watcher\.venv\Scripts\python.exe dashboard.py

# Start dashboard on a custom port (e.g. 8080)
$env:PORT=8080; .\remote-job-watcher\.venv\Scripts\python.exe dashboard.py
```

---

## 4. Consolidation & Exports (`consolidate_jobs.py`)

Rebuilds `CONSOLIDATED_JOBS*.md`, `.csv`, `.json`, and `.xlsx` reports across all, 24h, 3–4h, and 1–2h views from `data/seen_jobs.json` and scraped datasets.

```powershell
# Rebuild all consolidated reports (All, 24h, 4h, 2h)
.\remote-job-watcher\.venv\Scripts\python.exe consolidate_jobs.py
```

---

## 5. Legacy / Standalone Scripts

```powershell
# Standalone remote-job-watcher CLI (uniform --freshness minutes across enabled sources)
.\remote-job-watcher\.venv\Scripts\python.exe remote-job-watcher\job_watcher.py --freshness 1440 --once
.\remote-job-watcher\.venv\Scripts\python.exe remote-job-watcher\job_watcher.py --sources linkedin,remoteok --once

# Standalone LinkedIn South-India hub watcher (Hyderabad, Bengaluru, Chennai, Kerala)
.\remote-job-watcher\.venv\Scripts\python.exe remote-job-watcher\linkedin_job_watcher.py --once
.\remote-job-watcher\.venv\Scripts\python.exe remote-job-watcher\linkedin_job_watcher.py --reset-seen

# Basic JobSpy sample scrape (writes jobs.csv)
.\remote-job-watcher\.venv\Scripts\python.exe run_scrape.py
```

---

## 6. Verification, Testing & Environment Setup

Run after making filter, matcher, or source edits to confirm all 99 automated tests pass.

```powershell
# Run the full test suite (all 99 tests)
.\remote-job-watcher\.venv\Scripts\python.exe -m pytest

# Verbose test output
.\remote-job-watcher\.venv\Scripts\python.exe -m pytest -v

# Run only matching & snipe tests
.\remote-job-watcher\.venv\Scripts\python.exe -m pytest tests\test_matching_and_watcher.py -v
```

### Environment Repair / Activation (If `.venv` Breaks)
```powershell
# Activate venv in current PowerShell session (optional)
.\remote-job-watcher\.venv\Scripts\Activate.ps1

# Recreate broken .venv cleanly
Remove-Item -Recurse -Force "remote-job-watcher\.venv"; py -3.10 -m venv --system-site-packages "remote-job-watcher\.venv"
```

---

## 7. Key Flags Reference (`watcher.py` & `snipe.py`)

| Flag | Default (`watcher.py` / `snipe.py`) | What It Controls |
| --- | --- | --- |
| `--minutes` / `-m` | `120` / `60` | Freshness window in minutes for LinkedIn, Indeed (same-day pass), and Himalayas. |
| `--hours` / `-H` | `None` (`watcher.py` only) | Shorthand to set `--minutes` in hours (e.g. `--hours 4` = `240` min). |
| `--ats-hours` | `168` / `168` | Freshness window in hours for Greenhouse, Lever, Ashby, and YC (`168` = 7 days). |
| `--hn-hours` | `720` / `720` | Freshness window in hours for Hacker News monthly thread (`720` = 30 days). |
| `--remoteok-hours` | `168` / `168` | Freshness window in hours for RemoteOK (`168` = 7 days). |
| `--max-applicants` / `-a` | `100` / `100` | Rejects postings whose reported applicant count is `>= N`. |
| `--min-score` | `65` / `65` | Minimum relevance score required to pass Stage 2. |
| `--interval` / `--poll-interval` / `-i` | `300` / `1800` | Seconds between polling cycles (`watcher.py` always loops unless `--once`; `snipe.py` loops with `--loop`). |
| `--sources` / `-s` | Enabled sources (`9`) | Comma-separated override of sources to query. |
| `--output` / `-o` | `LIVE_JOBS_FEED.md` / `CONSOLIDATED_JOBS_1H.md` | Output Markdown file path. |
| `--reset-state` | `False` | Clears `data/seen_jobs.json` before scanning. |
