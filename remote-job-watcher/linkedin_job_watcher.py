"""
LinkedIn Job Watcher
---------------------
Polls LinkedIn's public "guest" job search endpoint for postings matching
your role preferences across Hyderabad, Bengaluru, Chennai, and Kerala.
Filters for <= 2 years of experience (using Gemini AI or smart regex),
sorts by most recently posted, and outputs clickable direct apply links.

SETUP:
    pip install requests plyer

USAGE:
    1. Continuous Scanner (checks every 5 mins in background with notifications):
       python linkedin_job_watcher.py

    2. One-Time Catchup Scan (scans past 24h, lists all jobs with links, and exits):
       python linkedin_job_watcher.py --once

OPTIONS:
    --once         Run a single scan for past 24h/48h jobs and exit (no continuous loop)
    --reset-seen   Clear seen jobs history to review all postings from scratch
"""

import sys
import re
import random
import requests
import time
import json
import os
import html as html_lib
from datetime import datetime

# ----------------- CONFIGURATION -----------------

# 1. RUN MODE: Continuous Scanner vs 1-Time Catchup
# Set to True to do a 1-time scan and stop, or False for continuous background polling
RUN_ONCE = False

# 2. TARGET LOCATIONS
# The watcher scans each of these regions on LinkedIn:
LOCATIONS = [
    "Hyderabad, Telangana, India",
    "Bengaluru, Karnataka, India",
    "Chennai, Tamil Nadu, India",
    "Kerala, India",
]

# Number of pages to fetch per location (LinkedIn returns ~10-25 jobs per page)
PAGES_PER_LOCATION = 2

# Target roles (Full Stack / Frontend / Backend / React / Node / Python / AI / FDE)
KEYWORDS = (
    '"Full Stack Developer" OR "Software Development Engineer" OR '
    '"Software Engineer" OR "Frontend Developer" OR "Backend Developer" OR '
    '"React Developer" OR "React Native Developer" OR "Node.js Developer" OR '
    '"Python Developer" OR "FastAPI Developer" OR "AI Engineer" OR '
    '"Forward Deployed Engineer" OR "Machine Learning Engineer" OR "AI/ML Engineer"'
)

EXPERIENCE_LEVEL = "2,3"     # 2=Entry level, 3=Associate (excludes fresher-only/internship roles)

# 3. FRESHNESS & SORTING (Sorted by Most Recent)
# -------------------------------------------------------------
# Change this value depending on your needs:
#   "3600"   -> Past 1 hour (ultra-fresh)
#   "7200"   -> Past 2 hours
#   "14400"  -> Past 4 hours
#   "86400"  -> Past 24 hours (1 day)
TIME_POSTED_RANGE = "1200"

# Sort parameter: "DD" = Date Descending (Newest / Most recent posts first)
#                 "R"  = Most relevant
SORT_BY = "DD"

# 4. EXPERIENCE & APPLICANT FILTERING
# -------------------------------------------------------------
MAX_EXPERIENCE_YEARS = 2     # Reject jobs requiring > 2 years of experience (candidate has 0-2 yrs)
MAX_APPLICANTS = 100         # Reject postings with > 100 applications

# 5. GEMINI AI INTEGRATION (For analyzing Job Descriptions)
# -------------------------------------------------------------
# Paste your Gemini API key here, or set GEMINI_API_KEY in your environment / .env file.
# If empty, the script automatically falls back to advanced Regex parsing.
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = "gemini-1.5-flash"  # Fast, accurate, free-tier friendly

# Skip jobs whose title indicates senior levels OR excluded technologies
TITLE_EXCLUDE_KEYWORDS = [
    # Seniority exclusions (0-2 years candidate)
    "senior", "sr.", "sr ", "lead", "principal", "manager", "architect",
    "staff", " ii", " iii", " iv", " 2", " 3", "3+", "4+", "5+", "6+", "7+", "8+",
    "sde 2", "sde ii", "sde-2", "sde-ii", "sde 3", "sde iii",
    "software engineer 2", "software engineer ii",
    "tech lead", "team lead", "director", "head of",
    # Zero Internship Policy
    "intern", "interns", "internship", "internships", "trainee", "trainees",
    "fresher", "freshers", "apprentice", "apprenticeship", "campus", "co-op", "coop",
    # Excluded technologies (.NET, C#, PHP, Angular, Flutter, etc.)
    ".net", "dotnet", "asp.net", "c#", "c sharp", "csharp", "c-sharp", "vb.net", "wpf", "wcf", "blazor",
    "flutter", "dart", "angular", "angularjs", "php", "wordpress", "laravel", "symfony", "codeigniter",
    "ruby", "rails", "ruby on rails", "ios", "swift", "objective-c",
    "salesforce", "apex", "sap", "abap",
    "qa", "qa engineer", "quality assurance", "test engineer", "software test engineer", "sdet", "testing",
    "articulate", "e-learning", "elearning",
    # Non-technical roles
    "recruiter", "recruitment", "talent acquisition", "human resources", "hr executive",
    "mechanical", "civil", "electrical engineer", "hardware lab",
    "sales executive", "business development executive", "bde", "accountant", "content writer",
]

