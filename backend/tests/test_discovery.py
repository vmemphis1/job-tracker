import httpx
import pytest

from app import database as db
from app.schemas import ScanFilters, ScanTriggerRequest
from app.services import australian_boards, discovery, scanner, scheduler
from app.services.board_http import _check_destination, DisallowedHostError
from tests.test_api import _make_client


def posting(job_id="123", company="Example", title="Graduate Civil Engineer", **kwargs):
    return {"id": job_id, "company": company, "title": title, "location": "Brisbane, Australia",
            "url": "https://example.org/jobs/" + job_id, "desc": "", "posted": None, **kwargs}


def source(rows, token="workopia", complete=False):
    return dict(id="feed:" + token, name=token, ats="feed", token=token, fetch=lambda: rows, complete=complete)


@pytest.mark.parametrize("query,title", [
    ("Nursing", "New Graduate Registered Nurse"),
    ("Registered Nurse", "Staff Nurse - Transition to Practice"),
    ("Teaching", "Beginning Teacher"),
    ("Primary Teacher", "Graduate Primary School Teacher"),
    ("Solicitor", "Newly admitted lawyer"),
    ("Law", "Graduate Solicitor"),
    ("Marketing Specialist", "Junior Marketing Coordinator"),
    ("Electrical Engineering", "Graduate Electrical Design Engineer"),
    ("Mechanical Engineer", "Graduate Engineer - Mechanical"),
    ("Custom role", "Junior Custom Role"),
])
def test_occupations(query, title):
    compiled = scanner.CompiledScanFilters(ScanFilters(roles=[query], experience="entry_level",
                                                     location="AU; Auckland"))
    job = posting(title=title)
    assert compiled.matches_posting(job)
    assert compiled.assess_posting(job, "")


def test_broadening_is_explicit_and_preserves_exclusions():
    filters = ScanFilters(roles=["Civil Engineer"], experience="graduate")
    strict = scanner.CompiledScanFilters(filters)
    assert not strict.matches_role(posting(title="Graduate Structural Engineer"))
    assert not strict.assess_posting(posting(title="Civil Engineer"), "")
    broad = scanner.CompiledScanFilters(filters.model_copy(update={
        "include_related_titles": True, "include_unknown_experience": True,
    }))
    assert broad.matches_role(posting(title="Structural Engineer"))
    assert broad.assess_posting(posting(title="Structural Engineer"), "")
    for title in ("Senior Civil Engineer", "Civil Engineer Intern"):
        assert not broad.assess_posting(posting(title=title, experience_label="New Grad"), "")
    assert not broad.assess_posting(posting(), "Requires 4+ years of experience.")


def test_sources_credentials_and_suggestions(tmp_path, monkeypatch):
    for key in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY"):
        monkeypatch.delenv(key, raising=False)
    client = _make_client(tmp_path, monkeypatch)
    assert "Nursing" in client.get("/api/scans/occupations?q=nurs").json()
    assert "Brisbane, Australia" in client.get("/api/scans/locations?q=bris").json()
    assert "United Kingdom" in client.get("/api/scans/locations?q=uk").json()
    assert "Remote" in client.get("/api/scans/locations?q=rem").json()
    london = client.get("/api/scans/locations?q=london").json()
    assert "London, Canada" in london and "London, United Kingdom" in london
    search = scanner.CompiledScanFilters(ScanFilters(location="London, United Kingdom; Brisbane, Australia"))
    assert search.matches_place("London, England") and search.matches_place("Brisbane, QLD")
    assert not search.matches_place("London, Ontario, Canada")
    url = "/api/settings/sources"
    assert client.get(url).json()["enabled"]
    assert client.put(url, json={"app_key": "secret"}).status_code == 422
    saved = client.put(url, json={"app_id": "client-id", "app_key": "secret", "learn_boards": False})
    assert saved.json()["connected"] and not saved.json()["learn_boards"]
    assert "secret" not in saved.text and "client-id" not in client.get(url).text
    assert client.put(url, json={"enabled": False}).json()["connected"]
    assert not client.put(url, json={"clear_key": True}).json()["connected"]
    monkeypatch.setenv("ADZUNA_APP_ID", "override")
    monkeypatch.setenv("ADZUNA_APP_KEY", "override-key")
    assert client.get(url).json()["environment"]
    filters = ScanFilters(location="London, UK; Sydney")
    tokens = {s["token"] for s in discovery.sources(filters, ("id", "key"))}
    assert {"qld", "adzuna-au", "adzuna-gb"} <= tokens
    assert not any(s["token"].startswith("adzuna-") for s in discovery.sources(filters, None))


