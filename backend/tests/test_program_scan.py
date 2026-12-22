from datetime import date, datetime, timedelta, timezone

import pytest

from app.database import db_session, load_setting, save_setting
from app.services import program_scan, programs
from app.services.board_http import IncompleteResults
from app.services.programs import Program, Window, application_window
from tests.test_api import _make_client


TODAY = date(2026, 12, 18)


@pytest.fixture(autouse=True)
def isolated_directories(monkeypatch):
    monkeypatch.setattr(program_scan.directories, "DIRECTORIES", {})


@pytest.mark.parametrize("notice, expected", [
    ("Applications for the 2027 program have closed.", Window(False)),
    ("Applications are now closed. Register to hear when applications are open.", Window(False)),
    ("Applications will open: 1 March 2027", Window(False, opens=date(2027, 3, 1))),
    ("Applications open 1 Feb 2027. Applications close 15 Feb 2027.",
     Window(False, opens=date(2027, 2, 1), closes=date(2027, 2, 15))),
    ("Applications open 10 March 2026 applications close 8 April 2026.", Window(False, previous=date(2026, 3, 10))),
    ("Applications will open early 2027.", Window(False)),
    ("Applications are now open. Applications open: February 2027", Window(False)),
    ("Applications open 1 Dec 2026. Applications close 18 Dec 2026.",
     Window(True, opens=date(2026, 12, 1), closes=TODAY)),
    ("Applications are now open. Applications close at 11:59pm Monday 29 June 2026.", Window(False)),
    ("Applications are now open!", Window(True)),
    ("Applications open now", Window(True)),
    ("Applications open until 20 December 2026", Window(True, closes=date(2026, 12, 20))),
    ("Applications for internships are now open.", None),
    ("When do applications open? Register for updates.", None),
    ("Be first to know when applications are open.", None),
    ("Register your interest. The program starts on 3 February 2027.", None),
    ("Applications open 31 February 2027", None),
    ("View other vacancies and apply now", None),
])
def test_window_evidence(notice, expected):
    assert application_window(notice, TODAY) == expected


def test_directory_scopes_each_notice_to_one_stream():
    cards = programs.streams('''<article><h3>Choose a stream</h3>
        <article><h3><span>Digital Stream</span></h3><p>Applications will open: 1 March 2027</p>
        <a href="/career-pathways/graduate-programs/digital-stream">Learn more</a></article>
        <article><h3>Legal Stream</h3><p>Applications are now open!</p>
        <a href="/career-pathways/graduate-programs/legal-stream">Learn more</a></article>
        <article><h3>Other</h3><a href="https://other.example/programs/other">Other</a></article></article>''')
    assert [p.program for p, _ in cards] == ["Digital Stream", "Legal Stream"]
    assert not application_window(cards[0][1], TODAY).opened
    assert application_window(cards[1][1], TODAY).opened
    with pytest.raises(ValueError):
        programs.page("http://localhost/watchlist")


