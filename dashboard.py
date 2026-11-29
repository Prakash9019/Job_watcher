"""Job Watcher Dashboard Backend

Flask server with a historical archive, freshness views, fast manual sync presets,
and a slower scheduled archive refresh.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, render_template, request

try:
    from apscheduler.schedulers.background import BackgroundScheduler
except ImportError:
    BackgroundScheduler = None

ROOT_DIR = Path(__file__).resolve().parent
REMOTE_WATCHER_DIR = ROOT_DIR / "remote-job-watcher"
CONSOLIDATED_ALL_PATH = ROOT_DIR / "consolidated_jobs.json"
CONSOLIDATED_24H_PATH = ROOT_DIR / "consolidated_jobs_24h.json"
CONSOLIDATED_4H_PATH = ROOT_DIR / "consolidated_jobs_4h.json"
CONSOLIDATED_2H_PATH = ROOT_DIR / "consolidated_jobs_2h.json"

app = Flask(__name__)

sync_lock = threading.Lock()
sync_state = {
    "status": "idle",
    "started_at": None,
    "finished_at": None,
    "last_successful_sync": None,
    "last_sync_attempt": None,
    "error": None,
    "logs": [],
    "platforms": {},
    "new_jobs_found": 0,
    "mode": None,
    "freshness_minutes": None,
    "source_tier": None,
    "max_applicants": None,
}

ALL_PLATFORMS = [
    "linkedin", "indeed", "naukri", "greenhouse", "lever", "ashby",
    "jobicy", "wwr", "yc", "hn", "remoteok", "remotive", "himalayas",
    "glassdoor", "google",
]

scheduler = None


def load_json_file(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception as exc:
        print(f"Error loading {path}: {exc}")
        return []


def _log_line(line: str) -> None:
    clean = line.strip()
    if clean:
        sync_state["logs"].append(f"[{datetime.now().strftime('%H:%M:%S')}] {clean}")
        if len(sync_state["logs"]) > 300:
            del sync_state["logs"][:-300]


def run_sync_worker(mode: str = "1h"):
    """Run snipe.py with a selected fast-tier freshness window, then consolidate."""
    freshness = 60 if mode == "1h" else 120
    max_applicants = 30 if mode == "1h" else 100
    sync_state.update({
        "status": "running",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "last_sync_attempt": datetime.now(timezone.utc).isoformat(),
        "error": None,
        "logs": [],
        "new_jobs_found": 0,
        "mode": mode,
        "freshness_minutes": freshness,
        "source_tier": "fast",
        "max_applicants": max_applicants,
        "platforms": {
            name: {
                "status": "disabled" if name in ("glassdoor", "google", "jobicy", "wwr", "yc", "hn", "remoteok", "remotive", "himalayas") else "pending",
                "raw": 0,
                "matched": 0,
                "message": "Not included in this fast-tier sync" if name in ("jobicy", "wwr", "yc", "hn", "remoteok", "remotive", "himalayas") else ("Disabled in config" if name in ("glassdoor", "google") else "Waiting to query"),
            }
            for name in ALL_PLATFORMS
        },
    })

    # Keep the company ATS boards on their documented 24h lookback. The plan's
    # baseline showed that a 60m ATS cutoff left no Stage-2 survivors.
    command = [
        sys.executable,
        str(ROOT_DIR / "snipe.py"),
        "--minutes", str(freshness),
        "--ats-hours", "24",
        "--max-applicants", str(max_applicants),
        "--tier", "fast",
        "--output", str(ROOT_DIR / f"CONSOLIDATED_JOBS_{freshness}M.md"),
    ]

    try:
        _log_line(
            f"Starting fast-tier sync: {freshness}m high-velocity freshness, "
            f"ATS 24h, applicant threshold <{max_applicants}."
        )
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            cwd=str(ROOT_DIR),
        )

        unconfigured_sources = set()
        for line in process.stdout:
            _log_line(line)

            no_config = re.search(r"(greenhouse|lever|ashby) is not configured", line, re.I)
            if no_config:
                unconfigured_sources.add(no_config.group(1).lower())

            query = re.search(r"Querying\s+([a-zA-Z0-9_\-]+)", line)
            if query:
                platform = query.group(1).lower()
                if platform in sync_state["platforms"]:
                    sync_state["platforms"][platform].update(
                        status="querying", message="Fetching postings..."
                    )

            fetched = re.search(
                r"Fetched\s+(\d+)\s+raw results from\s+([a-zA-Z0-9_\-]+)", line
            )
            if fetched:
                count, platform = int(fetched.group(1)), fetched.group(2).lower()
                if platform in sync_state["platforms"]:
                    sync_state["platforms"][platform].update(
                        raw=count,
                        status="evaluating" if count else "zero_results",
                        message=f"{count} raw jobs collected",
                    )

            failure = re.search(r"FAILED\s+([a-zA-Z0-9_\-]+):\s*(.*)", line)
            if failure:
                platform = failure.group(1).lower()
                if platform in sync_state["platforms"]:
                    sync_state["platforms"][platform].update(
                        status="failed", message=failure.group(2).strip()
                    )

            funnel = re.match(
                r"(linkedin|indeed|naukri|greenhouse|lever|ashby)\s+"
                r"(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*$",
                line.strip(),
                re.I,
            )
            if funnel:
                platform = funnel.group(1).lower()
                passed, newly = int(funnel.group(4)), int(funnel.group(5))
                if platform in sync_state["platforms"]:
                    sync_state["platforms"][platform].update(
                        matched=passed,
                        status="success" if passed else "zero_results",
                        message=f"{newly} new; {passed} passed filters",
                    )

            total = re.search(r"Brand New:\s*(\d+)", line)
            if total:
                sync_state["new_jobs_found"] = int(total.group(1))

        process.wait()
        if process.returncode != 0:
            raise RuntimeError(f"snipe.py exited with error code {process.returncode}")

        for platform in unconfigured_sources:
            if platform in sync_state["platforms"]:
                sync_state["platforms"][platform].update(
                    status="disabled", message="No company boards configured"
                )
        for item in sync_state["platforms"].values():
            if item["status"] == "evaluating":
                item.update(status="zero_results", message="Fetched jobs; none passed all filters")

        _log_line("Fast-tier fetch complete. Regenerating archive and freshness datasets...")
        consolidated = subprocess.run(
            [sys.executable, str(ROOT_DIR / "consolidate_jobs.py")],
            capture_output=True,
            text=True,
            cwd=str(ROOT_DIR),
        )
        if consolidated.returncode != 0:
            raise RuntimeError(f"consolidate_jobs.py failed: {consolidated.stderr}")
        for line in consolidated.stdout.splitlines():
            _log_line(line)

        sync_state["status"] = "completed"
        sync_state["finished_at"] = datetime.now(timezone.utc).isoformat()
        sync_state["last_successful_sync"] = sync_state["finished_at"]
        _log_line("Sync completed successfully.")
    except Exception as exc:
        sync_state["status"] = "failed"
        sync_state["finished_at"] = datetime.now(timezone.utc).isoformat()
        sync_state["error"] = str(exc)
        _log_line(f"Sync failed: {exc}")
    finally:
        sync_lock.release()


def start_sync_if_not_running(mode: str = "1h") -> bool:
    """Start the requested manual preset; never allow overlapping sync workers."""
    if mode not in ("1h", "2h"):
        raise ValueError("mode must be '1h' or '2h'")
    if not sync_lock.acquire(blocking=False):
        return False
    try:
        thread = threading.Thread(target=run_sync_worker, args=(mode,), daemon=True)
        thread.start()
    except Exception:
        sync_lock.release()
        raise
    return True


def start_scheduled_sync() -> bool:
    """Keep the recurring background archive refresh at the established 24h window."""
    if not sync_lock.acquire(blocking=False):
        return False
    try:
        thread = threading.Thread(target=run_bulk_sync_worker, daemon=True)
        thread.start()
    except Exception:
        sync_lock.release()
        raise
    return True


def run_bulk_sync_worker():
    """Run the historical 24h all-source watcher used by the scheduler."""
    try:
        sync_state.update({
            "status": "running",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "last_sync_attempt": datetime.now(timezone.utc).isoformat(),
            "error": None,
            "logs": [],
            "new_jobs_found": 0,
            "mode": "scheduled-24h",
            "freshness_minutes": 1440,
            "source_tier": "all",
            "max_applicants": 100,
            "platforms": {
                name: {
                    "status": "disabled" if name in ("glassdoor", "google") else "pending",
                    "raw": 0,
                    "matched": 0,
                    "message": "Disabled in scheduler command" if name in ("glassdoor", "google") else "Waiting to query",
                }
                for name in ALL_PLATFORMS
            },
        })
        command = [
            sys.executable,
            str(REMOTE_WATCHER_DIR / "job_watcher.py"),
            "--sources", "linkedin,indeed,naukri,remoteok,remotive,himalayas,jobicy,wwr,yc,hn,greenhouse,lever,ashby",
            "--freshness", "1440",
            "--once",
            "--json-output", str(REMOTE_WATCHER_DIR / "output" / "jobs.jsonl"),
            "--csv-output", str(REMOTE_WATCHER_DIR / "output" / "jobs.csv"),
            "--no-notification",
        ]
        _log_line("Starting scheduled bulk watcher (24h, all configured sources)...")
        process = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            bufsize=1, cwd=str(REMOTE_WATCHER_DIR)
        )
        for line in process.stdout:
            _log_line(line)
            query = re.search(r"Querying\s+([a-zA-Z0-9_\-]+)", line)
            if query:
                platform = query.group(1).lower()
                if platform in sync_state["platforms"]:
                    sync_state["platforms"][platform].update(status="querying", message="Fetching postings...")
            result = re.search(r"^\s*([a-zA-Z0-9_\-]+):\s*(\d+)\s*results", line)
            if result:
                platform, count = result.group(1).lower(), int(result.group(2))
                if platform in sync_state["platforms"]:
                    sync_state["platforms"][platform].update(
                        raw=count, status="evaluating" if count else "zero_results",
                        message=f"{count} raw jobs collected")
            failure = re.search(r"^\s*([a-zA-Z0-9_\-]+)\s+FAILED:\s*(.*)", line)
            if failure:
                platform = failure.group(1).lower()
                if platform in sync_state["platforms"]:
                    sync_state["platforms"][platform].update(status="failed", message=failure.group(2).strip())
            source = re.search(r"^Source:\s+(.*)", line)
            if source:
                slug = re.sub(r"[^a-z0-9]", "", source.group(1).strip().lower())
                aliases = {"remoteok": "remoteok", "weworkremotely": "wwr",
                           "ycombinator": "yc", "hackernews": "hn", "googlejobs": "google"}
                platform = aliases.get(slug, slug)
                sync_state["new_jobs_found"] += 1
                if platform in sync_state["platforms"]:
                    sync_state["platforms"][platform]["matched"] += 1
                    sync_state["platforms"][platform]["status"] = "success"
        process.wait()
        if process.returncode != 0:
            raise RuntimeError(f"job_watcher.py exited with error code {process.returncode}")
        for item in sync_state["platforms"].values():
            if item["status"] == "evaluating":
                item.update(status="zero_results", message="Fetched jobs; none matched filters")
        _log_line("Scheduled watcher finished. Consolidating datasets...")
        cons = subprocess.run(
            [sys.executable, str(ROOT_DIR / "consolidate_jobs.py")],
            capture_output=True, text=True, cwd=str(ROOT_DIR)
        )
        if cons.returncode != 0:
            raise RuntimeError(f"consolidate_jobs.py failed: {cons.stderr}")
        for line in cons.stdout.splitlines():
            _log_line(line)
        sync_state["status"] = "completed"
        sync_state["finished_at"] = datetime.now(timezone.utc).isoformat()
        sync_state["last_successful_sync"] = sync_state["finished_at"]
        _log_line("Scheduled sync completed successfully.")
    except Exception as exc:
        sync_state["status"] = "failed"
        sync_state["finished_at"] = datetime.now(timezone.utc).isoformat()
        sync_state["error"] = str(exc)
        _log_line(f"Scheduled sync failed: {exc}")
    finally:
        sync_lock.release()


def init_scheduler():
    """Initialize APScheduler for a 5-minute 24h archive refresh."""
    global scheduler
    if scheduler is not None and scheduler.running:
        return scheduler
    if BackgroundScheduler is None:
        print("[Scheduler Warning] APScheduler not installed; background scheduling disabled.")
        return None
    try:
        scheduler = BackgroundScheduler(daemon=True)
        scheduler.add_job(
            start_scheduled_sync, "interval", minutes=5,
            id="bulk_watcher_sync", replace_existing=True, max_instances=1, coalesce=True,
        )
        scheduler.start()
        print("[Scheduler] 24h bulk archive refresh scheduled every 5 minutes.")
        return scheduler
    except Exception as exc:
        print(f"[Scheduler Error] Could not start APScheduler: {exc}")
        return None


init_scheduler()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/jobs")
def get_jobs():
    all_jobs = load_json_file(CONSOLIDATED_ALL_PATH)
    jobs_24h = load_json_file(CONSOLIDATED_24H_PATH)
    jobs_4h = load_json_file(CONSOLIDATED_4H_PATH)
    jobs_2h = load_json_file(CONSOLIDATED_2H_PATH)

    def count_by_source(jobs):
        counts = {}
        for job in jobs:
            source = job.get("source", "Unknown")
            counts[source] = counts.get(source, 0) + 1
        return counts

    return jsonify({
        "all_jobs": all_jobs,
        "jobs_24h": jobs_24h,
        "jobs_4h": jobs_4h,
        "jobs_2h": jobs_2h,
        "stats": {
            "total_all": len(all_jobs),
            "total_24h": len(jobs_24h),
            "total_4h": len(jobs_4h),
            "total_2h": len(jobs_2h),
            "by_source_all": count_by_source(all_jobs),
            "by_source_24h": count_by_source(jobs_24h),
            "by_source_4h": count_by_source(jobs_4h),
            "by_source_2h": count_by_source(jobs_2h),
        },
    })


@app.route("/api/jobs/2h")
def get_jobs_2h():
    return jsonify(load_json_file(CONSOLIDATED_2H_PATH))


@app.route("/api/sync", methods=["POST"])
def trigger_sync():
    payload = request.get_json(silent=True) or {}
    mode = str(payload.get("mode", "1h")).strip().lower()
    if mode not in ("1h", "2h"):
        return jsonify({"status": "invalid_mode", "message": "mode must be 1h or 2h"}), 400
    if not start_sync_if_not_running(mode):
        return jsonify({
            "status": "already_running",
            "message": "A synchronization process is already actively running.",
        }), 409
    return jsonify({
        "status": "started",
        "mode": mode,
        "freshness_minutes": 60 if mode == "1h" else 120,
        "message": f"Synchronization initiated ({mode} fast-tier window).",
    })


@app.route("/api/sync/status")
def get_sync_status():
    next_run = None
    if scheduler and scheduler.running:
        job = scheduler.get_job("bulk_watcher_sync")
        if job and job.next_run_time:
            next_run = job.next_run_time.isoformat()
    response_data = dict(sync_state)
    response_data["next_scheduled_run"] = next_run
    response_data["scheduler_running"] = bool(scheduler and scheduler.running)
    return jsonify(response_data)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"Starting Job Watcher Dashboard at http://localhost:{port}")
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)