def test_level_before_after_or_inside_role():
    filters = ScanFilters(roles=["Software engineer"], experience="entry_level", location="Brisbane, Australia")
    assert {"graduate software engineer", "entry level software engineer", "software engineer"} <= set(
        discovery.search_keywords(filters))
    titles = ["Graduate Software Engineer", "Entry Level Software Engineer", "Software Engineer Graduate",
              "Entry‑Level Software Developer", "Software (New Grad) Engineer"]
    jobs = [posting(str(i), title=title) for i, title in enumerate(titles)]
    jobs.append(posting("senior", title="Software Engineer", desc="Around 3+ years’ experience"))
    result = scanner.scan_job_boards([source(jobs)], set(), filters=filters)
    assert [row["role"] for row in result["flagged"]] == titles


def test_conversion_cache_and_outage(tmp_path, monkeypatch):
    from app.services import exchange_rates as fx
    _make_client(tmp_path, monkeypatch)
    now = 1_800_000_000
    monkeypatch.setattr(fx.time, "time", lambda: now)
    calls = []

    def request(url, **kwargs):
        calls.append(url)
        if len(calls) > 1:
            raise httpx.ConnectError("offline")
        rates = {"GBP": 0.8, "AUD": 1.6, "USD": 1.1, "NZD": 2, "SGD": 1.5, "CAD": 1.5, "INR": 90}
        rows = "".join(f'<Cube currency="{code}" rate="{value}"/>' for code, value in rates.items())
        xml = f'<Envelope xmlns="urn:test"><Cube><Cube time="2026-12-17">{rows}</Cube></Cube></Envelope>'
        return httpx.Response(200, request=httpx.Request("GET", url), text=xml)

    monkeypatch.setattr(httpx, "get", request)
    filters = ScanFilters(min_annual_pay=100000, currency="AUD", include_unknown_pay=False)
    for shift in [0, 3600, 86401, 86500]:
        now = 1_800_000_000 + shift
        compiled = scanner.CompiledScanFilters(filters)
        assert compiled.assess_posting(posting(comp="£45k–£50k"), "")
        assert compiled.screen(posting(comp="£49,999"), "") == "pay"
        assert compiled.screen(posting(comp="£55 per hour"), "") == "pay"
        assert compiled.assess_posting(posting(comp="€65.000"), "")
    assert calls == [fx.ECB_URL, fx.ECB_URL]
    with db.db_session() as conn:
        db.save_setting(conn, "exchange_rates", {})
    assert scanner.CompiledScanFilters(filters).screen(posting(comp="£55k"), "") == "pay"
    filters.include_unknown_pay = True
    assert scanner.CompiledScanFilters(filters).assess_posting(posting(comp="£55k"), "")


def test_adzuna_hides_predictions_and_secrets(monkeypatch):
    def respond(request):
        assert request.url.params["what"] == "Teacher"
        assert request.url.params["app_key"] == "secret"
        data = {"title": "Teacher", "company": {"display_name": "School"}, "salary_min": 90000,
                "salary_max": 120000, "redirect_url": "http://www.adzuna.com.au/jobs/details/1",
                "location": {"display_name": "Sydney"}}
        return httpx.Response(200, json={"results": [
            dict(data, id="a", salary_is_predicted="1"), dict(data, id="b", salary_is_predicted="0")
        ]})
    monkeypatch.setattr(discovery, "board_client", lambda: httpx.Client(transport=httpx.MockTransport(respond)))
    rows = discovery.adzuna("au", "AUD", ["Teacher"], ("id", "secret"))
    assert rows[0]["comp"] == "" and rows[1]["comp"] == "AUD 90000–120000"
    assert rows[0]["url"].startswith("https://") and rows[0]["location"] == "Sydney, Australia"

    def redirect(request):
        return httpx.Response(302, headers={"location": "https://example.org/"})
    monkeypatch.setattr(discovery, "board_client", lambda: httpx.Client(transport=httpx.MockTransport(redirect)))
    with pytest.raises(ValueError, match="Adzuna search unavailable") as error:
        discovery.adzuna("au", "AUD", ["Teacher"], ("id", "secret"))
    assert "secret" not in str(error.value)


def test_public_source_parsers(monkeypatch):
    job, = australian_boards.qld_page('''<h3><a href="/jobs/QLD-123"><span class="result-title"><strong>Teacher</strong>, Education</span></a>
        <strong class="locality">Brisbane - North</strong><div class="search-description">New graduates welcome</div>
        <time class="date-closes" datetime="2030-12-01"></time><script>sal1='71000';sal2='90000'</script>''')
    assert (job["company"], job["location"], job["comp"]) == ("Education", "Brisbane, Australia", "AUD 71000–90000")
    assert job["closes"] == "2030-12-01"
    pageup, = australian_boards.pageup_page('''<a class="job-link" href="/532/caw/en/job/123/role">Nurse</a>
       <span class="location">Adelaide</span><time datetime="2030-01-01">''', "sahealth")
    assert pageup["title"] == "Nurse" and pageup["company"] == "SA Health"
    monkeypatch.setattr(australian_boards, "fetch_board", lambda *a, **kw: '''
      <tr class="data-row"><a href="/job/Melbourne-Analyst/123/" class="jobTitle-link">Analyst</a>
      <span class="jobLocation">Melbourne, AU, 3000</span></tr>''')
    row, = australian_boards.successfactors("anz")
    assert row["location"] == "Melbourne, Australia"
    with pytest.raises(ValueError):
        australian_boards.pageup_page("Temporary outage", "sahealth")
    with pytest.raises(DisallowedHostError):
        _check_destination(httpx.Request("GET", "https://raw.githubusercontent.com/other/file"))


