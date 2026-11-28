"""Job Watcher Dashboard Backend

Flask server providing:
- Web dashboard interface
- JSON API for historical, 24-hour, and 4-hour job datasets
- Automatic background scheduler (APScheduler) running bulk watcher every 5 minutes
- Prevention of overlapping executions and duplicate scheduler instances
- Real-time sync logs and platform status extraction
- Automatic post-sync deduplication and dataset regeneration
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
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
CONSOLIDATED_2H_PATH = ROOT_DIR / "consolidated_jobs_2h.json"

app = Flask(__name__)

# State management for asynchronous sync
sync_lock = threading.Lock()
sync_state = {
    "status": "idle",  # "idle" | "running" | "completed" | "failed"
    "started_at": None,
    "finished_at": None,
    "last_successful_sync": None,
    "last_sync_attempt": None,
    "error": None,
    "logs": [],
    "platforms": {},
    "new_jobs_found": 0,
}

ALL_PLATFORMS = [
    "linkedin", "indeed", "greenhouse", "lever", "jobicy", "wwr",
    "yc", "hn", "remoteok", "remotive", "himalayas",
    "glassdoor", "google", "naukri"
]

scheduler = None


def load_json_file(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"Error loading {path}: {exc}")
        return []


def run_sync_worker():
    """Runs job_watcher.py (strictly < 24h) and then consolidate_jobs.py in background."""
    global sync_state
    python_exe = sys.executable

    sync_state["status"] = "running"
    sync_state["started_at"] = datetime.now(timezone.utc).isoformat()
    sync_state["last_sync_attempt"] = sync_state["started_at"]
    sync_state["error"] = None
    sync_state["logs"] = []
    sync_state["new_jobs_found"] = 0

    # Initialize platform statuses
    sync_state["platforms"] = {
        p: {
            "status": "disabled" if p in ("glassdoor", "google", "naukri") else "pending",
            "raw": 0,
            "matched": 0,
            "message": "Disabled in config" if p in ("glassdoor", "google", "naukri") else "Waiting to query"
        }
        for p in ALL_PLATFORMS
    }

    # Requirement: Reuse existing bulk watcher command with --freshness 1440 --once (NO --reset-state)
    watcher_cmd = [
        python_exe,
        str(REMOTE_WATCHER_DIR / "job_watcher.py"),
        "--sources", "linkedin,indeed,remoteok,remotive,himalayas,jobicy,wwr,yc,hn,greenhouse,lever",
        "--freshness", "1440",
        "--once",
        "--json-output", str(REMOTE_WATCHER_DIR / "output" / "jobs.jsonl"),
        "--csv-output", str(REMOTE_WATCHER_DIR / "output" / "jobs.csv"),
        "--no-notification"
    ]

    try:
        def log_line(text: str):
            clean = text.strip()
            if clean:
                sync_state["logs"].append(f"[{datetime.now().strftime('%H:%M:%S')}] {clean}")
                if len(sync_state["logs"]) > 300:
                    sync_state["logs"].pop(0)

        log_line("Starting bulk job watcher (freshness: 1440m / 24h)...")

        process = subprocess.Popen(
            watcher_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            cwd=str(REMOTE_WATCHER_DIR)
        )

        current_platform = None
        for line in process.stdout:
            log_line(line)

            # Detect platform being queried: "[HH:MM:SS] Querying <platform>..."
            m_query = re.search(r"Querying\s+([a-zA-Z0-9_\-]+)", line)
            if m_query:
                current_platform = m_query.group(1).lower()
                if current_platform in sync_state["platforms"]:
                    sync_state["platforms"][current_platform]["status"] = "querying"
                    sync_state["platforms"][current_platform]["message"] = "Fetching postings..."

            # Detect platform results: "  <platform>: <N> results"
            m_res = re.search(r"^\s*([a-zA-Z0-9_\-]+):\s*(\d+)\s*results", line)
            if m_res:
                plat = m_res.group(1).lower()
                raw_count = int(m_res.group(2))
                if plat in sync_state["platforms"]:
                    sync_state["platforms"][plat]["raw"] = raw_count
                    if raw_count == 0:
                        sync_state["platforms"][plat]["status"] = "zero_results"
                        sync_state["platforms"][plat]["message"] = "0 raw results returned"
                    else:
                        sync_state["platforms"][plat]["status"] = "evaluating"
                        sync_state["platforms"][plat]["message"] = f"{raw_count} raw jobs collected"

            # Detect platform failure: "  <platform> FAILED: <reason>"
            m_fail = re.search(r"^\s*([a-zA-Z0-9_\-]+)\s+FAILED:\s*(.*)", line)
            if m_fail:
                plat = m_fail.group(1).lower()
                reason = m_fail.group(2).strip()
                if plat in sync_state["platforms"]:
                    sync_state["platforms"][plat]["status"] = "failed"
                    sync_state["platforms"][plat]["message"] = reason

            # Detect match: "Source: <Name>"
            m_src = re.search(r"^Source:\s+(.*)", line)
            if m_src:
                src_name = m_src.group(1).strip().lower()
                plat_key = {
                    "linkedin": "linkedin", "indeed": "indeed", "remote ok": "remoteok",
                    "remotive": "remotive", "jobicy": "jobicy", "himalayas": "himalayas",
                    "we work remotely": "wwr", "y combinator": "yc", "hacker news": "hn",
                    "greenhouse": "greenhouse", "lever": "lever"
                }.get(src_name, src_name)

                sync_state["new_jobs_found"] += 1
                if plat_key in sync_state["platforms"]:
                    sync_state["platforms"][plat_key]["matched"] += 1
                    sync_state["platforms"][plat_key]["status"] = "success"

        process.wait()

        if process.returncode != 0:
            raise RuntimeError(f"job_watcher.py exited with error code {process.returncode}")

        log_line("Bulk watcher finished. Consolidating datasets & preserving history...")

        # Mark platforms that finished evaluating
        for p, data in sync_state["platforms"].items():
            if data["status"] == "evaluating":
                if data["matched"] > 0:
                    data["status"] = "success"
                    data["message"] = f"{data['matched']} matching jobs collected"
                else:
                    data["status"] = "zero_results"
                    data["message"] = "0 jobs matched filter"

        # Run consolidation script to merge and deduplicate without deleting historical records
        cons_proc = subprocess.run(
            [python_exe, str(ROOT_DIR / "consolidate_jobs.py")],
            capture_output=True,
            text=True,
            cwd=str(ROOT_DIR)
        )
        if cons_proc.returncode != 0:
            raise RuntimeError(f"consolidate_jobs.py failed: {cons_proc.stderr}")

        for cline in cons_proc.stdout.splitlines():
            log_line(cline)

        sync_state["status"] = "completed"
        sync_state["finished_at"] = datetime.now(timezone.utc).isoformat()
        sync_state["last_successful_sync"] = sync_state["finished_at"]
        log_line("Sync completed successfully.")

    except Exception as exc:
        sync_state["status"] = "failed"
        sync_state["finished_at"] = datetime.now(timezone.utc).isoformat()
        sync_state["error"] = str(exc)
        log_line(f"Sync failed: {exc}")
    finally:
        sync_lock.release()


def start_sync_if_not_running() -> bool:
    """Acquires lock and launches background sync worker. Returns False if already running."""
    if not sync_lock.acquire(blocking=False):
        return False
    thread = threading.Thread(target=run_sync_worker, daemon=True)
    thread.start()
    return True


def init_scheduler():
    """Initializes and starts the APScheduler background recurring job (every 5 minutes)."""
    global scheduler
    if scheduler is not None and scheduler.running:
        return scheduler

    if BackgroundScheduler is None:
        print("[Scheduler Warning] APScheduler not installed; background scheduling disabled.")
        return None

    try:
        scheduler = BackgroundScheduler(daemon=True)
        scheduler.add_job(
            start_sync_if_not_running,
            "interval",
            minutes=5,
            id="bulk_watcher_sync",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        scheduler.start()
        print("[Scheduler] APScheduler started: bulk watcher scheduled every 5 minutes.")
        return scheduler
    except Exception as exc:
        print(f"[Scheduler Error] Could not start APScheduler: {exc}")
        return None


# Initialize scheduler on module load so it runs automatically with Flask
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

    by_source_all = {}
    for j in all_jobs:
        src = j.get("source", "Unknown")
        by_source_all[src] = by_source_all.get(src, 0) + 1

    by_source_24h = {}
    for j in jobs_24h:
        src = j.get("source", "Unknown")
        by_source_24h[src] = by_source_24h.get(src, 0) + 1

    by_source_4h = {}
    for j in jobs_4h:
        src = j.get("source", "Unknown")
        by_source_4h[src] = by_source_4h.get(src, 0) + 1

    by_source_2h = {}
    for j in jobs_2h:
        src = j.get("source", "Unknown")
        by_source_2h[src] = by_source_2h.get(src, 0) + 1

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
            "by_source_all": by_source_all,
            "by_source_24h": by_source_24h,
            "by_source_4h": by_source_4h,
            "by_source_2h": by_source_2h,
        }
    })


@app.route("/api/jobs/2h")
def get_jobs_2h():
    return jsonify(load_json_file(CONSOLIDATED_2H_PATH))


@app.route("/api/sync", methods=["POST"])
def trigger_sync():
    started = start_sync_if_not_running()
    if not started:
        return jsonify({
            "status": "already_running",
            "message": "A synchronization process is already actively running."
        }), 409

    return jsonify({
        "status": "started",
        "message": "Synchronization initiated in the background."
    })


@app.route("/api/sync/status")
def get_sync_status():
    global scheduler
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
    # use_reloader=False prevents spawning duplicate scheduler instances
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)
