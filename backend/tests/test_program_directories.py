from datetime import date

import pytest

from app.schemas import ScanFilters
from app.services import program_directories as directories, program_scan, programs
from app.services.programs import COMMERCE, QUEENSLAND, Program, Window
from app.services.scanner import CompiledScanFilters

TODAY = date(2026, 12, 18)


def qld_card(slug, status):
    colour = "red" if status == "Closed" else "green"
    return f"""<h3 class="card-title"><a href="{QUEENSLAND}/programs/{slug}">{slug} Graduate Program</a></h3>
        Location: Statewide <div class="card-footer"><ul>
        <li class="tag-item tag-{colour}">{status}</li></ul></div>"""


def commerce_card(when="14 Mar 2027 – 17 Apr 2027"):
    return f"""<li data-testid="program-entry"><a href="/companies/example">Example Australia</a>
        <span>Graduate Program</span><span>Graduate</span><span>{when}</span>
        <span aria-label="States">NSW · QLD</span><span>Marketing, Economics</span></li>"""


def test_state_programs_follow_only_local_pages_and_recheck_saved(monkeypatch):
    first = ('Displaying search results 1 - 1 of 2 <a href="https://untrusted.test/?result_914_result_page=2">2</a>'
             + qld_card("one", "Open"))
    pages = {QUEENSLAND: first, QUEENSLAND + "?result_914_result_page=2": qld_card("two", "Closed")}
    monkeypatch.setattr(programs, "page", pages.__getitem__)
    monkeypatch.setattr(directories, "DIRECTORIES", {QUEENSLAND: "Queensland Government"})
    monkeypatch.setattr(programs, "PAGES", ())
    filters = CompiledScanFilters(ScanFilters(location="Brisbane, Australia"))
    _, candidates, errors, _ = program_scan.collect([], [], filters, {"australian government"}, TODAY)
    assert not errors
    suggestion, = candidates
    assert suggestion["program"] == "two Graduate Program"
    pages[QUEENSLAND + "?result_914_result_page=2"] = qld_card("two", "Open")
    saved = dict(suggestion, id=1, status="Watching")
    updates, _, errors, manual = program_scan.collect([saved], [], None, set(), TODAY)
    assert not errors and not manual and updates == [(saved, Window(True), None)]
    with pytest.raises(ValueError):
        directories.read("https://untrusted.test", TODAY)


@pytest.mark.parametrize("location, matches", [
    ("Brisbane, Australia", True), ("Sydney, Australia", True), ("Australia", True),
    ("Queensland", True), ("Melbourne, Australia", False), ("London, UK", False),
])
def test_state_match(location, matches):
    assert directories.covers("NSW; QLD, Australia", location) is matches


def test_related_technology_requires_explicit_opt_in():
    tech = Program("Example", "Graduate Program", "Australia", "https://example.com", "Technology")
    filters = ScanFilters(roles=["Software engineer"], location="Brisbane, Australia")
    assert program_scan.match_kind(CompiledScanFilters(filters), tech, "") is None
    filters.include_related_titles = True
    assert program_scan.match_kind(CompiledScanFilters(filters), tech, "") == "related"
    filters.roles = ["Nursing"]
    assert program_scan.match_kind(CompiledScanFilters(filters), tech, "Nursing degrees not accepted") is None


