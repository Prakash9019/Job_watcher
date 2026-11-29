# Job Watcher & Sniper — Implementation Plan & System Architecture

**Single Source of Truth**  
Last Updated: November 29, 2026  
Status: **Production / Active**

---

## 1. Executive Overview

The **Job Watcher & Sniper** repository is an ultra-fresh link discovery and sniping pipeline designed to capture **0–2 Years of Experience (YoE)** full-time software engineering roles published within **< 1–2 hours** with **< 100 applicants** with **zero paid API keys or third-party LLM costs**.

The architecture transitions the codebase from a slow, general-purpose aggregator into a deterministic, two-tiered, two-stage sniping engine with unified cross-board state management and instant multi-channel alerting.

---

## 2. Target Candidate Profile & Rules

The filtering engine enforces strict candidate preferences across all scrapers, consolidated reports, and web views:

### A. Candidate Profile
- **Candidate Name:** Loka Surya Prakash
- **Experience Cap:** Strictly **0 to 2 Years** (`MAX_EXPERIENCE_YEARS = 2`). Any job requiring 3+, 4+, 5+ years or senior/staff/lead titles is rejected.
- **Core Skills (Included):**
  - **Languages & Frameworks:** Python, FastAPI, Flask, React, Next.js, Node.js, Express, TypeScript, JavaScript, C++.
  - **Data & Storage:** SQL, PostgreSQL, MongoDB, Redis.
  - **AI & Systems:** RAG, Agentic AI, LLM orchestration, Computer Vision, OCR, YOLO, SAHI, Distributed Systems, WebSockets, ZeroMQ.
  - **Cloud & Infra:** AWS, GCP.

### B. Hard Excluded Skills & Stacks
Any job requiring technologies the candidate does not know or want is 100% rejected:
- **.NET & C#:** `.NET`, `dotnet`, `ASP.NET`, `C#`, `C sharp`, `csharp`, `VB.NET`, `WPF`, `Blazor`
- **PHP:** `PHP`, `WordPress`, `Laravel`, `Symfony`, `CodeIgniter`
- **Angular:** `Angular`, `AngularJS`
- **Mobile:** `Flutter`, `Dart`, `iOS`, `Swift`, `Objective-C`, `Kotlin`, `Android`
- **Java:** `Java`, `Spring Boot`
- **Ruby:** `Ruby`, `Rails`, `Ruby on Rails`
- **Enterprise ERP/CRM:** `Salesforce`, `Apex`, `SAP`, `ABAP`
- **QA & Testing:** `QA`, `Quality Assurance`, `Test Engineer`, `Testing`, `SDET`, `Selenium`
- **DevOps:** `DevOps`, `Kubernetes`
- **Instructional:** `Articulate`, `e-learning`, `elearning`

### C. Zero-Internship Policy (With Fresher Preservation)
- **100% Blocked:** `intern`, `interns`, `internship`, `internships`, `trainee`, `trainees`, `apprentice`, `apprenticeship`, `campus`, `co-op`, `coop`.
- **Allowed:** Legitimate full-time roles tagged as `"fresher"` (0–1 / 0–2 YoE) are explicitly allowed and preserved.

---

## 3. Complete Source & Adapter Inventory

Sources are strictly decoupled into execution tiers to maximize velocity where timing matters:

| Tier | Source / Adapter | Target Roles / Hubs | Scraping Mechanism | Frequency | Status |
|---|---|---|---|---|---|
| **Fast Tier** | `linkedin` | India tech hubs & Global | Public guest HTML API (`/jobs-guest/jobs/api/seeMoreJobPostings/search`), `f_E=2,3`, `sortBy=DD`, `f_TPR=r3600`, 2–5s delay | 30–60 mins | **Active** |
| **Fast Tier** | `naukri` | India Tech Hubs (BLR, HYD, etc.) | JobSpy Naukri adapter (`jobspy/naukri/`) querying 0-2 YoE terms | 30–60 mins | **Active** *(Cloudflare 406 handled gracefully)* |
| **Fast Tier** | `indeed` | India & Remote | JobSpy Indeed adapter (`jobspy/indeed/`), `hours_old=1` | 30–60 mins | **Active** |
| **Fast Tier** | `greenhouse` | Curated tech companies | Public Board API (`boards-api.greenhouse.io/v1/boards/{token}/jobs`) | 30–60 mins | **Active** |
| **Fast Tier** | `lever` | Curated tech companies | Public Postings API (`api.lever.co/v0/postings/{site}?mode=json`) | 30–60 mins | **Active** |
| **Fast Tier** | `ashby` | Modern tech startups | Public Job Board API (`api.ashbyhq.com/posting-api/job-board/{slug}`) | 30–60 mins | **Active** |
| **Slow Tier** | `himalayas` | Global Remote | Public JSON API (`himalayas.app/jobs/api`) | 6–12 hrs | **Active** |
| **Slow Tier** | `remoteok` | Global Remote | Public JSON API (`remoteok.com/api`) | 6–12 hrs | **Active** |
| **Slow Tier** | `remotive` | Global Remote | Public JSON API (`remotive.com/api/remote-jobs`) | 6–12 hrs | **Active** |
| **Slow Tier** | `jobicy` | Global Remote | Public JSON API (`jobicy.com/api/v2/remote-jobs`) | 6–12 hrs | **Active** |
| **Slow Tier** | `wwr` | Global Remote | Category RSS Feeds | 6–12 hrs | **Active** |
| **Slow Tier** | `yc` | YC Startups | WorkAtAStartup Algolia Search API | 6–12 hrs | **Active** |
| **Slow Tier** | `hn` | Hacker News | Algolia API ("Who is hiring?" threads) | 6–12 hrs | **Active** |
| **Disabled** | `glassdoor` | - | `jobspy/glassdoor` — Returns HTTP 400 location errors outside US | - | **Disabled** |
| **Disabled** | `google` | - | `jobspy/google` — Google SERP callback format changed | - | **Disabled** |
| **Disabled** | `ziprecruiter` | - | `jobspy/ziprecruiter` — US-only phone/region gating | - | **Disabled** |

