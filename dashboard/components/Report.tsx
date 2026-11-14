"use client";
// Brand campaign report (docs/analytics-spec.md §5): one campaign, or every campaign of a brand.
import { ExternalLink } from "lucide-react";
import Link from "next/link";
import { api } from "@/lib/api";
import { KIND_NAMES, kindHelp, dateLabel, fewer, full, isHidden, minGroupOf, money, num, pct, secs } from "@/lib/analytics";
import { useLoad } from "@/lib/hooks";
import { Badge, Card, Chip, ErrorNote, PageHeader, Spinner } from "@/components/ui";
import { Bars, Columns, SERIES, TimeChart } from "@/components/charts";
import { DataTable, Kpi, KpiGrid, NoData, Panel, PrintButton, RangePicker, Section, useRange } from "@/components/analytics";

const rate = (v: any) => pct(v);
const kindLabel = (k: string, v?: string | null, name?: string | null) => `${name ?? k}${v ? ` (${v})` : ""}`;

export default function Report({ brandId, campaignId }: { brandId: string; campaignId?: string }) {
  const [range, setRange] = useRange(30);
  const path = campaignId ? `/analytics/brand-campaigns/${campaignId}/report` : `/analytics/brands/${brandId}/report`;
  const rep = useLoad(() => api.get<any>(path, range), [path, range.from, range.to]);
  const brand = useLoad(() => api.get<any>(`/brands/${brandId}`), [brandId]);
  const d = rep.data;
  const c = d?.campaign ?? {};
  const brandName = c.brand?.name ?? (typeof c.brand === "string" ? c.brand : null) ?? brand.data?.name ?? "Brand";
  const hid = fewer(minGroupOf(d));
  const s = d?.summary ?? {};
  const measured = (s.impressions ?? 0) > 0;
  const gameName = Object.fromEntries((d?.by_game ?? []).filter((g: any) => !isHidden(g)).map((g: any) => [g.app_key, g.name]));
  // the server sends `games` as a count and the names in `game_list`
  const gameList = Array.isArray(c.game_list) ? c.game_list : Array.isArray(c.games) ? c.games : [];
  const games: string[] = gameList.map((g: any) => (typeof g === "string" ? gameName[g] ?? g : g.name ?? g.app_key));
  const slots = Array.isArray(c.slots) ? c.slots.length : c.slots;

  return (
    <div className="report">
      <div className="mb-2 text-sm text-muted print:hidden"><Link href="/brands" className="hover:underline">Brands</Link> / <Link href={`/brands/${brandId}`} className="hover:underline">{brandName}</Link> /</div>
      <PageHeader title={campaignId ? `${c.name ?? "Campaign"}: report` : `${brandName}: brand report`}
        subtitle={<span className="flex flex-wrap items-center gap-2">
          <span>{brandName}{campaignId ? "" : " · every campaign"}</span>
          {c.status && <Badge status={c.status === "active" ? "active" : "inactive"} label={c.status === "active" ? "Running" : c.status} />}
          {(c.start_time || c.created_at) && <span>Runs {dateLabel(c.start_time ?? c.created_at)} → {c.end_time ? dateLabel(c.end_time) : "no end"}</span>}
          {slots != null && <span>· {slots} slots</span>}
          {c.holdout_pct ? <span>· {c.holdout_pct}% holdout</span> : null}
        </span>}
        actions={<><RangePicker value={range} onChange={setRange} /><PrintButton /></>} />
      {games.length > 0 && <div className="-mt-3 mb-4 flex flex-wrap gap-1.5">{games.map((g) => <Chip key={g}>{g}</Chip>)}</div>}

      {rep.loading && !d ? <Spinner /> : rep.error ? <ErrorNote error={rep.error} /> : !measured ? (
        <>
          <NoData />
          <Method rows={(d?.method ?? []).filter(keepMethod)} />
        </>
      ) : (
        <>
          <KpiGrid>
            <Kpi label="Impressions" value={num(s.impressions)} hint={`${full(s.viewable)} viewable`} />
            <Kpi label="Viewable rate" value={rate(s.viewable_rate)} hint={`${rate(s.measured_rate)} could be measured`} />
            <Kpi label="Avg seconds in view" value={secs(s.avg_inview_s)} hint={`avg ${pct(s.avg_screen_share)} of the screen`} />
            <Kpi label="Exposure hours" value={num(s.exposure_hours, 1)} hint="total time in view" />
            <Kpi label="Reach" value={num(s.reach)} hint="players who saw it" />
            <Kpi label="Frequency" value={num(s.frequency, 1)} hint="impressions per player" />
            <Kpi label="Interactions" value={num(s.interactions)} hint="popped, sliced, collected…" />
            <Kpi label="Interaction rate" value={rate(s.interaction_rate)} hint="interactions per appearance" />
          </KpiGrid>

          <Section title="Every day">
            <div className="grid gap-3 lg:grid-cols-3">
              <Panel title="Impressions and viewable impressions" className="lg:col-span-3">
                <TimeChart days={(d.daily ?? []).map((x: any) => x.day)} height={240}
                  series={[{ name: "Impressions", values: d.daily.map((x: any) => x.impressions) }, { name: "Viewable", values: d.daily.map((x: any) => x.viewable) }]} />
              </Panel>
              <Panel title="Players reached" className="lg:col-span-1"><TimeChart days={d.daily.map((x: any) => x.day)} height={160} series={[{ name: "Players reached", values: d.daily.map((x: any) => x.reach) }]} /></Panel>
              <Panel title="Interactions" className="lg:col-span-2"><TimeChart days={d.daily.map((x: any) => x.day)} height={160} series={[{ name: "Interactions", values: d.daily.map((x: any) => x.interactions), color: SERIES[2] }]} /></Panel>
            </div>
          </Section>

          <Section title="Engagement" subtitle="What players did with the branded pieces." page>
            <div className="grid gap-3 lg:grid-cols-2">
              <Panel title="Interactions by kind">
                <Bars rows={(d.interactions_by_kind ?? []).map((k: any) => ({ key: k.kind, label: KIND_NAMES[k.kind] ?? k.kind, value: k.n, help: kindHelp(k.kind) }))} />
              </Panel>
              <Panel title="Interactions per game">
                <Bars hiddenText={hid} color={SERIES[2]} rows={(d.by_game ?? []).map((g: any, i: number) => isHidden(g) ? { key: `h${i}`, label: "", value: null, hidden: true }
                  : { key: g.app_key, label: g.name, value: g.interactions, sub: `${rate(g.interaction_rate)} of appearances` })} />
              </Panel>
            </div>
          </Section>

          <Section title="By game">
            <DataTable hiddenText={hid} rows={d.by_game ?? []} rowKey={(r) => r.app_key} cols={[
              { key: "name", label: "Game" },
              { key: "impressions", label: "Impressions", right: true, render: (r) => full(r.impressions), bar: (r) => r.impressions },
              { key: "viewable", label: "Viewable", right: true, render: (r) => full(r.viewable) },
              { key: "viewable_rate", label: "Viewable rate", right: true, render: (r) => rate(r.viewable_rate) },
              { key: "avg_inview_s", label: "Avg in view", right: true, render: (r) => secs(r.avg_inview_s) },
              { key: "interactions", label: "Interactions", right: true, render: (r) => full(r.interactions) },
              { key: "interaction_rate", label: "Interaction rate", right: true, render: (r) => rate(r.interaction_rate) },
              { key: "reach", label: "Reach", right: true, render: (r) => full(r.reach) },
            ]} />
          </Section>

          <Section title="By object" subtitle="Each kind of branded piece (a can, a balloon, a banner)." page>
            <DataTable hiddenText={hid} rows={d.by_object ?? []} rowKey={(r) => r.asset_kind} cols={[
              { key: "kind_name", label: "Object", render: (r) => r.kind_name ?? r.asset_kind },
              { key: "impressions", label: "Impressions", right: true, render: (r) => full(r.impressions), bar: (r) => r.impressions },
              { key: "viewable", label: "Viewable", right: true, render: (r) => full(r.viewable) },
              { key: "avg_inview_s", label: "Avg in view", right: true, render: (r) => secs(r.avg_inview_s) },
              { key: "avg_screen_share", label: "Screen share", right: true, render: (r) => pct(r.avg_screen_share) },
              { key: "interactions", label: "Interactions", right: true, render: (r) => full(r.interactions) },
              { key: "interaction_rate", label: "Interaction rate", right: true, render: (r) => rate(r.interaction_rate) },
            ]} />
          </Section>

          <Section title="By picture">
            <DataTable hiddenText={hid} rows={d.by_picture ?? []} rowKey={(r) => r.creative_id} cols={[
              { key: "url", label: "Picture", render: (r) => r.url ? <img src={r.url} alt="" className="checker h-10 w-10 rounded border border-line object-contain" /> : "—" },
              { key: "name", label: "Name", render: (r) => <><div>{r.name ?? r.creative_id}</div><div className="text-xs text-muted">{kindLabel(r.asset_kind, r.variant)}</div></> },
              { key: "impressions", label: "Impressions", right: true, render: (r) => full(r.impressions), bar: (r) => r.impressions },
              { key: "viewable", label: "Viewable", right: true, render: (r) => full(r.viewable) },
              { key: "avg_inview_s", label: "Avg in view", right: true, render: (r) => secs(r.avg_inview_s) },
              { key: "interactions", label: "Interactions", right: true, render: (r) => full(r.interactions) },
              { key: "interaction_rate", label: "Interaction rate", right: true, render: (r) => rate(r.interaction_rate) },
            ]} />
          </Section>

          <Section title="By slot" subtitle="Each place in a game where a branded piece appears.">
            <DataTable hiddenText={hid} rows={d.by_slot ?? []} rowKey={(r) => `${r.app_key}/${r.placement_key}`} cols={[
              { key: "app_key", label: "Game", render: (r) => gameName[r.app_key] ?? r.app_key },
              { key: "name", label: "Slot", render: (r) => <><div>{r.name ?? r.placement_key}</div><div className="text-xs text-muted">{r.asset_kind}</div></> },
              { key: "impressions", label: "Impressions", right: true, render: (r) => full(r.impressions), bar: (r) => r.impressions },
              { key: "viewable", label: "Viewable", right: true, render: (r) => full(r.viewable) },
              { key: "avg_inview_s", label: "Avg in view", right: true, render: (r) => secs(r.avg_inview_s) },
              { key: "interactions", label: "Interactions", right: true, render: (r) => full(r.interactions) },
            ]} />
          </Section>

          <Section title="Devices and time of day" page>
            <div className="grid gap-3">
              <div><div className="mb-2 text-sm font-medium">By device</div>
                <DataTable hiddenText={hid} rows={d.by_device ?? []} rowKey={(r) => `${r.device_class}/${r.os}`} cols={[
                  { key: "device_class", label: "Device", render: (r) => [r.device_class, r.os].filter(Boolean).join(" · ") || "Unknown" },
                  { key: "reach", label: "Players", right: true, render: (r) => full(r.reach), bar: (r) => r.reach },
                  { key: "impressions", label: "Impressions", right: true, render: (r) => full(r.impressions) },
                  { key: "viewable", label: "Viewable", right: true, render: (r) => full(r.viewable) },
                ]} /></div>
            </div>
            <Panel title="Hour of day (UTC)" className="mt-3">
              <HourChart rows={d.by_hour_of_day ?? []} />
            </Panel>
          </Section>

          {d.economics && <Economics e={d.economics} c={c} />}
          <Method rows={(d.method ?? []).filter(keepMethod)} />
        </>
      )}
    </div>
  );
}

