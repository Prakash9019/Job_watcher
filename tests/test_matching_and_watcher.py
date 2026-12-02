import os
import json
import pytest
from jobspy.matcher import evaluate_job_match, parse_experience_required
from jobspy.dedup import JobDeduplicator

def test_experience_parsing():
    assert parse_experience_required("Looking for a developer with 2+ years of experience") == 2
    assert parse_experience_required("Minimum 5 years of software engineering") == 5
    assert parse_experience_required("Requires 8+ years in backend development") == 8
    assert parse_experience_required("3-5 years exp in React") == 3
    assert parse_experience_required("Must have at least 6 yrs experience") == 6
    assert parse_experience_required("Entry level position") is None

def test_resume_matching_valid():
    job = {
        "title": "Software Engineer",
        "description": "We are looking for a Software Engineer with experience in React, Node.js, TypeScript, Python, and PostgreSQL. 2+ years required."
    }
    res = evaluate_job_match(job)
    assert res["experience_match"] is True
    assert res["match_status"] == "MATCH"
    assert "React" in res["matched_skills"]
    assert "Node.js" in res["matched_skills"]
    assert res["match_score"] > 50

def test_experience_mismatch_too_high():
    job = {
        "title": "Senior Software Engineer",
        "description": "Senior role. Must have 8+ years of experience in distributed systems and architecture."
    }
    res = evaluate_job_match(job)
    assert res["experience_match"] is False
    assert res["match_status"] == "EXPERIENCE_TOO_HIGH"
    assert "Requires 8+ years" in res["reasons"][0]

def test_internship_excluded():
    job_title = {"title": "Full Stack Developer Intern", "description": "Internship opportunity for 6 months."}
    res = evaluate_job_match(job_title)
    assert res["match_status"] == "INTERNSHIP_EXCLUDED"
    assert res["match_score"] == 0

    job_desc = {"title": "Software Engineer", "description": "This is a summer intern position with stipend."}
    res_desc = evaluate_job_match(job_desc)
    assert res_desc["match_status"] == "INTERNSHIP_EXCLUDED"
    assert res_desc["match_score"] == 0

def test_excluded_skills_dotnet_csharp():
    job_dotnet = {"title": ".NET Full Stack Developer", "description": "C# .NET developer needed."}
    res_dotnet = evaluate_job_match(job_dotnet)
    assert res_dotnet["match_status"] == "EXCLUDED_SKILL"
    assert res_dotnet["match_score"] == 0

    job_csharp = {"title": "Backend Developer – C#/.NET / Node.js", "description": "C# and .NET experience required."}
    res_csharp = evaluate_job_match(job_csharp)
    assert res_csharp["match_status"] == "EXCLUDED_SKILL"
    assert res_csharp["match_score"] == 0

def test_deduplication_and_persistence():
    test_db = "data/seen_jobs_test.json"
    if os.path.exists(test_db):
        os.remove(test_db)
        
    try:
        dedup = JobDeduplicator(filepath=test_db)

        job_1 = {
            "id": "job_123",
            "title": "Backend Engineer",
            "company": "Tech Corp",
            "job_url": "https://example.com/job/123"
        }

        # First discovery
        is_new, key = dedup.process_job(job_1, match_score=80, match_status="MATCH")
        assert is_new is True
        assert key == "job_123"
        assert dedup.is_notified(job_1) is False

        # Mark notified
        dedup.mark_notified(job_1)
        assert dedup.is_notified(job_1) is True

        # Re-process same job
        is_new_again, _ = dedup.process_job(job_1, match_score=80, match_status="MATCH")
        assert is_new_again is False

        # Reload deduplicator from file to verify persistence
        dedup_reloaded = JobDeduplicator(filepath=test_db)
        assert dedup_reloaded.is_notified(job_1) is True
    finally:
        if os.path.exists(test_db):
            os.remove(test_db)


