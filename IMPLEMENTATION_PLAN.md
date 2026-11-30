# Job Watcher & Sniper — Implementation Plan & System Architecture

**Single Source of Truth**  
Last Updated: November 29, 2026  
Status: **Production / Active**

---

## 1. Executive Overview

The **Job Watcher & Sniper** repository is an ultra-fresh link discovery and sniping pipeline designed to capture **0–2 Years of Experience (YoE)** full-time software engineering roles published within **< 1–2 hours** with **< 100 applicants** with **zero paid API keys or third-party LLM costs**.

The architecture uses one all-source, two-stage freshness scanner with unified cross-board state management and instant multi-channel alerting. Every enabled, registered adapter is checked on each manual run; a single strict 60-minute or 120-minute cutoff is applied after retrieval.

---

## 2. Target Candidate Profile & Rules

The filtering engine enforces strict candidate preferences across all scrapers, consolidated reports, and web views:

### A. Candidate Profile
- **Candidate Name:** Loka Surya Prakash
- **Target Roles:** Software Engineer, Full Stack Developer, Backend Developer, Frontend Developer, Python Developer, FastAPI Developer, Forward Deployed Engineer (FDE), AI/ML Engineer, Machine Learning Engineer, Applied AI Engineer.
- **Experience Cap:** Strictly **0 to 2 Years** (`MAX_EXPERIENCE_YEARS = 2`). Any job requiring 3+, 4+, 5+ years or senior/staff/lead titles is rejected.
- **Core Skills (Included):**
  - **Languages & Frameworks:** Python, FastAPI, Flask, React, Next.js, Node.js, Express, TypeScript, JavaScript, C++.
  - **Data & Storage:** SQL, PostgreSQL, MongoDB, Redis.
  - **AI & Systems:** Forward Deployed, AI/ML, Machine Learning, Deep Learning, RAG, Agentic AI, LLM orchestration, Computer Vision, OCR, YOLO, SAHI, Distributed Systems, WebSockets, ZeroMQ.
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

### D. Non-Engineering & Non-Tech Role Blocklist (`NON_TECH_TITLES`)
Any role belonging to non-engineering business functions is 100% rejected in Stage 1 before network requests or detail parsing:
- **Blocklist:** `"sales"`, `"account executive"`, `"customer support"`, `"support specialist"`, `"recruiter"`, `"talent acquisition"`, `"marketing"`, `"business development"`, `"human resources"`, `"finance"`, `"legal"`, `"operations manager"`.
- Prevents customer support, renewal sales, or recruitment roles from slipping through ATS feeds (e.g. Coinbase, Rubrik).

---

## 3. Complete Source & Adapter Inventory

Sources are categorized by publication velocity and freshness windows:

