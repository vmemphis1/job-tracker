"""Finding every job there is: new employer boards, deeper searches and places in the way ads write them."""
import json
from types import SimpleNamespace

import httpx
import pytest

from app import database as db
from app.job_locations import read_places, suggest_locations, with_country
from app.schemas import ScanFilters, ScanTriggerRequest
from app.services import australian_boards, discovery, employer_boards as boards, scanner, scheduler
from app.services.board_http import DisallowedHostError, IncompleteResults, _check_destination, ad_text, search_in_rounds
from app.services.detail_cache import DetailCache
from app.services.scan_search import matches_location
from tests.test_api import _make_client
from tests.test_discovery import posting, source

SITE = "https://usyd.wd105.myworkdayjobs.com"
AD = SITE + "/en-US/USYD_Careers/job/Camperdown-Campus/Research-Officer_0141234-1?source=directory"


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "scan.db")
    db.init_db()


# ------------------------------------------------------------------ Workday employers
@pytest.mark.parametrize("path, allowed", [
    ("/USYD_Careers", True), ("/en-US/USYD_Careers", True), ("/wday/cxs/usyd/USYD_Careers/jobs", True),
    ("/wday/cxs/usyd/USYD_Careers/job/Sydney/Tutor_01", True), ("/wday/cxs/another/USYD_Careers/jobs", False),
    ("/wday/authgwy/usyd/login", False), ("/USYD_Careers/login", False), ("/", False),
    ("/wday/cxs/usyd/USYD_Careers/job/../../../authgwy", False),
])
def test_only_the_job_pages_of_a_workday_site_can_be_opened(path, allowed):
    request = httpx.Request("GET", SITE + path)
    if allowed:
        _check_destination(request)
    else:
        with pytest.raises(DisallowedHostError):
            _check_destination(request)
    with pytest.raises(DisallowedHostError):
        _check_destination(httpx.Request("GET", "https://usyd.wd105.myworkdayjobs.com.example.org" + path))


def test_workday_ads_name_their_board():
    assert boards.workday_reference(AD) == ("usyd.wd105/USYD_Careers", "0141234")
    # An employer in the catalogue keeps its name there, and a job keeps its number on every site of the employer.
    link = "https://kiongroup.wd3.myworkdayjobs.com/{}/job/Belrose-NSW/Graduate-Engineer_JR-0099412{}"
    assert boards.workday_reference(link.format("en-US/kiongroup", "-1")) == ("kiongroup", "JR-0099412")
    assert boards.workday_reference(link.format("KION_SCS", "")) == ("kiongroup.wd3/KION_SCS", "JR-0099412")
    for link in ("https://usyd.wd105.myworkdayjobs.com/job/Sydney/Tutor_01", "https://example.org/a/job/Sydney/Tutor_01"):
        assert boards.workday_reference(link) is None
    for token in ("usyd", "usyd.wd105/", "usyd.wd105/a/b", "../usyd.wd105/a", "usyd.example/a"):
        with pytest.raises(ValueError):
            boards.workday_site(token)


@pytest.mark.parametrize("link, board", [
    ("https://boards.greenhouse.io/example", ("greenhouse", "example")),
    ("job-boards.eu.greenhouse.io/example/jobs/123?gh_src=1", ("greenhouse", "example")),
    ("https://boards.greenhouse.io/embed/job_board?for=example", ("greenhouse", "example")),
    ("https://jobs.eu.lever.co/example/0f3a-11", ("lever", "example")),
    ("jobs.ashbyhq.com/Example%20Labs", ("ashby", "Example Labs")),
    ("https://careers.smartrecruiters.com/ExampleHealth", ("smartrecruiters", "ExampleHealth")),
    ("https://example.jobs.personio.de/job/12?language=en", ("personio", "example")),
    ("https://usyd.wd105.myworkdayjobs.com/en-AU/USYD_Careers?q=nurse", ("workday", "usyd.wd105/USYD_Careers")),
    (AD, ("workday", "usyd.wd105/USYD_Careers")),
    ("https://kiongroup.wd3.myworkdayjobs.com/KIONGroup", ("workday", "kiongroup")),
    ("https://careers.pageuppeople.com/1106/cw/en/listing/", ("pageup", "1106/cw")),
    ("careers.pageuppeople.com/mob/533/CAW/en/job/123/tutor?lApplicationSubSourceID=", ("pageup", "533/caw")),
    # These boards are for the staff of an employer and for testing.
    ("https://careers.pageuppeople.com/533/ci/en/listing/", None), ("https://careers.pageuppeople.com/533/cwuat/en/listing/", None),
    # Without the name of a career site there is no board to read.
    ("https://usyd.wd105.myworkdayjobs.com/en-AU", None), ("https://jobs.lever.co/", None),
    ("https://boards.greenhouse.io/embed/job_board", None),
    ("https://jobs.lever.co/%2e%2e", None), ("https://jobs.lever.co.example.org/example", None),
    ("https://jobs.lever.co@example.org/example", None), ("https://[example", None), ("Example", None), ("", None),
])
def test_a_link_to_a_careers_page_names_its_board(link, board):
    assert discovery.board_from_link(link) == board


