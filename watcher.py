"""
watcher.py - Unified Continuous Job Watcher & Live Terminal Sniping

Continuously monitors ALL 13 supported job sources:
  - LinkedIn, Indeed, Naukri, Greenhouse, Lever, Ashby,
  - Hacker News, Y Combinator, Himalayas, RemoteOK, Remotive, Jobicy, We Work Remotely

Filters strictly for:
  - 0-2 Years of Experience (Strictly no 3+ YoE / Senior / Staff / Lead)
  - Zero internships (All trainees & internships excluded; freshers preserved)
  - Zero excluded stacks (.NET, C#, PHP, Angular, Flutter, Ruby, Salesforce, SAP, QA)
  - Low applicant counts (< 100 applicants; unverified counts preserved)

When new jobs are found:
  - Displays clickable direct apply URLs in the terminal (Ctrl+Click to open)
  - Updates LIVE_JOBS_FEED.md with direct Markdown links
  - Dispatches Windows desktop toast notifications (via winotify) and Discord/Telegram
  - Automatically deduplicates against data/seen_jobs.json

Usage:
  python watcher.py                           # Continuous loop, checks every 5 mins, 2h window
  python watcher.py --hours 4                 # Check past 4 hours
  python watcher.py --hours 24                # Daily catchup scan (past 24h)
  python watcher.py --minutes 60              # Ultra-fresh sniping (past 60m)
  python watcher.py --max-applicants 50       # Low applicant threshold (< 50 apps)
  python watcher.py --once                    # Single scan, then exit
  python watcher.py --interval 300            # Poll every 300 seconds (5 mins)
  python watcher.py --sources linkedin,ashby  # Scan specific sources
"""
from __future__ import annotations

import argparse
import os
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Setup paths
ROOT_DIR = Path(__file__).resolve().parent
WATCHER_DIR = ROOT_DIR / "remote-job-watcher"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(WATCHER_DIR) not in sys.path:
    sys.path.insert(0, str(WATCHER_DIR))

import config
import filters
from output import normalize_location
from sources import Context, registry, ALL_SOURCE_NAMES
from state_store import StateStore
from jobspy.matcher import evaluate_job_match
from jobspy.notifier import notify_new_jobs

# Graceful shutdown handler
running = True

def handle_sigint(sig, frame):
    global running
    print("\n\n🛑 Received stop signal. Exiting Job Watcher gracefully...")
    running = False

signal.signal(signal.SIGINT, handle_sigint)
signal.signal(signal.SIGTERM, handle_sigint)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Unified continuous job watcher with live terminal links.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--hours", "-H", type=float, default=None, help="Freshness window in hours (e.g. 1, 2, 4, 24)")
    p.add_argument("--minutes", "-m", type=int, default=120, help="Freshness window in minutes for high-velocity sources (default: 120m / 2h)")
    p.add_argument("--ats-hours", type=int, default=168, help="Freshness window in hours for ATS & startup boards (Greenhouse, Lever, Ashby, YC; default: 168h = 7d)")
    p.add_argument("--hn-hours", type=int, default=720, help="Freshness window in hours for Hacker News monthly thread (default: 720h = 30d)")
    p.add_argument("--remoteok-hours", type=int, default=168, help="Freshness window in hours for RemoteOK (default: 168h = 7d)")
    p.add_argument("--max-applicants", "-a", type=int, default=100, help="Reject jobs with >= N applicants")
    p.add_argument("--interval", "--poll-interval", "-i", type=int, default=300, help="Polling interval in seconds between cycles (default: 300s / 5m)")
    p.add_argument("--sources", "-s", help="Comma-separated subset of sources to query")
    p.add_argument("--once", action="store_true", help="Run one scan cycle and exit (no continuous loop)")
    p.add_argument("--min-score", type=int, default=65, help="Minimum relevance score")
    p.add_argument("--output", "-o", default="LIVE_JOBS_FEED.md", help="Markdown output feed file")
    p.add_argument("--allow-unknown-dates", action="store_true", help="Allow postings where the date is unverified or missing")
    p.add_argument("--reset-state", action="store_true", help="Clear seen jobs cache before running")
    return p


ATS_STARTUP_SOURCES = {"greenhouse", "lever", "ashby", "yc"}


def get_source_freshness_minutes(name: str, args, settings) -> int:
    """Return the source-specific freshness window in minutes."""
    if name in ATS_STARTUP_SOURCES:
        hours = getattr(args, "ats_hours", None) or 168
        return hours * 60
    if name == "hn":
        hours = getattr(args, "hn_hours", None) or 720
        return hours * 60
    if name == "remoteok":
        hours = getattr(args, "remoteok_hours", None) or 168
        return hours * 60
    return settings.freshness_minutes


def get_active_sources(args, settings) -> list[str]:
    reg = registry()
    if args.sources:
        selected = [s.strip().lower() for s in args.sources.split(",") if s.strip()]
        return [s for s in selected if s in reg]
    return [s for s in ALL_SOURCE_NAMES if settings.enabled.get(s, False) and s in reg]


