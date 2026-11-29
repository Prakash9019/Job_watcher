"""Consolidates all collected job links across the workspace.
Enforces strict candidate preferences:
1. ZERO Internships (all internships, trainees, apprentices, campus programs strictly purged).
2. ZERO Excluded Technologies (.NET, C#, PHP, Angular, Flutter, Ruby, Salesforce, QA, etc. purged).
3. 0-2 Years Experience Maximum (all senior, lead, staff, manager, 3+ years purged).
4. Application Count Filtering (identifies and prioritizes postings with < 100 applications).
5. Freshness Slices:
   - All Jobs (Master Historical Archive - clean, permanently preserved)
   - Last 24 Hours (Rolling daily window)
   - Last 3-4 Hours (Fresh window)
   - Last 1-2 Hours (Ultra-fresh window - uploaded within 1-2 hours)
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from datetime import datetime, timezone, timedelta
import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

ROOT_DIR = Path(__file__).resolve().parent
NOW = datetime.now(timezone.utc)

all_jobs: dict[str, dict] = {}

EXCLUDE_SKILLS = [
    ".net", "dotnet", "asp.net", "c#", "c sharp", "csharp", "c-sharp", "vb.net", "wpf", "wcf", "blazor",
    "flutter", "dart", "angular", "angularjs", "php", "wordpress", "laravel", "symfony", "codeigniter",
    "ruby", "rails", "ruby on rails", "ios", "swift", "objective-c",
    "salesforce", "apex", "sap", "abap",
    "qa", "qa engineer", "qa test", "quality assurance", "test engineer", "software test engineer",
    "sdet", "testing", "manual testing", "automation testing",
    "articulate", "e-learning", "elearning",
]

INTERN_KEYWORDS = [
    "intern", "interns", "internship", "internships", "trainee", "trainees",
    "apprentice", "apprenticeship", "campus", "co-op", "coop"
]

SENIOR_KEYWORDS = [
    "senior", "sr.", "sr ", "lead", "principal", "staff", "manager", "director", "head of",
    "architect", "sde 2", "sde ii", "sde-2", "sde-ii", "sde 3", "sde iii",
    "software engineer 2", "software engineer ii",
    "3+", "4+", "5+", "6+", "7+", "8+"
]

NON_TECH_KEYWORDS = [
    "recruiter", "recruitment", "talent acquisition", "human resources", "hr executive",
    "mechanical", "civil", "electrical engineer", "hardware lab",
    "sales executive", "business development executive", "bde", "accountant", "content writer"
]

SRC_MAP = {
    "linkedin": "LinkedIn",
    "indeed": "Indeed",
    "remoteok": "Remote OK",
    "remote ok": "Remote OK",
    "remotive": "Remotive",
    "jobicy": "Jobicy",
    "himalayas": "Himalayas",
    "wwr": "We Work Remotely",
    "we work remotely": "We Work Remotely",
    "yc": "Y Combinator",
    "ycombinator": "Y Combinator",
    "y combinator": "Y Combinator",
    "hn": "Hacker News",
    "hackernews": "Hacker News",
    "hacker news": "Hacker News",
    "greenhouse": "Greenhouse",
    "lever": "Lever",
    "zip_recruiter": "ZipRecruiter",
    "glassdoor": "Glassdoor",
    "google": "Google Jobs",
    "naukri": "Naukri",
}


def is_job_eligible(job: dict) -> tuple[bool, str]:
    """Strict evaluation filter against user criteria."""
    title = " " + str(job.get("title", "")).lower() + " "

    # 1. Zero Internship Policy
    for kw in INTERN_KEYWORDS:
        if re.search(rf'(?<![a-zA-Z0-9_]){re.escape(kw)}s?(?![a-zA-Z0-9_])', title):
            return False, f"Internship excluded: '{kw}'"

    # 2. Excluded Skills (.NET, C#, PHP, Angular, Flutter, etc.)
    for kw in EXCLUDE_SKILLS:
        pat = re.escape(kw)
        if kw[0].isalnum() or kw.startswith('.'):
            pat = r'(?<![a-zA-Z0-9_])' + pat
        if kw[-1].isalnum() or kw.endswith('#') or kw.endswith('+'):
            pat = pat + r'(?![a-zA-Z0-9_])'
        if re.search(pat, title):
            return False, f"Excluded skill: '{kw}'"

    # 3. Seniority Exclusion (candidate has 0-2 yrs experience)
    for kw in SENIOR_KEYWORDS:
        if re.search(rf'(?<![a-zA-Z0-9_]){re.escape(kw)}', title):
            return False, f"Seniority excluded: '{kw}'"

    # 4. Non-Technical Roles
    for kw in NON_TECH_KEYWORDS:
        if re.search(rf'(?<![a-zA-Z0-9_]){re.escape(kw)}', title):
            return False, f"Non-technical role excluded: '{kw}'"

    # 5. Max Applicant Count (reject if known and > 100)
    app = job.get("applicants")
    if app is not None and isinstance(app, (int, float)) and app > 100:
        return False, f"Over 100 applicants ({app})"

    return True, "Eligible"


def parse_job_timestamp(job: dict) -> float:
    """Return epoch seconds; date-only timestamps are unknown to minute-window views."""
    if job.get("date_status") == "date_only":
        return 0.0
    p = str(job.get("posted_at", "")).strip().lower()
    if not p or p in ("unknown", "none", "nan", ""):
        if job.get("discovered_at"):
            try:
                return datetime.fromisoformat(str(job["discovered_at"]).replace("Z", "+00:00")).timestamp()
            except Exception:
                pass
        return 0.0

    m_min = re.search(r"(\d+)\s*minute", p)
    if m_min:
        return NOW.timestamp() - int(m_min.group(1)) * 60
    m_hr = re.search(r"(\d+)\s*hour", p)
    if m_hr:
        return NOW.timestamp() - int(m_hr.group(1)) * 3600
    if p in ("just now", "today"):
        return NOW.timestamp()
    if p == "yesterday":
        return NOW.timestamp() - 86400

    try:
        if re.match(r"^\d{4}-\d{2}-\d{2}$", p):
            dt = datetime.fromisoformat(p).replace(tzinfo=timezone.utc)
            return dt.timestamp()
        dt = datetime.fromisoformat(p.replace("Z", "+00:00"))
        return dt.timestamp()
    except Exception:
        return 0.0


def get_job_age_hours(job: dict) -> float:
    """Calculate age in hours. Unknown without recent discovery is treated as > 24h."""
    ts = parse_job_timestamp(job)
    if ts <= 0:
        return 999999.0
    diff_sec = NOW.timestamp() - ts
    return max(0.0, diff_sec / 3600.0)


def add_job(source, title, company, location, posted_at, url, score=None, discovered_at=None, applicants=None, applicants_display="", date_status=None):
    if not url or not str(url).startswith("http"):
        return
    url_clean = str(url).strip().rstrip("/")
    src = str(source or "Unknown").strip()
    src_clean = SRC_MAP.get(src.lower(), src)

    job_dict = {
        "source": src_clean,
        "title": str(title or "Unknown").strip(),
        "company": str(company or "Unknown").strip(),
        "location": str(location or "").strip() or "Not stated",
        "posted_at": str(posted_at or "").strip() or "Unknown",
        "date_status": str(date_status or "unknown"),
        "match_score": score if score not in (None, "", "None") else "n/a",
        "discovered_at": str(discovered_at or "").strip() or NOW.isoformat()[:19],
        "url": url_clean,
        "applicants": int(applicants) if isinstance(applicants, (int, float)) else None,
        "applicants_display": str(applicants_display or (f"{applicants} applicants" if isinstance(applicants, int) else "")),
    }

    # Strict filtering: Discard any internship, excluded skill, seniority > 2 yrs, or non-tech role
    ok, reason = is_job_eligible(job_dict)
    if not ok:
        return

    if url_clean not in all_jobs:
        all_jobs[url_clean] = job_dict
    else:
        existing = all_jobs[url_clean]
        if existing["location"] == "Not stated" and location:
            existing["location"] = str(location).strip()
        if existing["posted_at"] == "Unknown" and posted_at:
            existing["posted_at"] = str(posted_at).strip()
        if existing.get("date_status") in (None, "unknown") and date_status:
            existing["date_status"] = date_status
        if existing["match_score"] == "n/a" and score not in (None, "", "None"):
            existing["match_score"] = score
        if existing["applicants"] is None and applicants is not None:
            existing["applicants"] = int(applicants)
            existing["applicants_display"] = str(applicants_display or f"{applicants} applicants")


def load_all_sources():
    # 0. existing consolidated_jobs.json (if present, will be cleaned through add_job filter)
    p0 = ROOT_DIR / "consolidated_jobs.json"
    if p0.exists():
        try:
            items = json.loads(p0.read_text(encoding="utf-8"))
            if isinstance(items, list):
                for r in items:
                    add_job(r.get("source"), r.get("title"), r.get("company"), r.get("location"),
                            r.get("posted_at"), r.get("url"), r.get("match_score"), r.get("discovered_at"),
                            r.get("applicants"), r.get("applicants_display", ""), r.get("date_status"))
        except Exception as e:
            print(f"Warning reading {p0}: {e}")

    # 1. remote-job-watcher/output/jobs.csv
    p1 = ROOT_DIR / "remote-job-watcher" / "output" / "jobs.csv"
    if p1.exists():
        try:
            df = pd.read_csv(p1)
            for _, r in df.iterrows():
                add_job(r.get("source"), r.get("title"), r.get("company"), r.get("location"),
                        r.get("posted_at"), r.get("url"), r.get("match_score"), r.get("discovered_at"))
        except Exception as e:
            print(f"Warning reading {p1}: {e}")

    # 2. remote-job-watcher/output/jobs.xlsx
    p2 = ROOT_DIR / "remote-job-watcher" / "output" / "jobs.xlsx"
    if p2.exists():
        try:
            wb = openpyxl.load_workbook(p2)
            ws = wb.active
            for row in ws.iter_rows(min_row=2, values_only=True):
                if row and len(row) >= 8:
                    add_job(row[1], row[2], row[3], row[4], row[5], row[7], row[6], row[0])
        except Exception as e:
            print(f"Warning reading {p2}: {e}")

    # 3. root jobs.csv
    p3 = ROOT_DIR / "jobs.csv"
    if p3.exists():
        try:
            df = pd.read_csv(p3)
            for _, r in df.iterrows():
                add_job(r.get("site"), r.get("title"), r.get("company"), r.get("location"),
                        r.get("date_posted"), r.get("job_url"))
        except Exception as e:
            print(f"Warning reading {p3}: {e}")

    # 4. remote-job-watcher/state/seen_jobs.json
    p4 = ROOT_DIR / "remote-job-watcher" / "state" / "seen_jobs.json"
    if p4.exists():
        try:
            data = json.loads(p4.read_text(encoding="utf-8"))
            for k, v in data.items():
                if isinstance(v, dict):
                    add_job(v.get("source"), v.get("title"), v.get("company"), v.get("location"),
                            v.get("posted_at"), v.get("url"), v.get("match_score"), v.get("first_seen_at"),
                            v.get("applicants"), v.get("applicants_display", ""), v.get("date_status"))
        except Exception as e:
            print(f"Warning reading {p4}: {e}")

    # 5. root seen_jobs.json
    p5 = ROOT_DIR / "seen_jobs.json"
    if p5.exists():
        try:
            data = json.loads(p5.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for k, v in data.items():
                    if isinstance(v, dict):
                        add_job(v.get("site") or v.get("source"), v.get("title"), v.get("company"),
                                v.get("location"), v.get("date_posted"), v.get("job_url") or v.get("url"))
        except Exception as e:
            print(f"Warning reading {p5}: {e}")

    # 6. data/seen_jobs.json (historical archive)
    p6 = ROOT_DIR / "data" / "seen_jobs.json"
    if p6.exists():
        try:
            data = json.loads(p6.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for k, v in data.items():
                    if isinstance(v, dict):
                        add_job(v.get("site") or v.get("source") or "LinkedIn", v.get("title"), v.get("company"),
                                v.get("location"), v.get("first_seen_at"), v.get("job_url") or v.get("url"),
                                score=v.get("match_score"), discovered_at=v.get("first_seen_at"))
        except Exception as e:
            print(f"Warning reading {p6}: {e}")

    # 7. remote-job-watcher/fresh_jobs.md
    p7 = ROOT_DIR / "remote-job-watcher" / "fresh_jobs.md"
    if p7.exists():
        try:
            text = p7.read_text(encoding="utf-8")
            for line in text.splitlines():
                if line.startswith("|") and "[Apply on LinkedIn]" in line:
                    parts = [p.strip() for p in line.split("|")]
                    if len(parts) >= 8:
                        title = re.sub(r"\*\*+", "", parts[3])
                        company = parts[4]
                        location = parts[5]
                        posted = parts[6]
                        m = re.search(r"\((https://[^\)]+)\)", parts[7])
                        if m:
                            add_job("LinkedIn", title, company, location, posted, m.group(1))
        except Exception as e:
            print(f"Warning reading {p7}: {e}")


def export_csv(jobs_list, path: Path):
    fields = ["source", "title", "company", "location", "posted_at", "match_score", "discovered_at", "applicants", "url"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(jobs_list)
    print(f"Saved CSV: {path} ({len(jobs_list)} jobs)")


def export_json(jobs_list, path: Path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(jobs_list, f, indent=2, ensure_ascii=False)
    print(f"Saved JSON: {path} ({len(jobs_list)} jobs)")


def export_excel(jobs_list, path: Path, title: str = "Jobs"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = title[:31]

    headers = ["Source", "Job Title", "Company", "Location", "Posted Date", "Match Score", "Discovered At", "Applicants", "Job URL"]
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    thin = Side(border_style="thin", color="D9D9D9")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    link_font = Font(name="Calibri", size=10, color="0563C1", underline="single")
    regular_font = Font(name="Calibri", size=10)

    ws.append(headers)
    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
    ws.row_dimensions[1].height = 24

    for r_idx, job in enumerate(jobs_list, start=2):
        row_vals = [
            job["source"],
            job["title"],
            job["company"],
            job["location"],
            job["posted_at"],
            job["match_score"],
            job["discovered_at"],
            job.get("applicants_display") or (f"{job['applicants']} applicants" if job.get("applicants") else "-"),
            job["url"],
        ]
        ws.append(row_vals)
        for col_num in range(1, len(headers) + 1):
            cell = ws.cell(row=r_idx, column=col_num)
            cell.border = border
            if col_num == 9:
                cell.hyperlink = job["url"]
                cell.font = link_font
            else:
                cell.font = regular_font
        ws.row_dimensions[r_idx].height = 20

    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 65)

    ws.freeze_panes = "A2"
    wb.save(path)
    print(f"Saved Excel: {path} ({len(jobs_list)} jobs)")


def export_markdown(jobs_list, path: Path, header_title: str = "Job Postings"):
    lines = [
        f"# {header_title}",
        f"\n*Generated on: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}* | Total Jobs: **{len(jobs_list)}**\n",
        "| # | Source | Job Title | Company | Location | Posted Date | Match Score | Applicants | Apply Link |",
        "|---|--------|-----------|---------|----------|-------------|-------------|------------|------------|",
    ]
    for i, j in enumerate(jobs_list, start=1):
        score = j['match_score'] if j['match_score'] != 'n/a' else '-'
        app_text = j.get("applicants_display") or (f"{j['applicants']}" if j.get("applicants") else "-")
        lines.append(
            f"| {i} | **{j['source']}** | {j['title']} | {j['company']} | {j['location']} | {j['posted_at']} | {score} | {app_text} | [Apply Here]({j['url']}) |"
        )

    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Saved Markdown: {path} ({len(jobs_list)} jobs)")


def main():
    load_all_sources()

    # Sort all eligible jobs: newest first
    jobs_all = sorted(all_jobs.values(), key=lambda j: parse_job_timestamp(j), reverse=True)
    jobs_24h = [j for j in jobs_all if get_job_age_hours(j) <= 24.5]
    jobs_4h = [j for j in jobs_all if get_job_age_hours(j) <= 4.0]
    jobs_2h = [j for j in jobs_all if get_job_age_hours(j) <= 2.0]

    print(f"\n==========================================")
    print(f"Master Clean Archive (0 Internships, 0 .NET/C#, <=2 Yrs): {len(jobs_all)}")
    print(f"Active Jobs (≤ 24 Hours): {len(jobs_24h)}")
    print(f"Fresh Jobs (≤ 3-4 Hours): {len(jobs_4h)}")
    print(f"Ultra-Fresh Jobs (≤ 1-2 Hours): {len(jobs_2h)}")
    print(f"==========================================")

    # 1. Master Historical Archive
    export_csv(jobs_all, ROOT_DIR / "consolidated_jobs.csv")
    export_json(jobs_all, ROOT_DIR / "consolidated_jobs.json")
    export_excel(jobs_all, ROOT_DIR / "consolidated_jobs.xlsx", title="All Clean Historical Jobs")
    export_markdown(jobs_all, ROOT_DIR / "CONSOLIDATED_JOBS.md", header_title="All Clean Historical Job Postings")

    # 2. Filtered 24-hour view
    export_csv(jobs_24h, ROOT_DIR / "consolidated_jobs_24h.csv")
    export_json(jobs_24h, ROOT_DIR / "consolidated_jobs_24h.json")
    export_excel(jobs_24h, ROOT_DIR / "consolidated_jobs_24h.xlsx", title="Jobs Last 24 Hours")
    export_markdown(jobs_24h, ROOT_DIR / "CONSOLIDATED_JOBS_24H.md", header_title="Fresh Postings (Last 24 Hours)")

    # 3. Filtered 3-4 hour view
    export_csv(jobs_4h, ROOT_DIR / "consolidated_jobs_4h.csv")
    export_json(jobs_4h, ROOT_DIR / "consolidated_jobs_4h.json")
    export_excel(jobs_4h, ROOT_DIR / "consolidated_jobs_4h.xlsx", title="Jobs Last 3-4 Hours")
    export_markdown(jobs_4h, ROOT_DIR / "CONSOLIDATED_JOBS_4H.md", header_title="Fresh Postings (Last 3-4 Hours)")

    # 4. Filtered 1-2 hour view (Ultra-Fresh)
    export_csv(jobs_2h, ROOT_DIR / "consolidated_jobs_2h.csv")
    export_json(jobs_2h, ROOT_DIR / "consolidated_jobs_2h.json")
    export_excel(jobs_2h, ROOT_DIR / "consolidated_jobs_2h.xlsx", title="Jobs Last 1-2 Hours")
    export_markdown(jobs_2h, ROOT_DIR / "CONSOLIDATED_JOBS_2H.md", header_title="Ultra-Fresh Postings (Last 1-2 Hours)")


if __name__ == "__main__":
    main()