# Skip companies (case-insensitive partial match)
COMPANY_EXCLUDE_KEYWORDS = [
    "scoutit", "Crossing Hurdles"
]

# Polling & Rate limiting settings
POLL_INTERVAL_SECONDS = 300  # 5 minutes base interval between continuous cycles
POLL_JITTER_SECONDS = 30     # +/- random jitter added to poll interval
MAX_DESC_FETCHES_PER_CYCLE = 35  # Max job descriptions to fetch and inspect per cycle
DESC_FETCH_DELAY_RANGE = (1.5, 3.5)  # Seconds delay between description fetches
MAX_RETRIES = 3              # Retry attempts for failed network requests
RETRY_BACKOFF_BASE = 4       # Backoff base in seconds

SEEN_JOBS_FILE = "seen_jobs.json"
LOG_FILE = "new_jobs_log.txt"
SUMMARY_MD_FILE = "fresh_jobs.md"

# -------------------------------------------------

BASE_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.linkedin.com/jobs/search/",
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)


def load_env_file():
    """Lightweight .env loader that checks local and parent directories."""
    candidates = [
        os.path.join(os.path.dirname(__file__), ".env"),
        os.path.join(os.path.dirname(__file__), "..", ".env"),
    ]
    for env_path in candidates:
        if os.path.isfile(env_path):
            try:
                with open(env_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            k, v = line.split("=", 1)
                            k = k.strip()
                            v = v.strip().strip('"').strip("'")
                            if k not in os.environ:
                                os.environ[k] = v
            except Exception:
                pass


# Load environment variables on startup
load_env_file()
if not GEMINI_API_KEY:
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "") or os.environ.get("GOOGLE_API_KEY", "")


