"""Builds the job search query from the search box and filters.

Keywords use SQLite full-text search with stemming, so "engineer" also finds "engineering".
Supported syntax: plain words (all must match), "quoted phrases", OR between words, word* prefixes and
-word to exclude titles containing a word.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from app.schemas import PostingSummary, SearchParams
from app.services.locations import is_remote_term, location_pattern, split_where

NEW_WINDOW_DAYS = 14
_TOKEN = re.compile(r'(-?)"([^"]*)"|(\S+)')
_WORDISH = re.compile(r"\w", re.UNICODE)

# Column weights for ranking: title, company, location, department, description.
_BM25 = "bm25(postings_fts, 10.0, 4.0, 0.5, 2.0, 0.4)"

SUMMARY_COLUMNS = """
    p.id, p.key, p.source, p.company_id, p.company, p.title, p.location, p.department, p.url,
    p.posted_at, p.first_seen_at, p.closed_at, p.viewed_at, p.seniority, p.workplace,
    p.employment_type, p.salary, p.years_required,
    (h.key IS NOT NULL) AS hidden,
    (p.baseline = 0 AND p.viewed_at IS NULL AND p.first_seen_at >= :new_cutoff) AS is_new,
    a.status AS application_status
"""


@dataclass
class ParsedQuery:
    fts: str = ""
    excluded: list[str] = field(default_factory=list)


def _fts_phrase(term: str) -> str | None:
    prefix = term.endswith("*")
    core = term.rstrip("*").strip()
    if not _WORDISH.search(core):
        return None
    phrase = '"' + core.replace('"', '""') + '"'
    return phrase + ("*" if prefix else "")


def parse_query(q: str) -> ParsedQuery:
    """Turns what the user typed into an FTS5 expression plus title exclusions."""
    groups: list[list[str]] = []
    excluded: list[str] = []
    join_next = False
    for m in _TOKEN.finditer(q or ""):
        if m.group(2) is not None:
            negative, term = m.group(1) == "-", m.group(2).strip()
        else:
            tok = m.group(3)
            negative = tok.startswith("-") and len(tok) > 1
            term = tok[1:] if negative else tok
        if not term:
            continue
        if negative:
            excluded.append(term)
            continue
        if term.upper() == "OR" and m.group(2) is None:
            join_next = bool(groups)
            continue
        phrase = _fts_phrase(term)
        if not phrase:
            continue
        if join_next and groups:
            groups[-1].append(phrase)
        else:
            groups.append([phrase])
        join_next = False
    parts = [g[0] if len(g) == 1 else "(" + " OR ".join(g) + ")" for g in groups]
    return ParsedQuery(fts=" AND ".join(parts), excluded=excluded)


def _exclusion_pattern(term: str) -> str:
    if term.endswith("*"):
        return r"\b" + re.escape(term.rstrip("*")) + r"\w*"
    return r"\b" + re.escape(term) + r"\b"


def _iso_days_ago(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).replace(microsecond=0).isoformat()


@dataclass
class BuiltQuery:
    from_sql: str
    where: list[str]
    args: dict[str, Any]
    rank: str | None


def build(params: SearchParams, extra_where: list[str] | None = None) -> BuiltQuery:
    args: dict[str, Any] = {"new_cutoff": _iso_days_ago(NEW_WINDOW_DAYS)}
    where = [
        "p.closed_at IS NULL",
        "p.source != 'manual'",
        "c.enabled = 1",
    ]
    parsed = parse_query(params.q)
    rank = None
    if parsed.fts:
        expr = parsed.fts if params.in_description else "{title company} : (" + parsed.fts + ")"
        args["fts"] = expr
        from_sql = "postings_fts JOIN postings p ON p.id = postings_fts.rowid"
        where.append("postings_fts MATCH :fts")
        rank = _BM25
    else:
        from_sql = "postings p"
    from_sql += (
        " JOIN companies c ON c.id = p.company_id"
        " LEFT JOIN applications a ON a.posting_id = p.id"
        " LEFT JOIN hidden h ON h.key = p.key"
    )

    for i, term in enumerate(parsed.excluded):
        args[f"ex{i}"] = _exclusion_pattern(term)
        where.append(f"NOT re_match(:ex{i}, p.title)")

    terms = split_where(params.where)
    if terms:
        loc_terms = [t for t in terms if not is_remote_term(t)]
        clauses = []
        if loc_terms:
            args["loc"] = "|".join(f"(?:{location_pattern(t)})" for t in loc_terms)
            clauses.append("re_match(:loc, p.location)")
        if len(loc_terms) != len(terms):
            clauses.append("p.workplace = 'remote'")
        where.append("(" + " OR ".join(clauses) + ")")

    def in_list(column: str, values: list[Any], name: str) -> None:
        if not values:
            return
        names = []
        for i, v in enumerate(values):
            args[f"{name}{i}"] = v
            names.append(f":{name}{i}")
        where.append(f"{column} IN ({', '.join(names)})")

    in_list("p.seniority", list(params.seniority), "sen")
    in_list("p.workplace", list(params.workplace), "wp")
    in_list("p.employment_type", list(params.job_type), "jt")
    in_list("p.company_id", list(params.company_ids), "co")

    if params.posted_days:
        args["posted_cutoff"] = _iso_days_ago(params.posted_days)
        where.append("COALESCE(p.posted_at, p.first_seen_at) >= :posted_cutoff")
    if params.max_years is not None:
        args["max_years"] = params.max_years
        where.append("(p.years_required IS NULL OR p.years_required <= :max_years)")
    if params.pay_listed:
        where.append("p.salary != ''")
    if params.only_unseen:
        where.append("p.viewed_at IS NULL")
    if params.hide_tracked:
        where.append("a.id IS NULL")
    if not params.show_hidden:
        where.append("h.key IS NULL")
    where.extend(extra_where or [])
    return BuiltQuery(from_sql=from_sql, where=where, args=args, rank=rank)


def search(conn: sqlite3.Connection, params: SearchParams, offset: int, limit: int) -> tuple[int, list[PostingSummary]]:
    built = build(params)
    where_sql = " AND ".join(built.where)
    total = conn.execute(f"SELECT COUNT(*) FROM {built.from_sql} WHERE {where_sql}", built.args).fetchone()[0]

    newest = "COALESCE(p.posted_at, p.first_seen_at) DESC, p.id DESC"
    order = f"{built.rank}, {newest}" if built.rank and params.sort == "relevance" else newest
    rows = conn.execute(
        f"SELECT {SUMMARY_COLUMNS} FROM {built.from_sql} WHERE {where_sql} ORDER BY {order} LIMIT :limit OFFSET :offset",
        {**built.args, "limit": limit, "offset": offset},
    ).fetchall()
    return total, [row_to_summary(r) for r in rows]


def count_new_since(conn: sqlite3.Connection, params: SearchParams, since: str) -> int:
    """How many unseen postings matching a saved search appeared after `since`."""
    base = params.model_copy(update={"show_hidden": False, "only_unseen": False})
    built = build(base, ["p.baseline = 0", "p.viewed_at IS NULL", "p.first_seen_at > :since"])
    built.args["since"] = since
    return conn.execute(
        f"SELECT COUNT(*) FROM {built.from_sql} WHERE {' AND '.join(built.where)}", built.args
    ).fetchone()[0]


def row_to_summary(row: sqlite3.Row) -> PostingSummary:
    d = dict(row)
    d["hidden"] = bool(d.get("hidden"))
    d["is_new"] = bool(d.get("is_new"))
    return PostingSummary(**d)


def summary_select(extra_from: str = "") -> str:
    """SELECT for one posting's summary outside a search (joins applications and hidden)."""
    return (
        f"SELECT {SUMMARY_COLUMNS} FROM postings p "
        "LEFT JOIN applications a ON a.posting_id = p.id "
        f"LEFT JOIN hidden h ON h.key = p.key {extra_from}"
    )


def new_cutoff() -> str:
    return _iso_days_ago(NEW_WINDOW_DAYS)