| Scan Status | Source / Adapter | Target Roles / Hubs | Scraping Mechanism | Retrieval / Freshness Window | Status |
|---|---|---|---|---|---|
| **Active** | `linkedin` | India tech hubs & Global | Public guest HTML API; newest-first, paginated, relative-age parsing | High-velocity: `--minutes` (60m / 240m) | **Active; guest endpoint can rate-limit** |
| **Active** | `indeed` | India & Remote | JobSpy Indeed adapter (`country_indeed="India"`) | High-velocity: `--minutes` + same-day date-only pass | **Active; real-time India listings** |
| **Active** | `himalayas` | Global Remote | Public JSON API, paginated | High-velocity: `--minutes` (60m / 240m) | **Active; paginates up to 10 pages** |
| **Active** | `greenhouse` | 11 Curated tech companies hiring in India | Public Board API (`content=true`) | ATS & Startups: 168h (7 days) | **Active; Groww, Rubrik, Databricks, etc.** |
| **Active** | `lever` | 8 Curated tech companies | Public Postings API | ATS & Startups: 168h (7 days) | **Active; Cred, Zeta, Palantir, etc.** |
| **Active** | `ashby` | 12 Modern tech startups | Public Job Board API | ATS & Startups: 168h (7 days) | **Active; Linear, Notion, Perplexity, Atlan, etc.** |
| **Active** | `yc` | YC Startups | Work at a Startup public listing pages | ATS & Startups: 168h (7 days) | **Active; Inertia data-page parsing** |
| **Active** | `hn` | Hacker News hiring thread | Algolia API; paginated current “Who is hiring?” thread | Monthly thread window: 720h (30 days) | **Active; 47+ verified matches** |
| **Active** | `remoteok` | Global Remote | Public JSON API | 168h (7 days) | **Active; dev tag filtered** |
| **Disabled** | `naukri` | India Tech Hubs | JobSpy Naukri adapter | - | **Disabled by default (Cloudflare 406 reCAPTCHA)** |
| **Disabled** | `wwr` | Global Remote | Engineering category RSS feeds | - | **Disabled by default (infrequent 0-2 YoE India roles)** |
| **Disabled** | `remotive` | Global Remote | Public JSON API | - | **Disabled by default (delayed feed cadence)** |
| **Disabled** | `jobicy` | Global Remote | Public JSON API | - | **Disabled by default (low volume / US-only)** |
| **Disabled** | `glassdoor` | - | `jobspy/glassdoor` — Returns HTTP 400 location errors outside US | - | **Disabled** |
| **Disabled** | `google` | - | `jobspy/google` — Google SERP callback format changed | - | **Disabled** |
| **Disabled** | `ziprecruiter` | - | `jobspy/ziprecruiter` — US-only phone/region gating | - | **Disabled** |

---

## 4. Architecture & Pipeline Design

```mermaid
flowchart TD
    subgraph Sourcing ["1. Sourcing Layer"]
        ALL["All enabled sources: LinkedIn, Naukri, Indeed, Greenhouse, Lever, Ashby, Himalayas, RemoteOK, Remotive, WWR, Jobicy, YC, HN"]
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
        A_Check{"Selected Applicant Cap"} -- ">= cap when count is known" --> Drop2["Drop: Applicants"]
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

    ALL --> Stage1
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
   - Rejects postings at or above the selected cap when a numeric applicant count is available; unknown counts are marked unverified.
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

### Live Multi-Source Verification (`snipe.py --minutes 240 --ats-hours 168 --max-applicants 100`)
- **Total Raw Jobs Fetched:** **5,823**
- **Stage 1 Survivors:** **2,093**
- **Stage 2 Survivors:** **124**
- **Brand New Matches:** **57** (Across Hacker News, Greenhouse, Ashby, Indeed, and LinkedIn)

#### Per-Source Breakdown:
| Source | Fetched | After Stage 1 | After Stage 2 | Brand New | Key Matches / Status |
|---|---:|---:|---:|---:|---|
| **Hacker News (`hn`)** | 235 | 167 | **47** | **47** | Evaboot (*Agentic Python Engineer*), Juro (*AI Engineer - Agentic team*), Distru (*AI Product Engineer*), Helmsted (*Founding AI Engineer*), SadServers (*Software Engineer*), Better Stack (*Full-stack Engineer*) |
| **Greenhouse** | 3,515 | 969 | **6** | **6** | Databricks (*Software Engineer - Infrastructure*, 1d ago), Slice (*Software Developer - DevEx*, 3d ago), Canonical (*Site Reliability / Gitops Engineer*, 3d ago), Rubrik (*Sales Specialist*, 2d ago), Coinbase (*Customer Support ll*, 4d ago) |
| **Ashby** | 1,002 | 388 | **1** | **1** | Atlan (*AI Native Builder - Frontend*, 4d ago) |
| **LinkedIn** | 80 | 35 | **34** | 0 *(34 deduplicated)* | Alliance Recruitment (*Forward Deployed Engineer*), PwC (*Full Stack Dev*), Seismic (*Software Engineer I*), Junior AI & Automation Engineer |
| **Indeed** | 114 | 64 | **29** | **3** | UNISON Group (*AI/ML Engineer - Azure Databricks*), Quest Global (*Machine Learning Engineer: LLM*), Violet Infosystems (*AI Developer*), Next.js Developer, Python Developer |
| **Himalayas** | 195 | 126 | **7** | 0 *(7 deduplicated)* | Mercor (*AI Developer - Fully Remote*, 52m ago), Rise Data Labs (*AI Training Specialist*, 57m ago) |
| **RemoteOK** | 98 | 24 | 0 | 0 | 21 dropped on 7d freshness; 3 dropped on location lockouts |
| **YC** | 22 | 15 | 0 | 0 | 14 dropped on 7d freshness; 1 low score |
| **Lever** | 562 | 305 | 0 | 0 | 303 dropped on 7d freshness; 2 dropped on location |
| **Naukri / WWR / Remotive / Jobicy** | 0 | 0 | 0 | 0 | **Disabled by default** (Skipped cleanly with 0 network calls or log noise) |

#### Stage 2 Drop Reason Telemetry:
- **Freshness:** 1,518 dropped (roles posted beyond their respective per-source windows)
- **Location:** 358 dropped (explicit US-only / Europe-only lockouts on remote & ATS boards)
- **Experience:** 54 dropped (regex accurately rejected 3+ / 4+ / 5+ YoE requirements)
- **Skills:** 5 dropped (hard-excluded stacks like .NET, C#, PHP, Angular)
- **Applicants:** 0 dropped (all survivors under 100 applicants)
- **Score:** 34 dropped (below relevance threshold)

---

## 6. Execution Commands & Quick Reference

```powershell
# 1. Every enabled source, last 60 minutes, applicant cap 30 where known
& ".\\remote-job-watcher\\.venv\\Scripts\\python.exe" snipe.py --minutes 60 --max-applicants 30 --tier all

