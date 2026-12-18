import { useEffect, useRef, useState } from "react";
import { Plus, X } from "lucide-react";
import { api } from "../api";

interface Props {
  id: string;
  roles?: boolean;
  value: string;
  onChange: (value: string) => void;
}

export function SearchTerms({ id, roles = false, value, onChange }: Props) {
  // Keep the final, uncommitted value in the page's draft as well, including on navigation.
  const parts = value.split("\n");
  const draft = parts.pop() ?? "";
  const input = useRef<HTMLInputElement>(null);
  const [focused, setFocused] = useState(false);
  const [choices, setChoices] = useState<string[]>([]);
  const [active, setActive] = useState(-1);
  const expanded = focused && choices.length > 0;
  const placeholder = roles ? "Type a role and press Enter" : "City, country or Remote";

  useEffect(() => {
    setChoices([]);
    setActive(-1);
    if (!focused || !draft.trim() || draft.length > (roles ? 100 : 160)) return;
    let cancelled = false;
    const timer = window.setTimeout(() => {
      const suggest = roles ? api.occupations : api.locations;
      suggest(draft).then((items) => {
        if (!cancelled) setChoices(items.filter((item) => !parts.includes(item)).slice(0, 7));
      }).catch(() => {}); // Free text still works offline.
    }, 120);
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [roles, focused, value]);

  function update(tokens: string[], text = "") {
    const unique = new Map<string, string>();
    for (const part of tokens) {
      if (part.trim()) unique.set(part.trim().toLowerCase(), part.trim());
    }
    onChange([...unique.values(), text].join("\n"));
  }

  function commit(text: string) {
    update([...parts, text]);
    setChoices([]);
    setActive(-1);
  }

  return (
    <div className="relative min-w-0">
      <div className="flex min-h-10 flex-wrap items-center gap-1.5 rounded border border-slate-300 bg-white px-2 py-1.5 focus-within:border-blue-600"
        onClick={() => input.current?.focus()}>
        {parts.map((term, index) => (
          <span key={term} className="inline-flex max-w-full items-center gap-1 rounded-sm border border-slate-200 bg-slate-50 py-0.5 pl-2 pr-1 text-xs">
            <span className="break-words min-w-0">{term}</span>
            <button type="button" aria-label={"Remove " + term} className="p-0.5 text-slate-600 hover:text-slate-950"
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => update(parts.filter((_, i) => index !== i), draft)}>
              <X size={14} />
            </button>
          </span>
        ))}
        <input ref={input} id={id} value={draft} autoComplete="off" placeholder={parts.length ? "Add another" : placeholder}
          className="min-w-28 flex-1 bg-transparent px-1 py-0.5 text-sm outline-none"
          role="combobox" aria-autocomplete="list"
          aria-expanded={expanded} aria-controls={expanded ? id + "-list" : undefined}
          aria-activedescendant={expanded && active >= 0 ? id + "-" + active : undefined}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          onChange={(e) => {
            const tokens = e.target.value.split(roles ? /[,;]/ : /;/);
            const last = tokens.pop() ?? "";
            update([...parts, ...tokens], last);
          }}
          onPaste={(e) => {
            const pasted = e.clipboardData.getData("text");
            if (!/[\r\n]/.test(pasted)) return;
            e.preventDefault();
            update([...parts, ...(draft + pasted).split(roles ? /[\n,;]/ : /[\n;]/)]);
          }}
          onKeyDown={(e) => {
            if (e.nativeEvent.isComposing) return;
            if (e.key === "Enter") {
              e.preventDefault();
              commit(choices[active] ?? draft);
            } else if (e.key === "Backspace" && !draft && parts.length) {
              e.preventDefault();
              update(parts.slice(0, -1), parts[parts.length - 1]);
            } else if (e.key === "Escape") {
              setChoices([]);
              setActive(-1);
            } else if (expanded && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
              e.preventDefault();
              setActive((i) => e.key === "ArrowDown" ? (i + 1) % choices.length : i <= 0 ? choices.length - 1 : i - 1);
            }
          }} />
        {draft.trim() && (
          <button type="button" aria-label={roles ? "Add role" : "Add location"}
            className="shrink-0 p-1 text-slate-600 hover:bg-slate-100"
            onMouseDown={(e) => e.preventDefault()} onClick={() => commit(draft)}>
            <Plus size={15} />
          </button>
        )}
      </div>
      {expanded && (
        <ul id={id + "-list"} role="listbox" aria-label={roles ? "Occupation suggestions" : "Location suggestions"}
          className="absolute z-20 mt-1 w-full rounded border border-slate-300 bg-white py-1 text-sm shadow-md">
          {choices.map((choice, i) => (
            <li key={choice} role="option" aria-selected={active === i} id={id + "-" + i}
              onMouseDown={(e) => e.preventDefault()} onClick={() => commit(choice)}
              className={"cursor-pointer px-3 py-2 hover:bg-slate-100 " + (active === i ? "bg-slate-100" : "")}>
              {choice}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
