"""Things that keep a scan quick, and what must stay true while they do."""
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest

from app import database as db
from app.once import once
from app.schemas import ScanFilters
from app.services import board_http, scanner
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
    monkeypatch.setattr(board_http, "shared_client", lambda: client)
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


def test_one_unusual_ad_does_not_stop_the_scan(monkeypatch):
    read = scanner.years_required
    monkeypatch.setattr(scanner, "years_required", lambda text: 1 / 0 if text == "Unusual" else read(text))
    monkeypatch.setitem(scanner.FETCHERS, "ashby", lambda _: [posting("1", desc="Unusual"), posting("2", title="Registered Nurse", desc="Care for patients")])
    result = scanner.scan_job_boards([board()], set())
    assert [job["role"] for job in result["flagged"]] == ["Registered Nurse"]
    assert result["errors"] == [{"company": "Example", "error": "An ad could not be read (ZeroDivisionError)"}]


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