function HourChart({ rows }: { rows: any[] }) {
  if (!rows.some((r) => (r.impressions ?? 0) > 0)) return <div className="text-sm text-muted">Nothing measured in this period.</div>;
  const by = Object.fromEntries(rows.map((r) => [r.hour, r]));
  const hours = Array.from({ length: 24 }, (_, h) => h);
  const v = (h: number) => by[h]?.viewable ?? 0, i = (h: number) => by[h]?.impressions ?? 0;
  return <Columns labels={hours.map((h) => String(h).padStart(2, "0"))}
    series={[{ name: "Viewable", values: hours.map(v) }, { name: "Not viewable", values: hours.map((h) => Math.max(0, i(h) - v(h))) }]}
    tip={(h) => `${String(h).padStart(2, "0")}:00–${String(h).padStart(2, "0")}:59 UTC\nImpressions: ${full(i(h))}\nViewable: ${full(v(h))}`} />;
}

function Economics({ e, c }: { e: any; c: any }) {
  const budget = c.budget;
  const used = budget && e.cost != null ? Math.min(1, e.cost / budget) : null;
  return (
    <Section title="Economics" subtitle={`At ${money(e.price_cpm, e.currency)} per 1,000 impressions.`} page>
      <KpiGrid cols="sm:grid-cols-2 lg:grid-cols-4">
        <Kpi label="Cost so far" value={money(e.cost, e.currency)} hint={budget ? `of ${money(budget, e.currency)} budget` : "impressions × price"} />
        <Kpi label="Cost per 1,000 viewable" value={money(e.cost_per_1000_viewable, e.currency)} />
        <Kpi label="Cost per engagement" value={money(e.cost_per_engagement, e.currency)} hint="per interaction" />
        {used != null && <Kpi label="Budget used" value={pct(used, 0)} hint={<div className="mt-1 h-1.5 rounded-full bg-brand-soft"><div className="h-full rounded-full bg-brand" style={{ width: `${used * 100}%` }} /></div>} />}
      </KpiGrid>
    </Section>
  );
}

