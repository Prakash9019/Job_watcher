"""Terminal block, log file, optional desktop notification, optional JSON/CSV output."""
from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

BAR = "=" * 60
CSV_FIELDS = ["discovered_at", "source", "title", "company", "location", "posted_at",
              "first_seen_at", "match_score", "url"]
# India has no DST, so a fixed +05:30 offset is correct for Asia/Kolkata without needing tzdata.
IST = timezone(timedelta(hours=5, minutes=30))


def now_ist() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def normalize_location(loc) -> str:
    """Collapse excessively long multi-country location lists (>5 countries including India)
    into 'Global / India (Remote)' so Markdown tables never wrap or break."""
    if isinstance(loc, list):
        parts = [str(x).strip() for x in loc if str(x).strip()]
        loc_str = ", ".join(parts)
    else:
        loc_str = str(loc or "").strip()
        parts = [p.strip() for p in loc_str.split(",") if p.strip()]
    if len(parts) > 5 and any("india" in p.lower() for p in parts):
        return "Global / India (Remote)"
    return loc_str


def _save_to_excel(job: dict, settings, discovered_at: str):
    path = Path(settings.excel_output)
    path.parent.mkdir(parents=True, exist_ok=True)
    
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        print("Note: openpyxl is not installed. Run 'pip install openpyxl' to enable Excel saving.", flush=True)
        return

    headers = ["Discovered At", "Source", "Job Title", "Company", "Location", "Posted Date", "Match Score", "Job URL"]
    
    if path.exists():
        wb = openpyxl.load_workbook(path)
        ws = wb.active
    else:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Jobs"
        
        # Write header
        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        ws.append(headers)
        for col_num in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_num)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")

    row_idx = ws.max_row + 1
    url = job.get("url", "")
    
    ws.cell(row=row_idx, column=1, value=discovered_at)
    ws.cell(row=row_idx, column=2, value=job.get("source", ""))
    ws.cell(row=row_idx, column=3, value=job.get("title", ""))
    ws.cell(row=row_idx, column=4, value=job.get("company", ""))
    ws.cell(row=row_idx, column=5, value=normalize_location(job.get("location")) or "not stated")
    ws.cell(row=row_idx, column=6, value=job.get("posted_at") or "unknown")
    ws.cell(row=row_idx, column=7, value=job.get("match_score", ""))
    
    url_cell = ws.cell(row=row_idx, column=8, value=url)
    if url:
        url_cell.hyperlink = url
        url_cell.font = Font(color="0563C1", underline="single")

    # Auto-adjust column widths
    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 3, 12)
        
    wb.save(path)


def format_job(job: dict, duplicate_of: str | None = None, first_seen: str | None = None) -> str:
    posted = job.get("posted_at_display") or "unknown"
    if job.get("date_status") == "unknown":
        posted = "unknown (source gave no date)"
    score = job.get("match_score")
    lines = [BAR, "NEW JOB FOUND", BAR,
             f"Source: {job['source']}", f"Title: {job['title']}", f"Company: {job['company']}",
             f"Location: {normalize_location(job.get('location')) or 'not stated'}",
             f"Posted: {posted}",
             f"First seen by watcher: {first_seen or now_ist()} (Asia/Kolkata)",
             f"Match score: {score if score is not None else 'n/a'}",
             f"URL: {job['url']}"]
    if duplicate_of:
        lines.append(f"Note: possible duplicate of a listing already seen on {duplicate_of}")
    lines.append(BAR)
    return "\n".join(lines)


def _beep():
    try:
        import winsound
        winsound.Beep(1000, 200)
        winsound.Beep(1400, 200)
    except ImportError:
        print("\a", end="", flush=True)


def emit_job(job: dict, settings, duplicate_of=None, discovered_at=None):
    """Print one job block and write it to every configured sink.
    discovered_at is the watcher's local first-seen time in Asia/Kolkata; it is never
    presented as the posted date."""
    discovered_at = discovered_at or now_ist()
    print("\n" + format_job(job, duplicate_of, first_seen=discovered_at), flush=True)

    log = Path(settings.log_file)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as f:
        f.write(f"[{discovered_at}] source={job['source']} | title={job['title']} | company={job['company']} | "
                f"location={job.get('location') or 'not stated'} | posted={job.get('posted_at') or 'unknown'} | "
                f"first_seen={discovered_at} | score={job.get('match_score', 'n/a')} | url={job['url']}\n")

    if settings.json_output:  # JSON Lines: one object per line, appended
        with open(settings.json_output, "a", encoding="utf-8") as f:
            f.write(json.dumps({**job, "discovered_at": discovered_at}, ensure_ascii=False) + "\n")
    if settings.csv_output:
        path = Path(settings.csv_output)
        new_file = not path.exists() or path.stat().st_size == 0
        with path.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            if new_file:
                w.writeheader()
            row = {k: job.get(k) if job.get(k) is not None else "" for k in CSV_FIELDS}
            row["discovered_at"] = discovered_at
            row["first_seen_at"] = discovered_at
            w.writerow(row)

    if settings.excel_output:
        _save_to_excel(job, settings, discovered_at)

    if settings.notify:
        try:
            from plyer import notification
            notification.notify(title=f"New job ({job['source']})", message=f"{job['title']} - {job['company']}", timeout=10)
        except Exception:
            pass
        _beep()


def print_summary(stats: dict):
    print("\nCycle summary:")
    print(f"- Sources queried: {stats['queried']}")
    print(f"- Raw results: {stats['raw']}")
    print(f"- Matching results: {stats['matching']}")
    print(f"- New results printed: {stats['new']}")
    print(f"- Skipped as already seen: {stats['seen']}")
    print(f"- Skipped as too old: {stats['old']}")
    print(f"- Filtered out (keywords/location/title/company/score/no date): {stats['filtered']}")
    print(f"- Failed sources: {len(stats['failed'])}" + (f" ({', '.join(stats['failed'])})" if stats["failed"] else ""))
    if not stats["new"]:
        print("\nNo new matching jobs found.")