def test_snipe_evaluate_job_filters():
    import snipe
    from config import load_settings
    from models import make_job

    settings = load_settings().with_(freshness_minutes=60, max_applicants=100)

    # 1. Valid junior job
    valid_job = make_job(
        source="LinkedIn",
        title="Software Engineer - Python & React",
        company="FastTech",
        url="https://example.com/job/valid-1",
        description="Looking for 1-2 years experience with Python, React, FastAPI. Under 100 applicants.",
        posted="30 minutes ago",
        applicants=24,
    )
    passed, reason, _ = snipe.evaluate_job(valid_job, settings)
    assert passed is True
    assert reason == "Passed"

    # 2. Too many applicants (>= 100)
    high_app_job = make_job(
        source="LinkedIn",
        title="Software Engineer - Python & React",
        company="FastTech",
        url="https://example.com/job/high-apps",
        description="Looking for 1-2 years experience with Python, React. 150 applicants.",
        posted="30 minutes ago",
        applicants=150,
    )
    passed, reason, _ = snipe.evaluate_job(high_app_job, settings)
    assert passed is False
    assert "Applicant count exceeded" in reason

    # 3. Excluded technology (.NET)
    dotnet_job = make_job(
        source="LinkedIn",
        title="Software Engineer (.NET / C#)",
        company="LegacyCorp",
        url="https://example.com/job/dotnet-1",
        description="C# .NET developer needed with 1 year experience.",
        posted="30 minutes ago",
        applicants=10,
    )
    passed, reason, _ = snipe.evaluate_job(dotnet_job, settings)
    assert passed is False
    assert "Excluded technology" in reason or "Excluded title" in reason

    # 4. Internship excluded
    intern_job = make_job(
        source="LinkedIn",
        title="Software Engineer Intern",
        company="StartupX",
        url="https://example.com/job/intern-1",
        description="Summer internship position with stipend.",
        posted="10 minutes ago",
        applicants=15,
    )
    passed, reason, _ = snipe.evaluate_job(intern_job, settings)
    assert passed is False
    assert "Internship" in reason

    # 5. Senior 5+ years experience
    senior_job = make_job(
        source="LinkedIn",
        title="Software Engineer",
        company="ScaleUp",
        url="https://example.com/job/senior-1",
        description="Requires at least 5+ years of production experience in distributed backend systems.",
        posted="15 minutes ago",
        applicants=20,
    )
    passed, reason, _ = snipe.evaluate_job(senior_job, settings)
    assert passed is False
    assert "Requires 3+ years" in reason or "EXPERIENCE_TOO_HIGH" in reason


def test_snipe_cli_args():
    import snipe
    parser = snipe.build_parser()
    args = parser.parse_args(["--minutes", "30", "--ats-hours", "12", "--max-applicants", "50", "--tier", "all", "--output", "TEST_REPORT.md"])
    assert args.minutes == 30
    assert args.ats_hours == 12
    assert args.max_applicants == 50
    assert args.tier == "all"
    assert args.output == "TEST_REPORT.md"


def test_fresher_roles_allowed_and_internships_blocked():
    from jobspy.matcher import evaluate_job_match
    # Fresher role should not be blocked as internship
    job_fresher = {
        "title": "Software Engineer (Fresher)",
        "description": "Looking for freshers with good knowledge of Python, React, and Node.js. 0-1 years of experience."
    }
    res_fresher = evaluate_job_match(job_fresher)
    assert res_fresher["match_status"] == "MATCH"
    assert res_fresher["experience_match"] is True

    # Real internship must still be 100% blocked
    job_intern = {
        "title": "Software Engineer Trainee / Intern",
        "description": "6 months internship opportunity with stipend."
    }
    res_intern = evaluate_job_match(job_intern)
    assert res_intern["match_status"] == "INTERNSHIP_EXCLUDED"


def test_senior_exp_pattern_anchoring():
    import filters as watcher_filters
    from jobspy.matcher import is_experience_valid as matcher_exp_valid

    # Company bio with "10+ years" should NOT falsely reject 0-2 YoE candidate
    bio_text = "Founded in 2012, our company has 10+ years of domain experience. We are seeking a Junior Developer with 1-2 years experience in Python and FastAPI."
    assert watcher_filters.is_experience_valid(bio_text) is True
    assert matcher_exp_valid(bio_text) is True

    # True senior requirements SHOULD be rejected
    senior_req_1 = "Candidate must have minimum 4 years of experience building distributed systems."
    senior_req_2 = "We require at least 5 years of experience in production environments."
    assert watcher_filters.is_experience_valid(senior_req_1) is False
    assert matcher_exp_valid(senior_req_1) is False
    assert watcher_filters.is_experience_valid(senior_req_2) is False
    assert matcher_exp_valid(senior_req_2) is False


