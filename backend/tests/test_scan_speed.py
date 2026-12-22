"""Things that keep a scan quick, and what must stay true while they do."""
import gc
import threading
import time
import weakref
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app import database as db
from app import memory, pages_first
from app.job_locations import read_places
from app.once import once
from app.schemas import ScanFilters, ScanTriggerRequest
from app.services import board_http, program_scan, scanner, scheduler
from app.services.detail_cache import DetailCache
from app.services.site_queue import SiteQueue
from tests.test_discovery import posting, source


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "scan.db")
    db.init_db()


def board(ats="ashby", token="example"):
    return {"id": 1, "name": "Example", "ats": ats, "token": token}


def test_slow_data_is_loaded_once_when_many_threads_ask_together():
    started = threading.Barrier(8)
    loads = []

    @once
    def load():
        loads.append(1)
        return object()

    def ask(_):
        started.wait()
        return load()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = set(pool.map(ask, range(8)))
    assert len(loads) == len(results) == 1


def test_a_slow_site_does_not_hold_up_the_others():
    release, lock = threading.Event(), threading.Lock()
    active, most = Counter(), Counter()

    def visit(site):
        with lock:
            active[site] += 1
            most[site] = max(most[site], active[site])
        if site == "slow":
            release.wait(5)
        with lock:
            active[site] -= 1
        return site

    with SiteQueue(workers=4) as queue:
        slow = [queue.submit("slow", 2, visit, "slow") for _ in range(10)]
        quick = [queue.submit("quick", 2, visit, "quick") for _ in range(10)]
        assert [future.result(timeout=5) for future in quick] == ["quick"] * 10
        assert not any(future.done() for future in slow)
        release.set()
        assert [future.result(timeout=5) for future in slow] == ["slow"] * 10
        failure = queue.submit("slow", 2, lambda: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            failure.result(timeout=5)
    assert max(most.values()) <= 2


def test_only_a_few_pageup_lists_are_read_at_once(monkeypatch):
    lock, active, most = threading.Lock(), Counter(), Counter()

    def read(company):
        with lock:
            active[company["ats"]] += 1
            most[company["ats"]] = max(most[company["ats"]], active[company["ats"]])
        time.sleep(0.01)
        with lock:
            active[company["ats"]] -= 1
        return []

    for ats in ("pageup", "ashby"):
        monkeypatch.setitem(scanner.FETCHERS, ats, read)
    directory = source([], "sahealth") | {"fetch": lambda: read({"ats": "pageup"})}
    lists = [board(ats, f"{number}/cw") for ats in ("pageup", "ashby") for number in range(12)]
    found = scanner.scan_job_boards([directory, *lists], set())
    assert len(found["company_stats"]) == 24 and not found["errors"]
    assert most["pageup"] <= scanner.AT_ONCE


@pytest.mark.parametrize("answers, requests, waits", [
    ([503, 503, 200], 3, [1.2, 2.4]), ([404], 1, []), ([429], 1, []), ([None, None, 200], 2, [1.2]),
])
def test_a_request_is_repeated_only_when_that_can_help(monkeypatch, answers, requests, waits):
    seen, paused = [], []

    def respond(request):
        answer = answers[len(seen)]
        seen.append(request.url.path)
        if answer is None:
            raise httpx.ReadTimeout("No answer", request=request)
        return httpx.Response(answer, json={"jobs": []})

    client = httpx.Client(transport=httpx.MockTransport(respond))
    monkeypatch.setattr(board_http, "shared_client", lambda _: client)
    monkeypatch.setattr(board_http, "time", SimpleNamespace(sleep=paused.append))
    if answers[-1] == 200 and requests == len(answers):
        assert board_http.fetch_board("https://api.lever.co/v0/postings/example") == {"jobs": []}
    else:
        with pytest.raises((httpx.HTTPStatusError, httpx.TimeoutException)):
            board_http.fetch_board("https://api.lever.co/v0/postings/example")
    assert (len(seen), paused) == (requests, waits)


def test_downloaded_ads_are_used_again_by_later_scans(database, monkeypatch):
    downloads = []
    monkeypatch.setattr(scanner, "fetch_description", lambda _, job_id: downloads.append(job_id) or "New graduates welcome")
    monkeypatch.setitem(scanner.FETCHERS, "smartrecruiters", lambda _: [posting(title="Civil Engineer")])

    def scan():
        cache = DetailCache()
        found = scanner.scan_job_boards([board("smartrecruiters")], set(), filters=ScanFilters(experience="graduate"), cache=cache)
        cache.save()
        return found["flagged"][0]["description"]

    assert scan() == scan() == "New graduates welcome"
    assert downloads == ["123"]
    with db.db_session() as conn:
        conn.execute("UPDATE job_details SET fetched_at=?", ((datetime.now(timezone.utc) - timedelta(days=4)).isoformat(),))
    scan()
    assert downloads == ["123", "123"]


def test_an_ad_that_cannot_be_read_does_not_keep_its_copies_waiting():
    details = scanner.ScanDetails(SimpleNamespace(get=lambda request: 1 / 0))
    for _ in range(2):
        with pytest.raises(ZeroDivisionError):
            details.load(("lever", "example", "123"))


def test_workday_lists_are_used_again_for_a_short_while(database, monkeypatch):
    reads = []
    for ats in ("workday", "ashby"):
        monkeypatch.setitem(scanner.FETCHERS, ats, lambda company: reads.append(company["ats"]) or [posting()])

    def scan():
        cache = DetailCache()
        found = scanner.scan_job_boards([board("workday"), board()], set(), filters=ScanFilters(roles=["Nurse"]), cache=cache)
        cache.save()
        assert found["counts"]["postings"] == 2 and "workday:example:" in found["live_boards"]

    scan()
    scan()
    assert Counter(reads) == {"workday": 1, "ashby": 2}
    with db.db_session() as conn:
        conn.execute("UPDATE job_details SET fetched_at=?", ((datetime.now(timezone.utc) - timedelta(hours=3)).isoformat(),))
    scan()
    assert Counter(reads) == {"workday": 2, "ashby": 3}


def test_a_title_that_settles_the_level_needs_no_download(monkeypatch):
    downloads = []
    monkeypatch.setattr(scanner, "fetch_description", lambda _, job_id: downloads.append(job_id) or "New graduates welcome")
    rows = [posting("1", title="Senior Civil Engineer"), posting("2", title="Head of Civil Engineering"), posting("3", title="Civil Engineer")]
    monkeypatch.setitem(scanner.FETCHERS, "smartrecruiters", lambda _: rows)
    result = scanner.scan_job_boards([board("smartrecruiters")], set(), filters=ScanFilters(experience="entry_level"))
    assert downloads == ["3"]
    assert result["counts"]["experience"] == 2 and len(result["flagged"]) == 1


def test_only_some_ads_are_downloaded_when_the_search_does_not_need_them(monkeypatch):
    monkeypatch.setattr(scanner.ScanDetails, "EXTRA_ADS", 5)
    downloads = []
    monkeypatch.setattr(scanner, "fetch_description", lambda _, job_id: downloads.append(job_id) or "Care for patients")
    monkeypatch.setitem(scanner.FETCHERS, "smartrecruiters", lambda _: [
        posting(str(number), title=f"Ward {number} Nurse", desc=None) for number in range(12)])

    def scan(filters, **options):
        downloads.clear()
        return scanner.scan_job_boards([board("smartrecruiters")], set(), filters=filters, **options)

    found = scan(ScanFilters(roles=["Nurse"]))
    assert len(found["flagged"]) == 12 and len(downloads) == 5
    assert sum(job["detail_loaded"] for job in found["flagged"]) == 5 and found["counts"]["summary_only"] == 7
    # These searches cannot be answered without the ads.
    scan(ScanFilters(roles=["Nurse"], experience="entry_level"))
    assert len(downloads) == 12
    scan(ScanFilters(roles=["Nurse"], min_annual_pay=50_000, currency="AUD"))
    assert len(downloads) == 12
    # The jobs of a favourite employer go straight to Applications, so they are always complete.
    scan(ScanFilters(roles=["Nurse"]), preferences={"example": "favourite"})
    assert len(downloads) == 12


def test_ads_that_the_search_does_not_need_hardly_hold_up_the_results(monkeypatch):
    now, lists_read, downloads = [100], threading.Event(), []
    monkeypatch.setattr(scanner, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr(scanner, "AT_ONCE", 1)
    all_lists_read = scanner.ScanDetails.all_lists_read
    monkeypatch.setattr(scanner.ScanDetails, "all_lists_read", lambda details: all_lists_read(details) or lists_read.set())

    def fetch(_, job_id):
        lists_read.wait(0 if downloads else 5)
        now[0] += 1  # Every ad takes a second.
        return downloads.append(job_id) or "New graduates welcome"

    monkeypatch.setattr(scanner, "fetch_description", fetch)
    monkeypatch.setitem(scanner.FETCHERS, "smartrecruiters", lambda _: [
        posting(str(number), title=f"Ward {number} Nurse", desc=None) for number in range(40)])
    found = scanner.scan_job_boards([board("smartrecruiters")], set(), filters=ScanFilters(roles=["Nurse"]))
    assert len(found["flagged"]) == 40 and len(downloads) == scanner.ScanDetails.EXTRA_SECONDS + 1


def greenhouse_server(monkeypatch, jobs):
    asked = []

    def fetch(url):
        path, _, query = url.partition("/boards/example/jobs")[2].partition("?")
        asked.append(path or query or "list")
        if path:
            return jobs[int(path.strip("/"))]
        return {"jobs": [job if query else {key: value for key, value in job.items() if key not in ("content", "departments")}
                         for job in jobs]}

    monkeypatch.setattr(scanner, "fetch_board", fetch)
    return asked


def greenhouse_job(number, title, place="Sydney, Australia", ad="New graduates welcome", **details):
    return {"id": number, "title": title, "location": {"name": place}, "absolute_url": f"https://example.org/{number}",
            "content": ad, "departments": [], **details}


def test_a_large_board_is_read_without_the_ads_that_do_not_fit(monkeypatch):
    jobs = [greenhouse_job(number, "Account Executive", "London, UK") for number in range(200)]
    jobs[7] = greenhouse_job(7, "Civil Engineer", application_deadline="2999-01-31T23:59:00-05:00")
    jobs[8] = greenhouse_job(8, "Graduate Program 2027", ad="Rotations in civil engineering. New graduates welcome.")
    jobs[9] = greenhouse_job(9, "Graduate Program 2027", ad="Rotations in finance. New graduates welcome.")
    asked = greenhouse_server(monkeypatch, jobs)

    def scan(**filters):
        asked.clear()
        result = scanner.scan_job_boards([board("greenhouse")], set(), filters=ScanFilters(experience="entry_level", **filters))
        return [(job["role"], job["location"], job["closes_date"], job["detail_loaded"]) for job in result["flagged"]], result["counts"]

    found, counts = scan(roles=["Civil Engineer"], location="Sydney, Australia")
    assert found == [("Civil Engineer", "Sydney, Australia", "2999-01-31", True),
                     ("Graduate Program 2027", "Sydney, Australia", None, True)]
    assert counts["postings"] == 200 and sorted(asked) == ["/7", "/8", "/9", "list"]
    # When many of the jobs fit, one large answer is quicker than many small ones. So is a search for everything.
    for number in range(20, 60):
        jobs[number] = greenhouse_job(number, "Civil Engineer")
    assert len(scan(roles=["Civil Engineer"], location="Sydney, Australia")[0]) == 42 and asked == ["list", "content=true"]
    assert len(scan(roles=["Civil Engineer"])[0]) == 42 and asked == ["content=true"]


def test_one_unusual_ad_does_not_stop_the_scan(monkeypatch):
    read = scanner.years_required
    monkeypatch.setattr(scanner, "years_required", lambda text: 1 / 0 if text == "Unusual" else read(text))
    monkeypatch.setitem(scanner.FETCHERS, "ashby", lambda _: [posting("1", desc="Unusual"), posting("2", title="Registered Nurse", desc="Care for patients")])
    result = scanner.scan_job_boards([board()], set())
    assert [job["role"] for job in result["flagged"]] == ["Registered Nurse"]
    assert result["errors"] == [{"company": "Example", "error": "An ad could not be read (ZeroDivisionError)"}]


@pytest.mark.parametrize("strange", [
    {"title": None}, {"title": 5}, {"location": None}, {"location": ["Sydney"]}, {"url": None}, {"url": {}}, {"closes": 20301231}, {"company": 5},
])
@pytest.mark.parametrize("ats", ["ashby", "greenhouse", "feed"])
def test_a_strange_entry_in_a_job_list_does_not_stop_the_scan(monkeypatch, ats, strange):
    jobs = [{**posting("1", url="https://example.org/1"), **strange}, posting("2", url="https://example.org/2", title="Registered Nurse", desc="Care")]
    monkeypatch.setattr(scanner, "fetch_page_description", lambda _: "Care for patients")
    if ats != "feed":
        monkeypatch.setitem(scanner.FETCHERS, ats, lambda _: jobs)
    filters = ScanFilters(roles=["Registered nurse"], location="Brisbane, Australia")
    result = scanner.scan_job_boards([source(jobs) if ats == "feed" else board(ats)], set(), filters=filters)
    assert [job["role"] for job in result["flagged"]] == ["Registered Nurse"] and not result["errors"]


def test_long_gaps_in_an_ad_do_not_hold_up_a_scan():
    sydney = read_places("Sydney, NSW")  # The first place also loads the list of towns.
    gap = " \t\u00a0" * 20_000
    started = time.perf_counter()
    assert read_places(f"Sydney{gap}, {gap}NSW") == sydney
    assert scanner.years_required(board_http.ad_text({"desc": f"Shifts vary. One{gap}ward. At least 3{gap}years of experience."})) == 3
    assert time.perf_counter() - started < 2
    assert board_http.ad_text({"desc": "Care for patients.\n \n\n \nShifts  vary.\r\n   Apply now."}) == (
        "Care for patients.\n\nShifts  vary.\nApply now.")


def test_slow_directories_do_not_change_the_order_or_the_result(monkeypatch):
    """The employer's own board settles whether an ad is open, whichever of the two answers first."""
    link = "https://jobs.ashbyhq.com/example/123"
    for slow in ("feed", "board"):
        answered = threading.Event()

        def wait_for(name, rows):
            if name == slow:
                answered.wait(5)
            else:
                threading.Timer(0.05, answered.set).start()
            return rows

        feed = source([]) | {"fetch": lambda: wait_for("feed", [posting(url=link), posting("9", url=link + "9")])}
        monkeypatch.setitem(scanner.FETCHERS, "ashby", lambda _: wait_for("board", [posting(url=link, desc="New graduates welcome")]))
        result = scanner.scan_job_boards([feed, board()], set())
        assert [(job["source"], job["description"]) for job in result["flagged"]] == [("Ashby", "New graduates welcome")]
        assert result["counts"]["closed"] == 1 and result["counts"]["duplicates"] == 1


def test_each_site_keeps_its_own_connections(monkeypatch):
    monkeypatch.setattr(board_http, "_shared", {})
    lever = board_http.shared_client("https://api.lever.co/v0/postings/example")
    assert board_http.shared_client("https://api.lever.co/v0/postings/another") is lever
    other = board_http.shared_client("https://api.ashbyhq.com/posting-api/job-board/example")
    assert other is not lever
    for client in (lever, other):
        with pytest.raises(board_http.DisallowedHostError):
            client.get("https://example.org/")


def test_a_list_is_read_the_same_way_by_the_faster_parser():
    text = '{"jobs": [1, 2.5, null, true, "Zürich"]}'
    assert board_http.unpack(text) == board_http.unpack(text.encode()) == {"jobs": [1, 2.5, None, True, "Zürich"]}
    with pytest.raises(ValueError):
        board_http.unpack("<html>Sorry</html>")


def test_half_an_emoji_does_not_stop_a_scan_from_being_saved(database, monkeypatch):
    """Some sites cut off a long text after a number of characters, which can be in the middle of an emoji."""
    answer = r'''{"jobs": [{"id": 123, "title": "Graduate Engineer \ud83d", "location": {"name": "Sydney, Australia"},
                  "absolute_url": "https://example.org/123", "content": "New graduates welcome \ude00 \ud83d\ude00"}]}'''
    client = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, content=answer.encode())))
    monkeypatch.setattr(board_http, "shared_client", lambda _: client)
    monkeypatch.setattr(scheduler, "scan_companies", lambda _: [board("greenhouse") | {"targeted": 0}])
    monkeypatch.setattr(scheduler, "sources", lambda *_: [])
    finished = threading.Event()
    monkeypatch.setattr(scheduler, "release_memory", finished.set)
    scheduler.ScanManager().start_scan(ScanTriggerRequest(filters=ScanFilters()))
    assert finished.wait(5)
    with db.db_session() as conn:
        assert conn.execute("SELECT status FROM scan_runs").fetchone()["status"] == "completed"
        job = conn.execute("SELECT role, description FROM jobs").fetchone()
    assert job["role"].strip() == "Graduate Engineer" and job["description"].endswith("\U0001f600")


