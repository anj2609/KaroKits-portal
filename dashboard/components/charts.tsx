"use client";
// Small hand-written SVG/HTML charts. Colours come from the theme tokens (globals.css: --viz-1..4 for series in a
// fixed order, --viz-grid for gridlines, --ink / --muted for text), so they read in the dark theme and print white.
import { useEffect, useRef, useState } from "react";
import { cx } from "@/components/ui";
import { HoverCard } from "@/components/HoverCard";
import { dayLabel, full } from "@/lib/analytics";

export const SERIES = ["rgb(var(--viz-1))", "rgb(var(--viz-2))", "rgb(var(--viz-3))", "rgb(var(--viz-4))"];
const GRID = "rgb(var(--viz-grid))";
const MUTED = "rgb(var(--muted))";
const SURFACE = "rgb(var(--surface))";

function useWidth<T extends HTMLElement>(initial = 640) {
  const ref = useRef<T>(null);
  const [w, setW] = useState(initial);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(220, Math.floor(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

/** Clean axis steps (1, 2, 5 × 10^k) from 0 to at least max. */
function ticks(max: number, count = 4) {
  if (!(max > 0)) return [0, 1];
  const raw = max / count, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
  const out: number[] = [];
  for (let v = 0; v < max + step * 0.999; v += step) out.push(Math.round(v * 1e6) / 1e6);
  return out;
}
const axisNum = (v: number, top: number) => (top >= 10000 ? (v >= 1e6 ? `${v / 1e6}M` : `${v / 1e3}K`) : v.toLocaleString());

export function Legend({ items }: { items: { name: string; color: string }[] }) {
  if (items.length < 2) return null;
  return (
    <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
      {items.map((s) => <span key={s.name} className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: s.color }} />{s.name}</span>)}
    </div>
  );
}

export const ChartEmpty = ({ children = "Nothing measured in this period." }: { children?: React.ReactNode }) =>
  <div className="grid h-32 place-items-center rounded-lg border border-dashed border-line text-sm text-muted">{children}</div>;

type Series = { name: string; values: (number | null | undefined)[]; color?: string };

/** Lines (with a light area wash for a single series) over days. One y-axis: only plot series of the same unit. */
export function TimeChart({ days, series, height = 200, fmt = full, label }: { days: string[]; series: Series[]; height?: number; fmt?: (v: number) => string; label?: string }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  if (!days.length) return <ChartEmpty />;
  const ss = series.map((s, i) => ({ ...s, color: s.color ?? SERIES[i % SERIES.length] }));
  const max = Math.max(0, ...ss.flatMap((s) => s.values.map((v) => v ?? 0)));
  const ys = ticks(max), top = ys[ys.length - 1] || 1;
  const L = 52, R = 14, T = 10, B = 26, w = width - L - R, h = height - T - B;
  const n = days.length;
  const x = (i: number) => L + (n === 1 ? w / 2 : (i / (n - 1)) * w);
  const y = (v: number) => T + h - (v / top) * h;
  const band = n === 1 ? w : w / (n - 1);
  const labelIdx = n <= 2 ? days.map((_, i) => i) : [0, Math.round((n - 1) / 2), n - 1];
  const path = (vals: Series["values"]) => vals.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v ?? 0).toFixed(1)}`).join("");
  return (
    <div ref={ref} className="relative">
      <Legend items={ss} />
      <svg width={width} height={height} role="img" aria-label={label ?? ss.map((s) => s.name).join(", ")} className="block overflow-visible">
        {ys.map((v) => <g key={v}>
          <line x1={L} x2={L + w} y1={y(v)} y2={y(v)} style={{ stroke: GRID }} strokeWidth={1} />
          <text x={L - 8} y={y(v)} dy="0.32em" textAnchor="end" fontSize={11} style={{ fill: MUTED }}>{axisNum(v, top)}</text>
        </g>)}
        {labelIdx.map((i) => <text key={i} x={x(i)} y={height - 6} fontSize={11} textAnchor={n > 1 && i === 0 ? "start" : n > 1 && i === n - 1 ? "end" : "middle"} style={{ fill: MUTED }}>{dayLabel(days[i])}</text>)}
        {ss.length === 1 && n > 1 && <path d={`${path(ss[0].values)}L${x(n - 1)},${T + h}L${x(0)},${T + h}Z`} style={{ fill: ss[0].color, opacity: 0.1 }} />}
        {ss.map((s) => <path key={s.name} d={path(s.values)} fill="none" style={{ stroke: s.color }} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />)}
        {n === 1 && ss.map((s) => <circle key={s.name} cx={x(0)} cy={y(s.values[0] ?? 0)} r={4} style={{ fill: s.color, stroke: SURFACE }} strokeWidth={2} />)}
        {hover !== null && <>
          <line x1={x(hover)} x2={x(hover)} y1={T} y2={T + h} style={{ stroke: MUTED }} strokeWidth={1} />
          {ss.map((s) => <circle key={s.name} cx={x(hover)} cy={y(s.values[hover] ?? 0)} r={4} style={{ fill: s.color, stroke: SURFACE }} strokeWidth={2} />)}
        </>}
        {days.map((d, i) => (
          <rect key={d} x={x(i) - band / 2} y={T} width={band} height={h} fill="transparent" onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
            <title>{`${dayLabel(d)}\n${ss.map((s) => `${s.name}: ${s.values[i] == null ? "—" : fmt(s.values[i] as number)}`).join("\n")}`}</title>
          </rect>))}
      </svg>
      {hover !== null && (
        <div className="pointer-events-none absolute z-10 rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-card print:hidden"
          style={{ left: Math.min(Math.max(x(hover) + 12, 0), width - 170), top: 24 }}>
          <div className="mb-1 font-medium">{dayLabel(days[hover])}</div>
          {ss.map((s) => <div key={s.name} className="flex items-center gap-2"><span className="h-2 w-2 rounded-full" style={{ background: s.color }} />
            <span className="text-muted">{s.name}</span><span className="ml-auto pl-3 font-medium tabular-nums">{s.values[hover] == null ? "—" : fmt(s.values[hover] as number)}</span></div>)}
        </div>)}
    </div>
  );
}

/** Column path with a 4px rounded top and a square base. */
const colPath = (x: number, y: number, w: number, h: number, r: number) => {
  const rr = Math.min(r, w / 2, h);
  return `M${x},${y + h}V${y + rr}Q${x},${y} ${x + rr},${y}H${x + w - rr}Q${x + w},${y} ${x + w},${y + rr}V${y + h}Z`;
};

/** Stacked columns (e.g. hour of day: viewable + not viewable). */
export function Columns({ labels, series, height = 200, fmt = full, tip }: { labels: string[]; series: Series[]; height?: number; fmt?: (v: number) => string; tip?: (i: number) => string }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  if (!labels.length) return <ChartEmpty />;
  const ss = series.map((s, i) => ({ ...s, color: s.color ?? SERIES[i % SERIES.length] }));
  const totals = labels.map((_, i) => ss.reduce((a, s) => a + (s.values[i] ?? 0), 0));
  const ys = ticks(Math.max(0, ...totals)), top = ys[ys.length - 1] || 1;
  const L = 52, R = 8, T = 10, B = 24, w = width - L - R, h = height - T - B;
  const band = w / labels.length, bw = Math.max(2, Math.min(24, band * 0.7));
  const y = (v: number) => T + h - (v / top) * h;
  const every = Math.ceil(labels.length / Math.max(1, Math.floor(w / 36)));
  return (
    <div ref={ref}>
      <Legend items={ss} />
      <svg width={width} height={height} role="img" aria-label={ss.map((s) => s.name).join(", ")} className="block">
        {ys.map((v) => <g key={v}>
          <line x1={L} x2={L + w} y1={y(v)} y2={y(v)} style={{ stroke: GRID }} strokeWidth={1} />
          <text x={L - 8} y={y(v)} dy="0.32em" textAnchor="end" fontSize={11} style={{ fill: MUTED }}>{axisNum(v, top)}</text>
        </g>)}
        {labels.map((lab, i) => {
          const cx0 = L + band * i + (band - bw) / 2;
          let acc = 0;
          const segs = ss.map((s, si) => {
            const v = s.values[i] ?? 0;
            const y0 = y(acc), y1 = y(acc + v); acc += v;
            const isTop = ss.slice(si + 1).every((o) => !(o.values[i] ?? 0));
            const hh = Math.max(0, y0 - y1 - (si > 0 && v ? 2 : 0));  // 2px surface gap between segments
            return v > 0 ? <path key={s.name} d={isTop ? colPath(cx0, y1, bw, hh, 4) : `M${cx0},${y1}h${bw}v${hh}h${-bw}Z`} style={{ fill: s.color, opacity: hover === null || hover === i ? 1 : 0.55 }} /> : null;
          });
          return <g key={lab + i} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
            {segs}
            <rect x={L + band * i} y={T} width={band} height={h} fill="transparent">
              <title>{tip ? tip(i) : `${lab}\n${ss.map((s) => `${s.name}: ${fmt(s.values[i] ?? 0)}`).join("\n")}`}</title></rect>
            {i % every === 0 && <text x={L + band * i + band / 2} y={height - 6} fontSize={11} textAnchor="middle" style={{ fill: MUTED }}>{lab}</text>}
          </g>;
        })}
      </svg>
    </div>
  );
}

/** Horizontal bars with the value at the tip. Rows the server hid for privacy show muted text instead. */
export function Bars({ rows, fmt = full, color = SERIES[0], hiddenText = "too few players to show" }: {
  rows: { label: React.ReactNode; value: number | null; sub?: React.ReactNode; hidden?: boolean; key?: string; help?: string }[]; fmt?: (v: number) => string; color?: string; hiddenText?: string;
}) {
  if (!rows.length) return <ChartEmpty />;
  const max = Math.max(0, ...rows.map((r) => r.value ?? 0)) || 1;
  return (
    <div className="space-y-2.5">
      {rows.map((r, i) => (
        <div key={r.key ?? i} className="grid grid-cols-[minmax(90px,30%)_1fr] items-center gap-3 text-sm print-keep">
          <div className="truncate" title={!r.help && typeof r.label === "string" ? r.label : undefined}>{r.hidden ? <span className="text-muted">{hiddenText}</span>
            : r.help ? <HoverCard title={r.label} value={r.value == null ? undefined : fmt(r.value)} text={r.help}>{r.label}</HoverCard> : r.label}{r.sub && <div className="text-xs text-muted">{r.sub}</div>}</div>
          {r.hidden ? <div className="text-xs text-muted">—</div> : (
            <div className="flex items-center gap-2" title={r.value == null ? "—" : fmt(r.value)}>
              <div className="h-2.5 rounded-r" style={{ width: `${((r.value ?? 0) / max) * 85}%`, minWidth: r.value ? 2 : 0, background: color }} />
              <span className="whitespace-nowrap text-xs font-medium tabular-nums">{r.value == null ? "—" : fmt(r.value)}</span>
            </div>)}
        </div>))}
    </div>
  );
}

/** One horizontal stacked bar per row (e.g. a level's won / lost / quit). Length = the row's total. */
export function StackedBars({ rows, series, fmt = full }: { rows: { label: React.ReactNode; parts: number[]; key?: string }[]; series: string[]; fmt?: (v: number) => string }) {
  if (!rows.length) return <ChartEmpty />;
  const max = Math.max(0, ...rows.map((r) => r.parts.reduce((a, b) => a + b, 0))) || 1;
  return (
    <div>
      <Legend items={series.map((name, i) => ({ name, color: SERIES[i % SERIES.length] }))} />
      <div className="space-y-2">
        {rows.map((r, i) => {
          const total = r.parts.reduce((a, b) => a + b, 0);
          return (
            <div key={r.key ?? i} className="grid grid-cols-[minmax(70px,20%)_1fr] items-center gap-3 text-sm print-keep">
              <div className="truncate">{r.label}</div>
              <div className="flex items-center gap-2">
                <div className="flex h-3 gap-[2px]" style={{ width: `${(total / max) * 85}%`, minWidth: total ? 2 : 0 }}>
                  {r.parts.map((p, pi) => p > 0 && <div key={pi} title={`${series[pi]}: ${fmt(p)} (${Math.round((100 * p) / (total || 1))}%)`}
                    className={cx("h-full", pi === r.parts.length - 1 || r.parts.slice(pi + 1).every((q) => !q) ? "rounded-r" : "")}
                    style={{ flexGrow: p, background: SERIES[pi % SERIES.length] }} />)}
                </div>
                <span className="whitespace-nowrap text-xs font-medium tabular-nums">{fmt(total)}</span>
              </div>
            </div>);
        })}
      </div>
    </div>
  );
}

/** Steps that can only shrink (level 1 → 2 → 3 …): bar per step, share of the first and drop from the previous. */
export function Funnel({ steps, fmt = full }: { steps: { label: React.ReactNode; value: number; key?: string }[]; fmt?: (v: number) => string }) {
  if (!steps.length) return <ChartEmpty />;
  const first = steps[0].value || 1;
  const max = Math.max(...steps.map((s) => s.value)) || 1;
  return (
    <div className="space-y-1.5">
      {steps.map((s, i) => {
        const prev = i ? steps[i - 1].value : null;
        const drop = prev ? 1 - s.value / prev : null;
        return (
          <div key={s.key ?? i} className="grid grid-cols-[minmax(70px,20%)_1fr_auto] items-center gap-3 text-sm print-keep"
            title={`${fmt(s.value)} · ${Math.round((100 * s.value) / first)}% of the first step${drop !== null ? ` · ${Math.round(100 * drop)}% fewer than the step before` : ""}`}>
            <div className="truncate">{s.label}</div>
            <div className="flex h-5 justify-center"><div className="h-full rounded" style={{ width: `${(s.value / max) * 100}%`, minWidth: s.value ? 2 : 0, background: SERIES[0] }} /></div>
            <div className="w-28 text-right text-xs tabular-nums"><span className="font-medium">{fmt(s.value)}</span>
              <span className="text-muted"> · {Math.round((100 * s.value) / first)}%</span></div>
          </div>);
      })}
    </div>
  );
}

/** Retention cohorts: one row per install week, cells shaded by the share still playing (one hue, light → dark). */
export function CohortTable({ rows, cols, hiddenText = "too few players to show" }: {
  rows: ({ week: string; players: number; [k: string]: any } | { hidden: true })[]; cols: { key: string; label: string }[]; hiddenText?: string;
}) {
  if (!rows.length) return <ChartEmpty>No cohorts yet.</ChartEmpty>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr className="text-left text-xs text-muted">
          <th className="px-2 py-1.5 font-medium">Install week</th><th className="px-2 py-1.5 text-right font-medium">Players</th>
          {cols.map((c) => <th key={c.key} className="px-2 py-1.5 text-center font-medium">{c.label}</th>)}</tr></thead>
        <tbody>{rows.map((r: any, i) => r.hidden
          ? <tr key={i}><td colSpan={cols.length + 2} className="px-2 py-1.5 text-xs text-muted">{hiddenText}</td></tr>
          : <tr key={r.week}>
            <td className="whitespace-nowrap px-2 py-1">{dayLabel(r.week)}</td>
            <td className="px-2 py-1 text-right tabular-nums">{full(r.players)}</td>
            {cols.map((c) => {
              const v = r[c.key];
              if (v == null) return <td key={c.key} className="p-0.5"><div className="rounded py-1.5 text-center text-xs text-muted">—</div></td>;
              const a = Math.max(0.06, Math.min(1, v));
              return <td key={c.key} className="p-0.5"><div title={`${c.label}: ${(v * 100).toFixed(1)}% of ${full(r.players)} players`}
                className="rounded py-1.5 text-center text-xs font-medium tabular-nums" style={{ background: `rgb(var(--viz-1) / ${a})`, color: a > 0.5 ? "#fff" : "rgb(var(--ink))" }}>
                {(v * 100).toFixed(0)}%</div></td>;
            })}
          </tr>)}</tbody>
      </table>
    </div>
  );
}

/** Two values side by side as short bars (A vs B, exposed vs holdout). */
export function Pair({ items, fmt }: { items: { label: string; value: number | null }[]; fmt: (v: number) => string }) {
  const max = Math.max(0, ...items.map((i) => i.value ?? 0)) || 1;
  return (
    <div className="space-y-1.5">
      {items.map((it, i) => (
        <div key={it.label} className="grid grid-cols-[80px_1fr_auto] items-center gap-2 text-sm">
          <span className="text-muted">{it.label}</span>
          <div className="h-2.5 rounded-r" style={{ width: `${((it.value ?? 0) / max) * 100}%`, minWidth: it.value ? 2 : 0, background: SERIES[i % SERIES.length] }} />
          <span className="text-xs font-medium tabular-nums">{it.value == null ? "—" : fmt(it.value)}</span>
        </div>))}
    </div>
  );
}