def test_cross_board_deduplication(tmp_path):
    from state_store import StateStore
    from models import make_job

    st_path = tmp_path / "test_cross_seen.json"
    store = StateStore(st_path)

    job_li = make_job(
        source="LinkedIn",
        title="Software Engineer - Python",
        company="Google India Pvt. Ltd.",
        url="https://linkedin.com/jobs/view/111",
        description="Python backend role.",
    )
    job_gh = make_job(
        source="Greenhouse",
        title="Software Engineer (Python)",
        company="Google, Inc.",
        url="https://boards.greenhouse.io/google/jobs/222",
        description="Python role on greenhouse.",
    )

    assert not store.is_seen(job_li)
    store.mark_seen(job_li)
    store.save()

    # Second job from Greenhouse has different source, ID, and URL, but same company & title
    assert store.is_seen(job_gh, cross_board=True, days=7) is True
    assert store.is_seen(job_gh, cross_board=False) is False


def test_ashby_source_parsing():
    from sources import ashby_source
    mock_data = {
        "jobs": [
            {
                "id": "ashby-uuid-1",
                "title": "Software Engineer - Backend",
                "department": "Engineering",
                "team": "Core",
                "employmentType": "FullTime",
                "location": "Remote - India",
                "secondaryLocations": [{"location": "Bengaluru, India"}],
                "publishedAt": "2026-11-29T06:00:00.000Z",
                "isRemote": True,
                "jobUrl": "https://jobs.ashbyhq.com/linear/ashby-uuid-1",
                "descriptionPlain": "We are looking for a Python and Node backend engineer.",
            }
        ]
    }
    jobs = ashby_source.parse(mock_data, "linear")
    assert len(jobs) == 1
    j = jobs[0]
    assert j["source"] == "Ashby"
    assert j["title"] == "Software Engineer - Backend"
    assert j["company"] == "Linear"
    assert "India" in j["location"]
    assert j["is_remote"] is True
    assert j["url"] == "https://jobs.ashbyhq.com/linear/ashby-uuid-1"


def test_notifier_graceful_fallback():
    from jobspy.notifier import notify_new_jobs
    dummy_jobs = [
        {
            "company": "FastTech",
            "title": "Backend Engineer",
            "url": "https://example.com/fasttech/1",
            "posted_at_display": "15m ago",
            "applicants": 12,
            "match_score": 85,
        }
    ]
    # Without env vars configured, should gracefully return False without raising exceptions
    res = notify_new_jobs(dummy_jobs)
    assert isinstance(res, dict)
    assert "discord" in res
    assert "telegram" in res
    assert "desktop" in res
    assert res["discord"] is False
    assert res["telegram"] is False


def test_consolidator_keeps_date_only_jobs_out_of_recent_views():
    import consolidate_jobs

    date_only = {
        "posted_at": "2026-10-03T00:00:00+00:00",
        "date_status": "date_only",
    }
    exact_time = {
        "posted_at": "2026-10-03T11:59:00+00:00",
        "date_status": "known",
    }
    assert consolidate_jobs.parse_job_timestamp(date_only) == 0.0
    assert consolidate_jobs.parse_job_timestamp(exact_time) > 0.0


def test_freshness_rejects_past_calendar_dates():
    import filters
    from config import load_settings
    from datetime import datetime, timezone
    from models import make_job

    settings = load_settings().with_(freshness_minutes=120, strict_freshness=True)
    now = datetime(2026, 11, 29, 16, 0, tzinfo=timezone.utc)

    # Job posted on 2026-10-09 (over 50 days old) must return "old", NEVER "unknown" or "fresh"
    old_job = make_job("Indeed", "Software Engineer", "Aptiv", "https://in.indeed.com/viewjob?jk=123", posted="2026-10-09")
    assert filters.freshness(old_job, settings, now) == "old"
    assert filters.evaluate(old_job, settings, now) == "old"


