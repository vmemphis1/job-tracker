from __future__ import annotations

import io
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook

from app.database import db_session, init_db
from app.services.excel_io import export_workbook_bytes, import_workbook_bytes


def _make_sample_workbook() -> bytes:
    future_close = (date.today() + timedelta(days=14)).isoformat()
    recent_post = (date.today() - timedelta(days=5)).isoformat()
    today_iso = date.today().isoformat()

    wb = Workbook()
    ws_us = wb.active
    ws_us.title = "United States"
    ws_us["A1"] = "United States roles"
    ws_us.append([])
    ws_us.append([])
    ws_us.append([
        "Priority", "Fit (1–5)", "Company", "Role", "Location", "Track", "Level",
        "Why it fits you", "Watch-outs / requirements", "Pay", "Posted", "Closes",
        "Source", "Link", "Status (you edit)", "Notes (you edit)", "Key",
    ])
    ws_us.append([
        "A", 5, "Acme Corp", "Graduate Software Engineer", "New York, NY", "SWE", "Graduate",
        "Strong grad program", "Coding assessment", "Not stated", recent_post, future_close,
        "Careers", "View posting", "Interviewing", "Review algorithms", "acme:1001",
    ])
    ws_us.cell(row=5, column=14).hyperlink = "https://example.com/jobs/1001"

    # New Finds sheet with header on row 3
    ws_nf = wb.create_sheet("New Finds")
    ws_nf["A1"] = "New Finds"
    ws_nf.append([])
    ws_nf.append([
        "Priority (suggested)", "Found on", "Company", "Role", "Location", "Region", "Level",
        "Why it was flagged", "Watch-outs / requirements", "Pay", "Posted", "Closes",
        "Source", "Link", "Status (you edit)", "Notes (you edit)", "Key",
    ])
    ws_nf.append([
        "B", today_iso, "Example Tech", "Junior Backend Engineer", "Sydney",
        "Australia", "Graduate", "Early-career role", "None", "Not stated",
        recent_post, None, "Greenhouse", "View posting", "Not started", "", "example:1002",
    ])
    ws_nf.cell(row=4, column=14).hyperlink = "https://example.com/jobs/1002"

    # Watchlist sheet
    ws_w = wb.create_sheet("Watchlist")
    ws_w["A1"] = "Watchlist"
    ws_w.append([])
    ws_w.append([])
    ws_w.append([
        "Priority", "Company / employer", "Program / role", "Location", "Track",
        "Expected to open", "Why watch it", "Eligibility / notes", "Link",
        "Status (you edit)", "Notes (you edit)",
    ])
    ws_w.append([
        "A", "Example Corp", "Example Grad Program", "San Francisco", "SWE", "Early 2027",
        "Great rotations", "Work authorization required", "Open page", "Watching", "",
    ])
    ws_w.cell(row=5, column=9).hyperlink = "https://example.com/grad-program"

    # Legacy PhD sheet should be safely skipped without failing import
    ws_phd = wb.create_sheet("PhD")
    ws_phd["A1"] = "PhD"
    ws_phd.append([])
    ws_phd.append([])
    ws_phd.append(["Priority", "University", "Project / scholarship", "Link"])
    ws_phd.append(["A", "Example University", "Sample Research Project", "https://example.com/phd"])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_excel_import_idempotent_and_export(tmp_path: Path) -> None:
    db_file = tmp_path / "test.db"
    init_db(db_file, seed_companies=False)
    sample = _make_sample_workbook()

    with db_session(db_file) as conn:
        stats1 = import_workbook_bytes(conn, sample)
        assert stats1["jobs_added"] == 1
        assert stats1["new_finds_added"] == 1
        assert stats1["watchlist_added"] == 1
        assert "PhD" not in stats1["sheets_processed"]

        job = conn.execute("SELECT * FROM jobs WHERE bucket='tracked'").fetchone()
        assert job["company"] == "Acme Corp"
        assert job["link"] == "https://example.com/jobs/1001"
        assert job["status"] == "Interviewing"

        # Second import skips duplicates cleanly
        stats2 = import_workbook_bytes(conn, sample)
        assert stats2["jobs_added"] == 0
        assert stats2["jobs_skipped"] == 2
        assert stats2["watchlist_skipped"] == 1

        exported = export_workbook_bytes(conn)
        assert len(exported) > 2000
