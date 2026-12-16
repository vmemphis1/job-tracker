from __future__ import annotations

from pathlib import Path

import app.database as db
from app.schemas import SearchParams
from app.services import search
from app.services.sync import posting_key, purge_closed, store_company_postings
from app.services.text import utc_now_iso
from tests.conftest import gh_job

JOBS = [
    gh_job(1, "Graduate Software Engineer", "Sydney, NSW", "<p>No experience needed. Python.</p>"),
    gh_job(2, "Senior Software Engineer", "San Francisco, CA", "<p>5+ years of experience building APIs.</p>"),
    gh_job(3, "Machine Learning Engineering Intern", "London, UK", "<p>Summer internship.</p>"),
    gh_job(4, "Data Analyst", "Remote - Australia", "<p>Pay: A$90,000 - A$110,000. 2+ years of experience with SQL.</p>"),
    gh_job(5, "Account Executive", "Melbourne", "<p>Sell software to engineers.</p>", department="Sales"),
    gh_job(6, "Staff Platform Engineer", "Austin, TX", "<p>Kubernetes.</p>", posted="2025-06-01T00:00:00Z"),
]


def _company(conn, name: str = "Acme", token: str = "acme") -> dict:
    now = utc_now_iso()
    cid = conn.execute(
        "INSERT INTO companies (name, ats, token, created_at, updated_at) VALUES (?, 'greenhouse', ?, ?, ?)",
        (name, token, now, now),
    ).lastrowid
    return dict(conn.execute("SELECT * FROM companies WHERE id = ?", (cid,)).fetchone())


def _titles(conn, **params) -> list[str]:
    _, items = search.search(conn, SearchParams(**params), 0, 50)
    return [i.title for i in items]


def test_parse_query() -> None:
    parsed = search.parse_query('software "machine learning" -senior engin* OR developer -"vice president"')
    assert parsed.fts == '"software" AND "machine learning" AND ("engin"* OR "developer")'
    assert parsed.excluded == ["senior", "vice president"]
    assert search.parse_query("+ & ").fts == ""


def test_first_sync_is_a_baseline_and_later_postings_are_new(data_dir: Path) -> None:
    with db.db_session() as conn:
        company = _company(conn)
        stats = store_company_postings(conn, company, [dict(j) for j in JOBS[:3]], utc_now_iso())
        assert stats == {"postings": 3, "new": 0, "closed": 0}

        company = dict(conn.execute("SELECT * FROM companies WHERE id = ?", (company["id"],)).fetchone())
        # Second sync: job 3 is gone, job 4 appears.
        stats = store_company_postings(conn, company, [dict(j) for j in JOBS[:2] + JOBS[3:4]], utc_now_iso())
        assert stats == {"postings": 3, "new": 1, "closed": 1}

        rows = {r["ext_id"]: r for r in conn.execute("SELECT * FROM postings")}
        assert rows["1"]["baseline"] == 1 and rows["4"]["baseline"] == 0
        assert rows["3"]["closed_at"] is not None
        assert rows["4"]["salary"] == "A$90,000 - A$110,000"
        assert rows["4"]["years_required"] == 2
        assert rows["4"]["workplace"] == "remote"
        assert rows["2"]["seniority"] == "senior"

        # It comes back: reopened, not new.
        store_company_postings(conn, company, [dict(j) for j in JOBS[:4]], utc_now_iso())
        assert conn.execute("SELECT closed_at FROM postings WHERE ext_id = '3'").fetchone()[0] is None