def test_forward_deployed_engineer_role_recognized():
    from jobspy.matcher import evaluate_job_match
    job_fde = {
        "title": "Forward Deployed Engineer",
        "description": "Looking for a Forward Deployed Engineer with Python, React, and FastAPI experience to work on customer deployments. 1-2 years experience required."
    }
    res = evaluate_job_match(job_fde)
    assert res["match_status"] == "MATCH"
    assert res["experience_match"] is True
    assert res["match_score"] >= 60


def test_aiml_engineer_role_recognized():
    from jobspy.matcher import evaluate_job_match
    job_aiml = {
        "title": "AI/ML Engineer - Python & LLMs",
        "description": "Seeking an AI/ML Engineer with experience in Python, PyTorch, LangChain, RAG, and LLM orchestration. 1 year experience."
    }
    res = evaluate_job_match(job_aiml)
    assert res["match_status"] == "MATCH"
    assert res["experience_match"] is True
    assert res["match_score"] >= 60


def test_indeed_naukri_today_date_only_fresh():
    import filters
    from config import load_settings
    from datetime import datetime, timezone
    from models import make_job

    settings = load_settings().with_(freshness_minutes=60, strict_freshness=True)
    now = datetime(2026, 11, 30, 16, 0, tzinfo=timezone.utc)

    # Today's date-only jobs from Indeed and Naukri must return "fresh"
    indeed_today = make_job("Indeed", "Software Engineer", "Talentworq", "https://in.indeed.com/viewjob?jk=today1", posted="2026-11-30")
    naukri_today = make_job("Naukri", "Backend Developer", "TechCorp", "https://www.naukri.com/job/today2", posted="2026-11-30")

    assert filters.freshness(indeed_today, settings, now) == "fresh"
    assert filters.freshness(naukri_today, settings, now) == "fresh"


def test_indeed_naukri_past_date_only_old():
    import filters
    from config import load_settings
    from datetime import datetime, timezone
    from models import make_job

    settings = load_settings().with_(freshness_minutes=240, strict_freshness=True)
    now = datetime(2026, 11, 30, 16, 0, tzinfo=timezone.utc)

    # Past date from Indeed must return "old"
    indeed_old = make_job("Indeed", "Software Engineer", "Aptiv", "https://in.indeed.com/viewjob?jk=old1", posted="2026-10-09")
    naukri_old = make_job("Naukri", "Software Engineer", "OldCo", "https://www.naukri.com/job/old2", posted="2026-10-09")

    assert filters.freshness(indeed_old, settings, now) == "old"
    assert filters.freshness(naukri_old, settings, now) == "old"


def test_snipe_ats_hours_flag():
    import snipe
    parser = snipe.build_parser()
    args = parser.parse_args(["--minutes", "240", "--ats-hours", "168", "--max-applicants", "100"])
    assert args.minutes == 240
    assert args.ats_hours == 168
    assert args.max_applicants == 100
    assert "greenhouse" in snipe.ATS_SOURCES
    assert "lever" in snipe.ATS_SOURCES
    assert "ashby" in snipe.ATS_SOURCES
    assert "yc" in snipe.ATS_SOURCES


def test_red_sources_disabled_by_default():
    import config
    import snipe

    # Dead/low-value sources must be disabled by default
    assert config.ENABLED_SOURCES.get("naukri") is False
    assert config.ENABLED_SOURCES.get("wwr") is False
    assert config.ENABLED_SOURCES.get("remotive") is False
    assert config.ENABLED_SOURCES.get("jobicy") is False

    # High-value sources must remain enabled
    assert config.ENABLED_SOURCES.get("linkedin") is True
    assert config.ENABLED_SOURCES.get("indeed") is True
    assert config.ENABLED_SOURCES.get("himalayas") is True
    assert config.ENABLED_SOURCES.get("greenhouse") is True
    assert config.ENABLED_SOURCES.get("lever") is True
    assert config.ENABLED_SOURCES.get("ashby") is True
    assert config.ENABLED_SOURCES.get("yc") is True
    assert config.ENABLED_SOURCES.get("hn") is True
    assert config.ENABLED_SOURCES.get("remoteok") is True

    # snipe.get_active_sources should exclude disabled sources
    settings = config.load_settings()
    parser = snipe.build_parser()
    args = parser.parse_args([])
    active = snipe.get_active_sources(args, settings)
    assert "naukri" not in active
    assert "wwr" not in active
    assert "remotive" not in active
    assert "jobicy" not in active
    assert "linkedin" in active
    assert "indeed" in active
    assert "greenhouse" in active