def test_scans_with_the_same_search_share_what_they_learn_about_titles():
    first, again, exact = (scanner.CompiledScanFilters(ScanFilters(roles=["Nurse"], include_related_titles=related)).matcher
                           for related in (True, True, False))
    assert first is again and first is not exact


def test_only_ads_in_other_places_lose_their_text(monkeypatch):
    """A directory ad takes its text from the employer's own list, also when that list leaves out the place."""
    link = "https://jobs.ashbyhq.com/example/"
    own = [posting("1", url=link + "1", location="", desc="New graduates welcome"),
           posting("2", url=link + "2", location="London, UK", desc="New graduates welcome")]
    board_read = threading.Event()
    monkeypatch.setitem(scanner.FETCHERS, "ashby", lambda _: board_read.set() or own)
    directory = [posting("1", url=link + "1", desc="A summary"), posting("2", url=link + "2", desc="A summary")]
    feed = source([]) | {"fetch": lambda: board_read.wait(5) and time.sleep(0.1) or directory}
    result = scanner.scan_job_boards([feed, board()], set(), filters=ScanFilters(location="Brisbane, Australia"))
    assert [(job["link"], job["description"]) for job in result["flagged"]] == [(link + "1", "New graduates welcome")]
    assert "desc" in own[0] and "desc" not in own[1]


