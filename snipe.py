"""
snipe.py - Single-command ultra-fresh job sniping runner.

Optimized for:
  - < 1 hour / 2 hours freshness window
  - < 100 applicants (early applicant advantage)
  - Strict 0-2 YoE (strictly no 3+ YoE, no senior/lead/staff)
  - Zero internships (no trainees, interns, freshers, co-op)
  - Zero excluded technologies (.NET, C#, PHP, Angular, Flutter, Ruby, Salesforce, QA, etc.)
  - Two-stage deterministic filtering (zero paid LLM/API keys required)
  - All enabled adapters (LinkedIn, Naukri, Indeed, ATS boards, HN, YC and remote boards)

Usage:
  python snipe.py                               # All enabled sources, 60m freshness, <100 applicants
  python snipe.py --minutes 30                  # 30-minute ultra-fresh sniping
  python snipe.py --max-applicants 50           # Early applicants only (< 50)
  python snipe.py --tier all                    # Run every enabled source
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
from output import normalize_location
from sources import Context, registry, ALL_SOURCE_NAMES
from state_store import StateStore
from jobspy.matcher import evaluate_job_match
from jobspy.notifier import notify_new_jobs


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="All-source ultra-fresh job sniping runner.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--minutes", "-m", type=int, default=60, help="Publication-age window in minutes for high-velocity sources (LinkedIn, Indeed, Himalayas)")
    p.add_argument("--ats-hours", type=int, default=168, help="Freshness window in hours for ATS & startup boards (Greenhouse, Lever, Ashby, YC; default 168h = 7d)")
    p.add_argument("--hn-hours", type=int, default=720, help="Freshness window in hours for Hacker News monthly hiring thread (default 720h = 30d)")
    p.add_argument("--remoteok-hours", type=int, default=168, help="Freshness window in hours for RemoteOK (default 168h = 7d)")
    p.add_argument("--max-applicants", "-a", type=int, default=100, help="Reject jobs with >= N applicants")
    p.add_argument("--tier", "-t", choices=["all"], default="all", help="All enabled, registered sources are always scanned")
    p.add_argument("--sources", "-s", help="Comma-separated subset of sources to query")
    p.add_argument("--output", "-o", default="CONSOLIDATED_JOBS_1H.md", help="Markdown output report path")
    p.add_argument("--min-score", type=int, default=65, help="Minimum relevance score")
    p.add_argument("--loop", action="store_true", help="Poll continuously in a loop")
    p.add_argument("--interval", "--poll-interval", type=int, default=1800, help="Seconds between cycles in loop mode")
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

    # Query only enabled adapters (disabled sources like naukri, wwr, remotive, jobicy are skipped by default)
    return [s for s in ALL_SOURCE_NAMES if settings.enabled.get(s, False) and s in reg]


ATS_STARTUP_SOURCES = {"greenhouse", "lever", "ashby", "yc"}
ATS_SOURCES = ATS_STARTUP_SOURCES
STAGE_2_CATEGORIES = ["Freshness", "Location", "Experience", "Skills", "Applicants", "Score"]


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


def evaluate_stage_1(job: dict, settings) -> tuple[bool, str]:
    """Stage 1: Card-level checks (0 network requests)."""
    title = job.get("title", "")
    if filters.company_excluded(job, settings):
        return False, "Blocked / AI-trainer spam company excluded"

    if filters.is_internship(job):
        return False, "Internship / Trainee excluded"

    if filters.is_excluded_skill(job, settings):
        return False, "Excluded technology stack (.NET, C#, PHP, Angular, Flutter, etc.)"

    if filters.is_non_tech(job):
        return False, "Non-technical / AI-trainer role excluded"

    if filters.title_excluded(title, settings):
        return False, "Excluded title / seniority keyword"

    if not filters.is_target_role_title(job, settings):
        return False, "Title does not match target engineering/AI whitelist"

    return True, "Passed Stage 1"


def evaluate_stage_2(job: dict, settings, now=None) -> tuple[bool, str, str, dict]:
    """Stage 2: Detail-level checks (experience, applicants, freshness, location, resume match).
    Returns: (passed: bool, drop_category: str, drop_reason: str, match_details: dict)
    """
    desc = job.get("description", "")

    # 1. Freshness check
    f_status = filters.freshness(job, settings, now)
    if f_status == "old":
        return False, "Freshness", "Exceeds freshness window", {}
    if f_status == "unknown" and settings.strict_freshness:
        return False, "Freshness", "Unknown posting date (strict freshness)", {}

    # 2. Location / Region eligibility check
    if not filters.location_ok(job, settings):
        return False, "Location", "Ineligible region or non-remote overseas role", {}

    # 3. Experience check
    if filters.description_requires_more_experience(desc, settings.max_experience_years):
        return False, "Experience", "Requires 3+ years experience", {}

    # 4. Excluded skills
    if filters.is_excluded_skill(job, settings):
        return False, "Skills", "Excluded technology stack in description", {}

    # 5. Applicant count
    if filters.applicant_count_exceeded(job, settings):
        apps = job.get("applicants")
        return False, "Applicants", f"Applicant count exceeded ({apps} >= {settings.max_applicants})", {}

    # 6. Resume matcher check
    match_eval = evaluate_job_match(job)
    if match_eval.get("match_status") != "MATCH":
        status = match_eval.get("match_status")
        reasons = match_eval.get("reasons", ["Does not match candidate profile"])
        cat = "Experience" if status == "EXPERIENCE_TOO_HIGH" else ("Skills" if status == "EXCLUDED_SKILL" else "Skills")
        return False, cat, reasons[0], match_eval

    # 7. Relevance scoring threshold
    score = filters.score_job(job, settings, now)
    job["match_score"] = score
    if score < settings.min_match_score:
        return False, "Score", f"Score below threshold ({score} < {settings.min_match_score})", match_eval

    return True, "Passed", "Passed", match_eval


def evaluate_job(job: dict, settings, now=None) -> tuple[bool, str, dict]:
    """Two-stage strict candidate evaluation (returns passed, reason, match_eval)."""
    s1_ok, s1_reason = evaluate_stage_1(job, settings)
    if not s1_ok:
        return False, s1_reason, {}
    s2_ok, _, s2_reason, match_eval = evaluate_stage_2(job, settings, now)
    return s2_ok, s2_reason, match_eval


def run_snipe_cycle(args, settings, state: StateStore, reg: dict) -> list[dict]:
    active_sources = get_active_sources(args, settings)
    now = datetime.now(timezone.utc)

    ats_h = getattr(args, "ats_hours", 168) or 168
    hn_h = getattr(args, "hn_hours", 720) or 720
    rok_h = getattr(args, "remoteok_hours", 168) or 168
    print(f"\n[{now.strftime('%Y-%m-%d %H:%M:%S UTC')}] Starting Snipe Cycle")
    print(f"  Freshness Windows:")
    print(f"    • High-velocity (LinkedIn, Indeed, Himalayas): <= {settings.freshness_minutes}m")
    print(f"    • ATS & Startups (Greenhouse, Lever, Ashby, YC): <= {ats_h}h ({ats_h // 24}d)")
    print(f"    • Hacker News (Monthly thread): <= {hn_h}h ({hn_h // 24}d)")
    print(f"    • RemoteOK: <= {rok_h}h ({rok_h // 24}d)")
    print(f"  Max Applicants: < {settings.max_applicants}")
    print(f"  Active Sources ({len(active_sources)}): {', '.join(active_sources)}\n")

    new_matches = []
    funnel: dict[str, dict[str, int]] = {}
    stage2_drops: dict[str, dict[str, int]] = {}
    warnings: list[str] = []
    stats = {"queried": 0, "total_raw": 0, "passed_filter": 0, "already_seen": 0, "new": 0, "failed_sources": []}

    for name in active_sources:
        stats["queried"] += 1
        funnel[name] = {"fetched": 0, "stage1": 0, "stage2": 0, "new": 0}
        stage2_drops[name] = {cat: 0 for cat in STAGE_2_CATEGORIES}
        source_logs = []
        source_ctx = Context(state=state, log=lambda m: (source_logs.append(str(m)), print(f"  {m}", flush=True)))

        window_mins = get_source_freshness_minutes(name, args, settings)
        source_settings = settings.with_(freshness_minutes=window_mins, per_source_freshness=True)

        print(f"--> Querying {name}...", flush=True)
        raw_jobs = []
        try:
            fetcher = reg[name]
            raw_jobs = fetcher(source_settings, source_ctx)
            funnel[name]["fetched"] = len(raw_jobs)
            stats["total_raw"] += len(raw_jobs)
            print(f"    Fetched {len(raw_jobs)} raw results from {name}")
        except Exception as exc:
            err_msg = f"{type(exc).__name__}: {exc}"
            stats["failed_sources"].append(name)
            print(f"    FAILED {name}: {err_msg}", flush=True)
            if name == "linkedin" and any(code in err_msg for code in ("429", "999")):
                warnings.append("⚠️  [LinkedIn]: Encountered HTTP 429/999 rate limiting; guest queries throttled.")
            continue

        # Per-source specific checks & warnings
        if name == "linkedin":
            log_str = " ".join(source_logs)
            if "429" in log_str or "999" in log_str:
                warnings.append("⚠️  [LinkedIn]: Received HTTP 429/999 rate limit; queries may be throttled.")
            if raw_jobs and all(j.get("applicants") is None for j in raw_jobs):
                warnings.append("⚠️  [LinkedIn]: Applicant count was None for all fetched jobs (layout changed or description unparsed).")

        if name == "naukri" and len(raw_jobs) == 0:
            warnings.append("⚠️  [Naukri]: 0 results returned. May require wider freshness window or encountered Cloudflare verification.")

        for job in raw_jobs:
            s1_ok, _ = evaluate_stage_1(job, source_settings)
            if not s1_ok:
                continue
            funnel[name]["stage1"] += 1

            s2_ok, drop_cat, _, match_eval = evaluate_stage_2(job, source_settings, now)
            if not s2_ok:
                if drop_cat in stage2_drops[name]:
                    stage2_drops[name][drop_cat] += 1
                else:
                    stage2_drops[name].setdefault(drop_cat, 0)
                    stage2_drops[name][drop_cat] += 1
                continue

            funnel[name]["stage2"] += 1
            stats["passed_filter"] += 1

            if state.is_seen(job):
                stats["already_seen"] += 1
                state.mark_seen(job)  # update last_seen_at
            else:
                state.mark_seen(job)
                funnel[name]["new"] += 1
                stats["new"] += 1
                job["match_details"] = match_eval
                new_matches.append(job)

    state.save()

    # 1. Per-Source Funnel Summary Table
    print("\n" + "=" * 80)
    print("📊 PER-SOURCE FUNNEL BREAKDOWN")
    print("=" * 80)
    f_header = f"{'Source':<18} {'Fetched':<12} {'After Stage 1':<16} {'After Stage 2':<16} {'Brand New':<10}"
    print(f_header)
    print("-" * 80)
    t_fetched = sum(v["fetched"] for v in funnel.values())
    t_s1 = sum(v["stage1"] for v in funnel.values())
    t_s2 = sum(v["stage2"] for v in funnel.values())
    t_new = sum(v["new"] for v in funnel.values())
    for src, counts in funnel.items():
        print(f"{src:<18} {counts['fetched']:<12} {counts['stage1']:<16} {counts['stage2']:<16} {counts['new']:<10}")
    print("-" * 80)
    print(f"{'Total':<18} {t_fetched:<12} {t_s1:<16} {t_s2:<16} {t_new:<10}")
    print("=" * 80)

    # 2. Stage 2 Drop-Reason Telemetry Table
    print("\n" + "=" * 88)
    print("📉 STAGE 2 DROP REASON TELEMETRY (Why Stage 1 Survivors Were Dropped)")
    print("=" * 88)
    d_header = f"{'Source':<16} {'Freshness':<12} {'Location':<12} {'Experience':<12} {'Skills':<10} {'Applicants':<12} {'Score':<8}"
    print(d_header)
    print("-" * 88)
    totals_cat = {cat: sum(stage2_drops[src].get(cat, 0) for src in stage2_drops) for cat in STAGE_2_CATEGORIES}
    for src in stage2_drops:
        d = stage2_drops[src]
        print(f"{src:<16} {d.get('Freshness', 0):<12} {d.get('Location', 0):<12} {d.get('Experience', 0):<12} "
              f"{d.get('Skills', 0):<10} {d.get('Applicants', 0):<12} {d.get('Score', 0):<8}")
    print("-" * 88)
    print(f"{'Total':<16} {totals_cat['Freshness']:<12} {totals_cat['Location']:<12} {totals_cat['Experience']:<12} "
          f"{totals_cat['Skills']:<10} {totals_cat['Applicants']:<12} {totals_cat['Score']:<8}")
    print("=" * 88)

    if warnings:
        print("\n⚠️  Warnings & Diagnoses:")
        for w in warnings:
            print(f"  {w}")

    # Instant alerts
    if new_matches:
        alert_res = notify_new_jobs(new_matches, max_items=5)
        sent = [ch for ch, ok in alert_res.items() if ok]
        if sent:
            print(f"\n🔔 Instant alerts sent via: {', '.join(sent)}")

    print(f"\nCycle Complete: Queried: {stats['queried']} | Raw: {stats['total_raw']} | "
          f"Passed Filters: {stats['passed_filter']} | Seen: {stats['already_seen']} | Brand New: {stats['new']}\n")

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
        f"**Sources:** {args.tier.upper()} enabled adapters  ",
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
            loc = (normalize_location(job.get("location")) or "Remote/Not specified").replace("|", "-")
            src = job.get("source", "Unknown")
            posted = job.get("posted_at_display") or "Recent"
            apps = job.get("applicants_display") or (str(job.get("applicants")) if job.get("applicants") is not None else "Unknown / unverified")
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
        apps = (job.get("applicants_display") or (str(job.get("applicants")) if job.get("applicants") is not None else "Unknown"))[:12]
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
        # The manual all-source preset must not inherit a legacy TIER=fast
        # environment variable. Source enablement comes from config flags.
        enabled=dict(config.ENABLED_SOURCES) if not args.sources and args.tier == "all" else settings.enabled,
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