def test_per_source_freshness_windows():
    import filters
    from config import load_settings
    from datetime import datetime, timezone, timedelta
    from models import make_job

    settings = load_settings().with_(
        freshness_minutes=60,
        per_source_freshness=True,
        strict_freshness=True,
    )
    now = datetime(2026, 11, 30, 16, 0, tzinfo=timezone.utc)

    # 1. High velocity source (LinkedIn): 2 hours ago is OLD (> 60m)
    li_old = make_job("LinkedIn", "Software Engineer", "Acme", "https://linkedin.com/jobs/view/1",
                      posted=(now - timedelta(hours=2)).isoformat())
    assert filters.freshness(li_old, settings, now) == "old"

    # 2. ATS source (Greenhouse): 4 days ago is FRESH (< 7 days / 168h)
    gh_4d = make_job("Greenhouse", "Software Engineer", "Groww", "https://boards.greenhouse.io/groww/jobs/1",
                     posted=(now - timedelta(days=4)).isoformat())
    assert filters.freshness(gh_4d, settings, now) == "fresh"

    # 8 days ago is OLD (> 7 days / 168h)
    gh_8d = make_job("Greenhouse", "Software Engineer", "Groww", "https://boards.greenhouse.io/groww/jobs/2",
                     posted=(now - timedelta(days=8)).isoformat())
    assert filters.freshness(gh_8d, settings, now) == "old"

    # 3. Hacker News: 15 days ago is FRESH (< 30 days / 720h)
    hn_15d = make_job("Hacker News", "Python Engineer", "StartupHN", "https://news.ycombinator.com/item?id=1",
                      posted=int((now - timedelta(days=15)).timestamp()))
    assert filters.freshness(hn_15d, settings, now) == "fresh"

    # 35 days ago is OLD (> 30 days / 720h)
    hn_35d = make_job("Hacker News", "Python Engineer", "StartupHN", "https://news.ycombinator.com/item?id=2",
                      posted=int((now - timedelta(days=35)).timestamp()))
    assert filters.freshness(hn_35d, settings, now) == "old"

    # 4. RemoteOK: 5 days ago is FRESH (< 7 days / 168h)
    rok_5d = make_job("Remote OK", "React Developer", "RemoteCo", "https://remoteok.com/l/1",
                      posted=(now - timedelta(days=5)).isoformat())
    assert filters.freshness(rok_5d, settings, now) == "fresh"

    # 9 days ago is OLD (> 7 days / 168h)
    rok_9d = make_job("Remote OK", "React Developer", "RemoteCo", "https://remoteok.com/l/2",
                      posted=(now - timedelta(days=9)).isoformat())
    assert filters.freshness(rok_9d, settings, now) == "old"