def evaluate_job(job: dict, settings, now=None) -> tuple[bool, str]:
    """Strict two-stage deterministic candidate evaluation."""
    title = job.get("title", "")
    desc = job.get("description", "")

    # Stage 1: Card-level checks
    if filters.company_excluded(job, settings):
        return False, "Blocked / AI-trainer spam company"
    if filters.is_internship(job):
        return False, "Internship / Trainee"
    if filters.is_excluded_skill(job, settings):
        return False, "Excluded stack (.NET/C#/PHP/Angular/Flutter)"
    if filters.is_non_tech(job):
        return False, "Non-technical / AI-trainer role"
    if filters.title_excluded(title, settings):
        return False, "Excluded title / Seniority"
    if not filters.is_target_role_title(job, settings):
        return False, "Title not in target engineering/AI whitelist"

    # Stage 2: Detail-level checks
    f_status = filters.freshness(job, settings, now)
    if f_status == "old":
        return False, "Exceeds freshness window"
    if f_status == "unknown" and settings.strict_freshness:
        return False, "Unknown posting date"

    if not filters.location_ok(job, settings):
        return False, "Ineligible region"

    if filters.description_requires_more_experience(desc, settings.max_experience_years):
        return False, "Requires 3+ years experience"

    if filters.is_excluded_skill(job, settings):
        return False, "Excluded technology stack in description"

    if filters.applicant_count_exceeded(job, settings):
        apps = job.get("applicants")
        return False, f"Applicant count exceeded ({apps} >= {settings.max_applicants})"

    match_eval = evaluate_job_match(job)
    if match_eval.get("match_status") != "MATCH":
        reasons = match_eval.get("reasons", ["Does not match profile"])
        return False, reasons[0]

    score = filters.score_job(job, settings, now)
    job["match_score"] = score
    if score < settings.min_match_score:
        return False, f"Score below threshold ({score} < {settings.min_match_score})"

    return True, "Passed"


def print_job_alert(job: dict, index: int, total: int):
    comp = job.get("company") or "Unknown Company"
    title = job.get("title") or "Unknown Role"
    source = job.get("source") or "Unknown"
    loc = normalize_location(job.get("location")) or "Remote / India"
    posted = job.get("posted_at_display") or "Recent"
    apps = job.get("applicants_display") or (str(job.get("applicants")) if job.get("applicants") is not None else "Unverified")
    score = job.get("match_score", "N/A")
    url = job.get("url", "")

    print("\n" + "╔" + "═" * 100 + "╗")
    print(f"║ 🎯 NEW MATCH [{index}/{total}] - {title[:60]:<60} ║")
    print("╠" + "═" * 100 + "╣")
    print(f"║  Company:    {comp:<84} ║")
    print(f"║  Role:       {title:<84} ║")
    print(f"║  Source:     {source:<20} Location: {loc[:50]:<52} ║")
    print(f"║  Posted:     {posted:<20} Applicants: {apps:<20} Score: {str(score):<16} ║")
    print(f"║                                                                                                    ║")
    print(f"║  👉 DIRECT APPLY LINK (Click or Ctrl+Click):                                                       ║")
    print(f"║     {url:<90} ║")
    print("╚" + "═" * 100 + "╝\n")


def append_to_markdown_feed(jobs: list[dict], output_path: Path, freshness_mins: int):
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    new_file = not output_path.exists() or output_path.stat().st_size == 0

    lines = []
    if new_file:
        lines.extend([
            f"# 🚀 Live Job Feed (0–2 YoE / Fresh Postings)",
            f"",
            f"**Automated Job Watcher Feed**  ",
            f"Candidate profile: 0-2 YoE (Python, React, Node, AI) | Zero Internships | No .NET/C#  ",
            f"",
            f"| Discovered | Company | Role | Source | Location | Posted | Applicants | Match Score | Apply URL |",
            f"|---|---|---|---|---|---|---|---|---|",
        ])

    for job in jobs:
        comp = (job.get("company") or "Unknown").replace("|", "-")
        role = (job.get("title") or "Unknown").replace("|", "-")
        src = job.get("source") or "Unknown"
        loc = (normalize_location(job.get("location")) or "Remote/India").replace("|", "-")
        posted = job.get("posted_at_display") or "Recent"
        apps = job.get("applicants_display") or (str(job.get("applicants")) if job.get("applicants") is not None else "Unverified")
        score = job.get("match_score", 0)
        url = job.get("url", "")
        lines.append(f"| {now_str} | **{comp}** | {role} | {src} | {loc} | {posted} | {apps} | {score} | [Apply Now]({url}) |")

    with output_path.open("a", encoding="utf-8") as f:
        f.write("\n" + "\n".join(lines) + "\n")


