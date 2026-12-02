"""Keyword / title / company / location / freshness rules shared by every source."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from models import parse_datetime, source_slug

_WORD = "a-zA-Z0-9_"


@lru_cache(maxsize=None)
def _pattern(kw: str, plural: bool) -> re.Pattern:
    """Match kw with word/token boundaries so 'intern' doesn't match 'internal',
    and special tokens like '.net' and 'c#' match accurately."""
    kw = kw.lower().strip()
    pat = re.escape(kw)
    if kw[0].isalnum() or kw.startswith('.'):
        pat = f"(?<![{_WORD}])" + pat
    if kw[-1].isalnum() or kw.endswith('#') or kw.endswith('+'):
        pat += ("s?" if plural and kw[-1].isalnum() else "") + f"(?![{_WORD}])"
    return re.compile(pat)


def _contains_any(text: str, keywords, plural=False) -> bool:
    text = text.lower()
    return any(k.strip() and _pattern(k, plural).search(text) for k in keywords)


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
    "ai trainer", "freelance", "evaluator", "reviewer", "red team", "redteaming",
    "language specialist", "dialect", "voice acting", "data collector", "data contributor",
    "phd", "professor", "it trainer", "moderator", "seo", "content creator", "editorial", "writer",
    "gearset", "cae", "vmc", "test automation", "qi engineer", "playwright",
    "system administrator", "oracle cpq", "flexcube", "mainframe", "rpg developer", "perl",
    "value engineer", "tools consultant", "advisor", "management professional",
    "project leader", "business analyst", "workplace technology", "radiology", "statistical programmer",
]

AI_TRAINER_SPAM_COMPANIES = [
    "mercor", "invisible technologies", "outlier", "dataannotation", "scale ai",
]

_CORE_SWE_ML_TITLES = [
    "software engineer", "software developer", "sde",
    "ml engineer", "machine learning engineer", "ai/ml engineer", "applied ai engineer",
    "full stack engineer", "full-stack engineer", "fullstack engineer",
    "backend engineer", "back-end engineer", "frontend engineer", "front-end engineer",
    "platform engineer", "infrastructure engineer",
]

_TRAINER_SPAM_SIGNALS = [
    "ai trainer", "train ai", "trainer", "freelance", "rlhf", "annotation",
    "data labeling", "rubric", "evaluator", "reviewer", "red team", "redteaming",
    "/hr", "per hour", "hourly", "bounty", "gig", "model training", "prompt engineer",
]


def is_target_role_title(job_or_title: dict | str, settings=None) -> bool:
    """True only if title matches at least one engineering/AI target-role keyword."""
    title = job_or_title.get("title", "") if isinstance(job_or_title, dict) else str(job_or_title or "")
    whitelist = getattr(settings, "target_title_whitelist", None) or TARGET_TITLE_WHITELIST
    return _contains_any(f" {title} ", whitelist, plural=True)


def is_non_tech(job_or_title: dict | str) -> bool:
    """Strictly reject non-engineering/non-tech/AI-trainer spam roles."""
    title = job_or_title.get("title", "") if isinstance(job_or_title, dict) else str(job_or_title)
    return _contains_any(f" {title} ", NON_TECH_TITLES, plural=True)


def is_ai_trainer_spam(job_or_company: dict | str, settings=None, title: str = "", description: str = "") -> bool:
    """Reject freelance AI-trainer spam companies unless explicitly a core SWE/ML role with no trainer signals."""
    if isinstance(job_or_company, dict):
        company = str(job_or_company.get("company") or "")
        title = str(job_or_company.get("title") or title)
        description = str(job_or_company.get("description") or description)
    else:
        company = str(job_or_company or "")

    c_low = company.lower().strip()
    if not c_low:
        return False

    spam_cos = getattr(settings, "spam_ai_companies", None) or AI_TRAINER_SPAM_COMPANIES
    if not any(sc.lower() in c_low for sc in spam_cos if sc.strip()):
        return False

    combined = f" {title} {description} ".lower()
    if any(sig in combined for sig in _TRAINER_SPAM_SIGNALS):
        return True

    # For Mercor / Outlier / DataAnnotation / Invisible Technologies / Scale AI:
    # only allow through if title is explicitly a core SWE or ML engineering role
    if title and _contains_any(f" {title} ", _CORE_SWE_ML_TITLES, plural=True):
        return False
    return True


def title_excluded(title: str, settings) -> bool:
    if is_non_tech(title):
        return True
    return _contains_any(f" {title} ", settings.title_exclude)


def company_excluded(company_or_job: str | dict, settings, title: str = "", description: str = "") -> bool:
    company = str(company_or_job.get("company") or "") if isinstance(company_or_job, dict) else str(company_or_job or "")
    c = company.lower()
    if any(k.lower() in c for k in settings.company_exclude if k.strip()):
        return True
    if isinstance(company_or_job, dict) or title or description:
        return is_ai_trainer_spam(company_or_job, settings, title=title, description=description)
    return False


def is_internship(job: dict) -> bool:
    """Strictly reject any internship / trainee / apprentice / campus role."""
    title = f" {job.get('title', '')} "
    intern_kws = [
        "intern", "interns", "internship", "internships", "trainee", "trainees",
        "apprentice", "apprenticeship", "campus", "co-op", "coop"
    ]
    if _contains_any(title, intern_kws, plural=True):
        return True
    
    tags = " ".join(job.get("tags", []))
    if tags and _contains_any(tags, intern_kws, plural=True):
        return True

    desc = job.get("description", "")
    if desc:
        desc_intern_kws = [
            "internship", "intern position", "intern role", "summer intern", "winter intern",
            "intern stipend", "pre-placement offer", "ppo"
        ]
        if _contains_any(desc, desc_intern_kws, plural=True):
            # If not explicitly marked full-time
            if not _contains_any(desc, ["full-time", "full time", "permanent"]):
                return True
    return False


def is_excluded_skill(job: dict, settings) -> bool:
    """Reject jobs requiring technologies the candidate does not know (.NET, C#, PHP, Angular, Flutter, etc.)."""
    title = f" {job.get('title', '')} "
    if _contains_any(title, settings.excluded_skills):
        return True

    tags = " ".join(job.get("tags", []))
    if tags and _contains_any(tags, settings.excluded_skills):
        return True

    desc = job.get("description", "")
    if desc:
        hard_exclude = [
            ".net", "dotnet", "asp.net", "c#", "c sharp", "csharp", "vb.net",
            "php", "wordpress", "angular", "flutter", "salesforce", "ruby on rails"
        ]
        if _contains_any(desc, hard_exclude):
            candidate_core = ["python", "react", "fastapi", "node.js", "nodejs", "typescript", "express"]
            has_core = _contains_any(desc, candidate_core)
            if not has_core:
                return True
    return False


# Rejects "3+ years", "4-6 years", "minimum 3 yrs", "at least 5 years" anchored to requirement context
SENIOR_EXP_PATTERN = re.compile(
    r"(?:minimum|at least|min\.?|with|require[sd]?|need[sd]?|having)\s+(?:of\s+)?([3-9]|1[0-5])\s*(?:\+|plus|\s*-\s*\d+)?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience|exp)?\b",
    re.IGNORECASE,
)

# Catches explicit 0-2 / 1-2 year ranges so they aren't falsely flagged
JUNIOR_OVERRIDE_PATTERN = re.compile(
    r"\b[0-2]\s*(?:to|-|–)\s*2\s*(?:years?|yrs?)\b",
    re.IGNORECASE,
)


def is_experience_valid(description: str) -> bool:
    """Deterministic regex check for description: True if suitable for 0-2 yrs, False if requires 3+ yrs."""
    if not description:
        return True
    if SENIOR_EXP_PATTERN.search(description) and not JUNIOR_OVERRIDE_PATTERN.search(description):
        return False
    return True


def description_requires_more_experience(text: str, max_years: int = 2) -> bool:
    """Check if the description explicitly requires > max_years (e.g. 3+, 4+, 5+ years)."""
    if not text or not isinstance(text, str):
        return False
    return not is_experience_valid(text)


def applicant_count_exceeded(job: dict, settings) -> bool:
    """Reject postings at/above the selected cap when a count is available.

    Unknown counts remain eligible for discovery but are not verified under the cap.
    """
    if not settings.max_applicants:
        return False
    app_count = job.get("applicants")
    if app_count is not None and isinstance(app_count, (int, float)):
        return app_count >= settings.max_applicants
    
    desc = str(job.get("description", "")).lower()
    if desc:
        m_over = re.search(r"over\s+(\d+)\s+applicants?", desc)
        if m_over and int(m_over.group(1)) >= settings.max_applicants:
            return True
        m_num = re.search(r"(\d+)\s+applicants?", desc)
        if m_num and int(m_num.group(1)) >= settings.max_applicants:
            return True
    return False


def keyword_match(job: dict, settings) -> bool:
    text = " ".join([job["title"], job.get("description", ""), " ".join(job.get("tags", []))])
    return _contains_any(text, settings.keywords, plural=True)


def _location_text(job: dict) -> str:
    return " ".join([job.get("location", ""), " ".join(job.get("tags", []))]).strip()


def location_ineligible(job: dict, settings) -> bool:
    """True when the location/tags explicitly exclude this region (e.g. 'US only', 'EU only').
    Checked before a role is accepted merely for containing 'remote'."""
    return _contains_any(_location_text(job), settings.remote_exclude)


_FOREIGN_REGION_KEYWORDS = [
    "remote us", "us only", "remote (us", "remote(us", "remote(canada)", "remote (canada",
    "london, uk", "uk only", "onsite", "on-site", "no visa sponsorship", "amer or emea",
    "usa", "u.s.a", "united states", "us", "u.s.", "north america",
    "canada", "uk", "united kingdom", "europe", "eu", "germany",
    "france", "australia", "brazil", "latam", "emea", "amer",
]
_EXPLICIT_INDIA_GLOBAL_KEYWORDS = ["india", "worldwide", "anywhere", "global"]


def location_ok(job: dict, settings) -> bool:
    if location_ineligible(job, settings):
        return False  # explicit region lock-out beats any 'remote' mention
    if source_slug(job["source"]) not in settings.location_checked:
        return True  # location already applied by the source's own query
    loc_text = _location_text(job)
    desc_text = str(job.get("description") or "")
    has_explicit_global = _contains_any(loc_text, _EXPLICIT_INDIA_GLOBAL_KEYWORDS)
    # Reject foreign country/region / onsite / no-sponsorship restrictions unless India/Global/Worldwide/Anywhere is explicitly stated
    if not has_explicit_global:
        if loc_text and _contains_any(loc_text, _FOREIGN_REGION_KEYWORDS):
            return False
        if desc_text and _contains_any(desc_text, ["no visa sponsorship"]):
            return False
    loc = (job.get("location") or "").strip()
    if not loc:
        tags_text = " ".join(job.get("tags", []))
        if _contains_any(tags_text, settings.remote_location_keywords):
            return True
        return bool(job.get("is_remote"))  # remote boards with no stated restriction pass
    return _contains_any(loc, settings.remote_location_keywords)


def score_job(job: dict, settings, now=None) -> int:
    """Relevance score. Higher is better; printed in the terminal and gated by MIN_MATCH_SCORE."""
    score = 0
    if _contains_any(job["title"], settings.keywords, plural=True):
        score += settings.score_title_keyword          # keyword in title: strong signal
    elif keyword_match(job, settings):
        score += settings.score_body_keyword           # keyword only in description/tags
    if source_slug(job["source"]) in settings.server_filtered:
        score += settings.score_server_filtered        # source already keyword-matched server-side
    if _contains_any(_location_text(job), settings.eligibility_score_keywords):
        score += settings.score_eligibility            # India / global / worldwide eligibility
    if freshness(job, settings, now) == "fresh":
        score += settings.score_fresh                  # recent source-provided date
    if job.get("applicants") is not None and job["applicants"] <= settings.max_applicants:
        score += settings.score_low_applicants         # early / low applicant bonus (<100 applicants)
    return score


def get_effective_freshness_minutes(job: dict, settings) -> int:
    """Return effective freshness window in minutes for a job.
    If per_source_freshness is enabled, uses the source-specific window.
    Otherwise uses settings.freshness_minutes.
    """
    if getattr(settings, "per_source_freshness", False):
        if hasattr(settings, "get_source_freshness_minutes"):
            return settings.get_source_freshness_minutes(job.get("source", ""))
        src = source_slug(job.get("source", ""))
        if src in ("ycombinator", "yc"):
            src = "yc"
        elif src in ("hackernews", "hn"):
            src = "hn"
        elif src in ("weworkremotely", "wwr"):
            src = "wwr"
        sf = getattr(settings, "source_freshness_hours", None)
        if isinstance(sf, dict) and src in sf:
            return sf[src] * 60
    return settings.freshness_minutes


def freshness(job: dict, settings, now=None) -> str:
    """'fresh' | 'old' | 'unknown'. Never invents a date for jobs without one."""
    dt, date_only = parse_datetime(job.get("posted_at"))
    # make_job serializes date-only values as midnight ISO timestamps; retain
    # their original precision through the explicit metadata flag.
    date_only = date_only or job.get("date_status") == "date_only"
    if dt is None:
        return "unknown"
    now = now or datetime.now(timezone.utc)
    freshness_mins = get_effective_freshness_minutes(job, settings)
    cutoff = now - timedelta(minutes=freshness_mins)
    if date_only:
        # If the date is strictly before cutoff.date(), it is definitely OLD.
        # e.g., 2026-10-09 is 50 days in the past, so it must return 'old'.
        if dt.date() < cutoff.date():
            return "old"
        # If the job was posted today (or relative "today"/"just posted"), sources like Indeed/Naukri
        # only report date-level precision (00:00:00 midnight). Treat today's date-only jobs as fresh
        # so same-day postings are not dropped, relying on state store deduplication to prevent re-alerting.
        src = source_slug(job.get("source", ""))
        if src in ("indeed", "naukri"):
            return "fresh"
        if freshness_mins < 1440:
            return "unknown"
        return "fresh"
    return "fresh" if dt > cutoff else "old"


def evaluate(job: dict, settings, now=None) -> str:
    """Return 'ok', 'old', 'unknown_date', 'excluded' or 'nomatch'."""
    # 1. Title, Target Whitelist, or Company exclusion
    if title_excluded(job["title"], settings) or company_excluded(job, settings):
        return "excluded"

    if not is_target_role_title(job, settings):
        return "excluded"
    
    # 2. Strict Internship rejection
    if is_internship(job):
        return "excluded"

    # 3. Excluded Skills (.NET, C#, PHP, Angular, Flutter, etc.)
    if is_excluded_skill(job, settings):
        return "excluded"

    # 4. Applicant count check (<= 100 applications)
    if applicant_count_exceeded(job, settings):
        return "excluded"

    # 5. Experience requirement check on description (<= 2 years)
    if description_requires_more_experience(job.get("description", ""), settings.max_experience_years):
        return "excluded"

    # 6. Region exclusion
    if location_ineligible(job, settings):
        return "excluded"

    # 7. Freshness check
    if settings.strict_freshness:
        f = freshness(job, settings, now)
        if f == "old":
            return "old"
        if f == "unknown" and not settings.print_unknown_date:
            return "unknown_date"

    # 8. Keywords match
    if source_slug(job["source"]) not in settings.server_filtered and not keyword_match(job, settings):
        return "nomatch"

    # 9. Location match
    if not location_ok(job, settings):
        return "nomatch"

    return "ok"
