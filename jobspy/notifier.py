"""
Instant alert dispatcher for new matching jobs:
- Discord Webhook
- Telegram Bot
- Windows Desktop Toast (winotify)

Configured via environment variables or .env file:
- DISCORD_WEBHOOK_URL
- TELEGRAM_BOT_TOKEN
- TELEGRAM_CHAT_ID
- DESKTOP_NOTIFY (default: true)
"""
from __future__ import annotations

import json
import os
import urllib.request
import urllib.error
from pathlib import Path
from typing import Any


def _load_env_vars() -> dict[str, str]:
    """Load configuration from environment or .env file."""
    env = dict(os.environ)
    for p in [Path(".env"), Path("remote-job-watcher/.env"), Path(__file__).resolve().parent.parent / ".env"]:
        if p.exists():
            try:
                for line in p.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        k = k.strip()
                        if k not in env:
                            env[k] = v.strip().strip('"').strip("'")
            except OSError:
                pass
    return env


def send_discord_alert(new_jobs: list[dict], webhook_url: str | None = None, max_items: int = 5) -> bool:
    """Send a rich Discord webhook alert for the top new jobs."""
    if not webhook_url:
        env = _load_env_vars()
        webhook_url = env.get("DISCORD_WEBHOOK_URL")
    if not webhook_url:
        return False

    top_jobs = new_jobs[:max_items]
    embeds = []
    for j in top_jobs:
        comp = j.get("company") or "Unknown"
        title = j.get("title") or "Unknown"
        posted = j.get("posted_at_display") or "Recent"
        apps = j.get("applicants_display") or (f"{j.get('applicants')} applicants" if j.get("applicants") is not None else "< 100")
        url = j.get("url") or j.get("job_url_direct") or j.get("job_url") or ""
        score = j.get("match_score", 0)
        embeds.append({
            "title": f"🎯 {title} @ {comp}",
            "url": url,
            "color": 3066993,  # Greenish
            "fields": [
                {"name": "Posted", "value": str(posted), "inline": True},
                {"name": "Applicants", "value": str(apps), "inline": True},
                {"name": "Match Score", "value": str(score), "inline": True},
            ],
            "footer": {"text": f"Source: {j.get('source', 'Sniper')}"}
        })

    payload = {
        "content": f"🚀 **{len(new_jobs)} New Matching Job{'s' if len(new_jobs) > 1 else ''} Found!** (< 1-2h old, < 100 apps, 0-2 YoE)",
        "embeds": embeds,
    }

    try:
        req = urllib.request.Request(
            webhook_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "JobSniper/1.0"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status in (200, 204)
    except Exception as exc:
        print(f"Warning: Discord webhook notification failed: {exc}")
        return False


def send_telegram_alert(new_jobs: list[dict], bot_token: str | None = None, chat_id: str | None = None, max_items: int = 5) -> bool:
    """Send a Telegram message via bot API for the top new jobs."""
    env = _load_env_vars()
    bot_token = bot_token or env.get("TELEGRAM_BOT_TOKEN")
    chat_id = chat_id or env.get("TELEGRAM_CHAT_ID")
    if not bot_token or not chat_id:
        return False

    top_jobs = new_jobs[:max_items]
    lines = [
        f"🎯 <b>{len(new_jobs)} New Matching Role{'s' if len(new_jobs) > 1 else ''} Found!</b>\n"
    ]
    for i, j in enumerate(top_jobs, 1):
        comp = j.get("company") or "Unknown"
        title = j.get("title") or "Unknown"
        posted = j.get("posted_at_display") or "Recent"
        apps = j.get("applicants_display") or (f"{j.get('applicants')} apps" if j.get("applicants") is not None else "< 100 apps")
        url = j.get("url") or j.get("job_url_direct") or j.get("job_url") or ""
        lines.append(f"{i}. <b>{comp}</b> — <a href=\"{url}\">{title}</a>\n   ⏱ {posted} | 👥 {apps}")

    text = "\n".join(lines)
    api_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    try:
        req = urllib.request.Request(
            api_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status == 200
    except Exception as exc:
        print(f"Warning: Telegram notification failed: {exc}")
        return False


def send_desktop_toast(new_jobs: list[dict], max_items: int = 5) -> bool:
    """Send a local Windows desktop toast notification via winotify if installed."""
    if not new_jobs:
        return False
    try:
        from winotify import Notification
        top = new_jobs[0]
        title = f"🎯 {len(new_jobs)} New Job{'s' if len(new_jobs) > 1 else ''} Found!"
        comp = top.get("company", "Unknown")
        role = top.get("title", "Software Engineer")
        url = top.get("url") or top.get("job_url_direct") or top.get("job_url") or ""
        msg = f"{comp}: {role}"
        if len(new_jobs) > 1:
            msg += f" (+{len(new_jobs) - 1} more)"

        toast = Notification(
            app_id="Job Sniper",
            title=title,
            msg=msg,
        )
        if url:
            toast.add_actions(label="Apply Now", launch=url)
        toast.show()
        return True
    except (ImportError, Exception):
        return False


def notify_new_jobs(new_jobs: list[dict], max_items: int = 5) -> dict[str, bool]:
    """
    Main notification dispatcher: triggers Discord, Telegram, and Windows desktop toasts.
    Gracefully skips any unconfigured channels.
    """
    if not new_jobs:
        return {"discord": False, "telegram": False, "desktop": False}

    results = {
        "discord": send_discord_alert(new_jobs, max_items=max_items),
        "telegram": send_telegram_alert(new_jobs, max_items=max_items),
        "desktop": send_desktop_toast(new_jobs, max_items=max_items),
    }
    return results


def handle_new_job(job_info: dict):
    """
    Backward-compatible single-job notification handler.
    """
    notify_new_jobs([job_info], max_items=1)
