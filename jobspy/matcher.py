import re
from typing import Dict, List, Any, Optional, Tuple
from jobspy.resume import CANDIDATE_RESUME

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

ALWAYS_BLOCKED_COMPANIES = [
    "mercor", "invisible technologies", "outlier", "dataannotation",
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

NON_TECH_EXCLUDE_KEYWORDS = [
    "recruitment", "recruiter", "talent acquisition", "human resources", "hr executive",
    "mechanical", "civil", "electrical engineer", "hardware lab",
    "sales executive", "business development executive", "bde", "accountant",
    "graphic designer", "content writer"
] + NON_TECH_TITLES


def parse_experience_required(text: str) -> Optional[int]:
    """
    Parses minimum required years of experience from job descriptions or titles.
    Examples:
      '2+ years' -> 2
      '5+ years' -> 5
      '8+ years' -> 8
      '3-5 years' -> 3
      'minimum 4 years' -> 4
      'at least 6 yrs' -> 6
    """
    if not text or not isinstance(text, str):
        return None
    
    patterns = [
        r'(\d+)\s*\+\s*(?:years?|yrs?)',                  # 5+ years, 5+ yrs
        r'(\d+)\s*(?:-|to)\s*\d+\s*(?:years?|yrs?)',       # 3-5 years, 3 to 5 yrs
        r'(?:minimum|min|at least)\s*(\d+)\s*(?:years?|yrs?)', # minimum 4 years
        r'(\d+)\s*(?:years?|yrs?)\s*(?:of)?\s*(?:experience|exp)', # 5 years experience
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return int(match.group(1))
            
    return None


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


def _check_pattern(kw: str, text: str) -> bool:
    """Matches keyword respecting special characters like C#, .NET, C++."""
    kw_clean = kw.lower().strip()
    pat = re.escape(kw_clean)
    if kw_clean[0].isalnum() or kw_clean.startswith('.'):
        pat = r'(?<![a-zA-Z0-9_])' + pat
    if kw_clean[-1].isalnum() or kw_clean.endswith('#'):
        pat = pat + r'(?![a-zA-Z0-9_])'
    return bool(re.search(pat, text, re.IGNORECASE))


def evaluate_job_match(job_dict: Dict[str, Any], candidate_resume: Dict[str, Any] = CANDIDATE_RESUME) -> Dict[str, Any]:
    """
    Evaluates a job dictionary against the candidate's resume.
    Strictly excludes:
      - Any internships / trainees / apprentices / campus roles
      - Any excluded skills (.NET, C#, PHP, Angular, Flutter, Ruby, etc.)
      - Any non-technical roles
      - Required experience > candidate_exp (strict <= 2 years)
      - Senior titles (Senior, Lead, Principal, Architect, etc.)
    """
    title = str(job_dict.get("title") or "").strip()
    description = str(job_dict.get("description") or "").strip()
    full_text = f"{title}\n{description}"
    title_padded = f" {title} "
    
    candidate_exp = candidate_resume.get("years_of_experience", 2)
    candidate_skills = candidate_resume.get("skills", [])
    excluded_skills = candidate_resume.get("excluded_skills", [])
    excluded_title_keywords = candidate_resume.get("excluded_title_keywords", [])
    target_roles = candidate_resume.get("target_roles", [])
    
    reasons = []

    # 1. STRICT INTERNSHIP EXCLUSION (No internships allowed)
    intern_kws = ["intern", "interns", "internship", "internships", "trainee", "trainees",
                  "apprentice", "apprenticeship", "co-op", "coop", "campus"]
    for ikw in intern_kws:
        if _check_pattern(ikw, title_padded):
            return {
                "match_score": 0,
                "match_status": "INTERNSHIP_EXCLUDED",
                "experience_match": False,
                "matched_skills": [],
                "missing_skills": [],
                "reasons": [f"Internship/trainee role excluded: matched '{ikw}' in title."]
            }

    # Description internship check
    if description:
        desc_intern_kws = ["internship position", "intern role", "summer intern", "winter intern", "intern stipend"]
        for dikw in desc_intern_kws:
            if re.search(rf'\b{re.escape(dikw)}\b', description, re.IGNORECASE):
                return {
                    "match_score": 0,
                    "match_status": "INTERNSHIP_EXCLUDED",
                    "experience_match": False,
                    "matched_skills": [],
                    "missing_skills": [],
                    "reasons": [f"Internship posting excluded: found '{dikw}' in description."]
                }

    # 1b. AI-TRAINER / GIG SPAM COMPANY EXCLUSION
    company = str(job_dict.get("company") or "").strip()
    comp_low = company.lower()
    if comp_low and any(ac in comp_low for ac in ALWAYS_BLOCKED_COMPANIES):
        return {
            "match_score": 0,
            "match_status": "COMPANY_EXCLUDED",
            "experience_match": False,
            "matched_skills": [],
            "missing_skills": [],
            "reasons": [f"Blocked spam company excluded: '{company}'."]
        }
    if comp_low and any(sc in comp_low for sc in AI_TRAINER_SPAM_COMPANIES):
        combined_text = f" {title} {description} ".lower()
        has_spam_signal = any(sig in combined_text for sig in _TRAINER_SPAM_SIGNALS)
        is_core_swe = any(_check_pattern(ct, title_padded) for ct in _CORE_SWE_ML_TITLES)
        if has_spam_signal or not is_core_swe:
            return {
                "match_score": 0,
                "match_status": "COMPANY_EXCLUDED",
                "experience_match": False,
                "matched_skills": [],
                "missing_skills": [],
                "reasons": [f"AI-trainer/gig spam company excluded: '{company}'."]
            }

    # 2. STRICT EXCLUDED SKILLS CHECK (.NET, C#, PHP, Angular, Flutter, etc.)
    for eskill in excluded_skills:
        if _check_pattern(eskill, title_padded):
            return {
                "match_score": 0,
                "match_status": "EXCLUDED_SKILL",
                "experience_match": False,
                "matched_skills": [],
                "missing_skills": [],
                "reasons": [f"Excluded technology in title: '{eskill}'."]
            }

    # 3. NON-TECH & SPAM ROLE EXCLUSION
    for ntk in NON_TECH_EXCLUDE_KEYWORDS:
        if _check_pattern(ntk, title_padded):
            return {
                "match_score": 0,
                "match_status": "NON_TECH_EXCLUDED",
                "experience_match": False,
                "matched_skills": [],
                "missing_skills": [],
                "reasons": [f"Non-technical role excluded: '{ntk}'."]
            }

    # 3b. STRICT TARGET-ROLE TITLE WHITELIST
    if not any(_check_pattern(wt, title_padded) for wt in TARGET_TITLE_WHITELIST):
        return {
            "match_score": 0,
            "match_status": "TITLE_NOT_TARGET",
            "experience_match": False,
            "matched_skills": [],
            "missing_skills": [],
            "reasons": [f"Title '{title}' does not match target engineering/AI roles."]
        }

    # 4. EXPERIENCE CHECK (Strictly <= candidate_exp, e.g. <= 2 years)
    req_exp = parse_experience_required(full_text)
    if req_exp is not None and req_exp > candidate_exp:
        return {
            "match_score": 0,
            "match_status": "EXPERIENCE_TOO_HIGH",
            "experience_match": False,
            "matched_skills": [],
            "missing_skills": [],
            "reasons": [f"Requires {req_exp}+ years of experience; candidate maximum is {candidate_exp} years."]
        }

    if not is_experience_valid(full_text):
        return {
            "match_score": 0,
            "match_status": "EXPERIENCE_TOO_HIGH",
            "experience_match": False,
            "matched_skills": [],
            "missing_skills": [],
            "reasons": ["Requires 3+ years of experience (senior experience pattern matched)."]
        }

    # 5. SENIORITY / TITLE EXCLUSION
    for tkw in excluded_title_keywords:
        if _check_pattern(tkw, title_padded):
            return {
                "match_score": 0,
                "match_status": "SENIORITY_EXCLUDED",
                "experience_match": False,
                "matched_skills": [],
                "missing_skills": [],
                "reasons": [f"Seniority excluded: matched '{tkw}' in title."]
            }

    experience_match = True
    match_status = "MATCH"
    if req_exp is not None:
        reasons.append(f"Experience requirement met ({req_exp} years required, candidate has {candidate_exp} years).")
    else:
        reasons.append("No explicit years of experience specified in job post.")

    # 6. SKILL MATCHING
    matched_skills = []
    missing_skills = []
    
    for skill in candidate_skills:
        if _check_pattern(skill, full_text):
            matched_skills.append(skill)

    # If description mentions hard excluded skill prominently and has zero candidate skills:
    hard_excludes = [".net", "dotnet", "c#", "c sharp", "csharp", "php", "angular", "flutter", "ruby on rails"]
    if any(_check_pattern(he, full_text) for he in hard_excludes) and not matched_skills:
        return {
            "match_score": 0,
            "match_status": "EXCLUDED_SKILL",
            "experience_match": False,
            "matched_skills": [],
            "missing_skills": [],
            "reasons": ["Job requires excluded skill and matches zero candidate resume skills."]
        }
            
    # Calculate score base
    # Skills weight: up to 60 points
    # Title match weight: up to 30 points
    # Experience match weight: up to 10 points
    skill_score = 0
    if candidate_skills:
        skill_ratio = len(matched_skills) / min(8, len(candidate_skills))
        skill_score = min(60, int(skill_ratio * 60))
        
    title_score = 0
    title_lower = title.lower()
    for role in target_roles:
        if role.lower() in title_lower or any(word in title_lower for word in role.lower().split()):
            title_score = 30
            break
            
    exp_score = 10 if experience_match else 0
    match_score = skill_score + title_score + exp_score
        
    if matched_skills:
        reasons.append(f"Matched skills: {', '.join(matched_skills[:5])}")
    else:
        reasons.append("No explicit resume skills matched in job description.")
        
    return {
        "match_score": match_score,
        "match_status": match_status,
        "experience_match": experience_match,
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "reasons": reasons
    }