def load_seen_jobs():
    if os.path.exists(SEEN_JOBS_FILE):
        try:
            with open(SEEN_JOBS_FILE, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except Exception:
            return set()
    return set()


def save_seen_jobs(seen):
    with open(SEEN_JOBS_FILE, "w", encoding="utf-8") as f:
        json.dump(list(seen), f)


def request_with_retry(url, params=None):
    """GET a URL with exponential backoff retries."""
    last_exc = None
    for attempt in range(MAX_RETRIES):
        try:
            resp = SESSION.get(url, params=params, timeout=15)
            resp.raise_for_status()
            return resp.text
        except requests.exceptions.RequestException as e:
            last_exc = e
            if attempt < MAX_RETRIES - 1:
                wait = RETRY_BACKOFF_BASE * (2 ** attempt)
                print(f"  Request failed ({e}); retrying in {wait}s...")
                time.sleep(wait)
    if last_exc is None:
        raise RuntimeError("request_with_retry made no attempts (MAX_RETRIES < 1)")
    raise last_exc


def fetch_jobs_page(location, start=0):
    params = {
        "keywords": KEYWORDS,
        "location": location,
        "f_E": EXPERIENCE_LEVEL,
        "f_TPR": f"r{TIME_POSTED_RANGE}",
        "sortBy": SORT_BY,
        "start": start,
    }
    return request_with_retry(BASE_URL, params=params)


def parse_jobs(html):
    """Extract job listings, locations, posted time, and direct links from HTML fragment."""
    jobs = []
    cards = re.split(r'<li[^>]*>', html)

    for card in cards:
        id_m = re.search(r'data-entity-urn="urn:li:jobPosting:(\d+)"', card)
        if not id_m:
            continue
        job_id = id_m.group(1)

        title_m = re.search(r'class="base-search-card__title">\s*(.*?)\s*</h3>', card, re.S)
        title = html_lib.unescape(title_m.group(1).strip()) if title_m else "Unknown Title"

        comp_m = re.search(r'class="base-search-card__subtitle"[^>]*>\s*(?:<a[^>]*>)?\s*(.*?)\s*(?:</a>)?\s*</h4>', card, re.S)
        company = html_lib.unescape(comp_m.group(1).strip()) if comp_m else "Unknown Company"
        company = re.sub(r'<[^>]+>', '', company).strip()

        loc_m = re.search(r'class="job-search-card__location"[^>]*>\s*(.*?)\s*</span>', card, re.S)
        loc = html_lib.unescape(loc_m.group(1).strip()) if loc_m else ""

        date_m = re.search(r'<time[^>]*datetime="([^"]+)"[^>]*>(.*?)</time>', card, re.S)
        posted_date = date_m.group(1).strip() if date_m else ""
        posted_text = date_m.group(2).strip() if date_m else ""

        link_m = re.search(r'href="(https://[a-z0-9\.]*linkedin\.com/jobs/view/[^?"]+)', card)
        url_job = link_m.group(1) if link_m else f"https://www.linkedin.com/jobs/view/{job_id}"

        jobs.append({
            "id": job_id,
            "title": title,
            "company": company,
            "location": loc,
            "posted_date": posted_date,
            "posted_text": posted_text,
            "url": url_job,
        })
    return jobs


def fetch_all_recent_jobs(pages_per_location=PAGES_PER_LOCATION):
    """Fetches recent jobs across all configured target locations."""
    all_jobs = []
    seen_ids = set()

    for loc in LOCATIONS:
        short_loc = loc.split(",")[0]
        for page in range(pages_per_location):
            start = page * 10
            try:
                html = fetch_jobs_page(location=loc, start=start)
                page_jobs = parse_jobs(html)
                if not page_jobs:
                    break

                new_in_page = 0
                for j in page_jobs:
                    if j["id"] not in seen_ids:
                        seen_ids.add(j["id"])
                        all_jobs.append(j)
                        new_in_page += 1

                if new_in_page == 0:
                    break

                time.sleep(random.uniform(1.0, 1.8))
            except Exception as e:
                print(f"  Warning: {short_loc} page {page + 1} fetch failed: {e}")
                break

    return all_jobs


def title_looks_senior(title):
    t = title.lower()
    return any(kw in t for kw in TITLE_EXCLUDE_KEYWORDS)


def company_is_excluded(company):
    c = company.lower()
    return any(kw.lower() in c for kw in COMPANY_EXCLUDE_KEYWORDS)


def fetch_job_description(url):
    try:
        return request_with_retry(url)
    except Exception:
        return ""


def extract_description_text(html):
    """Extracts readable text from the LinkedIn job view markup."""
    match = re.search(r'class="show-more-less-html__markup[^>]*>(.*?)</div>', html, re.S)
    raw = match.group(1) if match else html
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html_lib.unescape(text)
    return " ".join(text.split())


def check_experience_with_gemini(api_key, title, company, desc_text, max_years=MAX_EXPERIENCE_YEARS):
    """Calls Gemini REST API to extract experience requirement and assess suitability."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={api_key}"
    headers = {"Content-Type": "application/json"}
    prompt = (
        f"You are an expert recruiter evaluating if a job posting is suitable for a candidate who has "
        f"AT MOST {max_years} years of professional software engineering experience.\n"
        f"Job Title: {title}\n"
        f"Company: {company}\n"
        f"Job Description:\n"
        f"{desc_text[:3500]}\n\n"
        f"Requirements:\n"
        f"1. Determine the minimum required years of experience mentioned.\n"
        f"2. Suitable ONLY if required experience is <= {max_years} years (including freshers, entry-level, 0-2 yrs, 1-2 yrs, or not specified).\n"
        f"3. Mark suitable as FALSE if it asks for {max_years + 1}+ years, {max_years + 1}-5 years, senior/lead level experience.\n\n"
        f"Respond ONLY with a JSON object in this exact schema:\n"
        f"{{\n"
        f'  "min_years": <number or null>,\n'
        f'  "suitable": <true or false>,\n'
        f'  "reason": "<short explanation, max 15 words>"\n'
        f"}}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "response_mime_type": "application/json",
        }
    }
    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=12)
        if resp.status_code == 200:
            data = resp.json()
            candidates = data.get("candidates", [])
            if candidates:
                raw_text = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "")
                result = json.loads(raw_text)
                return result.get("suitable", True), result.get("reason", "Analyzed by Gemini")
        else:
            print(f"  [Gemini API Warning: HTTP {resp.status_code}, falling back to regex]")
    except Exception as e:
        print(f"  [Gemini API Error: {e}, falling back to regex]")

    return None, None


def description_requires_more_experience_regex(desc_text, max_years=MAX_EXPERIENCE_YEARS):
    """Regex fallback to identify experience numbers > max_years."""
    text_clean = desc_text.lower()

    patterns = [
        # 3+ years / 3+ yrs / 3 + years of experience
        r"(\d+(?:\.\d+)?)\s*\+\s*(?:years?|yrs?)(?:\s+of)?\s+(?:relevant\s+|work\s+|professional\s+)?(?:experience|exp)?",
        # 3 - 5 years / 3 to 5 yrs
        r"(\d+(?:\.\d+)?)\s*(?:-|to)\s*\d+(?:\.\d+)?\s*(?:years?|yrs?)",
        # minimum of 3 years / minimum 3 yrs / min 3 years
        r"(?:minimum|min|at least)\s*(?:of)?\s*(\d+(?:\.\d+)?)\s*(?:years?|yrs?)",
        # experience: 3+ years / experience of 3 years
        r"(?:experience|exp)\s*(?::|of|-)?\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)",
    ]

    min_found = None
    matched_phrase = ""
    for pat in patterns:
        for match in re.finditer(pat, text_clean):
            try:
                years = float(match.group(1))
                if min_found is None or years < min_found:
                    min_found = years
                    matched_phrase = match.group(0)
            except ValueError:
                pass

    if min_found is not None and min_found > max_years:
        return True, f"Found min {min_found} yrs in '{matched_phrase}'"
    return False, f"Min {min_found or '<=2'} yrs"


def check_experience_suitability(job, desc_html):
    """Evaluates whether the job requires > MAX_EXPERIENCE_YEARS.
    Returns: (is_too_high: bool, reason: str)
    """
    desc_text = extract_description_text(desc_html)
    if not desc_text:
        return False, "Description empty"

    # 1. Use Gemini AI if key is configured
    if GEMINI_API_KEY:
        suitable, reason = check_experience_with_gemini(
            GEMINI_API_KEY, job["title"], job["company"], desc_text, MAX_EXPERIENCE_YEARS
        )
        if suitable is not None:
            # If suitable is True, the job is <= 2 yrs (NOT too high)
            # If suitable is False, the job is > 2 yrs (IS too high)
            return (not suitable), f"[Gemini] {reason}"

    # 2. Fallback to regex
    too_high, regex_reason = description_requires_more_experience_regex(
        desc_text, MAX_EXPERIENCE_YEARS
    )
    return too_high, f"[Regex] {regex_reason}"


def get_location_badge(loc_str):
    """Returns a badge identifier based on the location."""
    l = loc_str.lower()
    if any(k in l for k in ["hyderabad", "secunderabad", "telangana"]):
        return "⭐ [HYD]"
    if any(k in l for k in ["bengaluru", "bangalore", "karnataka"]):
        return "⭐ [BLR]"
    if any(k in l for k in ["chennai", "tamil nadu"]):
        return "⭐ [CHN]"
    if any(k in l for k in ["kerala", "kochi", "cochin", "trivandrum", "thiruvananthapuram", "calicut", "kozhikode"]):
        return "⭐ [KER]"
    return "[JOB]"


def get_location_sort_score(loc_str):
    """Sort priority: Hyderabad first, then Bengaluru, Chennai, Kerala, then others."""
    l = loc_str.lower()
    if any(k in l for k in ["hyderabad", "secunderabad", "telangana"]):
        return 0
    if any(k in l for k in ["bengaluru", "bangalore", "karnataka"]):
        return 1
    if any(k in l for k in ["chennai", "tamil nadu"]):
        return 2
    if any(k in l for k in ["kerala", "kochi", "cochin", "trivandrum", "thiruvananthapuram", "calicut", "kozhikode"]):
        return 3
    return 4


def notify(job):
    loc_display = f"[{job['location']}]" if job.get("location") else ""
    time_display = f"• {job['posted_text']}" if job.get("posted_text") else ""
    badge = get_location_badge(job.get("location", ""))
    message = f"{badge} {job['title']} — {job['company']} {loc_display} {time_display}"

    print(f"\n🔔 NEW MATCH: {message}\n👉 Apply: {job['url']}\n")

    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now().isoformat()}] {message}\n{job['url']}\n\n")

    try:
        from plyer import notification
        notification.notify(
            title=f"New Job ({badge})",
            message=f"{job['title']} at {job['company']}",
            timeout=10,
        )
    except Exception:
        pass

    play_alert_sound()


def export_summary_markdown(jobs):
    """Exports all matching jobs to fresh_jobs.md with clickable apply links."""
    lines = [
        "# Fresh LinkedIn Jobs (Hyd, Blr, Chn, Kerala <= 2 Yrs Exp)",
        f"*Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*\n",
        f"**Freshness**: Past {int(TIME_POSTED_RANGE)//3600} hours | **Sorted by**: Most Recent First\n",
        "| # | Region | Job Title | Company | Location | Posted | Direct Apply Link |",
        "|---|--------|-----------|---------|----------|--------|-------------------|",
    ]
    for i, j in enumerate(jobs, 1):
        badge = get_location_badge(j.get("location", ""))
        posted = j.get("posted_text") or j.get("posted_date") or "Recently"
        lines.append(
            f"| {i} | {badge} | **{j['title']}** | {j['company']} | {j['location']} | {posted} | [Apply on LinkedIn]({j['url']}) |"
        )

    with open(SUMMARY_MD_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"\n📄 Saved {len(jobs)} jobs with direct apply links to: {SUMMARY_MD_FILE}")


def play_alert_sound():
    try:
        import winsound
        winsound.Beep(1000, 200)
        winsound.Beep(1400, 200)
    except Exception:
        print("\a", end="", flush=True)


def extract_applicant_count(html):
    t = html.lower()
    m_over = re.search(r"over\s+(\d+)\s+applicants?", t)
    if m_over:
        return int(m_over.group(1)) + 1, f"{m_over.group(1)}+ applicants"
    m_first = re.search(r"(?:first|among the first)\s+(\d+)\s+applicants?", t)
    if m_first:
        return int(m_first.group(1)), f"<{m_first.group(1)} applicants"
    m_under = re.search(r"(?:under|less than)\s+(\d+)\s+applicants?", t)
    if m_under:
        return int(m_under.group(1)) - 1, f"<{m_under.group(1)} applicants"
    m_exact = re.search(r"(\d+)\s+applicants?", t)
    if m_exact:
        return int(m_exact.group(1)), f"{m_exact.group(1)} applicants"
    if "be an early applicant" in t:
        return 20, "Early applicant (<25)"
    return None, ""


def main():
    global TIME_POSTED_RANGE, MAX_APPLICANTS
    run_once = RUN_ONCE or ("--once" in sys.argv)

    if "--hours" in sys.argv:
        try:
            h_idx = sys.argv.index("--hours")
            hours_val = float(sys.argv[h_idx + 1])
            TIME_POSTED_RANGE = str(int(hours_val * 3600))
        except (IndexError, ValueError):
            pass

    if "--max-applicants" in sys.argv:
        try:
            a_idx = sys.argv.index("--max-applicants")
            MAX_APPLICANTS = int(sys.argv[a_idx + 1])
        except (IndexError, ValueError):
            pass

    if "--reset-seen" in sys.argv or "--fresh" in sys.argv:
        if os.path.exists(SEEN_JOBS_FILE):
            os.remove(SEEN_JOBS_FILE)
            print(f"Reset {SEEN_JOBS_FILE}. Fresh scan will review all postings.")

    seen = load_seen_jobs()
    print("=" * 72)
    print(f"🚀 LinkedIn Job Watcher Started {'[1-TIME CATCHUP SCAN]' if run_once else '[CONTINUOUS WATCHER]'}")
    print("📍 Target Regions: Hyderabad | Bengaluru | Chennai | Kerala")
    print(f"⏱️ Freshness Window: {TIME_POSTED_RANGE}s (~{int(TIME_POSTED_RANGE)//3600} hours) | Sorted by: Newest First")
    print(f"🎯 Max Experience: <= {MAX_EXPERIENCE_YEARS} years (Candidate: 0-2 yrs, Zero Internships)")
    print(f"👥 Max Applicants: <= {MAX_APPLICANTS} applications")
    if GEMINI_API_KEY:
        print(f"🤖 Gemini AI Filtering: ENABLED ({GEMINI_MODEL})")
    else:
        print("🤖 Gemini AI Filtering: Disabled (No key set - using Regex fallback)")
    if not run_once:
        print(f"🔄 Polling interval: every {POLL_INTERVAL_SECONDS}s")
    print("=" * 72 + "\n")

    play_alert_sound()

    all_matched_jobs = []

    while True:
        try:
            jobs = fetch_all_recent_jobs(pages_per_location=PAGES_PER_LOCATION)
            new_jobs = [j for j in jobs if j["id"] not in seen]

            candidate_jobs = []
            for job in new_jobs:
                if title_looks_senior(job["title"]):
                    seen.add(job["id"])
                    continue
                if company_is_excluded(job["company"]):
                    seen.add(job["id"])
                    continue
                candidate_jobs.append(job)

            # Sort candidate jobs: Hyderabad first, then Bengaluru, Chennai, Kerala
            candidate_jobs.sort(
                key=lambda j: get_location_sort_score(j.get("location", ""))
            )

            qualifying_jobs = []

            for job in candidate_jobs[:MAX_DESC_FETCHES_PER_CYCLE]:
                desc_html = fetch_job_description(job["url"])
                if desc_html:
                    # Check applicant count
                    app_cnt, app_disp = extract_applicant_count(desc_html)
                    if app_cnt is not None:
                        job["applicants"] = app_cnt
                        job["applicants_display"] = app_disp
                        if app_cnt > MAX_APPLICANTS:
                            seen.add(job["id"])
                            print(f"  ❌ Filtered out: {job['title']} at {job['company']} -> Over applicant limit ({app_disp} > {MAX_APPLICANTS})")
                            time.sleep(random.uniform(*DESC_FETCH_DELAY_RANGE))
                            continue

                    # Check internship in description
                    desc_lower = desc_html.lower()
                    if any(kw in desc_lower for kw in ["internship", "intern role", "summer intern", "winter intern", "pre-placement offer", "ppo"]):
                        if not any(kw in desc_lower for kw in ["full-time", "full time", "permanent"]):
                            seen.add(job["id"])
                            print(f"  ❌ Filtered out: {job['title']} at {job['company']} -> Internship in description")
                            time.sleep(random.uniform(*DESC_FETCH_DELAY_RANGE))
                            continue

                    # Check excluded skills in description
                    hard_exclude = [".net", "dotnet", "asp.net", "c#", "c sharp", "csharp", "php", "wordpress", "angular", "flutter", "salesforce"]
                    if any(kw in desc_lower for kw in hard_exclude) and not any(kw in desc_lower for kw in ["python", "react", "fastapi", "node", "typescript"]):
                        seen.add(job["id"])
                        print(f"  ❌ Filtered out: {job['title']} at {job['company']} -> Excluded technology in description")
                        time.sleep(random.uniform(*DESC_FETCH_DELAY_RANGE))
                        continue

                    too_high, reason = check_experience_suitability(job, desc_html)
                    if too_high:
                        seen.add(job["id"])
                        print(f"  ❌ Filtered out: {job['title']} at {job['company']} -> {reason}")
                        time.sleep(random.uniform(*DESC_FETCH_DELAY_RANGE))
                        continue

                qualifying_jobs.append(job)
                time.sleep(random.uniform(*DESC_FETCH_DELAY_RANGE))

            if qualifying_jobs:
                for job in qualifying_jobs:
                    notify(job)
                    seen.add(job["id"])
                    all_matched_jobs.append(job)
                save_seen_jobs(seen)
                export_summary_markdown(all_matched_jobs)
            elif new_jobs:
                save_seen_jobs(seen)
                print(
                    f"[{datetime.now().strftime('%H:%M:%S')}] "
                    f"{len(new_jobs)} recent posting(s) found, but filtered out (experience > {MAX_EXPERIENCE_YEARS} yrs or excluded)."
                )
            else:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] No new jobs found in the specified window.")

        except requests.exceptions.RequestException as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Request error: {e}")
        except Exception as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Unexpected error: {e}")

        if run_once:
            print("\n✅ 1-Time Catchup Scan completed.")
            print(f"👉 Direct apply links have been exported to: {SUMMARY_MD_FILE}")
            print(f"👉 Application history logged in: {LOG_FILE}")
            break

        sleep_for = POLL_INTERVAL_SECONDS + random.uniform(-POLL_JITTER_SECONDS, POLL_JITTER_SECONDS)
        time.sleep(max(30, sleep_for))


if __name__ == "__main__":
    main()
