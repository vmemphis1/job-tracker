import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  BellRing,
  Bookmark,
  BookmarkCheck,
  Briefcase,
  CheckCheck,
  Keyboard,
  Loader2,
  MoreHorizontal,
  Pencil,
  Search,
  SearchX,
  SlidersHorizontal,
  Trash2,
  X,
} from "lucide-react";
import { api } from "../api";
import { useApp } from "../app-context";
import { AddCompany } from "../components/AddCompany";
import { LocationInput } from "../components/LocationInput";
import { PostingPane, type PostingChange } from "../components/PostingPane";
import {
  Button,
  Chip,
  EmptyState,
  IconButton,
  Kbd,
  MenuItem,
  Modal,
  Popover,
  SelectButton,
  Spinner,
  StatusPill,
  Toggle,
  cx,
  inputClass,
} from "../components/ui";
import { JOB_TYPE_LABELS, SENIORITY_LABELS, SENIORITY_SHORT, WORKPLACE_LABELS, plural, timeAgo } from "../lib/format";
import { isTyping, useDebounced } from "../lib/hooks";
import {
  DEFAULT_PARAMS,
  type Company,
  type JobType,
  type PostingSummary,
  type SearchParams,
  type Seniority,
  type Workplace,
} from "../types";

const PAGE = 40;

const POSTED_OPTIONS: Array<[number | null, string]> = [
  [null, "Any time"],
  [1, "Past 24 hours"],
  [3, "Past 3 days"],
  [7, "Past week"],
  [14, "Past 2 weeks"],
  [30, "Past month"],
];
const EXPERIENCE_OPTIONS: Array<[number | null, string]> = [
  [null, "Any experience"],
  [1, "Up to 1 year"],
  [2, "Up to 2 years"],
  [3, "Up to 3 years"],
  [5, "Up to 5 years"],
];

function sameParams(a: SearchParams, b: SearchParams): boolean {
  const norm = (p: SearchParams) =>
    JSON.stringify({ ...DEFAULT_PARAMS, ...p, q: p.q.trim(), where: p.where.trim(), sort: undefined });
  return norm(a) === norm(b);
}

