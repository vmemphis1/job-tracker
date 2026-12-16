import React, { useCallback, useEffect, useMemo, useState } from "react";
import { AlarmClock, CalendarClock, Columns3, KanbanSquare, List, MapPin, Plus, Search } from "lucide-react";
import { api } from "../api";
import { useApp } from "../app-context";
import { AddJobModal } from "../components/AddJobModal";
import { PostingPane, type PostingChange } from "../components/PostingPane";
import { Button, Chip, EmptyState, Spinner, Toggle, cx, inputClass } from "../components/ui";
import { STATUS_LABELS, STATUS_STYLES, daysUntil, formatDate, relativeDay, timeAgo } from "../lib/format";
import { usePersistentState } from "../lib/hooks";
import type { AppStatus, TrackerItem } from "../types";

const BOARD_COLUMNS: AppStatus[] = ["saved", "applied", "interviewing", "offer", "rejected"];
const ACTIVE: AppStatus[] = ["saved", "applied", "interviewing", "offer"];

export function TrackerPage() {
  const { dataVersion, refreshSummary, notify } = useApp();
  const [items, setItems] = useState<TrackerItem[] | null>(null);
  const [view, setView] = usePersistentState<"board" | "list">("tracker-view", "board");
  const [showArchived, setShowArchived] = usePersistentState("tracker-archived", false);
  const [filter, setFilter] = useState("");
  const [openId, setOpenId] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);

  const load = useCallback(() => api.tracker().then(setItems), []);
  useEffect(() => {
    load();
  }, [load, dataVersion]);

  const visible = useMemo(() => {
    const f = filter.trim().toLowerCase();
    return (items || []).filter(
      (i) =>
        (showArchived || i.status !== "archived") &&
        (!f || `${i.posting.title} ${i.posting.company} ${i.posting.location} ${i.notes} ${i.next_step}`.toLowerCase().includes(f))
    );
  }, [items, filter, showArchived]);

  const upNext = useMemo(() => {
    return (items || [])
      .filter((i) => ACTIVE.includes(i.status))
      .map((i) => {
        const follow = daysUntil(i.follow_up_on);
        const closes = i.status === "saved" ? daysUntil(i.closes_on) : null;
        const soonest = Math.min(follow ?? 99, closes !== null && closes >= 0 ? closes : 99);
        return { item: i, follow, closes, soonest };
      })
      .filter((x) => x.soonest <= 7)
      .sort((a, b) => a.soonest - b.soonest);
  }, [items]);

  const moveTo = async (item: TrackerItem, status: AppStatus) => {
    if (item.status === status) return;
    setItems((prev) => prev?.map((i) => (i.id === item.id ? { ...i, status, updated_at: new Date().toISOString() } : i)) ?? null);
    try {
      await api.updateApplication(item.id, { status });
      refreshSummary();
    } catch (e) {
      notify(e instanceof Error ? e.message : "Couldn't move it");
      load();
    }
  };

  const onPaneChange = useCallback(
    (change: PostingChange) => {
      if (change.application_status === null) {
        setItems((prev) => prev?.filter((i) => i.posting_id !== change.id) ?? null);
        setOpenId(null);
        return;
      }
      load();
    },
    [load]
  );

  const counts = useMemo(() => {
    const c: Partial<Record<AppStatus, number>> = {};
    for (const i of items || []) c[i.status] = (c[i.status] || 0) + 1;
    return c;
  }, [items]);

  return (
    <div className="flex h-full flex-col">
      <header className="border-b border-slate-200 bg-white px-6 py-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">Tracker</h1>
            <p className="mt-0.5 text-sm text-slate-500">
              {items === null
                ? "…"
                : items.length === 0
                ? "Jobs you save or apply to show up here."
                : ACTIVE.filter((s) => counts[s]).map((s) => `${counts[s]} ${STATUS_LABELS[s].toLowerCase()}`).join(" · ") || "Nothing active"}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter" className={cx(inputClass, "h-9 w-44 py-1.5 pl-8")} />
            </div>
            <div className="inline-flex rounded-lg bg-slate-100 p-0.5">
              {([["board", Columns3, "Board"], ["list", List, "List"]] as const).map(([v, Icon, label]) => (
                <button
                  key={v}
                  onClick={() => setView(v)}
                  className={cx(
                    "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-sm font-medium",
                    view === v ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800"
                  )}
                >
                  <Icon className="h-4 w-4" /> {label}
                </button>
              ))}
            </div>
            <Button variant="primary" onClick={() => setAdding(true)} icon={<Plus className="h-4 w-4" />}>
              Add a job
            </Button>
          </div>
        </div>
      </header>

      <div className="min-h-0 flex-1 overflow-auto">
        {items === null ? (
          <div className="flex justify-center py-16">
            <Spinner />
          </div>
        ) : items.length === 0 ? (
          <EmptyState icon={<KanbanSquare className="h-5 w-5" />} title="Nothing tracked yet">
            Save jobs from search (press <b>s</b>) or add one you found elsewhere.
            <div className="mt-4">
              <Button variant="primary" onClick={() => setAdding(true)} icon={<Plus className="h-4 w-4" />}>
                Add a job
              </Button>
            </div>
          </EmptyState>
        ) : (
          <div className="p-6">
            {upNext.length > 0 && (
              <section className="mb-6">
                <h2 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <AlarmClock className="h-3.5 w-3.5" /> Up next
                </h2>
                <div className="flex gap-2 overflow-x-auto pb-1">
                  {upNext.map(({ item, follow, closes }) => (
                    <button
                      key={item.id}
                      onClick={() => setOpenId(item.posting_id)}
                      className="w-64 shrink-0 rounded-xl bg-white p-3 text-left shadow-sm ring-1 ring-slate-200 hover:ring-indigo-300"
                    >
                      <div className="truncate text-sm font-medium text-slate-900">{item.posting.title}</div>
                      <div className="truncate text-xs text-slate-500">{item.posting.company}</div>
                      <div className="mt-2 text-xs">
                        {follow !== null && follow <= 7 ? (
                          <span className={cx("font-medium", follow <= 0 ? "text-amber-700" : "text-slate-600")}>
                            Follow up {relativeDay(item.follow_up_on)}
                            {item.next_step && <span className="font-normal text-slate-500">: {item.next_step}</span>}
                          </span>
                        ) : (
                          closes !== null && <span className="font-medium text-rose-700">Applications close {relativeDay(item.closes_on)}</span>
                        )}
                      </div>
                    </button>
                  ))}
                </div>
              </section>
            )}

            {view === "board" ? (
              <Board items={visible} showArchived={showArchived} onOpen={setOpenId} onMove={moveTo} />
            ) : (
              <ListView items={visible} onOpen={setOpenId} onMove={moveTo} />
            )}

            <div className="mt-4">
              <Toggle checked={showArchived} onChange={setShowArchived} label={`Show archived${counts.archived ? ` (${counts.archived})` : ""}`} />
            </div>
          </div>
        )}
      </div>

      {openId !== null && (
        <div className="fixed inset-0 z-40 flex justify-end bg-slate-900/20" onMouseDown={() => setOpenId(null)}>
          <div className="h-full w-full max-w-2xl shadow-2xl" onMouseDown={(e) => e.stopPropagation()}>
            <PostingPane
              postingId={openId}
              onChange={onPaneChange}
              onRemoved={() => {
                setOpenId(null);
                load();
              }}
              onClose={() => setOpenId(null)}
            />
          </div>
        </div>
      )}
      <AddJobModal open={adding} onClose={() => setAdding(false)} onAdded={(d) => { load(); setOpenId(d.id); }} />
    </div>
  );
}