def test_independent_scan_monitor_and_closure(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    qld = programs.PAGES[0]
    future = date.today() + timedelta(days=30)
    notices = {qld.link: "Applications open " + future.strftime("%d %B %Y"),
               programs.DIRECTORY: '''<article><h3>Digital Stream</h3>Applications are now open.
                <a href="/career-pathways/graduate-programs/digital-stream">Info</a></article>'''}
    attempted = []
    def page(url):
        attempted.append(url)
        return notices[url]
    monkeypatch.setattr(programs, "page", page)
    monkeypatch.setattr(programs, "PAGES", (
        qld, Program("Blocked", "Software Engineering", "Australia", "https://blocked.test"),
        Program("Elsewhere", "Software Engineering", "London, UK", "https://elsewhere.test"),
        Program("Unrelated", "Nursing", "Australia", "https://unrelated.test")))
    with db_session() as conn:
        save_setting(conn, "scan_filters", {"roles": ["Software Engineer"], "location": "Brisbane, Australia"})
        conn.execute("INSERT INTO employer_preferences VALUES ('blocked','Blocked','avoid')")
    assert program_scan.scan(discover=False) is None
    result = client.post("/api/watchlist/scan").json()
    assert set(attempted) == set(notices) and not result["failures"]
    candidate, = result["suggestions"]
    assert candidate["opening"]["date"] == future.isoformat()
    assert not client.get("/api/watchlist").json()
    watched = client.post("/api/watchlist", json=candidate).json()
    assert watched["status"] == "Watching"
    assert client.post("/api/watchlist", json=candidate).json()["id"] == watched["id"]
    assert not client.get("/api/watchlist/scan").json()["suggestions"]
    with db_session() as conn:
        save_setting(conn, "scan_filters", {"roles": ["Teacher"], "location": "London, UK"})
        result = load_setting(conn, "program_scan")
        result["checked_at"] = (datetime.now(timezone.utc) - timedelta(hours=7)).isoformat()
        save_setting(conn, "program_scan", result)
    attempted.clear()
    notices[qld.link] = "Applications for the next round are now open."
    assert program_scan.scan(discover=False)["opened"] == 1
    assert attempted == [qld.link]
    assert program_scan.scan(discover=False) is None
    row, = client.get("/api/watchlist").json()
    assert row["status"] == "Opened" and not row["confirmed_open_date"] and row["checked_at"]
    assert client.get("/api/dashboard").json()["watchlist_highlights"][0]["status"] == "Opened"
    notices[qld.link] = "Unknown page"
    assert client.post("/api/watchlist/scan").json()["failures"]
    assert client.get("/api/watchlist").json()[0]["status"] == "Opened"
    notices[qld.link] = "Applications have closed."
    client.post("/api/watchlist/scan")
    assert client.get("/api/watchlist").json()[0]["status"] == "Watching"
    client.patch(f"/api/watchlist/{row['id']}", json={"status": "Skipped"})
    notices[qld.link] = "Applications are open."
    client.post("/api/watchlist/scan")
    assert client.get("/api/watchlist").json()[0]["status"] == "Skipped"
    with db_session() as conn:
        for table in ("scan_runs", "jobs", "seen_keys"):
            assert conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0


def test_manual_program_requires_matching_live_posting(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    client.post("/api/watchlist", json={"company":"Atlassian", "program":"2028 Graduate Software Engineer (ANZ)",
                                        "location":"Sydney", "link":"https://example.org/jobs"})
    monkeypatch.setattr(programs, "PAGES", ())
    monkeypatch.setattr(programs, "streams", lambda _: [])
    monkeypatch.setattr(programs, "page", lambda url: "")
    ad = {"title": "Graduate Software Engineer 2028", "location":"Sydney, Australia", "url":"https://example.org/123"}
    postings = [ad | {"title": "Graduate Software Engineer 2027"}, ad | {"title": ad["title"] + " EOI"},
                ad | {"location":"London, UK"}]
    monkeypatch.setitem(program_scan.FETCHERS, "atlassian", lambda _: postings)
    assert client.post("/api/watchlist/scan").json()["opened"] == 0
    postings.append(ad)
    assert client.post("/api/watchlist/scan").json()["opened"] == 1
    assert client.get("/api/watchlist").json()[0]["posting_link"] == ad["url"]
    postings.clear()
    client.post("/api/watchlist/scan")
    row, = client.get("/api/watchlist").json()
    assert row["status"] == "Watching" and not row["posting_link"]


def test_half_a_list_can_open_a_program_but_not_close_it(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    client.post("/api/watchlist", json={"company": "Atlassian", "program": "2028 Graduate Software Engineer",
                                        "location": "Sydney", "link": "https://example.org/jobs"})
    monkeypatch.setattr(programs, "PAGES", ())
    monkeypatch.setattr(programs, "streams", lambda _: [])
    monkeypatch.setattr(programs, "page", lambda url: "")
    ad = {"title": "Graduate Software Engineer 2028", "location": "Sydney, Australia", "url": "https://example.org/123"}
    jobs = [ad | {"title": None}, ad]

    def half(_):
        raise IncompleteResults(jobs) from ValueError("The site stopped")

    monkeypatch.setitem(program_scan.FETCHERS, "atlassian", half)
    result = client.post("/api/watchlist/scan").json()
    assert result["opened"] == 1 and result["failures"] == ["Atlassian"]
    jobs.clear()
    client.post("/api/watchlist/scan")
    assert client.get("/api/watchlist").json()[0]["status"] == "Opened"


def test_unknown_links_are_manual_and_never_requested(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    item = client.post("/api/watchlist", json={"company": "Independent", "program": "New intake",
                                              "link": "http://localhost/private"}).json()
    monkeypatch.setattr(programs, "PAGES", ())
    monkeypatch.setattr(programs, "page", lambda url: pytest.fail(f"Unexpected page request {url}"))
    with db_session() as conn:
        save_setting(conn, "scan_filters", {"location": "London, UK"})
    assert client.post("/api/watchlist/scan").json()["manual_ids"] == [item["id"]]



def test_watchlist_filters_are_independent_and_monitor_keeps_working(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    role = Program("Law firm", "Graduate Program", "Brisbane, Australia", "https://firm.test", "Law")
    pathway = Program("College", "Scholarship", "Australia", "https://college.test", "Teaching", pathway=True)
    monkeypatch.setattr(programs, "PAGES", (role, pathway))
    monkeypatch.setattr(programs, "streams", lambda _: [])
    notice = "Applications are closed."
    monkeypatch.setattr(programs, "page", lambda _: notice)
    with db_session() as conn:
        save_setting(conn, "scan_filters", {"roles": ["Teacher"], "location": "Brisbane", "experience": "graduate"})

    scan = "/api/watchlist/scan"
    route = scan + "/filters"
    initial = client.post(scan).json()
    assert initial["filters"]["follow_job_scan"]
    assert initial["filters"]["roles"] == ["Teacher"]
    assert initial["suggestions"][0]["pathway"]
    assert client.put(route, json={"include_pathways": False}).json()["filters_changed"]
    assert client.post(scan).json()["suggestions"] == []
    assert client.put(route, json={"include_broad_locations": False}).status_code == 200
    assert client.post(scan).json()["suggestions"] == []
    custom = {"follow_job_scan": False, "roles": ["Lawyer"], "location": "Brisbane", "include_forecasts": False}
    client.put(route, json=custom).raise_for_status()
    result = client.post(scan).json()
    match, = result["suggestions"]
    assert match["company"] == "Law firm" and not result["filters_changed"]
    assert client.get(scan).json()["filters"]["roles"] == ["Lawyer"]
    assert result["job_filters"]["roles"] == ["Teacher"]
    assert client.put(route, json={"roles": ["a"] * 21}).status_code == 422
    client.post("/api/watchlist", json=match).raise_for_status()
    assert client.put(route, json={"follow_job_scan": True}).json()["filters"]["roles"] == ["Teacher"]
    notice = "Applications are open."
    assert client.post(scan).json()["opened"] == 1
    with db_session() as conn:
        assert load_setting(conn, "scan_filters")["experience"] == "graduate"
        save_setting(conn, "scan_filters", {"roles": ["Accountant"]})
    assert client.get(scan).json()["filters_changed"]


@pytest.mark.parametrize("field, role", [
    ("Law", "Graduate Lawyer"), ("Law", "Solicitor"), ("Teaching", "Teacher"),
    ("Nursing", "Registered nurse"), ("Marketing", "Marketing coordinator"),
    ("Physiotherapy", "Physiotherapist"), ("Psychology", "Psychologist"),
    ("Speech pathology", "Speech therapist"), ("Midwifery", "Midwife"),
    ("Civil engineering", "Civil design engineer"), ("Accounting", "Accountant"),
    ("Occupational therapy", "Occupational therapist"),
])
def test_watchlist_matches_occupations_to_fields_in_both_directions(field, role):
    from app.schemas import ScanFilters
    from app.services.scanner import CompiledScanFilters
    for query, discipline in ((role, field), (field, role)):
        filters = CompiledScanFilters(ScanFilters(roles=[query]))
        source = Program("Employer", "Graduate Program", "Australia", "https://employer.test", discipline)
        assert program_scan.match_kind(filters, source, "") == "direct"


@pytest.mark.parametrize("notice, expected", [
    ("Once applications have closed, what happens next?", None),
    ("Applications are open to Australian citizens.", None),
    ("Applications are now open. The deadline for applications is Friday, 2 October 2026.", Window(False)),
    ("Entries close 11:59pm Thursday, November 19 2026.", Window(False)),
    ("Applications are accepted between mid-July and mid-August.", Window(False)),
    ("Next intake: commencing in 2027. Send expression of interest", Window(False)),
])
def test_pathway_windows(notice, expected):
    assert application_window(notice, TODAY) == expected


def test_mixed_program_page():
    source = Program("Legal", "Law", "Australia", "https://law.test", before="Clerkships")
    page = "Graduate applications are closed. Clerkships Applications are now open."
    assert application_window(programs.notice_text(source, page), TODAY) == Window(False)
    with pytest.raises(ValueError):
        programs.notice_text(source, "Unrelated applications are open.")