function useWide(): boolean {
  const query = "(min-width: 1024px)";
  const [wide, setWide] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const mq = window.matchMedia(query);
    const on = () => setWide(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return wide;
}

export function SearchPage() {
  const { search, setSearch, summary, dataVersion, notify, refreshSummary } = useApp();
  const params = search.params;
  const wide = useWide();

  // Text boxes are drafts; they apply after a short pause in typing, or on Enter.
  const [q, setQ] = useState(params.q);
  const [where, setWhere] = useState(params.where);
  useEffect(() => setQ(params.q), [params.q]);
  useEffect(() => setWhere(params.where), [params.where]);
  const dq = useDebounced(q, 350);
  const dWhere = useDebounced(where, 500);

  const update = useCallback(
    (patch: Partial<SearchParams>) => setSearch((prev) => ({ ...prev, params: { ...prev.params, ...patch } })),
    [setSearch]
  );
  useEffect(() => {
    if (dq !== params.q) update({ q: dq });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dq]);
  useEffect(() => {
    if (dWhere !== params.where) update({ where: dWhere });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dWhere]);
  const submitText = () => update({ q, where });

  const [items, setItems] = useState<PostingSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [showDetailMobile, setShowDetailMobile] = useState(false);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [showHelp, setShowHelp] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const qInput = useRef<HTMLInputElement>(null);
  const paramsKey = JSON.stringify(params);

  useEffect(() => {
    api.companies().then(setCompanies).catch(() => {});
  }, [dataVersion, summary?.companies.total]);

  // Load the first page whenever the search changes or new data arrives.
  useEffect(() => {
    const ctrl = new AbortController();
    setLoading(true);
    api
      .search(params, 0, PAGE, ctrl.signal)
      .then((res) => {
        setItems(res.items);
        setTotal(res.total);
        setLoading(false);
        setSelectedId((cur) => (cur !== null && res.items.some((i) => i.id === cur) ? cur : res.items[0]?.id ?? null));
        listRef.current?.scrollTo({ top: 0 });
      })
      .catch((e) => {
        if (e.name !== "AbortError") setLoading(false);
      });
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [paramsKey, dataVersion]);

  // Refresh quietly when a sync brings in jobs for the first time.
  const openJobs = summary?.open_jobs ?? 0;
  const hadJobs = useRef(openJobs > 0);
  useEffect(() => {
    if (!hadJobs.current && openJobs > 0) {
      hadJobs.current = true;
      api.search(params, 0, PAGE).then((res) => {
        setItems(res.items);
        setTotal(res.total);
        setSelectedId((cur) => cur ?? res.items[0]?.id ?? null);
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openJobs]);

  const hasMore = items.length < total;
  const loadMore = useCallback(async () => {
    if (loadingMore || !hasMore) return;
    setLoadingMore(true);
    try {
      const res = await api.search(params, items.length, PAGE);
      setItems((prev) => [...prev, ...res.items.filter((i) => !prev.some((p) => p.id === i.id))]);
      setTotal(res.total);
    } finally {
      setLoadingMore(false);
    }
  }, [loadingMore, hasMore, params, items.length]);

  const sentinel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = sentinel.current;
    if (!el) return;
    const io = new IntersectionObserver((entries) => entries[0].isIntersecting && loadMore(), { root: listRef.current, rootMargin: "400px" });
    io.observe(el);
    return () => io.disconnect();
  }, [loadMore]);

  const patchItem = useCallback((change: PostingChange) => {
    setItems((prev) => prev.map((i) => (i.id === change.id ? { ...i, ...change } : i)));
  }, []);

  const select = useCallback(
    (id: number) => {
      setSelectedId(id);
      setShowDetailMobile(true);
      const item = items.find((i) => i.id === id);
      if (item && !item.viewed_at) {
        patchItem({ id, viewed_at: new Date().toISOString(), is_new: false });
        api.markSeen(id).catch(() => {});
      }
      document.getElementById(`posting-${id}`)?.scrollIntoView({ block: "nearest" });
    },
    [items, patchItem]
  );

  const onHidden = useCallback(
    (id: number) => {
      if (params.show_hidden) return;
      const idx = items.findIndex((i) => i.id === id);
      const next = items[idx + 1] ?? items[idx - 1];
      setItems((prev) => prev.filter((i) => i.id !== id));
      setTotal((t) => Math.max(0, t - 1));
      if (next) select(next.id);
      else setSelectedId(null);
    },
    [items, params.show_hidden, select]
  );

  // j/k to move through results, / to search.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && isTyping(e)) {
        (e.target as HTMLElement).blur();
        return;
      }
      if (isTyping(e) || e.metaKey || e.ctrlKey || e.altKey) return;
      const idx = items.findIndex((i) => i.id === selectedId);
      if (e.key === "j" || e.key === "ArrowDown") {
        const next = items[Math.min(idx + 1, items.length - 1)];
        if (next) select(next.id);
        if (idx >= items.length - 5) loadMore();
      } else if (e.key === "k" || e.key === "ArrowUp") {
        const prev = items[Math.max(idx - 1, 0)];
        if (prev) select(prev.id);
      } else if (e.key === "/") {
        qInput.current?.focus();
        qInput.current?.select();
      } else if (e.key === "?") {
        setShowHelp(true);
      } else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [items, selectedId, select, loadMore]);

  const filtersActive =
    params.posted_days !== null ||
    params.seniority.length + params.workplace.length + params.job_type.length + params.company_ids.length > 0 ||
    params.max_years !== null ||
    params.pay_listed ||
    params.in_description ||
    params.only_unseen ||
    params.hide_tracked ||
    params.show_hidden;
  const clearAll = () => {
    setSearch({ params: { ...DEFAULT_PARAMS, sort: params.sort }, savedId: null });
    setQ("");
    setWhere("");
  };

  const noCompanies = summary !== null && summary.companies.total === 0;
  const firstSync = summary !== null && summary.sync.running && summary.open_jobs === 0;

  if (noCompanies) return <Onboarding />;

  return (
    <div className="flex h-full flex-col">
      {/* Search bar */}
      <div className="border-b border-slate-200 bg-white px-4 pb-3 pt-4 lg:px-6">
        <form
          className="flex flex-col gap-2 sm:flex-row"
          onSubmit={(e) => {
            e.preventDefault();
            submitText();
          }}
        >
          <div className="relative flex-[1.4]">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              ref={qInput}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder='Job title, company or keywords (try "data engineer" -senior)'
              aria-label="What"
              className="h-11 w-full rounded-xl border-0 bg-white pl-9 pr-9 text-[15px] text-slate-900 ring-1 ring-inset ring-slate-200 placeholder:text-slate-400 focus:ring-2 focus:ring-inset focus:ring-indigo-500 focus:outline-none"
            />
            {q && (
              <button type="button" onClick={() => { setQ(""); update({ q: "" }); }} className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1 text-slate-400 hover:text-slate-700" aria-label="Clear keywords">
                <X className="h-4 w-4" />
              </button>
            )}
          </div>
          <LocationInput className="flex-1" value={where} onChange={setWhere} onSubmit={(w) => update({ q, where: w })} />
          <Button type="submit" variant="primary" className="h-11 px-5">
            Search
          </Button>
        </form>
        <FilterBar params={params} update={update} companies={companies} filtersActive={filtersActive} onClear={clearAll} />
      </div>

      <div className="flex min-h-0 flex-1">
        {/* Results */}
        <div className={cx("flex min-h-0 w-full flex-col border-r border-slate-200 bg-white lg:w-[420px] xl:w-[460px] lg:shrink-0")}>
          <ResultsHeader total={total} loading={loading} params={params} update={update} onHelp={() => setShowHelp(true)} onMarkedAll={(n) => {
            setItems((prev) => prev.map((i) => ({ ...i, viewed_at: i.viewed_at ?? new Date().toISOString(), is_new: false })));
            notify(`Marked ${plural(n, "job")} as read`);
            refreshSummary();
          }} />
          <div ref={listRef} className="min-h-0 flex-1 overflow-y-auto">
            {loading && items.length === 0 ? (
              <div className="flex justify-center py-16">
                <Spinner />
              </div>
            ) : items.length === 0 ? (
              firstSync ? (
                <EmptyState icon={<Loader2 className="h-5 w-5 animate-spin" />} title="Fetching jobs…">
                  Checking the job boards of the companies you follow. This usually takes a few seconds.
                </EmptyState>
              ) : (
                <EmptyState icon={<SearchX className="h-5 w-5" />} title="No jobs match">
                  {filtersActive || params.q || params.where ? (
                    <>
                      Try fewer keywords or filters.{" "}
                      <button className="font-medium text-indigo-600 hover:underline" onClick={clearAll}>
                        Clear search
                      </button>
                    </>
                  ) : (
                    "There are no open jobs at the companies you follow right now."
                  )}
                </EmptyState>
              )
            ) : (
              <ul className={cx("divide-y divide-slate-100", loading && "opacity-60")}>
                {items.map((item) => (
                  <PostingRow key={item.id} item={item} selected={item.id === selectedId} onSelect={() => select(item.id)} />
                ))}
              </ul>
            )}
            <div ref={sentinel} className="h-px" />
            {loadingMore && (
              <div className="flex justify-center py-4">
                <Spinner className="h-4 w-4" />
              </div>
            )}
          </div>
        </div>

        {/* Detail */}
        {wide ? (
          <div className="min-w-0 flex-1">
            {selectedId !== null ? (
              <PostingPane postingId={selectedId} onChange={patchItem} onHidden={onHidden} shortcuts />
            ) : (
              !loading && items.length > 0 && <EmptyState icon={<Briefcase className="h-5 w-5" />} title="Pick a job to see the details" />
            )}
          </div>
        ) : (
          selectedId !== null &&
          showDetailMobile && (
            <div className="fixed inset-0 z-30 bg-white">
              <PostingPane postingId={selectedId} onChange={patchItem} onHidden={onHidden} onClose={() => setShowDetailMobile(false)} />
            </div>
          )
        )}
      </div>
      <ShortcutHelp open={showHelp} onClose={() => setShowHelp(false)} />
    </div>
  );
}

function PostingRow({ item, selected, onSelect }: { item: PostingSummary; selected: boolean; onSelect: () => void }) {
  const unread = !item.viewed_at;
  const posted = item.posted_at || item.first_seen_at;
  return (
    <li id={`posting-${item.id}`}>
      <button
        onClick={onSelect}
        className={cx(
          "relative block w-full px-4 py-3.5 text-left transition-colors lg:px-5",
          selected ? "bg-indigo-50/70" : "hover:bg-slate-50",
          item.hidden && "opacity-50"
        )}
      >
        {selected && <span className="absolute inset-y-0 left-0 w-0.5 bg-indigo-600" />}
        <div className="flex items-start gap-3">
          <div className="min-w-0 flex-1">
            <div className="flex items-start gap-2">
              <h3 className={cx("line-clamp-2 text-[15px] leading-snug", unread ? "font-semibold text-slate-900" : "font-medium text-slate-600")}>
                {item.title}
              </h3>
            </div>
            <div className="mt-0.5 truncate text-sm text-slate-600">{item.company}</div>
            {item.location && <div className="truncate text-sm text-slate-500">{item.location}</div>}
            <div className="mt-2 flex flex-wrap items-center gap-1.5">
              {item.is_new && <Chip tone="indigo">New</Chip>}
              {item.workplace !== "onsite" && <Chip tone="green">{WORKPLACE_LABELS[item.workplace]}</Chip>}
              {item.employment_type !== "full_time" && <Chip>{JOB_TYPE_LABELS[item.employment_type]}</Chip>}
              {(item.seniority === "intern" || item.seniority === "entry") && <Chip>{SENIORITY_SHORT[item.seniority]}</Chip>}
              {item.salary && <Chip tone="amber">{item.salary}</Chip>}
              {item.years_required ? <Chip title="Years of experience asked for">{item.years_required}+ yrs</Chip> : null}
              {item.hidden && <Chip>Hidden</Chip>}
            </div>
          </div>
          <div className="flex shrink-0 flex-col items-end gap-2">
            {item.application_status ? (
              item.application_status === "saved" ? (
                <BookmarkCheck className="h-4 w-4 text-indigo-600" aria-label="Saved" />
              ) : (
                <StatusPill status={item.application_status} />
              )
            ) : null}
            <span className="whitespace-nowrap text-xs text-slate-400">{timeAgo(posted)}</span>
          </div>
        </div>
      </button>
    </li>
  );
}

function FilterBar({
  params,
  update,
  companies,
  filtersActive,
  onClear,
}: {
  params: SearchParams;
  update: (p: Partial<SearchParams>) => void;
  companies: Company[];
  filtersActive: boolean;
  onClear: () => void;
}) {
  const toggle = <T,>(list: T[], v: T) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  const multiLabel = (base: string, values: string[]) => (values.length === 0 ? base : values.length === 1 ? values[0] : `${base} · ${values.length}`);
  const moreCount = [params.pay_listed, params.in_description, params.only_unseen, params.hide_tracked, params.show_hidden].filter(Boolean).length;

  return (
    <div className="mt-3 flex flex-wrap items-center gap-2">
      <Popover trigger={(open, t) => (
        <SelectButton open={open} onClick={t} active={params.posted_days !== null}>
          {POSTED_OPTIONS.find(([v]) => v === params.posted_days)?.[1] === "Any time" ? "Date posted" : POSTED_OPTIONS.find(([v]) => v === params.posted_days)?.[1]}
        </SelectButton>
      )}>
        {(close) => POSTED_OPTIONS.map(([v, label]) => (
          <MenuItem key={label} checked={params.posted_days === v} onClick={() => { update({ posted_days: v }); close(); }}>{label}</MenuItem>
        ))}
      </Popover>

      <Popover trigger={(open, t) => (
        <SelectButton open={open} onClick={t} active={params.seniority.length > 0}>
          {multiLabel("Level", params.seniority.map((s) => SENIORITY_SHORT[s]))}
        </SelectButton>
      )}>
        {() => (Object.keys(SENIORITY_LABELS) as Seniority[]).map((s) => (
          <MenuItem key={s} checked={params.seniority.includes(s)} onClick={() => update({ seniority: toggle(params.seniority, s) })}>{SENIORITY_LABELS[s]}</MenuItem>
        ))}
      </Popover>

      <Popover trigger={(open, t) => (
        <SelectButton open={open} onClick={t} active={params.workplace.length > 0}>
          {multiLabel("Remote / on-site", params.workplace.map((w) => WORKPLACE_LABELS[w]))}
        </SelectButton>
      )}>
        {() => (Object.keys(WORKPLACE_LABELS) as Workplace[]).map((w) => (
          <MenuItem key={w} checked={params.workplace.includes(w)} onClick={() => update({ workplace: toggle(params.workplace, w) })}>{WORKPLACE_LABELS[w]}</MenuItem>
        ))}
      </Popover>

      <Popover trigger={(open, t) => (
        <SelectButton open={open} onClick={t} active={params.job_type.length > 0}>
          {multiLabel("Job type", params.job_type.map((j) => JOB_TYPE_LABELS[j]))}
        </SelectButton>
      )}>
        {() => (Object.keys(JOB_TYPE_LABELS) as JobType[]).map((j) => (
          <MenuItem key={j} checked={params.job_type.includes(j)} onClick={() => update({ job_type: toggle(params.job_type, j) })}>{JOB_TYPE_LABELS[j]}</MenuItem>
        ))}
      </Popover>

      <Popover trigger={(open, t) => (
        <SelectButton open={open} onClick={t} active={params.max_years !== null}>
          {params.max_years === null ? "Experience" : `≤ ${params.max_years} yr${params.max_years === 1 ? "" : "s"} asked`}
        </SelectButton>
      )}>
        {(close) => (
          <>
            {EXPERIENCE_OPTIONS.map(([v, label]) => (
              <MenuItem key={label} checked={params.max_years === v} onClick={() => { update({ max_years: v }); close(); }}>{label}</MenuItem>
            ))}
            <p className="px-2.5 pb-1 pt-2 text-xs text-slate-400">Based on the years the description asks for. Jobs that don't say are kept.</p>
          </>
        )}
      </Popover>

      {companies.length > 1 && (
        <CompanyFilter companies={companies} selected={params.company_ids} onChange={(ids) => update({ company_ids: ids })} />
      )}

      <Popover align="left" trigger={(open, t) => (
        <SelectButton open={open} onClick={t} active={moreCount > 0}>
          <SlidersHorizontal className="h-3.5 w-3.5" /> {moreCount > 0 ? `More · ${moreCount}` : "More"}
        </SelectButton>
      )} className="w-72 p-3">
        {() => (
          <div className="space-y-3">
            <Toggle checked={params.in_description} onChange={(v) => update({ in_description: v })} label="Search descriptions too" description="Match keywords anywhere in the job ad, not just the title." />
            <Toggle checked={params.pay_listed} onChange={(v) => update({ pay_listed: v })} label="Pay is listed" />
            <Toggle checked={params.only_unseen} onChange={(v) => update({ only_unseen: v })} label="Only jobs I haven't opened" />
            <Toggle checked={params.hide_tracked} onChange={(v) => update({ hide_tracked: v })} label="Hide jobs in my tracker" />
            <Toggle checked={params.show_hidden} onChange={(v) => update({ show_hidden: v })} label="Show hidden jobs" />
          </div>
        )}
      </Popover>

      {filtersActive && (
        <button onClick={onClear} className="ml-1 text-sm font-medium text-slate-500 hover:text-slate-900">
          Clear all
        </button>
      )}
    </div>
  );
}

function CompanyFilter({ companies, selected, onChange }: { companies: Company[]; selected: number[]; onChange: (ids: number[]) => void }) {
  const [filter, setFilter] = useState("");
  const names = selected.map((id) => companies.find((c) => c.id === id)?.name).filter(Boolean) as string[];
  const shown = companies.filter((c) => c.enabled && c.name.toLowerCase().includes(filter.toLowerCase()));
  return (
    <Popover trigger={(open, t) => (
      <SelectButton open={open} onClick={t} active={selected.length > 0}>
        {names.length === 0 ? "Company" : names.length === 1 ? names[0] : `Company · ${names.length}`}
      </SelectButton>
    )} className="w-64">
      {() => (
        <>
          <input autoFocus value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Find a company" className={cx(inputClass, "mb-1.5 py-1.5")} />
          <div className="max-h-64 overflow-y-auto">
            {shown.map((c) => (
              <MenuItem key={c.id} checked={selected.includes(c.id)} onClick={() => onChange(selected.includes(c.id) ? selected.filter((x) => x !== c.id) : [...selected, c.id])}>
                <span className="flex justify-between gap-2">
                  <span className="truncate">{c.name}</span>
                  <span className="text-xs text-slate-400">{c.open_jobs}</span>
                </span>
              </MenuItem>
            ))}
          </div>
          {selected.length > 0 && (
            <button onClick={() => onChange([])} className="mt-1 w-full rounded-lg px-2.5 py-1.5 text-left text-sm text-slate-500 hover:bg-slate-100">
              Any company
            </button>
          )}
        </>
      )}
    </Popover>
  );
}

function ResultsHeader({
  total,
  loading,
  params,
  update,
  onHelp,
  onMarkedAll,
}: {
  total: number;
  loading: boolean;
  params: SearchParams;
  update: (p: Partial<SearchParams>) => void;
  onHelp: () => void;
  onMarkedAll: (n: number) => void;
}) {
  return (
    <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-4 py-2 lg:px-5">
      <div className="flex items-center gap-2 text-sm text-slate-600">
        <span className="font-medium text-slate-900">{loading ? "…" : plural(total, "job")}</span>
        <SaveSearchButton />
      </div>
      <div className="flex items-center gap-1">
        <select
          value={params.sort}
          onChange={(e) => update({ sort: e.target.value as SearchParams["sort"] })}
          className="h-8 rounded-lg border-0 bg-transparent py-0 pl-2 pr-7 text-sm text-slate-600 hover:bg-slate-50 focus:ring-2 focus:ring-indigo-500"
          aria-label="Sort"
        >
          <option value="relevance">{params.q.trim() ? "Most relevant" : "Newest first"}</option>
          <option value="newest">Newest first</option>
        </select>
        <Popover align="right" trigger={(_, t) => (
          <IconButton label="More" onClick={t}>
            <MoreHorizontal className="h-4 w-4" />
          </IconButton>
        )}>
          {(close) => (
            <>
              <MenuItem icon={<CheckCheck className="h-4 w-4" />} onClick={async () => {
                close();
                const res = await api.markAllSeen(params);
                onMarkedAll(res.updated);
              }}>
                Mark all as read
              </MenuItem>
              <MenuItem icon={<Keyboard className="h-4 w-4" />} onClick={() => { close(); onHelp(); }}>
                Keyboard shortcuts
              </MenuItem>
            </>
          )}
        </Popover>
      </div>
    </div>
  );
}

function suggestName(p: SearchParams): string {
  const parts = [p.q.replace(/-\S+|"/g, "").trim(), p.where.trim()].filter(Boolean);
  return parts.join(" in ") || "My search";
}

function SaveSearchButton() {
  const { search, setSearch, summary, refreshSummary, notify } = useApp();
  const [modal, setModal] = useState<"create" | "rename" | null>(null);
  const [name, setName] = useState("");
  const saved = summary?.saved_searches.find((s) => s.id === search.savedId) || null;
  const modified = saved ? !sameParams(saved.params, search.params) : false;

  useEffect(() => {
    // The saved search was deleted elsewhere.
    if (search.savedId !== null && summary && !saved) setSearch((s) => ({ ...s, savedId: null }));
  }, [search.savedId, summary, saved, setSearch]);

  const create = async () => {
    const s = await api.createSearch(name.trim() || suggestName(search.params), search.params);
    setSearch((prev) => ({ ...prev, savedId: s.id }));
    setModal(null);
    await refreshSummary();
    notify(`Saved "${s.name}". New matches will show in the sidebar.`);
  };

  return (
    <>
      {!saved ? (
        <button
          onClick={() => {
            setName(suggestName(search.params));
            setModal("create");
          }}
          className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-sm font-medium text-indigo-600 hover:bg-indigo-50"
          title="Save this search and get a count of new matches"
        >
          <BellRing className="h-3.5 w-3.5" /> Save search
        </button>
      ) : (
        <Popover trigger={(_, t) => (
          <button onClick={t} className="inline-flex max-w-[180px] items-center gap-1 rounded-md px-1.5 py-0.5 text-sm font-medium text-indigo-700 hover:bg-indigo-50">
            <Bookmark className="h-3.5 w-3.5 shrink-0" />
            <span className="truncate">{saved.name}</span>
            {modified && <span className="text-xs font-normal text-slate-400">(edited)</span>}
          </button>
        )}>
          {(close) => (
            <>
              {modified && (
                <MenuItem icon={<CheckCheck className="h-4 w-4" />} onClick={async () => {
                  close();
                  await api.updateSearch(saved.id, { params: search.params });
                  await refreshSummary();
                  notify(`Updated "${saved.name}"`);
                }}>
                  Update with current filters
                </MenuItem>
              )}
              {modified && (
                <MenuItem icon={<BellRing className="h-4 w-4" />} onClick={() => { close(); setName(suggestName(search.params)); setModal("create"); }}>
                  Save as a new search
                </MenuItem>
              )}
              <MenuItem icon={<Pencil className="h-4 w-4" />} onClick={() => { close(); setName(saved.name); setModal("rename"); }}>
                Rename
              </MenuItem>
              <MenuItem danger icon={<Trash2 className="h-4 w-4" />} onClick={async () => {
                close();
                await api.deleteSearch(saved.id);
                setSearch((prev) => ({ ...prev, savedId: null }));
                await refreshSummary();
                notify(`Deleted "${saved.name}"`);
              }}>
                Delete saved search
              </MenuItem>
            </>
          )}
        </Popover>
      )}
      <Modal
        open={modal !== null}
        onClose={() => setModal(null)}
        title={modal === "rename" ? "Rename saved search" : "Save this search"}
        footer={
          <>
            <Button onClick={() => setModal(null)}>Cancel</Button>
            <Button
              variant="primary"
              onClick={async () => {
                if (modal === "rename" && saved) {
                  await api.updateSearch(saved.id, { name: name.trim() || saved.name });
                  await refreshSummary();
                  setModal(null);
                } else await create();
              }}
            >
              Save
            </Button>
          </>
        }
      >
        <form onSubmit={(e) => { e.preventDefault(); (modal === "rename" && saved ? api.updateSearch(saved.id, { name }).then(() => { refreshSummary(); setModal(null); }) : create()); }}>
          <label className="block text-xs font-medium text-slate-600">Name</label>
          <input autoFocus value={name} onChange={(e) => setName(e.target.value)} className={cx(inputClass, "mt-1")} />
          {modal === "create" && (
            <p className="mt-2 text-xs text-slate-500">Saved searches appear in the sidebar with a count of new matching jobs found since you last opened them.</p>
          )}
        </form>
      </Modal>
    </>
  );
}

function ShortcutHelp({ open, onClose }: { open: boolean; onClose: () => void }) {
  const rows: Array<[string[], string]> = [
    [["j", "↓"], "Next job"],
    [["k", "↑"], "Previous job"],
    [["s"], "Save / unsave"],
    [["a"], "Mark as applied"],
    [["h"], "Hide (never show again)"],
    [["o"], "Open the job ad"],
    [["/"], "Search"],
    [["Esc"], "Leave the search box"],
  ];
  return (
    <Modal open={open} onClose={onClose} title="Keyboard shortcuts" width="max-w-sm">
      <dl className="space-y-2">
        {rows.map(([keys, label]) => (
          <div key={label} className="flex items-center justify-between text-sm">
            <dt className="text-slate-600">{label}</dt>
            <dd className="flex gap-1">
              {keys.map((k) => (
                <Kbd key={k}>{k}</Kbd>
              ))}
            </dd>
          </div>
        ))}
      </dl>
    </Modal>
  );
}

function Onboarding() {
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-2xl px-6 py-16">
        <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-600 text-white">
          <Search className="h-5 w-5" />
        </div>
        <h1 className="mt-5 text-2xl font-semibold tracking-tight text-slate-900">Start by following some companies</h1>
        <p className="mt-2 text-[15px] leading-relaxed text-slate-600">
          Job Tracker reads job ads straight from company career sites that use Greenhouse, Lever, Ashby or SmartRecruiters
          (most tech companies and many others). Paste a careers link or type a company name. Their jobs become searchable here,
          and new ones are picked up automatically.
        </p>
        <div className="mt-6 rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200">
          <AddCompany autoFocus />
        </div>
        <p className="mt-4 text-sm text-slate-500">
          Found a job somewhere else, like Seek or LinkedIn? Add it straight to your <a href="#/tracker" className="font-medium text-indigo-600 hover:underline">tracker</a>.
        </p>
      </div>
    </div>
  );
}