function CardMeta({ item }: { item: TrackerItem }) {
  const follow = daysUntil(item.follow_up_on);
  const closes = daysUntil(item.closes_on);
  return (
    <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
      {follow !== null && (
        <Chip tone={follow <= 0 ? "amber" : "slate"} title={item.next_step || "Follow up"}>
          <AlarmClock className="h-3 w-3" /> {relativeDay(item.follow_up_on)}
        </Chip>
      )}
      {item.status === "saved" && closes !== null && closes >= 0 && (
        <Chip tone={closes <= 3 ? "rose" : "slate"}>
          <CalendarClock className="h-3 w-3" /> closes {relativeDay(item.closes_on)}
        </Chip>
      )}
      {item.posting.closed_at && item.status === "saved" && <Chip tone="rose">Ad removed</Chip>}
      <span className="text-slate-400">
        {item.applied_at && item.status !== "saved" ? `Applied ${formatDate(item.applied_at)}` : `Updated ${timeAgo(item.updated_at)}`}
      </span>
    </div>
  );
}

function Board({
  items,
  showArchived,
  onOpen,
  onMove,
}: {
  items: TrackerItem[];
  showArchived: boolean;
  onOpen: (postingId: number) => void;
  onMove: (item: TrackerItem, status: AppStatus) => void;
}) {
  const [dragOver, setDragOver] = useState<AppStatus | null>(null);
  const columns = showArchived ? [...BOARD_COLUMNS, "archived" as AppStatus] : BOARD_COLUMNS;
  return (
    <div className="flex gap-3 overflow-x-auto pb-2">
      {columns.map((status) => {
        const colItems = items.filter((i) => i.status === status);
        return (
          <div
            key={status}
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(status);
            }}
            onDragLeave={() => setDragOver((s) => (s === status ? null : s))}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(null);
              const id = Number(e.dataTransfer.getData("text/plain"));
              const item = items.find((i) => i.id === id);
              if (item) onMove(item, status);
            }}
            className={cx(
              "flex w-72 shrink-0 flex-col rounded-2xl bg-slate-100/80 p-2 transition-colors",
              dragOver === status && "bg-indigo-50 ring-2 ring-indigo-300"
            )}
          >
            <div className="flex items-center justify-between px-2 pb-2 pt-1">
              <span className="flex items-center gap-2 text-sm font-semibold text-slate-700">
                <span className={cx("h-2 w-2 rounded-full", STATUS_STYLES[status].dot)} />
                {STATUS_LABELS[status]}
              </span>
              <span className="text-xs tabular-nums text-slate-400">{colItems.length}</span>
            </div>
            <div className="flex min-h-[80px] flex-col gap-2">
              {colItems.map((item) => (
                <div
                  key={item.id}
                  draggable
                  onDragStart={(e) => {
                    e.dataTransfer.setData("text/plain", String(item.id));
                    e.dataTransfer.effectAllowed = "move";
                  }}
                  onClick={() => onOpen(item.posting_id)}
                  className="cursor-pointer rounded-xl bg-white p-3 shadow-sm ring-1 ring-slate-200/80 transition hover:ring-indigo-300 active:cursor-grabbing"
                >
                  <div className="line-clamp-2 text-sm font-medium leading-snug text-slate-900">{item.posting.title}</div>
                  <div className="mt-0.5 truncate text-sm text-slate-600">{item.posting.company}</div>
                  {item.posting.location && (
                    <div className="mt-0.5 flex items-center gap-1 truncate text-xs text-slate-400">
                      <MapPin className="h-3 w-3 shrink-0" />
                      <span className="truncate">{item.posting.location}</span>
                    </div>
                  )}
                  <CardMeta item={item} />
                </div>
              ))}
              {colItems.length === 0 && (
                <div className="rounded-xl border-2 border-dashed border-slate-200 py-6 text-center text-xs text-slate-400">Drop here</div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}

function ListView({ items, onOpen, onMove }: { items: TrackerItem[]; onOpen: (postingId: number) => void; onMove: (item: TrackerItem, status: AppStatus) => void }) {
  const [sort, setSort] = usePersistentState<"updated" | "applied" | "follow">("tracker-sort", "updated");
  const sorted = useMemo(() => {
    const copy = [...items];
    if (sort === "applied") copy.sort((a, b) => (b.applied_at || "").localeCompare(a.applied_at || ""));
    else if (sort === "follow") copy.sort((a, b) => (a.follow_up_on || "9999").localeCompare(b.follow_up_on || "9999"));
    else copy.sort((a, b) => b.updated_at.localeCompare(a.updated_at));
    return copy;
  }, [items, sort]);
  const th = (key: typeof sort | null, label: string) => (
    <th className="px-3 py-2.5 text-left font-medium">
      {key ? (
        <button onClick={() => setSort(key)} className={cx("hover:text-slate-900", sort === key && "text-slate-900")}>
          {label}
          {sort === key && " ↓"}
        </button>
      ) : (
        label
      )}
    </th>
  );
  return (
    <div className="overflow-hidden rounded-xl bg-white shadow-sm ring-1 ring-slate-200">
      <table className="w-full text-sm">
        <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-500">
          <tr>
            {th(null, "Job")}
            {th(null, "Status")}
            {th("applied", "Applied")}
            {th("follow", "Next step")}
            {th("updated", "Updated")}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {sorted.map((item) => (
            <tr key={item.id} onClick={() => onOpen(item.posting_id)} className="cursor-pointer hover:bg-slate-50">
              <td className="max-w-sm px-3 py-2.5">
                <div className="truncate font-medium text-slate-900">{item.posting.title}</div>
                <div className="truncate text-xs text-slate-500">
                  {item.posting.company}
                  {item.posting.location && ` · ${item.posting.location}`}
                </div>
              </td>
              <td className="px-3 py-2.5" onClick={(e) => e.stopPropagation()}>
                <select
                  value={item.status}
                  onChange={(e) => onMove(item, e.target.value as AppStatus)}
                  className="rounded-md border-0 bg-transparent py-0.5 pl-0 pr-6 text-sm focus:ring-2 focus:ring-indigo-500"
                  aria-label="Status"
                >
                  {(Object.keys(STATUS_LABELS) as AppStatus[]).map((s) => (
                    <option key={s} value={s}>
                      {STATUS_LABELS[s]}
                    </option>
                  ))}
                </select>
              </td>
              <td className="whitespace-nowrap px-3 py-2.5 text-slate-600">{item.applied_at ? formatDate(item.applied_at) : <span className="text-slate-300">—</span>}</td>
              <td className="max-w-xs px-3 py-2.5 text-slate-600">
                {item.next_step || item.follow_up_on ? (
                  <span className="block truncate">
                    {item.follow_up_on && (
                      <span className={cx("font-medium", (daysUntil(item.follow_up_on) ?? 1) <= 0 ? "text-amber-700" : "text-slate-700")}>
                        {relativeDay(item.follow_up_on)}
                      </span>
                    )}
                    {item.follow_up_on && item.next_step && " · "}
                    {item.next_step}
                  </span>
                ) : (
                  <span className="text-slate-300">—</span>
                )}
              </td>
              <td className="whitespace-nowrap px-3 py-2.5 text-slate-500">{timeAgo(item.updated_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {sorted.length === 0 && <p className="py-8 text-center text-sm text-slate-400">Nothing matches.</p>}
    </div>
  );
}