# 2. Every enabled source, last 120 minutes, applicant cap 100 where known
& ".\\remote-job-watcher\\.venv\\Scripts\\python.exe" snipe.py --minutes 120 --max-applicants 100 --tier all

# 3. Continuous all-source 60-minute polling (press Ctrl+C to stop)
& ".\\remote-job-watcher\\.venv\\Scripts\\python.exe" snipe.py --minutes 60 --max-applicants 30 --tier all --loop --interval 1800

# 4. Web dashboard UI + separate 24h scheduled archive refresh
& ".\\remote-job-watcher\\.venv\\Scripts\\python.exe" dashboard.py

# 5. Run the repository test suite
& ".\\remote-job-watcher\\.venv\\Scripts\\python.exe" -m pytest
```

## 7. Unified All-Source 1h / 2h Delivery Plan (Single Source of Truth)

**Goal:** Remove the Fast/Slow distinction from manual discovery. Every enabled, registered source is queried on every manual 1h or 2h run. The same strict publication-age window and the same applicant threshold apply to every source. A provider may return zero results because it has no new postings or has a technical access limitation; do not relax the age window to make the count look better.

### 7.1 Manual sync contract

| Preset | Publication age | Applicant cap | Sources |
|---|---:|---:|---|
| Ultra-fresh | 60 minutes | fewer than 30 where count is available | Every enabled, registered adapter |
| Recent | 120 minutes | fewer than 100 where count is available | Every enabled, registered adapter |

- The backend must pass `--minutes 60/120`, `--max-applicants 30/100`, and `--tier all`.
- Company ATS boards do **not** get a hidden 24-hour exception. Their posts outside the requested window are dropped with a Freshness reason.
- No fast/slow source grouping or `TIER=fast/slow` environment switch remains. A legacy `TIER` value is ignored; only the enabled-source configuration controls which adapters are queried.
- Unknown publication timestamps are never treated as verified fresh. They are surfaced as `unknown_date` telemetry and excluded from strict 1h/2h results.
- Unknown applicant counts are allowed through discovery so that good postings from sources without applicant data are not lost; they must be displayed as `Unknown / unverified`, never represented as below the threshold. A strict verified-applicant-only toggle can be added later without changing the core fetch.
- Deduplication uses the same persistent state across both buttons; changing from 1h to 2h must not create duplicate alerts.

### 7.2 Source-by-source implementation and completion criteria

| Source | Retrieval plan for both presets | Known limitation / correct zero-result interpretation | Done when |
|---|---|---|---|
| LinkedIn | Guest job search; preserve relative-age labels; sort newest-first; paginate within conservative limits; hydrate details only for Stage-1 survivors | Guest endpoint is not the signed-in Jobs UI, and may rate-limit (429/999); page caps limit coverage | 60m/120m parsed timestamps are honoured, page/detail limits and failures appear in telemetry |
| Indeed | JobSpy search terms with coarse `hours_old` retrieval, then exact local minute filter | JobSpy accepts whole-hour freshness, so local minute filtering is authoritative; no results may simply mean none in window | Exact local 60m/120m gate has tests; no older result leaks through |
| Naukri | JobSpy India search terms; exact local minute filter | Cloudflare 406/reCAPTCHA can block automation; do not bypass interactive security challenges | Failure reason is visible, adapter does not block other sources |
| Greenhouse | Every configured public board token; parse `updated_at`; exact 60m/120m filter | ATS listings are not necessarily published every hour; no 24h fallback is allowed | Board list is configured, date-aware filter and board-level errors are visible |
| Lever | Every configured public site; parse `createdAt`; exact 60m/120m filter | Sparse updates; no 24h fallback | Same as above |
| Ashby | Every configured public board slug; parse posting creation timestamp; exact 60m/120m filter | Requires local board slug configuration | Board list is configured, date-aware filter and board-level errors are visible |
| Hacker News | Find the current “Who is hiring?” thread, paginate Algolia comments, parse each top-level comment and use `created_at_i` | Threads are monthly; only comments posted in the current thread within 60m/120m qualify. Page through all relevant comments instead of stopping at the first 200 | Pagination, parent-id filtering, timestamp filtering and no-duplicate tests pass |
| Y Combinator | Fetch all configured public Work at a Startup role pages; use `createdAt` | Some listings may omit creation dates or the page data shape can change | Date quality and page failure telemetry are shown; unknown-date posts excluded from strict presets |
| Remote OK | Public JSON API; use source `date/epoch` | Provider may have no posting in the last two hours; never widen the window to 24h/7d | Exact minute filtering tested; empty is a valid outcome |
| Remotive | Public API; use `publication_date` | API may impose publication delay and cap result count; an older newest post correctly yields zero | Exact minute filtering tested; provider delay/cap disclosed |
| Himalayas | Paginate public jobs API; use source publication timestamp | API page size/order may limit how far back a scan reaches | Pagination de-duplicates URLs and exact freshness filter is tested |
| Jobicy | Query supported API categories/geos; use `pubDate` | Public API result limits and location filters can reduce coverage | Exact freshness gate; per-query errors and count telemetry |
| We Work Remotely | Poll all engineering RSS categories; use RFC822 `pubDate` | RSS is only as timely as the publisher feed | Parse timestamps and exact freshness gate; one feed failure does not kill others |

### 7.3 Common ingestion and filtering contract

1. Source adapters return normalized jobs with `source`, `external_id`, canonical `url`, `title`, `company`, `location`, `posted_at`, `posted_at_display`, `applicants`, `applicants_display`, `description`, `tags`, and `date_status`.
2. Retrieval optimizations may use source-native coarse windows, but **the local minute-precision freshness evaluator is authoritative for every source**.
3. Freshness buckets: `fresh`, `old`, `unknown`. Only `fresh` passes a strict 1h/2h preset. Date-only and absent timestamps are unknown for these presets.
4. Stage 1 title filters reject internships, senior titles and excluded technologies before expensive detail work.
5. Stage 2 verifies exact age, location eligibility, experience, excluded skills, applicant cap when known, resume match and score.
6. Applicant counts are source-specific. Preserve the numeric count if known; otherwise preserve the explicit unknown state.
7. Use one persistent state store for all sources. Keep provider publication time distinct from `first_seen_at`.
8. Report per source: enabled/configured state, query started, raw fetched, known/fresh/old/unknown timestamp counts, after Stage 1, after Stage 2, applicant-known/unverified/rejected counts, new, previously seen, failed, and failure reason.

### 7.4 Dashboard / operations

- Button 1 starts a 60-minute all-source scan with applicant threshold 30.
- Button 2 starts a 120-minute all-source scan with applicant threshold 100.
- Both buttons are disabled while a run is active; mode, cutoff, and cap are included in the API response and sync status.
- Scheduler remains a separate 24-hour archival refresh. It must not be confused with a manual sniper run.
- Source-level UI must distinguish `disabled`, `not_configured`, `querying`, `success`, `zero_results`, `failed`, and `unknown_data`.
- Store a run identifier and started/finished timestamps; keep bounded logs and last-run counters.
- Never mark a source as complete just because the whole process exited 0; parse actual per-source results/errors.

### 7.5 Test and CI gates

- Unit tests for every adapter's timestamp parsing and missing/invalid timestamps.
- HN pagination tests: multiple pages, same-thread comments only, duplicate IDs, cutoff boundary and stopping when pages are exhausted.
- Cross-source parametrized freshness tests at 59/60/61 minutes and 119/120/121 minutes.
- Applicant boundary tests at cap-1, cap and cap+1; unknown applicant count remains explicitly unverified.
- Tests for one source failing while every other source continues.
- Dashboard API tests for both modes, invalid modes, no overlapping runs, and all enabled sources passed to the worker.
- End-to-end mocked sync verifies the frontend mode -> API -> CLI -> adapter -> filter -> state -> consolidated view.
- Added `.github/workflows/tests.yml` to run Python compilation and the full pytest suite for pushes and pull requests. A green check is required before declaring Done.
- Run all tests in the repository's pinned Python environment before declaring completion.

### 7.6 Definition of Done

The implementation is **DONE** only when:
- [x] Both dashboard buttons query every enabled/registered adapter.
- [x] Every source uses exactly the selected 60m/120m publication-age cutoff; no hidden slow tier or ATS grace period remains.
- [x] HN paginates the active hiring thread and produces timestamp-accurate top-level posts.
- [x] Available source dates and applicant counts are preserved; unknown fields are not represented as verified.
- [ ] Every adapter has parsing, freshness and failure-isolation tests.
- [ ] Per-source telemetry clearly explains why results were absent or dropped.
- [ ] The all-source dashboard flow is covered by integration tests.
- [ ] CI passes and a real manual 1h and 2h run has been observed.
- [ ] Company ATS configuration exists for the intended companies; inaccessible sources are marked as such rather than silently counted as zero.
- [x] PR is merged and main branch deployment/run instructions match the implemented behavior.

**Not a completion condition:** forcing every platform to return jobs in every scan. If a source has no jobs with publication times inside the requested window, the correct result is zero. If a provider blocks or delays public retrieval, record the limitation; do not falsify freshness.

---

## 8. Phase 2 Improvement Backlog

1. **Company Board Expansion:**
   - Expand `remote-job-watcher/config/company_boards.json` to 50+ curated high-hiring tech companies across Greenhouse, Lever, and Ashby in India and remote.
2. **Naukri Cloudflare Resilience:**
   - Implement TLS fingerprint spoofing (e.g. `curl_cffi` / `cloudscraper`) to bypass automated 406 reCAPTCHA challenges on Naukri.
3. **One-Click Application Preparation:**
   - Auto-generate tailored cover letter snippets and resume bullet highlights for matches with score > 70.
4. **Scheduled Windows Background Task:**
   - Provide a PowerShell script to register `snipe.py` in Windows Task Scheduler for headless background polling.