def test_an_employer_can_be_added_by_its_careers_page(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    prefs = "/api/companies/preferences"

    def add(name, link):
        return client.put(prefs, json={"name": name, "preference": "favourite", "board_link": link})

    assert add("Example University", "https://usyd.wd105.myworkdayjobs.com/en-AU/USYD_Careers").status_code == 204
    board = next(board for board in client.get("/api/companies").json() if board["name"] == "Example University")
    assert (board["ats"], board["token"], board["enabled"], board["targeted"]) == ("workday", "usyd.wd105/USYD_Careers", True, True)
    assert add("Another University", "https://usyd.wd105.myworkdayjobs.com/USYD_Careers").status_code == 409
    assert add("Example Council", "https://careers.pageuppeople.com/2000/cw/en/listing/").status_code == 204
    assert ("pageup", "2000/cw") in {(board["ats"], board["token"]) for board in client.get("/api/companies").json()}

    unsupported = add("Example Hospital", "https://hospital.example.org/careers")
    assert unsupported.status_code == 422 and "Greenhouse" in unsupported.json()["detail"]
    assert [saved["name"] for saved in client.get(prefs).json()] == ["Example Council", "Example University"]

    def unreachable(_):
        raise httpx.ConnectError("[Errno 111] Connection refused")

    monkeypatch.setitem(scanner.FETCHERS, "workday", unreachable)
    result = client.post(f"/api/companies/{board['id']}/test").json()
    assert (result["ok"], result["error"]) == (False, "The site could not be reached")


def workday_server(monkeypatch, facets, total=2):
    asked = []

    def respond(request):
        if request.method == "GET":
            return httpx.Response(200)
        body = json.loads(request.content)
        asked.append(body["appliedFacets"])
        number = body["offset"]
        return httpx.Response(200, json={"total": total, "facets": facets, "jobPostings": [{
            "title": "Tutor", "locationsText": "Camperdown Campus", "externalPath": f"/job/Sydney/Tutor_{number}",
        }]})

    monkeypatch.setattr(boards, "board_client", lambda: httpx.Client(transport=httpx.MockTransport(respond)))
    monkeypatch.setattr(boards, "time", SimpleNamespace(monotonic=lambda: 0, sleep=lambda _: None))
    monkeypatch.setattr(boards, "_workday_requests", {})
    return asked


def test_a_new_workday_site_is_searched_in_australia(monkeypatch):
    company = {"ats": "workday", "token": "usyd.wd105/USYD_Careers"}
    country = {"facetParameter": "locationCountry", "values": [
        {"descriptor": "New Zealand", "id": "nz"}, {"descriptor": "Australia", "id": boards.WORKDAY_AU}]}
    asked = workday_server(monkeypatch, [{"facetParameter": "timeType", "values": [{"descriptor": "Full time", "id": "1"}]},
                                         {"facetParameter": "locationMainGroup", "values": [country]}])
    jobs = boards.fetch_workday(company)
    assert asked == [{}, {"locationCountry": [boards.WORKDAY_AU]}, {"locationCountry": [boards.WORKDAY_AU]}]
    assert [job["url"] for job in jobs] == [f"{SITE}/USYD_Careers/job/Sydney/Tutor_{number}" for number in (0, 1)]
    # A university has no choice of country, so everything is read.
    asked = workday_server(monkeypatch, [])
    assert len(boards.fetch_workday(company)) == 2 and asked == [{}, {}]
    # A company with thousands of jobs elsewhere is left alone.
    workday_server(monkeypatch, [], total=4_000)
    with pytest.raises(ValueError, match="other countries"):
        boards.fetch_workday(company)


def listed(*numbers, title="Accountant"):
    return [{"id": f"/job/Sydney/Role_{number}", "url": f"{SITE}/USYD_Careers/job/Sydney/Role_{number}", "title": title,
             "location": "Sydney, Australia", "posted": None, "desc": None} for number in numbers]


def test_employers_behind_australian_ads_are_read_in_the_same_scan(monkeypatch):
    """The directory only has the university's research job. Its own site also has work for an accountant."""
    monkeypatch.setitem(scanner.FETCHERS, "workday", lambda _: listed("0141234-2", "0150000"))
    monkeypatch.setattr(scanner, "workday_detail", lambda *_: {"desc": "Prepare our accounts."})
    search = ScanFilters(roles=["Accountant"], location="Sydney, Australia")

    def scan(location="Sydney NSW", link=AD, **options):
        ad = posting(company="University of Sydney", title="Research Officer", url=link, location=location)
        return scanner.scan_job_boards([source([ad])], set(), filters=search, **options)

    result = scan(registered=set())
    assert [(board["name"], board["ats"], board["token"]) for board in result["discovered"]] == [
        ("University of Sydney", "workday", "usyd.wd105/USYD_Careers")]
    assert [job["link"] for job in result["flagged"]] == [
        f"{SITE}/USYD_Careers/job/Sydney/Role_{number}" for number in ("0141234-2", "0150000")]
    # Nothing is learned from ads elsewhere, employers to avoid, boards on the list already or when learning is off.
    assert not scan(location="San Francisco, CA", registered=set())["discovered"]
    assert not scan(location="Perth, Australia", registered=set())["discovered"]
    assert not scan(registered=set(), preferences={"university of sydney": "avoid"})["discovered"]
    assert not scan(registered={("workday", "USYD.wd105/usyd_careers")})["discovered"]
    assert not scan()["discovered"]


def test_a_board_is_only_learned_when_it_lists_the_ad(database, monkeypatch):
    reads = []

    def read(answer):
        def fetch(_):
            reads.append(1)
            if isinstance(answer, Exception):
                raise answer
            return answer
        monkeypatch.setitem(scanner.FETCHERS, "workday", fetch)
        cache = DetailCache()
        found = scanner.verified_boards([{"company": "University", "link": AD, "location": "Sydney"}], set(), cache=cache)
        cache.save()
        return found

    # A site that cannot be reached is asked again by the next scan.
    assert not read(httpx.ConnectTimeout("No answer"))
    assert not read(boards.SiteBusy("Come back later"))
    # A site without the job is left alone for a few days.
    assert not read(listed("0999999"))
    assert len(reads) == 3
    assert not read(listed("0141234"))
    assert len(reads) == 3
    with db.db_session() as conn:
        conn.execute("DELETE FROM job_details")
    (board, jobs, complete), = read(listed("0141234"))
    assert board["token"] == "usyd.wd105/USYD_Careers" and len(jobs) == 1 and complete


@pytest.mark.parametrize("reason, asked_again", [
    (boards.SiteBusy("Come back later"), True), (ValueError("Workday did not list every job"), False)])
def test_a_board_can_be_learned_from_half_a_list(database, monkeypatch, reason, asked_again):
    def learn(*numbers, half):
        def fetch(_):
            if half:
                raise IncompleteResults(listed(*numbers)) from reason
            return listed(*numbers)
        monkeypatch.setitem(scanner.FETCHERS, "workday", fetch)
        cache = DetailCache()
        found = scanner.verified_boards([{"company": "University", "link": AD, "location": "Sydney"}], set(), cache=cache)
        cache.save()
        return found

    (_, jobs, complete), = learn("0141234", half=True)
    assert len(jobs) == 1 and not complete
    # Without the job in it, the site is only asked again soon if that could help.
    assert not learn("0999999", half=True)
    assert bool(learn("0141234", half=False)) == asked_again


def test_only_a_few_workday_employers_are_added_at_a_time(monkeypatch):
    monkeypatch.setitem(scanner.FETCHERS, "workday", lambda _: listed("0141234"))
    monkeypatch.setitem(scanner.FETCHERS, "lever", lambda _: [posting()])
    ads = [{"company": f"University {n}", "link": AD.replace("usyd", f"uni{n}"), "location": "Sydney"} for n in range(9)]
    ads += [{"company": f"Team {n}", "link": f"https://jobs.lever.co/team{n}/123"} for n in range(20)]
    found = scanner.verified_boards(ads, set())
    assert len(found) == 15
    assert sum(board["ats"] == "workday" for board, *_ in found) == scanner.NEW_WORKDAY_BOARDS


def test_an_ad_that_a_new_board_does_not_list_is_closed(monkeypatch):
    monkeypatch.setitem(scanner.FETCHERS, "lever", lambda _: [posting(desc="Care for patients")])
    link = "https://jobs.lever.co/team/"
    result = scanner.scan_job_boards([source([posting(url=link + "123"), posting("2", url=link + "2", title="Nurse")])], set(), registered=set())
    assert [job["source"] for job in result["flagged"]] == ["Lever"]
    assert result["counts"]["closed"] == result["counts"]["duplicates"] == 1


def test_half_the_list_of_a_new_board_closes_nothing(monkeypatch):
    def half(_):
        raise IncompleteResults([posting(desc="Care for patients")]) from ValueError("The site stopped")

    monkeypatch.setitem(scanner.FETCHERS, "lever", half)
    monkeypatch.setattr(scanner, "fetch_description", lambda *_: "Care for patients")
    link = "https://jobs.lever.co/team/"
    result = scanner.scan_job_boards([source([posting(url=link + "123"), posting("2", url=link + "2", title="Nurse")])], set(), registered=set())
    assert sorted(job["source"] for job in result["flagged"]) == ["Lever", "workopia"] and not result["counts"]["closed"]
    assert len(result["discovered"]) == 1 and not result["live_boards"]


# ------------------------------------------------------------------ Results that arrive in part
def test_deeper_pages_share_the_requests_with_the_other_queries():
    asked = []

    def search(query):
        asked.append(query)
        term, page = query
        return [{"id": f"{term}{page}"}], [(term, page + 1)] if term == "nurse" else []

    jobs = search_in_rounds(search, [("nurse", 1), *((f"other{n}", 1) for n in range(12))], 10)
    assert len(jobs) == len(asked) == 10
    # Six first pages leave room for the second page of the main query, and then for more of the others.
    assert set(asked) == {("nurse", 1), ("nurse", 2), *((f"other{n}", 1) for n in range(8))}


def test_a_failure_keeps_the_jobs_found_before_it(monkeypatch):
    def search(query):
        if query == 2:
            raise httpx.ReadTimeout("No answer")
        return [{**posting(str(query)), "desc": "Care for patients"}, posting("strange", location=None)], [query + 1]

    with pytest.raises(IncompleteResults) as failure:
        search_in_rounds(search, [1], 10)
    assert [job["id"] for job in failure.value.jobs] == ["1", "strange"]
    with pytest.raises(httpx.ReadTimeout):
        search_in_rounds(search, [2], 10)

    feed = source([], "qld", complete=True) | {"fetch": lambda: search_in_rounds(search, [1], 10)}
    result = scanner.scan_job_boards([feed], set())
    assert len(result["flagged"]) == 1 and result["sources"][0] == {"name": "qld", "count": 1, "complete": False}
    assert result["errors"][0]["error"] == "Only some of the results could be read. The site took too long to respond"
    # Jobs missing from half a list may still be open.
    assert not result["live_boards"]


# ------------------------------------------------------------------ Queensland Smart Jobs
def smart_jobs_portal(monkeypatch, total, fails=()):
    """Answer like the portal, with 20 ads per page, and return what each request asked for."""
    asked = []

    def page(url, **_):
        asked.append(dict(httpx.URL(url).params))
        first = int(asked[-1].get("in_pg", 0))
        if first in fails:
            raise httpx.ReadTimeout("No answer")
        ads = [f"""<h3><a href="/jobs/QLD-{number}"><span class="result-title"><strong>Teacher</strong>, Education</span></a></h3>
            <strong class="locality">Cairns region</strong>""" for number in range(first, min(first + 20, total))]
        return "".join([f'<INPUT TYPE="hidden" NAME="in_totalrows" VALUE="{total}">', *ads]) if ads else "No jobs match"

    monkeypatch.setattr(australian_boards, "fetch_board", page)
    return asked


def smart_jobs(**search):
    feed, = (feed for feed in discovery.sources(ScanFilters(**search), None) if feed["token"] == "qld")
    return feed


@pytest.mark.parametrize("total", [0, 1, 20, 21, 141])
def test_every_ad_on_smart_jobs_is_read(monkeypatch, total):
    asked = smart_jobs_portal(monkeypatch, total)
    jobs = smart_jobs(roles=["Teacher"])["fetch"]()
    assert {job["id"] for job in jobs} == {f"QLD-{number}" for number in range(total)}
    assert len(asked) == max(1, -(-total // 20))


@pytest.mark.parametrize("change, found, problem", [
    (lambda ads: ads.insert(0, 99), 45, None),
    (lambda ads: ads.pop(3), 44, "Workday did not list every job"),
    (lambda ads: ads.__setitem__(30, {"bulletFields": ["R1"]}), 44, "Workday did not list every job"),
    (lambda ads: ads.__setitem__(30, {"externalPath": "/job/Sydney/Nurse_30"}), 44, "Workday did not list every job"),
    (lambda ads: ads.clear(), 20, "Workday did not list every job"),
    (lambda ads: ads.__setitem__(slice(None), "?"), 20, "Workday rate limit (HTTP 429). Board check deferred until a later scan."),
], ids=["an ad is added", "an ad is removed", "an ad has no link", "an ad has no title", "the list ends", "the site refuses"])
def test_a_workday_list_that_changes_while_it_is_read(monkeypatch, change, found, problem):
    ads, asked = list(range(45)), []

    def respond(request):
        if request.method == "GET":
            return httpx.Response(200)
        if ads == ["?"]:
            return httpx.Response(429, headers={"Retry-After": "120"})
        start = json.loads(request.content)["offset"]
        asked.append(start)
        assert len(asked) < 6, "The same list is read forever"
        rows = [ad if isinstance(ad, dict) else {
            "title": "Nurse", "locationsText": "Sydney", "externalPath": f"/job/Sydney/Nurse_{ad}"} for ad in ads[start:start + 20]]
        answer = httpx.Response(200, json={"total": 0 if start else len(ads), "jobPostings": rows})
        if not start:
            change(ads)
        return answer

    monkeypatch.setattr(boards, "board_client", lambda: httpx.Client(transport=httpx.MockTransport(respond)))
    monkeypatch.setattr(boards, "time", SimpleNamespace(monotonic=lambda: 0, sleep=lambda _: None))
    monkeypatch.setattr(boards, "_workday_requests", {})
    monkeypatch.setattr(scanner, "workday_detail", lambda *_: {"desc": "Care for patients"})
    result = scanner.scan_job_boards([{"id": 1, "name": "Commonwealth Bank", "ats": "workday", "token": "cba"}], set())
    assert len(result["flagged"]) == found
    assert [error["error"] for error in result["errors"]] == ([f"Only some of the results could be read. {problem}"] if problem else [])
    # An ad that is missing from half a list may still be open.
    assert bool(result["live_boards"]) == (not problem)


def test_smart_jobs_keeps_the_ads_that_were_read_before_a_failure(monkeypatch):
    smart_jobs_portal(monkeypatch, 45, fails=[40])
    with pytest.raises(IncompleteResults) as failure:
        smart_jobs()["fetch"]()
    assert len(failure.value.jobs) == 40
    # Without the number of ads, it would look as if there were only 20.
    monkeypatch.setattr(australian_boards, "qld_page", lambda _: [posting()])
    monkeypatch.setattr(australian_boards, "fetch_board", lambda *_, **__: "<h1>Job search</h1>")
    with pytest.raises(ValueError):
        smart_jobs()["fetch"]()


@pytest.mark.parametrize("location, regions", [
    ("Toowoomba, Australia", '"Darling Downs - Maranoa" "Flexible" "Toowoomba region"'),
    ("Sydney, Australia; Gold Coast, Australia", '"Flexible" "Gold Coast"'),
    ("Queensland, Australia", None), ("Australia", None), ("", None),
])
def test_smart_jobs_is_only_read_in_the_wanted_regions(monkeypatch, location, regions):
    asked = smart_jobs_portal(monkeypatch, 30)
    assert len(smart_jobs(location=location)["fetch"]()) == 30
    assert [search.get("in_location") for search in asked] == [regions, regions]


def test_smart_jobs_is_not_read_for_jobs_in_other_states(monkeypatch):
    monkeypatch.setattr(australian_boards, "fetch_board", lambda *_, **__: pytest.fail("Its jobs are all in Queensland"))
    for location in ("Sydney, Australia", "Melbourne, Australia; Western Australia", "Remote, Australia"):
        assert smart_jobs(location=location)["fetch"]() == []


def test_the_smart_jobs_list_is_used_again_for_another_role(database, monkeypatch):
    asked = smart_jobs_portal(monkeypatch, 5)

    def scan(**search):
        cache = DetailCache()
        jobs = scanner.read_listing(smart_jobs(**search), cache)
        cache.save()
        return len(jobs), len(asked)

    assert scan(roles=["Teacher"], location="Cairns, Australia") == (5, 1)
    assert scan(roles=["Nurse"], location="Cairns, Australia") == (5, 1)
    assert scan(roles=["Nurse"], location="Brisbane, Australia") == (5, 2)


# ------------------------------------------------------------------ PageUp employers
@pytest.mark.parametrize("board, card, title, place, dates, summary", [
    ("1106/cw", """{link}Registered Nurse</a></td><td><span class="location">Wagga Wagga</span></td><td><span class="close-date">
     <time datetime="2030-01-21T12:55:00Z">21 Jan 2030</time></span></td></tr><tr class="summary"><td colspan="3">Join us</td></tr>""",
     "Registered Nurse", "Wagga Wagga, Australia", (None, "2030-01-21"), "Join us"),
    ("621/cw", """{link}Driver</a></td><td><span class="location">Malaga WA Australia</span></td>
     <td><span class="open-date"><time datetime="2029-12-21T13:00:00Z">22 Dec 2029</time></span></td><td><span class="close-date">
     <time datetime="2030-02-01T12:55:00Z">1 Feb 2030</time></span></td>""",
     "Driver", "Malaga, Australia", ("2029-12-22", "2030-02-01"), ""),
    ("621/cw", """{link}Driver</a> <span class="open-date"><time datetime="2029-12-21T13:00:00Z">22 Dec 2029</time></span>""",
     "Driver", "Australia", ("2029-12-22", None), ""),
    ("741/cw", """{link}<h2 class="job-title">Shotfirer</h2><span class="location">Pilbara</span>
     <div class="job-summary">Drill and blast</div></a>""", "Shotfirer", "Pilbara, Australia", (None, None), "Drill and blast"),
    ("739/hn", "{link}Clerk</a></td>\n<td>Osborne Park Complex</td>\n<td>Casual</td>",
     "Clerk", "Osborne Park, Australia", (None, None), ""),
    # An employer that only works in one state can leave the place out.
    ("832/cw", "{link}Teacher</a></td><td></td>", "Teacher", "Australian Capital Territory", (None, None), ""),
])
def test_every_layout_of_a_pageup_page_is_read(board, card, title, place, dates, summary):
    card = card.format(link=f'<a class="job-link" href="/{board}/en/job/123/role">')
    page = f'<tbody id="search-results-content"><tr><td>{card}</tbody><tbody id="recent-jobs-content"><tr><td>{card}</tbody>'
    job, = australian_boards.pageup_page(page, board)
    assert (job["id"], job["title"], job["location"], job["desc"]) == ("123", title, place, summary)
    assert (job["posted"], job["closes"]) == dates


def test_a_pageup_list_is_only_empty_when_the_employer_has_no_vacancies(monkeypatch):
    empty = '<div id="search-results" style="display:none"></div><p>There are no jobs available.</p>'
    monkeypatch.setattr(australian_boards, "fetch_board", lambda *_, **__: empty)
    assert australian_boards.pageup("1106/cw") == []
    # A page that is written differently must not close every job that was found on it before.
    with pytest.raises(ValueError):
        australian_boards.pageup_page(empty + '<a class="card" href="/1106/cw/en/job/123/nurse">Nurse</a>', "1106/cw")
    monkeypatch.setattr(australian_boards, "fetch_board", lambda *_, **__: pytest.fail("An internal board was opened"))
    for token in ("1106/ci", "1106/uat", "1106", "1106/cw/../ci"):
        with pytest.raises(ValueError):
            australian_boards.pageup(token)


def test_a_directory_that_was_also_added_as_an_employer_lists_its_jobs_once(monkeypatch):
    link = "https://careers.pageuppeople.com/532/caw/en/job/123/"
    monkeypatch.setitem(scanner.FETCHERS, "pageup", lambda _: [posting(title="Registered Nurse", url=link + "registered-nurse")])
    monkeypatch.setattr(scanner, "fetch_page_description", lambda _: "New graduates welcome")
    directory = source([posting(company="SA Health", title="Registered Nurse", url=link + "nurse")], "sahealth", complete=True)
    employer = {"id": 1, "name": "South Australian hospitals", "ats": "pageup", "token": "532/caw"}
    found = scanner.scan_job_boards([directory, employer], set(), filters=ScanFilters(roles=["Nurse"]))
    assert [(job["company"], job["source"]) for job in found["flagged"]] == [("South Australian hospitals", "PageUp")]
    assert found["counts"]["duplicates"] == 1


# ------------------------------------------------------------------ Adzuna
def adzuna(monkeypatch, search, answer):
    """Run the Adzuna sources of a search and return the jobs and what each request asked for."""
    asked = []

    def respond(request):
        asked.append(dict(request.url.params) | {"market": request.url.path.split("/")[4], "page": int(request.url.path.split("/")[-1])})
        return httpx.Response(200, json=answer(asked[-1]))

    monkeypatch.setattr(discovery, "board_client", lambda: httpx.Client(transport=httpx.MockTransport(respond)))
    feeds = [feed for feed in discovery.sources(search, ("id", "key")) if feed["token"].startswith("adzuna")]
    return [job for feed in feeds for job in feed["fetch"]()], asked


def adzuna_ads(count, number=0, area=("Australia", "New South Wales", "Sydney Region", "Parramatta")):
    return {"count": count, "results": [{
        "id": str(number), "title": "Registered Nurse", "redirect_url": f"https://www.adzuna.com.au/details/{number}",
        "company": {"display_name": "Hospital"}, "location": {"area": list(area)}, "description": "Care for patients",
    }]}


@pytest.mark.parametrize("location, area", [
    ("Sydney, Australia", {"where": "Sydney", "distance": "50"}),
    ("New South Wales, Australia", {"location0": "Australia", "location1": "New South Wales"}),
    ("Australia", {}), ("Remote", {}), ("Remote, Australia", {}),
])
def test_adzuna_searches_near_the_place(monkeypatch, location, area):
    jobs, asked = adzuna(monkeypatch, ScanFilters(roles=["Nurse"], location=location), lambda _: adzuna_ads(1))
    assert {key: asked[0][key] for key in ("where", "distance", "location0", "location1") if key in asked[0]} == area
    assert asked[0]["what"] == "nurse" and asked[0]["results_per_page"] == "50"
    assert jobs[0]["location"] == "Parramatta, New South Wales, Australia"


def test_adzuna_reads_on_through_the_ads_with_the_words_in_the_title(monkeypatch):
    def answer(query):
        return adzuna_ads(5_000 if query["what"] == "nurse" else 1, number=f"{query['what']}{query['page']}{'title_only' in query}")

    jobs, asked = adzuna(monkeypatch, ScanFilters(roles=["Nurse"], location="Sydney, Australia"), answer)
    assert len(asked) == discovery.ADZUNA_REQUESTS
    deeper = [query for query in asked if "title_only" in query]
    assert {query["title_only"] for query in deeper} == {"nurse"} and max(query["page"] for query in deeper) > 3
    assert all(query["page"] == 1 for query in asked if "title_only" not in query)
    assert len(jobs) == len(asked)


def test_adzuna_shares_its_requests_between_countries_and_widens_an_empty_search(monkeypatch):
    search = ScanFilters(roles=["Nurse"], location="Sydney, Australia; Auckland, New Zealand", experience="entry_level")
    _, asked = adzuna(monkeypatch, search, lambda _: adzuna_ads(5_000))
    assert [sum(query["market"] == market for query in asked) for market in ("au", "nz")] == [10, 10]
    # A town that Adzuna does not know gives no results at all.
    jobs, asked = adzuna(monkeypatch, ScanFilters(roles=["Nurse"], location="Longreach, Australia"),
                         lambda query: adzuna_ads(0) | {"results": []} if "where" in query else adzuna_ads(1))
    assert jobs and sum("where" not in query for query in asked) <= 5


# ------------------------------------------------------------------ Places
@pytest.mark.parametrize("search, places", [
    ("Sydney, Australia", ["Parramatta NSW", "North Sydney", "Macquarie Park, NSW, Australia", "Penrith NSW 2750", "Campbelltown, NSW"]),
    ("Melbourne, Australia", ["Werribee, Victoria", "Dandenong South", "Sydney or Melbourne", "Elgar Campus, VIC, Australia",
                              "Sydney, Australia (Remote)"]),
    ("Brisbane, Australia", ["Ipswich, QLD", "Remote, Australia", "Queensland, Australia", "Australia", "ANZ Region"]),
    ("New South Wales, Australia", ["Sydney, NSW", "Remote, Australia", "Newcastle, NSW", "Australia", "Virtual, Australia"]),
    ("Hervey Bay, Australia", ["Wide Bay, Australia"]), ("Bundaberg, Australia", ["Wide Bay, Australia"]),
    ("Whyalla, Australia", ["Eyre and Western, Australia"]), ("Port Hedland, Australia", ["Pilbara, Australia"]),
    ("Newcastle, Australia", ["Newcastle", "Newcastle, NSW"]), ("Hobart, Australia", ["Australia (Remote)"]),
    ("San Francisco, United States", ["Oakland, CA", "California", "Remote - California", "Remote (US)"]),
    ("New York City, United States", ["Brooklyn, NY"]), ("Canberra, Australia", ["Queanbeyan NSW"]),
    ("Gold Coast, Australia", ["Tweed Heads NSW"]), ("Wodonga, Australia", ["Albury"]), ("Western Australia", ["Perth, WA"]),
    ("New Zealand", ["Auckland", "Christchurch, Canterbury, New Zealand"]), ("Ireland", ["Dublin"]),
    ("South Korea", ["Korea", "Seoul"]), ("Remote", ["Distributed", "Virtual"]),
])
def test_ads_near_a_searched_place_match(search, places):
    assert [place for place in places if not matches_location(place, search, broad=True)] == []


@pytest.mark.parametrize("search, places", [
    ("Sydney, Australia", ["Newcastle, NSW", "Wollongong, NSW", "Central Coast, NSW", "Queensland", "New Zealand", "Remote"]),
    ("Melbourne, Australia", ["Geelong, VIC", "Elgar Campus, Australia", "Remote, Sydney", "Melbourne FL"]),
    ("Brisbane, Australia", ["Gold Coast", "Remote", "Remote - US"]), ("New South Wales, Australia", ["Melbourne, VIC", "Queensland"]),
    ("Newcastle, Australia", ["Newcastle, UK", "Newcastle upon Tyne"]), ("Australia", ["APAC", "Perth, Scotland"]),
    ("London, United Kingdom", ["London, Ontario, Canada"]), ("San Francisco, United States", ["San Jose, CA"]),
    ("Ballarat, Australia", ["Elgar Campus, VIC, Australia"]), ("Western Australia", ["Seattle, WA"]),
    ("Queensland, Australia", ["Tweed Heads NSW"]), ("United Kingdom", ["Christchurch, Canterbury, New Zealand"]),
    ("Adelaide, Australia", ["Eyre and Western, Australia", "Far North SA, Australia"]), ("Remote, Australia", ["Australia"]),
])
def test_ads_elsewhere_do_not_match(search, places):
    assert [place for place in places if matches_location(place, search, broad=True)] == []


@pytest.mark.parametrize("text, state, places", [
    ("Brisbane Inner City, Sunshine Coast", "QLD", "Brisbane, Australia; Sunshine Coast, Australia"),
    ("Various", "QLD", "Queensland, Australia"), ("", "QLD", "Queensland, Australia"),
    ("Adelaide Metro Southern", "SA", "Adelaide, Australia"), ("Regional SA", "SA", "South Australia"),
    ("Clayton campus", "VIC", "Clayton, Australia"), ("Malaysia", "VIC", "Malaysia"), ("Prato", "VIC", "Prato, Italy"),
    ("Far North", "SA", "Far North SA, Australia"), ("Country SA - Location negotiable", "SA", "South Australia"),
    ("Yorke and Mid North, Various", "SA", "Yorke and Mid North, Australia; South Australia"),
    ("Darling Downs - Maranoa", "QLD", "Darling Downs, QLD, Australia; Maranoa, Australia"),
    ("Port Arthur", "TAS", "Port Arthur, Australia"), ("Deloraine District Hospital", "TAS", "Deloraine, Australia"),
    # A street, a floor or a building only matters when nothing says more about the place.
    ("Lvl Grd, 12 Brisbane St", "TAS", "Tasmania, Australia"), ("RHH, Hobart", "TAS", "Hobart, Australia"),
    ("1/22 Elizabeth St, Hobart", "TAS", "Hobart, Australia"), ("Cairns region, , ", "QLD", "Cairns, Australia"),
    ("Aus - Sydney, Aus - Melbourne", None, "Sydney, Australia; Melbourne, Australia"),
    ("NZ - Auckland", None, "Auckland, New Zealand"), ("Aus - NSW Regional", None, "New South Wales, Australia"),
    ("Torquay, Victoria", "VIC", "Torquay, VIC, Australia"), ("Support Office - South Melbourne", None, "South Melbourne, Australia"),
    ("QLD - other", None, "Queensland, Australia"), ("Australia wide", None, "Australia"),
    ("Kent Street NSW Australia, Milton QLD Australia", None, "Milton, QLD, Australia"),
    # The names of regions on the large Australian job sites
    ("Sydney - North Shore & Northern Beaches", None, "Sydney, Australia; Northern Beaches, Australia"),
    ("Melbourne - Bayside & South Eastern Suburbs", None, "Melbourne, Australia"),
    ("Richmond & Hawkesbury", None, "Richmond, Australia; Hawkesbury, Australia"),
    ("Townsville & Northern QLD", None, "Townsville, Australia; Northern Qld, Australia"),
    ("Mandurah & Peel", None, "Mandurah, Australia; Peel, Australia"),
])
def test_government_and_university_work_areas_are_read(text, state, places):
    assert australian_boards.au_locations(text, state) == places


@pytest.mark.parametrize("text, places", [
    ("Portland +1", "Portland, Australia"), ("Wellington +3", "Wellington, New Zealand"), ("Melbourne FL", "Melbourne, United States"),
    ("Kingswood +1", "Kingswood, Australia"), ("Milano", "Milan, Italy"), ("Alexandria | Mascot", "Alexandria, Australia; Mascot, Australia"),
    ("Unknown", "Australia"), ("CBD +1", "Australia"), ("Islandwide", "Singapore"), ("Vic", "Victoria, Australia"),
])
def test_places_in_an_australian_directory_are_read(text, places):
    assert australian_boards.directory_locations(text) == places


@pytest.mark.parametrize("location, country, label", [
    ("Sydney", "AU", "Sydney, Australia"), ("Sydney, Australia", "Australia", "Sydney, Australia"), ("", "AU", "Australia"),
    ("Remote (Canada)", "CA", "Remote (Canada)"), ("Sydney, Australia HQ", "AU", "Sydney, Australia HQ"),
    ("Remote (Canada)", "US", "Remote (Canada), United States"), ("Hybrid", "", "Hybrid"),
])
def test_a_country_is_only_added_when_the_place_lacks_it(location, country, label):
    assert with_country(location, country) == label


@pytest.mark.parametrize("place, note, location", [
    ("Hybrid", ["Sydney, Australia", "London, UK"], "Sydney, Australia; London, UK (Hybrid)"),
    ("Hybrid", None, "Hybrid"), ("In-Office", "Head office", "In-Office"), ("Melbourne", "Sydney, Australia", "Melbourne"),
])
def test_greenhouse_ads_can_name_their_city_in_a_note(monkeypatch, place, note, location):
    notes = [{"name": "Job Posting Location", "value": note}, {"name": "Team", "value": "Perth"}]
    monkeypatch.setattr(scanner, "fetch_board", lambda _: {"jobs": [{"id": 1, "location": {"name": place}, "metadata": notes}]})
    job, = scanner.fetch_greenhouse({"token": "example"})
    assert job["location"] == location


def test_a_workday_ad_for_several_cities_names_them(monkeypatch):
    places = {"/job/a": "Sydney; Melbourne", "/job/b": "Perth; Darwin"}
    monkeypatch.setitem(scanner.FETCHERS, "workday", lambda _: [
        posting(path, title="Registered Nurse", location="Australia") for path in (*places, "/job/c")])

    def detail(_, path):
        if path not in places:
            raise httpx.ReadTimeout("No answer")
        return {"desc": "New graduates welcome", "location": places[path]}

    monkeypatch.setattr(scanner, "workday_detail", detail)
    employer = {"id": 1, "name": "Example", "ats": "workday", "token": "example"}
    found = scanner.scan_job_boards([employer], set(), filters=ScanFilters(roles=["Nurse"], location="Sydney, Australia"))
    # An ad that cannot be opened could still be in Sydney.
    assert [job["location"] for job in found["flagged"]] == ["Sydney, Australia; Melbourne, Australia", "Australia"]


def test_a_region_is_suggested_once_and_understood_in_an_ad():
    assert [place for place in suggest_locations("wide b") if "Burnett" not in place] == ["Wide Bay, Australia"]
    region, = read_places("Wide Bay, Australia")
    assert (region.country, region.state, len(region.towns)) == ("AU", "QLD", 4)


def test_tasmanian_ads_without_an_address_name_their_region():
    card = """<div class="card"><a class="job-link" href="/759/cw/en/job/{0}/{1}">{1}</a>
              <h3>Region:</h3> <div>{2}</div> <h3>Location:</h3> <div>{3}</div></div>"""
    page = card.format(1, "Teacher", "North, South", "") + card.format(2, "Nurse", "Statewide", "")
    page += card.format(3, "Cook", "South", "Port Arthur")
    assert {job["title"]: job["location"] for job in australian_boards.pageup_page(page, "tasgov")} == {
        "Teacher": "Northern Tasmania, Australia; Southern Tasmania, Australia",
        "Nurse": "Tasmania, Australia", "Cook": "Port Arthur, Australia",
    }


# ------------------------------------------------------------------ Ads that leave out what experience they need
def test_jobs_with_unclear_experience_are_counted_and_can_be_added_by_scanning_again(tmp_path, monkeypatch):
    client = _make_client(tmp_path, monkeypatch)
    with db.db_session() as conn:
        conn.execute("UPDATE companies SET enabled=0")
    ads = ["New graduates are welcome.", "You have at least 5 years of experience.", "Join our friendly team."]
    rows = [posting(str(i), f"Employer {i}", "Accountant", desc=ad) for i, ad in enumerate(ads)]
    monkeypatch.setattr(scheduler, "sources", lambda *_: [source(rows)])
    monkeypatch.setattr(scanner, "fetch_page_description", lambda url: "")

    def scan(**options):
        with db.db_session() as conn:
            run_id = conn.execute("INSERT INTO scan_runs (started_at,status,trigger) VALUES ('2026-01-01','running','manual')").lastrowid
        filters = ScanFilters(experience="entry_level", **options)
        scheduler.ScanManager()._run_scan_worker(run_id, ScanTriggerRequest(filters=filters))
        summary = client.get("/api/scans?limit=1").json()[0]["summary"]
        return [job["company"] for job in summary["flagged_job_items"]], summary["counts"]["experience"], summary["counts"]["unclear"]

    assert scan() == (["Employer 0"], 2, 1)
    assert scan(include_unknown_experience=True) == (["Employer 2"], 1, 0)


# ------------------------------------------------------------------ Complete listings
@pytest.mark.parametrize("first, step, links", [
    # A page only links to the pages near it.
    (1, 1, {1: [1, 2, 3, 4], 4: [2, 3, 4, 5, 6], 6: [4, 5, 6]}),
    (0, 25, {0: [25, 50], 50: [25, 75, 100], 100: [50, 75]}),
    (1, 1, {1: []}),
])
def test_every_page_of_a_listing_is_read_once_and_in_order(monkeypatch, first, step, links):
    def fetch(url, text):
        number = int(url.rpartition("=")[2])
        read.append(number)
        return f"{number}:" + "".join(f'<a data-page="{other}">' for other in links.get(number, []))

    read = []
    monkeypatch.setattr(australian_boards, "fetch_board", fetch)
    pages = australian_boards.listing_pages("https://example.org/?page={}", first, r'data-page="(\d+)"', lambda page: step)
    numbers = [int(page.partition(":")[0]) for page in pages]
    assert numbers == sorted(read) == list(range(first, max(links) + 1, step))


def test_a_long_smartrecruiters_board_is_read_completely(monkeypatch):
    def fetch(url, total=250):
        offset = int(url.rpartition("=")[2])
        return {"totalFound": total, "content": [
            {"id": number, "name": f"Nurse {number}", "location": {"city": "Sydney", "country": "au"}}
            for number in range(offset, min(offset + 100, 250))
        ]}

    monkeypatch.setattr(scanner, "fetch_board", fetch)
    jobs = scanner.fetch_smartrecruiters({"token": "example"})
    assert [job["title"] for job in jobs] == [f"Nurse {number}" for number in range(250)]
    # An incomplete list would close jobs that are still open.
    monkeypatch.setattr(scanner, "fetch_board", lambda url: fetch(url, total=280))
    with pytest.raises(ValueError, match="Incomplete"):
        scanner.fetch_smartrecruiters({"token": "example"})


@pytest.mark.parametrize("answers, asked, found", [
    ({"boards-api.greenhouse.io": 200}, 1, True),
    ({"boards-api.greenhouse.io": 404, "boards-api.eu.greenhouse.io": 200}, 2, True),
    ({"boards-api.greenhouse.io": 404, "boards-api.eu.greenhouse.io": 503}, 2, False),
    ({"boards-api.greenhouse.io": 500, "boards-api.eu.greenhouse.io": 200}, 1, False),
])
def test_an_employer_can_be_on_the_european_server(monkeypatch, answers, asked, found):
    def fetch(url):
        request = httpx.Request("GET", url)
        hosts.append(request.url.host)
        httpx.Response(answers[request.url.host], request=request).raise_for_status()
        return {"jobs": [{"id": 1, "title": "Nurse", "content": "&lt;p&gt;Care for patients &amp;amp; families&lt;/p&gt;"}]}

    hosts = []
    monkeypatch.setattr(scanner, "fetch_board", fetch)
    if found:
        job, = scanner.fetch_greenhouse({"token": "example"})
        assert ad_text(job) == ad_text(job) == "Care for patients & families"
    else:
        with pytest.raises(httpx.HTTPStatusError) as failure:
            scanner.fetch_greenhouse({"token": "example"})
        assert failure.value.response.status_code == answers["boards-api.greenhouse.io"]
    assert len(hosts) == asked