@pytest.mark.parametrize("system", ["linux", "darwin", "win32"])
def test_only_linux_is_asked_to_give_back_memory(monkeypatch, system):
    asked = []
    library = SimpleNamespace(mallopt=lambda *setting: asked.append(setting), malloc_trim=asked.append)
    monkeypatch.setattr(memory, "ctypes", SimpleNamespace(CDLL=lambda _: library))
    monkeypatch.setattr(memory, "sys", SimpleNamespace(platform=system))
    memory.share_memory()
    memory.release_memory()
    assert asked == ([(memory.M_ARENA_MAX, 2), 0] if system == "linux" else [])


def test_memory_is_given_back_after_every_scan(database, monkeypatch):
    released = threading.Event()
    monkeypatch.setattr(scheduler, "release_memory", released.set)
    manager = scheduler.ScanManager()
    manager.start_scan(ScanTriggerRequest(include_jobs=False))
    assert released.wait(5) and not manager.get_status()["is_running"]


def test_answers_do_not_keep_each_other_in_memory(monkeypatch):
    """Lists take up a lot of memory, so each one must be gone as soon as it has been read."""
    answers = []

    def respond(request):
        return httpx.Response(200, json={"jobs": []})

    client = httpx.Client(transport=httpx.MockTransport(respond))
    get = client.get
    monkeypatch.setattr(client, "get", lambda *args, **options: answers.append(weakref.ref(answer := get(*args, **options))) or answer)
    monkeypatch.setattr(board_http, "shared_client", lambda _: client)
    gc.disable()
    try:
        assert board_http.fetch_board("https://api.lever.co/v0/postings/example") == {"jobs": []}
        assert [answer() for answer in answers] == [None]
    finally:
        gc.enable()