def test_non_tech_titles_blocked():
    import filters
    from config import load_settings
    from jobspy.matcher import evaluate_job_match, NON_TECH_TITLES

    settings = load_settings()

    # Leaked titles from live run must be strictly rejected
    leaks = [
        "Sales Specialist Identity, India",
        "Renewal Sales Specialist",
        "Customer Support Specialist ll",
        "Founding Sales (Founding AE)",
        "Senior Account Executive",
        "Talent Acquisition Partner",
        "Marketing Manager",
        "Business Development Representative",
        "Human Resources Coordinator",
        "Finance Analyst",
        "Legal Counsel",
        "Operations Manager",
    ]

    for title in leaks:
        job = {"title": title, "source": "Greenhouse", "description": "Looking for candidates."}
        # 1. filters.is_non_tech must flag as non-tech
        assert filters.is_non_tech(job) is True, f"Failed to flag non-tech: {title}"
        # 2. filters.title_excluded must reject
        assert filters.title_excluded(title, settings) is True, f"Failed title_excluded: {title}"
        # 3. matcher.evaluate_job_match must reject
        res = evaluate_job_match(job)
        assert res["match_status"] == "NON_TECH_EXCLUDED", f"Matcher failed to reject: {title}"

    # Legitimate engineering/AI roles must NOT be blocked
    legit_roles = [
        "Software Engineer",
        "Forward Deployed Engineer",
        "AI/ML Engineer",
        "Machine Learning Engineer",
        "Full Stack Developer",
        "Backend Developer",
        "Python Developer",
        "Site Reliability / Gitops Engineer",
    ]

    for role in legit_roles:
        job = {"title": role, "source": "Greenhouse", "description": "Python, React, FastAPI."}
        assert filters.is_non_tech(job) is False, f"False positive rejection: {role}"
        assert filters.title_excluded(role, settings) is False, f"False positive in title_excluded: {role}"


def test_poll_interval_alias():
    import watcher
    import snipe

    w_args = watcher.build_parser().parse_args(
        ["--poll-interval", "1800", "--minutes", "60", "--ats-hours", "72", "--max-applicants", "100"]
    )
    assert w_args.interval == 1800
    assert w_args.minutes == 60
    assert w_args.ats_hours == 72
    assert w_args.max_applicants == 100

    s_args = snipe.build_parser().parse_args(["--poll-interval", "900", "--loop"])
    assert s_args.interval == 900
    assert s_args.loop is True


def test_strict_stage1_whitelist_and_spam_blocks():
    import snipe
    import watcher
    from config import load_settings
    from models import make_job
    from jobspy.matcher import evaluate_job_match

    settings = load_settings().with_(freshness_minutes=120, max_applicants=100, min_match_score=65)

    # 1. Spam / AI-trainer gigs & non-software titles MUST be rejected
    rejected_cases = [
        ("Mercor", "AI Developer - Fully Remote | Up to $140/hr", "Train AI models with RLHF."),
        ("Mercor", "Software Engineer (AI Trainer)", "Evaluate AI responses hourly."),
        ("Outlier", "Coding Evaluator", "Freelance Python reviewer."),
        ("DataAnnotation", "Python Programmer - AI Trainer", "Model training and annotation."),
        ("Acme Manufacturing", "Gearset Design", "CAD modeling for mechanical gearset."),
        ("CNC Works", "VMC Programmer", "3-axis VMC machining programmer."),
        ("QA Labs", "QI Engineer with Playwright", "Test automation using Playwright."),
        ("Johnson Controls", "Oracle CPQ Specialist", "CPQ pricing configuration."),
        ("Wipro", "Tools Consultant L1", "Enterprise tool advisory."),
        ("bp", "Data Advisor", "Advisory role."),
        ("BT Group", "Technical Management Professional", "Technical management."),
        ("WebCo", "SEO Specialist", "Search engine optimization."),
    ]
    for company, title, desc in rejected_cases:
        job = make_job(
            "LinkedIn", title, company, f"https://example.com/{abs(hash((company, title)))}",
            location="India", posted="10 minutes ago", description=desc, applicants=10,
        )
        s1_ok, s1_reason = snipe.evaluate_stage_1(job, settings)
        assert s1_ok is False, f"Stage 1 failed to reject: {company} - {title}"
        w_ok, _ = watcher.evaluate_job(job, settings)
        assert w_ok is False, f"watcher.py failed to reject: {company} - {title}"
        m_res = evaluate_job_match(job)
        assert m_res["match_status"] != "MATCH", f"matcher.py failed to reject: {company} - {title}"

    # 2. Target engineering / AI roles MUST pass Stage 1, Stage 2, and matcher
    passing_titles = [
        "Full Stack AI Engineer",
        "React Native Developer",
        "Software Engineer - AI",
    ]
    for idx, title in enumerate(passing_titles):
        job = make_job(
            "LinkedIn", title, "RealTech", f"https://example.com/pass/{idx}",
            location="Bengaluru, India", posted="15 minutes ago",
            description="Building production systems with Python, React, TypeScript, Node.js, FastAPI, AI/ML. 1-2 years experience.",
            applicants=12,
        )
        passed, reason, _ = snipe.evaluate_job(job, settings)
        assert passed is True, f"snipe failed to pass {title}: {reason}"
        w_passed, w_reason = watcher.evaluate_job(job, settings)
        assert w_passed is True, f"watcher failed to pass {title}: {w_reason}"
        m_res = evaluate_job_match(job)
        assert m_res["match_status"] == "MATCH", f"matcher failed to pass {title}: {m_res}"


