"""Himalayas public jobs API with bounded offset pagination."""
from __future__ import annotations

import http_client
from models import make_job

PAGE_SIZE = 20
MAX_PAGES = 10


def parse(data) -> list[dict]:
    items = data.get("jobs") or data.get("data") or [] if isinstance(data, dict) else data
    jobs = []
    for item in items:
        if not isinstance(item, dict):
            continue
        loc = item.get("locationRestrictions") or item.get("location") or ""
        if isinstance(loc, list):
            parts = [str(x).strip() for x in loc if str(x).strip()]
            if len(parts) > 5 and any("india" in p.lower() for p in parts):
                loc = "Global / India (Remote)"
            else:
                loc = ", ".join(parts)
        elif isinstance(loc, str):
            parts = [p.strip() for p in loc.split(",") if p.strip()]
            if len(parts) > 5 and any("india" in p.lower() for p in parts):
                loc = "Global / India (Remote)"
        company = item.get("companyName") or item.get("company_name") or (item.get("company") or {}).get("name")
        tags = item.get("categories") if isinstance(item.get("categories"), list) else item.get("tags")
        url = item.get("applicationLink") or item.get("url") or item.get("jobUrl") or item.get("guid")
        job = make_job(
            "Himalayas", item.get("title"), company, url, location=loc,
            posted=item.get("pubDate") or item.get("publishedAt") or item.get("createdAt"),
            description=item.get("description") or item.get("excerpt"), tags=tags,
            external_id=item.get("guid") or None, is_remote=True,
        )
        if job:
            jobs.append(job)
    return jobs


def fetch(settings, ctx) -> list[dict]:
    jobs, seen_urls = [], set()
    for page in range(MAX_PAGES):
        offset = page * PAGE_SIZE
        try:
            data = http_client.get_json(
                "https://himalayas.app/jobs/api",
                settings,
                params={"offset": offset, "limit": PAGE_SIZE},
                log=ctx.log,
            )
            page_jobs = parse(data)
            for job in page_jobs:
                if job["url"] not in seen_urls:
                    seen_urls.add(job["url"])
                    jobs.append(job)
            # Stop when provider has no more full pages. A provider cap remains
            # visible in the log rather than silently widening the freshness filter.
            raw_items = data.get("jobs") or data.get("data") or [] if isinstance(data, dict) else data
            if len(raw_items) < PAGE_SIZE:
                break
        except Exception as exc:
            ctx.log(f"Himalayas page offset={offset} failed: {type(exc).__name__}: {exc}")
            if not jobs:
                raise
            break
    ctx.log(f"Himalayas: retrieved {len(jobs)} unique jobs across at most {MAX_PAGES} pages.")
    return jobs