def test_directory_locations_separate_cities_and_preserve_overseas_offices():
    clean = australian_boards.directory_locations
    assert clean("Melbourne - 727 Collins | Sydney - Barangaroo") == "Melbourne, Australia; Sydney, Australia"
    assert clean("Australia-New South Wales-Sydney") == clean("Sydney NSW Australia +1") == "Sydney, Australia"
    matches = scanner.CompiledScanFilters(ScanFilters(location="Australia")).matches_place
    assert matches(clean("Remote - Australia"))
    assert not matches(clean("Auckland +2"))
    assert not matches(clean("Vienna +1"))


def test_cross_postings_preserve_requisitions_and_direct_requirements(monkeypatch):
    board = {"ats": "ashby", "name": "Example", "id": 1, "token": "example"}
    url = "https://jobs.ashbyhq.com/example/123"
    direct = [posting(url=url, desc="Requires five years of experience.")]
    monkeypatch.setitem(scanner.FETCHERS, "ashby", lambda _: direct)
    feed = source([posting(url=url + "?utm_source=other"), posting("2", url=url + "4")])
    result = scanner.scan_job_boards([feed, board], set(), filters=ScanFilters(experience="graduate"))
    assert not result["flagged"] and result["counts"]["closed"] == 1
    first = source([posting("1"), posting("2")])
    second = source([posting("3")], "searchtern")
    result = scanner.scan_job_boards([first, second], set())
    assert len(result["flagged"]) == 2 and result["counts"]["duplicates"] == 1
    newer = source([posting("4", posted="2030-01-01")], "searchtern")
    older = source([posting("5", posted="2029-01-01")])
    assert len(scanner.scan_job_boards([older, newer], set())["flagged"]) == 2


def test_verification_is_restricted_and_requires_exact_posting(monkeypatch):
    for url in ("https://jobs.lever.co.bad.example/team/123", "https://jobs.lever.co/../123",
                "https://jobs.lever.co/team%2Fbad/123", "http://jobs.lever.co/team/123"):
        assert discovery.board_reference(url) is None
    monkeypatch.setitem(scanner.FETCHERS, "lever", lambda _: [posting()])
    link = "https://jobs.lever.co/team/123"
    assert not scanner.verified_boards([dict(company="Team", link=link+"4")], set())
    assert not scanner.verified_boards([dict(company="Team", link=link)], {("lever", "team")})
    assert scanner.verified_boards([dict(company="Team", link=link)], set()) == [
        (dict(name="Team", ats="lever", token="team"), [posting()], True)]


def test_feed_routing_discovery_and_partial_snapshots(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    with db.db_session() as conn:
        conn.execute("UPDATE companies SET enabled=0")
        conn.executemany("INSERT INTO employer_preferences VALUES (?,?,?)", [
            ("example", "Example", "favourite"), ("blocked", "Blocked", "avoid")])
    rows = [posting(url="https://jobs.ashbyhq.com/newboard/123"), posting("2", "Blocked"),
            posting("3", "Normal"), posting("4", "Junior", "Junior Civil Engineer")]
    monkeypatch.setattr(scheduler, "sources", lambda *_: [source(rows)])
    direct = [rows[0]]
    monkeypatch.setattr(scanner, "fetch_page_description", lambda url: "Graduate opportunities")
    monkeypatch.setitem(scanner.FETCHERS, "ashby", lambda _: direct)

    def scan(experience):
        with db.db_session() as conn:
            run_id = conn.execute("INSERT INTO scan_runs (started_at,status,trigger) VALUES ('2026-01-01','running','manual')").lastrowid
        scheduler.ScanManager()._run_scan_worker(run_id, ScanTriggerRequest(filters=ScanFilters(experience=experience)))
        run = client.get("/api/scans?limit=1").json()[0]
        assert run["status"] == "completed", run["log_text"]
        return run["summary"]

    summary = scan("graduate")
    assert summary["discovered"] == ["Example"] and summary["counts"]["avoided"] == 1
    with db.db_session() as conn:
        assert dict(conn.execute("SELECT company,bucket FROM jobs")) == {"Example": "tracked", "Normal": "new_find"}
        assert conn.execute("SELECT count(*) FROM employer_preferences").fetchone()[0] == 2
    assert len(scan("entry_level")["flagged_job_items"]) == 1
    rows.clear()
    direct.clear()
    scan("entry_level")
    with db.db_session() as conn:
        assert dict(conn.execute("SELECT company,bucket FROM jobs")) == {
            "Example": "archived", "Normal": "new_find", "Junior": "new_find"}
