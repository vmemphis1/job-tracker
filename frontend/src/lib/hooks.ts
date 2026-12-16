import { useCallback, useEffect, useRef, useState } from "react";

/** useState that survives reloads and restarts (stored in this browser's localStorage). */
export function usePersistentState<T>(key: string, initial: T): [T, (v: T | ((prev: T) => T)) => void] {
  const storageKey = `job-tracker:${key}`;
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = localStorage.getItem(storageKey);
      if (raw !== null) {
        const parsed = JSON.parse(raw);
        // Merge objects so new fields get their defaults after an upgrade.
        if (initial && typeof initial === "object" && !Array.isArray(initial) && parsed && typeof parsed === "object") {
          return { ...initial, ...parsed };
        }
        return parsed;
      }
    } catch {
      // ignore corrupt values
    }
    return initial;
  });
  useEffect(() => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(value));
    } catch {
      // storage full or disabled
    }
  }, [storageKey, value]);
  return [value, setValue];
}

export function useDebounced<T>(value: T, delay: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = window.setTimeout(() => setDebounced(value), delay);
    return () => window.clearTimeout(t);
  }, [value, delay]);
  return debounced;
}

export function useClickOutside(ref: React.RefObject<HTMLElement | null>, onOutside: () => void, active = true) {
  useEffect(() => {
    if (!active) return;
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) onOutside();
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [ref, onOutside, active]);
}

export type Route = "search" | "tracker" | "companies" | "settings";
const ROUTES: Route[] = ["search", "tracker", "companies", "settings"];

function readRoute(): Route {
  const name = window.location.hash.replace(/^#\/?/, "").split(/[/?]/)[0];
  return (ROUTES as string[]).includes(name) ? (name as Route) : "search";
}

/** The current page, kept in the URL hash so the back button and refresh work. */
export function useHashRoute(): [Route, (r: Route) => void] {
  const [route, setRoute] = useState<Route>(readRoute);
  useEffect(() => {
    const onChange = () => setRoute(readRoute());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  const navigate = useCallback((r: Route) => {
    if (readRoute() !== r) window.location.hash = `/${r}`;
    setRoute(r);
  }, []);
  return [route, navigate];
}

/** True when the keyboard event came from a text field (so shortcuts should be ignored). */
export function isTyping(e: KeyboardEvent): boolean {
  const el = e.target as HTMLElement | null;
  if (!el) return false;
  const tag = el.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable;
}

/** Calls `save` once the value has stopped changing for `delay` ms, and on unmount. */
export function useAutosave<T>(value: T, save: (v: T) => Promise<void> | void, delay = 700) {
  const saveRef = useRef(save);
  saveRef.current = save;
  const lastSaved = useRef(value);
  const pending = useRef<T | null>(null);
  useEffect(() => {
    if (Object.is(value, lastSaved.current)) return;
    pending.current = value;
    const t = window.setTimeout(() => {
      lastSaved.current = value;
      pending.current = null;
      void saveRef.current(value);
    }, delay);
    return () => window.clearTimeout(t);
  }, [value, delay]);
  useEffect(
    () => () => {
      if (pending.current !== null) void saveRef.current(pending.current);
    },
    []
  );
  return {
    reset(v: T) {
      lastSaved.current = v;
      pending.current = null;
    },
  };
}