def test_forecast_does_not_create_a_date_or_a_tick(monkeypatch):
    markup = commerce_card() + commerce_card("Rolling") + commerce_card("12 Apr 2026 – 14 Apr 2026")
    card, = directories.commerce_cards(markup, TODAY)
    assert card[0].forecast and card[2] == Window(False)
    monkeypatch.setattr(programs, "PAGES", ())
    monkeypatch.setattr(directories, "DIRECTORIES", {COMMERCE: "Commerce Tracker"})
    monkeypatch.setattr(directories, "read", lambda *args: [card])
    jobs = []
    monkeypatch.setattr(program_scan.discovery, "searchtern", lambda: jobs)
    avoided = {"australian government"}
    filters = CompiledScanFilters(ScanFilters(location="Brisbane", roles=["Marketing"]))
    def find():
        return program_scan.collect([], [], filters, avoided, TODAY)[1]
    candidate, = find()
    assert candidate["forecast"] and not candidate["opening"] and not candidate["confirmed_open_date"]
    avoided.add("example")
    assert not find()
    avoided.remove("example")
    row = dict(candidate, id=1, status="Watching", posting_link=None)
    def check():
        return program_scan.collect([row], [], None, set(), TODAY)[0][0]
    assert check()[1] is None
    jobs.append(dict(company="Example", title="2027 Graduate Program EOI", location="Sydney, Australia",
                     url="https://jobs.lever.co/example/123", id="123"))
    assert check()[1] is None
    jobs[0]["title"] = "2027 Graduate Program"
    assert not find()
    monkeypatch.setattr(program_scan.ScanDetails, "load", lambda *_: ({"desc":"Apply today."}, None))
    assert check()[1:] == (Window(True), jobs[0]["url"])
    monkeypatch.setattr(program_scan.ScanDetails, "load", lambda *_: ({"closed": True}, None))
    assert check()[1] is None
    row.update(status="Opened", posting_link=jobs[0]["url"])
    assert check()[1:] == (Window(False), None)
    jobs.clear()
    monkeypatch.setattr(program_scan.ScanDetails, "load", lambda *_: ({"desc": "Apply today."}, None))
    assert check()[1:] == (Window(True), row["posting_link"])
    monkeypatch.setattr(program_scan.ScanDetails, "load", lambda *_: ({}, "Unavailable"))
    updates, _, failures, _ = program_scan.collect([row], [], None, set(), TODAY)
    assert not updates and failures == [row["company"]]
    monkeypatch.setattr(program_scan.ScanDetails, "load", lambda *_: ({"closed": True}, "HTTP 410"))
    assert check()[1:] == (Window(False), None)


@pytest.mark.parametrize("notice", [
    "Sign up now to be notified when Deswik's Graduate Program opens to applicants.",
    "Expression of interest for our 2028 Grad Program are now open!",
    "Apply No matching jobs Connect with us to stay up to date on new openings.",
])
def test_registration_pages_never_imply_live_applications(notice):
    assert programs.application_window(notice, TODAY) == Window(False)



@pytest.mark.parametrize("location, query, broad, matches", [
    ("Sydney, Australia", "Queensland, Australia", True, False),
    ("Brisbane, Australia", "QLD", False, True),
    ("Queensland, Australia", "Brisbane", False, False),
    ("Australia", "Brisbane, Australia", False, False),
    ("NSW; QLD, Australia", "Sydney", True, True),
    ("Brisbane, Australia", "London, UK; Brisbane, Australia", False, True),
    ("London, UK", "Brisbane", True, False),
])
def test_program_scope(location, query, broad, matches):
    filters = CompiledScanFilters(ScanFilters(location=query))
    assert program_scan.location_match(filters, location, broad) is matches


def test_forecasts_can_be_disabled_without_stopping_rechecks(monkeypatch):
    from app.schemas import ProgramFilters
    options = ProgramFilters(include_forecasts=False)
    monkeypatch.setattr(programs, "PAGES", ())
    monkeypatch.setattr(directories, "DIRECTORIES", {COMMERCE: "Commerce Tracker"})
    monkeypatch.setattr(directories, "read", lambda *_: pytest.fail("Unexpected forecast discovery"))
    calls = []
    monkeypatch.setattr(program_scan.discovery, "searchtern", lambda: calls.append(1) or [])
    filters = CompiledScanFilters(ScanFilters(location="Australia", roles=["Marketing"]))
    skipped = {"australian government"}
    assert program_scan.collect([], [], filters, skipped, TODAY, options)[1] == []
    assert not calls
    source, _, _ = next(directories.commerce_cards(commerce_card(), TODAY))
    row = dict(vars(source), id=1, status="Watching", posting_link=None)
    updates, *_ = program_scan.collect([row], [], filters, skipped, TODAY, options)
    assert calls == [1] and updates == [(row, None, None)]


def test_field_expansion_respects_specialisation():
    engineering = Program("Builder", "Graduate Program", "Australia", "https://example.com",
                          "Civil engineering, engineering")
    def match(role, related):
        filters = CompiledScanFilters(ScanFilters(roles=[role], include_related_titles=related))
        return program_scan.match_kind(filters, engineering, "")
    assert match("Software engineer", True) is None
    assert match("Mechanical engineer", False) is None
    assert match("Mechanical engineer", True) == "related"
    assert match("Civil engineer", False) == "direct"