def paused_for(work):
    """How long some background work takes while a page is loading for 0.2 seconds."""
    with ThreadPoolExecutor(1) as pool, pages_first.page_loading():
        began = time.monotonic()
        waiting = pool.submit(lambda: work() or time.monotonic() - began)
        time.sleep(0.2)
    return waiting.result(5)


def test_a_scan_steps_aside_while_a_page_is_loading(monkeypatch):
    assert 0.2 <= paused_for(pages_first.step_aside) < 0.6
    # Something slow, such as an AI service, does not hold up a scan for long.
    monkeypatch.setattr(pages_first, "LONGEST_PAUSE", 0.05)
    assert paused_for(pages_first.step_aside) < 0.19
    began = time.monotonic()
    pages_first.step_aside()
    assert time.monotonic() - began < 0.05


def test_a_slow_request_holds_up_a_scan_only_once(monkeypatch):
    """The interface keeps asking how the scan is going, also while an AI service takes its time to answer."""
    monkeypatch.setattr(pages_first, "LONGEST_PAUSE", 0.3)
    with ThreadPoolExecutor(1) as pool, pages_first.page_loading():
        time.sleep(0.35)
        with pages_first.page_loading():
            waiting = pool.submit(pages_first.step_aside)
            time.sleep(0.05)
            assert not waiting.done()
        began = time.monotonic()
        waiting.result(5)
        assert time.monotonic() - began < 0.15


