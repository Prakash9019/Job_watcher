"""Hacker News 'Ask HN: Who is hiring?' via the public Algolia API.

Each top-level comment is one posting and its created_at_i timestamp is the
publication time. Search results are paginated; never stop at the first 200
comments because that silently hides valid hiring posts later in the thread.
"""
from __future__ import annotations

import html
import re

import http_client
from models import make_job

API = "https://hn.algolia.com/api/v1"
PAGE_SIZE = 100
MAX_PAGES = 10  # Algolia search endpoint exposes at most the first 1,000 hits.


def find_thread_id(settings, log=print):
    data = http_client.get_json(
        f"{API}/search_by_date",
        settings,
        log=log,
        params={
            "query": "Ask HN: Who is hiring?",
            "tags": "story,author_whoishiring",
            "hitsPerPage": 5,
        },
    )
    for hit in data.get("hits", []):
        title = hit.get("title") or ""
        if re.search(r"who is hiring", title, re.I) and "wants to be hired" not in title.lower():
            return hit["objectID"]
    return None


def parse(data, thread_id) -> list[dict]:
    jobs = []
    for hit in data.get("hits", []):
        if str(hit.get("parent_id")) != str(thread_id):
            continue  # only top-level hiring comments, not replies
        raw_text = hit.get("comment_text") or ""
        text = html.unescape(
            re.sub(r"<[^>]+>", " ", re.sub(r"<p>", "\\n", raw_text))
        ).strip()
        first_line = text.split("\\n", 1)[0].strip()
        parts = [part.strip() for part in first_line.split("|") if part.strip()]
        if not parts:
            continue

        company = parts[0][:80]
        role_parts = [part for part in parts[1:] if not re.match(r"https?://|www\\.", part)]
        title = role_parts[0] if role_parts else first_line[:100]
        location = " | ".join(parts[1:])
        job = make_job(
            "Hacker News",
            title or first_line[:100],
            company,
            f"https://news.ycombinator.com/item?id={hit['objectID']}",
            location=location,
            posted=hit.get("created_at_i"),
            description=text,
            external_id=hit["objectID"],
        )
        if job:
            jobs.append(job)
    return jobs


def fetch(settings, ctx) -> list[dict]:
    thread_id = find_thread_id(settings, ctx.log)
    if not thread_id:
        raise RuntimeError("could not find the current 'Who is hiring?' thread")

    jobs_by_url = {}
    pages_requested = 0
    total_hits = 0
    total_pages = None

    for page in range(MAX_PAGES):
        params = {
            "tags": f"comment,story_{thread_id}",
            "hitsPerPage": PAGE_SIZE,
            "page": page,
        }
        data = http_client.get_json(
            f"{API}/search_by_date", settings, log=ctx.log, params=params
        )
        pages_requested += 1
        hits = data.get("hits") or []
        total_hits = int(data.get("nbHits") or total_hits)
        total_pages = int(data.get("nbPages") or 0)

        for job in parse(data, thread_id):
            jobs_by_url.setdefault(job["url"], job)

        if not hits or len(hits) < PAGE_SIZE:
            break
        if total_pages and page + 1 >= total_pages:
            break

    ctx.log(
        f"Hacker News: fetched {total_hits} comments across {pages_requested} page(s); "
        f"parsed {len(jobs_by_url)} top-level hiring post(s). "
        f"Algolia page cap: {MAX_PAGES * PAGE_SIZE} comments."
    )
    return list(jobs_by_url.values())
