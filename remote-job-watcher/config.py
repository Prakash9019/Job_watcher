"""Shared configuration for every source. Edit the constants below, put overrides
in .env (see .env.example), or use command-line flags (see job_watcher.py --help)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# ---------------- CONFIG ----------------
KEYWORDS = [
    "react native", "react", "typescript", "javascript", "node.js", "nodejs",
    "python", "fastapi", "flask", "django",
    "backend developer", "backend engineer", "back-end developer", "back-end engineer", "back-end",
    "frontend developer", "frontend engineer", "front-end developer", "front-end engineer", "front-end",
    "full stack developer", "full stack engineer", "full-stack developer", "full-stack engineer", "fullstack", "full-stack",
    "software engineer", "software developer", "web developer",
    "forward deployed engineer", "forward deployed software engineer", "forward deployed", "fde",
    "ai engineer", "ai/ml engineer", "ai ml engineer", "ml engineer", "machine learning engineer",
    "machine learning", "applied ai engineer", "applied ml engineer", "computer vision", "llm", "rag",
]
LOCATION = "India"
REMOTE_LOCATION_KEYWORDS = ["india", "asia", "worldwide", "global", "anywhere", "remote"]

# Excluded skills specified by user (Candidate does NOT know / does NOT want these)
EXCLUDE_SKILLS = [
    # .NET and C# ecosystem
    ".net", "dotnet", "asp.net", "c#", "c sharp", "csharp", "c-sharp", "vb.net", "wpf", "wcf", "blazor",
    # PHP ecosystem
    "php", "wordpress", "laravel", "symfony", "codeigniter",
    # Angular
    "angular", "angularjs",
    # Mobile Flutter/iOS
    "flutter", "dart", "ios", "swift", "objective-c",
    # Ruby
    "ruby", "rails", "ruby on rails",
    # Enterprise CRM / ERP
    "salesforce", "apex", "sap", "abap",
    # QA / Testing roles
    "qa", "qa engineer", "qa test", "quality assurance", "test engineer", "software test engineer",
    "sdet", "testing", "manual testing", "automation testing",
    # Instructional Design / e-learning
    "articulate", "e-learning", "elearning",
]

# Strict Stage 1 target-role title whitelist (title must match at least one)
TARGET_TITLE_WHITELIST = [
    "software engineer", "software developer", "sde",
    "full stack", "fullstack", "full-stack",
    "backend", "back-end", "frontend", "front-end",
    "web developer", "react", "react native", "node", "python",
    "ai engineer", "ml engineer", "ai/ml", "machine learning",
    "applied ai", "computer vision", "genai", "llm", "agentic",
    "forward deployed", "fde", "platform engineer", "product engineer",
    "founding engineer", "mobile developer",
]

NON_TECH_TITLES = [
    "sales", "account executive", "customer support", "support specialist",
    "recruiter", "talent acquisition", "marketing", "business development",
    "human resources", "finance", "legal", "operations manager",
]

SPAM_AND_NON_SW_TITLES = [
    "ai trainer", "freelance", "evaluator", "reviewer", "red team", "redteaming",
    "language specialist", "dialect", "voice acting", "data collector", "data contributor",
    "phd", "professor", "it trainer", "moderator", "seo", "content creator", "editorial", "writer",
    "gearset", "cae", "vmc", "test automation", "qi engineer", "playwright",
    "system administrator", "oracle cpq", "flexcube", "mainframe", "rpg developer", "perl",
    "value engineer", "tools consultant", "advisor", "management professional",
    "project leader", "business analyst", "workplace technology", "radiology", "statistical programmer",
]

# Title exclusions: internships, senior levels, excluded skills, non-technical & spam roles
TITLE_EXCLUDE_KEYWORDS = [
    # Seniority exclusions (candidate has 0-2 years of experience)
    "senior", "sr.", "sr ", "lead", "principal", "staff", "manager", "director", "head of",
    "architect", "sde 2", "sde ii", "sde-2", "sde-ii", "sde 3", "sde iii",
    "software engineer 2", "software engineer ii",
    " ii", " iii", " iv", "3+", "4+", "5+", "6+", "7+", "8+",
    # Zero Internship Policy
    "intern", "interns", "internship", "internships", "trainee", "trainees",
    "apprentice", "apprenticeship", "campus", "co-op", "coop",
    # Non-technical / Irrelevant roles
    "recruiter", "recruitment", "talent acquisition", "human resources", "hr executive",
    "mechanical", "civil", "electrical engineer", "hardware lab",
    "sales executive", "business development executive", "bde", "accountant", "content writer",
] + NON_TECH_TITLES + SPAM_AND_NON_SW_TITLES + EXCLUDE_SKILLS

COMPANY_EXCLUDE_KEYWORDS = [
    "scoutit", "Crossing Hurdles",
    "mercor", "invisible technologies", "outlier", "dataannotation",
]

# Freelance AI-trainer / gig spam companies (blocked unless explicitly core SWE/ML role)
AI_TRAINER_SPAM_COMPANIES = [
    "mercor", "invisible technologies", "outlier", "dataannotation", "scale ai",
]

# Explicit remote-eligibility exclusions. A job whose location/tags state any of these is
# rejected even if it also says "remote" (checked before the remote-keyword acceptance).
REMOTE_EXCLUDE_KEYWORDS = [
    "united states only", "us only", "u.s. only", "usa only", "must be based in us",
    "remote - usa", "remote, usa", "remote usa", "remote (usa)", "usa - remote",
    "remote - united states", "remote, united states", "united states - remote",
    "remote - us", "remote, us", "us - remote",
    "north america only", "canada only", "uk only", "europe only", "eu only",
    "germany only", "australia only",
]
# Eligibility terms that earn a positive relevance score.
ELIGIBILITY_SCORE_KEYWORDS = ["india", "worldwide", "global", "anywhere"]
EXCEL_OUTPUT = str(BASE_DIR / "output" / "jobs.xlsx")

# Relevance scoring. A job must score at least MIN_MATCH_SCORE to be printed.
MIN_MATCH_SCORE = 65
SCORE_TITLE_KEYWORD = 50          # a target keyword appears in the title
SCORE_BODY_KEYWORD = 20           # a target keyword appears only in description/tags
SCORE_SERVER_FILTERED = 20        # source already keyword-matched server-side
SCORE_ELIGIBILITY = 15            # India / global / worldwide eligibility
SCORE_FRESH = 15                  # has a recent source-provided date
SCORE_LOW_APPLICANTS = 15         # has < 100 applicants or is early applicant

FRESHNESS_MINUTES = 1440          # 60=1h, 120=2h, 240=4h, 1440=24h, 10080=7d
STRICT_FRESHNESS = True           # False: ignore posting dates entirely
PRINT_UNKNOWN_DATE = True         # print jobs whose source gives no reliable date
POLL_INTERVAL_SECONDS = 900
POLL_JITTER_SECONDS = 30
REQUEST_TIMEOUT_SECONDS = 25
MAX_RETRIES = 3
RETRY_BACKOFF_BASE = 3            # seconds; doubles per retry (3, 6, ...)
MAX_APPLICANTS = 100              # Maximum applicant count (reject jobs with > 100 applications)

# LinkedIn settings (strictly 0-2 yrs, no Angular)
LINKEDIN_KEYWORDS = (
    '"Full Stack Developer" OR "Software Development Engineer" OR '
    '"Software Engineer" OR "Frontend Developer" OR "Backend Developer" OR '
    '"React Developer" OR "React Native Developer" OR "Node.js Developer" OR '
    '"Python Developer" OR "FastAPI Developer" OR "AI Engineer" OR '
    '"Forward Deployed Engineer" OR "Machine Learning Engineer" OR "AI/ML Engineer" OR "ML Engineer"'
)
LINKEDIN_EXPERIENCE_LEVEL = "2,3"     # 2=Entry, 3=Associate
LINKEDIN_MAX_PAGES = 8
MAX_DESC_FETCHES_PER_CYCLE = 30
DESC_FETCH_DELAY_RANGE = (2, 4)
MAX_EXPERIENCE_YEARS = 2

# JobSpy-backed sources
JOBSPY_SEARCH_TERMS = [
    "software engineer", "full stack developer", "backend developer",
    "react developer", "python developer", "forward deployed engineer",
    "ai engineer", "machine learning engineer", "ai/ml engineer"
]
JOBSPY_RESULTS_WANTED = 25

# Sources whose server-side query already did the keyword matching skip the
# client-side KEYWORDS check (title/company/freshness/excluded-skills filters still apply).
SERVER_FILTERED_SOURCES = {"linkedin", "indeed", "glassdoor", "googlejobs", "naukri"}  # slugs of the source labels
# Sources that cover the whole world: the REMOTE_LOCATION_KEYWORDS rule applies.
LOCATION_CHECKED_SOURCES = {"remoteok", "remotive", "himalayas", "jobicy", "weworkremotely",
                            "ycombinator", "hackernews", "greenhouse", "lever", "ashby"}

# Sources categorized by update velocity and publication frequency
HIGH_VELOCITY_SOURCES = {"linkedin", "indeed", "himalayas"}
ATS_STARTUP_SOURCES = {"greenhouse", "lever", "ashby", "yc"}

DEFAULT_SOURCE_FRESHNESS_HOURS = {
    "greenhouse": 168,   # 7 days (168h)
    "lever": 168,        # 7 days (168h)
    "ashby": 168,        # 7 days (168h)
    "yc": 168,           # 7 days (168h)
    "remoteok": 168,     # 7 days (168h)
    "hn": 720,           # 30 days (720h) for monthly hiring thread
}

# All registered sources status:
# Disabled by default:
#  - naukri: requires Cloudflare reCAPTCHA (HTTP 406)
#  - wwr, remotive, jobicy: low-frequency, negligible fresh 0-2 YoE India/remote roles
ENABLED_SOURCES = {
    "linkedin": True, "indeed": True, "greenhouse": True, "lever": True, "ashby": True,
    "yc": True, "hn": True, "remoteok": True, "himalayas": True,
    "naukri": False, "wwr": False, "remotive": False, "jobicy": False,
    "glassdoor": False, "google": False,
}
STATE_FILE = BASE_DIR.parent / "data" / "seen_jobs.json"
LOG_FILE = BASE_DIR / "logs" / "new_jobs.log"
COMPANY_BOARDS_FILE = BASE_DIR / "config" / "company_boards.json"
NOTIFY = True
# -----------------------------------------


@dataclass
class Settings:
    keywords: list = field(default_factory=lambda: list(KEYWORDS))
    location: str = LOCATION
    remote_location_keywords: list = field(default_factory=lambda: list(REMOTE_LOCATION_KEYWORDS))
    remote_exclude: list = field(default_factory=lambda: list(REMOTE_EXCLUDE_KEYWORDS))
    eligibility_score_keywords: list = field(default_factory=lambda: list(ELIGIBILITY_SCORE_KEYWORDS))
    title_exclude: list = field(default_factory=lambda: list(TITLE_EXCLUDE_KEYWORDS))
    target_title_whitelist: list = field(default_factory=lambda: list(TARGET_TITLE_WHITELIST))
    company_exclude: list = field(default_factory=lambda: list(COMPANY_EXCLUDE_KEYWORDS))
    spam_ai_companies: list = field(default_factory=lambda: list(AI_TRAINER_SPAM_COMPANIES))
    excluded_skills: list = field(default_factory=lambda: list(EXCLUDE_SKILLS))
    min_match_score: int = MIN_MATCH_SCORE
    score_title_keyword: int = SCORE_TITLE_KEYWORD
    score_body_keyword: int = SCORE_BODY_KEYWORD
    score_server_filtered: int = SCORE_SERVER_FILTERED
    score_eligibility: int = SCORE_ELIGIBILITY
    score_fresh: int = SCORE_FRESH
    score_low_applicants: int = SCORE_LOW_APPLICANTS
    freshness_minutes: int = FRESHNESS_MINUTES
    strict_freshness: bool = STRICT_FRESHNESS
    print_unknown_date: bool = PRINT_UNKNOWN_DATE
    poll_interval: int = POLL_INTERVAL_SECONDS
    poll_jitter: int = POLL_JITTER_SECONDS
    timeout: int = REQUEST_TIMEOUT_SECONDS
    max_retries: int = MAX_RETRIES
    backoff_base: float = RETRY_BACKOFF_BASE
    linkedin_keywords: str = LINKEDIN_KEYWORDS
    linkedin_experience: str = LINKEDIN_EXPERIENCE_LEVEL
    linkedin_max_pages: int = LINKEDIN_MAX_PAGES
    max_desc_fetches: int = MAX_DESC_FETCHES_PER_CYCLE
    desc_fetch_delay: tuple = DESC_FETCH_DELAY_RANGE
    max_experience_years: int = MAX_EXPERIENCE_YEARS
    max_applicants: int = MAX_APPLICANTS
    tier: str = "all"
    jobspy_terms: list = field(default_factory=lambda: list(JOBSPY_SEARCH_TERMS))
    jobspy_results: int = JOBSPY_RESULTS_WANTED
    server_filtered: set = field(default_factory=lambda: set(SERVER_FILTERED_SOURCES))
    location_checked: set = field(default_factory=lambda: set(LOCATION_CHECKED_SOURCES))
    enabled: dict = field(default_factory=lambda: dict(ENABLED_SOURCES))
    state_file: Path = STATE_FILE
    log_file: Path = LOG_FILE
    company_boards_file: Path = COMPANY_BOARDS_FILE
    notify: bool = NOTIFY
    ats_hours: int = 168
    hn_hours: int = 720
    remoteok_hours: int = 168
    source_freshness_hours: dict = field(default_factory=lambda: dict(DEFAULT_SOURCE_FRESHNESS_HOURS))
    per_source_freshness: bool = False
    json_output: str = ""
    csv_output: str = ""
    excel_output: str = EXCEL_OUTPUT

    def with_(self, **kw) -> "Settings":
        return replace(self, **kw)

    def get_source_freshness_minutes(self, source_name: str) -> int:
        from models import source_slug
        src = source_slug(source_name) if source_name else ""
        if src in ("ycombinator", "yc"):
            src = "yc"
        elif src in ("hackernews", "hn"):
            src = "hn"
        elif src in ("weworkremotely", "wwr"):
            src = "wwr"
        if self.source_freshness_hours and src in self.source_freshness_hours:
            return self.source_freshness_hours[src] * 60
        return self.freshness_minutes


_ENV_KEYS = {"FRESHNESS_MINUTES", "POLL_INTERVAL_SECONDS", "LOCATION", "STRICT_FRESHNESS",
             "PRINT_UNKNOWN_DATE", "NOTIFY", "SOURCES", "KEYWORDS", "MIN_MATCH_SCORE",
             "MAX_APPLICANTS", "MAX_EXPERIENCE_YEARS"}


def _bool(v: str) -> bool:
    return v.strip().lower() in ("1", "true", "yes", "on")


def read_env_file(path: Path = BASE_DIR / ".env") -> dict:
    """Parse KEY=VALUE lines; real environment variables take precedence."""
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                values[k.strip()] = v.strip().strip('"').strip("'")
    values.update({k: v for k, v in os.environ.items() if k in _ENV_KEYS})
    return values


def load_company_boards(path) -> dict:
    """Read config/company_boards.json -> {"greenhouse": [tokens], "lever": [sites], "ashby": [slugs]}.
    Missing/invalid file means no company boards (the sources become no-ops)."""
    import json
    result = {"greenhouse": [], "lever": [], "ashby": []}
    path = Path(path)
    if not path.exists():
        fallback = path.with_name("company_boards.example.json")
        if fallback.exists():
            path = fallback
        else:
            return result
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        print(f"Warning: {path.name} is not valid JSON; ignoring company boards.")
        return result
    for key in result:
        values = data.get(key) or []
        if isinstance(values, list):
            result[key] = [str(v).strip() for v in values if str(v).strip()]
    return result


def load_settings(env: dict | None = None) -> Settings:
    env = read_env_file() if env is None else env
    s = Settings()
    if "FRESHNESS_MINUTES" in env: s.freshness_minutes = int(env["FRESHNESS_MINUTES"])
    if "POLL_INTERVAL_SECONDS" in env: s.poll_interval = int(env["POLL_INTERVAL_SECONDS"])
    if "LOCATION" in env: s.location = env["LOCATION"]
    if "STRICT_FRESHNESS" in env: s.strict_freshness = _bool(env["STRICT_FRESHNESS"])
    if "PRINT_UNKNOWN_DATE" in env: s.print_unknown_date = _bool(env["PRINT_UNKNOWN_DATE"])
    if "NOTIFY" in env: s.notify = _bool(env["NOTIFY"])
    if "MIN_MATCH_SCORE" in env: s.min_match_score = int(env["MIN_MATCH_SCORE"])
    if "MAX_APPLICANTS" in env: s.max_applicants = int(env["MAX_APPLICANTS"])
    if "MAX_EXPERIENCE_YEARS" in env: s.max_experience_years = int(env["MAX_EXPERIENCE_YEARS"])
    if "KEYWORDS" in env: s.keywords = [k.strip() for k in env["KEYWORDS"].split(",") if k.strip()]
    if "SOURCES" in env:
        wanted = {k.strip().lower() for k in env["SOURCES"].split(",") if k.strip()}
        s.enabled = {k: (k in wanted) for k in s.enabled}
    return s