def run_watcher_cycle(active_sources, settings, state, reg, output_path: Path, args=None) -> list[dict]:
    now = datetime.now(timezone.utc)
    now_local = datetime.now().strftime("%H:%M:%S")

    ats_msg = f" (ATS: <= {args.ats_hours}h)" if args and args.ats_hours else ""
    print(f"\n{'=' * 80}")
    print(f"[{now_local}] 🔄 Scanning {len(active_sources)} sources (Freshness: <= {settings.freshness_minutes}m{ats_msg} | Max Apps: < {settings.max_applicants})")
    print(f"{'=' * 80}")

    new_jobs = []
    stats = {"fetched": 0, "passed": 0, "seen": 0, "new": 0}

    for name in active_sources:
        if not running:
            break
        print(f"  • Querying {name}...", end=" ", flush=True)
        fetcher = reg.get(name)
        if not fetcher:
            print("Not registered")
            continue

        window_mins = get_source_freshness_minutes(name, args, settings) if args else settings.freshness_minutes
        source_settings = settings.with_(freshness_minutes=window_mins, per_source_freshness=True)
        ctx = Context(state=state, log=lambda m: None)
        try:
            raw_jobs = fetcher(source_settings, ctx)
            print(f"Fetched {len(raw_jobs)} listings")
            stats["fetched"] += len(raw_jobs)
        except Exception as exc:
            print(f"FAILED ({type(exc).__name__})")
            continue

        for job in raw_jobs:
            if not running:
                break
            passed, reason = evaluate_job(job, source_settings, now)
            if not passed:
                continue
            stats["passed"] += 1

            if state.is_seen(job):
                stats["seen"] += 1
                state.mark_seen(job)
            else:
                state.mark_seen(job)
                new_jobs.append(job)
                stats["new"] += 1

    state.save()

    # Output results
    if new_jobs:
        print(f"\n🎉 FOUND {len(new_jobs)} NEW MATCHES! Displaying links below:\n")
        for i, job in enumerate(new_jobs, 1):
            print_job_alert(job, i, len(new_jobs))

        append_to_markdown_feed(new_jobs, output_path, settings.freshness_minutes)
        print(f"📝 Appended {len(new_jobs)} jobs to {output_path.resolve()}")

        # Dispatch Desktop & Instant alerts
        notify_new_jobs(new_jobs, max_items=5)
    else:
        print(f"\nℹ️  Cycle finished. Total scanned: {stats['fetched']} | Passed rules: {stats['passed']} | New: 0 (All previously seen or older than {settings.freshness_minutes}m).")

    return new_jobs


def main():
    parser = build_parser()
    args = parser.parse_args()

    # Determine freshness minutes
    if args.hours is not None:
        freshness_minutes = int(args.hours * 60)
    else:
        freshness_minutes = args.minutes

    # Load settings
    settings = config.load_settings()
    settings = settings.with_(
        freshness_minutes=freshness_minutes,
        max_applicants=args.max_applicants,
        min_match_score=args.min_score,
        strict_freshness=not args.allow_unknown_dates,  # Strictly reject old and unverified dates by default
    )

    reg = registry()
    state = StateStore(settings.state_file)
    output_path = ROOT_DIR / args.output

    if args.reset_state:
        print("Resetting seen jobs cache...")
        state.reset()

    active_sources = get_active_sources(args, settings)

    print("\n" + "═" * 80)
    print("🚀 JOB WATCHER INITIALIZED — REAL-TIME JOB SNIPING")
    print("═" * 80)
    print(f"  • Candidate Profile:   0–2 Years of Experience (Strict)")
    print(f"  • Policy:              Zero Internships (Freshers preserved) | No .NET, C#, PHP, Angular")
    print(f"  • Freshness Window:    Past {freshness_minutes} minutes ({freshness_minutes / 60:.1f} hours)")
    print(f"  • Applicant Cap:       < {settings.max_applicants} applicants (Unverified allowed)")
    print(f"  • Polling Interval:    Every {args.interval} seconds ({args.interval / 60:.1f} minutes)")
    print(f"  • Active Sources ({len(active_sources)}): {', '.join(active_sources)}")
    print(f"  • Live Feed File:      {output_path.name}")
    print(f"  • Mode:                {'Single Scan (--once)' if args.once else 'Continuous Loop (Press Ctrl+C to stop)'}")
    print("═" * 80 + "\n")

    cycle_count = 0
    while running:
        cycle_count += 1
        try:
            run_watcher_cycle(active_sources, settings, state, reg, output_path, args)
        except Exception as exc:
            print(f"❌ Error during watcher cycle: {exc}", file=sys.stderr)

        if args.once or not running:
            print("\n✅ Single run completed. Exiting.")
            break

        print(f"\n⏳ Sleeping for {args.interval}s until next check (Press Ctrl+C to stop)...", flush=True)
        for _ in range(args.interval):
            if not running:
                break
            time.sleep(1)

    return 0


if __name__ == "__main__":
    sys.exit(main())
