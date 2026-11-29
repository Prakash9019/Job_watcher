"""Ashby public Job Board API (read-only; zero API key required).

Company slugs are read from config/company_boards.json ("ashby": [...]). For each slug:
    GET https://api.ashbyhq.com/posting-api/job-board/{company_slug}
A failed slug is logged and skipped; other slugs (and other sources) continue.
"""
from __future__ import annotations

import http_client
from config import load_company_boards
from models import make_job

API = "https://api.ashbyhq.com/posting-api/job-board/{slug}"


def parse(data, slug: str) -> list[dict]:
    jobs = []
    job_list = data.get("jobs", []) if isinstance(data, dict) else []
    for item in job_list:
        if not isinstance(item, dict):
            continue
        loc = item.get("location") or ""
        sec_locs = item.get("secondaryLocations") or []
        loc_parts = [loc] + [sl.get("location", "") if isinstance(sl, dict) else str(sl) for sl in sec_locs]
        location_str = ", ".join([p for p in loc_parts if p])

        tags = []
        if item.get("department"):
            tags.append(item["department"])
        if item.get("team"):
            tags.append(item["team"])
        if item.get("employmentType"):
            tags.append(item["employmentType"])

        is_remote = item.get("isRemote")
        if is_remote is None and item.get("workplaceType"):
            is_remote = "remote" in str(item.get("workplaceType")).lower()

        company = slug.replace("-", " ").title()

        job = make_job(
            "Ashby",
            title=item.get("title"),
            company=company,
            url=item.get("jobUrl") or item.get("applyUrl"),
            location=location_str,
            posted=item.get("publishedAt"),
            description=item.get("descriptionPlain") or item.get("descriptionHtml") or "",
            tags=tags,
            external_id=item.get("id"),
            is_remote=is_remote,
        )
        if job:
            jobs.append(job)
    return jobs


def fetch(settings, ctx) -> list[dict]:
    boards = load_company_boards(settings.company_boards_file)
    slugs = boards.get("ashby", [])
    if not slugs:
        ctx.log(f"  Ashby is not configured: no company slugs found in {settings.company_boards_file}.")
        return []
    jobs, errors = {}, []
    for slug in slugs:
        try:
            data = http_client.get_json(API.format(slug=slug), settings, log=ctx.log)
            for job in parse(data, slug):
                jobs.setdefault(job["url"], job)
        except Exception as exc:
            errors.append(exc)
            ctx.log(f"  Ashby company '{slug}' failed: {type(exc).__name__}: {exc}")
    return list(jobs.values())
