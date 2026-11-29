<img src="https://github.com/cullenwatson/JobSpy/assets/78247585/ae185b7e-e444-4712-8bb9-fa97f53e896b" width="400">

> 📘 **Architecture & Implementation Plan:** For system architecture, target candidate profile rules (0–2 YoE, no internships), complete adapter inventory, and sniping workflows, refer to [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) and the operational [RUNBOOK.md](RUNBOOK.md).

**JobSpy & Job Sniper Suite** is a high-velocity job discovery and sniping system with deterministic two-stage filtering, unified cross-board deduplication, and instant alerting.

## Features

- Scrapes job postings from **LinkedIn**, **Indeed**, **Glassdoor**, **Google**, **ZipRecruiter**, & other job boards concurrently
- Aggregates the job postings in a dataframe
- Proxies support to bypass blocking

![jobspy](https://github.com/cullenwatson/JobSpy/assets/78247585/ec7ef355-05f6-4fd3-8161-a817e31c5c57)

### Installation

```
pip install -U python-jobspy
```

_Python version >= [3.10](https://www.python.org/downloads/release/python-3100/) required_

### Usage

```python
import csv
from jobspy import scrape_jobs

jobs = scrape_jobs(
    site_name=["indeed", "linkedin", "zip_recruiter", "google"], # "glassdoor", "bayt", "naukri", "bdjobs"
    search_term="software engineer",
    google_search_term="software engineer jobs near San Francisco, CA since yesterday",
    location="San Francisco, CA",
    results_wanted=20,
    hours_old=72,
    country_indeed='USA',
    
    # linkedin_fetch_description=True # gets more info such as description, direct job url (slower)
    # proxies=["208.195.175.46:65095", "208.195.175.45:65095", "localhost"],
)
print(f"Found {len(jobs)} jobs")
print(jobs.head())
jobs.to_csv("jobs.csv", quoting=csv.QUOTE_NONNUMERIC, escapechar="\\", index=False) # to_excel
```

### Output

```
SITE           TITLE                             COMPANY           CITY          STATE  JOB_TYPE  INTERVAL  MIN_AMOUNT  MAX_AMOUNT  JOB_URL                                            DESCRIPTION
indeed         Software Engineer                 AMERICAN SYSTEMS  Arlington     VA     None      yearly    200000      150000      https://www.indeed.com/viewjob?jk=5e409e577046...  THIS POSITION COMES WITH A 10K SIGNING BONUS!...
indeed         Senior Software Engineer          TherapyNotes.com  Philadelphia  PA     fulltime  yearly    135000      110000      https://www.indeed.com/viewjob?jk=da39574a40cb...  About Us TherapyNotes is the national leader i...
linkedin       Software Engineer - Early Career  Lockheed Martin   Sunnyvale     CA     fulltime  yearly    None        None        https://www.linkedin.com/jobs/view/3693012711      Description:By bringing together people that u...
linkedin       Full-Stack Software Engineer      Rain              New York      NY     fulltime  yearly    None        None        https://www.linkedin.com/jobs/view/3696158877      Rain’s mission is to create the fastest and ea...
zip_recruiter Software Engineer - New Grad       ZipRecruiter      Santa Monica  CA     fulltime  yearly    130000      150000      https://www.ziprecruiter.com/jobs/ziprecruiter...  We offer a hybrid work environment. Most US-ba...
zip_recruiter Software Developer                 TEKsystems        Phoenix       AZ     fulltime  hourly    65          75          https://www.ziprecruiter.com/jobs/teksystems-0...  Top Skills' Details• 6 years of Java developme...

```

### Parameters for `scrape_jobs()`

```plaintext
Optional
├── site_name (list|str): 
|    linkedin, zip_recruiter, indeed, glassdoor, google, bayt, bdjobs
|    (default is all)
│
├── search_term (str)
|
├── google_search_term (str)
|     search term for google jobs. This is the only param for filtering google jobs.
│
├── location (str)
│
├── distance (int): 
|    in miles, default 50
│
├── job_type (str): 
|    fulltime, parttime, internship, contract
│
├── proxies (list): 
|    in format ['user:pass@host:port', 'localhost']
|    each job board scraper will round robin through the proxies
|
├── is_remote (bool)
│
├── results_wanted (int): 
|    number of job results to retrieve for each site specified in 'site_name'
│
├── easy_apply (bool): 
|    filters for jobs that are hosted on the job board site (LinkedIn easy apply filter no longer works)
|
├── user_agent (str): 
|    override the default user agent which may be outdated
│
├── description_format (str): 
|    markdown, html (Format type of the job descriptions. Default is markdown.)
│
├── offset (int): 
|    starts the search from an offset (e.g. 25 will start the search from the 25th result)
│
├── hours_old (int): 
|    filters jobs by the number of hours since the job was posted 
|    (ZipRecruiter and Glassdoor round up to next day.)
│
├── verbose (int) {0, 1, 2}: 
|    Controls the verbosity of the runtime printouts 
|    (0 prints only errors, 1 is errors+warnings, 2 is all logs. Default is 2.)

├── linkedin_fetch_description (bool): 
|    fetches full description and direct job url for LinkedIn (Increases requests by O(n))
│
├── linkedin_company_ids (list[int]): 
|    searches for linkedin jobs with specific company ids
|
├── country_indeed (str): 
|    filters the country on Indeed & Glassdoor (see below for correct spelling)
|
├── enforce_annual_salary (bool): 
|    converts wages to annual salary
|
├── ca_cert (str)
|    path to CA Certificate file for proxies
```

```
├── Indeed limitations:
|    Only one from this list can be used in a search:
|    - hours_old
|    - job_type & is_remote
|    - easy_apply
│
└── LinkedIn limitations:
|    Only one from this list can be used in a search:
|    - hours_old
|    - easy_apply
```

## Supported Countries for Job Searching

### **LinkedIn**

LinkedIn searches globally & uses only the `location` parameter. 

### **ZipRecruiter**

ZipRecruiter searches for jobs in **US/Canada** & uses only the `location` parameter.

### **Indeed / Glassdoor**

Indeed & Glassdoor supports most countries, but the `country_indeed` parameter is required. Additionally, use the `location`
parameter to narrow down the location, e.g. city & state if necessary. 

You can specify the following countries when searching on Indeed (use the exact name, * indicates support for Glassdoor):

|                      |              |            |                |
|----------------------|--------------|------------|----------------|
| Argentina            | Australia*   | Austria*   | Bahrain        |
| Belgium*             | Brazil*      | Canada*    | Chile          |
| China                | Colombia     | Costa Rica | Czech Republic |
| Denmark              | Ecuador      | Egypt      | Finland        |
| France*              | Germany*     | Greece     | Hong Kong*     |
| Hungary              | India*       | Indonesia  | Ireland*       |
| Israel               | Italy*       | Japan      | Kuwait         |
| Luxembourg           | Malaysia     | Mexico*    | Morocco        |
| Netherlands*         | New Zealand* | Nigeria    | Norway         |
| Oman                 | Pakistan     | Panama     | Peru           |
| Philippines          | Poland       | Portugal   | Qatar          |
| Romania              | Saudi Arabia | Singapore* | South Africa   |
| South Korea          | Spain*       | Sweden     | Switzerland*   |
| Taiwan               | Thailand     | Turkey     | Ukraine        |
| United Arab Emirates | UK*          | USA*       | Uruguay        |
| Venezuela            | Vietnam*     |            |                |

### **Bayt**

Bayt only uses the search_term parameter currently and searches internationally



## Notes
* Indeed is the best scraper currently with no rate limiting.  
* All the job board endpoints are capped at around 1000 jobs on a given search.  
* LinkedIn is the most restrictive and usually rate limits around the 10th page with one ip. Proxies are a must basically.

## Frequently Asked Questions

---
**Q: Why is Indeed giving unrelated roles?**  
**A:** Indeed searches the description too.

- use - to remove words
- "" for exact match

Example of a good Indeed query

```py
search_term='"engineering intern" software summer (java OR python OR c++) 2025 -tax -marketing'
```

This searches the description/title and must include software, summer, 2025, one of the languages, engineering intern exactly, no tax, no marketing.

---

**Q: No results when using "google"?**  
**A:** You have to use super specific syntax. Search for google jobs on your browser and then whatever pops up in the google jobs search box after applying some filters is what you need to copy & paste into the google_search_term. 

---

**Q: Received a response code 429?**  
**A:** This indicates that you have been blocked by the job board site for sending too many requests. All of the job board sites are aggressive with blocking. We recommend:

- Wait some time between scrapes (site-dependent).
- Try using the proxies param to change your IP address.

---

### JobPost Schema

```plaintext
JobPost
├── title
├── company
├── company_url
├── job_url
├── location
│   ├── country
│   ├── city
│   ├── state
├── is_remote
├── description
├── job_type: fulltime, parttime, internship, contract
├── job_function
│   ├── interval: yearly, monthly, weekly, daily, hourly
│   ├── min_amount
│   ├── max_amount
│   ├── currency
│   └── salary_source: direct_data, description (parsed from posting)
├── date_posted
└── emails

Linkedin specific
└── job_level

Linkedin & Indeed specific
└── company_industry

Indeed specific
├── company_country
├── company_addresses
├── company_employees_label
├── company_revenue_label
├── company_description
└── company_logo

Naukri specific
├── skills
├── experience_range
├── company_rating
├── company_reviews_count
├── vacancy_count
└── work_from_home_type
```

---

## 🔄 Architectural Comparison: Job_watcher vs. DevelopIQ-ai/jobs_db

This repository (`Prakash9019/Job_watcher`) and [`DevelopIQ-ai/jobs_db`](https://github.com/DevelopIQ-ai/jobs_db) both tackle automated job scraping, but they are built for different operational goals and architectures.

### High-Level Summary: Which is Better?

- **For Individual Job Seekers & Candidate Automation → `Job_watcher` is superior:**
  - Aggregates **11+ platforms** (LinkedIn, Indeed, Glassdoor, Google Jobs, Naukri, ZipRecruiter, YC, RemoteOK, Remotive, etc.).
  - Includes **resume matching & candidate relevance scoring** (`matcher.py`), filtering out out-of-reach seniority or mismatched tech stacks.
  - Features a **live background watcher daemon** (`watcher.py` & `remote-job-watcher/job_watcher.py`) with instant desktop alerts for newly posted jobs.
- **For Data Engineering, B2B Datasets & Central Database Warehousing → `jobs_db` is superior:**
  - Built as an enterprise data pipeline producing canonical, verified datasets loaded directly into **Supabase PostgreSQL** (`ds_hiring_cafe`, ~178k jobs).
  - Enforces strict data contracts (`DATA-RULES.md`) and pre-ingestion validation gates (`validator/validate-scraper-output.ts`).
  - Uses deterministic primary keys (`source:entity:hash`) and idempotent upsert batching.

---

### Side-by-Side Comparison Matrix

| Feature / Dimension | `Job_watcher` (This Repo) | `DevelopIQ-ai/jobs_db` |
| :--- | :--- | :--- |
| **Primary Language** | **Python** (3.10+) | **TypeScript / Node.js** |
| **Core Philosophy** | Personal job hunting assistant & multi-board aggregator | Data warehouse ETL pipeline & AI agent scraping monorepo |
| **Supported Sources** | **11+ Sources**: LinkedIn, Indeed, Glassdoor, Google Jobs, Naukri, ZipRecruiter, Bayt, Bdjobs, YC, RemoteOK, Remotive, Himalayas, WWR, HN, Greenhouse, Lever | **1 Source**: hiring.cafe (`ds_hiring_cafe`) |
| **Anti-Bot Bypass** | Fast HTTP impersonation via `tls-client`, header rotation, proxies | Playwright headless/xvfb browser with Next.js SSR data extraction (`__NEXT_DATA__`) to avoid Cloudflare |
| **Candidate Resume Matching** | ✅ **Yes**: Built-in resume parsing, relevance scoring, and experience filtering (`jobspy/matcher.py`) | ❌ **No**: Pure data ingestion without candidate context |
| **Alerts & Notifications** | ✅ **Yes**: Real-time desktop notifications and new job logs | ❌ **No**: Batch pipeline intended for database storage |
| **Storage Destination** | Local Pandas DataFrames, CSV, JSON, JSONL | Cloud PostgreSQL / **Supabase** via batch upserts (batches of 500) |
| **Data Contract & Validation** | Dataclass / Pydantic schema validation | Strict formal specification (`DATA-RULES.md`) + automated gatekeeper scripts |
| **Deduplication Strategy** | In-memory + JSON state files (`seen_jobs.json`) tracking job IDs & URLs | Deterministic hashing (`collapse_key` / composite IDs) with SQL upsert conflict resolution |
| **Execution Model** | Continuous polling daemon or CLI tool | Sweeps orchestrated by bash watchdogs / AI agents (`AGENTS.md`) |

---

### Key Architectural Differences

1. **Extraction Architecture (HTTP vs. SSR Hydration):**
   - `Job_watcher` uses fast HTTP requests with TLS fingerprinting (`tls-client`) to query public APIs and web endpoints across many boards simultaneously.
   - `jobs_db` uses Playwright to load hiring.cafe pages and directly extracts pre-rendered JSON from `__NEXT_DATA__.props.pageProps.ssrHits`, sidestepping Cloudflare challenges on datacenter IPs.

2. **Deduplication & State Management:**
   - `Job_watcher` tracks seen jobs locally using JSON state stores (`seen_jobs.json`, `seen_remote_job_urls.json`) to determine what is new for notification.
   - `jobs_db` generates deterministic hash keys across company and job metadata, enabling idempotent upserts directly into Supabase without duplicating rows.

3. **Data Quality & Validation Gates:**
   - `jobs_db` features an isolated validator step (`npx tsx validator/validate-scraper-output.ts`) that verifies JSONL output against strict contract rules before any database ingestion is permitted.

---

### Recommended Enhancements Inspired by `jobs_db`

To incorporate the strongest data engineering patterns from `jobs_db` into `Job_watcher`:

1. **Deterministic Hashing:** Adopt a deterministic hashing function (e.g. `hashlib.sha256(f"{source}:{company}:{title}".encode()).hexdigest()`) to make job keys resilient across scraping runs.
2. **Database Ingestion Option:** Add an optional Supabase / SQLite / PostgreSQL loader to store matched jobs in a persistent, queryable database in addition to CSV/JSON.
3. **SSR Extraction for Protected Sites:** For job boards protected by aggressive Cloudflare challenges (like hiring.cafe), adopt the Next.js `__NEXT_DATA__` SSR extraction technique.
