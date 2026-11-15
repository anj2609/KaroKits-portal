"use client";
// A dropdown drawn in the page's own colours (the browser's <select> list ignores them): a button and a list below it.
// `placeholder` gives the button a fixed label (an "add" menu with no current value); `searchable` adds a filter box
// at the top of the list.
import { Check, ChevronDown, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { cx } from "@/components/ui";

export type PickerOption = { value: string; label: string; hint?: React.ReactNode };

export function Picker({ value, options, onChange, label, placeholder, searchable, disabled, empty = "Nothing to choose" }: {
  value: string | undefined; options: PickerOption[]; onChange: (v: string) => void; label: string;
  placeholder?: string; searchable?: boolean; disabled?: boolean; empty?: string;
}) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [q, setQ] = useState("");
  const box = useRef<HTMLDivElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const current = placeholder ? null : options.find((o) => o.value === value) ?? options[0];
  const shown = useMemo(() => {
    const t = q.trim().toLowerCase();
    return t ? options.filter((o) => o.label.toLowerCase().includes(t) || o.value.toLowerCase().includes(t)) : options;
  }, [q, options]);

  useEffect(() => {
    if (!open) return;
    setQ("");
    setActive(Math.max(0, options.findIndex((o) => o.value === value)));
    if (searchable) setTimeout(() => search.current?.focus(), 0);
    const away = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", away);
    return () => document.removeEventListener("mousedown", away);
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setActive(0); }, [q]);

  function choose(v: string) { setOpen(false); if (placeholder || v !== value) onChange(v); }
  function onKey(e: React.KeyboardEvent) {
    if (e.key === "Escape") setOpen(false);
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) { setOpen(true); return; }
      setActive((a) => Math.min(shown.length - 1, Math.max(0, a + (e.key === "ArrowDown" ? 1 : -1))));
    } else if (open && (e.key === "Enter" || (e.key === " " && !searchable)) && shown[active]) { e.preventDefault(); choose(shown[active].value); }
  }

  return (
    <div ref={box} className="relative" onKeyDown={onKey}>
      <button type="button" aria-label={label} aria-haspopup="listbox" aria-expanded={open} disabled={disabled} onClick={() => setOpen(!open)}
        className={cx("inline-flex h-9 max-w-[min(420px,80vw)] items-center gap-2 rounded-lg border bg-surface px-3 text-sm font-medium transition hover:bg-subtle disabled:opacity-50",
          open ? "border-brand" : "border-line")}>
        <span className={cx("truncate", placeholder && "text-muted")}>{placeholder ?? current?.label ?? "None"}</span>
        <ChevronDown size={15} className={cx("shrink-0 text-muted transition", open && "rotate-180")} />
      </button>
      {open && (
        <div className="absolute left-0 top-[calc(100%+6px)] z-40 min-w-full rounded-xl border border-line bg-surface p-1 shadow-2xl">
          {searchable && (
            <div className="flex items-center gap-2 border-b border-line px-2.5 pb-1.5 pt-1">
              <Search size={14} className="shrink-0 text-muted" />
              <input ref={search} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search…" aria-label={`Search ${label}`}
                className="w-full min-w-[12rem] bg-transparent py-1 text-sm outline-none placeholder:text-muted/70" />
            </div>)}
          <ul role="listbox" aria-label={label} className="max-h-72 overflow-y-auto">
            {shown.map((o, i) => {
              const on = !placeholder && o.value === value;
              return (
                <li key={o.value} role="option" aria-selected={on} onMouseEnter={() => setActive(i)} onClick={() => choose(o.value)}
                  className={cx("flex cursor-pointer items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-sm", i === active ? "bg-subtle" : "", on ? "text-brand" : "")}>
                  {!placeholder && <span className="w-4 shrink-0">{on && <Check size={14} />}</span>}
                  <span className="flex-1">{o.label}</span>
                  {o.hint && <span className="ml-4 text-xs text-muted">{o.hint}</span>}
                </li>);
            })}
            {!shown.length && <li className="px-3 py-2 text-sm text-muted">{q.trim() ? `Nothing matches "${q.trim()}"` : empty}</li>}
          </ul>
        </div>)}
    </div>
  );
}