def test_remote_usa_rejected_and_min_score_65():
    import snipe
    import filters
    from config import load_settings
    from models import make_job

    settings = load_settings().with_(freshness_minutes=1440, max_applicants=100)
    assert settings.min_match_score == 65
    assert snipe.build_parser().parse_args([]).min_score == 65

    # Remote - USA must be rejected in Stage 2 location checks (e.g. Coinbase)
    us_remote_job = make_job(
        "Greenhouse", "Software Engineer-1", "Coinbase",
        "https://www.coinbase.com/careers/positions/123",
        location="Remote - USA", posted="1 hour ago",
        description="1-2 years Python backend engineering.", is_remote=True,
    )
    assert filters.location_ok(us_remote_job, settings) is False
    passed, reason, _ = snipe.evaluate_job(us_remote_job, settings)
    assert passed is False
    assert "Ineligible region" in reason

    # Score below 65 (e.g. 50) must be rejected
    low_score_job = make_job(
        "Greenhouse", "Software Engineer", "Startup",
        "https://boards.greenhouse.io/startup/jobs/1",
        location="Remote", posted="2 days ago",
        description="Python backend role.", is_remote=True,
    )
    # Force freshness_minutes=1440 -> posted 2 days ago is old; test direct score gate with 7d window and score=50
    settings_7d = settings.with_(freshness_minutes=168 * 60)
    # Title keyword (+50) + non-India location (+0) + fresh (+15) = 65; test explicit unknown-date or non-fresh score=50
    settings_no_strict = settings_7d.with_(strict_freshness=False)
    low_score_no_date = make_job(
        "Greenhouse", "Software Engineer", "Startup",
        "https://boards.greenhouse.io/startup/jobs/2",
        location="Remote", posted=None,
        description="Python backend role.", is_remote=True,
    )
    assert filters.score_job(low_score_no_date, settings_no_strict) == 50
    passed_low, reason_low, _ = snipe.evaluate_job(low_score_no_date, settings_no_strict)
    assert passed_low is False
    assert "Score below threshold" in reason_low


def test_himalayas_multi_country_location_normalization():
    from sources import himalayas_source
    import output

    many_countries = ["Australia", "Canada", "Germany", "India", "UK", "USA", "Singapore"]
    (h,) = himalayas_source.parse({
        "jobs": [{
            "title": "Full Stack AI Engineer",
            "companyName": "GlobalCo",
            "applicationLink": "https://himalayas.app/j/multi",
            "pubDate": 1790000000,
            "locationRestrictions": many_countries,
        }]
    })
    assert h["location"] == "Global / India (Remote)"
    assert output.normalize_location(", ".join(many_countries)) == "Global / India (Remote)"
    assert output.normalize_location("India, UAE") == "India, UAE"