def test_search_filters(data_dir: Path) -> None:
    with db.db_session() as conn:
        company = _company(conn)
        store_company_postings(conn, company, [dict(j) for j in JOBS], utc_now_iso())

        # Stemming: "engineer" finds "Engineering"; titles only by default.
        assert set(_titles(conn, q="engineer")) == {
            "Graduate Software Engineer", "Senior Software Engineer", "Machine Learning Engineering Intern",
            "Staff Platform Engineer",
        }
        # Descriptions are searched only when asked.
        assert "Account Executive" not in _titles(conn, q="engineers")
        assert "Account Executive" in _titles(conn, q="engineers", in_description=True)
        assert _titles(conn, q="software -senior") == ["Graduate Software Engineer"]
        assert _titles(conn, q="Acme analyst") == ["Data Analyst"]

        # Country names match city/state style locations; "remote" matches remote jobs.
        assert set(_titles(conn, where="Australia")) == {"Graduate Software Engineer", "Data Analyst", "Account Executive"}
        assert set(_titles(conn, where="US")) == {"Senior Software Engineer", "Staff Platform Engineer"}
        assert set(_titles(conn, where="London, remote")) == {"Machine Learning Engineering Intern", "Data Analyst"}

        assert _titles(conn, seniority=["entry"]) == ["Graduate Software Engineer"]
        assert _titles(conn, job_type=["internship"]) == ["Machine Learning Engineering Intern"]
        assert _titles(conn, workplace=["remote"]) == ["Data Analyst"]
        assert _titles(conn, pay_listed=True) == ["Data Analyst"]
        assert "Senior Software Engineer" not in _titles(conn, max_years=3)
        conn.execute("UPDATE postings SET posted_at = '2001-01-01T00:00:00+00:00'")
        conn.execute("UPDATE postings SET posted_at = ? WHERE ext_id = '6'", (utc_now_iso(),))
        assert _titles(conn, posted_days=7) == ["Staff Platform Engineer"]
        assert _titles(conn, sort="newest")[0] == "Staff Platform Engineer"

        # Relevance puts title matches first.
        assert _titles(conn, q="software", in_description=True, sort="relevance")[-1] == "Account Executive"


def test_hidden_closed_and_paused_jobs_are_excluded(data_dir: Path) -> None:
    with db.db_session() as conn:
        company = _company(conn)
        store_company_postings(conn, company, [dict(j) for j in JOBS], utc_now_iso())
        conn.execute("INSERT INTO hidden (key, hidden_at) VALUES (?, ?)", (posting_key("greenhouse", "acme", "5"), utc_now_iso()))
        assert "Account Executive" not in _titles(conn)
        assert "Account Executive" in _titles(conn, show_hidden=True)

        conn.execute("UPDATE postings SET closed_at = ? WHERE ext_id = '1'", (utc_now_iso(),))
        assert "Graduate Software Engineer" not in _titles(conn)

        conn.execute("UPDATE companies SET enabled = 0")
        assert _titles(conn) == []


def test_saved_search_new_counts(data_dir: Path) -> None:
    with db.db_session() as conn:
        company = _company(conn)
        store_company_postings(conn, company, [dict(j) for j in JOBS[:2]], utc_now_iso())
        since = "2000-01-01T00:00:00+00:00"
        params = SearchParams(q="engineer")
        assert search.count_new_since(conn, params, since) == 0  # baseline postings are never "new"

        company = dict(conn.execute("SELECT * FROM companies").fetchone())
        store_company_postings(conn, company, [dict(j) for j in JOBS], utc_now_iso())
        assert search.count_new_since(conn, params, since) == 2  # intern + staff engineer
        conn.execute("UPDATE postings SET viewed_at = ? WHERE ext_id = '3'", (utc_now_iso(),))
        assert search.count_new_since(conn, params, since) == 1
        assert search.count_new_since(conn, params, "2999-01-01T00:00:00+00:00") == 0


def test_purge_keeps_tracked_jobs(data_dir: Path) -> None:
    with db.db_session() as conn:
        company = _company(conn)
        store_company_postings(conn, company, [dict(j) for j in JOBS[:2]], utc_now_iso())
        conn.execute("UPDATE postings SET closed_at = '2000-01-01T00:00:00+00:00'")
        tracked_id = conn.execute("SELECT id FROM postings WHERE ext_id = '1'").fetchone()[0]
        now = utc_now_iso()
        conn.execute(
            "INSERT INTO applications (posting_id, status, created_at, updated_at) VALUES (?, 'applied', ?, ?)",
            (tracked_id, now, now),
        )
        assert purge_closed(conn) == 1
        assert [r[0] for r in conn.execute("SELECT ext_id FROM postings")] == ["1"]
