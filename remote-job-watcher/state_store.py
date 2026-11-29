"""Persistent seen-job state (state/seen_jobs.json).

Records are keyed by 'source:id:<external_id>' or, without a stable ID,
'source:url:<canonical url>'. Titles/companies are never used as keys.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from models import job_key, canonical_url, parse_datetime

PRUNE_AFTER_DAYS = 180


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_company(company: str) -> str:
    """Normalize company name by lowercasing, stripping punctuation, and removing corporate suffixes."""
    if not company:
        return ""
    s = company.lower()
    # Remove punctuation
    s = re.sub(r"[^\w\s]", " ", s)
    # Strip common corporate suffixes as words
    suffixes = [
        r"\bpvt\s+ltd\b", r"\bprivate\s+limited\b", r"\bltd\b", r"\binc\b", r"\bincorporated\b",
        r"\bllc\b", r"\bllp\b", r"\bgmbh\b", r"\bcorp\b", r"\bcorporation\b",
        r"\btechnologies\b", r"\btechnology\b", r"\bsolutions\b", r"\bservices\b",
        r"\bindia\b", r"\bsoftware\b"
    ]
    for suf in suffixes:
        s = re.sub(suf, " ", s, flags=re.IGNORECASE)
    return " ".join(s.split())


def normalize_title(title: str) -> str:
    """Normalize job title by lowercasing and stripping punctuation."""
    if not title:
        return ""
    s = title.lower()
    s = re.sub(r"[^\w\s]", " ", s)
    return " ".join(s.split())


def company_title_hash(company: str, title: str) -> str:
    """Generate normalized (company, title) hash key."""
    c = normalize_company(company)
    t = normalize_title(title)
    if not c or not t:
        return ""
    return f"{c}::{t}"


class StateStore:
    def __init__(self, path):
        self.path = Path(path)
        self.records: dict = {}
        self._similar: dict = {}
        self._company_title_seen: dict = {}
        self.load()

    def load(self):
        self.records = {}
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("expected a JSON object")
                self.records = data
            except (ValueError, OSError) as exc:
                backup = self.path.with_suffix(".corrupt.json")
                try:
                    os.replace(self.path, backup)
                except OSError:
                    pass
                print(f"Warning: state file unreadable ({exc}); moved to {backup.name}, starting empty.")
        else:
            self._migrate_legacy()
        self._migrate_legacy_files()
        self._reindex()

    def _migrate_legacy_files(self):
        """Import legacy seen URLs and seen job IDs from remote-job-watcher files into unified state."""
        # 1. Migrate seen_remote_job_urls.json
        legacy_urls_file = self.path.parent.parent / "remote-job-watcher" / "seen_remote_job_urls.json"
        if legacy_urls_file.exists():
            try:
                urls = json.loads(legacy_urls_file.read_text(encoding="utf-8"))
                if isinstance(urls, list):
                    for u in urls:
                        cu = canonical_url(u)
                        k = f"url:{cu}"
                        if k not in self.records and cu not in self.records and u not in self.records:
                            self.records[k] = {
                                "source": "RemoteJobWatcher",
                                "url": cu,
                                "first_seen_at": _now(),
                                "last_seen_at": _now(),
                                "migrated": True,
                            }
            except (ValueError, OSError):
                pass

        # 2. Migrate remote-job-watcher/seen_jobs.json
        legacy_ids_file = self.path.parent.parent / "remote-job-watcher" / "seen_jobs.json"
        if legacy_ids_file.exists():
            try:
                ids = json.loads(legacy_ids_file.read_text(encoding="utf-8"))
                if isinstance(ids, list):
                    for jid in ids:
                        k = f"linkedin:id:{jid}"
                        if k not in self.records and f"li-{jid}" not in self.records:
                            self.records[k] = {
                                "source": "LinkedIn",
                                "external_id": str(jid),
                                "url": f"https://www.linkedin.com/jobs/view/{jid}",
                                "title": "",
                                "company": "",
                                "first_seen_at": _now(),
                                "last_seen_at": _now(),
                                "migrated": True,
                            }
            except (ValueError, OSError):
                pass

    def _migrate_legacy(self):
        """One-time import of LinkedIn IDs from the old seen_jobs.json so they are not re-announced."""
        legacy = self.path.parent.parent / "seen_jobs.json"
        try:
            ids = json.loads(legacy.read_text(encoding="utf-8")) if legacy.exists() else []
        except (ValueError, OSError):
            return
        if isinstance(ids, list):
            for jid in ids:
                self.records[f"linkedin:id:{jid}"] = {
                    "source": "LinkedIn", "external_id": str(jid), "url": f"https://www.linkedin.com/jobs/view/{jid}",
                    "title": "", "company": "", "first_seen_at": _now(), "last_seen_at": _now(),
                    "migrated": True}

    def _reindex(self):
        self._similar = {}
        self._company_title_seen = {}
        for key, rec in self.records.items():
            comp = rec.get("company", "")
            title = rec.get("title", "")
            if comp and title:
                self._similar.setdefault((title.lower(), comp.lower()), rec.get("source", ""))
                ct_hash = company_title_hash(comp, title)
                if ct_hash:
                    seen_at = rec.get("last_seen_at") or rec.get("first_seen_at") or _now()
                    prev = self._company_title_seen.get(ct_hash)
                    if not prev or seen_at > prev:
                        self._company_title_seen[ct_hash] = seen_at

    def is_seen(self, job: dict, cross_board: bool = True, days: int = 7) -> bool:
        # 1. Exact canonical job_key match
        k = job_key(job)
        if k in self.records:
            return True

        # 2. Check external_id variations across jobspy and watcher keys
        ext_id = job.get("external_id")
        if ext_id:
            ext_str = str(ext_id).strip()
            for prefix in ("", "li-", "in-", "nk-", "as-", "linkedin:id:", "indeed:id:", "naukri:id:", "ashby:id:"):
                cand = f"{prefix}{ext_str}"
                if cand in self.records:
                    return True

        # 3. Check URL match
        url = job.get("url")
        if url:
            c_url = canonical_url(url)
            if url in self.records or c_url in self.records:
                return True
            if f"url:{c_url}" in self.records or f"url:{url}" in self.records:
                return True

        # 4. Cross-board deduplication: check normalized (company, title) within 7 days
        if cross_board:
            comp = job.get("company", "")
            title = job.get("title", "")
            ct_hash = company_title_hash(comp, title)
            if ct_hash and ct_hash in self._company_title_seen:
                last_seen_str = self._company_title_seen[ct_hash]
                dt, _ = parse_datetime(last_seen_str)
                if dt:
                    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
                    if dt >= cutoff:
                        return True
                else:
                    return True

        return False

    def mark_seen(self, job: dict):
        key, now = job_key(job), _now()
        ct_hash = company_title_hash(job.get("company", ""), job.get("title", ""))
        if ct_hash:
            self._company_title_seen[ct_hash] = now

        rec = self.records.get(key)
        if rec:
            rec["last_seen_at"] = now
            # Backfill metadata for records created by earlier versions. Keep
            # existing non-empty values, but never substitute first_seen_at for
            # a missing provider publication timestamp.
            for field in (
                "source", "external_id", "url", "job_url", "title", "company",
                "location", "posted_at", "posted_at_display", "date_status", "is_remote",
                "match_score", "applicants", "applicants_display", "tags", "ct_hash",
            ):
                value = job.get(field)
                if value not in (None, "") and (
                    rec.get(field) in (None, "")
                    or (field == "date_status" and rec.get(field) == "unknown" and value != "unknown")
                ):
                    rec[field] = value
            return
        self.records[key] = {
            "id": key,
            "source": job["source"],
            "external_id": job.get("external_id"),
            "url": job["url"],
            "job_url": job["url"],
            "title": job["title"],
            "company": job["company"],
            "location": job.get("location", ""),
            "posted_at": job.get("posted_at"),
            "posted_at_display": job.get("posted_at_display", ""),
            "date_status": job.get("date_status", "unknown"),
            "is_remote": job.get("is_remote"),
            "first_seen_at": now,
            "last_seen_at": now,
            "match_score": job.get("match_score"),
            "applicants": job.get("applicants"),
            "applicants_display": job.get("applicants_display", ""),
            "tags": job.get("tags", []),
            "ct_hash": ct_hash,
        }
        self._similar.setdefault((job["title"].lower(), job["company"].lower()), job["source"])

    def possible_duplicate_of(self, job: dict):
        """Name of another source that already listed the same title+company, else None. Informational only."""
        other = self._similar.get((job["title"].lower(), job["company"].lower()))
        return other if other and other != job["source"] else None

    def save(self):
        cutoff = (datetime.now(timezone.utc) - timedelta(days=PRUNE_AFTER_DAYS)).isoformat()
        self.records = {k: v for k, v in self.records.items() if v.get("last_seen_at", cutoff) >= cutoff}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.records, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def reset(self):
        self.records, self._similar, self._company_title_seen = {}, {}, {}
        if self.path.exists():
            self.path.unlink()
