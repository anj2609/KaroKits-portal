"use client";
import { Printer } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { Button, Card, Input, cx } from "@/components/ui";
import { dateLabel, full, isHidden, lastDays, looseRow, pct, type Range, metricHelp } from "@/lib/analytics";
import { Bars } from "@/components/charts";
import { HoverCard } from "@/components/HoverCard";

const PRESETS = [7, 30, 90];

export function useRange(days = 30) {
  return useState<Range>(() => lastDays(days));
}

/** From/to dates plus quick presets. Printed as plain text. */
export function RangePicker({ value, onChange }: { value: Range; onChange: (r: Range) => void }) {
  const on = (n: number) => { const r = lastDays(n); return r.from === value.from && r.to === value.to; };
  return (
    <>
      <div className="flex flex-wrap items-center gap-2 print:hidden">
        <div className="flex rounded-lg border border-line p-0.5">
          {PRESETS.map((n) => <button key={n} type="button" onClick={() => onChange(lastDays(n))}
            className={cx("rounded-md px-2.5 py-1 text-xs font-medium", on(n) ? "bg-brand-soft text-brand" : "text-muted hover:bg-subtle")}>{n} days</button>)}
        </div>
        <Input type="date" aria-label="From" className="w-auto py-1.5" value={value.from} max={value.to} onChange={(e) => e.target.value && onChange({ ...value, from: e.target.value })} />
        <span className="text-muted">→</span>
        <Input type="date" aria-label="To" className="w-auto py-1.5" value={value.to} min={value.from} onChange={(e) => e.target.value && onChange({ ...value, to: e.target.value })} />
      </div>
      <div className="hidden text-sm print:block">Period: {dateLabel(value.from)} – {dateLabel(value.to)}</div>
    </>
  );
}

export const PrintButton = ({ label = "Download PDF" }: { label?: string }) =>
  <Button className="print:hidden" onClick={() => window.print()}><Printer size={15} />{label}</Button>;

/** One report section. `page` starts a new printed page. */
export function Section({ title, subtitle, children, page, className, actions }: { title: string; subtitle?: React.ReactNode; children: React.ReactNode; page?: boolean; className?: string; actions?: React.ReactNode }) {
  return (
    <section className={cx("mt-8", page && "print-page", className)}>
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <div><h2 className="text-base font-semibold">{title}</h2>{subtitle && <p className="mt-0.5 text-sm text-muted">{subtitle}</p>}</div>
        {actions && <div className="ml-auto">{actions}</div>}
      </div>
      {children}
    </section>
  );
}

export const Panel = ({ title, children, className }: { title?: string; children: React.ReactNode; className?: string }) => (
  <Card className={cx("p-4 print-keep", className)}>{title && <div className="mb-3 text-sm font-medium">{title}</div>}{children}</Card>
);

/** A label that explains itself on hover (a dotted underline marks it). Plain text when there is nothing to explain. */
export function Help({ text, children }: { text?: string; children: React.ReactNode }) {
  if (!text) return <>{children}</>;
  return <HoverCard title={children} text={text}>{children}</HoverCard>;
}