// Names and units for the benchmark rows the server sends (fractions become percentages).
const BENCH: Record<string, [string, "pct" | "pts" | "s" | "text"]> = {
  viewable_rate: ["Viewable rate", "pct"], avg_inview_s: ["Average time in view", "s"],
  brand_lift_awareness: ["Brand lift: awareness", "pts"], brand_lift_recall: ["Brand lift: ad recall", "pts"],
  invalid_rate: ["Invalid traffic", "pct"], viewability_definition: ["Viewability standard", "text"],
};
const metricName = (k: string) => k.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
function benchValue(b: { metric: string; value: unknown }) {
  const unit = BENCH[b.metric]?.[1];
  const v = typeof b.value === "number" ? b.value : Number.NaN;
  if (Number.isNaN(v) || unit === "text") return String(b.value);
  if (unit === "pct") return `${(v * 100).toLocaleString(undefined, { maximumFractionDigits: 2 })}%`;
  if (unit === "pts") return `+${Math.round(v * 100)}%`;
  if (unit === "s") return `${v} s`;
  return String(v);
}

// Topics this report no longer shows (quality, tests, lift, location) are left out of "How we measure" too.
const keepMethod = (m: { metric: string }) => !["invalid_rate", "picture_test", "brand_lift"].includes(m.metric);

function Method({ rows }: { rows: any[] }) {
  if (!rows.length) return null;
  return (
    <Section title="How we measure" subtitle="First-party measurement in the game itself, following the IAB/MRC intrinsic in-game guidelines. No personal data, no advertising IDs.">
      <Card className="p-4"><dl className="grid gap-x-6 gap-y-3 sm:grid-cols-[minmax(140px,220px)_1fr]">
        {rows.map((m, i) => <div key={i} className="contents print-keep"><dt className="text-sm font-medium">{BENCH[m.metric]?.[0] ?? metricName(m.metric)}</dt><dd className="text-sm text-muted">{m.how}</dd></div>)}
      </dl></Card>
    </Section>
  );
}
