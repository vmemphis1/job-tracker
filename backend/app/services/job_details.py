"""Read the vacancy itself, excluding navigation, related ads and application forms."""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

from app.services.board_http import fetch_board, job_page_allowed, strip_html, unpack


def detail_url(link: str) -> str | None:
    """Only public job routes. Discard tracking parameters and never follow apply links."""
    try:
        url = urlsplit(link)
        host = url.hostname
        if not host or url.scheme != "https" or url.username is not None or url.port not in (None, 443):
            return None
    except ValueError:
        return None
    path = url.path
    if "\\" in unquote(path) or ".." in unquote(path).split("/"):
        return None
    if host == "smartjobs.qld.gov.au" and path == "/jobtools/jncustomsearch.viewFullSingle":
        if re.fullmatch(r"in_organid=14904&in_jnCounter=\d+", url.query):
            return link
    if host == "apply.workable.com":
        match = re.fullmatch(r"/([\w-]+)/j/([\w-]+)(?:/apply)?/?", path)
        if match:
            path = f"/api/v2/accounts/{match[1]}/jobs/{match[2]}"
    if host in {"amazon.jobs", "www.amazon.jobs"}:
        path = path.removesuffix("/apply").removesuffix("/apply/")
    if host == "jobs.ashbyhq.com":
        path = path.removesuffix("/application")
    if job_page_allowed(host, unquote(path)):
        return f"https://{host}{path}"
    return None


def _postings(data):
    if isinstance(data, list):
        for item in data:
            yield from _postings(item)
    elif isinstance(data, dict):
        kind = data.get("@type")
        if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
            yield data
        for key in ("@graph", "mainEntity"):
            if key in data:
                yield from _postings(data[key])


def _structured_description(page: str) -> str:
    for block in re.findall(r"""<script[^>]*type=["']application/ld\+json["'][^>]*>(.*?)</script>""", page, re.I | re.S):
        try:
            data = unpack(block)
        except ValueError:
            continue
        for job in _postings(data):
            if not isinstance(job.get("description"), str) or not job["description"].strip():
                continue
            parts = [job.get(k) for k in ("description", "qualifications", "experienceRequirements",
                                         "educationRequirements", "eligibilityToWorkRequirement", "responsibilities")]
            text = [strip_html(value) for part in parts
                    for value in (part if isinstance(part, list) else [part]) if isinstance(value, str)]
            salary = job.get("baseSalary")
            if isinstance(salary, dict):
                value = salary.get("value")
                if isinstance(value, dict) and str(value.get("unitText")).upper() in ("YEAR", "ANNUAL"):
                    low, high = value.get("minValue"), value.get("maxValue")
                    if high and salary.get("currency"):
                        amount = f"{low}–{high}" if low and low != high else high
                        text.append(f"Annual salary {salary['currency']} {amount}")
                    elif value.get("value") and salary.get("currency"):
                        text.append(f"Annual salary {salary['currency']} {value['value']}")
            return " ".join(dict.fromkeys(text))
    return ""


class _DescriptionParser(HTMLParser):
    """Collect nested markup only within the site's job description elements."""

    def __init__(self, host: str):
        super().__init__()
        self.host = host
        self.container = None
        self.depth = 0
        self.parts = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self.hidden = True
        if not self.depth:
            attr = dict(attrs)
            classes = (attr.get("class") or "").split()
            if (attr.get("itemprop") == "description" and tag != "meta"
                    or attr.get("id") == "job-content"
                    or "job-description" in classes or "jobdescription" in classes
                    or "iCIMS_JobContent" in classes
                    or self.host.endswith("amazon.jobs") and classes == ["section"]
                    or self.host == "lifeattiktok.com" and attr.get("data-testid") == "marcom-web-rich-text"
                    or self.host in ("jobs.bytedance.com", "joinbytedance.com") and "whitespace-pre-line" in classes):
                self.container = tag
        if tag == self.container:
            self.depth += 1

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self.hidden = False
        if tag == self.container:
            self.depth -= 1
            if not self.depth:
                self.container = None

    def handle_data(self, data):
        if self.depth and not self.hidden:
            self.parts.append(data)


def _rich_text(node: dict) -> str:
    if node.get("nodeType") == "text":
        return node["value"]
    return " ".join(_rich_text(child) for child in node.get("content", []))


def _atlassian(page: str) -> str:
    _, _, body = page.partition('"type":"jobPostingSubheading"')
    paragraphs = []
    for match in re.finditer(r'\{"type":"bodyContent"', body):
        block, _ = json.JSONDecoder().raw_decode(body, match.start())
        document = block["parameters"]["body"]["value"]
        paragraphs.append(_rich_text(document))
    return " ".join(dict.fromkeys(paragraphs))


def _apple(page: str) -> str:
    _, _, payload = page.partition("window.__staticRouterHydrationData = JSON.parse(")
    if not payload:
        return ""
    raw, _ = json.JSONDecoder().raw_decode(payload)
    job = unpack(raw)["loaderData"]["jobDetails"]["jobsData"]
    return " ".join(strip_html(job.get(key)) for key in (
        "jobSummary", "description", "minimumQualifications", "educationAndExperience", "payAndBenefits",
    ))


def page_description(page: str, host: str) -> str:
    text = _structured_description(page)
    if not text and host == "www.atlassian.com":
        text = _atlassian(page)
    if not text and host == "jobs.apple.com":
        text = _apple(page)
    if not text:
        parser = _DescriptionParser(host)
        parser.feed(page)
        text = " ".join(parser.parts)
    return " ".join(text.split())


def fetch_page_description(url: str) -> str:
    host = urlsplit(url).hostname
    if host == "apply.workable.com":
        job = fetch_board(url, timeout=10)
        return " ".join(strip_html(job.get(k)) for k in ("description", "requirements", "benefits")).strip()
    return page_description(fetch_board(url, text=True, timeout=10), host)