def test_hn_location_parsing_and_geo_filtering():
    import snipe
    import filters
    from config import load_settings
    from sources import hn_source
    from datetime import datetime, timezone

    settings = load_settings().with_(freshness_minutes=720 * 60, max_applicants=100, min_match_score=65)
    now_ts = int(datetime.now(timezone.utc).timestamp())

    # 1. Verify HN location extracts ONLY header pipe segment (<= 60 chars), never comment body
    long_body = "We are a fast-growing startup building distributed AI agents using Python, FastAPI, React, and PostgreSQL. " * 4
    data = {
        "hits": [
            {
                "objectID": "9001",
                "parent_id": 100,
                "created_at_i": now_ts - 3600,
                "comment_text": f"USStartup | Software Engineer | Remote (US) | Full-time<p>{long_body}",
            },
            {
                "objectID": "9002",
                "parent_id": 100,
                "created_at_i": now_ts - 3600,
                "comment_text": f"CanCo | Backend Engineer | Remote(Canada) | Full-time<p>{long_body}",
            },
            {
                "objectID": "9003",
                "parent_id": 100,
                "created_at_i": now_ts - 3600,
                "comment_text": f"UKCo | Full Stack Engineer | London, UK | ONSITE<p>{long_body}",
            },
            {
                "objectID": "9004",
                "parent_id": 100,
                "created_at_i": now_ts - 3600,
                "comment_text": f"EmeaCo | Python Developer | AMER or EMEA | Remote<p>{long_body}",
            },
            {
                "objectID": "9005",
                "parent_id": 100,
                "created_at_i": now_ts - 3600,
                "comment_text": f"NoVisaCo | Software Engineer | Remote | Full-time<p>No visa sponsorship available. {long_body}",
            },
            {
                "objectID": "9006",
                "parent_id": 100,
                "created_at_i": now_ts - 3600,
                "comment_text": f"GlobalCo | Full Stack AI Engineer | Remote (Worldwide / India) | Full-time<p>{long_body}",
            },
        ]
    }
    parsed = hn_source.parse(data, 100)
    assert len(parsed) == 6
    for j in parsed:
        assert len(j["location"]) <= 60, f"HN location exceeded 60 chars: {j['location']}"
        assert "fast-growing startup" not in j["location"]

    # Non-India restricted HN posts MUST be rejected by Stage 2 location_ok
    for idx in range(5):
        assert filters.location_ok(parsed[idx], settings) is False, f"Failed to reject geo-restricted HN post: {parsed[idx]['location']}"
        passed, reason, _ = snipe.evaluate_job(parsed[idx], settings)
        assert passed is False

    # Worldwide / India HN post MUST pass
    assert filters.location_ok(parsed[5], settings) is True
    passed_ok, reason_ok, _ = snipe.evaluate_job(parsed[5], settings)
    assert passed_ok is True, f"Worldwide/India HN post should pass: {reason_ok}"


def test_additional_spam_and_non_target_titles_rejected():
    import snipe
    import watcher
    from config import load_settings
    from models import make_job
    from jobspy.matcher import evaluate_job_match

    settings = load_settings().with_(freshness_minutes=120, max_applicants=100, min_match_score=65)

    blocked_cases = [
        ("Mercor", "Software Engineer"),
        ("Invisible Technologies", "Python Developer"),
        ("Outlier", "AI Engineer"),
        ("DataAnnotation", "Full Stack Developer"),
        ("TechCorp", "VMC Programmer"),
        ("MediaCo", "AI CONTENT CREATOR"),
        ("ConsultCo", "Project Leader"),
        ("ResearchLab", "Applied AI Researcher (Phd)"),
        ("FinTech", "Flexcube Developer"),
        ("LegacyBank", "Mainframe Developer"),
        ("HealthCo", "Radiology Software Analyst"),
        ("BioStats", "Statistical Programmer"),
        ("CorpIT", "Business Analyst"),
        ("Enterprise", "Workplace Technology Engineer"),
    ]
    for company, title in blocked_cases:
        job = make_job(
            "LinkedIn", title, company,
            f"https://example.com/blocked/{abs(hash((company, title)))}",
            location="India", posted="10 minutes ago",
            description="Python, React, AI/ML experience.", applicants=10,
        )
        s1_ok, _ = snipe.evaluate_stage_1(job, settings)
        assert s1_ok is False, f"snipe Stage 1 failed to reject: {company} - {title}"
        w_ok, _ = watcher.evaluate_job(job, settings)
        assert w_ok is False, f"watcher failed to reject: {company} - {title}"
        m_res = evaluate_job_match(job)
        assert m_res["match_status"] != "MATCH", f"matcher failed to reject: {company} - {title}"