export function Kpi({ label, value, hint, big }: { label: string; value: React.ReactNode; hint?: React.ReactNode; big?: boolean }) {
  return (
    <Card className="p-4 print-keep">
      <div className="text-xs font-medium text-muted"><Help text={metricHelp(label)}>{label}</Help></div>
      <div className={cx("mt-1 font-semibold tabular-nums tracking-tight", big ? "text-4xl" : "text-2xl")}>{value}</div>
      {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
    </Card>
  );
}
export const KpiGrid = ({ children, cols = "sm:grid-cols-3 lg:grid-cols-5" }: { children: React.ReactNode; cols?: string }) =>
  <div className={cx("grid grid-cols-2 gap-3", cols)}>{children}</div>;

export const NoData = ({ title = "No plays measured yet", children }: { title?: string; children?: React.ReactNode }) => (
  <div className="rounded-xl border border-dashed border-line px-6 py-12 text-center print-keep">
    <div className="font-medium">{title}</div>
    <div className="mt-1 text-sm text-muted">{children ?? "Numbers appear here as soon as players play. Nothing is estimated or filled in."}</div>
  </div>
);

export type Col<T> = { key: string; label: string; right?: boolean; render?: (r: T) => React.ReactNode; bar?: (r: T) => number | null | undefined };

/** A table where rows the server hid for privacy ({hidden: true}) are folded into one muted line. */
export function DataTable<T extends Record<string, any>>({ cols, rows, hiddenText, empty = "Nothing measured in this period.", rowKey }: {
  cols: Col<T>[]; rows: (T | { hidden: true })[]; hiddenText: string; empty?: string; rowKey?: (r: T, i: number) => string;
}) {
  if (!rows.length) return <Card className="px-4 py-6 text-center text-sm text-muted">{empty}</Card>;
  const shown = rows.filter((r: any) => !r.hidden) as T[];
  const hidden = rows.length - shown.length;
  const maxes = cols.map((c) => (c.bar ? Math.max(0, ...shown.map((r) => c.bar!(r) ?? 0)) || 1 : 1));
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr className="border-b border-line text-left text-xs text-muted">
          {cols.map((c) => <th key={c.key} className={cx("whitespace-nowrap px-4 py-2 font-medium", c.right && "text-right")}><Help text={metricHelp(c.label)}>{c.label}</Help></th>)}</tr></thead>
        <tbody>
          {shown.map((r, i) => (
            <tr key={rowKey ? rowKey(r, i) : i} className="border-b border-line last:border-0 print-keep">
              {cols.map((c, ci) => {
                const content = c.render ? c.render(r) : r[c.key] ?? "—";
                const b = c.bar?.(r);
                return <td key={c.key} className={cx("px-4 py-2", c.right && "text-right tabular-nums")}>
                  {c.bar ? <div className="flex items-center justify-end gap-2"><div className="h-2 rounded-r" style={{ width: `${((b ?? 0) / maxes[ci]) * 80}px`, minWidth: b ? 2 : 0, background: "rgb(var(--viz-1))" }} /><span>{content}</span></div> : content}
                </td>;
              })}
            </tr>))}
          {hidden > 0 && <tr><td colSpan={cols.length} className="px-4 py-2 text-xs text-muted">
            {shown.length ? `${hidden} more ${hidden === 1 ? "row" : "rows"} not shown: ${hiddenText} each` : `${hidden} ${hidden === 1 ? "row" : "rows"} not shown: ${hiddenText} each`}</td></tr>}
        </tbody>
      </table>
    </Card>
  );
}

/** Tabs across the analytics pages. */
export function AnalyticsTabs() {
  const path = usePathname();
  const tabs = [{ href: "/analytics", label: "Games" }, { href: "/analytics/audience", label: "Audience" }, { href: "/analytics/stores", label: "Store downloads" }];
  return (
    <div className="mb-5 flex gap-1 border-b border-line print:hidden">
      {tabs.map((t) => {
        const on = t.href === "/analytics" ? !tabs.some((o) => o.href !== "/analytics" && path === o.href) : path === t.href;
        return <Link key={t.href} href={t.href} className={cx("-mb-px border-b-2 px-3 py-2 text-sm font-medium", on ? "border-brand text-brand" : "border-transparent text-muted hover:text-ink")}>{t.label}</Link>;
      })}
    </div>
  );
}

/** A breakdown whose row shape the contract leaves open (countries, devices, themes): bars by count, or by share. */
export function Loose({ list, hid, color }: { list: any[]; hid: string; color?: string }) {
  const rows = (list ?? []).map((r) => (isHidden(r) ? null : looseRow(r)));
  const counts = rows.some((x) => x?.value != null);  // counts when the server sends them, else shares
  return <Bars hiddenText={hid} color={color} fmt={counts ? full : (v) => pct(v, 0)} rows={rows.map((x, i) => !x
    ? { key: `h${i}`, label: "", value: null, hidden: true }
    : { key: `${x.label}${i}`, label: <>{x.label}{x.approx && <span className="ml-1 text-xs text-muted">approx.</span>}</>, value: counts ? x.value : x.share ?? null })} />;
}
