import React, { useEffect, useRef, useState } from "react";
import { MapPin } from "lucide-react";
import { api } from "../api";
import { useClickOutside, useDebounced } from "../lib/hooks";
import { cx } from "./ui";

/** The "Where" box: comma-separated places with suggestions for the one being typed. */
export function LocationInput({
  value,
  onChange,
  onSubmit,
  className,
}: {
  value: string;
  onChange: (v: string) => void;
  onSubmit: (value: string) => void;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [active, setActive] = useState(-1);
  const ref = useRef<HTMLDivElement>(null);
  useClickOutside(ref, () => setOpen(false), open);

  const segments = value.split(",");
  const current = segments[segments.length - 1].trim();
  const debounced = useDebounced(current, 120);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    api
      .locations(debounced)
      .then((s) => {
        if (cancelled) return;
        const chosen = new Set(segments.slice(0, -1).map((x) => x.trim().toLowerCase()));
        const list = ["Remote", ...s].filter(
          (x, i, arr) => arr.indexOf(x) === i && !chosen.has(x.toLowerCase()) && (!debounced || x.toLowerCase().includes(debounced.toLowerCase()))
        );
        setSuggestions(list.slice(0, 8));
        setActive(-1);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced, open]);

  const pick = (s: string) => {
    const head = segments.slice(0, -1).map((x) => x.trim()).filter(Boolean);
    const next = [...head, s].join(", ");
    onChange(next);
    setOpen(false);
    onSubmit(next);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" && open) {
      e.preventDefault();
      setActive((a) => Math.min(a + 1, suggestions.length - 1));
    } else if (e.key === "ArrowUp" && open) {
      e.preventDefault();
      setActive((a) => Math.max(a - 1, -1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (open && active >= 0 && suggestions[active]) pick(suggestions[active]);
      else {
        setOpen(false);
        onSubmit(value);
      }
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  return (
    <div ref={ref} className={cx("relative", className)}>
      <MapPin className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
      <input
        value={value}
        onChange={(e) => {
          onChange(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={onKeyDown}
        placeholder="Anywhere"
        aria-label="Where"
        className="h-11 w-full rounded-xl border-0 bg-white pl-9 pr-3 text-[15px] text-slate-900 ring-1 ring-inset ring-slate-200 placeholder:text-slate-400 focus:ring-2 focus:ring-inset focus:ring-indigo-500 focus:outline-none"
      />
      {open && suggestions.length > 0 && (
        <ul className="absolute z-40 mt-1.5 w-full overflow-hidden rounded-xl bg-white py-1 shadow-lg ring-1 ring-slate-900/10">
          {suggestions.map((s, i) => (
            <li key={s}>
              <button
                type="button"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => pick(s)}
                onMouseEnter={() => setActive(i)}
                className={cx("flex w-full items-center gap-2 px-3 py-1.5 text-left text-sm", i === active ? "bg-indigo-50 text-indigo-900" : "text-slate-700")}
              >
                <MapPin className="h-3.5 w-3.5 text-slate-300" />
                {s}
              </button>
            </li>
          ))}
          <li className="border-t border-slate-100 px-3 pb-1 pt-1.5 text-[11px] text-slate-400">Separate places with commas</li>
        </ul>
      )}
    </div>
  );
}
