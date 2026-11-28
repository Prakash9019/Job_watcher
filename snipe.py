"""
snipe.py - Single-command ultra-fresh job sniping runner.

Optimized for:
  - < 1 hour / 2 hours freshness window
  - < 100 applicants (early applicant advantage)
  - Strict 0-2 YoE (strictly no 3+ YoE, no senior/lead/staff)
  - Zero internships (no trainees, interns, freshers, co-op)
  - Zero excluded technologies (.NET, C#, PHP, Angular, Flutter, Ruby, Salesforce, QA, etc.)
  - Two-stage deterministic filtering (zero paid LLM/API keys required)
  - Fast-Tier scraping (LinkedIn, Naukri, Indeed, Greenhouse, Lever)

Usage:
  python snipe.py                               # Fast tier, 60m freshness, <100 applicants
  python snipe.py --minutes 30                  # 30-minute ultra-fresh sniping
  python snipe.py --max-applicants 50           # Early applicants only (< 50)
  python snipe.py --tier all                    # Run both fast and slow tiers
  python snipe.py --sources linkedin,naukri     # Run specific sources
  python snipe.py --loop --interval 1800        # Continuous polling loop
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Add directories to sys.path
ROOT_DIR = Path(__file__).resolve().parent
WATCHER_DIR = ROOT_DIR / "remote-job-watcher"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(WATCHER_DIR) not in sys.path:
    sys.path.insert(0, str(WATCHER_DIR))

import config
import filters
from sources import Context, registry, ALL_SOURCE_NAMES
from state_store import StateStore
from jobspy.matcher import evaluate_job_match


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Ultra-fresh (< 1h / < 100 apps) job sniping runner.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--minutes", "-m", type=int, default=60, help="Freshness window in minutes")
    p.add_argument("--max-applicants", "-a", type=int, default=100, help="Reject jobs with >= N applicants")
    p.add_argument("--tier", "-t", choices=["fast", "slow", "all"], default="fast", help="Scraping source tier")
    p.add_argument("--sources", "-s", help="Comma-separated subset of sources to query")
    p.add_argument("--output", "-o", default="CONSOLIDATED_JOBS_1H.md", help="Markdown output report path")
    p.add_argument("--min-score", type=int, default=30, help="Minimum relevance score")
    p.add_argument("--loop", action="store_true", help="Poll continuously in a loop")
    p.add_argument("--interval", type=int, default=1800, help="Seconds between cycles in loop mode")
    p.add_argument("--reset-state", action="store_true", help="Reset seen jobs cache before running")
    return p


def get_active_sources(args, settings) -> list[str]:
    reg = registry()
    if args.sources:
        selected = [s.strip().lower() for s in args.sources.split(",") if s.strip()]
        valid = [s for s in selected if s in reg]
        invalid = [s for s in selected if s not in reg]
        if invalid:
            print(f"Warning: Unknown sources ignored: {', '.join(invalid)}")
        return valid

    if args.tier == "fast":
        names = config.FAST_TIER_SOURCES
    elif args.tier == "slow":
        names = config.SLOW_TIER_SOURCES
    else:
        names = ALL_SOURCE_NAMES

    return [s for s in names if settings.enabled.get(s, True) and s in reg]


def evaluate_job(job: dict, settings, now=None) -> tuple[bool, str, dict]:
    """
    Two-stage strict candidate evaluation:
    Returns (passed: bool, reason: str, match_details: dict)
    """
    title = job.get("title", "")
    desc = job.get("description", "")

    # Stage 1: Card-level checks (0 network requests)
    if filters.is_internship(job):
        return False, "Internship / Trainee excluded", {}

    if filters.is_excluded_skill(job, settings):
        return False, "Excluded technology stack (.NET, C#, PHP, Angular, Flutter, etc.)", {}

    if filters.title_excluded(title, settings):
        return False, "Excluded title / seniority keyword", {}

    # Stage 2: Detail-level checks
    if filters.description_requires_more_experience(desc, settings.max_experience_years):
        return False, "Requires 3+ years experience", {}

    if filters.applicant_count_exceeded(job, settings):
        apps = job.get("applicants")
        return False, f"Applicant count exceeded ({apps} >= {settings.max_applicants})", {}

    # Freshness check
    f_status = filters.freshness(job, settings, now)
    if f_status == "old":
        return False, "Exceeds freshness window", {}
    if f_status == "unknown" and settings.strict_freshness:
        return False, "Unknown posting date (strict freshness)", {}

    # Strict matcher check
    match_eval = evaluate_job_match(job)
    if match_eval.get("match_status") != "MATCH":
        reasons = match_eval.get("reasons", ["Does not match candidate profile"])
        return False, reasons[0], match_eval

    # Scoring
    score = filters.score_job(job, settings, now)
    job["match_score"] = score
    if score < settings.min_match_score:
        return False, f"Score below threshold ({score} < {settings.min_match_score})", match_eval

    return True, "Passed", match_eval


def run_snipe_cycle(args, settings, state: StateStore, reg: dict) -> list[dict]:
    active_sources = get_active_sources(args, settings)
    now = datetime.now(timezone.utc)
    ctx = Context(state=state, log=lambda m: print(f"  {m}", flush=True))

    print(f"\n[{now.strftime('%Y-%m-%d %H:%M:%S UTC')}] Starting Snipe Cycle")
    print(f"  Tier: {args.tier.upper()} | Freshness: <= {settings.freshness_minutes}m | Max Apps: < {settings.max_applicants}")
    print(f"  Active Sources ({len(active_sources)}): {', '.join(active_sources)}\n")

    new_matches = []
    stats = {"queried": 0, "total_raw": 0, "passed_filter": 0, "already_seen": 0, "new": 0, "failed_sources": []}

    for name in active_sources:
        stats["queried"] += 1
        print(f"--> Querying {name}...", flush=True)
        try:
            fetcher = reg[name]
            raw_jobs = fetcher(settings, ctx)
            stats["total_raw"] += len(raw_jobs)
            print(f"    Fetched {len(raw_jobs)} raw results from {name}")
        except Exception as exc:
            stats["failed_sources"].append(name)
            print(f"    FAILED {name}: {type(exc).__name__}: {exc}", flush=True)
            continue

        for job in raw_jobs:
            passed, reason, match_eval = evaluate_job(job, settings, now)
            if not passed:
                continue

            stats["passed_filter"] += 1

            if state.is_seen(job):
                stats["already_seen"] += 1
                state.mark_seen(job)  # update last_seen_at
            else:
                state.mark_seen(job)
                stats["new"] += 1
                job["match_details"] = match_eval
                new_matches.append(job)

    state.save()

    print("\n" + "=" * 80)
    print(f"Cycle Stats: Queried: {stats['queried']} | Raw Jobs: {stats['total_raw']} | "
          f"Passed Filter: {stats['passed_filter']} | Already Seen: {stats['already_seen']} | Brand New: {stats['new']}")
    if stats["failed_sources"]:
        print(f"Failed sources: {', '.join(stats['failed_sources'])}")
    print("=" * 80 + "\n")

    return new_matches


def write_markdown_report(new_jobs: list[dict], output_path: Path, args, settings):
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    
    lines = [
        f"# 🎯 Sniper Job Report (< {args.minutes}m / < {args.max_applicants} Apps)",
        f"",
        f"**Generated:** {now_str}  ",
        f"**Window:** Last {args.minutes} minutes  ",
        f"**Applicant Cap:** < {args.max_applicants} applicants  ",
        f"**Candidate Experience:** 0–2 Years (Strictly no 3+ YoE / Senior / Staff / Lead)  ",
        f"**Internships:** Strictly Zero (All internships & trainees excluded)  ",
        f"**Excluded Tech:** .NET, C#, PHP, Angular, Flutter, Ruby, Salesforce, SAP, QA  ",
        f"**Tier:** {args.tier.upper()}  ",
        f"**New Matches Found:** {len(new_jobs)}  ",
        f"",
        "---",
        f"",
    ]

    if not new_jobs:
        lines.append(f"No brand-new matches found in the last {args.minutes} minutes matching your criteria. "
                     f"Will check again on the next run.")
    else:
        lines.append("| # | Company | Role | Location | Source | Posted | Applicants | Score | Direct Link |")
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for i, job in enumerate(new_jobs, 1):
            comp = (job.get("company") or "Unknown").replace("|", "-")
            role = (job.get("title") or "Unknown").replace("|", "-")
            loc = (job.get("location") or "Remote/Not specified").replace("|", "-")
            src = job.get("source", "Unknown")
            posted = job.get("posted_at_display") or "Recent"
            apps = job.get("applicants_display") or (str(job.get("applicants")) if job.get("applicants") is not None else "Unknown (< 100)")
            score = job.get("match_score", 0)
            url = job.get("url", "")
            lines.append(f"| {i} | **{comp}** | {role} | {loc} | {src} | {posted} | {apps} | {score} | [Apply Now]({url}) |")

        lines.extend([
            "",
            "### 💡 Sniping Tips",
            "- Being within the **first 25-100 applicants** increases recruiter review rate by 4x.",
            "- Tailor your intro to match Python / React / Node.js backend & frontend highlights.",
            "- Check company career pages via Greenhouse and Lever directly for zero-friction application.",
        ])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"📄 Report written to: {output_path.resolve()}")


def print_terminal_results(new_jobs: list[dict], args):
    if not new_jobs:
        print(f"ℹ️  No new matches in the last {args.minutes} minutes. Everything up to date!\n")
        return

    print("=" * 105)
    print(f"🎯 BRAND NEW MATCHES ({len(new_jobs)} roles found)")
    print("=" * 105)
    header = f"{'#':<3} {'Company':<22} {'Role':<32} {'Posted':<12} {'Applicants':<14} {'Apply Link'}"
    print(header)
    print("-" * 105)

    for i, job in enumerate(new_jobs, 1):
        comp = (job.get("company") or "Unknown")[:20]
        title = (job.get("title") or "Unknown")[:30]
        posted = (job.get("posted_at_display") or "Recent")[:10]
        apps = (job.get("applicants_display") or (str(job.get("applicants")) if job.get("applicants") is not None else "< 100"))[:12]
        url = job.get("url", "")
        print(f"{i:<3} {comp:<22} {title:<32} {posted:<12} {apps:<14} {url}")

    print("=" * 105 + "\n")


def main():
    parser = build_parser()
    args = parser.parse_args()

    # Load and configure settings
    settings = config.load_settings()
    settings = settings.with_(
        freshness_minutes=args.minutes,
        max_applicants=args.max_applicants,
        tier=args.tier,
        min_match_score=args.min_score,
        strict_freshness=True,
    )

    reg = registry()
    state = StateStore(settings.state_file)

    if args.reset_state:
        print("Resetting seen jobs cache...")
        state.reset()

    output_path = ROOT_DIR / args.output

    while True:
        try:
            new_jobs = run_snipe_cycle(args, settings, state, reg)
            print_terminal_results(new_jobs, args)
            write_markdown_report(new_jobs, output_path, args, settings)
        except Exception as exc:
            print(f"Error during snipe cycle: {exc}", file=sys.stderr)

        if not args.loop:
            break

        print(f"Sleeping for {args.interval}s until next snipe cycle (Ctrl+C to stop)...")
        time.sleep(args.interval)

    return 0


if __name__ == "__main__":
    sys.exit(main())