---

## 4. Architecture & Pipeline Design

```mermaid
flowchart TD
    subgraph Sourcing ["1. Sourcing Layer"]
        FT["Fast Tier: LinkedIn, Naukri, Indeed, Greenhouse, Lever, Ashby"]
        ST["Slow Tier: Himalayas, RemoteOK, Remotive, WWR, Jobicy, YC, HN"]
    end

    subgraph Stage1 ["2. Stage 1: Card-Level Filtering (0 Network Calls)"]
        T_Check{"Title Check"}
        T_Check -- "Intern / Trainee" --> Drop1["Drop Job"]
        T_Check -- "Senior / Lead / Staff" --> Drop1
        T_Check -- ".NET / C# / PHP / Angular" --> Drop1
        T_Check -- "Survivor" --> S2["Proceed to Stage 2"]
    end

    subgraph Stage2 ["3. Stage 2: Detail-Level Verification"]
        F_Check{"Freshness Check"} -- "Old / Unknown" --> Drop2["Drop: Freshness"]
        L_Check{"Location Check"} -- "Ineligible Region" --> Drop2["Drop: Location"]
        E_Check{"Senior Regex"} -- "3+ YoE Requirement" --> Drop2["Drop: Experience"]
        S_Check{"Excluded Stacks"} -- ".NET / C# in body" --> Drop2["Drop: Skills"]
        A_Check{"Applicant Cap"} -- ">= 100 Applicants" --> Drop2["Drop: Applicants"]
        M_Check{"Score & Matcher"} -- "< Min Score" --> Drop2["Drop: Score"]
    end

    subgraph State ["4. State & Deduplication"]
        Dedup{"StateStore Lookup"}
        Dedup -- "Seen ID / Seen URL" --> Skip["Skip (Already Alerted)"]
        Dedup -- "Company + Title Hash < 7 Days" --> Skip
        Dedup -- "Brand New Role" --> MarkSeen["Mark Seen in data/seen_jobs.json"]
    end

    subgraph Notification ["5. Alerts & Reporting"]
        Terminal["Clickable Terminal Table"]
        Markdown["CONSOLIDATED_JOBS_1H.md"]
        Discord["Discord Webhook Embed"]
        Telegram["Telegram Bot Message"]
        Desktop["Windows Toast (winotify)"]
    end

    Sourcing --> Stage1
    S2 --> Stage2
    Stage2 -- "Survivor" --> State
    MarkSeen --> Notification
```

### A. Two-Stage Filtering Pipeline
1. **Stage 1 (Card Level — Zero Network Calls):**
   - Eliminates 60%+ of noise based on card titles alone before fetching full description HTML.
   - Blocks internship keywords, senior levels (`sr`, `lead`, `staff`, `manager`, `architect`, `ii`, `iii`), and excluded skills.
2. **Stage 2 (Detail Level):**
   - Applies deterministic regex anchored to requirement prefixes:
     ```python
     SENIOR_EXP_PATTERN = re.compile(
         r"(?:minimum|at least|min\.?|with|require[sd]?|need[sd]?|having)\s+(?:of\s+)?([3-9]|1[0-5])\s*(?:\+|plus|\s*-\s*\d+)?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience|exp)?\b",
         re.IGNORECASE,
     )
     JUNIOR_OVERRIDE_PATTERN = re.compile(
         r"\b[0-2]\s*(?:to|-|–)\s*2\s*(?:years?|yrs?)\b",
         re.IGNORECASE,
     )
     ```
   - Parses `<span class="num-applicants__caption">` to reject postings with `>= 100 applicants`.
   - Validates regional eligibility (`location_ok`) and checks resume skills match score.

### B. Unified State & 7-Day Cross-Board Deduplication
- **Master Store:** `data/seen_jobs.json` holds all seen keys.
- **Cross-Board Hashing:** Normalizes `(company_name, job_title)` by lowercasing, stripping punctuation, and purging corporate legal suffixes (`pvt ltd`, `inc`, `llc`, `technologies`, `solutions`). Roles seen within 7 days on one board are skipped when seen on another.

