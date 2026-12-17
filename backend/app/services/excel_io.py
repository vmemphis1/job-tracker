from __future__ import annotations

import io
import re
import sqlite3
import warnings
from datetime import date, datetime
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.database import local_today_iso, utc_now_iso
from app.services.scanner import key_for_link

warnings.filterwarnings("ignore", message=r".*extension is not supported and will be removed")


def _clean_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


def _parse_fuzzy_date(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    if not text:
        return None
    m_iso = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", text)
    if m_iso:
        try:
            return date.fromisoformat(m_iso.group(1)).isoformat()
        except ValueError:
            pass
    for fmt in ("%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _to_iso_date(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    return _parse_fuzzy_date(val)


def _parse_priority(val: Any) -> str:
    s = _clean_str(val).upper()
    if s and s[0] in ("A", "B", "C"):
        return s[0]
    return "B"


def _parse_fit(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        n = int(float(val))
        return n if 1 <= n <= 5 else None
    except (ValueError, TypeError):
        return None


def _cell_url(ws: Any, row: int, col: int | None) -> tuple[str, str]:
    if not col:
        return "", ""
    cell = ws.cell(row=row, column=col)
    label = _clean_str(cell.value)
    if cell.hyperlink and cell.hyperlink.target:
        return cell.hyperlink.target.strip(), label
    if label.startswith(("http://", "https://")):
        return label, "View posting"
    return "", label


def _detect_header_row(ws: Any) -> tuple[int | None, dict[str, int]]:
    """Scan rows 1..8 to locate the header row and map normalized header names to 1-based column indices."""
    markers = {"company", "company / employer", "university", "role", "program / role", "project / scholarship"}
    for r in range(1, min(ws.max_row + 1, 9)):
        col_map: dict[str, int] = {}
        for c in range(1, min(ws.max_column + 1, 30)):
            val = ws.cell(row=r, column=c).value
            if val is not None and str(val).strip():
                norm = re.sub(r"\s+", " ", str(val).strip().lower())
                col_map[norm] = c
        if any(m in col_map for m in markers):
            return r, col_map
    return None, {}


def _find_col(col_map: dict[str, int], *prefixes: str) -> int | None:
    for p in prefixes:
        if p in col_map:
            return col_map[p]
    for p in prefixes:
        for k, idx in col_map.items():
            if k.startswith(p) or p in k:
                return idx
    return None


def _normalize_region_from_find(raw_region: str, known_regions: list[str]) -> str:
    r = raw_region.strip()
    if not r:
        return ""
    low = r.lower()
    for kr in known_regions:
        if kr.lower() == low or kr.lower().startswith(low + " ") or kr.lower().startswith(low + "("):
            return kr
    mapping = {
        "us": "United States",
        "usa": "United States",
        "uk": "United Kingdom",
        "london": "United Kingdom",
        "au": "Australia",
        "aus": "Australia",
    }
    return mapping.get(low, r)


def import_workbook_bytes(
    conn: sqlite3.Connection,
    content: bytes,
    known_regions: list[str] | None = None,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    wb = load_workbook(io.BytesIO(content), data_only=True)
    now = utc_now_iso()
    today = local_today_iso()
    regions = known_regions or ["United States", "United Kingdom", "Australia", "Remote"]

    stats = {
        "sheets_processed": [],
        "jobs_added": 0,
        "jobs_updated": 0,
        "jobs_skipped": 0,
        "new_finds_added": 0,
        "watchlist_added": 0,
        "watchlist_skipped": 0,
        "seen_keys_added": 0,
    }

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        low_name = sheet_name.strip().lower()
        if low_name == "summary" or "phd" in low_name:
            continue

        header_row, col_map = _detect_header_row(ws)
        if not header_row:
            continue
        if "university" in col_map and any("project" in k for k in col_map):
            continue

        stats["sheets_processed"].append(sheet_name)

        # ---- Watchlist sheet
        if "watchlist" in low_name or ("program / role" in col_map and "expected to open" in col_map):
            c_pri = _find_col(col_map, "priority")
            c_co = _find_col(col_map, "company / employer", "company")
            c_prog = _find_col(col_map, "program / role", "program", "role")
            c_loc = _find_col(col_map, "location")
            c_track = _find_col(col_map, "track")
            c_deadline = _find_col(col_map, "closing date")
            c_exp = _find_col(col_map, "imported opening note", "expected to open", "expected")
            c_confirmed = _find_col(col_map, "confirmed opening date")
            c_previous = _find_col(col_map, "previous round opening date")
            c_open_source = _find_col(col_map, "previous round source")
            c_why = _find_col(col_map, "why watch", "why")
            c_elig = _find_col(col_map, "eligibility", "watch")
            c_link = _find_col(col_map, "link")
            c_status = _find_col(col_map, "status")
            c_notes = _find_col(col_map, "notes")

            for r in range(header_row + 1, ws.max_row + 1):
                company = _clean_str(ws.cell(r, c_co).value) if c_co else ""
                program = _clean_str(ws.cell(r, c_prog).value) if c_prog else ""
                if not company and not program:
                    continue
                if not company:
                    company = "Unknown"
                if not program:
                    program = company
                url, _ = _cell_url(ws, r, c_link)
                existing = conn.execute(
                    "SELECT * FROM watchlist_items WHERE lower(company) = lower(?) AND lower(program) = lower(?)",
                    (company, program),
                ).fetchone()
                if existing and not overwrite_existing:
                    stats["watchlist_skipped"] += 1
                    continue
                vals = (
                    _parse_priority(ws.cell(r, c_pri).value if c_pri else None),
                    company,
                    program,
                    _clean_str(ws.cell(r, c_loc).value) if c_loc else "",
                    _clean_str(ws.cell(r, c_track).value) if c_track else "",
                    _clean_str(ws.cell(r, c_exp).value) if c_exp else "",
                    (_to_iso_date(ws.cell(r, c_deadline).value) or "") if c_deadline else "",
                    _to_iso_date(ws.cell(r, c_confirmed).value) if c_confirmed else existing["confirmed_open_date"] if existing else None,
                    _to_iso_date(ws.cell(r, c_previous).value) if c_previous else existing["previous_open_date"] if existing else None,
                    _clean_str(ws.cell(r, c_open_source).value) if c_open_source else existing["previous_open_source"] if existing else "",
                    _clean_str(ws.cell(r, c_why).value) if c_why else "",
                    _clean_str(ws.cell(r, c_elig).value) if c_elig else "",
                    url,
                    _clean_str(ws.cell(r, c_status).value) or "Watching" if c_status else "Watching",
                    _clean_str(ws.cell(r, c_notes).value) if c_notes else "",
                )
                if existing:
                    conn.execute(
                        """
                        UPDATE watchlist_items
                        SET priority=?, company=?, program=?, location=?, track=?, expected_open=?, closes_date=?,
                            confirmed_open_date=?, previous_open_date=?, previous_open_source=?,
                            why_watch=?, eligibility_notes=?, link=?, status=?, notes=?, updated_at=?
                        WHERE id=?
                        """,
                        (*vals, now, existing["id"]),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO watchlist_items (
                            priority, company, program, location, track, expected_open, closes_date,
                            confirmed_open_date, previous_open_date, previous_open_source,
                            why_watch, eligibility_notes, link, status, notes, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (*vals, now, now),
                    )
                    stats["watchlist_added"] += 1
            continue

        # ---- Job or New Finds sheet
        is_new_finds = "new finds" in low_name or "found on" in col_map
        c_pri = _find_col(col_map, "priority")
        c_fit = _find_col(col_map, "fit")
        c_found = _find_col(col_map, "found on", "found")
        c_co = _find_col(col_map, "company")
        c_role = _find_col(col_map, "role", "title")
        c_loc = _find_col(col_map, "location")
        c_region = _find_col(col_map, "region")
        c_track = _find_col(col_map, "track")
        c_level = _find_col(col_map, "level")
        c_why = _find_col(col_map, "why it fits", "why it was flagged", "why")
        c_watch = _find_col(col_map, "watch-outs", "watch")
        c_pay = _find_col(col_map, "pay", "salary", "comp")
        c_posted = _find_col(col_map, "posted")
        c_closes = _find_col(col_map, "closes", "deadline")
        c_source = _find_col(col_map, "source")
        c_link = _find_col(col_map, "link")
        c_status = _find_col(col_map, "status")
        c_notes = _find_col(col_map, "notes")
        c_key = _find_col(col_map, "key")

        for r in range(header_row + 1, ws.max_row + 1):
            company = _clean_str(ws.cell(r, c_co).value) if c_co else ""
            role = _clean_str(ws.cell(r, c_role).value) if c_role else ""
            if not company and not role:
                continue
            if not company:
                company = "Unknown"
            if not role:
                role = "Untitled role"

            url, _ = _cell_url(ws, r, c_link)
            raw_key = _clean_str(ws.cell(r, c_key).value) if c_key else ""
            dedupe_key = raw_key or (key_for_link(url) if url else None)

            if is_new_finds:
                raw_reg = _clean_str(ws.cell(r, c_region).value) if c_region else ""
                region = _normalize_region_from_find(raw_reg, regions)
                track = ""
                bucket = "new_find"
            else:
                region = sheet_name.strip()
                track = _clean_str(ws.cell(r, c_track).value) if c_track else ""
                bucket = "tracked"

            status = _clean_str(ws.cell(r, c_status).value) or "Not started" if c_status else "Not started"
            existing = None
            if dedupe_key:
                existing = conn.execute("SELECT id, region, bucket FROM jobs WHERE dedupe_key = ?", (dedupe_key,)).fetchone()
                # If the same posting key appears on multiple regional sheets, scope the key by region.
                if existing and existing["region"] != region and bucket == "tracked" and existing["bucket"] == "tracked":
                    dedupe_key = f"{dedupe_key}::{region.lower()}"
                    existing = conn.execute("SELECT id, region, bucket FROM jobs WHERE dedupe_key = ?", (dedupe_key,)).fetchone()
            else:
                existing = conn.execute(
                    "SELECT id, bucket FROM jobs WHERE lower(company) = lower(?) AND lower(role) = lower(?) AND lower(region) = lower(?)",
                    (company, role, region),
                ).fetchone()

            if existing and not overwrite_existing:
                stats["jobs_skipped"] += 1
                if raw_key:
                    cur = conn.execute(
                        "INSERT OR IGNORE INTO seen_keys (kind, key, first_seen_date) VALUES ('job', ?, ?)",
                        (raw_key, today),
                    )
                    stats["seen_keys_added"] += cur.rowcount
                continue

            if status == "Not started":
                bucket = existing["bucket"] if existing else "new_find"
            applied_at = now if status in ("Applied", "Online assessment", "Interviewing", "Offer") else None
            vals = (
                bucket,
                dedupe_key,
                _parse_priority(ws.cell(r, c_pri).value if c_pri else None),
                _parse_fit(ws.cell(r, c_fit).value if c_fit else None),
                company,
                role,
                _clean_str(ws.cell(r, c_loc).value) if c_loc else "",
                region,
                track,
                _clean_str(ws.cell(r, c_level).value) if c_level else "",
                _clean_str(ws.cell(r, c_why).value) if c_why else "",
                _clean_str(ws.cell(r, c_watch).value) if c_watch else "",
                _clean_str(ws.cell(r, c_pay).value) or "Not stated" if c_pay else "Not stated",
                _to_iso_date(ws.cell(r, c_posted).value if c_posted else None),
                _to_iso_date(ws.cell(r, c_closes).value if c_closes else None),
                _to_iso_date(ws.cell(r, c_found).value if c_found else None),
                _clean_str(ws.cell(r, c_source).value) or "Excel import" if c_source else "Excel import",
                url,
                status,
                _clean_str(ws.cell(r, c_notes).value) if c_notes else "",
                applied_at,
            )

            if existing:
                conn.execute(
                    """
                    UPDATE jobs
                    SET bucket=?, priority=?, fit=?, company=?, role=?, location=?, region=?, track=?,
                        level=?, why_fits=?, watch_outs=?, pay=?, posted_date=?, closes_date=?,
                        found_date=?, source=?, link=?, status=?, notes=?, updated_at=?
                    WHERE id=?
                    """,
                    (vals[0], *vals[2:20], now, existing["id"]),
                )
                stats["jobs_updated"] += 1
            else:
                conn.execute(
                    """
                    INSERT INTO jobs (
                        bucket, dedupe_key, priority, fit, company, role, location, region, track,
                        level, why_fits, watch_outs, pay, posted_date, closes_date, found_date,
                        source, link, status, notes, applied_at, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (*vals, now, now),
                )
                if is_new_finds:
                    stats["new_finds_added"] += 1
                else:
                    stats["jobs_added"] += 1

            if raw_key:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO seen_keys (kind, key, first_seen_date) VALUES ('job', ?, ?)",
                    (raw_key, today),
                )
                stats["seen_keys_added"] += cur.rowcount
            elif dedupe_key:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO seen_keys (kind, key, first_seen_date) VALUES ('job', ?, ?)",
                    (dedupe_key, today),
                )
                stats["seen_keys_added"] += cur.rowcount

    return stats


# ------------------------------------------------------------------ Exporter
HEADER_FILL = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
HEADER_FONT = Font(name="Arial", size=10, bold=True, color="FFFFFF")
TITLE_FONT = Font(name="Arial", size=13, bold=True, color="0F172A")
SUBTITLE_FONT = Font(name="Arial", size=10, italic=True, color="475569")
BODY_FONT = Font(name="Arial", size=10, color="0F172A")
LINK_FONT = Font(name="Arial", size=10, color="1D4ED8", underline="single")
EDIT_FILL = PatternFill(start_color="FFF9E5", end_color="FFF9E5", fill_type="solid")
ROW_BORDER = Border(bottom=Side(style="thin", color="E2E8F0"))


def _style_sheet(ws: Any, title: str, subtitle: str, headers: list[str], widths: list[int]) -> None:
    ws["A1"] = title
    ws["A1"].font = TITLE_FONT
    ws["A2"] = subtitle
    ws["A2"].font = SUBTITLE_FONT
    for idx, (h, w) in enumerate(zip(headers, widths), 1):
        cell = ws.cell(row=4, column=idx, value=h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical="center", horizontal="left", wrap_text=True)
        ws.column_dimensions[get_column_letter(idx)].width = w
    ws.row_dimensions[4].height = 24
    ws.freeze_panes = "A5"


def export_workbook_bytes(conn: sqlite3.Connection) -> bytes:
    wb = Workbook()
    # Summary sheet
    ws_sum = wb.active
    ws_sum.title = "Summary"
    ws_sum["A1"] = "Job Tracker — Export Summary"
    ws_sum["A1"].font = TITLE_FONT
    ws_sum["A2"] = f"Exported {datetime.now().strftime('%d %b %Y %H:%M')}"
    ws_sum["A2"].font = SUBTITLE_FONT

    counts = {
        "Tracked roles": conn.execute("SELECT COUNT(*) FROM jobs WHERE bucket='tracked'").fetchone()[0],
        "New Finds": conn.execute("SELECT COUNT(*) FROM jobs WHERE bucket='new_find'").fetchone()[0],
        "Applied / Active": conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE status IN ('Applied', 'Online assessment', 'Interviewing', 'Offer')"
        ).fetchone()[0],
        "Interviewing": conn.execute("SELECT COUNT(*) FROM jobs WHERE status='Interviewing'").fetchone()[0],
        "Offers": conn.execute("SELECT COUNT(*) FROM jobs WHERE status='Offer'").fetchone()[0],
        "Watchlist programs": conn.execute("SELECT COUNT(*) FROM watchlist_items").fetchone()[0],
    }
    last_scan = conn.execute("SELECT finished_at FROM scan_runs WHERE status='completed' ORDER BY id DESC LIMIT 1").fetchone()
    ws_sum["A4"] = "Metric"
    ws_sum["B4"] = "Value"
    ws_sum["A4"].fill = HEADER_FILL
    ws_sum["A4"].font = HEADER_FONT
    ws_sum["B4"].fill = HEADER_FILL
    ws_sum["B4"].font = HEADER_FONT
    ws_sum.column_dimensions["A"].width = 30
    ws_sum.column_dimensions["B"].width = 28

    row_i = 5
    for label, val in counts.items():
        ws_sum.cell(row=row_i, column=1, value=label).font = BODY_FONT
        ws_sum.cell(row=row_i, column=2, value=val).font = BODY_FONT
        row_i += 1
    ws_sum.cell(row=row_i, column=1, value="Last automated check").font = BODY_FONT
    ws_sum.cell(row=row_i, column=2, value=last_scan["finished_at"] if last_scan else "Never").font = BODY_FONT

    # Group tracked jobs by region
    tracked = conn.execute(
        "SELECT * FROM jobs WHERE bucket='tracked' ORDER BY priority ASC, COALESCE(fit, 0) DESC, company ASC"
    ).fetchall()
    by_region: dict[str, list[sqlite3.Row]] = {}
    for row in tracked:
        reg = (row["region"] or "General")[:31]
        by_region.setdefault(reg, []).append(row)
    if not by_region:
        by_region["Tracked Jobs"] = []

    job_headers = [
        "Priority", "Fit (1–5)", "Company", "Role", "Location", "Track", "Level",
        "Why it fits you", "Watch-outs / requirements", "Pay", "Posted", "Closes",
        "Source", "Link", "Status (you edit)", "Notes (you edit)", "Key",
    ]
    job_widths = [10, 10, 24, 34, 22, 18, 14, 42, 38, 20, 13, 13, 15, 14, 18, 32, 26]

    for reg_name, rows in by_region.items():
        safe_title = re.sub(r"[\\/*?:\[\]]", "-", reg_name)[:31] or "Jobs"
        ws = wb.create_sheet(title=safe_title)
        _style_sheet(ws, f"{reg_name}: tracked roles", f"{len(rows)} roles exported from Job Tracker", job_headers, job_widths)
        for idx, j in enumerate(rows, 5):
            vals = [
                j["priority"], j["fit"], j["company"], j["role"], j["location"], j["track"], j["level"],
                j["why_fits"], j["watch_outs"], j["pay"], j["posted_date"], j["closes_date"],
                j["source"], "View posting" if j["link"] else "", j["status"], j["notes"], j["dedupe_key"],
            ]
            for c_i, v in enumerate(vals, 1):
                cell = ws.cell(row=idx, column=c_i, value=v)
                cell.font = BODY_FONT
                cell.border = ROW_BORDER
                cell.alignment = Alignment(vertical="top", wrap_text=(c_i in {3, 4, 5, 8, 9, 10, 16}),
                                           horizontal="center" if c_i in {1, 2} else "left")
            if j["link"]:
                lc = ws.cell(row=idx, column=14)
                lc.hyperlink = j["link"]
                lc.font = LINK_FONT
            ws.cell(row=idx, column=15).fill = EDIT_FILL
            ws.cell(row=idx, column=16).fill = EDIT_FILL
        ws.auto_filter.ref = f"A4:Q{max(len(rows) + 4, 5)}"

    # Watchlist sheet
    ws_w = wb.create_sheet(title="Watchlist")
    w_headers = [
        "Priority", "Company / employer", "Program / role", "Location", "Track",
        "Imported opening note", "Why watch it", "Eligibility / notes", "Link",
        "Status (you edit)", "Notes (you edit)", "Closing date", "Confirmed opening date",
        "Previous round opening date", "Previous round source",
    ]
    w_widths = [10, 26, 36, 22, 18, 24, 40, 36, 14, 16, 30, 18, 23, 27, 42]
    w_rows = conn.execute("SELECT * FROM watchlist_items ORDER BY priority ASC, company ASC").fetchall()
    _style_sheet(ws_w, "Watchlist: upcoming programs and intakes", f"{len(w_rows)} programs", w_headers, w_widths)
    for idx, w in enumerate(w_rows, 5):
        vals = [
            w["priority"], w["company"], w["program"], w["location"], w["track"],
            w["expected_open"], w["why_watch"], w["eligibility_notes"],
            "Open page" if w["link"] else "", w["status"], w["notes"], w["closes_date"],
            w["confirmed_open_date"], w["previous_open_date"], w["previous_open_source"],
        ]
        for c_i, v in enumerate(vals, 1):
            cell = ws_w.cell(row=idx, column=c_i, value=v)
            cell.font = BODY_FONT
            cell.border = ROW_BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=(c_i in {2, 3, 4, 6, 7, 8, 11}),
                                       horizontal="center" if c_i == 1 else "left")
        if w["link"]:
            lc = ws_w.cell(row=idx, column=9)
            lc.hyperlink = w["link"]
            lc.font = LINK_FONT
        ws_w.cell(row=idx, column=10).fill = EDIT_FILL
        ws_w.cell(row=idx, column=11).fill = EDIT_FILL
    ws_w.auto_filter.ref = f"A4:O{max(len(w_rows) + 4, 5)}"

    # New Finds sheet
    ws_nf = wb.create_sheet(title="New Finds")
    nf_headers = [
        "Priority (suggested)", "Found on", "Company", "Role", "Location", "Region", "Level",
        "Why it was flagged", "Watch-outs / requirements", "Pay", "Posted", "Closes",
        "Source", "Link", "Status (you edit)", "Notes (you edit)", "Key",
    ]
    nf_rows = conn.execute(
        "SELECT * FROM jobs WHERE bucket='new_find' ORDER BY found_date DESC, priority ASC, company ASC"
    ).fetchall()
    _style_sheet(ws_nf, "New Finds: suggested listings from automated scans", f"{len(nf_rows)} items", nf_headers, job_widths)
    for idx, j in enumerate(nf_rows, 5):
        vals = [
            j["priority"], j["found_date"], j["company"], j["role"], j["location"], j["region"], j["level"],
            j["why_fits"], j["watch_outs"], j["pay"], j["posted_date"], j["closes_date"],
            j["source"], "View posting" if j["link"] else "", j["status"], j["notes"], j["dedupe_key"],
        ]
        for c_i, v in enumerate(vals, 1):
            cell = ws_nf.cell(row=idx, column=c_i, value=v)
            cell.font = BODY_FONT
            cell.border = ROW_BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=(c_i in {3, 4, 5, 8, 9, 10, 16}),
                                       horizontal="center" if c_i == 1 else "left")
        if j["link"]:
            lc = ws_nf.cell(row=idx, column=14)
            lc.hyperlink = j["link"]
            lc.font = LINK_FONT
        ws_nf.cell(row=idx, column=15).fill = EDIT_FILL
        ws_nf.cell(row=idx, column=16).fill = EDIT_FILL
    ws_nf.auto_filter.ref = f"A4:Q{max(len(nf_rows) + 4, 5)}"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