def test_a_scan_waits_for_every_page_that_is_loading():
    with ThreadPoolExecutor(1) as pool, pages_first.page_loading():
        with pages_first.page_loading():
            waiting = pool.submit(pages_first.step_aside)
        time.sleep(0.1)
        assert not waiting.done()
    waiting.result(5)


def test_a_page_that_reads_a_job_site_does_not_wait_for_itself(monkeypatch):
    client = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"jobs": []})))
    monkeypatch.setattr(board_http, "shared_client", lambda _: client)
    link = "https://api.lever.co/v0/postings/example"
    with pages_first.page_loading():
        began = time.monotonic()
        board_http.fetch_board(link)
        board_http.in_parallel(board_http.fetch_board, [link, link])
        assert time.monotonic() - began < 0.5
    assert paused_for(lambda: board_http.fetch_board(link) and None) >= 0.2


def test_checking_the_watchlist_does_not_wait_for_its_own_page(monkeypatch):
    """The button for this keeps its request open until the check is done."""
    marks = []
    monkeypatch.setitem(scanner.FETCHERS, "ashby", lambda _: marks.append(pages_first.for_page.get()) or [])
    row = {"id": 1, "company": "Example", "program": "Data Science Graduate Program", "status": "Watching",
           "link": "https://example.org/graduates", "posting_link": None}
    check = lambda: program_scan.collect([row], [board()], None, set(), date.today())
    with pages_first.page_loading():
        check()
    check()
    assert marks == [True, False]


def test_every_request_to_the_app_pauses_the_scans(database, monkeypatch):
    from app import main
    from app.routers import scans

    seen = []
    status = lambda: seen.append((len(pages_first._loading), pages_first.for_page.get())) or {}
    monkeypatch.setattr(scans.scan_manager, "get_status", status)
    client = TestClient(main.app, base_url="http://127.0.0.1:8000")
    assert client.get("/api/scans/status").status_code == 200
    assert seen == [(1, True)] and not pages_first._loading