### C. Instant Multi-Channel Alerts (`jobspy/notifier.py`)
- Automatically dispatches notifications when `new_jobs` is non-empty:
  - **Discord Webhook** (`DISCORD_WEBHOOK_URL`): Formats rich embeds with title, company, time, applicants, and apply link.
  - **Telegram Bot** (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`): HTML formatted chat message.
  - **Windows Desktop Toast** (`winotify`): Local toast notification with an "Apply Now" button.

---

## 5. Live Funnel Baseline & Diagnostics

### Initial Smoke Test Baseline
- **Command:** `python snipe.py --minutes 60 --max-applicants 100`
- **Raw Jobs Fetched:** **3,118**
  - Greenhouse: 2,119
  - Lever: 572
  - Ashby: 425
  - LinkedIn: 2
  - Naukri: 0 *(Cloudflare reCAPTCHA)*
  - Indeed: 0 *(No 60m postings)*
- **Stage 1 Survivors:** **1,198** (1,920 dropped on titles: senior, internship, .NET/C#).
- **Stage 2 Survivors:** **0**
- **Diagnosis:** ATS boards (Greenhouse, Lever, Ashby) do not publish on a 60-minute loop; enforcing `--minutes 60` dropped virtually all ATS survivors under `Freshness`.
- **Solution Implemented:** Added `--ats-hours 24` to allow company ATS boards to evaluate against a 24-hour freshness window while high-velocity boards (LinkedIn, Indeed) remain on `--minutes 60`. Added per-source Stage 2 drop telemetry.

---

## 6. Execution Commands & Quick Reference

```powershell
# 1. Standard Ultra-Fresh Snipe (LinkedIn 60m, ATS 24h, < 100 Applicants)
& ".\remote-job-watcher\.venv\Scripts\python.exe" snipe.py --minutes 60 --ats-hours 24 --max-applicants 100

# 2. 30-Minute Ultra-Sniping (< 50 Applicants)
& ".\remote-job-watcher\.venv\Scripts\python.exe" snipe.py --minutes 30 --ats-hours 12 --max-applicants 50

# 3. Continuous 30-Minute Polling Loop (press Ctrl+C to stop)
& ".\remote-job-watcher\.venv\Scripts\python.exe" snipe.py --minutes 60 --ats-hours 24 --max-applicants 100 --loop --interval 1800

# 4. Web Dashboard UI + Auto-Scheduler (Runs on http://localhost:5000)
& ".\remote-job-watcher\.venv\Scripts\python.exe" dashboard.py

# 5. Run Full Automated Test Suite (76 Unit Tests)
& ".\remote-job-watcher\.venv\Scripts\python.exe" -m pytest
```

---

## 7. Dashboard Manual Sync Presets

- The manual dashboard buttons execute `snipe.py --tier fast` with selected 60-minute and 120-minute windows.
- LinkedIn, Indeed and Naukri use the selected window. Greenhouse, Lever and Ashby retain the 24-hour ATS lookback because the documented baseline found no Stage-2 ATS survivors with a strict 60-minute ATS cutoff.
- The first preset uses a strict applicant cap of fewer than 30; the second uses fewer than 100 applicants. These are two alternative sync presets, not a result-count truncation.
- The two presets share unified state and deduplication to avoid re-announcing jobs when the broader 2-hour preset runs after the 1-hour preset.
- LinkedIn guest pagination/detail caps were raised from 3 pages / 15 descriptions to 8 pages / 30 descriptions. The adapter now prefers LinkedIn's relative age label over its date-only attribute; date-only timestamps are not accepted for 60m/120m presets. The randomized per-detail delay is retained to reduce burst traffic.
- `company_boards.json` is deliberately git-ignored; the tracked example contains placeholders only. Greenhouse, Lever and Ashby return no jobs when this local file has no board IDs. Their adapters and dashboard now log/mark that state as not configured rather than a source failure.
- Search result volume is still bounded by provider APIs, query breadth, page caps and rate limits; the dashboard surfaces source counts and failures rather than promising parity with LinkedIn's signed-in Jobs UI.

## 8. Phase 2 Improvement Backlog

1. **Company Board Expansion:**
   - Expand `remote-job-watcher/config/company_boards.json` to 50+ curated high-hiring tech companies across Greenhouse, Lever, and Ashby in India and remote.
2. **Naukri Cloudflare Resilience:**
   - Implement TLS fingerprint spoofing (e.g. `curl_cffi` / `cloudscraper`) to bypass automated 406 reCAPTCHA challenges on Naukri.
3. **One-Click Application Preparation:**
   - Auto-generate tailored cover letter snippets and resume bullet highlights for matches with score > 70.
4. **Scheduled Windows Background Task:**
   - Provide a PowerShell script to register `snipe.py` in Windows Task Scheduler for headless background polling.
